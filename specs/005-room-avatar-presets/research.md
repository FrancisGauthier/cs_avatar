# Research: Room Avatar Presets

## Decisions

### Steam profile write capability

- **Decision**: Do not attempt to change Steam display names or avatars through the current Steam Web API integration. After unanimous approval, apply only the room's presentation identity and report each Steam profile update as unavailable.
- **Rationale**: Valve's Steam Community developer documentation describes Steam Web APIs as providing information for display on third-party websites and describes Steam OpenID as an authentication mechanism that returns the user's SteamID. The official `ISteamUser/GetPlayerSummaries` method documents player summaries for display. The official documentation reviewed for this plan does not document a supported endpoint to write a user's persona name or avatar, and OpenID sign-in does not grant profile-editing permission.
- **Alternatives considered**: Calling undocumented/private endpoints, reusing browser Steam cookies, or automating a Steam login would not be an authorized documented integration and are excluded. Revisit profile writes only if Valve documents a supported, user-authorized capability.

### Preset catalog and image representation

- **Decision**: Keep the canonical preset catalog in a versioned JSON file at `src/cs_avatar/data/room_avatar_presets.json`. Use local same-origin image paths under `src/frontend/public/room-avatar-presets/assets/`; do not store base64 image data in the catalog.
- **Rationale**: A single catalog keeps theme metadata and role mapping easy to inspect and extend. The backend can validate and serve this source of truth, and can resolve a submitted preset ID to canonical data rather than trusting client-supplied names or image URLs. Local paths keep the JSON compact and allow image assets to be replaced independently. Catalog changes take effect after the API is restarted or redeployed.
- **Alternatives considered**: Bundling separate preset copies in frontend and backend risks drift. Client-supplied role data would not be authoritative. Base64 images would enlarge the JSON and make image updates harder to review.

### Proposal and vote state

- **Decision**: Store pending proposals, frozen eligible members, votes, and approved room-only identity overrides in PostgreSQL. Send state snapshots and updates through the existing authenticated room WebSocket.
- **Rationale**: Votes must be shared across tabs/devices and room members need one consistent proposal outcome. The existing room service already persists memberships and has a transactional membership lifecycle; the existing WebSocket manager provides room-scoped fan-out. Database transactions can cancel a pending proposal atomically with a join or leave.
- **Alternatives considered**: Browser-local vote state or WebSocket-only state would diverge across devices and would not reliably freeze the electorate. A new message broker or service is unnecessary for the existing single-worker deployment.

### Asset authorization

- **Decision**: Include only assets confirmed as authorized for product use. Keep the preset unavailable if its required image files are missing or unauthorized.
- **Rationale**: The project constitution requires original or properly authorized assets. After this plan was created, the user confirmed product-use authorization for the five supplied TMNT images; those assets are now included in the local catalog.
- **Alternatives considered**: Copying the referenced files without confirming product-use rights is not acceptable. Replacing them with unrelated imagery would change the requested theme.

## Research Sources

- Valve, Steam Community Developer documentation: <https://steamcommunity.com/dev/>
- Valve, `ISteamUser` Web API documentation, including `GetPlayerSummaries`: <https://partner.steamgames.com/doc/webapi/ISteamUser#GetPlayerSummaries>
- OpenID Authentication 2.0 specification: <https://openid.net/specs/openid-authentication-2_0.html>
- Existing Steam profile lookup implementation: `src/cs_avatar/auth/steam_profile.py`
- Existing room persistence and WebSocket patterns: `src/cs_avatar/persistence/models.py`, `src/cs_avatar/api/rooms.py`, and `src/cs_avatar/rooms/connections.py`
