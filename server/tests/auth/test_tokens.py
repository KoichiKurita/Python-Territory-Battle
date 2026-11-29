import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from game_server.auth.schemas import AuthUser
from game_server.auth.tokens import InvalidTokenError, TokenService

SECRET = "test-secret-" + "x" * 32
USER = AuthUser(id=uuid.uuid4(), nickname="ko1")


def make_service(*, secret: str = SECRET, audience: str = "client") -> TokenService:
    return TokenService(secret=secret, ttl=timedelta(minutes=60), issuer="game", audience=audience)


def test_issued_token_can_be_verified() -> None:
    service = make_service()
    token, expires_in = service.issue(USER)
    assert service.verify(token) == USER
    assert expires_in == 3600


def test_expired_token_is_rejected() -> None:
    two_hours_ago = datetime.now(UTC) - timedelta(hours=2)
    issuer = TokenService(
        secret=SECRET,
        ttl=timedelta(minutes=60),
        issuer="game",
        audience="client",
        now=lambda: two_hours_ago,
    )
    token, _ = issuer.issue(USER)
    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_token_signed_with_other_secret_is_rejected() -> None:
    token, _ = make_service(secret="other-secret-" + "y" * 32).issue(USER)
    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_token_for_other_audience_is_rejected() -> None:
    token, _ = make_service(audience="admin").issue(USER)
    with pytest.raises(InvalidTokenError):
        make_service().verify(token)


def test_alg_none_token_is_rejected() -> None:
    # 署名なしトークンを受け付けないこと（アルゴリズムすり替え攻撃）
    now = datetime.now(UTC)
    claims = {
        "sub": str(USER.id),
        "nick": USER.nickname,
        "iss": "game",
        "aud": "client",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    forged = jwt.encode(claims, "", algorithm="none")
    with pytest.raises(InvalidTokenError):
        make_service().verify(forged)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(InvalidTokenError):
        make_service().verify("not-a-jwt")
