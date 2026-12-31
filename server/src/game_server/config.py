"""アプリケーション設定（環境変数・リポジトリ直下の .env から読み込む）."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# server/src/game_server/config.py → リポジトリ直下
_REPO_ROOT = Path(__file__).resolve().parents[3]

# 開発専用の既定値. 本番でこの値のままだと起動時にエラーにする
_DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me"  # noqa: S105


class Settings(BaseSettings):
    """環境変数で上書き可能な設定値. 本番では .env を置かず環境変数で渡す."""

    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: PostgresDsn = PostgresDsn(
        "postgresql+asyncpg://game:change-me@localhost:5432/territory"
    )
    redis_url: RedisDsn = RedisDsn("redis://localhost:6379/0")

    jwt_secret: SecretStr = SecretStr(_DEV_JWT_SECRET)
    jwt_ttl_minutes: int = Field(default=60, ge=1, le=24 * 60)
    jwt_issuer: str = "territory-battle"
    jwt_audience: str = "territory-battle-client"
    refresh_ttl_days: int = Field(default=30, ge=1, le=365)
    bot_fill_seconds: float = Field(default=5.0, gt=0, le=60)
    rate_limit_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _require_strong_secret_in_production(self) -> Self:
        secret = self.jwt_secret.get_secret_value()
        if self.is_production and (secret == _DEV_JWT_SECRET or len(secret) < 32):
            raise ValueError("本番環境では32文字以上の JWT_SECRET を設定してください")
        return self


@lru_cache
def get_settings() -> Settings:
    """設定をプロセス内で1回だけ読み込む."""
    return Settings()
