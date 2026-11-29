import pytest
from fastapi.testclient import TestClient

from game_server.config import Settings
from game_server.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_guest_login_then_me_returns_same_user(client: TestClient) -> None:
    res = client.post("/api/auth/guest", json={"nickname": "Ko1"})
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer"

    me = client.get("/api/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json() == body["user"]


def test_nickname_is_normalized(client: TestClient) -> None:
    res = client.post("/api/auth/guest", json={"nickname": "  Ｋｏ１  "})
    assert res.status_code == 201
    assert res.json()["user"]["nickname"] == "Ko1"


@pytest.mark.parametrize(
    "nickname",
    ["", "   ", "a" * 17, "ko\n1", "\u202eevil"],  # 空・空白のみ・長すぎ・改行・RLO
)
def test_invalid_nickname_is_rejected(client: TestClient, nickname: str) -> None:
    assert client.post("/api/auth/guest", json={"nickname": nickname}).status_code == 422


def test_me_without_token_returns_401(client: TestClient) -> None:
    res = client.get("/api/me")
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


def test_me_with_invalid_token_returns_401(client: TestClient) -> None:
    res = client.get("/api/me", headers={"Authorization": "Bearer broken"})
    assert res.status_code == 401
