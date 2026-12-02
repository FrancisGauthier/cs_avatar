import base64
import binascii
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from cs_avatar.config import Settings
from cs_avatar.persistence.models import (
    AuthSession,
    AvatarProposalStatus,
    AvatarVoteValue,
    ProfileUpdateOutcome,
    Room,
    RoomAvatarProposal,
    RoomAvatarVote,
    RoomMember,
    RoomStatus,
)
from cs_avatar.rooms.schemas import (
    AvatarAssignment,
    AvatarProposalView,
    AvatarVote,
    AvatarVoteRequest,
    CreateAvatarProposalRequest,
    JoinRoomRequest,
    Player,
    PresetCatalog,
    ProfileUpdateOutcomeView,
    RoomState,
)

PROFILE_UPDATE_UNAVAILABLE_MESSAGE = (
    "Steam profile updates are unavailable; this change only affects the room."
)


class RoomUnavailableError(Exception):
    pass


class NotRoomLeaderError(Exception):
    pass


class NotRoomMemberError(Exception):
    pass


class RoomFullError(Exception):
    pass


class PresetUnavailableError(Exception):
    pass


class ActiveAvatarProposalError(Exception):
    pass


class AvatarProposalUnavailableError(Exception):
    pass


class ProposalNotPendingError(Exception):
    pass


class NotAvatarElectorError(Exception):
    pass


@dataclass(frozen=True)
class RoomJoinResult:
    state: RoomState
    joined: bool
    cancelled_proposal: AvatarProposalView | None = None


@dataclass(frozen=True)
class RoomLeaveResult:
    steam_id: str
    persona_name: str | None
    seat_number: int
    leader_steam_id: str | None
    room_closed: bool
    cancelled_proposal: AvatarProposalView | None = None


def _invite_tag(invite_id: bytes, settings: Settings) -> bytes:
    secret = settings.session_secret.get_secret_value().encode("utf-8")
    return hmac.new(
        secret,
        b"cs-avatar-room-invite:v1:" + invite_id,
        hashlib.sha256,
    ).digest()[:16]


def _sign_invite(invite_id: bytes, settings: Settings) -> str:
    return base64.urlsafe_b64encode(invite_id + _invite_tag(invite_id, settings)).rstrip(
        b"="
    ).decode("ascii")


