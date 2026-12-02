# Quickstart: Player Room Lobby

## Prerequisites

- Complete the Steam sign-in setup from [the Steam login quickstart](../002-steam-login/quickstart.md).
- Configure the existing local environment and secrets as described there.
- Use a supported browser on `localhost` or an HTTPS origin. Browser notifications require an available Notifications API and explicit user permission.
- Run exactly one API worker for this release; the WebSocket connection registry is process-local. Startup closes active rooms from a previous process, so players must create a new room after an API restart.
- Browser notifications are in-page activity alerts only. They are shown only while a room page is connected and permission has been granted; they are not push notifications and are not available in every browser/context.

## Run and Validate

Start PostgreSQL and apply migrations:

```powershell
docker compose -f infra/compose.yaml up -d postgres
uv run alembic upgrade head
```

Run focused checks:

```powershell
uv run pytest tests/backend
uv run ruff check src tests
npm run test -- --run
npm run typecheck
npm run e2e
```

The final-seat concurrency test uses PostgreSQL and is skipped unless `ROOM_TEST_DATABASE_URL` is set. Point it at a disposable database where the test user can create schemas; the fixture creates and drops its own isolated schema:

```powershell
$env:ROOM_TEST_DATABASE_URL = "postgresql+asyncpg://user:password@localhost:5432/cs_avatar_test"
uv run pytest tests/backend/rooms/test_room_routes.py
```

For manual end-to-end validation, run the API and SPA in separate terminals:

```powershell
uv run uvicorn cs_avatar.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws-ping-interval 20 --ws-ping-timeout 20
npm run dev
```

Restarting the API intentionally closes any active rooms and clears their seats. Create a new room after restart and send its new invitation link.

## Scenarios and Expected Outcomes

1. Sign in with a Steam account and create a room. Verify the creator becomes leader and occupies one of five seats.
2. Select **Copy room link**. Verify the clipboard receives a compact same-origin `/r#<code>` URL and that repeating the action returns the same valid invitation.
3. Open the link in a second browser context. Verify a signed-out player is sent through Steam sign-in and returns to the same invite; after successful sign-in, they occupy one seat and both players see the same roster.
4. Open the same room link with the same Steam account in another tab/device. Verify it retains the existing seat and does not add another member.
5. Open a room already containing five distinct accounts with a sixth account. Verify the room stays at five seats and the sixth player receives a full-room message.
6. With two room members connected, join and leave using one account. Verify the other account's roster and WebSocket events reflect each change.
7. Grant browser notification permission through the room's user-initiated control, then join/leave from another account. Verify one activity notification is displayed; deny permission in a separate context and verify roster updates still work without a prompt on every event.
8. Open two room instances as one Steam account, close one, and verify its seat remains occupied. Close the final instance and verify the seat is released and other players are notified.
9. Leave as room leader while other players remain. Verify leadership passes to the longest-standing remaining player. Leave with the final player and verify the invite is no longer usable.
10. Submit malformed, altered, unknown, and full-room invite codes. Verify each is denied with a non-sensitive unavailable/full response and no room details are exposed; verify the invite code is absent from server request logs.

For payloads and error behavior, see [the HTTP contract](./contracts/openapi.yaml) and [the WebSocket contract](./contracts/websocket.md). For persisted fields and lifecycle rules, see [data-model.md](./data-model.md).
