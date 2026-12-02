import { expect, test } from '@playwright/test';

const roomId = '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498';
const leader = {
  steamId: '76561198000000000',
  personaName: 'Room Leader',
  avatarUrl: null,
  themeName: null,
  themeImage: null,
  seatNumber: 1,
  isLeader: true,
};
const member = {
  steamId: '76561198000000001',
  personaName: 'Second Player',
  avatarUrl: null,
  themeName: null,
  themeImage: null,
  seatNumber: 2,
  isLeader: false,
};
const inviteUrl =
  'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
const preset = {
  id: 'licensed-theme',
  name: 'Licensed Theme',
  description: 'A five-role room theme.',
  roles: Array.from({ length: 5 }, (_, index) => ({
    position: index + 1,
    playerName: `Theme Role ${index + 1}`,
    image: `/room-avatar-presets/assets/role-${index + 1}.png`,
  })),
};

interface TestProposal {
  proposalId: string;
  presetId: string;
  presetName: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
  assignments: {
    steamId: string;
    seatNumber: number;
    playerName: string;
    image: string;
  }[];
  votes: {
    steamId: string;
    seatNumber: number;
    vote: 'YES' | 'NO' | null;
  }[];
  profileUpdateOutcomes: {
    steamId: string;
    status: 'UNAVAILABLE';
    message: string | null;
  }[];
}

test('members vote unanimously, reject a no vote, and cancel a proposal', async ({
  page,
  context,
}) => {
  const memberPage = await context.newPage();
  let roomState = {
    roomId,
    leaderSteamId: leader.steamId,
    players: [leader],
    avatarProposal: null,
  };
  let proposal: TestProposal | null = null;
  let proposalNumber = 0;
  const socketSenders: Array<(message: string) => void> = [];
  const broadcastProposal = () => {
    if (!proposal) {
      return;
    }
    const message = JSON.stringify({
      type: 'avatar-proposal.updated',
      avatarProposal: proposal,
    });
    socketSenders.forEach((send) => send(message));
  };

  await context.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socketSenders.push((message) => socket.send(message));
    socket.send(JSON.stringify({ type: 'room.snapshot', ...roomState }));
  });
  await page.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: leader.steamId,
        personaName: leader.personaName,
        avatarUrl: null,
        profileStatus: 'UNAVAILABLE',
      }),
    });
  });
  await page.route('**/api/v1/rooms', async (route) => {
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify(roomState),
    });
  });
  await page.route('**/api/v1/rooms/*/invite-link', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ inviteUrl }),
    });
  });
  await context.route('**/api/v1/rooms/invitations/join', async (route) => {
    roomState = { ...roomState, players: [leader, member] };
    socketSenders.forEach((send) =>
      send(JSON.stringify({ type: 'player.joined', player: member })),
    );
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(roomState),
    });
  });
  await context.route('**/api/v1/rooms/*/avatar-presets', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ schemaVersion: 1, presets: [preset] }),
    });
  });
  await context.route('**/api/v1/rooms/*/avatar-proposals', async (route) => {
    proposalNumber += 1;
    const proposalId = `aa4a34d1-1b23-42be-994b-910b4631fe0${proposalNumber}`;
    proposal = {
      proposalId,
      presetId: preset.id,
      presetName: preset.name,
      status: 'PENDING',
      assignments: [
        {
          steamId: leader.steamId,
          seatNumber: 1,
          playerName: 'Theme Role 1',
          image: preset.roles[0]!.image,
        },
        {
          steamId: member.steamId,
          seatNumber: 2,
          playerName: 'Theme Role 2',
          image: preset.roles[1]!.image,
        },
      ],
      votes: [
        { steamId: leader.steamId, seatNumber: 1, vote: null },
        { steamId: member.steamId, seatNumber: 2, vote: null },
      ],
      profileUpdateOutcomes: [],
    };
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify(proposal),
    });
    broadcastProposal();
  });
  await context.route(
    '**/api/v1/rooms/*/avatar-proposals/*/vote',
    async (route) => {
      if (!proposal) {
        await route.fulfill({ status: 404 });
        return;
      }
      const { vote } = route.request().postDataJSON() as { vote: 'YES' | 'NO' };
      const voter = route.request().frame().page() === memberPage ? member : leader;
      proposal.votes = proposal.votes.map((entry) =>
        entry.steamId === voter.steamId ? { ...entry, vote } : entry,
      );
      if (vote === 'NO') {
        proposal.status = 'REJECTED';
      } else if (proposal.votes.every((entry) => entry.vote === 'YES')) {
        proposal.status = 'APPROVED';
        proposal.profileUpdateOutcomes = proposal.assignments.map(
          ({ steamId }) => ({
            steamId,
            status: 'UNAVAILABLE' as const,
            message: 'This approved change affects the room only.',
          }),
        );
      }
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(proposal),
      });
      broadcastProposal();
    },
  );
  await context.route(
    '**/api/v1/rooms/*/avatar-proposals/*/cancel',
    async (route) => {
      if (proposal) {
        proposal.status = 'CANCELLED';
      }
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(proposal),
      });
      broadcastProposal();
    },
  );

  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await expect(page.getByRole('button', { name: 'Propose Licensed Theme' })).toBeVisible();
  await memberPage.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: member.steamId,
        personaName: member.personaName,
        avatarUrl: null,
        profileStatus: 'UNAVAILABLE',
      }),
    });
  });
  await memberPage.goto(inviteUrl);
  await expect(memberPage.getByRole('listitem', { name: 'Seat 2' })).toBeVisible();

  await page.getByRole('button', { name: 'Propose Licensed Theme' }).click();
  await expect(memberPage.getByText('Pending approval')).toBeVisible();
  await page.getByRole('button', { name: 'Vote yes' }).click();
  await memberPage.getByRole('button', { name: 'Vote yes' }).click();
  await expect(page.getByText('Proposal approved')).toBeVisible();
  await expect(memberPage.getByText('Proposal approved')).toBeVisible();

  await page.getByRole('button', { name: 'Propose Licensed Theme' }).click();
  await expect(memberPage.getByText('Pending approval')).toBeVisible();
  await memberPage.getByRole('button', { name: 'Vote no' }).click();
  await expect(page.getByText('Proposal rejected')).toBeVisible();

  await page.getByRole('button', { name: 'Propose Licensed Theme' }).click();
  await page.getByRole('button', { name: 'Cancel proposal' }).click();
  await expect(page.getByText('Proposal cancelled')).toBeVisible();
});
