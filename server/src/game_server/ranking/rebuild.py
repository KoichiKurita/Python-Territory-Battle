"""DBの内容からランキング（Redis）を作り直す. 使い方: make rebuild-ranking."""

import asyncio

from sqlalchemy import select

from game_server.config import Settings, get_settings
from game_server.db.cache import create_redis
from game_server.db.engine import create_db_engine, create_sessionmaker
from game_server.db.models import User
from game_server.ranking.leaderboard import Leaderboard
from game_server.ranking.types import RatingUpdate


async def rebuild(settings: Settings) -> int:
    engine = create_db_engine(settings)
    redis = create_redis(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            rows = await session.execute(
                select(User.id, User.nickname, User.rating).where(User.games_played > 0)
            )
            updates = [RatingUpdate(row.id, row.nickname, row.rating) for row in rows]
        await Leaderboard(redis).rebuild(updates)
        return len(updates)
    finally:
        await redis.aclose()
        await engine.dispose()


def main() -> None:
    count = asyncio.run(rebuild(get_settings()))
    print(f"{count} 人分のランキングを再構築しました")


if __name__ == "__main__":
    main()
