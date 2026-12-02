# Room Avatar Preset WebSocket Contract

## Endpoint

Use the existing authenticated endpoint:

`WS /api/v1/rooms/{roomId}/events`

The browser sends the existing HttpOnly `cs_avatar_session` cookie. The server validates the exact configured app origin, a current session, and active room membership before accepting the socket. Do not add client-to-server application messages; create proposals, vote, and cancel through the authenticated HTTP endpoints.

## Snapshot

Extend `room.snapshot` with the current room presentation fields and the latest proposal:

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
      "themeName": "Raphael",
      "themeImage": "/room-avatar-presets/assets/raphael.jpg",
      "seatNumber": 1,
      "isLeader": true
    }
  ],
  "avatarProposal": null
}
```

When present, `avatarProposal` follows the `AvatarProposal` schema in [openapi.yaml](./openapi.yaml), including the frozen electorate, current votes, assignments, terminal status, and per-account profile update outcomes. Before unanimous approval, proposal assignments are a preview and do not replace the room's existing theme overrides.

## Proposal Update Event

Broadcast `avatar-proposal.updated` after proposal creation, any vote change, cancellation, rejection, approval, or membership-driven cancellation:

```json
{
  "type": "avatar-proposal.updated",
  "avatarProposal": {
    "proposalId": "8ef2a7f5-916d-4c1b-83b8-2e5a8396a498",
    "presetId": "sample-theme",
    "presetName": "Sample Theme",
    "status": "PENDING",
    "assignments": [],
    "votes": [],
    "profileUpdateOutcomes": []
  }
}
```

The proposal payload must use canonical server-resolved preset data. A unanimous approval updates room presentation fields only. For this release, each external Steam profile update outcome is `UNAVAILABLE`; no Steam write request is sent.

## Delivery and Validation

- Persist state before broadcasting, and send the full current proposal so clients can replace stale local state.
- Broadcast only within the room to authenticated members. The initiating member may receive the broadcast too; clients must treat repeated state as idempotent.
- Cancel a pending proposal transactionally with any membership change, then broadcast the cancellation after commit.
- Treat all WebSocket payloads as untrusted client input; validate the snapshot and event shapes before rendering.
- On reconnect, replace local state from the fresh snapshot. Do not infer success from a lost event or from a local vote button state.
- Do not include session cookies, Web API keys, or Steam profile-write credentials in any event.
