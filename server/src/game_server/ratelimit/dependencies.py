"""レート制限の FastAPI 依存関係."""

from collections.abc import Awaitable, Callable
from ipaddress import IPv6Address, ip_address, ip_network

from fastapi import HTTPException, Request, status

from game_server.ratelimit.limiter import RateLimiter, Rule


def client_key(host: str) -> str:
    """制限の単位. IPv6は1人が大量のアドレスを使えるため、/64 でまとめる."""
    try:
        address = ip_address(host)
    except ValueError:
        return host
    if not isinstance(address, IPv6Address):
        return str(address)
    if address.ipv4_mapped is not None:
        return str(address.ipv4_mapped)
    return str(ip_network((address, 64), strict=False))


def rate_limit(rule: Rule) -> Callable[[Request], Awaitable[None]]:
    """エンドポイントの dependencies に付ける. 上限を超えたら429を返す."""

    async def check(request: Request) -> None:
        limiter = request.app.state.rate_limiter
        if not isinstance(limiter, RateLimiter):
            raise RuntimeError("アプリにレート制限が登録されていません")
        host = request.client.host if request.client else "unknown"
        retry_after = await limiter.retry_after(rule, client_key(host))
        if retry_after > 0:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail="リクエストが多すぎます。しばらく待ってからお試しください",
                headers={"Retry-After": str(retry_after)},
            )

    return check
