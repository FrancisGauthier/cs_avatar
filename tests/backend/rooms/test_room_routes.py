import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import (
    AuthSession,
    ProfileStatus,
    Room,
    RoomMember,
    RoomStatus,
    SteamIdentity,
)

FIRST_STEAM_ID = "76561198000000000"
SECOND_STEAM_ID = "76561198000000001"


async def _sign_in(app, client, steam_id: str, persona_name: str) -> None:
    token = f"room-test-session-{secrets.token_urlsafe(18)}"
    now = datetime.now(UTC)
    async with app.state.session_factory() as session:
        if await session.get(SteamIdentity, steam_id) is None:
            session.add(SteamIdentity(steam_id=steam_id))
        session.add(
            AuthSession(
                id_digest=digest_secret(app.state.settings.session_secret, token),
                steam_id=steam_id,
                persona_name=persona_name,
                avatar_url="https://steamcdn-a.akamaihd.net/example.jpg",
                profile_status=ProfileStatus.AVAILABLE,
                created_at=now,
                expires_at=now + timedelta(hours=1),
            )
        )
        await session.commit()
    client.cookies.set(SESSION_COOKIE, token)


@pytest.mark.asyncio
async def test_room_creation_requires_an_authenticated_steam_session(app_client):
    _, client = app_client

    response = await client.post(
        "/api/v1/rooms",
        headers={"Origin": "https://testserver"},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_leader_creates_room_and_gets_a_stable_private_link(app_client):
    app, client = app_client
    await _sign_in(app, client, FIRST_STEAM_ID, "Room Leader")

    created = await client.post(
        "/api/v1/rooms",
        headers={"Origin": app.state.settings.public_app_origin},
    )

    assert created.status_code == 201
    room_state = created.json()
    assert room_state["leaderSteamId"] == FIRST_STEAM_ID
    assert room_state["players"] == [
        {
            "steamId": FIRST_STEAM_ID,
            "personaName": "Room Leader",
            "avatarUrl": "https://steamcdn-a.akamaihd.net/example.jpg",
            "themeName": None,
            "themeImage": None,
            "seatNumber": 1,
            "isLeader": True,
        }
    ]

    first_link = await client.post(
        f"/api/v1/rooms/{room_state['roomId']}/invite-link",
        headers={"Origin": app.state.settings.public_app_origin},
    )
    second_link = await client.post(
        f"/api/v1/rooms/{room_state['roomId']}/invite-link",
        headers={"Origin": app.state.settings.public_app_origin},
    )

    assert first_link.status_code == 200
    assert first_link.headers["cache-control"] == "no-store"
    assert first_link.json() == second_link.json()
    invite = urlsplit(first_link.json()["inviteUrl"])
    assert (invite.scheme, invite.netloc, invite.path) == (
        "https",
        "testserver",
        "/r",
    )
    assert len(invite.fragment) == 43

    async with app.state.session_factory() as session:
        rooms = list((await session.scalars(select(Room))).all())
        members = list((await session.scalars(select(RoomMember))).all())
    assert len(rooms) == 1
    assert len(rooms[0].invite_id) == 16
    assert len(members) == 1
    assert members[0].seat_number == 1


@pytest.mark.asyncio
async def test_only_the_leader_can_retrieve_a_link_and_room_codes_differ(app_client):
    app, leader_client = app_client
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    headers = {"Origin": app.state.settings.public_app_origin}

    first_room = await leader_client.post("/api/v1/rooms", headers=headers)
    second_room = await leader_client.post("/api/v1/rooms", headers=headers)
    first_id = first_room.json()["roomId"]
    second_id = second_room.json()["roomId"]

    first_link = await leader_client.post(
        f"/api/v1/rooms/{first_id}/invite-link",
        headers=headers,
    )
    second_link = await leader_client.post(
        f"/api/v1/rooms/{second_id}/invite-link",
        headers=headers,
    )
    assert first_link.status_code == second_link.status_code == 200
    assert first_link.json()["inviteUrl"] != second_link.json()["inviteUrl"]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    ) as other_client:
        await _sign_in(app, other_client, SECOND_STEAM_ID, "Other Player")
        denied = await other_client.post(
            f"/api/v1/rooms/{first_id}/invite-link",
            headers=headers,
        )
    assert denied.status_code == 403


