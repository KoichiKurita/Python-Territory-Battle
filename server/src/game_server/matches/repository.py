"""試合結果の保存と取得."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from game_server.db.models import Match, MatchPlayer, MatchReplay, User
from game_server.matches.records import MatchRecord
from game_server.ranking.elo import Contestant, update_ratings
from game_server.ranking.types import RatingUpdate
from game_server.replays.codec import encode_config, encode_events
from game_server.replays.log import RULES_VERSION, InputLog


class MatchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, record: MatchRecord) -> list[RatingUpdate]:
        """試合と参加者を保存し、人間の参加者のレーティングと戦績を更新する.

        呼び出し側のトランザクション内で実行すること. 更新後のレーティングを返す.
        """
        # デッドロックを防ぐため、ロックを取る順番（ユーザーID順）を固定する
        humans = sorted(
            ((p, p.user_id) for p in record.players if p.user_id is not None),
            key=lambda pair: pair[1],
        )
        user_ids = [user_id for _, user_id in humans]

        ratings: dict[uuid.UUID, int] = {}
        if humans:
            stmt = insert(User).values(
                [{"id": user_id, "nickname": p.nickname} for p, user_id in humans]
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[User.id],
                set_={"nickname": stmt.excluded.nickname, "updated_at": func.now()},
            )
            await self._session.execute(stmt)
            # 同時に終わった別の試合と競合しないよう、行ロックしてから読む
            rows = await self._session.execute(
                select(User.id, User.rating)
                .where(User.id.in_(user_ids))
                .order_by(User.id)
                .with_for_update()
            )
            ratings = {row.id: row.rating for row in rows}

        new_ratings = update_ratings(
            [
                Contestant(
                    slot=p.slot,
                    score=p.score,
                    rating=None if p.user_id is None else ratings[p.user_id],
                )
                for p in record.players
            ]
        )

        for p, user_id in humans:
            await self._session.execute(
                update(User)
                .where(User.id == user_id)
                .values(
                    rating=new_ratings[p.slot],
                    games_played=User.games_played + 1,
                    wins=User.wins + int(record.winner_slot == p.slot),
                )
            )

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
                        rating_before=None if p.user_id is None else ratings[p.user_id],
                        rating_after=new_ratings.get(p.slot),
                    )
                    for p in record.players
                ],
                replay=_to_replay(record.input_log),
            )
        )
        await self._session.flush()
        return [RatingUpdate(user_id, p.nickname, new_ratings[p.slot]) for p, user_id in humans]

    async def get(self, match_id: uuid.UUID) -> Match | None:
        return await self._session.get(Match, match_id, options=[selectinload(Match.players)])

    async def get_with_replay(self, match_id: uuid.UUID) -> Match | None:
        return await self._session.get(
            Match, match_id, options=[selectinload(Match.players), selectinload(Match.replay)]
        )


def _to_replay(log: InputLog | None) -> MatchReplay | None:
    if log is None:
        return None
    return MatchReplay(
        rules_version=RULES_VERSION,
        config=encode_config(log.config),
        events=encode_events(log.events),
    )
