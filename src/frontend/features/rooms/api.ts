import {
  parseAvatarProposal,
  parsePresetCatalog,
  parseRoomEvent,
  parseRoomState,
  type AvatarProposal,
  type PresetCatalog,
  type RoomEvent,
  type RoomState,
} from './types';

export class RoomApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'RoomApiError';
  }
}

function errorMessage(status: number): string {
  if (status === 401) {
    return 'Sign in with Steam to continue.';
  }
  if (status === 403) {
    return 'You are not allowed to perform this room action.';
  }
  if (status === 404) {
    return 'This room or invitation link is unavailable.';
  }
  if (status === 409) {
    return 'This room is full.';
  }
  return 'The room request could not be completed. Please try again.';
}

function proposalErrorMessage(status: number): string {
  if (status === 404) {
    return 'This room proposal is unavailable.';
  }
  if (status === 409) {
    return 'This proposal is no longer pending. Refresh the room to see its latest state.';
  }
  return errorMessage(status);
}

async function postJson(url: string, payload?: unknown): Promise<Response> {
  const init: RequestInit = {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
  };
  if (payload !== undefined) {
    init.body = JSON.stringify(payload);
  }
  return fetch(url, init);
}

export async function createRoom(): Promise<RoomState> {
  const response = await postJson('/api/v1/rooms');
  if (!response.ok) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }
  return parseRoomState(await response.json());
}

export async function getInviteLink(roomId: string): Promise<string> {
  const response = await postJson(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/invite-link`,
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }

  const payload: unknown = await response.json();
  if (
    typeof payload !== 'object' ||
    payload === null ||
    !('inviteUrl' in payload) ||
    typeof payload.inviteUrl !== 'string'
  ) {
    throw new RoomApiError(0, 'The room invitation link is malformed.');
  }

  let url: URL;
  try {
    url = new URL(payload.inviteUrl);
  } catch {
    throw new RoomApiError(0, 'The room invitation link is malformed.');
  }
  if (
    url.origin !== window.location.origin ||
    url.pathname !== '/r' ||
    url.search !== '' ||
    !/^[A-Za-z0-9_-]{43}$/.test(url.hash.slice(1))
  ) {
    throw new RoomApiError(0, 'The room invitation link is malformed.');
  }
  return url.toString();
}

export async function joinRoom(code: string): Promise<RoomState> {
  const response = await postJson('/api/v1/rooms/invitations/join', { code });
  if (!response.ok) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }
  return parseRoomState(await response.json());
}

export async function getRoom(roomId: string): Promise<RoomState> {
  const response = await fetch(
    `/api/v1/rooms/${encodeURIComponent(roomId)}`,
    {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    },
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }
  return parseRoomState(await response.json());
}

export async function getAvatarPresets(roomId: string): Promise<PresetCatalog> {
  const response = await fetch(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/avatar-presets`,
    {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    },
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }
  return parsePresetCatalog(await response.json());
}

export async function createAvatarProposal(
  roomId: string,
  presetId: string,
): Promise<AvatarProposal> {
  const response = await postJson(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/avatar-proposals`,
    { presetId },
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, proposalErrorMessage(response.status));
  }
  return parseAvatarProposal(await response.json());
}

export async function voteAvatarProposal(
  roomId: string,
  proposalId: string,
  vote: 'YES' | 'NO',
): Promise<AvatarProposal> {
  const response = await postJson(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/avatar-proposals/${encodeURIComponent(proposalId)}/vote`,
    { vote },
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, proposalErrorMessage(response.status));
  }
  return parseAvatarProposal(await response.json());
}

export async function cancelAvatarProposal(
  roomId: string,
  proposalId: string,
): Promise<AvatarProposal> {
  const response = await postJson(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/avatar-proposals/${encodeURIComponent(proposalId)}/cancel`,
  );
  if (!response.ok) {
    throw new RoomApiError(response.status, proposalErrorMessage(response.status));
  }
  return parseAvatarProposal(await response.json());
}

export async function leaveRoom(roomId: string): Promise<void> {
  const response = await fetch(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/leave`,
    {
      method: 'POST',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    },
  );
  if (response.status !== 204) {
    throw new RoomApiError(response.status, errorMessage(response.status));
  }
}

export function connectRoomSocket(
  roomId: string,
  onEvent: (event: RoomEvent) => void,
  onError: (error: Error) => void,
): WebSocket {
  const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const socket = new WebSocket(
    `${scheme}//${window.location.host}/api/v1/rooms/${encodeURIComponent(roomId)}/events`,
  );
  socket.onmessage = (message: MessageEvent<unknown>) => {
    if (typeof message.data !== 'string') {
      onError(new Error('The room event payload is malformed.'));
      socket.close(1003);
      return;
    }
    try {
      onEvent(parseRoomEvent(JSON.parse(message.data) as unknown));
    } catch (error) {
      onError(
        error instanceof Error
          ? error
          : new Error('The room event payload is malformed.'),
      );
      socket.close(1003);
    }
  };
  socket.onerror = () => {
    onError(new Error('Live room updates are temporarily unavailable.'));
  };
  return socket;
}
