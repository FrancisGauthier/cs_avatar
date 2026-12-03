import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from cs_avatar.api.auth import SESSION_COOKIE
from cs_avatar.auth.security import digest_secret
from cs_avatar.persistence.models import (
    AuthSession,
    ProfileStatus,
    RoomMember,
    SteamIdentity,
)
from cs_avatar.room_avatar_presets import PresetCatalogError, load_preset_catalog
from cs_avatar.rooms.schemas import PresetCatalog

LEADER_STEAM_ID = "76561198000000000"
MEMBER_STEAM_ID = "76561198000000001"


def test_application_catalog_includes_authorized_tmnt_preset_and_assets():
    catalog = load_preset_catalog()

    preset = next((preset for preset in catalog.presets if preset.id == "tmnt"), None)
    assert preset is not None
    assert preset.id == "tmnt"
    assert preset.name == "TMNT"
    assert preset.description == "Teenage Mutant Ninja Turtles"
    assert [(role.position, role.player_name) for role in preset.roles] == [
        (1, "Raphael"),
        (2, "Splinter"),
        (3, "Donatello"),
        (4, "Leonardo"),
        (5, "Michelangelo"),
    ]


def _catalog_data(image: str = "/room-avatar-presets/assets/player-1.png") -> dict:
    return {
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
                        "image": image,
                    }
                    for position in range(1, 6)
                ],
            }
        ],
    }


def _write_catalog(tmp_path: Path, image: str) -> tuple[Path, Path]:
    catalog_path = tmp_path / "catalog.json"
    asset_root = tmp_path / "public"
    asset = asset_root / "room-avatar-presets" / "assets" / "player-1.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"test")
    catalog_path.write_text(json.dumps(_catalog_data(image)), encoding="utf-8")
    return catalog_path, asset_root


async def _sign_in(app, client, steam_id: str, persona_name: str) -> None:
    token = f"avatar-test-session-{secrets.token_urlsafe(18)}"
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


def test_catalog_loader_rejects_unsafe_image_paths(tmp_path):
    catalog_path, asset_root = _write_catalog(
        tmp_path,
        "/room-avatar-presets/assets/../../outside.png",
    )

    with pytest.raises(PresetCatalogError):
        load_preset_catalog(catalog_path, asset_root)


def test_catalog_loader_rejects_missing_image_files(tmp_path):
    catalog_path = tmp_path / "catalog.json"
    asset_root = tmp_path / "public"
    catalog_path.write_text(json.dumps(_catalog_data()), encoding="utf-8")

    with pytest.raises(PresetCatalogError, match="asset"):
        load_preset_catalog(catalog_path, asset_root)


def test_catalog_schema_rejects_duplicate_preset_ids():
    catalog = _catalog_data()
    catalog["presets"].append(catalog["presets"][0])

    with pytest.raises(ValidationError, match="preset ids must be unique"):
        PresetCatalog.model_validate(catalog)


@pytest.mark.asyncio
async def test_proposal_assigns_roles_by_occupied_seat_order(app_client):
    app, leader_client = app_client
    app.state.preset_catalog = PresetCatalog.model_validate(_catalog_data())
    await _sign_in(app, leader_client, LEADER_STEAM_ID, "Room Leader")
    headers = {"Origin": app.state.settings.public_app_origin}
    room_response = await leader_client.post("/api/v1/rooms", headers=headers)
    room_id = UUID(room_response.json()["roomId"])
    catalog_response = await leader_client.get(
        f"/api/v1/rooms/{room_id}/avatar-presets"
    )
    assert catalog_response.status_code == 200
    assert catalog_response.json()["presets"][0]["id"] == "test-theme"
    async with app.state.session_factory() as session:
        session.add(SteamIdentity(steam_id=MEMBER_STEAM_ID))
        session.add(
            RoomMember(
                room_id=room_id,
                steam_id=MEMBER_STEAM_ID,
                seat_number=4,
                persona_name="Room Member",
                avatar_url=None,
            )
        )
        await session.commit()

    proposed = await leader_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals",
        json={"presetId": "test-theme"},
        headers=headers,
    )

    assert proposed.status_code == 201
    assert proposed.json()["assignments"] == [
        {
            "steamId": LEADER_STEAM_ID,
            "seatNumber": 1,
            "playerName": "Player 1",
            "image": "/room-avatar-presets/assets/player-1.png",
        },
        {
            "steamId": MEMBER_STEAM_ID,
            "seatNumber": 4,
            "playerName": "Player 2",
            "image": "/room-avatar-presets/assets/player-1.png",
        },
    ]
    room_state = await leader_client.get(f"/api/v1/rooms/{room_id}")
    assert room_state.json()["avatarProposal"] == proposed.json()

    async with app.state.session_factory() as session:
        members = list(
            (
                await session.scalars(
                    select(RoomMember)
                    .where(RoomMember.room_id == room_id)
                    .order_by(RoomMember.seat_number)
                )
            ).all()
        )
    assert [member.theme_name for member in members] == [None, None]


@pytest.mark.asyncio
async def test_only_the_room_leader_can_propose_a_preset(app_client):
    app, leader_client = app_client
    app.state.preset_catalog = PresetCatalog.model_validate(_catalog_data())
    await _sign_in(app, leader_client, LEADER_STEAM_ID, "Room Leader")
    headers = {"Origin": app.state.settings.public_app_origin}
    created = await leader_client.post("/api/v1/rooms", headers=headers)
    room_id = created.json()["roomId"]

    member_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url=app.state.settings.public_app_origin,
    )
    await _sign_in(app, member_client, MEMBER_STEAM_ID, "Room Member")
    link = await leader_client.post(f"/api/v1/rooms/{room_id}/invite-link", headers=headers)
    joined = await member_client.post(
        "/api/v1/rooms/invitations/join",
        json={"code": link.json()["inviteUrl"].rsplit("#", 1)[1]},
        headers=headers,
    )
    assert joined.status_code == 200
    denied = await member_client.post(
        f"/api/v1/rooms/{room_id}/avatar-proposals",
        json={"presetId": "test-theme"},
        headers=headers,
    )

    assert denied.status_code == 403
    await member_client.aclose()
