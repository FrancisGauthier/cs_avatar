import { expect, test } from '@playwright/test';

declare global {
  interface Window {
    __roomNotifications?: string[];
  }
}

test('signed-in leader creates a room and copies its invitation link', async ({
  page,
  context,
}) => {
  const inviteUrl = 'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: '76561198000000000',
        personaName: 'Room Leader',
        avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
        profileStatus: 'AVAILABLE',
      }),
    });
  });
  await page.route('**/api/v1/rooms', async (route) => {
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({
        roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
        leaderSteamId: '76561198000000000',
        players: [
          {
            steamId: '76561198000000000',
            personaName: 'Room Leader',
            avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
            seatNumber: 1,
            isLeader: true,
          },
        ],
      }),
    });
  });
  await page.route('**/api/v1/rooms/*/invite-link', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      headers: { 'cache-control': 'no-store' },
      body: JSON.stringify({ inviteUrl }),
    });
  });
  await page.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socket.send(
      JSON.stringify({
        type: 'room.snapshot',
        roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
        leaderSteamId: '76561198000000000',
        players: [
          {
            steamId: '76561198000000000',
            personaName: 'Room Leader',
            avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
            seatNumber: 1,
            isLeader: true,
          },
        ],
      }),
    );
  });

  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await expect(
    page.getByRole('listitem', { name: 'Seat 1' }).getByText('Room Leader'),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Copy room link' }).click();

  await expect(page.getByText('Room link copied to clipboard.')).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(inviteUrl);
});

test('signed-out player returns from Steam sign-in and joins the original invite', async ({
  page,
}) => {
  const inviteCode = 'abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
  let signedIn = false;
  let submittedCode: string | undefined;

  await page.route('**/api/v1/auth/session', async (route) => {
    if (!signedIn) {
      await route.fulfill({ status: 401, body: 'Unauthorized' });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: '76561198000000000',
        personaName: 'Invited Player',
        avatarUrl: null,
        profileStatus: 'UNAVAILABLE',
      }),
    });
  });
  await page.route('**/api/v1/auth/steam/login', async (route) => {
    await route.fulfill({
      status: 302,
      headers: { location: '/mock-steam/login' },
    });
  });
  await page.route('**/api/v1/auth/steam/callback?**', async (route) => {
    signedIn = true;
    await route.fulfill({ status: 302, headers: { location: '/' } });
  });
  await page.route('**/api/v1/rooms/invitations/join', async (route) => {
    submittedCode = route.request().postDataJSON().code;
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
        leaderSteamId: '76561198000000001',
        players: [
          {
            steamId: '76561198000000001',
            personaName: 'Room Leader',
            avatarUrl: null,
            seatNumber: 1,
            isLeader: true,
          },
          {
            steamId: '76561198000000000',
            personaName: 'Invited Player',
            avatarUrl: null,
            seatNumber: 2,
            isLeader: false,
          },
        ],
      }),
    });
  });
  await page.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socket.send(
      JSON.stringify({
        type: 'room.snapshot',
        roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
        leaderSteamId: '76561198000000001',
        players: [
          {
            steamId: '76561198000000001',
            personaName: 'Room Leader',
            avatarUrl: null,
            seatNumber: 1,
            isLeader: true,
          },
          {
            steamId: '76561198000000000',
            personaName: 'Invited Player',
            avatarUrl: null,
            seatNumber: 2,
            isLeader: false,
          },
        ],
      }),
    );
  });

  await page.goto(`/r#${inviteCode}`);
  await expect(page.getByRole('button', { name: 'Log in with Steam' })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => sessionStorage.getItem('cs-avatar-room-invite')))
    .toBe(inviteCode);

  await page.getByRole('button', { name: 'Log in with Steam' }).click();
  await expect(page).toHaveURL(/mock-steam\/login/);
  await page.setContent(`
    <main>
      <h1>Mock Steam Community sign-in</h1>
      <button onclick="window.location.href='http://127.0.0.1:5173/api/v1/auth/steam/callback?state=e2e&openid.mode=id_res'">
        Authenticate
      </button>
    </main>`);
  await page.getByRole('button', { name: 'Authenticate' }).click();

  await expect(page.getByRole('list', { name: 'Room seats' })).toBeVisible();
  await expect.poll(() => submittedCode).toBe(inviteCode);
  await expect(page).toHaveURL('http://127.0.0.1:5173/');
  expect(await page.evaluate(() => sessionStorage.getItem('cs-avatar-room-invite'))).toBeNull();
});

