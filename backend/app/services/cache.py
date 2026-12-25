import json
import logging

from app.services.events import bus

log = logging.getLogger(__name__)
MATCH_TTL_SECONDS = 60
LEADERBOARD_TTL_SECONDS = 60


def match_key(match_id):
    return f"cache:match:{match_id}"


def leaderboard_key(match_id, cycle):
    return f"cache:leaderboard:{match_id}:{cycle}"


async def get_json(key, redis=None):
    client = redis if redis is not None else bus.redis
    if not client:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        log.warning("Redis cache GET failed for %s; falling back to database", key)
        return None


async def set_json(key, value, ttl=MATCH_TTL_SECONDS, redis=None):
    client = redis if redis is not None else bus.redis
    if not client:
        return
    try:
        await client.set(key, json.dumps(value), ex=ttl)
    except Exception:
        log.warning("Redis cache SET failed for %s", key)


async def get_leaderboard_cache(match_id, cycle, limit, redis=None):
    client = redis if redis is not None else bus.redis
    if not client:
        return None
    key = leaderboard_key(match_id, cycle)
    try:
        raw = await client.hget(key, str(limit))
        return json.loads(raw) if raw else None
    except Exception:
        log.warning("Redis leaderboard cache HGET failed for %s", key)
        return None


async def set_leaderboard_cache(match_id, cycle, limit, value, ttl=LEADERBOARD_TTL_SECONDS, redis=None):
    client = redis if redis is not None else bus.redis
    if not client:
        return
    key = leaderboard_key(match_id, cycle)
    try:
        await client.hset(key, str(limit), json.dumps(value))
        await client.expire(key, ttl)
    except Exception:
        log.warning("Redis leaderboard cache HSET failed for %s", key)


async def invalidate_leaderboard_cache(match_id, cycle, redis=None):
    client = redis if redis is not None else bus.redis
    if not client:
        return
    key = leaderboard_key(match_id, cycle)
    try:
        await client.delete(key)
    except Exception:
        log.warning("Redis leaderboard cache DELETE failed for %s", key)


async def get_match_cache(match_id, redis=None):
    return await get_json(match_key(match_id), redis=redis)


async def set_match_cache(match_id, frame, redis=None):
    await set_json(match_key(match_id), frame, ttl=MATCH_TTL_SECONDS, redis=redis)
