import type { RoomEvent } from './types';

export type RoomNotificationPermission = NotificationPermission | 'unsupported';

export function getNotificationPermission(): RoomNotificationPermission {
  if (typeof Notification === 'undefined') {
    return 'unsupported';
  }
  return Notification.permission;
}

export async function requestNotificationPermission(): Promise<RoomNotificationPermission> {
  if (typeof Notification === 'undefined') {
    return 'unsupported';
  }
  return Notification.requestPermission();
}

export function showRoomActivityNotification(
  event: Extract<RoomEvent, { type: 'player.joined' | 'player.left' }>,
  ownSteamId: string,
): boolean {
  if (
    typeof Notification === 'undefined' ||
    Notification.permission !== 'granted'
  ) {
    return true;
  }

  const player =
    event.type === 'player.joined'
      ? event.player
      : {
          steamId: event.steamId,
          personaName: event.personaName,
          seatNumber: event.seatNumber,
        };
  if (player.steamId === ownSteamId) {
    return true;
  }

  const playerName = player.personaName ?? 'A player';
  const action = event.type === 'player.joined' ? 'joined' : 'left';
  try {
    new Notification(`${playerName} ${action} the room`, {
      body: `Seat ${player.seatNumber}`,
      tag: `room-${player.steamId}-${event.type}`,
    });
    return true;
  } catch (error) {
    if (error instanceof TypeError || error instanceof DOMException) {
      return false;
    }
    throw error;
  }
}
