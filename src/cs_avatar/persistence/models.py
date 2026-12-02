from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class ProfileStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class RoomStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class Base(DeclarativeBase):
    pass


class SteamIdentity(Base):
    __tablename__ = "steam_identity"

    steam_id: Mapped[str] = mapped_column(String(17), primary_key=True)
    sessions: Mapped[list["AuthSession"]] = relationship(back_populates="identity")


class OpenIDAttempt(Base):
    __tablename__ = "steam_openid_attempt"
    __table_args__ = (
        CheckConstraint(
            "expires_at > created_at",
            name="ck_steam_openid_attempt_expiry",
        ),
        UniqueConstraint(
            "provider_nonce_digest",
            name="uq_steam_openid_attempt_provider_nonce_digest",
        ),
    )

    state_digest: Mapped[bytes] = mapped_column(LargeBinary(32), primary_key=True)
    browser_binding_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    return_to: Mapped[str] = mapped_column(String(2048), nullable=False)
    provider_nonce_digest: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSession(Base):
    __tablename__ = "auth_session"
    __table_args__ = (
        CheckConstraint(
            "profile_status IN ('AVAILABLE', 'UNAVAILABLE')",
            name="ck_auth_session_profile_status",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_auth_session_expiry",
        ),
    )

    id_digest: Mapped[bytes] = mapped_column(LargeBinary(32), primary_key=True)
    steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    persona_name: Mapped[str | None] = mapped_column(String(128))
    avatar_url: Mapped[str | None] = mapped_column(String(2048))
    profile_status: Mapped[ProfileStatus] = mapped_column(
        SqlEnum(
            ProfileStatus,
            name="auth_session_profile_status",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    identity: Mapped[SteamIdentity] = relationship(back_populates="sessions")


class Room(Base):
    __tablename__ = "room"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_room_status",
        ),
        CheckConstraint("length(invite_id) = 16", name="ck_room_invite_id_length"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    invite_id: Mapped[bytes] = mapped_column(
        LargeBinary(16),
        nullable=False,
        unique=True,
    )
    leader_steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[RoomStatus] = mapped_column(
        SqlEnum(
            RoomStatus,
            name="room_status",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=RoomStatus.ACTIVE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    members: Mapped[list["RoomMember"]] = relationship(
        back_populates="room",
        cascade="all, delete-orphan",
    )


class RoomMember(Base):
    __tablename__ = "room_member"
    __table_args__ = (
        CheckConstraint(
            "seat_number BETWEEN 1 AND 5",
            name="ck_room_member_seat_range",
        ),
        CheckConstraint(
            "persona_name IS NULL OR length(persona_name) <= 128",
            name="ck_room_member_persona_name_length",
        ),
        CheckConstraint(
            "avatar_url IS NULL OR length(avatar_url) <= 2048",
            name="ck_room_member_avatar_url_length",
        ),
        UniqueConstraint("room_id", "seat_number", name="uq_room_member_seat"),
    )

    room_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("room.id", ondelete="CASCADE"),
        primary_key=True,
    )
    steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    seat_number: Mapped[int] = mapped_column(nullable=False)
    persona_name: Mapped[str | None] = mapped_column(String(128))
    avatar_url: Mapped[str | None] = mapped_column(String(2048))
    theme_name: Mapped[str | None] = mapped_column(String(128))
    theme_image_path: Mapped[str | None] = mapped_column(String(2048))
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    room: Mapped[Room] = relationship(back_populates="members")


class AvatarProposalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class AvatarVoteValue(StrEnum):
    YES = "YES"
    NO = "NO"


class RoomAvatarProposal(Base):
    __tablename__ = "room_avatar_proposal"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_room_avatar_proposal_status",
        ),
        CheckConstraint(
            "length(preset_id) BETWEEN 1 AND 64",
            name="ck_room_avatar_proposal_preset_id_length",
        ),
        CheckConstraint(
            "length(preset_name) BETWEEN 1 AND 80",
            name="ck_room_avatar_proposal_preset_name_length",
        ),
        CheckConstraint(
            "(status = 'PENDING' AND resolved_at IS NULL) OR "
            "(status != 'PENDING' AND resolved_at IS NOT NULL)",
            name="ck_room_avatar_proposal_resolution",
        ),
        Index(
            "uq_room_avatar_proposal_pending_room",
            "room_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
            sqlite_where=text("status = 'PENDING'"),
        ),
        Index(
            "ix_room_avatar_proposal_room_created",
            "room_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("room.id", ondelete="CASCADE"),
        nullable=False,
    )
    proposer_steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        nullable=False,
    )
    preset_id: Mapped[str] = mapped_column(String(64), nullable=False)
    preset_name: Mapped[str] = mapped_column(String(80), nullable=False)
    roles_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    status: Mapped[AvatarProposalStatus] = mapped_column(
        SqlEnum(
            AvatarProposalStatus,
            name="room_avatar_proposal_status",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=AvatarProposalStatus.PENDING,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    votes: Mapped[list["RoomAvatarVote"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
    )
    profile_outcomes: Mapped[list["ProfileUpdateOutcome"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
    )


class RoomAvatarVote(Base):
    __tablename__ = "room_avatar_vote"
    __table_args__ = (
        CheckConstraint(
            "seat_number BETWEEN 1 AND 5",
            name="ck_room_avatar_vote_seat_range",
        ),
        CheckConstraint(
            "vote IS NULL OR vote IN ('YES', 'NO')",
            name="ck_room_avatar_vote_value",
        ),
    )

    proposal_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("room_avatar_proposal.id", ondelete="CASCADE"),
        primary_key=True,
    )
    steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    seat_number: Mapped[int] = mapped_column(nullable=False)
    vote: Mapped[AvatarVoteValue | None] = mapped_column(
        SqlEnum(
            AvatarVoteValue,
            name="room_avatar_vote_value",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda enum: [item.value for item in enum],
        )
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    proposal: Mapped[RoomAvatarProposal] = relationship(back_populates="votes")


class ProfileUpdateOutcome(Base):
    __tablename__ = "room_avatar_profile_outcome"
    __table_args__ = (
        CheckConstraint(
            "status = 'UNAVAILABLE'",
            name="ck_room_avatar_profile_outcome_status",
        ),
        CheckConstraint(
            "message IS NULL OR length(message) <= 256",
            name="ck_room_avatar_profile_outcome_message_length",
        ),
    )

    proposal_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("room_avatar_proposal.id", ondelete="CASCADE"),
        primary_key=True,
    )
    steam_id: Mapped[str] = mapped_column(
        String(17),
        ForeignKey("steam_identity.steam_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNAVAILABLE",
    )
    message: Mapped[str | None] = mapped_column(String(256))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    proposal: Mapped[RoomAvatarProposal] = relationship(back_populates="profile_outcomes")
