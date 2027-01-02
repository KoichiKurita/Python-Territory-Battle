"""管理者APIの入出力モデル."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from game_server.admin.roles import Role


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(pattern=r"^[0-9]{6}$")  # 認証アプリの6桁のコード


class AdminResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    role: Role


class AuditLogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    username: str | None
    action: str
    target: str | None
    detail: dict[str, Any]
    ip: str


class AuditLogResponse(BaseModel):
    entries: list[AuditLogEntry]
    next_before: int | None  # 続きを取るときに before に渡す. なければ None
