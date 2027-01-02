"""管理者の操作の記録. 操作と同じトランザクションで保存し、記録のない操作を残さない."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from game_server.db.models import Admin, AdminAuditLog


def record(
    session: AsyncSession,
    action: str,
    *,
    admin: Admin | None,
    ip: str,
    target: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        AdminAuditLog(
            action=action,
            admin_id=admin.id if admin else None,
            username=admin.username if admin else None,
            ip=ip,
            target=target,
            detail=detail or {},
        )
    )
