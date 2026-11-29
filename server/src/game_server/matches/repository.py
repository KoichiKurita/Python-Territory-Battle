"""試合結果の保存と取得."""

import uuid

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from game_server.db.models import Match, MatchPlayer, User
from game_server.matches.records import MatchRecord


class MatchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, record: MatchRecord) -> None:
        """試合と参加者を保存する. 人間の参加者はユーザーとしてupsertする."""
        users = [
            {"id": p.user_id, "nickname": p.nickname}
            for p in record.players
            if p.user_id is not None
        ]
        if users:
            stmt = insert(User).values(users)
            stmt = stmt.on_conflict_do_update(
                index_elements=[User.id],
                set_={"nickname": stmt.excluded.nickname, "updated_at": func.now()},
            )
            await self._session.execute(stmt)

        self._session.add(
            Match(
                id=record.match_id,
                width=record.width,
                height=record.height,
                duration_ticks=record.duration_ticks,
                winner_slot=record.winner_slot,
                players=[
                    MatchPlayer(
                        slot=p.slot,
                        user_id=p.user_id,
                        nickname=p.nickname,
                        is_bot=p.is_bot,
                        score=p.score,
                    )
                    for p in record.players
                ],
            )
        )
        await self._session.flush()

    async def get(self, match_id: uuid.UUID) -> Match | None:
        return await self._session.get(Match, match_id, options=[selectinload(Match.players)])
