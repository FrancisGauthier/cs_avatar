import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.websockets import WebSocketDisconnect

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.config import Settings
from cs_avatar.main import create_app
from cs_avatar.persistence.models import AuthSession, Base, ProfileStatus, SteamIdentity
from cs_avatar.rooms.service import leave_room as service_leave_room

LEADER_ID = "76561198000000000"
MEMBER_ID = "76561198000000001"
STRANGER_ID = "76561198000000002"
EXPIRED_ID = "76561198000000003"


def _websocket_test_app(tmp_path):
    database_path = tmp_path / "room-websocket.db"
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{database_path}",
        public_app_origin="https://testserver",
        steam_openid_realm="https://testserver/",
        steam_openid_return_to="https://testserver/api/v1/auth/steam/callback",
        session_secret="websocket-test-secret-with-at-least-32-bytes",
        steam_web_api_key="test-steam-api-key",
    )
    tokens = {
        LEADER_ID: "leader-websocket-token",
        "alternate_leader_session": "leader-alt-websocket-token",
        MEMBER_ID: "member-websocket-token",
        STRANGER_ID: "stranger-websocket-token",
        EXPIRED_ID: "expired-websocket-token",
    }

    async def prepare_database() -> None:
        engine = create_async_engine(settings.database_url)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        now = datetime.now(UTC)
        async with factory() as session:
            for steam_id, token in tokens.items():
                if steam_id == "alternate_leader_session":
                    continue
                session.add(SteamIdentity(steam_id=steam_id))
                session.add(
                    AuthSession(
                        id_digest=digest_secret(settings.session_secret, token),
                        steam_id=steam_id,
                        persona_name=f"Player {steam_id[-1]}",
                        avatar_url=None,
                        profile_status=ProfileStatus.AVAILABLE,
                        created_at=(
                            now - timedelta(minutes=10)
                            if steam_id == EXPIRED_ID
                            else now
                        ),
                        expires_at=(
                            now - timedelta(minutes=5)
                            if steam_id == EXPIRED_ID
                            else now + timedelta(minutes=5)
                        ),
                    )
                )
            session.add(
                AuthSession(
                    id_digest=digest_secret(
                        settings.session_secret,
                        tokens["alternate_leader_session"],
                    ),
                    steam_id=LEADER_ID,
                    persona_name="Player 0",
                    avatar_url=None,
                    profile_status=ProfileStatus.AVAILABLE,
                    created_at=now,
                    expires_at=now + timedelta(minutes=5),
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(prepare_database())
    return create_app(settings), tokens


def _connect(client, room_id: str, token: str, origin: str = "https://testserver"):
    client.cookies.set(SESSION_COOKIE, token)
    return client.websocket_connect(
        f"/api/v1/rooms/{room_id}/events",
        headers={"Origin": origin},
    )


def test_room_websocket_requires_member_and_exact_origin(tmp_path):
    app, tokens = _websocket_test_app(tmp_path)
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        assert created.status_code == 201
        room_id = created.json()["roomId"]

        with pytest.raises(WebSocketDisconnect) as wrong_origin:
            with _connect(client, room_id, tokens[LEADER_ID], "https://attacker.example"):
                pass
        assert wrong_origin.value.code == 1008

        with pytest.raises(WebSocketDisconnect) as non_member:
            with _connect(client, room_id, tokens[STRANGER_ID]):
                pass
        assert non_member.value.code == 1008


def test_room_websocket_sends_a_member_snapshot(tmp_path, monkeypatch):
    app, tokens = _websocket_test_app(tmp_path)
    disconnect_leave = AsyncMock(return_value=None)
    monkeypatch.setattr("cs_avatar.api.rooms.leave_room", disconnect_leave)
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        assert created.status_code == 201
        room_id = created.json()["roomId"]

        with _connect(client, room_id, tokens[LEADER_ID]) as socket:
            snapshot = socket.receive_json()
            assert snapshot["type"] == "room.snapshot"
            assert snapshot["roomId"] == room_id
            assert snapshot["players"][0]["steamId"] == LEADER_ID
    disconnect_leave.assert_awaited_once()
    assert disconnect_leave.await_args.args[1:] == (UUID(room_id), LEADER_ID)


def test_room_websocket_receives_other_members_join_and_leave_events(
    tmp_path,
    monkeypatch,
):
    app, tokens = _websocket_test_app(tmp_path)

    async def leave_member_or_skip_final_socket_cleanup(session, room_id, steam_id):
        if steam_id == LEADER_ID:
            return None
        return await service_leave_room(session, room_id, steam_id)

    monkeypatch.setattr(
        "cs_avatar.api.rooms.leave_room",
        leave_member_or_skip_final_socket_cleanup,
    )
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        room_id = created.json()["roomId"]
        link_response = client.post(
            f"/api/v1/rooms/{room_id}/invite-link",
            headers={"Origin": "https://testserver"},
        )
        invite_code = link_response.json()["inviteUrl"].split("#", 1)[1]

        with _connect(client, room_id, tokens[LEADER_ID]) as leader_socket:
            assert leader_socket.receive_json()["type"] == "room.snapshot"

            client.cookies.set(SESSION_COOKIE, tokens[MEMBER_ID])
            joined = client.post(
                "/api/v1/rooms/invitations/join",
                json={"code": invite_code},
                headers={"Origin": "https://testserver"},
            )
            assert joined.status_code == 200
            joined_event = leader_socket.receive_json()
            assert joined_event["type"] == "player.joined"
            assert joined_event["player"]["steamId"] == MEMBER_ID
            assert invite_code not in repr(joined_event)

            left = client.post(
                f"/api/v1/rooms/{room_id}/leave",
                headers={"Origin": "https://testserver"},
            )
            assert left.status_code == 204
            left_event = leader_socket.receive_json()
            assert left_event["type"] == "player.left"
            assert left_event["steamId"] == MEMBER_ID
            assert left_event["leaderSteamId"] == LEADER_ID
            assert invite_code not in repr(left_event)


def test_room_websocket_rejects_expired_sessions(tmp_path):
    app, tokens = _websocket_test_app(tmp_path)
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        room_id = created.json()["roomId"]

        with pytest.raises(WebSocketDisconnect) as expired:
            with _connect(client, room_id, tokens[EXPIRED_ID]):
                pass
        assert expired.value.code == 1008


def test_closing_one_of_multiple_room_connections_keeps_the_seat(
    tmp_path,
    monkeypatch,
):
    app, tokens = _websocket_test_app(tmp_path)
    monkeypatch.setattr(
        "cs_avatar.api.rooms.leave_room",
        AsyncMock(return_value=None),
    )
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        room_id = created.json()["roomId"]

        with _connect(client, room_id, tokens[LEADER_ID]) as first_socket:
            assert first_socket.receive_json()["type"] == "room.snapshot"
            with _connect(client, room_id, tokens[LEADER_ID]) as second_socket:
                assert second_socket.receive_json()["type"] == "room.snapshot"
                first_socket.close()
                still_member = client.get(f"/api/v1/rooms/{room_id}")
                assert still_member.status_code == 200
                assert len(still_member.json()["players"]) == 1


def test_logout_closes_only_its_session_room_connections(tmp_path, monkeypatch):
    app, tokens = _websocket_test_app(tmp_path)
    monkeypatch.setattr(
        "cs_avatar.api.rooms.leave_room",
        AsyncMock(return_value=None),
    )
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
        created = client.post(
            "/api/v1/rooms",
            headers={"Origin": "https://testserver"},
        )
        room_id = created.json()["roomId"]

        with _connect(client, room_id, tokens[LEADER_ID]) as first_socket:
            assert first_socket.receive_json()["type"] == "room.snapshot"
            with _connect(
                client,
                room_id,
                tokens["alternate_leader_session"],
            ) as second_socket:
                assert second_socket.receive_json()["type"] == "room.snapshot"
                client.cookies.set(SESSION_COOKIE, tokens[LEADER_ID])
                logout = client.post("/api/v1/auth/logout")
                assert logout.status_code == 204
                with pytest.raises(WebSocketDisconnect) as logged_out:
                    first_socket.receive_json()
                assert logged_out.value.code == 1000

                client.cookies.set(
                    SESSION_COOKIE,
                    tokens["alternate_leader_session"],
                )
                still_member = client.get(f"/api/v1/rooms/{room_id}")
                assert still_member.status_code == 200
                assert len(still_member.json()["players"]) == 1
