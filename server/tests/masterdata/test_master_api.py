from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from game_server.config import Settings
from game_server.main import create_app
from game_server.masterdata.router import public_master
from game_server.masterdata.schema import JST, Gacha, GachaEntry, Item, MasterData, Rarity
from game_server.session.lobby import Lobby

START = datetime(2027, 1, 1, tzinfo=JST)
END = START + timedelta(days=7)
MASTER = MasterData(
    items=(Item(id="crown", name="クラウン", rarity=Rarity.SR, shape="crown"),),
    gachas=(Gacha(id="event", name="期間限定", cost=100, pity=50, starts_at=START, ends_at=END),),
    gacha_entries=(GachaEntry(gacha_id="event", item_id="crown", weight=10_000),),
)


def test_unreleased_gacha_and_items_are_hidden() -> None:
    before = public_master(MASTER, START - timedelta(seconds=1))
    assert (before.items, before.gachas) == ([], [])

    during = public_master(MASTER, START)
    assert [g.id for g in during.gachas] == ["event"]
    assert during.gachas[0].rates[0].percent == 100

    after = public_master(MASTER, END)
    assert after.gachas == []
    assert [i.id for i in after.items] == ["crown"]  # 手に入れた人の表示に使うため残す


def test_master_api_supports_etag() -> None:
    client = TestClient(create_app(Settings(_env_file=None), lobby=Lobby()))
    res = client.get("/api/master")
    assert res.status_code == 200
    rates = res.json()["gachas"][0]["rates"]
    assert round(sum(r["percent"] for r in rates), 6) == 100

    etag = res.headers["ETag"]
    assert client.get("/api/master", headers={"If-None-Match": etag}).status_code == 304
    compressed = etag[:-1] + '-gzip"'
    assert client.get("/api/master", headers={"If-None-Match": compressed}).status_code == 304
    assert client.get("/api/master", headers={"If-None-Match": '"old"'}).status_code == 200
