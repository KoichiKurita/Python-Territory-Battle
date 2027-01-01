"""ビルド済みのマスターデータを読み込む."""

from functools import lru_cache
from pathlib import Path

from game_server.masterdata.schema import MasterData

MASTER_JSON = Path(__file__).with_name("master.json")


@lru_cache
def get_master() -> MasterData:
    """プロセス内で1回だけ読み込む. 更新はデプロイで反映する."""
    return MasterData.model_validate_json(MASTER_JSON.read_bytes())
