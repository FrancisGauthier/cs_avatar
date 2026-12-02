import asyncio
import hmac
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.api.dependencies import get_settings
from cs_avatar.api.room_dependencies import get_room_session, require_same_origin
from cs_avatar.auth.security import digest_secret
from cs_avatar.config import Settings
from cs_avatar.persistence.database import get_db_session
from cs_avatar.persistence.models import AuthSession
from cs_avatar.rooms.connections import RoomConnectionManager
from cs_avatar.rooms.schemas import (
    AvatarProposalView,
    AvatarVoteRequest,
    CreateAvatarProposalRequest,
    InviteLinkResponse,
    JoinRoomRequest,
    PresetCatalog,
    RoomState,
)
from cs_avatar.rooms.service import (
    ActiveAvatarProposalError,
    AvatarProposalUnavailableError,
    NotAvatarElectorError,
    NotRoomLeaderError,
    NotRoomMemberError,
    PresetUnavailableError,
    ProposalNotPendingError,
    RoomFullError,
    RoomUnavailableError,
    cancel_avatar_proposal,
    create_avatar_proposal,
    create_room,
    get_invite_url,
    get_room_state,
    join_room,
    leave_room,
    vote_on_avatar_proposal,
)

router = APIRouter(prefix="/rooms", tags=["rooms"])
SESSION_CHECK_INTERVAL_SECONDS = 30


async def _broadcast_avatar_proposal(
    request: Request | WebSocket,
    room_id: UUID,
    proposal: AvatarProposalView,
) -> None:
    await request.app.state.room_connections.broadcast(
        room_id,
        {
            "type": "avatar-proposal.updated",
            "avatarProposal": proposal.model_dump(mode="json", by_alias=True),
        },
    )


