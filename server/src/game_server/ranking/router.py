"""ランキングAPI."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from redis.exceptions import RedisError

from game_server.auth.dependencies import get_current_user
from game_server.auth.schemas import AuthUser
from game_server.deps import get_leaderboard
from game_server.ranking.leaderboard import Leaderboard
from game_server.ranking.types import RankingEntry

router = APIRouter(prefix="/api/rankings", tags=["ranking"])


class RankingResponse(BaseModel):
    entries: list[RankingEntry]


class MyRankingResponse(BaseModel):
    entry: RankingEntry | None  # まだ1試合も終えていなければ None


@router.get("")
async def read_rankings(
    response: Response,
    leaderboard: Annotated[Leaderboard, Depends(get_leaderboard)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RankingResponse:
    """レーティング上位のランキング（認証不要）."""
    try:
        entries = await leaderboard.top(limit)
    except RedisError as e:
        raise _unavailable() from e
    response.headers["Cache-Control"] = "public, max-age=5"
    return RankingResponse(entries=entries)


@router.get("/me")
async def read_my_ranking(
    response: Response,
    user: Annotated[AuthUser, Depends(get_current_user)],
    leaderboard: Annotated[Leaderboard, Depends(get_leaderboard)],
) -> MyRankingResponse:
    """自分の順位とレーティング."""
    try:
        entry = await leaderboard.entry_of(user.id)
    except RedisError as e:
        raise _unavailable() from e
    response.headers["Cache-Control"] = "no-store"
    return MyRankingResponse(entry=entry)


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="ランキングを一時的に取得できません",
    )
