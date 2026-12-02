from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Player(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    steam_id: str = Field(alias="steamId", pattern=r"^[0-9]{17}$")
    persona_name: str | None = Field(default=None, alias="personaName", max_length=128)
    avatar_url: str | None = Field(default=None, alias="avatarUrl", max_length=2048)
    seat_number: int = Field(alias="seatNumber", ge=1, le=5)
    is_leader: bool = Field(alias="isLeader")


class RoomState(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    room_id: UUID = Field(alias="roomId")
    leader_steam_id: str = Field(alias="leaderSteamId", pattern=r"^[0-9]{17}$")
    players: list[Player] = Field(min_length=1, max_length=5)


class CreateRoomResponse(RoomState):
    pass


class JoinRoomRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    code: str = Field(min_length=1, max_length=128)


class InviteLinkResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    invite_url: str = Field(alias="inviteUrl", min_length=1, max_length=2048)
