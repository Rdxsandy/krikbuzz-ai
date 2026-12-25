import pytest

from app.services import cache, events, simulator


class FakeRedis:
    def __init__(self, fail=False):
        self.fail = fail
        self.kv = {}
        self.hashes = {}
        self.eval_calls = []

    def _check(self):
        if self.fail:
            raise RuntimeError("redis down")

    async def get(self, key):
        self._check()
        return self.kv.get(key)

    async def set(self, key, value, ex=None, nx=False):
        self._check()
        if nx and key in self.kv:
            return False
        self.kv[key] = value
        return True

    async def hget(self, key, field):
        self._check()
        return self.hashes.get(key, {}).get(field)

    async def hset(self, key, field, value):
        self._check()
        self.hashes.setdefault(key, {})[field] = value

    async def expire(self, key, ttl):
        self._check()
        return True

    async def delete(self, key):
        self._check()
        self.kv.pop(key, None)
        self.hashes.pop(key, None)

    async def eval(self, script, numkeys, key, *args):
        self._check()
        self.eval_calls.append((script, numkeys, key, args))
        if script == simulator.RELEASE and self.kv.get(key) == args[0]:
            del self.kv[key]
            return 1
        return 0


def test_parse_match_channel():
    assert events.parse_match_channel("match:demo:events") == "demo"
    assert events.parse_match_channel("match:ipl:2026:1:events") == "ipl:2026:1"
    assert events.parse_match_channel("match::events") is None
    assert events.parse_match_channel("other:demo:events") is None


@pytest.mark.asyncio
async def test_match_and_leaderboard_cache_roundtrip():
    fake = FakeRedis()
    frame = {"id": "demo", "last_seq": 10}
    await cache.set_match_cache("demo", frame, redis=fake)
    assert await cache.get_match_cache("demo", redis=fake) == frame

    board = [{"rank": 1, "user_id": 1, "name": "Fan", "points": 10, "predictions_count": 1}]
    await cache.set_leaderboard_cache("demo", 1, 20, board, redis=fake)
    assert await cache.get_leaderboard_cache("demo", 1, 20, redis=fake) == board
    assert await cache.get_leaderboard_cache("demo", 1, 50, redis=fake) is None

    await cache.invalidate_leaderboard_cache("demo", 1, redis=fake)
    assert await cache.get_leaderboard_cache("demo", 1, 20, redis=fake) is None


@pytest.mark.asyncio
async def test_cache_fails_open_when_redis_errors():
    broken = FakeRedis(fail=True)
    await cache.set_match_cache("demo", {"id": "demo"}, redis=broken)
    assert await cache.get_match_cache("demo", redis=broken) is None
    await cache.set_leaderboard_cache("demo", 1, 20, [], redis=broken)
    assert await cache.get_leaderboard_cache("demo", 1, 20, redis=broken) is None
    await cache.invalidate_leaderboard_cache("demo", 1, redis=broken)


@pytest.mark.asyncio
async def test_simulator_release_lock(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(events.bus, "redis", fake)
    key = simulator.lock_key()
    fake.kv[key] = simulator.OWNER

    await simulator.release_lock()
    assert key not in fake.kv
    assert len(fake.eval_calls) == 1

    # Does not remove a lock owned by another instance.
    fake.kv[key] = "other-node:abc"
    await simulator.release_lock()
    assert fake.kv[key] == "other-node:abc"
