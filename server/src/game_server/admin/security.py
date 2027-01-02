"""管理者のパスワードと2要素認証（TOTP）."""

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MIN_PASSWORD_LENGTH = 12
TOTP_STEP_SECONDS = 30

# OWASPの推奨値（Argon2id・メモリ19MiB）
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# 存在しないユーザーの照合に使う
_DUMMY_HASH = _hasher.hash("dummy")
# 1回ごとにメモリを使うため、同時に計算する数を絞る（大量のログイン試行でメモリ不足にしない）
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="argon2")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


async def verify_password(password_hash: str | None, password: str) -> bool:
    """password_hash が None（ユーザーが存在しない）でも、同じだけ時間をかけて False を返す.

    応答時間の違いから、ユーザー名が存在するかを推測されないようにする.
    """
    loop = asyncio.get_running_loop()
    target = password_hash or _DUMMY_HASH
    matched = await loop.run_in_executor(_pool, _verify, target, password)
    return matched and password_hash is not None


class TotpCipher:
    """TOTPの秘密鍵を暗号化してDBに保存する. 鍵は JWT_SECRET から用途別に導出する."""

    def __init__(self, secret: str) -> None:
        kdf = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"territory-battle/admin-totp")
        self._fernet = Fernet(base64.urlsafe_b64encode(kdf.derive(secret.encode())))

    def encrypt(self, totp_secret: str) -> str:
        return self._fernet.encrypt(totp_secret.encode()).decode()

    def decrypt(self, encrypted: str) -> str:
        return self._fernet.decrypt(encrypted.encode()).decode()


def match_totp_step(totp_secret: str, code: str, now: datetime) -> int | None:
    """コードが正しければ、そのコードの時間枠の番号を返す. 時計のずれを前後1枠まで許す."""
    totp = pyotp.TOTP(totp_secret, interval=TOTP_STEP_SECONDS)
    current = int(now.timestamp()) // TOTP_STEP_SECONDS
    for step in (current, current - 1, current + 1):
        if pyotp.utils.strings_equal(totp.generate_otp(step), code):
            return step
    return None
