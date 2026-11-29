import pytest
from fastapi.testclient import TestClient

from game_server.config import Settings
from game_server.main import create_app

STRONG_SECRET = "x" * 40


def _settings(**kwargs: str) -> Settings:
    # テストが手元の .env に左右されないよう、.env は読み込まない
    return Settings(_env_file=None, **kwargs)  # type: ignore[arg-type]


def test_production_hides_api_docs() -> None:
    client = TestClient(create_app(_settings(app_env="production", jwt_secret=STRONG_SECRET)))
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_development_exposes_api_docs() -> None:
    client = TestClient(create_app(_settings(app_env="development")))
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_env_var_overrides_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    assert _settings().app_env == "test"


def test_invalid_env_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValueError):
        _settings()


@pytest.mark.parametrize("secret", [None, "too-short"])
def test_production_requires_strong_jwt_secret(secret: str | None) -> None:
    kwargs = {"app_env": "production"} | ({"jwt_secret": secret} if secret else {})
    with pytest.raises(ValueError, match="JWT_SECRET"):
        _settings(**kwargs)


def test_production_accepts_strong_jwt_secret() -> None:
    assert _settings(app_env="production", jwt_secret=STRONG_SECRET).is_production
