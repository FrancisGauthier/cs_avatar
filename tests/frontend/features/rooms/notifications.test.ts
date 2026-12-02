import {
  getNotificationPermission,
  requestNotificationPermission,
  showRoomActivityNotification,
} from '../../../../src/frontend/features/rooms/notifications';

describe('room browser notifications', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('reports unsupported browsers without prompting', async () => {
    vi.stubGlobal('Notification', undefined);

    expect(getNotificationPermission()).toBe('unsupported');
    await expect(requestNotificationPermission()).resolves.toBe('unsupported');
  });

  it('requests permission only when invoked and reports the result', async () => {
    class GrantedNotification {
      static permission: NotificationPermission = 'default';
      static requestPermission = vi.fn(async () => 'granted' as NotificationPermission);
    }
    vi.stubGlobal('Notification', GrantedNotification);

    expect(GrantedNotification.requestPermission).not.toHaveBeenCalled();
    await expect(requestNotificationPermission()).resolves.toBe('granted');
    expect(GrantedNotification.requestPermission).toHaveBeenCalledOnce();
  });

  it('shows join and leave messages only when permission is granted', () => {
    const instances: Array<{
      title: string;
      options: NotificationOptions | undefined;
    }> = [];
    class GrantedNotification {
      static permission: NotificationPermission = 'granted';
      constructor(title: string, options?: NotificationOptions) {
        instances.push({ title, options });
      }
    }
    vi.stubGlobal('Notification', GrantedNotification);
    const joinEvent = {
      type: 'player.joined' as const,
      player: {
        steamId: '76561198000000001',
        personaName: 'Second Player',
        avatarUrl: null,
        themeName: null,
        themeImage: null,
        seatNumber: 2,
        isLeader: false,
      },
    };

    showRoomActivityNotification(joinEvent, '76561198000000000');

    expect(instances).toHaveLength(1);
    expect(instances[0]?.title).toMatch(/Second Player joined/i);
    expect(instances[0]?.options?.body).toBe('Seat 2');

    const leaveEvent = {
      type: 'player.left' as const,
      steamId: joinEvent.player.steamId,
      personaName: joinEvent.player.personaName,
      seatNumber: joinEvent.player.seatNumber,
      leaderSteamId: '76561198000000000',
    };
    showRoomActivityNotification(leaveEvent, '76561198000000000');
    expect(instances[1]?.title).toMatch(/Second Player left/i);

    GrantedNotification.permission = 'denied';
    showRoomActivityNotification(joinEvent, '76561198000000000');
    expect(instances).toHaveLength(2);
  });

  it('does not notify the actor about their own activity', () => {
    const notification = vi.fn();
    class MockNotification {
      static permission: NotificationPermission = 'granted';
      constructor(...args: ConstructorParameters<typeof Notification>) {
        notification(...args);
      }
    }
    vi.stubGlobal('Notification', MockNotification);
    const ownEvent = {
      type: 'player.left' as const,
      steamId: '76561198000000000',
      personaName: 'Room Leader',
      seatNumber: 1,
      leaderSteamId: '76561198000000001',
    };

    showRoomActivityNotification(ownEvent, ownEvent.steamId);

    expect(notification).not.toHaveBeenCalled();
  });

  it('reports when notification construction is unavailable', () => {
    class UnsupportedNotification {
      static permission: NotificationPermission = 'granted';
      constructor() {
        throw new TypeError('Notifications are unavailable in this browser context');
      }
    }
    vi.stubGlobal('Notification', UnsupportedNotification);
    const joinEvent = {
      type: 'player.joined' as const,
      player: {
        steamId: '76561198000000001',
        personaName: 'Second Player',
        avatarUrl: null,
        themeName: null,
        themeImage: null,
        seatNumber: 2,
        isLeader: false,
      },
    };

    expect(
      showRoomActivityNotification(joinEvent, '76561198000000000'),
    ).toBe(false);
  });
});
