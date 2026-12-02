import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import (
    AuthSession,
    ProfileStatus,
    ProfileUpdateOutcome,
    RoomAvatarProposal,
    RoomMember,
    SteamIdentity,
)
from cs_avatar.rooms.schemas import PresetCatalog

LEADER_STEAM_ID = "76561198000000000"
MEMBER_STEAM_ID = "76561198000000001"
NEWCOMER_STEAM_ID = "76561198000000002"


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
                            "playerName": f"Theme Player {position}",
                            "image": f"/room-avatar-presets/assets/player-{position}.png",
                        }
                        for position in range(1, 6)
                    ],
                }
            ],
        }
    )


async def _sign_in(app, client, steam_id: str, persona_name: str) -> None:
    token = f"approval-test-session-{secrets.token_urlsafe(18)}"
    now = datetime.now(UTC)
    async with app.state.session_factory() as session:
        if await session.get(SteamIdentity, steam_id) is None:
            session.add(SteamIdentity(steam_id=steam_id))
        session.add(
            AuthSession(
                id_digest=digest_secret(app.state.settings.session_secret, token),
                steam_id=steam_id,
                persona_name=persona_name,
                avatar_url=f"https://steamcdn.example/{steam_id}.jpg",
                profile_status=ProfileStatus.AVAILABLE,
                created_at=now,
                expires_at=now + timedelta(hours=1),
            )
        )
        await session.commit()
    client.cookies.set(SESSION_COOKIE, token)


@pytest.mark.asyncio
async def test_unanimous_approval_changes_room_only_and_later_joiner_is_unassigned(
    app_client,
):
    app, leader_client = app_client
    app.state.preset_catalog = _catalog()
    await _sign_in(app, leader_client, LEADER_STEAM_ID, "Original Leader")
    headers = {"Origin": app.state.settings.public_app_origin}
    room_response = await leader_client.post("/api/v1/rooms", headers=headers)
    room_id = room_response.json()["roomId"]
    invite_response = await leader_client.post(
        f"/api/v1/rooms/{room_id}/invite-link",
        headers=headers,
    )
    invite_code = invite_response.json()["inviteUrl"].rsplit("#", 1)[1]

    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, member_client, MEMBER_STEAM_ID, "Original Member")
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
    proposal_id = proposal_response.json()["proposalId"]
    leader_vote = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )
    member_vote = await member_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals/{proposal_id}/vote",
        json={"vote": "YES"},
        headers=headers,
    )

    assert leader_vote.json()["status"] == "PENDING"
    assert member_vote.json()["status"] == "APPROVED"
    assert member_vote.json()["profileUpdateOutcomes"] == [
        {
            "steamId": LEADER_STEAM_ID,
            "status": "UNAVAILABLE",
            "message": (
                "Steam profile updates are unavailable; this change only affects "
                "the room."
            ),
        },
        {
            "steamId": MEMBER_STEAM_ID,
            "status": "UNAVAILABLE",
            "message": (
                "Steam profile updates are unavailable; this change only affects "
                "the room."
            ),
        },
    ]

    async with app.state.session_factory() as session:
        members = list(
            (
                await session.scalars(
                    select(RoomMember)
                    .where(RoomMember.room_id == UUID(room_id))
                    .order_by(RoomMember.seat_number)
                )
            ).all()
        )
        outcomes = list(
            (
                await session.scalars(
                    select(ProfileUpdateOutcome).where(
                        ProfileUpdateOutcome.proposal_id == UUID(proposal_id)
                    )
                )
            ).all()
        )
        auth_sessions = list((await session.scalars(select(AuthSession))).all())
        proposal = await session.get(RoomAvatarProposal, UUID(proposal_id))

    assert [(member.persona_name, member.avatar_url) for member in members] == [
        ("Original Leader", f"https://steamcdn.example/{LEADER_STEAM_ID}.jpg"),
        ("Original Member", f"https://steamcdn.example/{MEMBER_STEAM_ID}.jpg"),
    ]
    assert [(member.theme_name, member.theme_image_path) for member in members] == [
        (
            "Theme Player 1",
            "/room-avatar-presets/assets/player-1.png",
        ),
        (
            "Theme Player 2",
            "/room-avatar-presets/assets/player-2.png",
        ),
    ]
    assert {outcome.status for outcome in outcomes} == {"UNAVAILABLE"}
    assert proposal is not None
    assert proposal.status.value == "APPROVED"
    assert {session.persona_name for session in auth_sessions} == {
        "Original Leader",
        "Original Member",
    }

    newcomer = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, newcomer, NEWCOMER_STEAM_ID, "Newcomer")
    later_join = await newcomer.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )
    assert later_join.status_code == 200
    newcomer_view = next(
        player
        for player in later_join.json()["players"]
        if player["steamId"] == NEWCOMER_STEAM_ID
    )
    assert newcomer_view["themeName"] is None
    assert newcomer_view["themeImage"] is None

    await member_client.aclose()
    await newcomer.aclose()
