# Tasks: Player Room Lobby

**Input**: Design documents from `/specs/004-player-room-lobby/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Tests**: Focused tests are included because the project constitution and implementation plan require tests for persistence, authorization, HTTP/WebSocket contracts, and user-visible behavior.

**Organization**: Tasks are grouped by user story so each increment can be implemented and validated independently after its prerequisites.

## Format

Every task uses `- [ ] TNNN [P?] [USN?] Description with an exact file path`.

- **[P]** marks work that can proceed in parallel in different files without waiting on another incomplete task.
- **[USN]** maps a task to the corresponding user story in `spec.md`. Setup, foundational, and polish tasks do not carry a story label.

## Phase 1: Setup

**Purpose**: Prepare the PostgreSQL-backed test path needed to validate seat-allocation locking.

- [X] T001 Add an opt-in PostgreSQL test fixture driven by `ROOM_TEST_DATABASE_URL` in `tests/backend/rooms/conftest.py`, leaving the existing SQLite fixtures as the default.

---

## Phase 2: Foundational

**Purpose**: Add shared persistence, API authorization, routing, and frontend types required by every user story.

**⚠️ CRITICAL**: Complete this phase before beginning user-story work.

- [X] T002 [P] Implement `Room.id`, `Room.invite_id`, `Room.leader_steam_id`, `Room.status`, `Room.created_at`, `Room.closed_at`, `RoomMember.room_id`, `RoomMember.steam_id`, `RoomMember.seat_number`, `RoomMember.persona_name`, `RoomMember.avatar_url`, and `RoomMember.joined_at` in `src/cs_avatar/persistence/models.py` and `src/cs_avatar/migrations/versions/0002_player_rooms.py`, using the canonical field constraints in `specs/004-player-room-lobby/data-model.md`.
- [X] T003 [P] Define validated room, player, and room-state request/response schemas in `src/cs_avatar/rooms/schemas.py` to match `specs/004-player-room-lobby/contracts/openapi.yaml`.
- [X] T004 [P] Add tests for authenticated room access and exact-origin validation in `tests/backend/rooms/test_room_dependencies.py`.
- [X] T005 Implement room-session and configured-Origin dependencies in `src/cs_avatar/api/room_dependencies.py`, validating active Steam sessions at HTTP boundaries and rejecting non-matching origins on state-changing requests.
- [X] T006 Widen the app-session cookie path to `/api/v1` in `src/cs_avatar/api/auth.py` and update cookie issuance, logout deletion, and path assertions in `tests/backend/integration/test_auth_routes.py`.
- [X] T007 Create the room API router in `src/cs_avatar/api/rooms.py` and register it under `/api/v1` in `src/cs_avatar/main.py`.
- [X] T008 [P] Define and validate shared `Player`, `RoomState`, and room-event types in `src/frontend/features/rooms/types.ts` from the HTTP and WebSocket contracts.

**Checkpoint**: Room entities, schemas, session authorization, route registration, and shared client types are ready.

---

## Phase 3: User Story 1 - Create and Invite Players (Priority: P1) — MVP

**Goal**: A signed-in player creates a room, becomes its leader, and copies a stable compact invitation link.

**Independent Test**: Sign in, create a room, verify the creator occupies a leader seat, and copy a same-origin `/r#<code>` invitation link.

### Tests for User Story 1

- [X] T009 [P] [US1] Test authenticated room creation, automatic leader membership, unauthenticated rejection, leader-only link retrieval, stable repeated links, and distinct room codes in `tests/backend/rooms/test_room_routes.py`.
- [X] T010 [P] [US1] Test create-room rendering, clipboard success, and clipboard failure feedback in `tests/frontend/features/rooms/room-lobby.test.tsx`.
- [X] T011 [P] [US1] Add a browser flow for creating a room and copying its invitation link in `tests/frontend/e2e/player-room.spec.ts`.

### Implementation for User Story 1

