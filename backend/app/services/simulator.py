import asyncio
import logging
from uuid import uuid4

from app.config import settings
from app.database import Session
from app.services.events import bus
from app.services.matches import ingest

log = logging.getLogger(__name__)
OWNER = f"{settings.instance_id}:{uuid4().hex}"
RENEW = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return 0
"""


async def leader():
    if not bus.redis:
        return True
    key = f"simulator:lock:{settings.demo_match_id}"
    ttl = max(10, int(settings.simulator_interval_seconds * 3 + 1))
    if await bus.redis.set(key, OWNER, nx=True, ex=ttl):
        return True
    return bool(await bus.redis.eval(RENEW, 1, key, OWNER, ttl))


async def run_simulator():
    while True:
        try:
            if await leader():
                async with Session() as db:
                    await ingest(db, settings.demo_match_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Simulator tick failed")
        await asyncio.sleep(settings.simulator_interval_seconds)
