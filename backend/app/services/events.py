import asyncio
import json
import logging
from collections import defaultdict

from redis.asyncio import Redis

from app.config import settings

log = logging.getLogger(__name__)


def parse_match_channel(channel):
    prefix, suffix = "match:", ":events"
    if channel.startswith(prefix) and channel.endswith(suffix):
        return channel[len(prefix):-len(suffix)] or None
    return None


class EventBus:
    def __init__(self):
        self.clients = defaultdict(set)
        self.redis = (
            Redis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=5,
                health_check_interval=30,
                retry_on_timeout=True,
            )
            if settings.redis_url
            else None
        )
        self.task = None

    def subscribe(self, match_id):
        queue = asyncio.Queue(maxsize=256)
        self.clients[match_id].add(queue)
        return queue

    def unsubscribe(self, match_id, queue):
        self.clients[match_id].discard(queue)
        if not self.clients[match_id]:
            self.clients.pop(match_id, None)

    def dispatch(self, match_id, event):
        for queue in tuple(self.clients.get(match_id, ())):
            if queue.full():
                # Force a reconnect and durable replay rather than silently dropping balls.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait({"type": "resync"})
            else:
                queue.put_nowait(event)

    async def publish(self, match_id, event):
        if self.redis:
            try:
                await self.redis.publish(f"match:{match_id}:events", json.dumps(event))
                return
            except Exception:
                log.exception("Redis publish failed; delivering locally")
        self.dispatch(match_id, event)

    async def listen(self):
        while True:
            try:
                async with self.redis.pubsub() as pubsub:
                    await pubsub.psubscribe("match:*:events")
                    async for message in pubsub.listen():
                        if message["type"] == "pmessage":
                            match_id = parse_match_channel(message["channel"])
                            if match_id:
                                self.dispatch(match_id, json.loads(message["data"]))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Redis subscriber disconnected")
                await asyncio.sleep(2)

    async def start(self):
        if self.redis:
            await self.redis.ping()
            self.task = asyncio.create_task(self.listen())

    async def stop(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        if self.redis:
            await self.redis.aclose()


bus = EventBus()
