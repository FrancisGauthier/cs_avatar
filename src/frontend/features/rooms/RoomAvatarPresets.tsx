import { useEffect, useState } from 'react';

import {
  cancelAvatarProposal,
  createAvatarProposal,
  getAvatarPresets,
  RoomApiError,
  voteAvatarProposal,
} from './api';
import type { AvatarProposal, PresetCatalog, PresetRole, RoomState } from './types';
import './room-lobby.css';

interface RoomAvatarPresetsProps {
  room: RoomState;
  currentSteamId: string;
  onProposalChange: (proposal: AvatarProposal) => void;
}

function messageFor(error: unknown): string {
  if (error instanceof RoomApiError) {
    return error.message;
  }
  return 'The room preset request could not be completed. Please try again.';
}

function RoomAvatarPresets({
  room,
  currentSteamId,
  onProposalChange,
}: RoomAvatarPresetsProps) {
  const [catalog, setCatalog] = useState<PresetCatalog>();
  const [catalogError, setCatalogError] = useState<string>();
  const [actionError, setActionError] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [submittingPresetId, setSubmittingPresetId] = useState<string>();
  const [submittingProposalAction, setSubmittingProposalAction] = useState(false);
  const [unavailableImages, setUnavailableImages] = useState<Set<string>>(
    () => new Set(),
  );

  useEffect(() => {
    let active = true;
    setLoading(true);
    setCatalog(undefined);
    setCatalogError(undefined);
    setUnavailableImages(new Set());
    void getAvatarPresets(room.roomId)
      .then((loadedCatalog) => {
        if (active) {
          setCatalog(loadedCatalog);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setCatalogError(messageFor(error));
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [room.roomId]);

  const handlePropose = async (presetId: string) => {
    setSubmittingPresetId(presetId);
    setActionError(undefined);
    try {
      onProposalChange(await createAvatarProposal(room.roomId, presetId));
    } catch (error) {
      setActionError(messageFor(error));
    } finally {
      setSubmittingPresetId(undefined);
    }
  };

  const handleVote = async (vote: 'YES' | 'NO') => {
    const proposal = room.avatarProposal;
    if (!proposal) {
      return;
    }
    setSubmittingProposalAction(true);
    setActionError(undefined);
    try {
      onProposalChange(
        await voteAvatarProposal(room.roomId, proposal.proposalId, vote),
      );
    } catch (error) {
      setActionError(messageFor(error));
    } finally {
      setSubmittingProposalAction(false);
    }
  };

  const handleCancel = async () => {
    const proposal = room.avatarProposal;
    if (!proposal) {
      return;
    }
    setSubmittingProposalAction(true);
    setActionError(undefined);
    try {
      onProposalChange(
        await cancelAvatarProposal(room.roomId, proposal.proposalId),
      );
    } catch (error) {
      setActionError(messageFor(error));
    } finally {
      setSubmittingProposalAction(false);
    }
  };

  const assignedRoles = (roles: PresetRole[]) => {
    const orderedRoles = [...roles].sort(
      (left, right) => left.position - right.position,
    );
    const occupiedPlayers = [...room.players].sort(
      (left, right) => left.seatNumber - right.seatNumber,
    );
    return occupiedPlayers.flatMap((player, index) => {
      const role = orderedRoles[index];
      return role ? [{ player, role }] : [];
    });
  };

  return (
    <section className="room-avatar-presets" aria-label="Room avatar presets">
      <h3>Room avatar presets</h3>
      {loading && <p role="status">Loading room presets…</p>}
      {catalogError && <p className="room-lobby__error" role="alert">{catalogError}</p>}
      {actionError && <p className="room-lobby__error" role="alert">{actionError}</p>}
      {!loading && catalog && catalog.presets.length === 0 && (
        <p>No authorized room presets are available yet.</p>
      )}
      {!loading && catalog?.presets.map((preset) => (
        <article className="room-avatar-preset" key={preset.id}>
          <div className="room-avatar-preset__header">
            <div>
              <h4>{preset.name}</h4>
              <p>{preset.description}</p>
            </div>
            <button
              className="room-lobby__button"
              type="button"
              disabled={
                room.leaderSteamId !== currentSteamId ||
                room.avatarProposal?.status === 'PENDING' ||
                submittingPresetId !== undefined
              }
              onClick={() => void handlePropose(preset.id)}
            >
              {submittingPresetId === preset.id
                ? 'Proposing…'
                : `Propose ${preset.name}`}
            </button>
          </div>
          <ul className="room-avatar-preset__preview" aria-label={`${preset.name} preview`}>
            {assignedRoles(preset.roles).map(({ player, role }) => (
              <li key={player.steamId}>
                <span>Seat {player.seatNumber}</span>
                {unavailableImages.has(`${preset.id}:${role.position}`) ? (
                  <span className="room-avatar-preset__image-fallback">
                    {role.playerName} image unavailable
                  </span>
                ) : (
                  <img
                    src={role.image}
                    alt={`${role.playerName} preview for seat ${player.seatNumber}`}
                    onError={() =>
                      setUnavailableImages((current) => new Set(current).add(
                        `${preset.id}:${role.position}`,
                      ))
                    }
                  />
                )}
                <strong>{role.playerName}</strong>
              </li>
            ))}
          </ul>
        </article>
      ))}
      {room.avatarProposal && (
        <section aria-label="Room avatar proposal">
          <h4>{room.avatarProposal.presetName}</h4>
          <p>
            {room.avatarProposal.status === 'PENDING'
              ? 'Pending approval'
              : `Proposal ${room.avatarProposal.status.toLowerCase()}`}
          </p>
          {room.avatarProposal.status === 'PENDING' && (
            <>
              <ul aria-label="Proposal votes">
                {room.avatarProposal.votes.map((vote) => (
                  <li key={vote.steamId}>
                    Seat {vote.seatNumber}:{' '}
                    {vote.vote === null ? 'Awaiting vote' : vote.vote}
                  </li>
                ))}
              </ul>
              {room.avatarProposal.votes.some(
                (vote) => vote.steamId === currentSteamId,
              ) && (
                <div className="room-lobby__actions">
                  <button
                    className="room-lobby__button"
                    type="button"
                    disabled={submittingProposalAction}
                    onClick={() => void handleVote('YES')}
                  >
                    Vote yes
                  </button>
                  <button
                    className="room-lobby__button"
                    type="button"
                    disabled={submittingProposalAction}
                    onClick={() => void handleVote('NO')}
                  >
                    Vote no
                  </button>
                </div>
              )}
              {room.leaderSteamId === currentSteamId && (
                <button
                  className="room-lobby__button"
                  type="button"
                  disabled={submittingProposalAction}
                  onClick={() => void handleCancel()}
                >
                  Cancel proposal
                </button>
              )}
            </>
          )}
          {room.avatarProposal.status === 'APPROVED' && (
            <ul aria-label="Steam profile update outcomes">
              {room.avatarProposal.profileUpdateOutcomes.map((outcome) => {
                const player = room.players.find(
                  (candidate) => candidate.steamId === outcome.steamId,
                );
                const accountName = player?.personaName ?? 'Steam player';
                return (
                  <li key={outcome.steamId}>
                    Steam profile update unavailable for {accountName}.{' '}
                    {outcome.message ??
                      'This approved change affects the room only.'}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </section>
  );
}

export default RoomAvatarPresets;
