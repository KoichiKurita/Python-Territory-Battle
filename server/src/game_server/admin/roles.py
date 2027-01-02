"""管理者の権限. 上位の権限は、下位の権限でできることをすべて含む."""

from enum import StrEnum


class Role(StrEnum):
    VIEWER = "viewer"  # 閲覧だけ
    OPERATOR = "operator"  # ユーザー対応・お知らせの配信
    ADMIN = "admin"  # 監査ログの閲覧を含むすべて

    def allows(self, required: Role) -> bool:
        ranks = list(Role)
        return ranks.index(self) >= ranks.index(required)
