import logging
import secrets
from datetime import UTC, datetime, timedelta

import pytest

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import AuthSession, ProfileStatus, SteamIdentity

LEADER_ID = "76561198000000000"
MEMBER_ID = "76561198000000001"


@pytest.mark.asyncio
async def test_invite_code_is_not_written_to_application_logs(app_client, caplog):
    app, client = app_client
    settings = app.state.settings
    leader_token = secrets.token_urlsafe(32)
    member_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    async with app.state.session_factory() as session:
        for steam_id, token in (
            (LEADER_ID, leader_token),
            (MEMBER_ID, member_token),
        ):
            session.add(SteamIdentity(steam_id=steam_id))
            session.add(
                AuthSession(
                    id_digest=digest_secret(settings.session_secret, token),
                    steam_id=steam_id,
                    persona_name="Room player",
                    avatar_url=None,
                    profile_status=ProfileStatus.AVAILABLE,
                    created_at=now,
                    expires_at=now + timedelta(hours=1),
                )
            )
        await session.commit()

    caplog.set_level(logging.DEBUG)
    client.cookies.set(SESSION_COOKIE, leader_token)
    created = await client.post(
        "/api/v1/rooms",
        headers={"Origin": settings.public_app_origin},
    )
    assert created.status_code == 201
    room_id = created.json()["roomId"]
    link = await client.post(
        f"/api/v1/rooms/{room_id}/invite-link",
        headers={"Origin": settings.public_app_origin},
    )
    assert link.status_code == 200
    invite_code = link.json()["inviteUrl"].split("#", 1)[1]

    client.cookies.set(SESSION_COOKIE, member_token)
    joined = await client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": invite_code},
        headers={"Origin": settings.public_app_origin},
    )

    assert joined.status_code == 200
    assert invite_code not in caplog.text
