"""アプリケーション設定（環境変数・リポジトリ直下の .env から読み込む）."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# server/src/game_server/config.py → リポジトリ直下
_REPO_ROOT = Path(__file__).resolve().parents[3]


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

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    """設定をプロセス内で1回だけ読み込む."""
    return Settings()
