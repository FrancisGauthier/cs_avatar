"""Create persistent player rooms and seat assignments.

Revision ID: 0002_player_rooms
Revises: 0001_steam_auth
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_player_rooms"
down_revision: str | None = "0001_steam_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "room",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invite_id", sa.LargeBinary(length=16), nullable=False),
        sa.Column("leader_steam_id", sa.String(length=17), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "CLOSED",
                name="room_status",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
            server_default="ACTIVE",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_room_status",
        ),
        sa.CheckConstraint(
            "length(invite_id) = 16",
            name="ck_room_invite_id_length",
        ),
        sa.ForeignKeyConstraint(
            ["leader_steam_id"],
            ["steam_identity.steam_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_id"),
    )
    op.create_table(
        "room_member",
        sa.Column("room_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("steam_id", sa.String(length=17), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column("persona_name", sa.String(length=128), nullable=True),
        sa.Column("avatar_url", sa.String(length=2048), nullable=True),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "seat_number BETWEEN 1 AND 5",
            name="ck_room_member_seat_range",
        ),
        sa.CheckConstraint(
            "persona_name IS NULL OR length(persona_name) <= 128",
            name="ck_room_member_persona_name_length",
        ),
        sa.CheckConstraint(
            "avatar_url IS NULL OR length(avatar_url) <= 2048",
            name="ck_room_member_avatar_url_length",
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["steam_id"],
            ["steam_identity.steam_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("room_id", "steam_id"),
        sa.UniqueConstraint("room_id", "seat_number", name="uq_room_member_seat"),
    )


def downgrade() -> None:
    op.drop_table("room_member")
    op.drop_table("room")