- [X] T012 [P] [US1] Implement room creation and deterministic signed invite-code generation/retrieval in `src/cs_avatar/rooms/service.py`, using `Room.invite_id` as defined in `specs/004-player-room-lobby/data-model.md`; keep the complete code out of persistence and logs.
- [X] T013 [US1] Add authenticated create-room and leader-only invite-link endpoints in `src/cs_avatar/api/rooms.py`; return the stable fragment URL with `Cache-Control: no-store`.
- [X] T014 [P] [US1] Implement create-room and invite-link HTTP calls with explicit error handling in `src/frontend/features/rooms/api.ts`.
- [X] T015 [US1] Build the leader room view, create action, seat display, and clipboard feedback in `src/frontend/features/rooms/RoomLobby.tsx`; write the already-loaded URL from the copy-button user gesture.

**Checkpoint**: User Story 1 is independently demonstrable without joining a second player.

---

## Phase 4: User Story 2 - Join an Invited Room (Priority: P1)

**Goal**: A signed-in player joins through a valid link, while an existing member keeps the same seat across tabs/devices and full or invalid links are rejected.

**Independent Test**: Use a seeded active room, open its invite as a signed-in and signed-out account, and verify sign-in return, one-seat-per-account behavior, and capacity enforcement.

### Tests for User Story 2

- [X] T016 [P] [US2] Test valid, malformed, altered, unavailable, full-room, and repeated same-account joins in `tests/backend/rooms/test_room_routes.py`; include concurrent final-seat attempts using the PostgreSQL fixture from `tests/backend/rooms/conftest.py`.
- [X] T017 [P] [US2] Test invite-fragment parsing, join errors, same-account re-entry, and clearing the fragment after successful join in `tests/frontend/features/rooms/room-lobby.test.tsx`.
- [X] T018 [P] [US2] Add a browser flow proving the original invite is restored after the mocked Steam sign-in redirect in `tests/frontend/e2e/player-room.spec.ts`.

### Implementation for User Story 2

- [X] T019 [P] [US2] Implement invite-code validation and idempotent transactional seat assignment in `src/cs_avatar/rooms/service.py`, applying `Room.invite_id`, `Room.status`, `RoomMember.room_id`, `RoomMember.steam_id`, `RoomMember.seat_number`, and `RoomMember.joined_at` as defined in `specs/004-player-room-lobby/data-model.md`.
- [X] T020 [US2] Add the authenticated join endpoint in `src/cs_avatar/api/rooms.py`, returning non-sensitive unavailable-link and room-full errors.
- [X] T021 [P] [US2] Implement the join request in `src/frontend/features/rooms/api.ts`, sending the invite code in the JSON body rather than the request path or query.
- [X] T022 [US2] Preserve the invite fragment across the same-tab Steam sign-in redirect, resume the join after session confirmation, and remove the fragment after success in `src/frontend/app/App.tsx`.
- [X] T023 [US2] Render the joined room state and clear full, invalid-link, and sign-in errors in `src/frontend/features/rooms/RoomLobby.tsx`.

**Checkpoint**: User Story 2 joins an existing room independently of the room-creation UI and never allocates a duplicate seat to the same Steam account.

---

## Phase 5: User Story 3 - See the Room Roster (Priority: P2)

**Goal**: All room members can identify every seated player by Steam account name and avatar.

**Independent Test**: Seed a room with multiple distinct Steam accounts and verify each authorized member sees the same five-seat roster, including fallback handling for unavailable profile fields.

### Tests for User Story 3

- [X] T024 [P] [US3] Test member-only room-state retrieval and the complete seated-player profile projection in `tests/backend/rooms/test_room_routes.py`.
- [X] T025 [P] [US3] Test occupied-seat names, Steam avatars, empty seats, and fallback profile display in `tests/frontend/features/rooms/room-lobby.test.tsx`.
- [X] T026 [P] [US3] Add a browser scenario with multiple mocked Steam accounts verifying each member sees the same roster in `tests/frontend/e2e/player-room.spec.ts`.

### Implementation for User Story 3

- [X] T027 [US3] Implement room-state retrieval and member authorization in `src/cs_avatar/rooms/service.py` and `src/cs_avatar/api/rooms.py`, projecting `RoomMember.persona_name`, `RoomMember.avatar_url`, `RoomMember.seat_number`, and `RoomMember.joined_at` according to `specs/004-player-room-lobby/data-model.md`.
- [X] T028 [P] [US3] Add the authenticated `getRoom` request and response validation in `src/frontend/features/rooms/api.ts`.
- [X] T029 [US3] Render all five seats with account names, safe Steam avatars, and a fallback avatar in `src/frontend/features/rooms/RoomLobby.tsx`.

