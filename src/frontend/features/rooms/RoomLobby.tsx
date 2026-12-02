import { useEffect, useState } from 'react';

import { isSafeSteamAvatarUrl, type SteamSession } from '../auth/types';
import {
  connectRoomSocket,
  createRoom,
  getInviteLink,
  getRoom,
  joinRoom,
  leaveRoom,
  RoomApiError,
} from './api';
import RoomAvatarPresets from './RoomAvatarPresets';
import {
  getNotificationPermission,
  requestNotificationPermission,
  showRoomActivityNotification,
} from './notifications';
import type { AvatarProposal, Player, RoomEvent, RoomState } from './types';
import './room-lobby.css';

interface RoomLobbyProps {
  profile: SteamSession;
  initialInviteCode?: string | null;
}

function displayError(error: unknown): string {
  if (error instanceof RoomApiError) {
    return error.message;
  }
  return 'The room request could not be completed. Please try again.';
}

function updateRoomProposal(
  room: RoomState,
  proposal: AvatarProposal,
): RoomState {
  const players =
    proposal.status === 'APPROVED'
      ? room.players.map((player) => {
          const assignment = proposal.assignments.find(
            (candidate) => candidate.steamId === player.steamId,
          );
          return assignment
            ? {
                ...player,
                themeName: assignment.playerName,
                themeImage: assignment.image,
              }
            : player;
        })
      : room.players;
  return { ...room, players, avatarProposal: proposal };
}

function Seat({
  player,
  seatNumber,
}: {
  player: Player | undefined;
  seatNumber: number;
}) {
  const name = player?.themeName ?? player?.personaName ?? 'Steam player';
  const safeAvatar = isSafeSteamAvatarUrl(player?.avatarUrl ?? null)
    ? player?.avatarUrl
    : null;
  const themeImage = player?.themeImage ?? null;

  return (
    <li className="room-seat" aria-label={`Seat ${seatNumber}`}>
      {player ? (
        <>
          {themeImage ? (
            <img
              className="room-seat__avatar"
              src={themeImage}
              alt={`${name}'s room profile picture`}
            />
          ) : safeAvatar ? (
            <img
              className="room-seat__avatar"
              src={safeAvatar}
              alt={`${name}'s Steam profile picture`}
              referrerPolicy="no-referrer"
            />
          ) : (
            <span
              className="room-seat__fallback"
              role="img"
              aria-label={`${name}'s profile picture unavailable`}
            >
              ?
            </span>
          )}
          <div className="room-seat__details">
            <span className="room-seat__number">Seat {seatNumber}</span>
            <strong>{name}</strong>
            {player.isLeader && <span className="room-seat__leader">Leader</span>}
          </div>
        </>
      ) : (
        <span className="room-seat__empty">Seat {seatNumber} · Open</span>
      )}
    </li>
  );
}

