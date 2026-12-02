import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import (
    AuthSession,
    ProfileStatus,
    RoomAvatarProposal,
    RoomAvatarVote,
    SteamIdentity,
)
from cs_avatar.rooms.schemas import PresetCatalog

LEADER_STEAM_ID = "76561198000000000"
MEMBER_STEAM_ID = "76561198000000001"
STRANGER_STEAM_ID = "76561198000000002"


def _catalog() -> PresetCatalog:
    return PresetCatalog.model_validate(
        {
            "schemaVersion": 1,
            "presets": [
                {
                    "id": "test-theme",
                    "name": "Test Theme",
                    "description": "A test theme",
                    "roles": [
                        {
                            "position": position,
                            "playerName": f"Player {position}",
                            "image": f"/room-avatar-presets/assets/player-{position}.png",
                        }
                        for position in range(1, 6)
                    ],
                }
            ],
        }
    )


async def _sign_in(app, client, steam_id: str) -> None:
    token = f"proposal-test-session-{secrets.token_urlsafe(18)}"
    now = datetime.now(UTC)
    async with app.state.session_factory() as session:
        if await session.get(SteamIdentity, steam_id) is None:
            session.add(SteamIdentity(steam_id=steam_id))
        session.add(
            AuthSession(
                id_digest=digest_secret(app.state.settings.session_secret, token),
                steam_id=steam_id,
                persona_name=f"Player {steam_id[-2:]}",
                avatar_url=None,
                profile_status=ProfileStatus.UNAVAILABLE,
                created_at=now,
                expires_at=now + timedelta(hours=1),
            )
        )
        await session.commit()
    client.cookies.set(SESSION_COOKIE, token)


async def _prepare_room(app, leader_client, member_client):
    app.state.preset_catalog = _catalog()
    await _sign_in(app, leader_client, LEADER_STEAM_ID)
    await _sign_in(app, member_client, MEMBER_STEAM_ID)
    headers = {"Origin": app.state.settings.public_app_origin}
    room_response = await leader_client.post("/api/v1/rooms", headers=headers)
    room_id = room_response.json()["roomId"]
    link_response = await leader_client.post(
        f"/api/v1/rooms/{room_id}/invite-link",
        headers=headers,
    )
    invite_code = link_response.json()["inviteUrl"].rsplit("#", 1)[1]
    joined = await member_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )
    assert joined.status_code == 200
    proposal_response = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals",
        json={"presetId": "test-theme"},
        headers=headers,
    )
    assert proposal_response.status_code == 201
    return room_id, proposal_response.json()["proposalId"], headers, invite_code


@pytest.mark.asyncio
async def test_no_vote_rejects_and_all_yes_votes_approve(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, _ = await _prepare_room(
        app,
        leader_client,
        member_client,
    )

    leader_yes = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )
    member_no = await member_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "NO"},
        headers=headers,
    )

    assert leader_yes.json()["status"] == "PENDING"
    assert member_no.json()["status"] == "REJECTED"
    rejected_state = await leader_client.get(f"/api/v1/rooms/{room_id}")
    assert rejected_state.json()["avatarProposal"]["profileUpdateOutcomes"] == []
    assert all(
        player["themeName"] is None and player["themeImage"] is None
        for player in rejected_state.json()["players"]
    )

    next_proposal = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals",
        json={"presetId": "test-theme"},
        headers=headers,
    )
    next_proposal_id = next_proposal.json()["proposalId"]
    member_yes = await member_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{next_proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )
    assert member_yes.json()["status"] == "PENDING"
    all_yes = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{next_proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )
    assert all_yes.json()["status"] == "APPROVED"
    await member_client.aclose()


@pytest.mark.asyncio
async def test_same_account_can_change_its_vote_across_browser_sessions(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, _ = await _prepare_room(
        app,
        leader_client,
        member_client,
    )
    second_session = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, second_session, MEMBER_STEAM_ID)

    first_vote = await member_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )
    changed_vote = await second_session.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )

    assert first_vote.status_code == changed_vote.status_code == 200
    async with app.state.session_factory() as session:
        vote_count = await session.scalar(
            select(func.count())
            .select_from(RoomAvatarVote)
            .where(
                RoomAvatarVote.proposal_id == UUID(proposal_id),
                RoomAvatarVote.steam_id == MEMBER_STEAM_ID,
            )
        )
    assert vote_count == 1
    await member_client.aclose()
    await second_session.aclose()


@pytest.mark.asyncio
async def test_non_electorate_cannot_vote(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, _ = await _prepare_room(
        app,
        leader_client,
        member_client,
    )
    stranger = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, stranger, STRANGER_STEAM_ID)

    denied = await stranger.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )

    assert denied.status_code == 403
    await member_client.aclose()
    await stranger.aclose()


@pytest.mark.asyncio
async def test_leader_can_cancel_pending_proposal(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, _ = await _prepare_room(
        app,
        leader_client,
        member_client,
    )

    canceled = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/cancel",
        headers=headers,
    )

    assert canceled.status_code == 200
    assert canceled.json()["status"] == "CANCELLED"
    await member_client.aclose()


@pytest.mark.asyncio
async def test_joining_during_a_pending_proposal_cancels_it_atomically(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, invite_code = await _prepare_room(
        app,
        leader_client,
        member_client,
    )
    newcomer = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, newcomer, STRANGER_STEAM_ID)

    joined = await newcomer.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )

    assert joined.status_code == 200
    assert joined.json()["avatarProposal"]["proposalId"] == proposal_id
    assert joined.json()["avatarProposal"]["status"] == "CANCELLED"
    async with app.state.session_factory() as session:
        proposal = await session.get(RoomAvatarProposal, UUID(proposal_id))
    assert proposal is not None
    assert proposal.status.value == "CANCELLED"
    await member_client.aclose()
    await newcomer.aclose()


@pytest.mark.asyncio
async def test_member_exit_during_a_pending_proposal_cancels_it_atomically(app_client):
    app, leader_client = app_client
    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    room_id, proposal_id, headers, _ = await _prepare_room(
        app,
        leader_client,
        member_client,
    )

    left = await member_client.post(f"/api/v1/rooms/{room_id}/leave", headers=headers)

    assert left.status_code == 204
    room_state = await leader_client.get(f"/api/v1/rooms/{room_id}")
    assert room_state.json()["avatarProposal"]["proposalId"] == proposal_id
    assert room_state.json()["avatarProposal"]["status"] == "CANCELLED"
    await member_client.aclose()
