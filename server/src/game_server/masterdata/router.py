"""マスターデータの配信API."""

import hashlib
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel

from game_server.masterdata.schema import WEIGHT_TOTAL, Gacha, Item, MasterData
from game_server.masterdata.store import get_master

router = APIRouter(prefix="/api/master", tags=["master"])


class GachaRate(BaseModel):
    item_id: str
    percent: float  # 提供割合（%）


class PublicGacha(Gacha):
    rates: list[GachaRate]


class PublicMaster(BaseModel):
    items: list[Item]
    gachas: list[PublicGacha]  # 今引けるものだけ


def public_master(master: MasterData, now: datetime) -> PublicMaster:
    """クライアントに見せる分だけを取り出す. 開始前のガチャとその景品は含めない."""
    started = {g.id for g in master.gachas if g.starts_at <= now}
    revealed = {e.item_id for e in master.gacha_entries if e.gacha_id in started}
    return PublicMaster(
        items=[i for i in master.items if i.id in revealed],
        gachas=[
            PublicGacha(
                **g.model_dump(),
                rates=[
                    GachaRate(item_id=e.item_id, percent=e.weight * 100 / WEIGHT_TOTAL)
                    for e in master.gacha_entries
                    if e.gacha_id == g.id
                ],
            )
            for g in master.gachas
            if g.is_open(now)
        ],
    )


@router.get("", response_model=PublicMaster)
async def read_master(
    master: Annotated[MasterData, Depends(get_master)],
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """アイテムと開催中のガチャ. 前回から変わっていなければ304を返す."""
    body = public_master(master, datetime.now(UTC)).model_dump_json().encode()
    etag = f'"{hashlib.sha256(body).hexdigest()[:16]}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}  # 毎回ETagで確認させる
    # Caddyは圧縮時にETagを書き換えるため（"abc" → "abc-gzip"）、前方一致で比べる
    if if_none_match is not None and etag.strip('"') in if_none_match:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(body, media_type="application/json", headers=headers)
