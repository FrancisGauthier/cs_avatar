import { render, screen, within } from '@testing-library/react';

import RoomLobby from '../../../../src/frontend/features/rooms/RoomLobby';
import type { SteamSession } from '../../../../src/frontend/features/auth/types';

const profile: SteamSession = {
  steamId: '76561198000000000',
  personaName: 'Original Steam Name',
  avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
  profileStatus: 'AVAILABLE',
};
const approvedRoom = {
  roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
  leaderSteamId: profile.steamId,
  players: [
    {
      steamId: profile.steamId,
      personaName: 'Original Steam Name',
      avatarUrl: profile.avatarUrl,
      themeName: 'Raphael',
      themeImage: '/room-avatar-presets/assets/raphael.png',
      seatNumber: 1,
      isLeader: true,
    },
  ],
  avatarProposal: {
    proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
    presetId: 'licensed-theme',
    presetName: 'Licensed Theme',
    status: 'APPROVED',
    assignments: [
      {
        steamId: profile.steamId,
        seatNumber: 1,
        playerName: 'Raphael',
        image: '/room-avatar-presets/assets/raphael.png',
      },
    ],
    votes: [{ steamId: profile.steamId, seatNumber: 1, vote: 'YES' }],
    profileUpdateOutcomes: [
      {
        steamId: profile.steamId,
        status: 'UNAVAILABLE',
        message:
          'Steam profile updates are unavailable; this change only affects the room.',
      },
    ],
  },
};

function jsonResponse(value: unknown): Response {
  return new Response(JSON.stringify(value), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('approved room avatar theme', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.sessionStorage.setItem('cs-avatar-room-id', approvedRoom.roomId);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders room-only identities and self-service Steam profile actions', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse(approvedRoom))
        .mockResolvedValueOnce(jsonResponse({ schemaVersion: 1, presets: [] })),
    );

    render(<RoomLobby profile={profile} />);

    const seat = await screen.findByRole('listitem', { name: 'Seat 1' });
    expect(within(seat).getByText('Raphael')).toBeVisible();
    expect(
      screen.getByAltText("Raphael's room profile picture"),
    ).toHaveAttribute('src', '/room-avatar-presets/assets/raphael.png');
    expect(
      await screen.findByText(/Steam profiles are not changed automatically/),
    ).toBeVisible();
    expect(
      screen.getByRole('link', { name: 'Download approved image' }),
    ).toHaveAttribute('href', '/room-avatar-presets/assets/raphael.png');
    expect(
      screen.getByRole('link', { name: 'Open Steam profile editor' }),
    ).toHaveAttribute('href', 'https://steamcommunity.com/my/edit/info');
    expect(screen.queryByText(/updated on steam/i)).not.toBeInTheDocument();
  });
});