async def _create_room_and_invite(app, client) -> tuple[str, str]:
    headers = {"Origin": app.state.settings.public_app_origin}
    room_response = await client.post("/api/v1/rooms", headers=headers)
    assert room_response.status_code == 201
    room_id = room_response.json()["roomId"]
    invite_response = await client.post(
        f"/api/v1/rooms/{room_id}/invite-link",
        headers=headers,
    )
    assert invite_response.status_code == 200
    return room_id, urlsplit(invite_response.json()["inviteUrl"]).fragment


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "code",
    [
        "invalid",
        "a" * 43,
        "!" * 43,
    ],
)
async def test_malformed_altered_or_unknown_invites_are_unavailable(app_client, code):
    app, client = app_client
    await _sign_in(app, client, FIRST_STEAM_ID, "Room Leader")

    response = await client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": code},
        headers={"Origin": app.state.settings.public_app_origin},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Invitation is unavailable"}


@pytest.mark.asyncio
async def test_altered_valid_invite_code_is_unavailable(app_client):
    app, leader_client = app_client
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    _, invite_code = await _create_room_and_invite(app, leader_client)
    altered_code = invite_code[:-1] + ("A" if invite_code[-1] != "A" else "B")

    player_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, player_client, SECOND_STEAM_ID, "Second Player")
    response = await player_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": altered_code},
        headers={"Origin": app.state.settings.public_app_origin},
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Invitation is unavailable"}
    await player_client.aclose()


@pytest.mark.asyncio
async def test_join_assigns_one_seat_and_is_idempotent_for_same_account(app_client):
    app, leader_client = app_client
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    room_id, invite_code = await _create_room_and_invite(app, leader_client)

    player_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, player_client, SECOND_STEAM_ID, "Second Player")
    headers = {"Origin": app.state.settings.public_app_origin}
    first_join = await player_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )
    second_join = await player_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )
    second_device = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, second_device, SECOND_STEAM_ID, "Second Player")
    device_join = await second_device.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )

    assert first_join.status_code == second_join.status_code == device_join.status_code == 200
    assert first_join.json()["roomId"] == room_id
    assert first_join.json() == second_join.json()
    assert first_join.json() == device_join.json()
    assert len(second_join.json()["players"]) == 2
    assert len({player["seatNumber"] for player in second_join.json()["players"]}) == 2
    async with app.state.session_factory() as session:
        member_count = await session.scalar(
            select(func.count()).select_from(RoomMember).where(
                RoomMember.room_id == UUID(room_id),
                RoomMember.steam_id == SECOND_STEAM_ID,
            )
        )
    assert member_count == 1
    await player_client.aclose()
    await second_device.aclose()


@pytest.mark.asyncio
async def test_full_room_rejects_another_account(app_client):
    app, leader_client = app_client
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    room_id, invite_code = await _create_room_and_invite(app, leader_client)
    other_ids = [f"7656119800000000{index}" for index in range(2, 6)]
    async with app.state.session_factory() as session:
        for seat_number, steam_id in enumerate(other_ids, start=2):
            session.add(SteamIdentity(steam_id=steam_id))
            session.add(
                RoomMember(
                    room_id=UUID(room_id),
                    steam_id=steam_id,
                    seat_number=seat_number,
                    persona_name=f"Player {seat_number}",
                    avatar_url=None,
                )
            )
        await session.commit()

    player_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, player_client, SECOND_STEAM_ID, "Sixth Player")
    response = await player_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers={"Origin": app.state.settings.public_app_origin},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Room is full"}
    await player_client.aclose()


