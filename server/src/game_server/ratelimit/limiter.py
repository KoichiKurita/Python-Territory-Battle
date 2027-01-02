"""トークンバケット方式のレート制限. 判定と更新はRedisのLuaスクリプトで一度に行う."""

import asyncio
import logging
import math
from dataclasses import dataclass

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

KEY_PREFIX = "tb:ratelimit"
UNAVAILABLE_RETRY_SECONDS = 30

# 読み取り→計算→書き込みの間に別のリクエストが割り込まないよう、1つのスクリプトにする
_LUA_SCRIPT = """
local capacity = tonumber(ARGV[1])
local per_second = tonumber(ARGV[2])
local time = redis.call('TIME')
local now = tonumber(time[1]) + tonumber(time[2]) / 1000000

local saved = redis.call('HMGET', KEYS[1], 'tokens', 'at')
local tokens = tonumber(saved[1]) or capacity
local at = tonumber(saved[2]) or now
tokens = math.min(capacity, tokens + math.max(0, now - at) * per_second)

local wait_ms = 0
if tokens >= 1 then
  tokens = tokens - 1
else
  wait_ms = math.ceil((1 - tokens) / per_second * 1000)
end
redis.call('HSET', KEYS[1],
  'tokens', string.format('%.6f', tokens), 'at', string.format('%.6f', now))
redis.call('PEXPIRE', KEYS[1], math.ceil(capacity / per_second * 1000))
return wait_ms
"""


@dataclass(frozen=True, slots=True)
class Rule:
    """capacity 回までは続けて使え、その後は1分に per_minute 回ずつ回復する."""

    name: str
    capacity: int
    per_minute: int
    fail_open: bool = True  # Redisに接続できないときに通すか


class RateLimiter:
    def __init__(self, redis: Redis, *, enabled: bool = True, timeout_seconds: float = 0.5) -> None:
        self._script = redis.register_script(_LUA_SCRIPT)
        self._enabled = enabled
        self._timeout_seconds = timeout_seconds

    async def retry_after(self, rule: Rule, client: str) -> int:
        """1回分を消費する. 使えたら0、上限に達していたら待つべき秒数を返す.

        Redisに接続できないときは rule.fail_open に従う. ゲームの機能は通し（遊べなくなるのを
        避ける）、管理者のログインのように総当たりが危険なものは通さない.
        """
        if not self._enabled:
            return 0
        try:
            async with asyncio.timeout(self._timeout_seconds):
                wait_ms = await self._script(
                    keys=[f"{KEY_PREFIX}:{rule.name}:{client}"],
                    args=[rule.capacity, rule.per_minute / 60],
                )
        except Exception:
            logger.exception("レート制限を確認できません: rule=%s", rule.name)
            return 0 if rule.fail_open else UNAVAILABLE_RETRY_SECONDS
        return math.ceil(int(wait_ms) / 1000)
