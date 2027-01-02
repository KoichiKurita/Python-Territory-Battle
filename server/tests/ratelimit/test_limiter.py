import asyncio

import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from redis.asyncio import Redis

from game_server.ratelimit.dependencies import client_key
from game_server.ratelimit.limiter import KEY_PREFIX, RateLimiter, Rule

SLOW = Rule("slow", capacity=3, per_minute=1)
FAST = Rule("fast", capacity=1, per_minute=600)  # 0.1秒で1回分回復する


@pytest.fixture
def redis() -> Redis:
    client: Redis = FakeAsyncRedis(server=FakeServer(), decode_responses=True)
    return client


@pytest.mark.anyio
async def test_allows_up_to_capacity_then_tells_how_long_to_wait(redis: Redis) -> None:
    limiter = RateLimiter(redis)
    assert [await limiter.retry_after(SLOW, "a") for _ in range(3)] == [0, 0, 0]
    assert 55 <= await limiter.retry_after(SLOW, "a") <= 60


@pytest.mark.anyio
async def test_concurrent_requests_do_not_exceed_capacity(redis: Redis) -> None:
    limiter = RateLimiter(redis)
    results = await asyncio.gather(*(limiter.retry_after(SLOW, "a") for _ in range(20)))
    assert results.count(0) == 3


@pytest.mark.anyio
async def test_clients_and_rules_are_counted_separately(redis: Redis) -> None:
    limiter = RateLimiter(redis)
    for _ in range(3):
        await limiter.retry_after(SLOW, "a")
    assert await limiter.retry_after(SLOW, "a") > 0
    assert await limiter.retry_after(SLOW, "b") == 0
    assert await limiter.retry_after(FAST, "a") == 0


@pytest.mark.anyio
async def test_tokens_are_refilled_over_time(redis: Redis) -> None:
    limiter = RateLimiter(redis)
    assert await limiter.retry_after(FAST, "a") == 0
    assert await limiter.retry_after(FAST, "a") == 1  # 1秒未満は切り上げる
    await asyncio.sleep(0.15)
    assert await limiter.retry_after(FAST, "a") == 0


@pytest.mark.anyio
async def test_keys_expire(redis: Redis) -> None:
    await RateLimiter(redis).retry_after(SLOW, "a")
    assert 0 < await redis.pttl(f"{KEY_PREFIX}:slow:a") <= 180_000


@pytest.mark.anyio
async def test_follows_fail_open_when_redis_is_down(caplog: pytest.LogCaptureFixture) -> None:
    limiter = RateLimiter(Redis.from_url("redis://127.0.0.1:1/0"))
    assert await limiter.retry_after(SLOW, "a") == 0
    assert "レート制限を確認できません" in caplog.text

    strict = Rule("strict", capacity=3, per_minute=1, fail_open=False)
    assert await limiter.retry_after(strict, "a") > 0


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("203.0.113.5", "203.0.113.5"),
        ("::ffff:203.0.113.5", "203.0.113.5"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("testclient", "testclient"),
    ],
)
def test_client_key(host: str, expected: str) -> None:
    assert client_key(host) == expected
