"""マッチングに使うレーティングの取得."""

import asyncio
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.db.models import User
from game_server.domain import PlayerId
from game_server.ranking.elo import INITIAL_RATING

logger = logging.getLogger(__name__)


class RatingReader:
    """DBに接続できなくても対戦は始められるよう、失敗したら初期レーティングを返す."""

    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], *, timeout_seconds: float = 1.0
    ) -> None:
        self._sessionmaker = sessionmaker
        self._timeout_seconds = timeout_seconds

    async def __call__(self, player_id: PlayerId) -> int:
        try:
            async with asyncio.timeout(self._timeout_seconds), self._sessionmaker() as session:
                rating = await session.scalar(
                    select(User.rating).where(User.id == uuid.UUID(player_id))
                )
        except Exception:
            logger.exception("レーティングの取得に失敗しました: player_id=%s", player_id)
            return INITIAL_RATING
        return INITIAL_RATING if rating is None else rating