export default function RoomLobby({
  profile,
  initialInviteCode,
}: RoomLobbyProps) {
  const [room, setRoom] = useState<RoomState | null>(null);
  const [inviteUrl, setInviteUrl] = useState<string>();
  const [error, setError] = useState<string>();
  const [linkError, setLinkError] = useState<string>();
  const [copyError, setCopyError] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [isCreating, setIsCreating] = useState(false);
  const [isJoining, setIsJoining] = useState(false);
  const [isLeaving, setIsLeaving] = useState(false);
  const [notificationPermission, setNotificationPermission] = useState(
    getNotificationPermission,
  );
  const [notificationError, setNotificationError] = useState<string>();
  const [liveError, setLiveError] = useState<string>();

  useEffect(() => {
    let active = true;
    const savedRoomId = window.sessionStorage.getItem('cs-avatar-room-id');
    const loadRoom =
      initialInviteCode !== undefined && initialInviteCode !== null
        ? joinRoom(initialInviteCode)
        : savedRoomId
          ? getRoom(savedRoomId)
          : null;
    if (!loadRoom) {
      return () => {
        active = false;
      };
    }

    setIsJoining(true);
    void loadRoom
      .then((joinedRoom) => {
        if (!active) {
          return;
        }
        setRoom(joinedRoom);
        setError(undefined);
        window.sessionStorage.setItem('cs-avatar-room-id', joinedRoom.roomId);
        window.sessionStorage.removeItem('cs-avatar-room-invite');
        window.history.replaceState(null, '', window.location.pathname);
      })
      .catch((joinError: unknown) => {
        if (active) {
          if (
            initialInviteCode === undefined ||
            initialInviteCode === null
          ) {
            if (
              joinError instanceof RoomApiError &&
              (joinError.status === 403 || joinError.status === 404)
            ) {
              window.sessionStorage.removeItem('cs-avatar-room-id');
              return;
            }
          }
          setError(displayError(joinError));
        }
      })
      .finally(() => {
        if (active) {
          setIsJoining(false);
        }
      });

    return () => {
      active = false;
    };
  }, [initialInviteCode]);

  useEffect(() => {
    if (!room) {
      return;
    }

    let active = true;
    let attempts = 0;
    let reconnectTimer: number | undefined;
    let socket: WebSocket | undefined;

    const notifyRoomActivity = (
      event: Extract<
        RoomEvent,
        { type: 'player.joined' | 'player.left' }
      >,
    ) => {
      if (
        getNotificationPermission() === 'granted' &&
        !showRoomActivityNotification(event, profile.steamId)
      ) {
        setNotificationPermission('unsupported');
      }
    };

    const handleRoomEvent = (event: RoomEvent) => {
      if (event.type === 'room.snapshot') {
        setRoom(event);
        return;
      }
      if (event.type === 'room.closed') {
        window.sessionStorage.removeItem('cs-avatar-room-id');
        setRoom(null);
        setStatus('This room has closed.');
        return;
      }

      if (event.type === 'avatar-proposal.updated') {
        setRoom((currentRoom) =>
          currentRoom
            ? updateRoomProposal(currentRoom, event.proposal)
            : currentRoom,
        );
        return;
      }

      if (event.type === 'player.joined') {
        setRoom((currentRoom) => {
          if (!currentRoom) {
            return currentRoom;
          }
          const players = currentRoom.players.filter(
            (player) => player.steamId !== event.player.steamId,
          );
          players.push(event.player);
          players.sort((left, right) => left.seatNumber - right.seatNumber);
          return {
            ...currentRoom,
            leaderSteamId: event.player.isLeader
              ? event.player.steamId
              : currentRoom.leaderSteamId,
            players,
          };
        });
        notifyRoomActivity(event);
        return;
      }

      setRoom((currentRoom) => {
        if (!currentRoom) {
          return currentRoom;
        }
        return {
          ...currentRoom,
          leaderSteamId: event.leaderSteamId,
          players: currentRoom.players
            .filter((player) => player.steamId !== event.steamId)
            .map((player) => ({
              ...player,
              isLeader: player.steamId === event.leaderSteamId,
            })),
        };
      });
      notifyRoomActivity(event);
    };

    const connect = () => {
      if (!active) {
        return;
      }
      socket = connectRoomSocket(
        room.roomId,
        handleRoomEvent,
        () => setLiveError('Live room updates are interrupted; reconnecting…'),
      );
      socket.onopen = () => {
        attempts = 0;
        setLiveError(undefined);
      };
      socket.onclose = (event) => {
        if (!active) {
          return;
        }
        if (event.code === 1008 || event.code === 1003) {
          setLiveError('The room connection is no longer authorized.');
          return;
        }
        attempts += 1;
        const delay = Math.min(500 * 2 ** Math.min(attempts - 1, 4), 8_000);
        reconnectTimer = window.setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      active = false;
      if (reconnectTimer !== undefined) {
        window.clearTimeout(reconnectTimer);
      }
      socket?.close(1000);
    };
  }, [room?.roomId, profile.steamId]);

  const handleCreateRoom = async () => {
    setIsCreating(true);
    setError(undefined);
    setLinkError(undefined);
    setCopyError(undefined);
    setStatus(undefined);
    try {
      const createdRoom = await createRoom();
      setRoom(createdRoom);
      window.sessionStorage.setItem('cs-avatar-room-id', createdRoom.roomId);
      if (createdRoom.leaderSteamId === profile.steamId) {
        try {
          setInviteUrl(await getInviteLink(createdRoom.roomId));
        } catch (linkRequestError) {
          setLinkError(displayError(linkRequestError));
        }
      }
    } catch (createError) {
      setError(displayError(createError));
    } finally {
      setIsCreating(false);
    }
  };

  const handleCopyLink = async () => {
    if (!inviteUrl) {
      return;
    }
    setCopyError(undefined);
    setStatus(undefined);
    try {
      if (!navigator.clipboard) {
        throw new Error('Clipboard API is unavailable');
      }
      await navigator.clipboard.writeText(inviteUrl);
      setStatus('Room link copied to clipboard.');
    } catch {
      setCopyError('Could not copy the room link. Select it below and copy it manually.');
    }
  };

  const handleRefreshRoster = async () => {
    if (!room) {
      return;
    }
    setError(undefined);
    try {
      setRoom(await getRoom(room.roomId));
    } catch (refreshError) {
      setError(displayError(refreshError));
    }
  };

  const handleLeaveRoom = async () => {
    if (!room) {
      return;
    }
    setIsLeaving(true);
    setError(undefined);
    try {
      await leaveRoom(room.roomId);
      window.sessionStorage.removeItem('cs-avatar-room-id');
      setRoom(null);
      setInviteUrl(undefined);
      setStatus('You left the room.');
    } catch (leaveError) {
      setError(displayError(leaveError));
    } finally {
      setIsLeaving(false);
    }
  };

  const handleEnableNotifications = async () => {
    setNotificationError(undefined);
    try {
      const permission = await requestNotificationPermission();
      setNotificationPermission(permission);
    } catch {
      setNotificationError('Browser notification permission could not be requested.');
    }
  };

  const proposalStatus = room?.avatarProposal?.status;
  const activeSetupStep = !room
    ? 1
    : proposalStatus === 'PENDING'
      ? 3
      : proposalStatus === 'APPROVED'
        ? 4
        : 2;
  const setupSteps = [
    {
      number: 1,
      title: 'Create a room',
      description: 'Create a room and invite your friends.',
    },
    {
      number: 2,
      title: 'Select a preset',
      description: 'The room leader chooses and proposes a preset.',
    },
    {
      number: 3,
      title: 'Vote on the preset',
      description: 'Every room member must vote yes to approve it.',
    },
    {
      number: 4,
      title: 'Update your Steam profile',
      description:
        'After approval, each player must save their name and avatar on Steam. The app cannot update Steam profiles automatically.',
    },
  ];

  return (
    <section className="room-lobby" aria-label="Player room">
      <header className="room-lobby__header">
        <div>
          <p className="room-lobby__kicker">PLAYER ROOM</p>
          <h2>{room ? 'Your room' : 'Create a room'}</h2>
        </div>
        {room && (
          <button
            className="room-lobby__button"
            disabled={isJoining}
            onClick={handleRefreshRoster}
            type="button"
          >
            Refresh roster
          </button>
        )}
        {!room && initialInviteCode == null && (
          <button
            className="room-lobby__button room-lobby__button--primary"
            disabled={isCreating}
            onClick={handleCreateRoom}
            type="button"
          >
            {isCreating ? 'Creating room…' : 'Create room'}
          </button>
        )}
      </header>

      <ol className="room-setup-steps" aria-label="Room setup steps">
        {setupSteps.map((step) => (
          <li
            aria-current={step.number === activeSetupStep ? 'step' : undefined}
            className={[
              'room-setup-steps__item',
              step.number === activeSetupStep
                ? 'room-setup-steps__item--current'
                : step.number < activeSetupStep
                  ? 'room-setup-steps__item--complete'
                  : '',
            ].filter(Boolean).join(' ')}
            key={step.number}
          >
            <span className="room-setup-steps__number">{step.number}</span>
            <div>
              <h3>Step {step.number}: {step.title}</h3>
              <p>{step.description}</p>
            </div>
          </li>
        ))}
      </ol>

      {isJoining && <p className="room-lobby__status" role="status">Joining room…</p>}
      {liveError && <p className="room-lobby__status" role="status">{liveError}</p>}
      {error && <p className="room-lobby__error" role="alert">{error}</p>}
      {linkError && <p className="room-lobby__error" role="alert">{linkError}</p>}
      {status && <p className="room-lobby__status" role="status">{status}</p>}

      {room && (
        <>
          <ol className="room-seats" aria-label="Room seats">
            {Array.from({ length: 5 }, (_, index) => {
              const seatNumber = index + 1;
              return (
                <Seat
                  key={seatNumber}
                  player={room.players.find((player) => player.seatNumber === seatNumber)}
                  seatNumber={seatNumber}
                />
              );
            })}
          </ol>
          <div className="room-lobby__actions">
            <button
              className="room-lobby__button"
              disabled={isLeaving}
              onClick={handleLeaveRoom}
              type="button"
            >
              {isLeaving ? 'Leaving room…' : 'Exit room'}
            </button>
            {notificationPermission === 'granted' ? (
              <span className="room-lobby__status" role="status">
                Browser notifications enabled.
              </span>
            ) : (
              <button
                className="room-lobby__button"
                disabled={notificationPermission === 'denied' || notificationPermission === 'unsupported'}
                onClick={handleEnableNotifications}
                type="button"
              >
                Enable browser notifications
              </button>
            )}
            {notificationPermission === 'denied' && (
              <span className="room-lobby__status" role="status">
                Notifications are blocked; the room roster will still update.
              </span>
            )}
            {notificationPermission === 'unsupported' && (
              <span className="room-lobby__status" role="status">
                Browser notifications are unavailable; the room roster will still update.
              </span>
            )}
            {notificationError && (
              <span className="room-lobby__error" role="alert">
                {notificationError}
              </span>
            )}
          </div>
          {inviteUrl && room.leaderSteamId === profile.steamId && (
            <div className="room-invite">
              <button
                className="room-lobby__button"
                onClick={handleCopyLink}
                type="button"
              >
                Copy room link
              </button>
              <label className="room-invite__label" htmlFor="room-invite-link">
                Room invitation link
              </label>
              <input
                id="room-invite-link"
                aria-label="Room invitation link"
                className="room-invite__input"
                readOnly
                value={inviteUrl}
              />
              {copyError && (
                <p className="room-lobby__error" role="alert">
                  {copyError}
                </p>
              )}
            </div>
          )}
          <RoomAvatarPresets
            room={room}
            currentSteamId={profile.steamId}
            onProposalChange={(proposal) =>
              setRoom((currentRoom) =>
                currentRoom
                  ? updateRoomProposal(currentRoom, proposal)
                  : currentRoom,
              )
            }
          />
        </>
      )}
    </section>
  );
}
