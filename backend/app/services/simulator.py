import asyncio
import logging
from uuid import uuid4

from app.config import settings
from app.database import Session
from app.services.events import bus
from app.services.matches import begin_next_cycle, get_match, ingest

log = logging.getLogger(__name__)
OWNER = f"{settings.instance_id}:{uuid4().hex}"
RENEW = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return 0
"""
RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


def lock_key():
    return f"simulator:lock:{settings.demo_match_id}"


def lock_ttl():
    return max(15, int(settings.simulator_interval_seconds * 3 + 5))


async def leader():
    if not bus.redis:
        return True
    key = lock_key()
    ttl = lock_ttl()
    if await bus.redis.set(key, OWNER, nx=True, ex=ttl):
        return True
    return bool(await bus.redis.eval(RENEW, 1, key, OWNER, ttl))


async def renew_lock():
    if not bus.redis:
        return True
    return bool(await bus.redis.eval(RENEW, 1, lock_key(), OWNER, lock_ttl()))


async def release_lock():
    if not bus.redis:
        return
    try:
        await bus.redis.eval(RELEASE, 1, lock_key(), OWNER)
    except Exception:
        log.warning("Failed to release simulator lock during shutdown")


async def tick_demo():
    async with Session() as db:
        match = await get_match(db, settings.demo_match_id)
        if match.status == "completed":
            # Leave the new cycle open before its first delivery.
            await begin_next_cycle(db, settings.demo_match_id)
            return settings.simulator_break_seconds
        prev_innings = match.current_innings
        await ingest(db, settings.demo_match_id)
        updated = await get_match(db, settings.demo_match_id)
        if updated.status == "completed" or updated.current_innings != prev_innings:
            return settings.simulator_break_seconds
        return settings.simulator_interval_seconds


async def sleep_with_lock(seconds: float):
    remaining = max(0.0, seconds)
    step = max(1.0, min(settings.simulator_interval_seconds, 5.0))
    while remaining > 0:
        chunk = min(remaining, step)
        await asyncio.sleep(chunk)
        remaining -= chunk
        if remaining > 0:
            try:
                if not await renew_lock():
                    return
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("Failed to renew simulator lock during pause")


async def run_simulator():
    try:
        while True:
            delay = settings.simulator_interval_seconds
            try:
                if await leader():
                    result = await tick_demo()
                    if isinstance(result, (int, float)) and result >= 0:
                        delay = result
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Simulator tick failed")
            # Sleep after the tick completes so remote DB/Redis latency never compresses gaps.
            await sleep_with_lock(delay)
    finally:
        await release_lock()
