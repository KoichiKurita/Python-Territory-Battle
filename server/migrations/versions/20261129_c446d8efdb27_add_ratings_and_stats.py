"""add ratings and stats

Revision ID: c446d8efdb27
Revises: 9bf9e2697fef
Create Date: 2026-11-29 16:18:50.727063

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c446d8efdb27"
down_revision: str | Sequence[str] | None = "9bf9e2697fef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1) 列を追加する（既存のユーザーは server_default の値で初期化される）
    op.add_column(
        "users",
        sa.Column("rating", sa.Integer(), server_default=sa.text("1500"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("games_played", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("wins", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("match_players", sa.Column("rating_before", sa.Integer(), nullable=True))
    op.add_column("match_players", sa.Column("rating_after", sa.Integer(), nullable=True))

    # 2) 既存データを移行する
    #    導入前の試合の参加者は初期レーティングのまま扱い、対戦数と勝利数は集計し直す
    op.execute(
        "UPDATE match_players SET rating_before = 1500, rating_after = 1500 WHERE NOT is_bot"
    )
    op.execute(
        """
        UPDATE users AS u
        SET games_played = s.games, wins = s.wins
        FROM (
            SELECT p.user_id,
                   count(*) AS games,
                   count(*) FILTER (WHERE m.winner_slot = p.slot) AS wins
            FROM match_players AS p
            JOIN matches AS m ON m.id = p.match_id
            WHERE p.user_id IS NOT NULL
            GROUP BY p.user_id
        ) AS s
        WHERE u.id = s.user_id
        """
    )

    # 3) データをそろえてから制約を付ける
    op.create_check_constraint(
        op.f("ck_users_games_played_non_negative"), "users", "games_played >= 0"
    )
    op.create_check_constraint(
        op.f("ck_users_wins_range"), "users", "wins BETWEEN 0 AND games_played"
    )
    op.create_check_constraint(
        op.f("ck_match_players_bot_has_no_rating"),
        "match_players",
        "(is_bot AND rating_before IS NULL AND rating_after IS NULL)"
        " OR (NOT is_bot AND rating_before IS NOT NULL AND rating_after IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_match_players_bot_has_no_rating"), "match_players", type_="check")
    op.drop_constraint(op.f("ck_users_wins_range"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_games_played_non_negative"), "users", type_="check")
    op.drop_column("match_players", "rating_after")
    op.drop_column("match_players", "rating_before")
    op.drop_column("users", "wins")
    op.drop_column("users", "games_played")
    op.drop_column("users", "rating")