def _decode_invite(code: str, settings: Settings) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        raise RoomUnavailableError
    try:
        payload = base64.b64decode(code + "=", altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        raise RoomUnavailableError from None
    if (
        len(payload) != 32
        or not hmac.compare_digest(
            base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii"),
            code,
        )
        or not hmac.compare_digest(payload[16:], _invite_tag(payload[:16], settings))
    ):
        raise RoomUnavailableError
    return payload[:16]


async def _room_state(session: AsyncSession, room: Room) -> RoomState:
    members = sorted(room.members, key=lambda member: member.seat_number)
    latest_proposal = await session.scalar(
        select(RoomAvatarProposal)
        .where(RoomAvatarProposal.room_id == room.id)
        .order_by(RoomAvatarProposal.created_at.desc())
        .limit(1)
    )
    return RoomState(
        room_id=room.id,
        leader_steam_id=room.leader_steam_id,
        players=[
            Player(
                steam_id=member.steam_id,
                persona_name=member.persona_name,
                avatar_url=member.avatar_url,
                theme_name=member.theme_name,
                theme_image=member.theme_image_path,
                seat_number=member.seat_number,
                is_leader=member.steam_id == room.leader_steam_id,
            )
            for member in members
        ],
        avatar_proposal=(
            await _avatar_proposal_view(session, latest_proposal)
            if latest_proposal is not None
            else None
        ),
    )


async def create_room(session: AsyncSession, player: AuthSession) -> RoomState:
    invite_id = secrets.token_bytes(16)
    room = Room(
        invite_id=invite_id,
        leader_steam_id=player.steam_id,
        members=[
            RoomMember(
                steam_id=player.steam_id,
                seat_number=1,
                persona_name=player.persona_name,
                avatar_url=player.avatar_url,
            )
        ],
    )
    session.add(room)
    await session.commit()
    return await _room_state(session, room)


async def get_invite_url(
    session: AsyncSession,
    room_id: UUID,
    player: AuthSession,
    settings: Settings,
) -> str:
    room = await session.scalar(
        select(Room).where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
    )
    if room is None:
        raise RoomUnavailableError
    if room.leader_steam_id != player.steam_id:
        raise NotRoomLeaderError

    invite_code = _sign_invite(room.invite_id, settings)
    return f"{settings.public_app_origin.rstrip('/')}/r#{invite_code}"


async def join_room(
    session: AsyncSession,
    player: AuthSession,
    request: JoinRoomRequest,
    settings: Settings,
) -> RoomJoinResult:
    invite_id = _decode_invite(request.code, settings)
    room = await session.scalar(
        select(Room)
        .options(selectinload(Room.members))
        .where(
            Room.invite_id == invite_id,
            Room.status == RoomStatus.ACTIVE,
        )
        .with_for_update()
    )
    if room is None:
        raise RoomUnavailableError

    existing_member = next(
        (member for member in room.members if member.steam_id == player.steam_id),
        None,
    )
    if existing_member is not None:
        return RoomJoinResult(state=await _room_state(session, room), joined=False)

    occupied_seats = {member.seat_number for member in room.members}
    seat_number = next(
        (seat for seat in range(1, 6) if seat not in occupied_seats),
        None,
    )
    if seat_number is None:
        raise RoomFullError

    room.members.append(
        RoomMember(
            steam_id=player.steam_id,
            seat_number=seat_number,
            persona_name=player.persona_name,
            avatar_url=player.avatar_url,
        )
    )
    cancelled_proposal = await _cancel_pending_avatar_proposal(session, room.id)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing_room = await session.scalar(
            select(Room)
            .options(selectinload(Room.members))
            .where(Room.id == room.id, Room.status == RoomStatus.ACTIVE)
        )
        if existing_room is None:
            raise RoomUnavailableError from None
        if any(member.steam_id == player.steam_id for member in existing_room.members):
            return RoomJoinResult(
                state=await _room_state(session, existing_room),
                joined=False,
            )
        member_count = await session.scalar(
            select(func.count())
            .select_from(RoomMember)
            .where(RoomMember.room_id == room.id)
        )
        if member_count is not None and member_count >= 5:
            raise RoomFullError from None
        raise

    return RoomJoinResult(
        state=await _room_state(session, room),
        joined=True,
        cancelled_proposal=(
            await _avatar_proposal_view(session, cancelled_proposal)
            if cancelled_proposal is not None
            else None
        ),
    )


async def get_room_state(
    session: AsyncSession,
    room_id: UUID,
    player: AuthSession,
) -> RoomState:
    room = await session.scalar(
        select(Room)
        .options(selectinload(Room.members))
        .where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
    )
    if room is None:
        raise RoomUnavailableError
    if not any(member.steam_id == player.steam_id for member in room.members):
        raise NotRoomMemberError
    return await _room_state(session, room)


async def _avatar_proposal_view(
    session: AsyncSession,
    proposal: RoomAvatarProposal,
) -> AvatarProposalView:
    votes = list(
        (
            await session.scalars(
                select(RoomAvatarVote)
                .where(RoomAvatarVote.proposal_id == proposal.id)
                .order_by(RoomAvatarVote.seat_number)
            )
        ).all()
    )
    outcomes = list(
        (
            await session.scalars(
                select(ProfileUpdateOutcome)
                .where(ProfileUpdateOutcome.proposal_id == proposal.id)
                .order_by(ProfileUpdateOutcome.steam_id)
            )
        ).all()
    )
    return AvatarProposalView(
        proposal_id=proposal.id,
        preset_id=proposal.preset_id,
        preset_name=proposal.preset_name,
        status=proposal.status.value,
        assignments=[
            AvatarAssignment.model_validate(assignment)
            for assignment in proposal.roles_snapshot
        ],
        votes=[
            AvatarVote(
                steam_id=vote.steam_id,
                seat_number=vote.seat_number,
                vote=vote.vote.value if vote.vote is not None else None,
            )
            for vote in votes
        ],
        profile_update_outcomes=[
            ProfileUpdateOutcomeView(
                steam_id=outcome.steam_id,
                status=outcome.status,
                message=outcome.message,
            )
            for outcome in outcomes
        ],
    )


async def _cancel_pending_avatar_proposal(
    session: AsyncSession,
    room_id: UUID,
) -> RoomAvatarProposal | None:
    proposal = await session.scalar(
        select(RoomAvatarProposal)
        .where(
            RoomAvatarProposal.room_id == room_id,
            RoomAvatarProposal.status == AvatarProposalStatus.PENDING,
        )
        .with_for_update()
    )
    if proposal is not None:
        proposal.status = AvatarProposalStatus.CANCELLED
        proposal.resolved_at = datetime.now(UTC)
    return proposal


async def create_avatar_proposal(
    session: AsyncSession,
    room_id: UUID,
    player: AuthSession,
    request: CreateAvatarProposalRequest,
    catalog: PresetCatalog,
) -> AvatarProposalView:
    room = await session.scalar(
        select(Room)
        .options(selectinload(Room.members))
        .where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
        .with_for_update()
    )
    if room is None:
        raise RoomUnavailableError
    if room.leader_steam_id != player.steam_id:
        raise NotRoomLeaderError
    members = sorted(room.members, key=lambda member: member.seat_number)
    if not any(member.steam_id == player.steam_id for member in members):
        raise NotRoomMemberError

    preset = next(
        (candidate for candidate in catalog.presets if candidate.id == request.preset_id),
        None,
    )
    if preset is None:
        raise PresetUnavailableError

    pending_proposal = await session.scalar(
        select(RoomAvatarProposal.id).where(
            RoomAvatarProposal.room_id == room_id,
            RoomAvatarProposal.status == AvatarProposalStatus.PENDING,
        )
    )
    if pending_proposal is not None:
        raise ActiveAvatarProposalError

    roles = sorted(preset.roles, key=lambda role: role.position)
    assignments = [
        {
            "steamId": member.steam_id,
            "seatNumber": member.seat_number,
            "playerName": role.player_name,
            "image": role.image,
        }
        for member, role in zip(members, roles, strict=False)
    ]
    proposal = RoomAvatarProposal(
        room_id=room_id,
        proposer_steam_id=player.steam_id,
        preset_id=preset.id,
        preset_name=preset.name,
        roles_snapshot=assignments,
        status=AvatarProposalStatus.PENDING,
        votes=[
            RoomAvatarVote(
                steam_id=member.steam_id,
                seat_number=member.seat_number,
                vote=None,
            )
            for member in members
        ],
    )
    session.add(proposal)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        pending_proposal = await session.scalar(
            select(RoomAvatarProposal.id).where(
                RoomAvatarProposal.room_id == room_id,
                RoomAvatarProposal.status == AvatarProposalStatus.PENDING,
            )
        )
        if pending_proposal is not None:
            raise ActiveAvatarProposalError from None
        raise

    return await _avatar_proposal_view(session, proposal)


async def vote_on_avatar_proposal(
    session: AsyncSession,
    room_id: UUID,
    proposal_id: UUID,
    player: AuthSession,
    request: AvatarVoteRequest,
) -> AvatarProposalView:
    room = await session.scalar(
        select(Room)
        .where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
        .with_for_update()
    )
    if room is None:
        raise RoomUnavailableError
    proposal = await session.scalar(
        select(RoomAvatarProposal)
        .where(
            RoomAvatarProposal.id == proposal_id,
            RoomAvatarProposal.room_id == room_id,
        )
        .with_for_update()
    )
    if proposal is None:
        raise AvatarProposalUnavailableError
    if proposal.status is not AvatarProposalStatus.PENDING:
        raise ProposalNotPendingError

    vote = await session.get(RoomAvatarVote, (proposal_id, player.steam_id))
    if vote is None:
        raise NotAvatarElectorError
    vote.vote = AvatarVoteValue(request.vote)
    vote.updated_at = datetime.now(UTC)

    if request.vote == AvatarVoteValue.NO:
        proposal.status = AvatarProposalStatus.REJECTED
        proposal.resolved_at = datetime.now(UTC)
    else:
        await session.flush()
        votes = list(
            (
                await session.scalars(
                    select(RoomAvatarVote).where(
                        RoomAvatarVote.proposal_id == proposal_id
                    )
                )
            ).all()
        )
        if votes and all(candidate.vote is AvatarVoteValue.YES for candidate in votes):
            proposal.status = AvatarProposalStatus.APPROVED
            proposal.resolved_at = datetime.now(UTC)
            for assignment_data in proposal.roles_snapshot:
                assignment = AvatarAssignment.model_validate(assignment_data)
                member = await session.get(
                    RoomMember,
                    (proposal.room_id, assignment.steam_id),
                )
                if member is None:
                    raise RuntimeError(
                        "A pending proposal electorate member left before approval"
                    )
                member.theme_name = assignment.player_name
                member.theme_image_path = assignment.image
                session.add(
                    ProfileUpdateOutcome(
                        proposal_id=proposal.id,
                        steam_id=assignment.steam_id,
                        status="UNAVAILABLE",
                        message=PROFILE_UPDATE_UNAVAILABLE_MESSAGE,
                        updated_at=datetime.now(UTC),
                    )
                )

    await session.commit()
    return await _avatar_proposal_view(session, proposal)


async def cancel_avatar_proposal(
    session: AsyncSession,
    room_id: UUID,
    proposal_id: UUID,
    player: AuthSession,
) -> AvatarProposalView:
    room = await session.scalar(
        select(Room)
        .where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
        .with_for_update()
    )
    if room is None:
        raise RoomUnavailableError
    if room.leader_steam_id != player.steam_id:
        raise NotRoomLeaderError
    proposal = await session.scalar(
        select(RoomAvatarProposal)
        .where(
            RoomAvatarProposal.id == proposal_id,
            RoomAvatarProposal.room_id == room_id,
        )
        .with_for_update()
    )
    if proposal is None:
        raise AvatarProposalUnavailableError
    if proposal.status is not AvatarProposalStatus.PENDING:
        raise ProposalNotPendingError

    proposal.status = AvatarProposalStatus.CANCELLED
    proposal.resolved_at = datetime.now(UTC)
    await session.commit()
    return await _avatar_proposal_view(session, proposal)


async def leave_room(
    session: AsyncSession,
    room_id: UUID,
    steam_id: str,
) -> RoomLeaveResult | None:
    room = await session.scalar(
        select(Room)
        .options(selectinload(Room.members))
        .where(
            Room.id == room_id,
            Room.status == RoomStatus.ACTIVE,
        )
        .with_for_update()
    )
    if room is None:
        return None
    member = next(
        (candidate for candidate in room.members if candidate.steam_id == steam_id),
        None,
    )
    if member is None:
        return None

    result_player = Player(
        steam_id=member.steam_id,
        persona_name=member.persona_name,
        avatar_url=member.avatar_url,
        seat_number=member.seat_number,
        is_leader=member.steam_id == room.leader_steam_id,
    )
    cancelled_proposal = await _cancel_pending_avatar_proposal(session, room.id)
    remaining = [candidate for candidate in room.members if candidate is not member]
    await session.delete(member)

    if not remaining:
        room.status = RoomStatus.CLOSED
        room.closed_at = datetime.now(UTC)
        leader_steam_id = None
        room_closed = True
    else:
        if room.leader_steam_id == steam_id:
            new_leader = min(
                remaining,
                key=lambda candidate: (candidate.joined_at, candidate.seat_number),
            )
            room.leader_steam_id = new_leader.steam_id
        leader_steam_id = room.leader_steam_id
        room_closed = False

    await session.commit()
    return RoomLeaveResult(
        steam_id=result_player.steam_id,
        persona_name=result_player.persona_name,
        seat_number=result_player.seat_number,
        leader_steam_id=leader_steam_id,
        room_closed=room_closed,
        cancelled_proposal=(
            await _avatar_proposal_view(session, cancelled_proposal)
            if cancelled_proposal is not None
            else None
        ),
    )
