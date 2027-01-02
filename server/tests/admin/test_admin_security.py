"""パスワード・TOTP・権限のテスト."""

from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from cryptography.fernet import InvalidToken

from game_server.admin.roles import Role
from game_server.admin.security import (
    TotpCipher,
    hash_password,
    match_totp_step,
    verify_password,
)

NOW = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)


@pytest.mark.anyio
async def test_password_is_hashed_with_argon2id() -> None:
    hashed = hash_password("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert await verify_password(hashed, "correct horse battery")
    assert not await verify_password(hashed, "wrong")


@pytest.mark.anyio
async def test_unknown_user_never_matches() -> None:
    assert not await verify_password(None, "dummy")


def test_totp_secret_is_encrypted_with_key_derived_from_secret() -> None:
    encrypted = TotpCipher("a" * 32).encrypt("JBSWY3DPEHPK3PXP")

    assert "JBSWY3DPEHPK3PXP" not in encrypted
    assert TotpCipher("a" * 32).decrypt(encrypted) == "JBSWY3DPEHPK3PXP"
    with pytest.raises(InvalidToken):
        TotpCipher("b" * 32).decrypt(encrypted)


@pytest.mark.parametrize(("offset", "accepted"), [(-60, False), (-30, True), (0, True), (30, True)])
def test_totp_allows_one_step_of_clock_drift(offset: int, accepted: bool) -> None:
    secret = pyotp.random_base32()
    code = pyotp.TOTP(secret).at(NOW + timedelta(seconds=offset))

    assert (match_totp_step(secret, code, NOW) is not None) is accepted


def test_higher_role_includes_lower_role() -> None:
    assert Role.ADMIN.allows(Role.VIEWER)
    assert Role.OPERATOR.allows(Role.OPERATOR)
    assert not Role.VIEWER.allows(Role.OPERATOR)
