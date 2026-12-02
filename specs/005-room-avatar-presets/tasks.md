# Tasks: Room Avatar Presets

**Input**: Design documents from `specs/005-room-avatar-presets/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Focused tests are included because the constitution requires validation of new persistence, API, and security-sensitive behavior.

**Organization**: Tasks are grouped by the three user stories in the feature specification. User Story 3 implements room-only identity changes; Steam profile writes are not supported by the researched official API and remain unavailable.

## Phase 1: Setup

**Purpose**: Configure the existing frontend build to serve product-approved preset images from the canonical `src/` layout.

- [X] T001 Configure Vite's public asset directory in `vite.config.ts` to serve files from `src/frontend/public/` without adding a root-level `public/` directory.

---

## Phase 2: Foundational

**Purpose**: Create shared persistence and wire-schema foundations required by all user stories.

- [X] T002 [P] Add focused persistence and schema tests for room avatar proposals, votes, outcomes, and room identity overrides in `tests/backend/rooms/test_room_avatar_models.py`.
- [X] T003 Implement SQLAlchemy entities and the Alembic migration in `src/cs_avatar/persistence/models.py` and `src/cs_avatar/migrations/versions/0003_room_avatar_presets.py`, enforcing one pending proposal per room and one vote per proposal/member. Use [data-model.md](./data-model.md) as the canonical definition for every field: `RoomMember.theme_name`, `RoomMember.theme_image_path`; `RoomAvatarProposal.id`, `RoomAvatarProposal.room_id`, `RoomAvatarProposal.proposer_steam_id`, `RoomAvatarProposal.preset_id`, `RoomAvatarProposal.preset_name`, `RoomAvatarProposal.roles_snapshot`, `RoomAvatarProposal.status`, `RoomAvatarProposal.created_at`, `RoomAvatarProposal.resolved_at`; `RoomAvatarVote.proposal_id`, `RoomAvatarVote.steam_id`, `RoomAvatarVote.seat_number`, `RoomAvatarVote.vote`, `RoomAvatarVote.updated_at`; and `ProfileUpdateOutcome.proposal_id`, `ProfileUpdateOutcome.steam_id`, `ProfileUpdateOutcome.status`, `ProfileUpdateOutcome.message`, `ProfileUpdateOutcome.updated_at`.
- [X] T004 [P] Define typed request and response schemas for catalog, proposals, votes, and room state in `src/cs_avatar/rooms/schemas.py` according to `contracts/openapi.yaml`.

**Checkpoint**: Shared data and wire contracts are ready before story implementation begins.

---

## Phase 3: User Story 1 - Browse and Preview a Theme (Priority: P1) 🎯 MVP

**Goal**: Let room members browse the canonical JSON catalog and let the leader propose a preset whose role preview is shared across the room.

**Independent Test**: In an authenticated room with one or more members, load the catalog, propose a preset as the leader, and verify all members see the same preview with roles assigned to occupied seats in ascending seat order. Verify invalid or unavailable assets are not selectable.

### Tests for User Story 1

- [X] T005 [P] [US1] Add backend tests for preset catalog validation, asset-path rejection, partial-room role assignment, and leader-only proposal creation in `tests/backend/rooms/test_room_avatar_presets.py`.
- [X] T006 [P] [US1] Add frontend tests for catalog loading, preset details, partial-room previews, and unavailable images in `tests/frontend/features/rooms/avatar-presets.test.tsx`.
- [X] T007 [P] [US1] Add an end-to-end test for browsing and proposing a preset in `tests/frontend/e2e/room-avatar-presets.spec.ts`.

### Implementation for User Story 1

- [X] T008 [P] [US1] Create the canonical catalog in `src/cs_avatar/data/room_avatar_presets.json` and add only product-authorized images under `src/frontend/public/room-avatar-presets/assets/`. Use [data-model.md](./data-model.md) as the canonical definition for `Preset.id`, `Preset.name`, `Preset.description`, `Preset.roles`, `Role.position`, `Role.playerName`, and `Role.image`; do not enable the TMNT preset until its referenced image assets are present and authorized.
- [X] T009 [P] [US1] Implement the JSON catalog loader and startup validation in `src/cs_avatar/room_avatar_presets.py`. Enforce the canonical definitions in [data-model.md](./data-model.md) for `PresetCatalog.schemaVersion`, `PresetCatalog.presets`, `Preset.id`, `Preset.name`, `Preset.description`, `Preset.roles`, `Role.position`, `Role.playerName`, and `Role.image`, including unique IDs/positions, five roles, safe local paths, field lengths, and present image files.
- [X] T010 [US1] Implement proposal creation and occupied-seat-to-role mapping in `src/cs_avatar/rooms/service.py`. Resolve roles by `Role.position` against members ordered by seat, freeze the electorate, enforce one pending proposal per room, and snapshot canonical roles in `RoomAvatarProposal.roles_snapshot` and `RoomAvatarVote.seat_number` as defined in [data-model.md](./data-model.md).
- [X] T011 [US1] Add the authenticated room-member catalog endpoint and leader-only proposal endpoint in `src/cs_avatar/api/rooms.py` using the request and response schemas from `src/cs_avatar/rooms/schemas.py`.
- [X] T012 [US1] Extend room retrieval and the WebSocket snapshot to include the latest proposal and room theme presentation fields, and broadcast proposal creation as `avatar-proposal.updated`, in `src/cs_avatar/api/rooms.py` and `src/cs_avatar/rooms/schemas.py`.
- [X] T013 [P] [US1] Add validated catalog/proposal response types and API client methods in `src/frontend/features/rooms/types.ts` and `src/frontend/features/rooms/api.ts`.
- [X] T014 [US1] Implement the preset list, descriptions, previews, leader proposal control, and shared pending preview in `src/frontend/features/rooms/RoomAvatarPresets.tsx` and integrate it with `src/frontend/features/rooms/RoomLobby.tsx`.
- [X] T015 [US1] Run and fix the focused User Story 1 backend, frontend, and browser tests in `tests/backend/rooms/test_room_avatar_presets.py`, `tests/frontend/features/rooms/avatar-presets.test.tsx`, and `tests/frontend/e2e/room-avatar-presets.spec.ts`.

**Checkpoint**: Members can browse and see a canonical proposal preview; voting and account changes are not yet available.

---

## Phase 4: User Story 2 - Vote on a Room Theme (Priority: P1)

**Goal**: Let every frozen electorate member vote, reject on any no vote, approve only on unanimous yes votes, and cancel pending proposals when membership changes.

**Independent Test**: With a pending proposal, verify one no vote rejects it, all yes votes approve it, one account has one vote across tabs, leader cancellation works, and any join/leave/disconnect cancels a pending proposal. Verify no Steam profile-write request is made.

### Tests for User Story 2

- [X] T016 [P] [US2] Add backend tests for yes/no vote transitions, vote changes, non-electorate rejection, leader cancellation, and membership-change cancellation in `tests/backend/rooms/test_room_avatar_proposals.py`.
- [X] T017 [P] [US2] Add frontend tests for vote state, vote changes, cancellation, and synchronized updates across room instances in `tests/frontend/features/rooms/avatar-proposals.test.tsx`.
- [X] T018 [P] [US2] Add an end-to-end test for unanimous approval, no-vote rejection, and pending-proposal cancellation in `tests/frontend/e2e/room-avatar-proposals.spec.ts`.

### Implementation for User Story 2

- [X] T019 [US2] Implement account-level voting, immediate no-vote rejection, unanimous approval, and leader cancellation in `src/cs_avatar/rooms/service.py`, applying the `RoomAvatarProposal.status`, `RoomAvatarProposal.resolved_at`, and `RoomAvatarVote.vote` transitions defined in [data-model.md](./data-model.md).
- [X] T020 [US2] Add same-origin vote and cancel endpoints in `src/cs_avatar/api/rooms.py`; derive the voter from the authenticated session and reject callers outside the frozen electorate.
- [X] T021 [US2] Cancel pending proposals transactionally when membership changes and broadcast the committed outcome from `src/cs_avatar/rooms/service.py`, `src/cs_avatar/api/rooms.py`, and `src/cs_avatar/api/auth.py` for joins, explicit leaves, final disconnects, and logout.
- [X] T022 [US2] Broadcast and consume the full `avatar-proposal.updated` event for vote changes, approval, rejection, and cancellation through `src/cs_avatar/api/rooms.py`, `src/frontend/features/rooms/types.ts`, `src/frontend/features/rooms/api.ts`, and `src/frontend/features/rooms/RoomAvatarPresets.tsx`.
- [X] T023 [US2] Run and fix the focused User Story 2 backend, frontend, and browser tests in `tests/backend/rooms/test_room_avatar_proposals.py`, `tests/frontend/features/rooms/avatar-proposals.test.tsx`, and `tests/frontend/e2e/room-avatar-proposals.spec.ts`.

**Checkpoint**: Proposal outcomes are unanimous, persistent, synchronized, and canceled safely if room membership changes.

---

## Phase 5: User Story 3 - Apply an Approved Theme (Priority: P2)

**Goal**: After unanimous approval, update room presentation identities and show the actual Steam profile outcome without claiming unsupported account changes.

**Independent Test**: Approve a proposal unanimously and verify each participating room member displays the assigned themed name and image, each member's Steam outcome is `UNAVAILABLE`, stored Steam profile snapshots remain unchanged, and a later joiner receives no silent assignment.

### Tests for User Story 3

- [X] T024 [P] [US3] Add backend tests for approved room-only identity overrides, per-member unavailable outcomes, unchanged Steam snapshots, and later joiners in `tests/backend/rooms/test_room_avatar_approval.py`.
- [X] T025 [P] [US3] Add frontend tests for approved room identities and the explicit unavailable Steam-update message in `tests/frontend/features/rooms/avatar-approval.test.tsx`.
- [X] T026 [P] [US3] Add an end-to-end test proving unanimous approval updates only in-room presentation and never claims a Steam profile change in `tests/frontend/e2e/room-avatar-approval.spec.ts`.

### Implementation for User Story 3

- [X] T027 [US3] On unanimous approval, update only `RoomMember.theme_name` and `RoomMember.theme_image_path` and persist one `ProfileUpdateOutcome` per participant with `ProfileUpdateOutcome.status` set to `UNAVAILABLE`; follow the canonical definitions in [data-model.md](./data-model.md) and do not call a Steam profile-write endpoint in `src/cs_avatar/rooms/service.py`.
- [X] T028 [US3] Include room identity overrides and per-member profile outcomes in room REST responses and WebSocket snapshots in `src/cs_avatar/rooms/schemas.py` and `src/cs_avatar/api/rooms.py`.
- [X] T029 [US3] Render approved room identities and an explicit per-member unavailable Steam-update status in `src/frontend/features/rooms/RoomAvatarPresets.tsx` and `src/frontend/features/rooms/RoomLobby.tsx`.
- [X] T030 [US3] Run and fix the focused User Story 3 backend, frontend, and browser tests in `tests/backend/rooms/test_room_avatar_approval.py`, `tests/frontend/features/rooms/avatar-approval.test.tsx`, and `tests/frontend/e2e/room-avatar-approval.spec.ts`.

**Checkpoint**: Unanimous approval changes only room presentation; no external Steam profile update is attempted or represented as successful.

---

## Phase 6: Polish and Cross-Cutting Concerns

**Purpose**: Validate the complete feature, refresh its run guide, and verify security and asset constraints.

- [X] T031 Update `specs/005-room-avatar-presets/quickstart.md` with the final migration, focused test commands, manual voting scenarios, and asset authorization gate.
- [X] T032 Run the complete validation commands in `specs/005-room-avatar-presets/quickstart.md`, review `src/cs_avatar/rooms/` and `src/frontend/features/rooms/` for authorization and truthful profile status, and verify no Steam write credentials or undocumented profile calls were added.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: T001 configures local static asset serving.
- **Foundational (Phase 2)**: T002-T004 establish persistence and wire schemas; all user stories depend on this phase.
- **User Story 1 (Phase 3)**: Depends on Setup and Foundational. Delivers the catalog and shared proposal preview.
- **User Story 2 (Phase 4)**: Depends on User Story 1 because it votes on proposals created and shown there.
- **User Story 3 (Phase 5)**: Depends on User Story 2 because only an approved proposal may update room presentation.
- **Polish (Phase 6)**: Depends on all selected stories.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational. No dependency on another user story.
- **US2 (P1)**: Depends on US1 proposal creation and shared proposal state.
- **US3 (P2)**: Depends on US2 unanimous approval. The Steam account update portion is unavailable and excluded until Valve documents a supported, authorized capability.

### Parallel Opportunities

- T002 and T004 can be implemented in separate test/schema files after shared contracts are agreed; T003 follows the model tests.
- Within US1, T005-T007 are separate test files and can be authored in parallel. T008 and T009 use separate catalog/loader files and can be developed in parallel after the schema is agreed.
- Within US2, T016-T018 are separate test files and can be authored in parallel.
- Within US3, T024-T026 are separate test files and can be authored in parallel.
- Do not parallelize tasks that edit the same service, route, room component, or shared type file. Complete story phases in order.

### Parallel Example: User Story 1

```text
Run in parallel:
  T005 backend catalog/proposal tests
  T006 frontend catalog/preview tests
  T007 end-to-end preview test