@router.post(
    "",
    response_model=RoomState,
    status_code=201,
    dependencies=[Depends(require_same_origin)],
)
async def create_room_route(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> RoomState:
    return await create_room(session, player)


@router.post(
    "/{room_id}/invite-link",
    response_model=InviteLinkResponse,
    dependencies=[Depends(require_same_origin)],
)
async def get_invite_link_route(
    room_id: UUID,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InviteLinkResponse:
    try:
        invite_url = await get_invite_url(session, room_id, player, settings)
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except NotRoomLeaderError:
        raise HTTPException(
            status_code=403,
            detail="Only the room leader can copy its link",
        ) from None

    response.headers["Cache-Control"] = "no-store"
    return InviteLinkResponse(invite_url=invite_url)


@router.post(
    "/invitations/join",
    response_model=RoomState,
    dependencies=[Depends(require_same_origin)],
)
async def join_room_route(
    request: JoinRoomRequest,
    http_request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RoomState:
    try:
        result = await join_room(session, player, request, settings)
    except RoomUnavailableError:
        raise HTTPException(
            status_code=404,
            detail="Invitation is unavailable",
        ) from None
    except RoomFullError:
        raise HTTPException(status_code=409, detail="Room is full") from None
    if result.joined:
        joined_player = next(
            candidate
            for candidate in result.state.players
            if candidate.steam_id == player.steam_id
        )
        await http_request.app.state.room_connections.broadcast(
            result.state.room_id,
            {
                "type": "player.joined",
                "player": joined_player.model_dump(by_alias=True),
            },
            exclude_steam_id=player.steam_id,
        )
    if result.cancelled_proposal is not None:
        await _broadcast_avatar_proposal(
            http_request,
            result.state.room_id,
            result.cancelled_proposal,
        )
    return result.state


@router.get("/{room_id}", response_model=RoomState)
async def get_room_route(
    room_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> RoomState:
    try:
        return await get_room_state(session, room_id, player)
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except NotRoomMemberError:
        raise HTTPException(status_code=403, detail="You are not a room member") from None


@router.get("/{room_id}/avatar-presets", response_model=PresetCatalog)
async def get_avatar_presets_route(
    room_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> PresetCatalog:
    try:
        await get_room_state(session, room_id, player)
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except NotRoomMemberError:
        raise HTTPException(status_code=403, detail="You are not a room member") from None

    catalog = getattr(request.app.state, "preset_catalog", None)
    if not isinstance(catalog, PresetCatalog):
        raise HTTPException(status_code=503, detail="Preset catalog is unavailable")
    return catalog


@router.post(
    "/{room_id}/avatar-proposals",
    response_model=AvatarProposalView,
    status_code=201,
    dependencies=[Depends(require_same_origin)],
)
async def create_avatar_proposal_route(
    room_id: UUID,
    proposal_request: CreateAvatarProposalRequest,
    http_request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> AvatarProposalView:
    catalog = getattr(http_request.app.state, "preset_catalog", None)
    if not isinstance(catalog, PresetCatalog):
        raise HTTPException(status_code=503, detail="Preset catalog is unavailable")

    try:
        proposal = await create_avatar_proposal(
            session,
            room_id,
            player,
            proposal_request,
            catalog,
        )
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except NotRoomMemberError:
        raise HTTPException(status_code=403, detail="You are not a room member") from None
    except NotRoomLeaderError:
        raise HTTPException(status_code=403, detail="Only the room leader can propose") from None
    except PresetUnavailableError:
        raise HTTPException(status_code=404, detail="Preset is unavailable") from None
    except ActiveAvatarProposalError:
        raise HTTPException(
            status_code=409,
            detail="Another avatar proposal is already pending",
        ) from None

    await _broadcast_avatar_proposal(http_request, room_id, proposal)
    return proposal


@router.post(
    "/{room_id}/avatar-proposals/{proposal_id}/vote",
    response_model=AvatarProposalView,
    dependencies=[Depends(require_same_origin)],
)
async def vote_on_avatar_proposal_route(
    room_id: UUID,
    proposal_id: UUID,
    vote_request: AvatarVoteRequest,
    http_request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> AvatarProposalView:
    try:
        proposal = await vote_on_avatar_proposal(
            session,
            room_id,
            proposal_id,
            player,
            vote_request,
        )
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except AvatarProposalUnavailableError:
        raise HTTPException(status_code=404, detail="Proposal is unavailable") from None
    except NotAvatarElectorError:
        raise HTTPException(
            status_code=403,
            detail="You are not in the proposal electorate",
        ) from None
    except ProposalNotPendingError:
        raise HTTPException(
            status_code=409,
            detail="Proposal is no longer pending",
        ) from None

    await _broadcast_avatar_proposal(http_request, room_id, proposal)
    return proposal


@router.post(
    "/{room_id}/avatar-proposals/{proposal_id}/cancel",
    response_model=AvatarProposalView,
    dependencies=[Depends(require_same_origin)],
)
async def cancel_avatar_proposal_route(
    room_id: UUID,
    proposal_id: UUID,
    http_request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> AvatarProposalView:
    try:
        proposal = await cancel_avatar_proposal(
            session,
            room_id,
            proposal_id,
            player,
        )
    except RoomUnavailableError:
        raise HTTPException(status_code=404, detail="Room is unavailable") from None
    except NotRoomLeaderError:
        raise HTTPException(
            status_code=403,
            detail="Only the room leader can cancel",
        ) from None
    except AvatarProposalUnavailableError:
        raise HTTPException(status_code=404, detail="Proposal is unavailable") from None
    except ProposalNotPendingError:
        raise HTTPException(
            status_code=409,
            detail="Proposal is no longer pending",
        ) from None

    await _broadcast_avatar_proposal(http_request, room_id, proposal)
    return proposal


@router.post(
    "/{room_id}/leave",
    status_code=204,
    dependencies=[Depends(require_same_origin)],
)
async def leave_room_route(
    room_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    player: Annotated[AuthSession, Depends(get_room_session)],
) -> Response:
    departure = await leave_room(session, room_id, player.steam_id)
    if departure is not None:
        manager: RoomConnectionManager = request.app.state.room_connections
        await manager.close_member(room_id, player.steam_id)
        if departure.leader_steam_id is not None:
            await manager.broadcast(
                room_id,
                {
                    "type": "player.left",
                    "steamId": departure.steam_id,
                    "personaName": departure.persona_name,
                    "seatNumber": departure.seat_number,
                    "leaderSteamId": departure.leader_steam_id,
                },
                exclude_steam_id=player.steam_id,
            )
        if departure.room_closed:
            await manager.broadcast(
                room_id,
                {"type": "room.closed", "roomId": str(room_id)},
            )
        if departure.cancelled_proposal is not None:
            await _broadcast_avatar_proposal(
                request,
                room_id,
                departure.cancelled_proposal,
            )
    return Response(status_code=204)


async def _load_active_websocket_session(
    websocket: WebSocket,
    session_digest: bytes,
) -> AuthSession | None:
    async with websocket.app.state.session_factory() as session:
        return await session.scalar(
            select(AuthSession).where(
                AuthSession.id_digest == session_digest,
                AuthSession.expires_at > datetime.now(UTC),
                AuthSession.revoked_at.is_(None),
            )
        )


async def _load_websocket_room_state(
    websocket: WebSocket,
    room_id: UUID,
    player: AuthSession,
) -> RoomState | None:
    async with websocket.app.state.session_factory() as session:
        try:
            return await get_room_state(session, room_id, player)
        except (RoomUnavailableError, NotRoomMemberError):
            return None


async def _finish_disconnect(
    websocket: WebSocket,
    room_id: UUID,
    steam_id: str,
) -> None:
    async with websocket.app.state.session_factory() as session:
        departure = await leave_room(session, room_id, steam_id)
    if departure is None:
        return

    manager: RoomConnectionManager = websocket.app.state.room_connections
    if departure.leader_steam_id is not None:
        await manager.broadcast(
            room_id,
            {
                "type": "player.left",
                "steamId": departure.steam_id,
                "personaName": departure.persona_name,
                "seatNumber": departure.seat_number,
                "leaderSteamId": departure.leader_steam_id,
            },
            exclude_steam_id=steam_id,
        )
    if departure.room_closed:
        await manager.broadcast(
            room_id,
            {"type": "room.closed", "roomId": str(room_id)},
        )
    if departure.cancelled_proposal is not None:
        await _broadcast_avatar_proposal(
            websocket,
            room_id,
            departure.cancelled_proposal,
        )


async def _wait_for_room_socket(
    websocket: WebSocket,
    session_digest: bytes,
    expires_at: datetime,
) -> None:
    receive_task = asyncio.create_task(websocket.receive())
    try:
        while True:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            remaining = (expires_at - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                await websocket.close(code=1008)
                return

            done, _ = await asyncio.wait(
                {receive_task},
                timeout=min(remaining, SESSION_CHECK_INTERVAL_SECONDS),
            )
            if not done:
                if await _load_active_websocket_session(websocket, session_digest) is None:
                    await websocket.close(code=1008)
                    return
                continue

            message = receive_task.result()
            if message["type"] == "websocket.disconnect":
                return
            await websocket.close(
                code=1008,
                reason="Client messages are not supported",
            )
            return
    finally:
        if not receive_task.done():
            receive_task.cancel()


@router.websocket("/{room_id}/events")
async def room_events(websocket: WebSocket, room_id: UUID) -> None:
    settings: Settings = websocket.app.state.settings
    origin = websocket.headers.get("origin")
    if (
        origin is None
        or not hmac.compare_digest(
            origin,
            settings.public_app_origin.rstrip("/"),
        )
    ):
        await websocket.close(code=1008)
        return

    token = websocket.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 128:
        await websocket.close(code=1008)
        return
    session_digest = digest_secret(settings.session_secret, token)
    player = await _load_active_websocket_session(websocket, session_digest)
    if player is None:
        await websocket.close(code=1008)
        return
    if await _load_websocket_room_state(websocket, room_id, player) is None:
        await websocket.close(code=1008)
        return

    steam_id = player.steam_id
    manager: RoomConnectionManager = websocket.app.state.room_connections
    connection = await manager.register(
        room_id,
        steam_id,
        session_digest,
        websocket,
    )
    if connection is None:
        await websocket.close(code=1008)
        return

    try:
        await websocket.accept()
        player = await _load_active_websocket_session(websocket, session_digest)
        if player is None:
            await websocket.close(code=1008)
            return
        state = await _load_websocket_room_state(websocket, room_id, player)
        if state is None:
            await websocket.close(code=1008)
            return
        snapshot = {
            "type": "room.snapshot",
            **state.model_dump(mode="json", by_alias=True),
        }
        if not await manager.activate(connection, snapshot):
            await websocket.close(code=1008)
            return
        await _wait_for_room_socket(websocket, session_digest, player.expires_at)
    finally:
        if await manager.remove(connection):
            await _finish_disconnect(websocket, room_id, steam_id)
