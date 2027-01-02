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


async def enforce(request: Request, rule: Rule, key: str) -> None:
    """1回分を消費し、上限を超えていたら429を返す."""
    limiter = request.app.state.rate_limiter
    if not isinstance(limiter, RateLimiter):
        raise RuntimeError("アプリにレート制限が登録されていません")
    retry_after = await limiter.retry_after(rule, key)
    if retry_after > 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="リクエストが多すぎます。しばらく待ってからお試しください",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit(rule: Rule) -> Callable[[Request], Awaitable[None]]:
    """エンドポイントの dependencies に付ける. 接続元のIPごとに制限する."""

    async def check(request: Request) -> None:
        host = request.client.host if request.client else "unknown"
        await enforce(request, rule, client_key(host))

    return check
