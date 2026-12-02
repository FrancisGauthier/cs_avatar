import { isSafeSteamAvatarUrl } from '../auth/types';

export interface Player {
  steamId: string;
  personaName: string | null;
  avatarUrl: string | null;
  seatNumber: number;
  isLeader: boolean;
}

export interface RoomState {
  roomId: string;
  leaderSteamId: string;
  players: Player[];
}

export type RoomEvent =
  | ({ type: 'room.snapshot' } & RoomState)
  | { type: 'player.joined'; player: Player }
  | {
      type: 'player.left';
      steamId: string;
      personaName: string | null;
      seatNumber: number;
      leaderSteamId: string;
    }
  | { type: 'room.closed'; roomId: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function isSteamId(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9]{17}$/.test(value);
}

function isRoomId(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
  );
}

function parsePlayer(value: unknown): Player {
  if (!isRecord(value)) {
    throw new Error('The room player is malformed');
  }

  const { steamId, personaName, avatarUrl, seatNumber, isLeader } = value;
  if (
    !isSteamId(steamId) ||
    (personaName !== null &&
      (typeof personaName !== 'string' || personaName.length > 128)) ||
    (avatarUrl !== null && typeof avatarUrl !== 'string') ||
    typeof seatNumber !== 'number' ||
    !Number.isInteger(seatNumber) ||
    seatNumber < 1 ||
    seatNumber > 5 ||
    typeof isLeader !== 'boolean'
  ) {
    throw new Error('The room player is malformed');
  }

  return {
    steamId,
    personaName,
    avatarUrl: isSafeSteamAvatarUrl(avatarUrl) ? avatarUrl : null,
    seatNumber,
    isLeader,
  };
}

export function parseRoomState(value: unknown): RoomState {
  if (
    !isRecord(value) ||
    !isRoomId(value.roomId) ||
    !isSteamId(value.leaderSteamId) ||
    !Array.isArray(value.players) ||
    value.players.length < 1 ||
    value.players.length > 5
  ) {
    throw new Error('The room response is malformed');
  }

  const players = value.players.map(parsePlayer);
  const seats = new Set(players.map((player) => player.seatNumber));
  const identities = new Set(players.map((player) => player.steamId));
  const leader = players.find((player) => player.steamId === value.leaderSteamId);
  if (
    seats.size !== players.length ||
    identities.size !== players.length ||
    !leader ||
    players.some((player) => player.isLeader !== (player === leader))
  ) {
    throw new Error('The room response is malformed');
  }

  return {
    roomId: value.roomId,
    leaderSteamId: value.leaderSteamId,
    players,
  };
}

export function parseRoomEvent(value: unknown): RoomEvent {
  if (!isRecord(value) || typeof value.type !== 'string') {
    throw new Error('The room event is malformed');
  }

  if (value.type === 'room.snapshot') {
    const state = parseRoomState(value);
    return { type: 'room.snapshot', ...state };
  }

  if (value.type === 'player.joined') {
    return { type: 'player.joined', player: parsePlayer(value.player) };
  }

  if (value.type === 'player.left') {
    const { steamId, personaName, seatNumber, leaderSteamId } = value;
    if (
      !isSteamId(steamId) ||
      (personaName !== null &&
        (typeof personaName !== 'string' || personaName.length > 128)) ||
      typeof seatNumber !== 'number' ||
      !Number.isInteger(seatNumber) ||
      seatNumber < 1 ||
      seatNumber > 5 ||
      !isSteamId(leaderSteamId)
    ) {
      throw new Error('The room event is malformed');
    }
    return { type: 'player.left', steamId, personaName, seatNumber, leaderSteamId };
  }

  if (value.type === 'room.closed' && isRoomId(value.roomId)) {
    return { type: 'room.closed', roomId: value.roomId };
  }

  throw new Error('The room event is malformed');
}
