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


async def leader():
    if not bus.redis:
        return True
    key = lock_key()
    ttl = max(10, int(settings.simulator_interval_seconds * 3 + 1))
    if await bus.redis.set(key, OWNER, nx=True, ex=ttl):
        return True
    return bool(await bus.redis.eval(RENEW, 1, key, OWNER, ttl))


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
        else:
            await ingest(db, settings.demo_match_id)


async def run_simulator():
    loop = asyncio.get_running_loop()
    interval = settings.simulator_interval_seconds
    deadline = loop.time()
    try:
        while True:
            try:
                if await leader():
                    await tick_demo()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Simulator tick failed")
            deadline += interval
            now = loop.time()
            if deadline <= now:
                # Skip missed slots so a slow tick never causes a burst of deliveries.
                deadline += (int((now - deadline) // interval) + 1) * interval
            await asyncio.sleep(max(0, deadline - loop.time()))
    finally:
        await release_lock()
