"""Redisクライアントの生成."""

from redis.asyncio import Redis

from game_server.config import Settings


def create_redis(settings: Settings) -> Redis:
    """クライアントを作る. 実際に接続するのは最初にコマンドを送ったとき."""
    return Redis.from_url(
        str(settings.redis_url),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