@pytest.mark.asyncio
async def test_room_roster_is_visible_to_members_but_not_nonmembers(app_client):
    app, leader_client = app_client
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    room_id, invite_code = await _create_room_and_invite(app, leader_client)

    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, member_client, SECOND_STEAM_ID, "Second Player")
    joined = await member_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers={"Origin": app.state.settings.public_app_origin},
    )
    assert joined.status_code == 200

    leader_roster = await leader_client.get(f"/api/v1/rooms/{room_id}")
    member_roster = await member_client.get(f"/api/v1/rooms/{room_id}")
    assert leader_roster.status_code == member_roster.status_code == 200
    assert leader_roster.json() == member_roster.json()
    assert leader_roster.json()["players"] == [
        {
            "steamId": FIRST_STEAM_ID,
            "personaName": "Room Leader",
            "avatarUrl": "https://steamcdn-a.akamaihd.net/example.jpg",
            "themeName": None,
            "themeImage": None,
            "seatNumber": 1,
            "isLeader": True,
        },
        {
            "steamId": SECOND_STEAM_ID,
            "personaName": "Second Player",
            "avatarUrl": "https://steamcdn-a.akamaihd.net/example.jpg",
            "themeName": None,
            "themeImage": None,
            "seatNumber": 2,
            "isLeader": False,
        },
    ]

    stranger_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, stranger_client, "76561198000000002", "Stranger")
    denied = await stranger_client.get(f"/api/v1/rooms/{room_id}")
    assert denied.status_code == 403
    await member_client.aclose()
    await stranger_client.aclose()


@pytest.mark.asyncio
async def test_final_member_exit_closes_the_room_and_invalidates_its_invite(app_client):
    app, client = app_client
    await _sign_in(app, client, FIRST_STEAM_ID, "Room Leader")
    room_id, invite_code = await _create_room_and_invite(app, client)
    headers = {"Origin": app.state.settings.public_app_origin}

    left = await client.post(f"/api/v1/rooms/{room_id}/leave", headers=headers)
    roster = await client.get(f"/api/v1/rooms/{room_id}")
    rejoin = await client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers=headers,
    )

    assert left.status_code == 204
    assert roster.status_code == 404
    assert rejoin.status_code == 404
    async with app.state.session_factory() as session:
        room = await session.get(Room, UUID(room_id))
        members = await session.scalar(
            select(func.count()).select_from(RoomMember).where(
                RoomMember.room_id == UUID(room_id)
            )
        )
    assert room is not None
    assert room.status is RoomStatus.CLOSED
    assert room.closed_at is not None
    assert members == 0


@pytest.mark.asyncio
async def test_concurrent_final_seat_attempts_never_exceed_five(
    app_client,
    postgres_room_engine,
):
    app, leader_client = app_client
    app.state.session_factory = async_sessionmaker(
        postgres_room_engine,
        expire_on_commit=False,
    )
    await _sign_in(app, leader_client, FIRST_STEAM_ID, "Room Leader")
    room_id, invite_code = await _create_room_and_invite(app, leader_client)
    seeded_ids = [
        "76561198000000002",
        "76561198000000003",
        "76561198000000004",
    ]
    async with app.state.session_factory() as session:
        for seat_number, steam_id in enumerate(seeded_ids, start=2):
            session.add(SteamIdentity(steam_id=steam_id))
            session.add(
                RoomMember(
                    room_id=UUID(room_id),
                    steam_id=steam_id,
                    seat_number=seat_number,
                    persona_name=f"Player {seat_number}",
                    avatar_url=None,
                )
            )
        await session.commit()

    contenders = [
        ("76561198000000005", "Contender One"),
        ("76561198000000006", "Contender Two"),
    ]
    clients = []
    for steam_id, persona_name in contenders:
        contender = AsyncClient(
            transport=ASGITransport(app=app),
            base_url=app.state.settings.public_app_origin,
        )
        await _sign_in(app, contender, steam_id, persona_name)
        clients.append(contender)

    responses = await asyncio.gather(
        *(
            client.post(
                "/api/v1/rooms/invitations/join",
                json={"code": invite_code},
                headers={"Origin": app.state.settings.public_app_origin},
            )
            for client in clients
        )
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    async with app.state.session_factory() as session:
        room = await session.get(Room, UUID(room_id))
        assert room is not None
        assert room.status is RoomStatus.ACTIVE
        count = await session.scalar(
            select(func.count()).select_from(RoomMember).where(
                RoomMember.room_id == UUID(room_id)
            )
        )
    assert count == 5
    for contender in clients:
        await contender.aclose()
