from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from game_server.auth.router import REFRESH_COOKIE
from game_server.config import Settings
from game_server.main import create_app
from game_server.session.lobby import Lobby

# ゲストログインでユーザーをDBに登録するため、テスト用DBを使う
pytestmark = pytest.mark.usefixtures("db_env")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(_env_file=None), lobby=Lobby())) as c:
        yield c


def login(client: TestClient, nickname: str = "Ko1") -> dict[str, Any]:
    res = client.post("/api/auth/guest", json={"nickname": nickname})
    assert res.status_code == 201
    body: dict[str, Any] = res.json()
    return body


def bearer(body: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_guest_login_then_me_returns_same_user(client: TestClient) -> None:
    body = login(client)
    assert body["token_type"] == "bearer"
    me = client.get("/api/me", headers=bearer(body))
    assert me.status_code == 200
    assert me.json() == body["user"]


def test_nickname_is_normalized(client: TestClient) -> None:
    assert login(client, "  Ｋｏ１  ")["user"]["nickname"] == "Ko1"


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
    assert client.get("/api/me", headers={"Authorization": "Bearer broken"}).status_code == 401


def test_guest_login_sets_protected_refresh_cookie(client: TestClient) -> None:
    res = client.post("/api/auth/guest", json={"nickname": "Ko1"})
    cookie = res.headers["set-cookie"].lower()
    assert f"{REFRESH_COOKIE}=" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/auth" in cookie


def test_refresh_keeps_same_user_and_rotates_cookie(client: TestClient) -> None:
    body = login(client)
    old_cookie = client.cookies.get(REFRESH_COOKIE)

    res = client.post("/api/auth/refresh")

    assert res.status_code == 200
    assert res.json()["user"] == body["user"]  # 再読み込みしても同じユーザー
    assert client.cookies.get(REFRESH_COOKIE) != old_cookie  # 使い捨てで交換される


def test_refresh_without_cookie_returns_401(client: TestClient) -> None:
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_then_refresh_fails(client: TestClient) -> None:
    login(client)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401


def test_update_nickname_is_kept_after_refresh(client: TestClient) -> None:
    body = login(client, "old")
    res = client.patch("/api/me", json={"nickname": "new"}, headers=bearer(body))
    assert res.status_code == 200
    assert res.json()["user"]["nickname"] == "new"
    assert client.post("/api/auth/refresh").json()["user"]["nickname"] == "new"
