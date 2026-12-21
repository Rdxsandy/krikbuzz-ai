import asyncio
from collections import defaultdict, deque
from time import monotonic, time
from uuid import uuid4

# The Redis script checks and adds in one operation across all API instances.
SCRIPT = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[2]) then return 0 end
redis.call('ZADD', KEYS[1], ARGV[3], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[5])
return 1
"""
_windows = defaultdict(deque)
_lock = asyncio.Lock()


async def allow_chat(user_id, redis=None, limit=5, window=10):
    if redis:
        ms = int(time() * 1000)
        return bool(await redis.eval(SCRIPT, 1, f"ratelimit:chat:{user_id}",
                                     ms - window * 1000, limit, ms, uuid4().hex, window + 5))
    async with _lock:
        q = _windows[user_id]
        now = monotonic()
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True
