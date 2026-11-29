"""Room の on_finish フック：試合結果をDBに保存し、ランキングに反映する."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.domain import GameResult
from game_server.matches.records import build_record
from game_server.matches.repository import MatchRepository
from game_server.ranking.leaderboard import Leaderboard
from game_server.session.room import Room

logger = logging.getLogger(__name__)


class MatchRecorder:
    """保存やランキングの更新に失敗しても、試合の終了処理（通知・切断）は止めない."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        *,
        leaderboard: Leaderboard | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._leaderboard = leaderboard
        self._timeout_seconds = timeout_seconds

    async def __call__(self, room: Room, result: GameResult) -> None:
        record = build_record(room, result)
        try:
            async with (
                asyncio.timeout(self._timeout_seconds),
                self._sessionmaker.begin() as session,
            ):
                updates = await MatchRepository(session).save(record)
        except Exception:
            logger.exception("試合結果の保存に失敗しました: match_id=%s", record.match_id)
            return

        # DBのコミット後にランキングへ反映する（失敗しても make rebuild-ranking で復旧できる）
        if self._leaderboard is None or not updates:
            return
        try:
            async with asyncio.timeout(self._timeout_seconds):
                await self._leaderboard.update(updates)
        except Exception:
            logger.exception("ランキングの更新に失敗しました: match_id=%s", record.match_id)
