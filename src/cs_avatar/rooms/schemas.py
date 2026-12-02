from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Player(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    steam_id: str = Field(alias="steamId", pattern=r"^[0-9]{17}$")
    persona_name: str | None = Field(default=None, alias="personaName", max_length=128)
    avatar_url: str | None = Field(default=None, alias="avatarUrl", max_length=2048)
    theme_name: str | None = Field(default=None, alias="themeName", max_length=128)
    theme_image: str | None = Field(
        default=None,
        alias="themeImage",
        pattern=r"^/room-avatar-presets/assets/[A-Za-z0-9._-]+$",
        max_length=2048,
    )
    seat_number: int = Field(alias="seatNumber", ge=1, le=5)
    is_leader: bool = Field(alias="isLeader")


class PresetRole(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    position: int = Field(ge=1, le=5)
    player_name: str = Field(alias="playerName", min_length=1, max_length=128)
    image: str = Field(
        pattern=r"^/room-avatar-presets/assets/[A-Za-z0-9._-]+$",
        max_length=2048,
    )


class Preset(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=280)
    roles: list[PresetRole] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def has_one_role_per_seat(self) -> "Preset":
        if {role.position for role in self.roles} != {1, 2, 3, 4, 5}:
            raise ValueError("preset roles must cover positions 1 through 5 exactly once")
        return self


class PresetCatalog(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    schema_version: Literal[1] = Field(alias="schemaVersion")
    presets: list[Preset]

    @model_validator(mode="after")
    def has_unique_preset_ids(self) -> "PresetCatalog":
        ids = [preset.id for preset in self.presets]
        if len(ids) != len(set(ids)):
            raise ValueError("preset ids must be unique")
        return self


class AvatarAssignment(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    steam_id: str = Field(alias="steamId", pattern=r"^[0-9]{17}$")
    seat_number: int = Field(alias="seatNumber", ge=1, le=5)
    player_name: str = Field(alias="playerName", min_length=1, max_length=128)
    image: str = Field(
        pattern=r"^/room-avatar-presets/assets/[A-Za-z0-9._-]+$",
        max_length=2048,
    )


class AvatarVote(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    steam_id: str = Field(alias="steamId", pattern=r"^[0-9]{17}$")
    seat_number: int = Field(alias="seatNumber", ge=1, le=5)
    vote: Literal["YES", "NO"] | None


class ProfileUpdateOutcomeView(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    steam_id: str = Field(alias="steamId", pattern=r"^[0-9]{17}$")
    status: Literal["UNAVAILABLE"]
    message: str | None = Field(default=None, max_length=256)


class AvatarProposalView(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    proposal_id: UUID = Field(alias="proposalId")
    preset_id: str = Field(alias="presetId", min_length=1, max_length=64)
    preset_name: str = Field(alias="presetName", min_length=1, max_length=80)
    status: Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED"]
    assignments: list[AvatarAssignment]
    votes: list[AvatarVote]
    profile_update_outcomes: list[ProfileUpdateOutcomeView] = Field(
        alias="profileUpdateOutcomes"
    )


class CreateAvatarProposalRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    preset_id: str = Field(alias="presetId", min_length=1, max_length=64)


class AvatarVoteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    vote: Literal["YES", "NO"]


class RoomState(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    room_id: UUID = Field(alias="roomId")
    leader_steam_id: str = Field(alias="leaderSteamId", pattern=r"^[0-9]{17}$")
    players: list[Player] = Field(min_length=1, max_length=5)
    avatar_proposal: AvatarProposalView | None = Field(alias="avatarProposal")


class CreateRoomResponse(RoomState):
    pass


class JoinRoomRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    code: str = Field(min_length=1, max_length=128)


class InviteLinkResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    invite_url: str = Field(alias="inviteUrl", min_length=1, max_length=2048)
