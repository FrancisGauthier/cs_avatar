# Implementation Plan: Room Avatar Presets

**Branch**: `master` | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

## Summary

Load a validated preset catalog from a JSON source file, let room leaders propose a preset, and persist unanimous voting and room-only themed identities in the existing room system. The Steam Web API documentation reviewed for this plan exposes profile summaries for display, not a supported profile-write operation; Steam OpenID authenticates identity but does not grant profile-editing permission. Therefore this plan does not attempt to change Steam accounts. After unanimous approval, the room may show the approved theme and must report Steam profile updates as unavailable until Valve documents an authorized write capability.

## Technical Context

- **Language/Version**: Python 3.12+, TypeScript 5.9, React 19
- **Primary Dependencies**: Existing FastAPI, Pydantic, SQLAlchemy async, asyncpg, PostgreSQL, React, Vite, and browser WebSocket APIs; no new runtime dependencies
- **Storage**: PostgreSQL for proposals, frozen electorates, votes, and room-only identity overrides; JSON file for the preset catalog; local static files for preset images
- **Testing**: pytest and Ruff for backend; Vitest, TypeScript checking, and Playwright for frontend and end-to-end flows
- **Target Platform**: Same-origin browser SPA and FastAPI ASGI backend using the existing Steam session cookie
- **Project Type**: Web application with SPA and API
- **Performance Goals**: Every connected member sees a proposal or vote change within two seconds; support the existing maximum of five members per room
- **Constraints**: Only the current leader can propose; every member present at proposal creation must vote yes; membership changes cancel a pending proposal; preset images must be local paths to authorized assets; no undocumented Steam profile-write calls; preserve the existing single-worker WebSocket deployment constraint
- **Scale/Scope**: Five role slots per preset, up to five members per room, one pending proposal per room, and multiple catalog entries maintained through JSON

## Constitution Check

| Principle | Status | Plan response |
|---|---|---|
| I. Security First | Pass with constraints | Reuse cookie-authenticated membership, enforce leader/voter authorization server-side, and make no Steam profile-write attempt without an official authorized capability. |
| II. Complete Input Validation | Pass | Validate the catalog at load time and validate preset IDs, votes, room membership, and proposal state at API boundaries. Constrain image paths to the local preset asset directory. |
| III. SPA-First Architecture | Pass with justified backend work | Keep catalog presentation and vote UX in the SPA. Use the existing backend and PostgreSQL only for trusted authorization, shared durable proposals/votes, and consistent room state. |
| IV. Testable Contracts | Pass | Specify REST, WebSocket, and preset JSON contracts; add focused backend, frontend, and end-to-end coverage. |
| V. Simplicity and Maintainability | Pass | Reuse existing FastAPI, SQLAlchemy, PostgreSQL, room WebSocket, and test tooling; add no runtime dependency or separate service. |
| VI. Counter-Strike 2 Brand and Theme Consistency | Pass (authorization confirmed) | User confirmed product-use authorization for the supplied images. Use local image assets and do not imply Valve or game affiliation. |
| VII. Repository Structure | Pass | Keep application code/data/assets under `src/`, tests under `tests/`, and planning artifacts under this feature directory in `specs/`. |

No constitution violations require an exception. Actual Steam profile writing is not included because the reviewed official Steam Web API documentation provides no supported profile-editing operation.

## Design Decisions

- Store the canonical catalog in `src/cs_avatar/data/room_avatar_presets.json`. Validate it at API startup and expose it to authenticated room members through the room API; the SPA loads the catalog from that endpoint. A catalog change requires an API restart/redeployment.
- Store image files under `src/frontend/public/room-avatar-presets/assets/` and use same-origin path references in the JSON. Configure Vite to use this in-`src` public directory so assets remain inside the constitution's repository layout. Do not embed image bytes as base64.
- The backend accepts only a preset ID, then resolves the canonical roles and images from the validated catalog. It never trusts a client-supplied role list or image URL.
- Persist proposals and votes in PostgreSQL. Freeze eligible Steam IDs and their seats at proposal creation; unique proposal/member votes make voting consistent across tabs and devices.
- A unanimous proposal applies presentation-only name/image overrides to participating room members and records Steam profile outcomes as unavailable. Do not call undocumented Steam endpoints, use browser session cookies, or simulate account changes.
- Send proposal snapshots and updates over the existing authenticated room WebSocket. Commit state changes before broadcasting. Membership changes cancel a pending proposal in the same transaction as the membership change.
- Only add product-approved image assets. The user confirmed product-use authorization for the five supplied images, which are included in the initial preset.

## Project Structure

### Documentation (this feature)

```text
specs/005-room-avatar-presets/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── openapi.yaml
    ├── websocket.md
    └── presets.schema.json
```

### Source Code (repository root)

```text
src/
├── cs_avatar/
│   ├── api/rooms.py
│   ├── data/room_avatar_presets.json
│   ├── migrations/versions/0003_room_avatar_presets.py
│   ├── persistence/models.py
│   └── rooms/
│       ├── schemas.py
│       └── service.py
└── frontend/
    ├── public/room-avatar-presets/assets/
    └── features/rooms/
        ├── RoomLobby.tsx
        ├── api.ts
        └── types.ts

tests/
├── backend/rooms/
└── frontend/
    ├── features/rooms/
    └── e2e/
```

**Structure Decision**: Extend the existing Python package, SQLAlchemy persistence, Alembic migrations, and React room feature. Keep preset configuration in the backend package so it is authoritative for both catalog responses and proposals; keep approved image files in the frontend's Vite-served static directory. Do not add a separate project or service.

## Complexity Tracking

No constitution exceptions or additional architectural projects are planned.
