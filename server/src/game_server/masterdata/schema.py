"""マスターデータの型. CSVの1行ごとの検証と、JSONの読み書きの両方に使う."""

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field

JST = timezone(timedelta(hours=9))
WEIGHT_TOTAL = 10_000  # 重みの合計. 1 = 0.01% なので、表示する確率と実際の確率が必ず一致する

# Excelで保存すると 2027-01-01 が 2027/1/1 に変わるため、両方を受け付ける
_CSV_DATETIME_FORMATS = ("%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M")


def _parse_jst(value: object) -> object:
    """CSVの日時は日本時間として読む. それ以外（JSONのISO形式など）はそのまま渡す."""
    if isinstance(value, str):
        for fmt in _CSV_DATETIME_FORMATS:
            try:
                return datetime.strptime(value.strip(), fmt).replace(tzinfo=JST)
            except ValueError:
                continue
    return value


def _empty_to_none(value: object) -> object:
    return None if value == "" else value


type MasterId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
type Name = Annotated[str, Field(min_length=1, max_length=20)]
type JstDatetime = Annotated[AwareDatetime, BeforeValidator(_parse_jst)]
type Shape = Literal[
    "circle", "triangle", "diamond", "cross", "ring", "stripe",
    "star", "heart", "moon", "hexagon", "crown", "bolt",
]  # fmt: skip


class Rarity(StrEnum):
    N = "N"
    R = "R"
    SR = "SR"


class _Row(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class Item(_Row):
    """プレイヤーのマーカー（見た目だけのアイテム. 強さには影響しない）."""

    id: MasterId
    name: Name
    rarity: Rarity
    shape: Shape


class Gacha(_Row):
    id: MasterId
    name: Name
    cost: int = Field(ge=1, le=100_000)  # 1回に必要なコイン（試合で貯める. 課金はない）
    pity: int = Field(ge=1, le=200)  # この回数までに必ずSRが出る（天井）
    starts_at: JstDatetime
    ends_at: Annotated[JstDatetime | None, BeforeValidator(_empty_to_none)]  # 空欄なら無期限

    def is_open(self, now: datetime) -> bool:
        return self.starts_at <= now and (self.ends_at is None or now < self.ends_at)


class GachaEntry(_Row):
    gacha_id: MasterId
    item_id: MasterId
    weight: int = Field(ge=1, le=WEIGHT_TOTAL)


class MasterData(_Row):
    items: tuple[Item, ...]
    gachas: tuple[Gacha, ...]
    gacha_entries: tuple[GachaEntry, ...]
