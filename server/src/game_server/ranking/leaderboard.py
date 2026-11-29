"""ランキング（Redis の Sorted Set）. 正しい値はDBにあり、Redisは順位を素早く引くための索引."""

import uuid
from collections.abc import Sequence
from typing import cast

from redis.asyncio import Redis

from game_server.ranking.types import RankingEntry, RatingUpdate

RATING_KEY = "tb:leaderboard:rating"
NICKNAME_KEY = "tb:leaderboard:nickname"


class Leaderboard:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def update(self, updates: Sequence[RatingUpdate]) -> None:
        if not updates:
            return
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zadd(RATING_KEY, {str(u.user_id): u.rating for u in updates})
            pipe.hset(NICKNAME_KEY, mapping={str(u.user_id): u.nickname for u in updates})
            await pipe.execute()

    async def top(self, limit: int) -> list[RankingEntry]:
        # decode_responses=True のため、戻り値は str（redis-pyの型定義は bytes も含む）
        pairs = cast(
            "list[tuple[str, float]]",
            await self._redis.zrevrange(RATING_KEY, 0, limit - 1, withscores=True),
        )
        if not pairs:
            return []
        nicknames = cast(
            "list[str | None]",
            await self._redis.hmget(NICKNAME_KEY, [member for member, _ in pairs]),
        )
        return [
            RankingEntry(
                rank=rank, user_id=uuid.UUID(member), nickname=nickname or "?", rating=int(score)
            )
            for rank, ((member, score), nickname) in enumerate(
                zip(pairs, nicknames, strict=True), start=1
            )
        ]

    async def entry_of(self, user_id: uuid.UUID) -> RankingEntry | None:
        member = str(user_id)
        async with self._redis.pipeline(transaction=False) as pipe:
            pipe.zrevrank(RATING_KEY, member)
            pipe.zscore(RATING_KEY, member)
            pipe.hget(NICKNAME_KEY, member)
            rank, score, nickname = await pipe.execute()
        if rank is None or score is None:
            return None
        return RankingEntry(
            rank=int(rank) + 1, user_id=user_id, nickname=nickname or "?", rating=int(score)
        )

    async def rebuild(self, updates: Sequence[RatingUpdate]) -> None:
        """DBの内容で作り直す. 一時キーに書いてから RENAME で一度に入れ替える."""
        tmp_rating = f"{RATING_KEY}:rebuild"
        tmp_nickname = f"{NICKNAME_KEY}:rebuild"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(tmp_rating, tmp_nickname)
            if updates:
                pipe.zadd(tmp_rating, {str(u.user_id): u.rating for u in updates})
                pipe.hset(tmp_nickname, mapping={str(u.user_id): u.nickname for u in updates})
                pipe.rename(tmp_rating, RATING_KEY)
                pipe.rename(tmp_nickname, NICKNAME_KEY)
            else:
                pipe.delete(RATING_KEY, NICKNAME_KEY)
            await pipe.execute()
