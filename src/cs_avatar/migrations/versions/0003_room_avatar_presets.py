"""Add room avatar proposals, votes, and presentation overrides.

Revision ID: 0003_room_avatar_presets
Revises: 0002_player_rooms
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_room_avatar_presets"
down_revision: str | None = "0002_player_rooms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("room_member", sa.Column("theme_name", sa.String(length=128)))
    op.add_column(
        "room_member",
        sa.Column("theme_image_path", sa.String(length=2048)),
    )

    op.create_table(
        "room_avatar_proposal",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("room_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("proposer_steam_id", sa.String(length=17), nullable=False),
        sa.Column("preset_id", sa.String(length=64), nullable=False),
        sa.Column("preset_name", sa.String(length=80), nullable=False),
        sa.Column("roles_snapshot", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "APPROVED",
                "REJECTED",
                "CANCELLED",
                name="room_avatar_proposal_status",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_room_avatar_proposal_status",
        ),
        sa.CheckConstraint(
            "length(preset_id) BETWEEN 1 AND 64",
            name="ck_room_avatar_proposal_preset_id_length",
        ),
        sa.CheckConstraint(
            "length(preset_name) BETWEEN 1 AND 80",
            name="ck_room_avatar_proposal_preset_name_length",
        ),
        sa.CheckConstraint(
            "(status = 'PENDING' AND resolved_at IS NULL) OR "
            "(status != 'PENDING' AND resolved_at IS NOT NULL)",
            name="ck_room_avatar_proposal_resolution",
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["room.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["proposer_steam_id"],
            ["steam_identity.steam_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_room_avatar_proposal_pending_room",
        "room_avatar_proposal",
        ["room_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
        sqlite_where=sa.text("status = 'PENDING'"),
    )
    op.create_index(
        "ix_room_avatar_proposal_room_created",
        "room_avatar_proposal",
        ["room_id", "created_at"],
    )

    op.create_table(
        "room_avatar_vote",
        sa.Column("proposal_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("steam_id", sa.String(length=17), nullable=False),
        sa.Column("seat_number", sa.Integer(), nullable=False),
        sa.Column(
            "vote",
            sa.Enum(
                "YES",
                "NO",
                name="room_avatar_vote_value",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "seat_number BETWEEN 1 AND 5",
            name="ck_room_avatar_vote_seat_range",
        ),
        sa.CheckConstraint(
            "vote IS NULL OR vote IN ('YES', 'NO')",
            name="ck_room_avatar_vote_value",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["room_avatar_proposal.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["steam_id"],
            ["steam_identity.steam_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("proposal_id", "steam_id"),
    )

    op.create_table(
        "room_avatar_profile_outcome",
        sa.Column("proposal_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("steam_id", sa.String(length=17), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="UNAVAILABLE",
        ),
        sa.Column("message", sa.String(length=256), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status = 'UNAVAILABLE'",
            name="ck_room_avatar_profile_outcome_status",
        ),
        sa.CheckConstraint(
            "message IS NULL OR length(message) <= 256",
            name="ck_room_avatar_profile_outcome_message_length",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["room_avatar_proposal.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["steam_id"],
            ["steam_identity.steam_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("proposal_id", "steam_id"),
    )


def downgrade() -> None:
    op.drop_table("room_avatar_profile_outcome")
    op.drop_table("room_avatar_vote")
    op.drop_index(
        "ix_room_avatar_proposal_room_created",
        table_name="room_avatar_proposal",
    )
    op.drop_index(
        "uq_room_avatar_proposal_pending_room",
        table_name="room_avatar_proposal",
    )
    op.drop_table("room_avatar_proposal")
    op.drop_column("room_member", "theme_image_path")
    op.drop_column("room_member", "theme_name")
