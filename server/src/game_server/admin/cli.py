"""管理者アカウントの作成と無効化（サーバー上で実行する. APIからは作れない）.

python -m game_server.admin.cli create <ユーザー名> --role admin
python -m game_server.admin.cli disable <ユーザー名>
"""

import argparse
import asyncio
import re
import sys
import uuid
from datetime import UTC, datetime
from getpass import getpass

import pyotp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.admin import audit, service
from game_server.admin.roles import Role
from game_server.admin.security import (
    MIN_PASSWORD_LENGTH,
    TotpCipher,
    hash_password,
    match_totp_step,
)
from game_server.config import Settings, get_settings
from game_server.db.engine import create_db_engine, create_sessionmaker
from game_server.db.models import Admin

USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,32}")


class CliError(Exception):
    """利用者に見せるエラー."""


async def _find(session: AsyncSession, username: str) -> Admin | None:
    admin: Admin | None = await session.scalar(select(Admin).where(Admin.username == username))
    return admin


def _prompt_credentials(username: str) -> tuple[str, str]:
    """パスワードと2要素認証を、端末で対話しながら設定する."""
    password = getpass(f"パスワード（{MIN_PASSWORD_LENGTH}文字以上）: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CliError(f"パスワードは{MIN_PASSWORD_LENGTH}文字以上にしてください")
    if getpass("もう一度入力してください: ") != password:
        raise CliError("パスワードが一致しません")

    totp_secret = pyotp.random_base32()
    print("\n認証アプリ（Google Authenticatorなど）に、次のキーを登録してください")
    print(f"  アカウント名: Territory Battle ({username})")
    print(f"  キー: {totp_secret}（時間ベース）\n")
    code = input("認証アプリに表示された6桁のコード: ").strip()
    if match_totp_step(totp_secret, code, datetime.now(UTC)) is None:
        raise CliError("コードが正しくありません。最初からやり直してください")
    return password, totp_secret


async def create(session: AsyncSession, settings: Settings, username: str, role: Role) -> None:
    if not USERNAME_PATTERN.fullmatch(username):
        raise CliError("ユーザー名は、英小文字・数字・_ の3〜32文字にしてください")
    if await _find(session, username) is not None:
        raise CliError(f"「{username}」はすでに存在します")

    password, totp_secret = _prompt_credentials(username)
    admin = Admin(
        id=uuid.uuid4(),
        username=username,
        role=role.value,
        password_hash=hash_password(password),
        totp_secret=TotpCipher(settings.jwt_secret.get_secret_value()).encrypt(totp_secret),
    )
    session.add(admin)
    await session.flush()
    audit.record(
        session, "admin_created", admin=None, ip="cli", target=username, detail={"role": role.value}
    )
    print(f"管理者「{username}」（{role.value}）を作成しました")


async def disable(session: AsyncSession, username: str) -> None:
    admin = await _find(session, username)
    if admin is None:
        raise CliError(f"「{username}」は存在しません")
    await service.disable(session, admin.id)
    audit.record(session, "admin_disabled", admin=None, ip="cli", target=username)
    print(f"管理者「{username}」を無効にし、ログイン中のセッションを切りました")


async def run(args: argparse.Namespace, settings: Settings) -> None:
    engine = create_db_engine(settings)
    try:
        async with create_sessionmaker(engine).begin() as session:
            if args.command == "create":
                await create(session, settings, args.username, Role(args.role))
            else:
                await disable(session, args.username)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m game_server.admin.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create_parser = commands.add_parser("create", help="管理者を作る")
    create_parser.add_argument("username")
    create_parser.add_argument("--role", choices=[r.value for r in Role], default=Role.VIEWER.value)
    disable_parser = commands.add_parser("disable", help="管理者を無効にする")
    disable_parser.add_argument("username")
    try:
        asyncio.run(run(parser.parse_args(argv), get_settings()))
    except CliError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