After the catalog shape is agreed, run in parallel:
  T008 canonical JSON and authorized asset files
  T009 catalog loader and validation
```

### Parallel Example: User Story 2

```text
Run in parallel:
  T016 backend vote/cancel tests
  T017 frontend vote-state tests
  T018 end-to-end voting test
```

### Parallel Example: User Story 3

```text
Run in parallel:
  T024 backend approved-identity/outcome tests
  T025 frontend unavailable-status tests
  T026 end-to-end room-only update test
```

## Implementation Strategy

### MVP First

1. Complete Setup and Foundational tasks.
2. Complete User Story 1 to deliver catalog browsing and a room-wide proposal preview.
3. Validate US1 independently before beginning voting.
4. The TMNT catalog entry is publishable only after its local image assets are confirmed authorized and present.

### Incremental Delivery

1. Deliver US1: JSON-backed catalog and shared preview.
2. Add US2: frozen electorate, unanimous voting, cancellation, and live updates.
3. Add US3: apply approved identities to the room only and report Steam profile updates as unavailable.
4. Run Polish tasks before release.

## Notes

- Every task uses the required checklist format: checkbox, sequential ID, optional `[P]`, required story label for story tasks, and concrete file path(s).
- Tests are included before each story's implementation tasks to validate the acceptance criteria and API boundaries.
- The five TMNT image files are included in the repository after product-use authorization was confirmed.
- The official Steam API research found no supported profile-write operation; this task list does not include undocumented endpoints, session-cookie reuse, or password automation.
