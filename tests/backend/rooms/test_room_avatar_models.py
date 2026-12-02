from uuid import uuid4

import pytest
from pydantic import ValidationError

from cs_avatar.persistence.models import (
    AvatarProposalStatus,
    AvatarVoteValue,
    ProfileUpdateOutcome,
    RoomAvatarProposal,
    RoomAvatarVote,
    RoomMember,
)
from cs_avatar.rooms.schemas import Preset, RoomState


def test_room_member_theme_overrides_are_nullable_and_bounded():
    columns = RoomMember.__table__.c

    assert columns.theme_name.nullable
    assert columns.theme_name.type.length == 128
    assert columns.theme_image_path.nullable
    assert columns.theme_image_path.type.length == 2048


def test_only_one_pending_proposal_is_allowed_per_room():
    pending_index = next(
        index
        for index in RoomAvatarProposal.__table__.indexes
        if index.name == "uq_room_avatar_proposal_pending_room"
    )

    assert pending_index.unique
    assert tuple(column.name for column in pending_index.columns) == ("room_id",)
    assert str(pending_index.dialect_options["postgresql"]["where"]) == (
        "status = 'PENDING'"
    )


def test_votes_are_unique_per_account_and_proposal():
    primary_key = RoomAvatarVote.__table__.primary_key

    assert {column.name for column in primary_key.columns} == {
        "proposal_id",
        "steam_id",
    }
    assert {vote.value for vote in AvatarVoteValue} == {"YES", "NO"}


def test_proposal_lifecycle_has_only_defined_terminal_states():
    assert {status.value for status in AvatarProposalStatus} == {
        "PENDING",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    }


def test_profile_update_outcome_only_records_the_unsupported_capability():
    status_check = next(
        constraint
        for constraint in ProfileUpdateOutcome.__table__.constraints
        if constraint.name == "ck_room_avatar_profile_outcome_status"
    )

    assert "UNAVAILABLE" in str(status_check.sqltext)


def test_room_state_wire_schema_includes_theme_fields_and_nullable_proposal():
    room_state = RoomState.model_validate(
        {
            "roomId": str(uuid4()),
            "leaderSteamId": "76561198000000000",
            "players": [
                {
                    "steamId": "76561198000000000",
                    "seatNumber": 1,
                    "isLeader": True,
                    "themeName": None,
                    "themeImage": None,
                }
            ],
            "avatarProposal": None,
        }
    )

    assert room_state.model_dump(by_alias=True)["avatarProposal"] is None
    assert room_state.model_dump(by_alias=True)["players"][0]["themeName"] is None


def test_preset_schema_requires_each_seat_position_exactly_once():
    with pytest.raises(ValidationError, match="cover positions 1 through 5"):
        Preset.model_validate(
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
                    for position in (1, 2, 3, 4, 4)
                ],
            }
        )
