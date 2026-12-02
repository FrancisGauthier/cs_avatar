import { fireEvent, render, screen, waitFor } from '@testing-library/react';

import RoomAvatarPresets from '../../../../src/frontend/features/rooms/RoomAvatarPresets';
import type { RoomState } from '../../../../src/frontend/features/rooms/types';

const room: RoomState = {
  roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
  leaderSteamId: '76561198000000000',
  players: [
    {
      steamId: '76561198000000001',
      personaName: 'Player Four',
      avatarUrl: null,
      themeName: null,
      themeImage: null,
      seatNumber: 4,
      isLeader: false,
    },
    {
      steamId: '76561198000000000',
      personaName: 'Room Leader',
      avatarUrl: null,
      themeName: null,
      themeImage: null,
      seatNumber: 1,
      isLeader: true,
    },
  ],
  avatarProposal: null,
};

const catalog = {
  schemaVersion: 1,
  presets: [
    {
      id: 'licensed-theme',
      name: 'Licensed Theme',
      description: 'A five-role theme for room members.',
      roles: Array.from({ length: 5 }, (_, index) => ({
        position: index + 1,
        playerName: `Theme Role ${index + 1}`,
        image: `/room-avatar-presets/assets/role-${index + 1}.png`,
      })),
    },
  ],
};

function jsonResponse(value: unknown, status = 200): Response {
  return new Response(JSON.stringify(value), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('room avatar presets', () => {
  it('loads preset details and maps previews to occupied seats in seat order', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(jsonResponse(catalog));
    vi.stubGlobal('fetch', fetchMock);
    render(
      <RoomAvatarPresets
        room={room}
        currentSteamId="76561198000000000"
        onProposalChange={vi.fn()}
      />,
    );

    expect(await screen.findByText('Licensed Theme')).toBeVisible();
    expect(screen.getByText('A five-role theme for room members.')).toBeVisible();
    expect(
      screen.getByRole('img', { name: 'Theme Role 1 preview for seat 1' }),
    ).toHaveAttribute('src', '/room-avatar-presets/assets/role-1.png');
    expect(
      screen.getByRole('img', { name: 'Theme Role 2 preview for seat 4' }),
    ).toHaveAttribute('src', '/room-avatar-presets/assets/role-2.png');
    expect(
      screen.getByRole('img', { name: 'Theme Role 5 preview for seat 5' }),
    ).toHaveAttribute('src', '/room-avatar-presets/assets/role-5.png');
    expect(screen.getByText('Seat preview 3')).toBeVisible();
    expect(
      screen.getByText(/All five preset roles are shown/),
    ).toBeVisible();
    expect(
      screen.getAllByRole('img', { name: /preview for seat/ }),
    ).toHaveLength(5);
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/rooms/${room.roomId}/avatar-presets`,
      expect.objectContaining({ credentials: 'same-origin' }),
    );
  });

  it('shows a safe fallback when a preset image is unavailable', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(jsonResponse(catalog)),
    );
    render(
      <RoomAvatarPresets
        room={room}
        currentSteamId="76561198000000000"
        onProposalChange={vi.fn()}
      />,
    );

    const preview = await screen.findByRole('img', {
      name: 'Theme Role 1 preview for seat 1',
    });
    fireEvent.error(preview);

    await waitFor(() => {
      expect(
        screen.getByText('Theme Role 1 image unavailable'),
      ).toBeVisible();
    });
  });

  it('clearly reports when the catalog contains no authorized presets', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(jsonResponse({ schemaVersion: 1, presets: [] })),
    );
    render(
      <RoomAvatarPresets
        room={room}
        currentSteamId="76561198000000000"
        onProposalChange={vi.fn()}
      />,
    );

    expect(
      await screen.findByText('No authorized room presets are available yet.'),
    ).toBeVisible();
  });
});
