import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

import RoomLobby from '../../../../src/frontend/features/rooms/RoomLobby';
import type { SteamSession } from '../../../../src/frontend/features/auth/types';

const profile: SteamSession = {
  steamId: '76561198000000000',
  personaName: 'Room Leader',
  avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
  profileStatus: 'AVAILABLE',
};

const roomState = {
  roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
  leaderSteamId: profile.steamId,
  players: [
    {
      steamId: profile.steamId,
      personaName: profile.personaName,
      avatarUrl: profile.avatarUrl,
      seatNumber: 1,
      isLeader: true,
    },
  ],
};

class TestWebSocket {
  static instances: TestWebSocket[] = [];

  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  close = vi.fn();

  constructor(readonly url: string) {
    TestWebSocket.instances.push(this);
  }
}

function jsonResponse(value: unknown, status = 200): Response {
  return new Response(JSON.stringify(value), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function emptyCatalogResponse(): Response {
  return jsonResponse({ schemaVersion: 1, presets: [] });
}

describe('room lobby', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.history.replaceState(null, '', '/');
    TestWebSocket.instances = [];
    vi.stubGlobal('WebSocket', TestWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('creates a room and copies the loaded invitation link', async () => {
    const inviteUrl = `${window.location.origin}/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG`;
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(roomState, 201))
      .mockResolvedValueOnce(jsonResponse({ inviteUrl }))
      .mockResolvedValueOnce(emptyCatalogResponse());
    vi.stubGlobal('fetch', fetchMock);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    });

    render(<RoomLobby profile={profile} />);
    expect(
      within(screen.getByRole('list', { name: 'Room setup steps' }))
        .getAllByRole('listitem')[0],
    ).toHaveAttribute('aria-current', 'step');
    fireEvent.click(screen.getByRole('button', { name: 'Create room' }));

    expect(await screen.findByText('Room Leader')).toBeVisible();
    expect(screen.getByText('Leader')).toBeVisible();
    expect(
      within(screen.getByRole('list', { name: 'Room setup steps' }))
        .getAllByRole('listitem')[1],
    ).toHaveAttribute('aria-current', 'step');
    fireEvent.click(screen.getByRole('button', { name: 'Copy room link' }));

    await waitFor(() => expect(writeText).toHaveBeenCalledWith(inviteUrl));
    expect(await screen.findByText('Room link copied to clipboard.')).toBeVisible();
  });

  it('shows a recoverable error when clipboard copying fails', async () => {
    const inviteUrl = `${window.location.origin}/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG`;
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(roomState, 201))
        .mockResolvedValueOnce(jsonResponse({ inviteUrl }))
        .mockResolvedValueOnce(emptyCatalogResponse()),
    );
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText: vi.fn().mockRejectedValue(new Error('clipboard denied')) },
    });

    render(<RoomLobby profile={profile} />);
    fireEvent.click(screen.getByRole('button', { name: 'Create room' }));

    fireEvent.click(await screen.findByRole('button', { name: 'Copy room link' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not copy/i);
    expect(screen.getByLabelText('Room invitation link')).toHaveValue(inviteUrl);
  });

  it('joins from the invite fragment and removes it after successful join', async () => {
    const inviteCode = 'abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(roomState))
      .mockResolvedValueOnce(emptyCatalogResponse());
    vi.stubGlobal('fetch', fetchMock);
    window.history.replaceState(null, '', `/r#${inviteCode}`);
    window.sessionStorage.setItem('cs-avatar-room-invite', inviteCode);

    render(<RoomLobby profile={profile} initialInviteCode={inviteCode} />);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/rooms/invitations/join',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ code: inviteCode }),
        }),
      );
    });
    expect(await screen.findByRole('list', { name: 'Room seats' })).toBeVisible();
    expect(window.location.hash).toBe('');
    expect(window.sessionStorage.getItem('cs-avatar-room-invite')).toBeNull();
  });

  it('shows an unavailable message when the invitation cannot be joined', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(
        jsonResponse({ detail: 'Invitation is unavailable' }, 404),
      ),
    );

    render(
      <RoomLobby
        profile={profile}
        initialInviteCode="invalid-code"
      />,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(/unavailable/i);
  });

  it('explains when a valid invitation points to a full room', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(
        jsonResponse({ detail: 'Room is full' }, 409),
      ),
    );

    render(
      <RoomLobby
        profile={profile}
        initialInviteCode="abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG"
      />,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(/room is full/i);
  });

  it('renders all five seats with safe profile fallbacks', async () => {
    const roster = {
      ...roomState,
      players: [
        roomState.players[0],
        {
          steamId: '76561198000000001',
          personaName: null,
          avatarUrl: 'https://attacker.example/avatar.png',
          seatNumber: 2,
          isLeader: false,
        },
      ],
    };
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(roster))
        .mockResolvedValueOnce(emptyCatalogResponse()),
    );

    render(
      <RoomLobby
        profile={profile}
        initialInviteCode="abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG"
      />,
    );

    const seats = await screen.findByRole('list', { name: 'Room seats' });
    expect(seats.querySelectorAll('li')).toHaveLength(5);
    expect(screen.getByText('Steam player')).toBeVisible();
    expect(
      screen.getByRole('img', { name: "Steam player's profile picture unavailable" }),
    ).toBeVisible();
    expect(screen.getByText('Seat 3 · Open')).toBeVisible();
    expect(
      screen.getByAltText("Room Leader's Steam profile picture"),
    ).toHaveAttribute('referrerpolicy', 'no-referrer');
  });

  it('replaces its roster from snapshots and applies live join and leave events', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(roomState))
        .mockResolvedValueOnce(emptyCatalogResponse()),
    );
    render(
      <RoomLobby
        profile={profile}
        initialInviteCode="abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG"
      />,
    );

    await screen.findByRole('list', { name: 'Room seats' });
    await waitFor(() => expect(TestWebSocket.instances).toHaveLength(1));
    const socket = TestWebSocket.instances[0];
    expect(socket?.url).toContain(
      `/api/v1/rooms/${roomState.roomId}/events`,
    );

    const secondPlayer = {
      steamId: '76561198000000001',
      personaName: 'Second Player',
      avatarUrl: null,
      seatNumber: 2,
      isLeader: false,
    };
    socket?.onmessage?.({
      data: JSON.stringify({
        type: 'player.joined',
        player: secondPlayer,
      }),
    } as MessageEvent);
    expect(await screen.findByText('Second Player')).toBeVisible();

    socket?.onclose?.(new CloseEvent('close', { code: 1006 }));
    await waitFor(
      () => expect(TestWebSocket.instances).toHaveLength(2),
      { timeout: 2_000 },
    );
    const reconnectedSocket = TestWebSocket.instances[1];
    reconnectedSocket?.onmessage?.({
      data: JSON.stringify({ type: 'room.snapshot', ...roomState }),
    } as MessageEvent);
    await waitFor(() => expect(screen.getByText('Seat 2 · Open')).toBeVisible());

    reconnectedSocket?.onmessage?.({
      data: JSON.stringify({
        type: 'avatar-proposal.updated',
        avatarProposal: {
          proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
          presetId: 'test-theme',
          presetName: 'Test Theme',
          status: 'PENDING',
          assignments: [],
          votes: [],
          profileUpdateOutcomes: [],
        },
      }),
    } as MessageEvent);
    expect(await screen.findByText('Pending approval')).toBeVisible();
    expect(
      within(screen.getByRole('list', { name: 'Room setup steps' }))
        .getAllByRole('listitem')[2],
    ).toHaveAttribute('aria-current', 'step');

    reconnectedSocket?.onmessage?.({
      data: JSON.stringify({ type: 'player.joined', player: secondPlayer }),
    } as MessageEvent);
    expect(await screen.findByText('Second Player')).toBeVisible();
    reconnectedSocket?.onmessage?.({
      data: JSON.stringify({ type: 'player.left', ...secondPlayer, leaderSteamId: profile.steamId }),
    } as MessageEvent);
    await waitFor(() => expect(screen.getByText('Seat 2 · Open')).toBeVisible());
  });

  it('applies approved room identities and shows self-service profile actions from live updates', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(roomState))
        .mockResolvedValueOnce(emptyCatalogResponse()),
    );
    window.sessionStorage.setItem('cs-avatar-room-id', roomState.roomId);
    render(<RoomLobby profile={profile} />);

    await screen.findByRole('list', { name: 'Room seats' });
    await waitFor(() => expect(TestWebSocket.instances).toHaveLength(1));
    TestWebSocket.instances[0]?.onmessage?.({
      data: JSON.stringify({
        type: 'avatar-proposal.updated',
        avatarProposal: {
          proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
          presetId: 'test-theme',
          presetName: 'Test Theme',
          status: 'APPROVED',
          assignments: [
            {
              steamId: profile.steamId,
              seatNumber: 1,
              playerName: 'Themed Leader',
              image: '/room-avatar-presets/assets/leader.png',
            },
          ],
          votes: [
            { steamId: profile.steamId, seatNumber: 1, vote: 'YES' },
          ],
          profileUpdateOutcomes: [
            {
              steamId: profile.steamId,
              status: 'UNAVAILABLE',
              message:
                'Steam profile updates are unavailable; this change only affects the room.',
            },
          ],
        },
      }),
    } as MessageEvent);

    const seat = await screen.findByRole('listitem', { name: 'Seat 1' });
    expect(within(seat).getByText('Themed Leader')).toBeVisible();
    expect(
      within(seat).getByAltText("Themed Leader's room profile picture"),
    ).toHaveAttribute('src', '/room-avatar-presets/assets/leader.png');
    expect(
      await screen.findByText(/Steam profiles are not changed automatically/),
    ).toBeVisible();
    expect(
      within(screen.getByRole('list', { name: 'Room setup steps' }))
        .getAllByRole('listitem')[3],
    ).toHaveAttribute('aria-current', 'step');
    expect(
      screen.getByRole('link', { name: 'Download approved image' }),
    ).toHaveAttribute('href', '/room-avatar-presets/assets/leader.png');
    expect(
      screen.getByRole('link', { name: 'Open Steam profile editor' }),
    ).toHaveAttribute('href', 'https://steamcommunity.com/my/edit/info');
  });

  it('explicitly exits a room and clears the restored room id', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(roomState))
      .mockResolvedValueOnce(emptyCatalogResponse())
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);
    window.sessionStorage.setItem('cs-avatar-room-id', roomState.roomId);

    render(<RoomLobby profile={profile} />);
    await screen.findByRole('list', { name: 'Room seats' });
    fireEvent.click(screen.getByRole('button', { name: 'Exit room' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenLastCalledWith(
        `/api/v1/rooms/${roomState.roomId}/leave`,
        expect.objectContaining({ method: 'POST' }),
      );
    });
    expect(window.sessionStorage.getItem('cs-avatar-room-id')).toBeNull();
    expect(await screen.findByRole('button', { name: 'Create room' })).toBeVisible();
  });

  it('requests browser notification permission only after the user opts in', async () => {
    class PermissionNotification {
      static permission: NotificationPermission = 'default';
      static requestPermission = vi.fn(async () => {
        PermissionNotification.permission = 'granted';
        return 'granted' as NotificationPermission;
      });
    }
    vi.stubGlobal('Notification', PermissionNotification);
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(roomState))
        .mockResolvedValueOnce(emptyCatalogResponse()),
    );
    render(
      <RoomLobby
        profile={profile}
        initialInviteCode="abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG"
      />,
    );
    await screen.findByRole('list', { name: 'Room seats' });

    expect(PermissionNotification.requestPermission).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole('button', { name: 'Enable browser notifications' }),
    );
    expect(
      await screen.findByText('Browser notifications enabled.'),
    ).toBeVisible();
    expect(PermissionNotification.requestPermission).toHaveBeenCalledOnce();
  });
});
