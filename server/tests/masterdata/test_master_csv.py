import shutil
from datetime import datetime
from pathlib import Path

import pytest

from game_server.masterdata.build import CSV_DIR, main
from game_server.masterdata.loader import MasterDataError, load_csv
from game_server.masterdata.schema import JST


@pytest.fixture
def csv_dir(tmp_path: Path) -> Path:
    """本物のCSVのコピー. テストごとに書き換えて使う."""
    return Path(shutil.copytree(CSV_DIR, tmp_path / "masterdata"))


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def problems(csv_dir: Path) -> list[str]:
    with pytest.raises(MasterDataError) as e:
        load_csv(csv_dir)
    return [str(p) for p in e.value.problems]


def test_real_csv_is_valid() -> None:
    assert load_csv(CSV_DIR).items


def test_all_row_errors_are_reported_with_line_numbers(csv_dir: Path) -> None:
    edit(csv_dir / "items.csv", "marker_circle,まる,N", "Marker-1,まる,SSR")
    edit(csv_dir / "gachas.csv", ",100,50,", ",百,0,")
    found = problems(csv_dir)
    assert len(found) == 4
    assert [p.split(": ")[0] for p in found] == ["gachas.csv:2"] * 2 + ["items.csv:2"] * 2
    assert "cost が「百」です。整数で入力してください" in found[0]


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        ("items.csv", "marker_ring,", "marker_circle,", "重複しています"),
        ("items.csv", "id,name", "id,title", "見出しは"),
        ("items.csv", "まる,N,circle", "まる,N", "列の数"),
        ("items.csv", "まる", "", "空欄にはできません"),
        ("gacha_entries.csv", "marker_bolt,200", "marker_bolt,201", "合計が 10001"),
        ("gachas.csv", "2027-01-01 00:00,", "元日,", "日時は"),
        ("gachas.csv", "00:00,", "00:00,2026-12-31 23:59", "開始日時より後"),
        ("gacha_entries.csv", "marker_star", "marker_sun", "items.csv にありません"),
        (
            "gacha_entries.csv",
            "standard,marker_star",
            "event,marker_star",
            "gachas.csv にありません",
        ),
    ],
)
def test_mistakes_are_explained(
    csv_dir: Path, file: str, old: str, new: str, expected: str
) -> None:
    edit(csv_dir / file, old, new)
    assert any(expected in p for p in problems(csv_dir))


def test_gacha_without_sr_is_rejected(csv_dir: Path) -> None:
    text = (csv_dir / "items.csv").read_text(encoding="utf-8")
    (csv_dir / "items.csv").write_text(text.replace(",SR,", ",R,"), encoding="utf-8")
    assert any("SRがありません" in p for p in problems(csv_dir))


def test_csv_saved_by_excel_is_accepted(csv_dir: Path) -> None:
    path = csv_dir / "gachas.csv"
    text = path.read_text(encoding="utf-8").replace("2027-01-01 00:00", "2027/1/1 0:00")
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8-sig"))
    [gacha] = load_csv(csv_dir).gachas
    assert gacha.starts_at == datetime(2027, 1, 1, tzinfo=JST)


def test_shift_jis_is_explained(csv_dir: Path) -> None:
    path = csv_dir / "items.csv"
    path.write_bytes(path.read_text(encoding="utf-8").encode("cp932"))
    assert problems(csv_dir) == ["items.csv:1: 文字コードをUTF-8にして保存してください"]


def test_check_detects_stale_json(csv_dir: Path, tmp_path: Path) -> None:
    output = tmp_path / "master.json"
    assert main(["--check"], csv_dir, output) == 1
    assert main([], csv_dir, output) == 0
    assert main(["--check"], csv_dir, output) == 0
    edit(csv_dir / "items.csv", "まる", "丸")
    assert main(["--check"], csv_dir, output) == 1


def test_broken_csv_does_not_overwrite_json(csv_dir: Path, tmp_path: Path) -> None:
    output = tmp_path / "master.json"
    output.write_text("previous", encoding="utf-8")
    edit(csv_dir / "items.csv", ",N,", ",X,")
    assert main([], csv_dir, output) == 1
    assert output.read_text(encoding="utf-8") == "previous"
