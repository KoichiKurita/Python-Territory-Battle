"""ランキングで扱うデータ."""

import uuid
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True, slots=True)
class RatingUpdate:
    """試合後のレーティング（ランキングへの反映に使う）."""

    user_id: uuid.UUID
    nickname: str
    rating: int


class RankingEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    rank: int  # 1始まり
    user_id: uuid.UUID
    nickname: str
    rating: int
