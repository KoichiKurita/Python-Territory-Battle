"""テーブル定義. 設計: docs/database.md."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    MetaData,
    SmallInteger,
    String,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from game_server.ranking.elo import INITIAL_RATING
from game_server.replays.codec import EncodedEvent

# 制約名を自動で付ける規則. マイグレーションで制約を変更・削除しやすくなる
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

NICKNAME_LENGTH = 16


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("games_played >= 0", name="games_played_non_negative"),
        CheckConstraint("wins BETWEEN 0 AND games_played", name="wins_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    nickname: Mapped[str] = mapped_column(String(NICKNAME_LENGTH))
    rating: Mapped[int] = mapped_column(server_default=text(str(INITIAL_RATING)))
    games_played: Mapped[int] = mapped_column(server_default=text("0"))
    wins: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MatchPlayer(Base):
    __tablename__ = "match_players"
    __table_args__ = (
        CheckConstraint("slot BETWEEN 1 AND 4", name="slot_range"),
        CheckConstraint("score >= 0", name="score_non_negative"),
        CheckConstraint(
            "(is_bot AND user_id IS NULL) OR (NOT is_bot AND user_id IS NOT NULL)",
            name="bot_has_no_user",
        ),
        CheckConstraint(
            "(is_bot AND rating_before IS NULL AND rating_after IS NULL)"
            " OR (NOT is_bot AND rating_before IS NOT NULL AND rating_after IS NOT NULL)",
            name="bot_has_no_rating",
        ),
    )

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    slot: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    nickname: Mapped[str] = mapped_column(String(NICKNAME_LENGTH))  # 対戦時点の名前
    is_bot: Mapped[bool]
    score: Mapped[int]
    rating_before: Mapped[int | None]
    rating_after: Mapped[int | None]


class MatchReplay(Base):
    """試合の入力ログ. 盤面は保存せず、ゲームルールで再計算する."""

    __tablename__ = "match_replays"

    match_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True
    )
    rules_version: Mapped[int] = mapped_column(SmallInteger)
    config: Mapped[dict[str, int]] = mapped_column(JSONB)
    events: Mapped[list[EncodedEvent]] = mapped_column(JSONB)


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (CheckConstraint("winner_slot BETWEEN 1 AND 4", name="winner_slot_range"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    width: Mapped[int] = mapped_column(SmallInteger)
    height: Mapped[int] = mapped_column(SmallInteger)
    duration_ticks: Mapped[int]
    winner_slot: Mapped[int | None] = mapped_column(SmallInteger)  # 引き分けは None
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    players: Mapped[list[MatchPlayer]] = relationship(
        cascade="all, delete-orphan", order_by=MatchPlayer.slot
    )

    replay: Mapped[MatchReplay | None] = relationship(cascade="all, delete-orphan")


class RefreshToken(Base):
    """長期ログイン用のリフレッシュトークン. 平文は保存せず、SHA-256のハッシュだけを持つ."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Admin(Base):
    """運営の管理者. プレイヤー（users）とは完全に分ける."""

    __tablename__ = "admins"
    __table_args__ = (CheckConstraint("role IN ('viewer', 'operator', 'admin')", name="role"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    password_hash: Mapped[str] = mapped_column(String(255))  # Argon2id
    totp_secret: Mapped[str] = mapped_column(String(255))  # 暗号化して保存する
    last_totp_step: Mapped[int | None] = mapped_column(BigInteger)  # 同じコードの再利用を防ぐ
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminSession(Base):
    """管理者のログインセッション. すぐに失効できるよう、JWTではなくDBで管理する."""

    __tablename__ = "admin_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("admins.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AdminAuditLog(Base):
    """管理者の操作の記録. 追記だけを許し、更新と削除はDBのトリガーで禁止する."""

    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admins.id"), index=True)
    username: Mapped[str | None] = mapped_column(String(32))  # 操作した時点の名前
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str | None] = mapped_column(String(128))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    ip: Mapped[str] = mapped_column(String(64))
