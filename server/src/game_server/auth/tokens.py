"""JWTアクセストークンの発行と検証."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from game_server.auth.schemas import AuthUser

# 検証時に受け付けるアルゴリズムを固定する（alg: none などのすり替え攻撃を防ぐ）
_ALGORITHM = "HS256"
_REQUIRED_CLAIMS = ["sub", "nick", "iss", "aud", "iat", "exp"]


class InvalidTokenError(Exception):
    """トークンが不正・改ざん・期限切れのいずれか. 理由は外部に出さない."""


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TokenService:
    def __init__(
        self,
        *,
        secret: str,
        ttl: timedelta,
        issuer: str,
        audience: str,
        now: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._secret = secret
        self._ttl = ttl
        self._issuer = issuer
        self._audience = audience
        self._now = now  # テストで時計を差し替えられるようにする

    def issue(self, user: AuthUser) -> tuple[str, int]:
        """アクセストークンと有効秒数を返す."""
        issued_at = self._now()
        claims: dict[str, Any] = {
            "sub": str(user.id),
            "nick": user.nickname,
            "iss": self._issuer,
            "aud": self._audience,
            "iat": issued_at,
            "exp": issued_at + self._ttl,
            "jti": uuid.uuid4().hex,
        }
        token = jwt.encode(claims, self._secret, algorithm=_ALGORITHM)
        return token, int(self._ttl.total_seconds())

    def verify(self, token: str) -> AuthUser:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[_ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": _REQUIRED_CLAIMS},
            )
            return AuthUser(id=uuid.UUID(claims["sub"]), nickname=claims["nick"])
        except (jwt.InvalidTokenError, KeyError, ValueError) as e:
            raise InvalidTokenError from e
