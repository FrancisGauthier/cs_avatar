# Quickstart: Room Avatar Presets

## Prerequisites

- Complete the setup in the [player room quickstart](../004-player-room-lobby/quickstart.md).
- Use a supported browser and a configured authenticated Steam app session.
- The canonical JSON catalog is `src/cs_avatar/data/room_avatar_presets.json` and is validated at API startup. It includes the TMNT preset; the user confirmed product-use authorization for its five supplied images.
- The TMNT images are stored under `src/frontend/public/room-avatar-presets/assets/`. The loader requires each catalog image to be a present, safe local asset. Confirm product-use authorization before adding any future images or presets.
- Steam Web API profile writes are not supported by this plan. Validation must verify room-only presentation and an explicit unavailable outcome, not a Steam account change.

## Start the Application

Start PostgreSQL and apply migrations:

```powershell
docker compose -f infra/compose.yaml up -d postgres
uv run alembic upgrade head
```

The room-avatar schema is added by `src/cs_avatar/migrations/versions/0003_room_avatar_presets.py`.

Run the API and SPA in separate terminals:

```powershell
uv run uvicorn cs_avatar.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws-ping-interval 20 --ws-ping-timeout 20
npm run dev
```

## Focused Validation

```powershell
uv run pytest tests/backend/rooms
uv run pytest tests/backend/rooms/test_room_avatar_models.py tests/backend/rooms/test_room_avatar_presets.py tests/backend/rooms/test_room_avatar_proposals.py tests/backend/rooms/test_room_avatar_approval.py
uv run ruff check src tests
npm run test -- --run tests/frontend/features/rooms
npm run typecheck
npm run build
npm run e2e
```

## Manual Scenarios

1. Sign in with Steam, create a room, and join it with a second distinct account.
2. Load the preset catalog and verify TMNT displays the name, description, five role previews, and local same-origin images.
3. As the leader, propose a preset. Verify members see the same preview and pending electorate; verify a non-leader cannot create or cancel a proposal.
4. Vote yes from one account in two tabs/devices and verify it remains one account-level vote. A no vote must reject immediately and preserve existing room presentation.
5. Start a new proposal and have all eligible members vote yes. Verify room display names and pictures update, each participant's profile outcome is `UNAVAILABLE`, stored Steam profile snapshots remain unchanged, and no Steam profile write is attempted or claimed.
6. Join, explicitly leave, disconnect the final room socket, or log out while a proposal is pending. Verify the proposal is canceled in the same transaction as the membership change and connected members receive the committed update.
7. Add a new authorized preset to the JSON catalog and place its licensed local images under the configured public asset directory. Restart/redeploy as required, then verify the app reads the new entry without application-code changes. Remove or corrupt a required image/catalog field in a test fixture and verify validation reports the problem rather than silently accepting it.

## Expected Results

- A preset is resolved by its catalog ID on the server; clients cannot substitute names or remote image URLs.
- One no vote prevents approval. Only unanimous approval changes room-only theme presentation.
- Steam `personaName` and `avatarUrl` snapshots remain unchanged. No undocumented Steam endpoint, browser cookie, or password is used.
- Profile changes are clearly marked unavailable until an official, authorized Steam profile-write capability is documented and separately planned.