**Checkpoint**: User Story 3 shows the current roster on room entry and refresh without relying on live event delivery.

---

## Phase 6: User Story 4 - Receive Room Activity Updates (Priority: P2)

**Goal**: Connected room members receive live join/leave roster updates and permission-gated browser notifications; leaving one tab does not release a seat while another room instance remains connected.

**Independent Test**: Open the same room from two Steam accounts, enable notifications in one supported browser, then join and leave with the other account. Verify the roster and notifications update; verify denied/unsupported notifications do not prevent roster updates.

### Tests for User Story 4

- [X] T030 [P] [US4] Test authenticated, same-origin, member-only WebSocket handshakes, initial snapshots, actor-excluded join/leave events, multiple connections per player, and session expiry in `tests/backend/rooms/test_room_websockets.py`.
- [X] T031 [P] [US4] Test live roster updates, reconnect snapshots, and final-instance disconnect behavior in `tests/frontend/features/rooms/room-lobby.test.tsx`.
- [X] T032 [P] [US4] Test notification permission request, granted/denied/unsupported states, and event messages in `tests/frontend/features/rooms/notifications.test.ts`.
- [X] T033 [P] [US4] Add a two-player browser scenario for live join/leave events and permission-granted notifications in `tests/frontend/e2e/player-room.spec.ts`.

### Implementation for User Story 4

- [X] T034 [P] [US4] Implement the in-process room connection manager in `src/cs_avatar/rooms/connections.py`, tracking `RoomConnection.room_id`, `RoomConnection.steam_id`, `RoomConnection.session_digest`, and `RoomConnection.connection` as defined in `specs/004-player-room-lobby/data-model.md`, with the documented ten-connection-per-account/per-room limit and WebSocket keepalives.
- [X] T035 [US4] Initialize and dispose the connection manager in the FastAPI lifespan in `src/cs_avatar/main.py`, closing stale active rooms on startup as specified in `specs/004-player-room-lobby/data-model.md`.
- [X] T036 [US4] Add the authenticated room WebSocket in `src/cs_avatar/api/rooms.py`; validate cookie session, exact Origin, membership, and session expiry before accepting, then send a snapshot and register the connection.
- [X] T037 [P] [US4] Implement explicit leave, leader succession, and final-member room closure in `src/cs_avatar/rooms/service.py`, applying `Room.leader_steam_id`, `Room.status`, `Room.closed_at`, `RoomMember.joined_at`, and `RoomMember.seat_number` as defined in `specs/004-player-room-lobby/data-model.md`.
- [X] T038 [US4] Add the authenticated leave endpoint and post-commit join/leave event fan-out in `src/cs_avatar/api/rooms.py`; close every connection for an explicitly leaving member and remove a member after its final connection disconnects.
- [X] T039 [US4] Implement the room WebSocket client, bounded reconnect with snapshot replacement, live roster updates, and the explicit Exit room action in `src/frontend/features/rooms/api.ts` and `src/frontend/features/rooms/RoomLobby.tsx`.
- [X] T040 [P] [US4] Implement a browser-notification helper in `src/frontend/features/rooms/notifications.ts` that requests permission only from a user gesture and safely no-ops when unsupported or denied.
- [X] T041 [US4] Add the notification opt-in control and show notifications for other members' join/leave events in `src/frontend/features/rooms/RoomLobby.tsx`, preserving roster updates when notifications cannot be shown.
- [X] T042 [US4] Close sockets associated with a logged-out session in `src/cs_avatar/api/auth.py` and verify session-specific socket closure in `tests/backend/integration/test_auth_routes.py`.
- [X] T043 [P] [US4] Enable WebSocket forwarding for the `/api` development proxy in `vite.config.ts`.

**Checkpoint**: User Story 4 works with live connections, multiple tabs/devices, session logout, explicit exit, and browser notification permission fallbacks.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Verify invite-code privacy, document run instructions, and validate the complete feature.

