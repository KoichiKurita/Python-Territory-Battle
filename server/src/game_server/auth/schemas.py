"""認証APIの入出力モデル."""

import unicodedata
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

NICKNAME_MAX_LENGTH = 16


class AuthUser(BaseModel):
    """認証済みユーザー."""

    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    nickname: str


class GuestLoginRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=NICKNAME_MAX_LENGTH)

    @field_validator("nickname", mode="before")
    @classmethod
    def _normalize(cls, value: object) -> object:
        # 全角英数などの表記ゆれをそろえ、前後の空白を除く
        if isinstance(value, str):
            return unicodedata.normalize("NFKC", value).strip()
        return value

    @field_validator("nickname")
    @classmethod
    def _reject_control_characters(cls, value: str) -> str:
        # 改行や表示順を逆転させる制御文字（なりすましに使われる）を拒否する
        if any(unicodedata.category(ch).startswith("C") for ch in value):
            raise ValueError("ニックネームに制御文字は使えません")
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: AuthUser


class NicknameUpdateRequest(GuestLoginRequest):
    """ニックネームの変更. 検証ルールはゲストログインと同じ."""
