from datetime import UTC, datetime, timedelta
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.api.room_dependencies import get_room_session, require_same_origin
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import AuthSession, ProfileStatus, SteamIdentity

STEAM_ID = "76561198000000000"
SESSION_TOKEN = "room-dependency-test-session"


def _include_dependency_probes(app) -> None:
    router = APIRouter()

    @router.get("/test/room-session")
    async def room_session(
        room_session: Annotated[AuthSession, Depends(get_room_session)],
    ) -> dict[str, str]:
        return {"steamId": room_session.steam_id}

    @router.post(
        "/test/room-origin",
        dependencies=[Depends(require_same_origin)],
    )
    async def room_origin() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(router)


@pytest.mark.asyncio
async def test_room_session_requires_an_active_signed_in_account(app_client):
    app, client = app_client
    _include_dependency_probes(app)

    assert (await client.get("/test/room-session")).status_code == 401

    async with app.state.session_factory() as session:
        session.add(SteamIdentity(steam_id=STEAM_ID))
        session.add(
            AuthSession(
                id_digest=digest_secret(app.state.settings.session_secret, SESSION_TOKEN),
                steam_id=STEAM_ID,
                persona_name="Room Player",
                avatar_url=None,
                profile_status=ProfileStatus.AVAILABLE,
                created_at=datetime.now(UTC),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await session.commit()

    client.cookies.set(SESSION_COOKIE, SESSION_TOKEN)
    response = await client.get("/test/room-session")
    assert response.status_code == 200
    assert response.json() == {"steamId": STEAM_ID}


@pytest.mark.asyncio
async def test_room_session_rejects_expired_sessions(app_client):
    app, client = app_client
    _include_dependency_probes(app)
    async with app.state.session_factory() as session:
        session.add(SteamIdentity(steam_id=STEAM_ID))
        session.add(
            AuthSession(
                id_digest=digest_secret(app.state.settings.session_secret, SESSION_TOKEN),
                steam_id=STEAM_ID,
                persona_name="Room Player",
                avatar_url=None,
                profile_status=ProfileStatus.AVAILABLE,
                created_at=datetime.now(UTC) - timedelta(hours=2),
                expires_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
        await session.commit()

    client.cookies.set(SESSION_COOKIE, SESSION_TOKEN)
    assert (await client.get("/test/room-session")).status_code == 401


@pytest.mark.asyncio
async def test_room_state_changing_requests_require_exact_configured_origin(app_client):
    app, client = app_client
    _include_dependency_probes(app)

    allowed = await client.post(
        "/test/room-origin",
        headers={"Origin": app.state.settings.public_app_origin},
    )
    wrong = await client.post(
        "/test/room-origin",
        headers={"Origin": "https://attacker.example"},
    )
    missing = await client.post("/test/room-origin")

    assert allowed.status_code == 200
    assert wrong.status_code == 403
    assert missing.status_code == 403
