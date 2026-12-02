# Implementation Plan: Player Room Lobby

**Branch**: `master` (feature context: `004-player-room-lobby`) | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification plus follow-up requirements for compact room links, WebSocket events, and browser notifications.

## Summary

Provide Steam-authenticated five-seat rooms with a leader, shareable first-party short invitation links, idempotent membership across tabs/devices, and live join/leave roster updates. Reuse the existing FastAPI, SQLAlchemy, PostgreSQL, and React application; add no runtime dependencies. Authenticate both HTTP and WebSocket room access with the existing Steam session cookie, and request browser-notification permission only after a user action.

## Technical Context

**Language/Version**: Python 3.12+, TypeScript 5.9, React 19

**Primary Dependencies**: Existing FastAPI, SQLAlchemy async, asyncpg, PostgreSQL, React, Vite, and browser WebSocket/Notifications APIs; no new runtime dependencies

**Storage**: PostgreSQL for rooms and active seat assignments; in-process WebSocket connection registry for live connections

**Testing**: pytest and Ruff for backend; Vitest, TypeScript checking, and Playwright for frontend and end-to-end flows

**Target Platform**: Same-origin web application with a FastAPI ASGI backend; browser notifications where supported, with in-room roster updates as the fallback

**Project Type**: Full-stack web application (SPA and web service)

**Performance Goals**: Room membership and roster updates meet the spec's two-second target in at least 95% of test joins and leaves; each room supports exactly five seats

**Constraints**: Steam authentication required; invite tokens are bearer secrets and must not be logged; WebSocket authorization is room-member-only; browser notifications are permission-gated and require a connected room page; initial live fan-out is limited to one backend process

**Scale/Scope**: At most five seated Steam accounts per room; no total room-count or multi-process fan-out target is specified

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Assessment |
|---|---|---|
| I. Security First | Pass | Rooms, seat limits, leader actions, invite links, and WebSockets are authorized on the backend; the short-link token is signed and validated without storing the bearer value. |
| II. Complete Input Validation | Pass | Validate invitation-code shape, room identifiers, cookie/session state, origin, and membership at every HTTP and WebSocket boundary. |
| III. SPA-First Architecture | Pass | Backend work is limited to trusted identity, durable shared seats, authorization, and WebSocket fan-out; rendering and browser notifications remain in the SPA. |
| IV. Testable Contracts | Pass | Define HTTP and WebSocket schemas and cover valid, invalid, capacity, concurrency, disconnect, and permission cases. |
| V. Simplicity and Maintainability | Pass with constraint | Reuse PostgreSQL, current authentication, and native browser APIs. Keep fan-out in process and run one API worker for this release; adopt shared pub/sub before multi-worker deployment. |
| VI. Brand and Theme Consistency | Pass | Room screens and notifications follow the existing CS-inspired application theme and use Steam-provided player assets only. |
| VII. Repository Structure | Pass | Keep source and tests in the existing `src/` and `tests/` trees, and all planning artifacts in this feature directory. |

No unresolved requirements block the design. The single-process fan-out limitation is an explicit initial deployment constraint, not a claim of multi-worker support.

## Project Structure

### Documentation (this feature)

```text
specs/004-player-room-lobby/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── openapi.yaml
    └── websocket.md
```

### Source Code

```text
src/cs_avatar/
├── api/
│   ├── auth.py                   # Widen session-cookie path; close sockets on logout
│   └── rooms.py                  # Room HTTP routes and authenticated WebSocket
├── rooms/
│   ├── service.py                # Seat allocation, membership, leader transitions
│   └── connections.py            # Per-room WebSocket fan-out and presence counts
├── persistence/
│   └── models.py                 # Room and room-member entities
└── migrations/versions/
    └── 0002_player_rooms.py

src/frontend/
├── app/
│   └── App.tsx                   # Invite-path restoration and room navigation
└── features/rooms/
    ├── api.ts                    # Same-origin HTTP and WebSocket clients
    ├── RoomLobby.tsx             # Seats, invitation controls, leave action
    ├── notifications.ts          # Permission and browser notification behavior
    └── types.ts                  # Validated room and event payloads

vite.config.ts                    # Enable WebSocket forwarding in the /api dev proxy
tests/backend/integration/
└── test_auth_routes.py           # Assert the wider cookie path and logout behavior
tests/backend/rooms/
├── test_room_routes.py
└── test_room_websockets.py

tests/frontend/features/rooms/
├── room-lobby.test.tsx
└── notifications.test.ts

tests/frontend/e2e/
└── player-room.spec.ts
```

**Structure Decision**: Extend the existing Python package, SQLAlchemy persistence, Alembic migrations, and React feature folders. Keep room-specific logic under `src/cs_avatar/rooms/` and UI under `src/frontend/features/rooms/`; do not introduce a separate service or frontend project.

## Design Decisions

- Use a same-origin short route `/r#<code>` with the signed code in the URL fragment. The fragment is not sent in the HTTP request target or referrer; the SPA submits it in the join request body. The app owns the link; no third-party URL-shortening service receives or stores invite secrets.
- Encode 16 random invite-id bytes plus the first 16 bytes of `HMAC-SHA256(session_secret, "cs-avatar-room-invite:v1:" || invite_id)` as unpadded URL-safe Base64. Store only the random invite identifier in the room row and compare the tag in constant time.
- Load the stable invite URL for the leader when the room view opens and keep it only in component memory. The copy button writes that already-loaded URL directly from its user gesture; after successful join, remove the invite fragment from browser history.
- Persist room seats and player profile snapshots in PostgreSQL. Use unique constraints on `(room_id, steam_id)` and `(room_id, seat_number)`, and allocate seats transactionally while locking the room.
- Make join idempotent for a Steam account already in the same room. Track open room WebSockets by `(room_id, steam_id)`; a player leaves after their last room connection closes or through the explicit leave action.
- Send a room snapshot on WebSocket connection, then send typed join/leave events after successful database commits. Broadcast only to other members of that room; never include invite codes, cookies, or session digests in events.
- Authenticate WebSockets through the existing HttpOnly session cookie, validate the same-origin `Origin`, and verify current session and room membership before accepting the socket. Do not put credentials in the WebSocket URL.
- Validate the configured app origin for state-changing room HTTP requests as well as WebSocket handshakes to prevent cross-origin actions using the session cookie.
- Widen the existing session-cookie path from `/api/v1/auth` to `/api/v1` so the same cookie reaches room HTTP and WebSocket routes while remaining narrower than `/`.
- Close sockets when their associated app session is logged out or expires; allow at most ten live room connections per Steam account and room, use WebSocket keepalives, and do not accept unused client-to-server application messages.
- Track the digest of each associated app session in the connection registry so logout closes only that session's sockets; remove a room member only after its final connection across sessions closes.
- Enable WebSocket forwarding in the Vite `/api` proxy so local browser tests exercise the same room event path.
- Request browser notification permission only from a user-initiated control. Show native browser notifications for join/leave events only when permission is granted; continue updating the roster when notifications are denied or unsupported.
- Support one backend process for this release because the connection registry is in memory. Close stale active rooms during application startup; shared multi-process fan-out and notifications while the browser is closed are out of scope.
- If the room leader leaves while others remain, transfer leadership to the longest-standing member. Close the room and invalidate its invite when its last member leaves.

## Post-Design Constitution Check

All principles still pass after design. The database, session-cookie scope change, and WebSocket endpoint are required for authorized shared room state and live member updates. No new service or runtime dependency is introduced; the one-process limitation and browser-notification fallback are explicit scope constraints.
