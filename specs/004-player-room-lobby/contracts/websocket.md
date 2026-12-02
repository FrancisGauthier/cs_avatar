# Room WebSocket Contract

## Endpoint

`WS /api/v1/rooms/{roomId}/events`

The browser uses `wss:` on HTTPS pages and `ws:` on local development. The browser sends the existing HttpOnly `cs_avatar_session` cookie automatically. The server validates the cookie-backed session, the exact configured app origin, and active room membership before accepting the connection. Credentials and invite codes are never sent as query parameters or WebSocket messages.

## Server-to-Client Messages

Messages are UTF-8 JSON objects. The server sends a complete snapshot after connection, followed by room-scoped membership events.

### `room.snapshot`

```json
{
  "type": "room.snapshot",
  "roomId": "8ef2a7f5-916d-4c1b-83b8-2e5a8396a498",
  "leaderSteamId": "76561198000000000",
  "players": [
    {
      "steamId": "76561198000000000",
      "personaName": "Example Player",
      "avatarUrl": "https://steamcdn-a.akamaihd.net/example.jpg",
      "seatNumber": 1,
      "isLeader": true
    }
  ]
}
```

### `player.joined`

```json
{
  "type": "player.joined",
  "player": {
    "steamId": "76561198000000000",
    "personaName": "Example Player",
    "avatarUrl": "https://steamcdn-a.akamaihd.net/example.jpg",
    "seatNumber": 1,
    "isLeader": true
  }
}
```

### `player.left`

```json
{
  "type": "player.left",
  "steamId": "76561198000000000",
  "personaName": "Example Player",
  "seatNumber": 1,
  "leaderSteamId": "76561198000000001"
}
```

### `room.closed`

```json
{
  "type": "room.closed",
  "roomId": "8ef2a7f5-916d-4c1b-83b8-2e5a8396a498"
}
```

Membership messages are emitted after the database transaction commits and are delivered to other connected members, not the player who caused the change. The client treats messages as untrusted input and validates each shape before updating the roster or displaying a notification.

## Errors and Reconnection

- Reject unauthenticated, wrong-origin, and non-member handshakes with a policy-violation close; do not reveal whether an unrelated room exists.
- Close a connection when its app session is logged out or expires, or when the member leaves.
- Associate sockets with a digest of their owning app session so logout closes only that session's connections; do not retain or log the raw cookie.
- The client reconnects with bounded backoff. On each successful reconnect, the server sends a fresh `room.snapshot`; snapshots replace local roster state and prevent missed events or duplicate seats.
- There are no client-to-server application messages. Seat changes use the authenticated HTTP endpoints.
- The server limits each Steam account to ten concurrent connections per room, checks session expiry for long-lived sockets, and handles ping/pong or idle timeouts. Do not log invite codes, cookies, session identifiers, or complete room payloads.
- The initial connection registry is process-local, so deployments run one API process. A shared pub/sub transport is required before adding workers or replicas.
- Browser notifications are created client-side only when the user has granted permission. No event is delivered by push when the room page is closed.
