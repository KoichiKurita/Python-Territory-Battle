"""管理者API・セッション・監査ログのテスト."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.admin import service
from game_server.admin.roles import Role
from game_server.admin.router import LOGIN_IP_RULE
from game_server.admin.security import TotpCipher, hash_password
from game_server.admin.service import IDLE_TIMEOUT, SESSION_LIFETIME, AdminAuth
from game_server.config import Settings
from game_server.db.models import Admin, AdminAuditLog
from game_server.main import create_app
from game_server.ratelimit.limiter import RateLimiter

PASSWORD = "correct horse battery"
TOTP_SECRET = pyotp.random_base32()

pytestmark = pytest.mark.usefixtures("db_env")


def make_admin(role: Role = Role.ADMIN, username: str = "boss") -> Admin:
    cipher = TotpCipher(Settings(_env_file=None).jwt_secret.get_secret_value())
    return Admin(
        id=uuid.uuid4(),
        username=username,
        role=role.value,
        password_hash=hash_password(PASSWORD),
        totp_secret=cipher.encrypt(TOTP_SECRET),
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(_env_file=None))) as test_client:
        yield test_client


def add_admin(client: TestClient, role: Role = Role.ADMIN) -> None:
    async def save() -> None:
        async with client.app.state.sessionmaker.begin() as session:  # type: ignore[attr-defined]
            session.add(make_admin(role))

    assert client.portal is not None
    client.portal.call(save)


def login(client: TestClient, password: str = PASSWORD, username: str = "boss") -> Response:
    body = {"username": username, "password": password, "code": pyotp.TOTP(TOTP_SECRET).now()}
    return client.post("/api/admin/login", json=body)


def test_login_logout_and_audit_log(client: TestClient) -> None:
    add_admin(client)

    assert login(client, password="wrong").status_code == 401
    response = login(client)
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api/admin" in cookie

    me = client.get("/api/admin/me")
    assert me.json()["username"] == "boss"
    assert me.headers["cache-control"] == "no-store"

    first = client.get("/api/admin/audit-logs", params={"limit": 1}).json()
    assert [e["action"] for e in first["entries"]] == ["login"]
    rest = client.get("/api/admin/audit-logs", params={"before": first["next_before"]}).json()
    assert [e["action"] for e in rest["entries"]] == ["login_failed"]
    assert rest["next_before"] is None

    assert client.post("/api/admin/logout").status_code == 204
    assert client.get("/api/admin/me").status_code == 401


def test_failure_does_not_tell_the_reason(client: TestClient) -> None:
    add_admin(client)

    wrong_password = login(client, password="wrong")
    unknown_user = login(client, username="nobody")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_same_code_cannot_be_used_twice(client: TestClient) -> None:
    add_admin(client)
    code = pyotp.TOTP(TOTP_SECRET).now()
    body = {"username": "boss", "password": PASSWORD, "code": code}

    assert client.post("/api/admin/login", json=body).status_code == 200
    assert client.post("/api/admin/login", json=body).status_code == 401


def test_viewer_cannot_read_audit_logs(client: TestClient) -> None:
    add_admin(client, Role.VIEWER)
    assert login(client).status_code == 200

    assert client.get("/api/admin/me").status_code == 200
    assert client.get("/api/admin/audit-logs").status_code == 403


def test_player_token_is_not_accepted(client: TestClient) -> None:
    token = client.post("/api/auth/guest", json={"nickname": "player"}).json()["access_token"]

    response = client.get("/api/admin/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


@pytest.mark.parametrize("site", ["same-site", "cross-site"])
def test_rejects_requests_from_other_sites(client: TestClient, site: str) -> None:
    add_admin(client)
    assert login(client).status_code == 200

    response = client.post("/api/admin/logout", headers={"Sec-Fetch-Site": site})

    assert response.status_code == 403
    assert client.get("/api/admin/me").status_code == 200  # ログアウトされていない


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


async def _login(
    db: async_sessionmaker[AsyncSession], clock: Clock
) -> tuple[uuid.UUID, str, TotpCipher]:
    cipher = TotpCipher(Settings(_env_file=None).jwt_secret.get_secret_value())
    admin = make_admin()
    async with db.begin() as session:
        session.add(admin)
    async with db() as session:
        code = pyotp.TOTP(TOTP_SECRET).at(clock.now)
        result = await AdminAuth(session, cipher, now=clock).login(
            "boss", PASSWORD, code, ip="192.0.2.1"
        )
    assert result is not None
    return admin.id, result[1], cipher


async def _is_logged_in(
    db: async_sessionmaker[AsyncSession], cipher: TotpCipher, clock: Clock, token: str
) -> bool:
    async with db() as session:
        return await AdminAuth(session, cipher, now=clock).authenticate(token) is not None


@pytest.mark.anyio
async def test_session_expires_when_idle(db_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    clock = Clock()
    _, token, cipher = await _login(db_sessionmaker, clock)

    clock.now += IDLE_TIMEOUT - timedelta(minutes=1)
    assert await _is_logged_in(db_sessionmaker, cipher, clock, token)
    clock.now += IDLE_TIMEOUT - timedelta(minutes=1)  # 操作したので延びている
    assert await _is_logged_in(db_sessionmaker, cipher, clock, token)
    clock.now += IDLE_TIMEOUT
    assert not await _is_logged_in(db_sessionmaker, cipher, clock, token)


@pytest.mark.anyio
async def test_session_expires_even_if_active(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    clock = Clock()
    _, token, cipher = await _login(db_sessionmaker, clock)
    deadline = clock.now + SESSION_LIFETIME

    while clock.now + timedelta(minutes=20) < deadline:
        clock.now += timedelta(minutes=20)
        assert await _is_logged_in(db_sessionmaker, cipher, clock, token)
    clock.now = deadline
    assert not await _is_logged_in(db_sessionmaker, cipher, clock, token)


@pytest.mark.anyio
async def test_disabling_admin_ends_sessions(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    clock = Clock()
    admin_id, token, cipher = await _login(db_sessionmaker, clock)

    async with db_sessionmaker.begin() as session:
        await service.disable(session, admin_id)

    assert not await _is_logged_in(db_sessionmaker, cipher, clock, token)
    clock.now += timedelta(minutes=5)
    code = pyotp.TOTP(TOTP_SECRET).at(clock.now)
    async with db_sessionmaker() as session:
        auth = AdminAuth(session, cipher, now=clock)
        assert await auth.login("boss", PASSWORD, code, ip="192.0.2.1") is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    "statement", ["UPDATE admin_audit_logs SET ip = 'x'", "DELETE FROM admin_audit_logs"]
)
async def test_audit_log_is_append_only(
    db_sessionmaker: async_sessionmaker[AsyncSession], statement: str
) -> None:
    await _login(db_sessionmaker, Clock())

    async with db_sessionmaker() as session:
        with pytest.raises(DBAPIError, match="append-only"):
            await session.execute(text(statement))
        await session.rollback()
        log = (await session.scalars(select(AdminAuditLog))).one()
    assert (log.action, log.username, log.ip) == ("login", "boss", "192.0.2.1")


def test_login_is_limited_and_denied_without_redis(client: TestClient) -> None:
    redis_server = FakeServer()
    client.app.state.rate_limiter = RateLimiter(  # type: ignore[attr-defined]
        FakeAsyncRedis(server=redis_server)
    )
    codes = [login(client, username=f"user{i}").status_code for i in range(6)]
    assert codes == [401] * LOGIN_IP_RULE.capacity + [429]

    redis_server.connected = False
    assert login(client).status_code == 429  # 総当たりを防げないときは、ログインさせない
