import { isSafeSteamAvatarUrl } from '../auth/types';

export interface Player {
  steamId: string;
  personaName: string | null;
  avatarUrl: string | null;
  themeName: string | null;
  themeImage: string | null;
  seatNumber: number;
  isLeader: boolean;
}

export interface PresetRole {
  position: number;
  playerName: string;
  image: string;
}

export interface Preset {
  id: string;
  name: string;
  description: string;
  roles: PresetRole[];
}

export interface PresetCatalog {
  schemaVersion: 1;
  presets: Preset[];
}

export interface AvatarAssignment {
  steamId: string;
  seatNumber: number;
  playerName: string;
  image: string;
}

export interface AvatarVote {
  steamId: string;
  seatNumber: number;
  vote: 'YES' | 'NO' | null;
}

export interface ProfileUpdateOutcome {
  steamId: string;
  status: 'UNAVAILABLE';
  message: string | null;
}

export interface AvatarProposal {
  proposalId: string;
  presetId: string;
  presetName: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
  assignments: AvatarAssignment[];
  votes: AvatarVote[];
  profileUpdateOutcomes: ProfileUpdateOutcome[];
}

export interface RoomState {
  roomId: string;
  leaderSteamId: string;
  players: Player[];
  avatarProposal: AvatarProposal | null;
}

export type RoomEvent =
  | ({ type: 'room.snapshot' } & RoomState)
  | { type: 'avatar-proposal.updated'; proposal: AvatarProposal }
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

function isSafePresetImagePath(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^\/room-avatar-presets\/assets\/[A-Za-z0-9._-]+$/.test(value) &&
    value.length <= 2048
  );
}

function parsePlayer(value: unknown): Player {
  if (!isRecord(value)) {
    throw new Error('The room player is malformed');
  }

  const {
    steamId,
    personaName,
    avatarUrl,
    themeName = null,
    themeImage = null,
    seatNumber,
    isLeader,
  } = value;
  if (
    !isSteamId(steamId) ||
    (personaName !== null &&
      (typeof personaName !== 'string' || personaName.length > 128)) ||
    (avatarUrl !== null && typeof avatarUrl !== 'string') ||
    (themeName !== null &&
      (typeof themeName !== 'string' || themeName.length > 128)) ||
    (themeImage !== null && !isSafePresetImagePath(themeImage)) ||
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
    themeName,
    themeImage,
    seatNumber,
    isLeader,
  };
}

function parseAvatarAssignment(value: unknown): AvatarAssignment {
  if (!isRecord(value)) {
    throw new Error('The avatar assignment is malformed');
  }
  const { steamId, seatNumber, playerName, image } = value;
  if (
    !isSteamId(steamId) ||
    typeof seatNumber !== 'number' ||
    !Number.isInteger(seatNumber) ||
    seatNumber < 1 ||
    seatNumber > 5 ||
    typeof playerName !== 'string' ||
    playerName.length < 1 ||
    playerName.length > 128 ||
    !isSafePresetImagePath(image)
  ) {
    throw new Error('The avatar assignment is malformed');
  }
  return { steamId, seatNumber, playerName, image };
}

function parseAvatarVote(value: unknown): AvatarVote {
  if (!isRecord(value)) {
    throw new Error('The avatar vote is malformed');
  }
  const { steamId, seatNumber, vote } = value;
  if (
    !isSteamId(steamId) ||
    typeof seatNumber !== 'number' ||
    !Number.isInteger(seatNumber) ||
    seatNumber < 1 ||
    seatNumber > 5 ||
    (vote !== null && vote !== 'YES' && vote !== 'NO')
  ) {
    throw new Error('The avatar vote is malformed');
  }
  return { steamId, seatNumber, vote };
}

function parseProfileUpdateOutcome(value: unknown): ProfileUpdateOutcome {
  if (!isRecord(value)) {
    throw new Error('The profile update outcome is malformed');
  }
  const { steamId, status, message = null } = value;
  if (
    !isSteamId(steamId) ||
    status !== 'UNAVAILABLE' ||
    (message !== null &&
      (typeof message !== 'string' || message.length > 256))
  ) {
    throw new Error('The profile update outcome is malformed');
  }
  return { steamId, status, message };
}

