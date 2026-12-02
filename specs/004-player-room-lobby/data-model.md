# Data Model: Player Room Lobby

## Existing Entity: SteamIdentity

Room membership references the verified Steam identity. No credentials or raw session tokens are copied into room records.

## Entity: Room

Represents one active, private room with five available seat positions.

| Field | Type/constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Internal room identifier used by authenticated room APIs and WebSocket paths |
| `invite_id` | 16 random bytes, unique, not null | Public component of the signed invite code; not sufficient by itself to join |
| `leader_steam_id` | Steam identity foreign key, not null | Current leader; must also have a matching room-member record |
| `status` | `ACTIVE` or `CLOSED` | Closed rooms reject invitations and room access |
| `created_at` | Timestamp with timezone | Room creation time |
| `closed_at` | Nullable timestamp with timezone | Set when the last player leaves |

The invite code is the URL-safe, unpadded encoding of the 16-byte `invite_id` plus the first 16 bytes of `HMAC-SHA256(session_secret, "cs-avatar-room-invite:v1:" || invite_id)`. It is 43 characters long. The complete code is reproducible for the leader's copy action but is not stored. Invalid encoding, unknown `invite_id`, or an invalid tag all produce the same unavailable-link response. The code appears in the link fragment (`/r#<code>`) and is submitted in the authenticated join request body so it is absent from HTTP request targets and referrers.

## Entity: RoomMember

Represents one Steam account occupying one seat in an active room.

| Field | Type/constraint | Meaning |
|---|---|---|
| `room_id` | Foreign key to `Room.id` | Parent room |
| `steam_id` | Foreign key to `SteamIdentity.steam_id` | Player identity |
| `seat_number` | Integer, range 1–5 | Unique seat position within the room |
| `persona_name` | Nullable string, max 128 characters | Steam account name captured for the room roster |
| `avatar_url` | Nullable string, max 2048 characters | Validated Steam avatar URL captured for the room roster |
| `joined_at` | Timestamp with timezone | Used for roster order and deterministic leader succession |

**Constraints**:

- Composite primary key or unique constraint on `(room_id, steam_id)` prevents duplicate seats for one account in a room.
- Unique constraint on `(room_id, seat_number)` prevents two players taking the same seat.
- Check constraint limits `seat_number` to 1 through 5.
- Service invariant: the room leader must be a current member; when the leader leaves, the remaining member with the earliest `joined_at` becomes leader, with seat number as a tie-breaker.
- Service invariant: a room has no more than five members. Seat selection and insert happen in one transaction while locking the room row; database uniqueness remains the final collision guard.

Profile fields are snapshots from the authenticated Steam session. Missing profile values use a safe display fallback; they do not prevent an otherwise valid Steam account from joining.

## Transient Entity: RoomConnection

Represents one live WebSocket for a `(room_id, steam_id)` pair in the single backend process.

| Field | Meaning |
|---|---|
| `room_id` | Room whose event stream is open |
| `steam_id` | Authenticated room member |
| `session_digest` | Digest of the app session that owns this socket; used to close sockets on logout without storing the raw cookie |
| `connection` | Accepted WebSocket object |

Multiple connections may belong to one member. Disconnecting one connection does not remove that member while another connection for the same account and room remains. Logging out closes only that app session's sockets. Closing the final connection across all sessions removes the member and broadcasts the leave event. The explicit leave action removes membership and closes that member's connections.

The connection manager allows at most ten live connections for one Steam account in one room. It uses WebSocket keepalives to identify dead connections.

## State Transitions

```text
Room: ACTIVE
  ├─ member joins -> ACTIVE (one additional occupied seat)
  ├─ member leaves -> ACTIVE (seat released; leader may transfer)
  └─ final member leaves -> CLOSED (invite becomes unavailable)

RoomMember:
  ├─ first successful join -> assigned seat 1..5
  ├─ same account joins again -> existing seat returned
  └─ explicit leave or final connection closes -> removed
```

An application process restart ends all active rooms for the single-process deployment. On startup, previously active rooms are closed and their memberships cleared so stale seats cannot persist without live connections.

## Validation and Security Invariants

- Authenticate HTTP room operations and WebSocket handshakes against a non-expired, non-revoked Steam app session.
- Verify WebSocket origin against the configured app origin and require active room membership before accepting.
- Keep the invite code out of database columns, logs, WebSocket events, and non-leader responses.
- Scope the app session cookie to `/api/v1` so it reaches room routes but not unrelated paths; cookie deletion uses the same path.
- Treat invalid and unknown invite codes identically. Do not reveal whether a particular room exists.
- Commit membership changes before broadcasting events. Notify only other current room members.
- A room accepts no new members after closure and never exceeds five seats under concurrent requests.
