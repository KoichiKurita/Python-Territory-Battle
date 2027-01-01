"""CSVを読み込んで検証する. 見つかった誤りは、最初の1件で止めずにすべて集めて報告する."""

import csv
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from game_server.masterdata.schema import (
    WEIGHT_TOTAL,
    Gacha,
    GachaEntry,
    Item,
    MasterData,
    Rarity,
)


@dataclass(frozen=True, slots=True)
class Problem:
    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


class MasterDataError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("\n".join(str(p) for p in problems))
        self.problems = problems


@dataclass(frozen=True, slots=True)
class _Located[T]:
    """検証済みの1行と、エラー表示のための行番号."""

    line: int
    row: T


def load_csv(directory: Path) -> MasterData:
    problems: list[Problem] = []
    items = _read(directory / "items.csv", Item, problems)
    gachas = _read(directory / "gachas.csv", Gacha, problems)
    entries = _read(directory / "gacha_entries.csv", GachaEntry, problems)
    if not problems:  # 1行ごとの誤りがあると、表をまたぐ検証は誤検知になるため後回しにする
        problems = [*_check_ids(items, gachas, entries), *_check_gachas(items, gachas, entries)]
    if problems:
        raise MasterDataError(sorted(problems, key=lambda p: (p.file, p.line)))
    return MasterData(
        items=tuple(i.row for i in items),
        gachas=tuple(g.row for g in gachas),
        gacha_entries=tuple(e.row for e in entries),
    )


def _read[T: BaseModel](path: Path, model: type[T], problems: list[Problem]) -> list[_Located[T]]:
    try:
        text = path.read_text(encoding="utf-8-sig")  # ExcelのCSVに付くBOMを取り除く
    except FileNotFoundError:
        problems.append(Problem(path.name, 1, "ファイルがありません"))
        return []
    except UnicodeDecodeError:
        problems.append(Problem(path.name, 1, "文字コードをUTF-8にして保存してください"))
        return []

    reader = csv.DictReader(text.splitlines())
    expected, actual = list(model.model_fields), list(reader.fieldnames or [])
    if set(expected) != set(actual) or len(expected) != len(actual):
        problems.append(Problem(path.name, 1, f"見出しは {','.join(expected)} にしてください"))
        return []

    rows: list[_Located[T]] = []
    for raw in reader:
        line = reader.line_num
        if None in raw or None in raw.values():
            problems.append(Problem(path.name, line, "列の数が見出しと合っていません"))
            continue
        try:
            rows.append(_Located(line, model.model_validate(raw)))
        except ValidationError as e:
            problems += [Problem(path.name, line, _describe(d)) for d in e.errors()]
    return rows


def _describe(error: ErrorDetails) -> str:
    """企画職にも分かる言葉でエラーを説明する."""
    ctx = error.get("ctx", {})
    match error["type"]:
        case "int_parsing" | "int_from_float":
            reason = "整数で入力してください"
        case "greater_than_equal":
            reason = f"{ctx['ge']} 以上にしてください"
        case "less_than_equal":
            reason = f"{ctx['le']} 以下にしてください"
        case "enum" | "literal_error":
            reason = f"次のどれかにしてください: {ctx['expected']}"
        case "string_too_short":
            reason = "空欄にはできません"
        case "string_too_long":
            reason = f"{ctx['max_length']} 文字以内にしてください"
        case "string_pattern_mismatch":
            reason = "英小文字で始め、英小文字・数字・_ だけを使ってください（40文字以内）"
        case kind if kind.startswith(("datetime", "timezone")):
            reason = "日時は 2027-01-01 00:00 の形で入力してください"
        case _:
            reason = error["msg"]
    return f"{error['loc'][0]} が「{error['input']}」です。{reason}"


def _check_ids(
    items: list[_Located[Item]],
    gachas: list[_Located[Gacha]],
    entries: list[_Located[GachaEntry]],
) -> Iterable[Problem]:
    yield from _duplicates("items.csv", [(i.line, i.row.id) for i in items])
    yield from _duplicates("gachas.csv", [(g.line, g.row.id) for g in gachas])
    yield from _duplicates(
        "gacha_entries.csv", [(e.line, f"{e.row.gacha_id} / {e.row.item_id}") for e in entries]
    )
    item_ids = {i.row.id for i in items}
    gacha_ids = {g.row.id for g in gachas}
    for e in entries:
        if e.row.item_id not in item_ids:
            message = f"item_id「{e.row.item_id}」は items.csv にありません"
            yield Problem("gacha_entries.csv", e.line, message)
        if e.row.gacha_id not in gacha_ids:
            message = f"gacha_id「{e.row.gacha_id}」は gachas.csv にありません"
            yield Problem("gacha_entries.csv", e.line, message)


def _duplicates(file: str, keys: list[tuple[int, str]]) -> Iterable[Problem]:
    counts = Counter(key for _, key in keys)
    seen: set[str] = set()
    for line, key in keys:
        if counts[key] > 1 and key in seen:
            yield Problem(file, line, f"「{key}」が重複しています")
        seen.add(key)


def _check_gachas(
    items: list[_Located[Item]],
    gachas: list[_Located[Gacha]],
    entries: list[_Located[GachaEntry]],
) -> Iterable[Problem]:
    rarity = {i.row.id: i.row.rarity for i in items}
    lineup: defaultdict[str, list[GachaEntry]] = defaultdict(list)
    for e in entries:
        lineup[e.row.gacha_id].append(e.row)

    for g in gachas:
        gacha, rows = g.row, lineup[g.row.id]
        total = sum(r.weight for r in rows)
        if total != WEIGHT_TOTAL:
            message = f"「{gacha.id}」の重みの合計が {total} です。{WEIGHT_TOTAL} にしてください"
            yield Problem("gachas.csv", g.line, message)
        if all(rarity.get(r.item_id) is not Rarity.SR for r in rows):
            message = f"「{gacha.id}」にSRがありません（天井で出すものがない）"
            yield Problem("gachas.csv", g.line, message)
        if gacha.ends_at is not None and gacha.ends_at <= gacha.starts_at:
            message = f"「{gacha.id}」の終了日時は、開始日時より後にしてください"
            yield Problem("gachas.csv", g.line, message)
