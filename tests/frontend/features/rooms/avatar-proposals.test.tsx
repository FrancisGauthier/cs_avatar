import { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

import RoomAvatarPresets from '../../../../src/frontend/features/rooms/RoomAvatarPresets';
import type {
  AvatarProposal,
  RoomState,
} from '../../../../src/frontend/features/rooms/types';

const leaderSteamId = '76561198000000000';
const memberSteamId = '76561198000000001';
const proposal: AvatarProposal = {
  proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
  presetId: 'test-theme',
  presetName: 'Test Theme',
  status: 'PENDING',
  assignments: [
    {
      steamId: leaderSteamId,
      seatNumber: 1,
      playerName: 'Player One',
      image: '/room-avatar-presets/assets/player-1.png',
    },
    {
      steamId: memberSteamId,
      seatNumber: 4,
      playerName: 'Player Two',
      image: '/room-avatar-presets/assets/player-2.png',
    },
  ],
  votes: [
    { steamId: leaderSteamId, seatNumber: 1, vote: null },
    { steamId: memberSteamId, seatNumber: 4, vote: null },
  ],
  profileUpdateOutcomes: [],
};
const room: RoomState = {
  roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
  leaderSteamId,
  players: [
    {
      steamId: leaderSteamId,
      personaName: 'Room Leader',
      avatarUrl: null,
      themeName: null,
      themeImage: null,
      seatNumber: 1,
      isLeader: true,
    },
    {
      steamId: memberSteamId,
      personaName: 'Room Member',
      avatarUrl: null,
      themeName: null,
      themeImage: null,
      seatNumber: 4,
      isLeader: false,
    },
  ],
  avatarProposal: proposal,
};

function jsonResponse(value: unknown, status = 200): Response {
  return new Response(JSON.stringify(value), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('room avatar proposal voting', () => {
  it('submits the current account vote and updates the shared proposal state', async () => {
    const yesProposal: AvatarProposal = {
      ...proposal,
      votes: [
        proposal.votes[0]!,
        { steamId: memberSteamId, seatNumber: 4, vote: 'YES' },
      ],
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ schemaVersion: 1, presets: [] }))
      .mockResolvedValueOnce(jsonResponse(yesProposal));
    vi.stubGlobal('fetch', fetchMock);
    const onProposalChange = vi.fn();

    render(
      <RoomAvatarPresets
        room={room}
        currentSteamId={memberSteamId}
        onProposalChange={onProposalChange}
      />,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Vote yes' }));

    await waitFor(() => {
      expect(onProposalChange).toHaveBeenCalledWith(yesProposal);
    });
    expect(fetchMock).toHaveBeenLastCalledWith(
      `/api/v1/rooms/${room.roomId}/avatar-proposals/${proposal.proposalId}/vote`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ vote: 'YES' }),
      }),
    );
  });

  it('lets the leader cancel a pending proposal and shows its outcome', async () => {
    const cancelledProposal: AvatarProposal = {
      ...proposal,
      status: 'CANCELLED',
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ schemaVersion: 1, presets: [] }))
      .mockResolvedValueOnce(jsonResponse(cancelledProposal));
    vi.stubGlobal('fetch', fetchMock);
    const onProposalChange = vi.fn();

    function ProposalHarness() {
      const [currentRoom, setCurrentRoom] = useState(room);
      return (
        <RoomAvatarPresets
          room={currentRoom}
          currentSteamId={leaderSteamId}
          onProposalChange={(updatedProposal) => {
            onProposalChange(updatedProposal);
            setCurrentRoom({ ...currentRoom, avatarProposal: updatedProposal });
          }}
        />
      );
    }

    render(<ProposalHarness />);
    fireEvent.click(
      await screen.findByRole('button', { name: 'Cancel proposal' }),
    );

    await waitFor(() => {
      expect(onProposalChange).toHaveBeenCalledWith(cancelledProposal);
    });
    expect(await screen.findByText('Proposal cancelled')).toBeVisible();
  });
});
