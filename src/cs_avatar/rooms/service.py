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
from cs_avatar.persistence.models import AuthSession, Room, RoomMember, RoomStatus
from cs_avatar.rooms.schemas import JoinRoomRequest, Player, RoomState


class RoomUnavailableError(Exception):
    pass


class NotRoomLeaderError(Exception):
    pass


class NotRoomMemberError(Exception):
    pass


class RoomFullError(Exception):
    pass


@dataclass(frozen=True)
class RoomJoinResult:
    state: RoomState
    joined: bool


@dataclass(frozen=True)
class RoomLeaveResult:
    steam_id: str
    persona_name: str | None
    seat_number: int
    leader_steam_id: str | None
    room_closed: bool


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


def _room_state(room: Room) -> RoomState:
    members = sorted(room.members, key=lambda member: member.seat_number)
    return RoomState(
        room_id=room.id,
        leader_steam_id=room.leader_steam_id,
        players=[
            Player(
                steam_id=member.steam_id,
                persona_name=member.persona_name,
                avatar_url=member.avatar_url,
                seat_number=member.seat_number,
                is_leader=member.steam_id == room.leader_steam_id,
            )
            for member in members
        ],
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
    return _room_state(room)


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
        return RoomJoinResult(state=_room_state(room), joined=False)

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
            return RoomJoinResult(state=_room_state(existing_room), joined=False)
        member_count = await session.scalar(
            select(func.count())
            .select_from(RoomMember)
            .where(RoomMember.room_id == room.id)
        )
        if member_count is not None and member_count >= 5:
            raise RoomFullError from None
        raise

    return RoomJoinResult(state=_room_state(room), joined=True)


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
    return _room_state(room)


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
    )
