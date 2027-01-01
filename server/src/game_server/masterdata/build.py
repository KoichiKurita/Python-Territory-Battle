"""CSVを検証し、サーバーが読むJSONを作る.

make master        … 検証してJSONを更新する
make master-check  … 検証し、JSONがCSVと一致しているかだけを確かめる（CI用）
"""

import argparse
import sys
from pathlib import Path

from game_server.masterdata.loader import MasterDataError, load_csv
from game_server.masterdata.store import MASTER_JSON

# server/src/game_server/masterdata/build.py → リポジトリ直下
CSV_DIR = Path(__file__).resolve().parents[4] / "masterdata"


def main(argv: list[str] | None = None, csv_dir: Path = CSV_DIR, output: Path = MASTER_JSON) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="JSONを書き換えずに確認だけする")
    check_only = parser.parse_args(argv).check

    try:
        master = load_csv(csv_dir)
    except MasterDataError as e:
        print(f"マスターデータに {len(e.problems)} 件の誤りがあります", file=sys.stderr)
        print(e, file=sys.stderr)
        return 1

    content = master.model_dump_json(indent=2) + "\n"
    current = output.read_text(encoding="utf-8") if output.exists() else ""
    if content == current:
        print("マスターデータは最新です")
        return 0
    if check_only:
        print("JSONがCSVと一致していません。make master を実行してください", file=sys.stderr)
        return 1
    output.write_text(content, encoding="utf-8")
    print(f"{output.name} を更新しました（アイテム {len(master.items)} 件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