export function parseAvatarProposal(value: unknown): AvatarProposal {
  if (!isRecord(value)) {
    throw new Error('The avatar proposal is malformed');
  }
  const {
    proposalId,
    presetId,
    presetName,
    status,
    assignments,
    votes,
    profileUpdateOutcomes,
  } = value;
  if (
    typeof proposalId !== 'string' ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
      proposalId,
    ) ||
    typeof presetId !== 'string' ||
    presetId.length < 1 ||
    presetId.length > 64 ||
    typeof presetName !== 'string' ||
    presetName.length < 1 ||
    presetName.length > 80 ||
    (status !== 'PENDING' &&
      status !== 'APPROVED' &&
      status !== 'REJECTED' &&
      status !== 'CANCELLED') ||
    !Array.isArray(assignments) ||
    !Array.isArray(votes) ||
    !Array.isArray(profileUpdateOutcomes)
  ) {
    throw new Error('The avatar proposal is malformed');
  }

  const parsedAssignments = assignments.map(parseAvatarAssignment);
  const parsedVotes = votes.map(parseAvatarVote);
  const parsedOutcomes = profileUpdateOutcomes.map(parseProfileUpdateOutcome);
  const assignmentSteamIds = new Set(
    parsedAssignments.map((assignment) => assignment.steamId),
  );
  const voteSteamIds = new Set(parsedVotes.map((vote) => vote.steamId));
  const assignmentSeats = new Set(
    parsedAssignments.map((assignment) => assignment.seatNumber),
  );
  const voteSeats = new Set(parsedVotes.map((vote) => vote.seatNumber));
  const outcomeSteamIds = new Set(
    parsedOutcomes.map((outcome) => outcome.steamId),
  );
  const electorateSeats = new Map(
    parsedAssignments.map((assignment) => [
      assignment.steamId,
      assignment.seatNumber,
    ]),
  );
  if (
    assignmentSteamIds.size !== parsedAssignments.length ||
    voteSteamIds.size !== parsedVotes.length ||
    assignmentSeats.size !== parsedAssignments.length ||
    voteSeats.size !== parsedVotes.length ||
    parsedAssignments.length > 5 ||
    parsedVotes.length > 5 ||
    parsedVotes.length !== parsedAssignments.length ||
    parsedVotes.some(
      (vote) => electorateSeats.get(vote.steamId) !== vote.seatNumber,
    ) ||
    outcomeSteamIds.size !== parsedOutcomes.length ||
    parsedOutcomes.some((outcome) => !assignmentSteamIds.has(outcome.steamId)) ||
    (status === 'APPROVED' &&
      parsedOutcomes.length !== parsedAssignments.length) ||
    (status !== 'APPROVED' && parsedOutcomes.length !== 0)
  ) {
    throw new Error('The avatar proposal is malformed');
  }

  return {
    proposalId,
    presetId,
    presetName,
    status,
    assignments: parsedAssignments,
    votes: parsedVotes,
    profileUpdateOutcomes: parsedOutcomes,
  };
}

export function parsePresetCatalog(value: unknown): PresetCatalog {
  if (
    !isRecord(value) ||
    value.schemaVersion !== 1 ||
    !Array.isArray(value.presets)
  ) {
    throw new Error('The preset catalog is malformed');
  }
  const ids = new Set<string>();
  const presets = value.presets.map((candidate) => {
    if (!isRecord(candidate)) {
      throw new Error('The preset catalog is malformed');
    }
    const { id, name, description, roles } = candidate;
    if (
      typeof id !== 'string' ||
      !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id) ||
      id.length > 64 ||
      ids.has(id) ||
      typeof name !== 'string' ||
      name.length < 1 ||
      name.length > 80 ||
      typeof description !== 'string' ||
      description.length < 1 ||
      description.length > 280 ||
      !Array.isArray(roles) ||
      roles.length !== 5
    ) {
      throw new Error('The preset catalog is malformed');
    }
    ids.add(id);
    const positions = new Set<number>();
    const parsedRoles = roles.map((role) => {
      if (!isRecord(role)) {
        throw new Error('The preset catalog is malformed');
      }
      const { position, playerName, image } = role;
      if (
        typeof position !== 'number' ||
        !Number.isInteger(position) ||
        position < 1 ||
        position > 5 ||
        positions.has(position) ||
        typeof playerName !== 'string' ||
        playerName.length < 1 ||
        playerName.length > 128 ||
        !isSafePresetImagePath(image)
      ) {
        throw new Error('The preset catalog is malformed');
      }
      positions.add(position);
      return { position, playerName, image };
    });
    if (positions.size !== 5) {
      throw new Error('The preset catalog is malformed');
    }
    return { id, name, description, roles: parsedRoles };
  });
  return { schemaVersion: 1, presets };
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

  const avatarProposal =
    value.avatarProposal === undefined || value.avatarProposal === null
      ? null
      : parseAvatarProposal(value.avatarProposal);

  return {
    roomId: value.roomId,
    leaderSteamId: value.leaderSteamId,
    players,
    avatarProposal,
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

  if (value.type === 'avatar-proposal.updated') {
    return {
      type: 'avatar-proposal.updated',
      proposal: parseAvatarProposal(value.avatarProposal),
    };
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
