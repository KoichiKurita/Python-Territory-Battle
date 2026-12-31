"""リプレイAPI."""

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.deps import get_db_session
from game_server.matches.repository import MatchRepository
from game_server.replays.codec import decode
from game_server.replays.log import RULES_VERSION
from game_server.replays.schemas import ReplayPlayer, ReplayResponse, build_frames

router = APIRouter(prefix="/api/replays", tags=["replay"])


@router.get("/{match_id}")
async def read_replay(
    match_id: uuid.UUID,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ReplayResponse:
    """試合のリプレイ（認証不要. URLを知っている人は誰でも見られる）."""
    match = await MatchRepository(session).get_with_replay(match_id)
    if match is None or match.replay is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="リプレイが見つかりません")
    if match.replay.rules_version != RULES_VERSION:
        raise HTTPException(
            status.HTTP_410_GONE, detail="ゲームのルールが変わったため再生できません"
        )

    log = decode(match.replay.config, match.replay.events, len(match.players))
    # 計算に時間がかかるため別スレッドで行い、進行中の試合のティックを止めない
    frames = await asyncio.to_thread(build_frames, log)
    response.headers["Cache-Control"] = "public, max-age=3600"  # 結果は変わらない
    return ReplayResponse(
        match_id=match.id,
        finished_at=match.finished_at,
        width=log.config.width,
        height=log.config.height,
        tick_rate=log.config.tick_rate,
        duration_ticks=log.config.duration_ticks,
        players=[
            ReplayPlayer(index=p.slot, nickname=p.nickname, is_bot=p.is_bot, score=p.score)
            for p in match.players
        ],
        winner=match.winner_slot,
        frames=frames,
    )
