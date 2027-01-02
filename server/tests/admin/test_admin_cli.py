"""管理者CLIのテスト."""

import re

import pyotp
import pytest

from game_server.admin import cli
from game_server.config import Settings

pytestmark = pytest.mark.usefixtures("db_env")


@pytest.fixture(autouse=True)
def _use_test_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_settings() はキャッシュされるため、テスト用DBを向いた設定に差し替える."""
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))


def answer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], password: str
) -> None:
    """パスワードと、画面に表示されたキーから計算したコードを入力する."""

    def enter_code(_: str) -> str:
        found = re.search(r"キー: ([A-Z2-7]+)", capsys.readouterr().out)
        assert found is not None
        return pyotp.TOTP(found.group(1)).now()

    monkeypatch.setattr(cli, "getpass", lambda _: password)
    monkeypatch.setattr("builtins.input", enter_code)


def test_create_and_disable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer(monkeypatch, capsys, "correct horse battery")

    assert cli.main(["create", "boss", "--role", "admin"]) == 0
    assert cli.main(["create", "boss"]) == 1
    assert "すでに存在します" in capsys.readouterr().err
    assert cli.main(["disable", "boss"]) == 0
    assert cli.main(["disable", "nobody"]) == 1


@pytest.mark.parametrize(
    ("username", "password"), [("Boss!", "correct horse battery"), ("boss", "short")]
)
def test_rejects_invalid_input(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    username: str,
    password: str,
) -> None:
    answer(monkeypatch, capsys, password)

    assert cli.main(["create", username]) == 1
