"""動作確認用のWebSocketクライアント. ゲストログイン → 対戦 → 結果表示.

使い方（別ターミナルで make dev を起動しておく）:
    make play             # Botと対戦
    make play MODE=quick  # 2つのターミナルで5秒以内に実行すると、お互いに対戦する
"""

import asyncio
import itertools
import json
import os
import sys
import urllib.request

from websockets.asyncio.client import connect

API_URL = "http://127.0.0.1:8000/api/auth/guest"
WS_URL = "ws://127.0.0.1:8000/ws/play"


def guest_token(nickname: str) -> str:
    body = json.dumps({"nickname": nickname}).encode()
    request = urllib.request.Request(
        API_URL, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=5) as res:  # noqa: S310 固定のローカルURL
        return str(json.load(res)["access_token"])


async def main(mode: str) -> None:
    token = guest_token(f"cli-{os.getpid()}")
    directions = itertools.cycle(["down", "right", "up", "right"])
    seq = 0
    async with connect(WS_URL) as ws:
        await ws.send(json.dumps({"type": "auth", "token": token}))
        await ws.send(json.dumps({"type": "join", "mode": mode}))
        async for raw in ws:
            message = json.loads(raw)
            if message["type"] == "match_started":
                bots = [p["is_bot"] for p in message["players"]]
                print(f"match started: room={message['room_id']} you={message['you']} bots={bots}")
            elif message["type"] == "state" and message["tick"] % 40 == 0:
                direction = next(directions)
                await ws.send(json.dumps({"type": "input", "seq": seq, "direction": direction}))
                seq += 1
                print(f"tick {message['tick']:>4}  ack={message['last_seq']}")
            elif message["type"] == "match_ended":
                print(f"match ended: scores={message['scores']} winner={message['winner']}")
            elif message["type"] == "error":
                print(f"error: {message}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "bot"))
