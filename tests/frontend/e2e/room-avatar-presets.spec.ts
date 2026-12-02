import { expect, test } from '@playwright/test';

const roomId = '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498';
const leaderSteamId = '76561198000000000';
const roomState = {
  roomId,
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
const proposal = {
  proposalId: 'aa4a34d1-1b23-42be-994b-910b4631fe09',
  presetId: preset.id,
  presetName: preset.name,
  status: 'PENDING',
  assignments: [
    {
      steamId: leaderSteamId,
      seatNumber: 1,
      playerName: 'Theme Role 1',
      image: preset.roles[0]?.image,
    },
  ],
  votes: [{ steamId: leaderSteamId, seatNumber: 1, vote: null }],
  profileUpdateOutcomes: [],
};

test('room leader browses and proposes a catalog preset', async ({ page }) => {
  await page.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: leaderSteamId,
        personaName: 'Room Leader',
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
        inviteUrl: 'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG',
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
    expect(route.request().postDataJSON()).toEqual({ presetId: preset.id });
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify(proposal),
    });
  });
  await page.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socket.send(JSON.stringify({ type: 'room.snapshot', ...roomState }));
  });

  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await expect(
    page.getByRole('heading', { name: 'Licensed Theme' }),
  ).toBeVisible();
  await expect(page.getByText('A five-role room theme.')).toBeVisible();
  await expect(page.getByText('Theme Role 1')).toBeVisible();
  await page.getByRole('button', { name: 'Propose Licensed Theme' }).click();

  await expect(page.getByText('Pending approval')).toBeVisible();
  await expect(page.getByText('Theme Role 1')).toBeVisible();
});
