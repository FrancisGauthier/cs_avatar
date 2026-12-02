import { expect, test } from '@playwright/test';

const leaderSteamId = '76561198000000000';
const roomId = '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498';
const image = '/room-avatar-presets/assets/role-1.png';
const unavailableMessage =
  'Steam profile updates are unavailable; this change only affects the room.';
const roomState = {
  roomId,
  leaderSteamId,
  players: [
    {
      steamId: leaderSteamId,
      personaName: 'Original Steam Name',
      avatarUrl: null,
      themeName: null,
      themeImage: null,
      seatNumber: 1,
      isLeader: true,
    },
  ],
  avatarProposal: null,
};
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
const pendingProposal = {
  proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
  presetId: preset.id,
  presetName: preset.name,
  status: 'PENDING',
  assignments: [
    {
      steamId: leaderSteamId,
      seatNumber: 1,
      playerName: 'Theme Role 1',
      image,
    },
  ],
  votes: [{ steamId: leaderSteamId, seatNumber: 1, vote: null }],
  profileUpdateOutcomes: [],
};
const approvedProposal = {
  ...pendingProposal,
  status: 'APPROVED',
  votes: [{ steamId: leaderSteamId, seatNumber: 1, vote: 'YES' }],
  profileUpdateOutcomes: [
    {
      steamId: leaderSteamId,
      status: 'UNAVAILABLE',
      message: unavailableMessage,
    },
  ],
};

test('unanimous approval updates the room and offers manual Steam profile steps', async ({
  page,
}) => {
  const externalSteamApiRequests: string[] = [];
  page.on('request', (request) => {
    if (new URL(request.url()).hostname === 'api.steampowered.com') {
      externalSteamApiRequests.push(request.url());
    }
  });
  await page.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: leaderSteamId,
        personaName: 'Original Steam Name',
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
      body: JSON.stringify({
        inviteUrl:
          'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG',
      }),
    });
  });
  await page.route('**/api/v1/rooms/*/avatar-presets', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ schemaVersion: 1, presets: [preset] }),
    });
  });
  await page.route('**/api/v1/rooms/*/avatar-proposals', async (route) => {
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify(pendingProposal),
    });
  });
  await page.route(
    '**/api/v1/rooms/*/avatar-proposals/*/vote',
    async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(approvedProposal),
      });
    },
  );
  await page.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socket.send(JSON.stringify({ type: 'room.snapshot', ...roomState }));
  });

  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await page.getByRole('button', { name: 'Propose Licensed Theme' }).click();
  await page.getByRole('button', { name: 'Vote yes' }).click();

  await expect(
    page.getByRole('listitem', { name: 'Seat 1' }).getByText('Theme Role 1'),
  ).toBeVisible();
  await expect(
    page.getByText(/Steam profiles are not changed automatically/),
  ).toBeVisible();
  await expect(
    page.getByRole('button', { name: 'Copy approved name' }),
  ).toBeVisible();
  await expect(
    page.getByRole('link', { name: 'Download approved image' }),
  ).toHaveAttribute('href', image);
  await expect(
    page.getByRole('link', { name: 'Open Steam profile editor' }),
  ).toHaveAttribute('href', 'https://steamcommunity.com/my/edit/info');
  expect(externalSteamApiRequests).toEqual([]);
});