- [X] T044 [P] Add a regression test that invite codes do not appear in application/access logs or WebSocket payloads in `tests/backend/rooms/test_room_invite_security.py`.
- [X] T045 [P] Update `specs/004-player-room-lobby/quickstart.md` with the final PostgreSQL test setup, one-worker run command, browser-notification limitations, and restart behavior.
- [X] T046 Run every validation command and scenario in `specs/004-player-room-lobby/quickstart.md`, fixing failures in the owning source and test files before marking the feature complete.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies. Adds the optional PostgreSQL test fixture used for the concurrent-seat test.
- **Foundational (Phase 2)**: Starts after Setup. Models, validation schemas, session authorization, cookie scope, routing, and client types block all user stories.
- **User Stories (Phase 3+)**: Start after Foundational and follow their explicit dependencies below.
- **Polish (Phase 7)**: Starts after all four desired user stories are implemented and independently validated.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational. Creates active rooms and issues the stable invitation used by US2.
- **US2 (P1)**: Starts after US1. Adds joining to rooms and depends on US1's room and signed invite-code service.
- **US3 (P2)**: Starts after US2. Projects joined members into the authorized roster.
- **US4 (P2)**: Starts after US2 and US3. Adds live events and notifications to the established membership and roster flows.

### Within Each User Story

- Write the story's focused tests before its implementation tasks.
- Implement persistence/domain behavior before its endpoint, then client API and UI.
- Tasks marked `[P]` can run concurrently only when their paths are distinct and their listed prerequisites are complete.
- Each story's checkpoint must pass before continuing to a dependent story.

### Dependency Graph

```text
T001
  └── T002-T008 (Foundational)
       └── US1: T009-T015
            └── US2: T016-T023
                 └── US3: T024-T029
                 └── US4: T030-T043 (also depends on US3)
                      └── Polish: T044-T046
```

## Parallel Execution Examples

### User Story 1

```text
After Foundational:
  Parallel tests: T009, T010, T011
  Parallel implementation: T012 (backend service), T014 (frontend API)
  Then: T013 after T012; T015 after T013 and T014
```

### User Story 2

```text
After US1:
  Parallel tests: T016, T017, T018
  Parallel implementation: T019 (backend service), T021 (frontend API)
  Then: T020 after T019; T022 after T021; T023 after T020 and T022
```

### User Story 3

```text
After US2:
  Parallel tests: T024, T025, T026
  Parallel implementation: T027 (backend roster), T028 (frontend API)
  Then: T029 after T027 and T028
```

### User Story 4

```text
After US2 and US3:
  Parallel tests: T030, T031, T032, T033
  Parallel implementation: T034 (connection manager), T037 (leave service),
                           T040 (notification helper), T043 (Vite proxy)
  Then: T035 after T034; T036 after T035; T038 after T036 and T037;
        T039 after T038; T041 after T039 and T040; T042 after T034
```

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Setup and Foundational phases.
2. Complete US1 tests and implementation.
3. **Stop and validate** room creation, leader seating, link uniqueness/stability, and clipboard behavior.
4. Demo the room-creation increment before adding invited-player flows.

### Incremental Delivery

1. Setup + Foundational → shared persistence and authentication are ready.
2. US1 → create a room and copy its private link (MVP).
3. US2 → join links, sign-in return, capacity enforcement, and same-account seat reuse.
4. US3 → persistent five-seat roster with Steam profiles.
5. US4 → real-time join/leave, explicit exit, disconnect presence, and browser notifications.
6. Polish → verify privacy, quickstart, and complete validation.

## Completion Notes

- Total planned tasks: **46**
- User Story 1: **7 tasks**
- User Story 2: **8 tasks**
- User Story 3: **6 tasks**
- User Story 4: **14 tasks**
- Setup: **1 task**; Foundational: **7 tasks**; Polish: **3 tasks**
- All tasks use the required unchecked checkbox, sequential ID, optional `[P]`, required story label for story tasks, and an exact file path.
- Tests are required by the repository constitution for the persistence, authorization, and real-time contracts.