test('room members see the same seated Steam profiles', async ({ page, context }) => {
  const inviteUrl = 'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
  const roster = [
    {
      steamId: '76561198000000000',
      personaName: 'Room Leader',
      avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
      seatNumber: 1,
      isLeader: true,
    },
    {
      steamId: '76561198000000001',
      personaName: 'Second Player',
      avatarUrl: null,
      seatNumber: 2,
      isLeader: false,
    },
  ];
  const roomState = {
    roomId: '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498',
    leaderSteamId: '76561198000000000',
    players: roster,
  };

  await page.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: '76561198000000000',
        personaName: 'Room Leader',
        avatarUrl: 'https://steamcdn-a.akamaihd.net/example.jpg',
        profileStatus: 'AVAILABLE',
      }),
    });
  });
  await page.route('**/api/v1/rooms', async (route) => {
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({
        ...roomState,
        players: [roster[0]],
      }),
    });
  });
  await page.route('**/api/v1/rooms/*/invite-link', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      headers: { 'cache-control': 'no-store' },
      body: JSON.stringify({ inviteUrl }),
    });
  });
  await page.route('**/api/v1/rooms/8ef2a7f5-916d-4c1b-83b8-2e5a8396a498', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(roomState),
    });
  });
  await context.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    socket.send(JSON.stringify({ type: 'room.snapshot', ...roomState }));
  });

  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await expect(page.getByRole('listitem', { name: 'Seat 1' })).toContainText('Room Leader');

  const secondPage = await context.newPage();
  await secondPage.route('**/api/v1/auth/session', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        steamId: '76561198000000001',
        personaName: 'Second Player',
        avatarUrl: null,
        profileStatus: 'UNAVAILABLE',
      }),
    });
  });
  await secondPage.route('**/api/v1/rooms/invitations/join', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(roomState),
    });
  });
  await secondPage.goto(inviteUrl);
  await expect(
    secondPage.getByRole('listitem', { name: 'Seat 2' }),
  ).toContainText('Second Player');

  await page.getByRole('button', { name: 'Refresh roster' }).click();
  await expect(
    page.getByRole('listitem', { name: 'Seat 2' }),
  ).toContainText('Second Player');
});

test('room members receive live join and leave notifications', async ({
  page,
  context,
}) => {
  const roomId = '8ef2a7f5-916d-4c1b-83b8-2e5a8396a498';
  const inviteUrl = 'http://127.0.0.1:5173/r#abcdefghijklmnopqrstuvwxyz1234567890ABCDEFG';
  const leader = {
    steamId: '76561198000000000',
    personaName: 'Room Leader',
    avatarUrl: null,
    seatNumber: 1,
    isLeader: true,
  };
  const member = {
    steamId: '76561198000000001',
    personaName: 'Second Player',
    avatarUrl: null,
    seatNumber: 2,
    isLeader: false,
  };
  let roomState = {
    roomId,
    leaderSteamId: leader.steamId,
    players: [leader],
  };
  const roomSocketSenders: Array<(message: string) => void> = [];

  await page.addInitScript(() => {
    const notifications: string[] = [];
    class GrantedNotification {
      static permission: NotificationPermission = 'granted';
      constructor(title: string) {
        notifications.push(title);
      }
    }
    Object.defineProperty(window, 'Notification', {
      configurable: true,
      value: GrantedNotification,
    });
    Object.defineProperty(window, '__roomNotifications', {
      configurable: true,
      value: notifications,
    });
  });
  await context.routeWebSocket('**/api/v1/rooms/*/events', (socket) => {
    roomSocketSenders.push((message) => socket.send(message));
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
  await page.goto('/');
  await page.getByRole('button', { name: 'Create room' }).click();
  await expect(page.getByRole('listitem', { name: 'Seat 1' })).toContainText(
    'Room Leader',
  );
  await expect.poll(() => roomSocketSenders.length).toBe(1);
  const secondPage = await context.newPage();
  await secondPage.route('**/api/v1/auth/session', async (route) => {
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
  await secondPage.route(
    '**/api/v1/rooms/invitations/join',
    async (route) => {
      roomState = { ...roomState, players: [leader, member] };
      roomSocketSenders[0]?.(
        JSON.stringify({ type: 'player.joined', player: member }),
      );
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(roomState),
      });
    },
  );
  await secondPage.route(
    '**/api/v1/rooms/8ef2a7f5-916d-4c1b-83b8-2e5a8396a498/leave',
    async (route) => {
      roomState = { ...roomState, players: [leader] };
      roomSocketSenders[0]?.(
        JSON.stringify({
          type: 'player.left',
          steamId: member.steamId,
          personaName: member.personaName,
          seatNumber: member.seatNumber,
          leaderSteamId: leader.steamId,
        }),
      );
      await route.fulfill({ status: 204 });
    },
  );
  await secondPage.goto(inviteUrl);
  await expect(
    page.getByRole('listitem', { name: 'Seat 2' }),
  ).toContainText('Second Player');
  await expect
    .poll(() =>
      page.evaluate(
        () => window.__roomNotifications ?? [],
      ),
    )
    .toContain('Second Player joined the room');

  await secondPage.getByRole('button', { name: 'Exit room' }).click();
  await expect(page.getByText('Seat 2 · Open')).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(
        () => window.__roomNotifications ?? [],
      ),
    )
    .toContain('Second Player left the room');
});
