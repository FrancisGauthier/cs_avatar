# Research: Player Room Lobby

## Short, Private Invitation Links

**Decision**: Use a first-party short route, `/r#<code>`, rather than sending room invitations to an external URL-shortening service. Generate a cryptographically random 16-byte invite identifier and derive a compact, unpadded URL-safe code containing that identifier plus the first 16 bytes of `HMAC-SHA256(session_secret, "cs-avatar-room-invite:v1:" || invite_id)`. Store the identifier, not the complete bearer code; compare tags in constant time. The URL fragment is not sent in the HTTP request target or referrer, and the SPA submits the code in the join request body. Never log invite codes or request bodies containing them.

**Rationale**: The app needs a stable link that the leader can copy again after a reload without storing a recoverable bearer token. A signed code is reproducible from the room's random identifier and server secret, while a database-only leak does not reveal the complete access code. The 32-byte code encodes to 43 URL-safe characters. Keeping it in a fragment also prevents normal server and proxy access logs from receiving the code. Python's `secrets` module is intended for hard-to-guess URL tokens, and the project already uses a server secret and HMAC-SHA256 helper for session-token digests.

**Alternatives considered**:

- Third-party URL shorteners add an external dependency and disclose a private room invitation to another service.
- Store the raw random token in the database; this makes leader link retrieval easy but allows a database-only compromise to expose all active invitation links.
- Store only a one-way digest; this prevents recovery of the original link for the leader's copy action unless links are rotated or stored elsewhere.

**Sources**:

- [Python `secrets` documentation](https://docs.python.org/3/library/secrets.html) describes cryptographically strong tokens suitable for hard-to-guess URLs.
- Existing project helper: `src/cs_avatar/auth/security.py` (`digest_secret`).

## WebSocket Authentication and Fan-Out

**Decision**: Use FastAPI's native WebSocket route with the existing HttpOnly session cookie. Validate the request origin, current unexpired/non-revoked session, and room membership before accepting. Keep messages room-scoped and schema-validated. Use an in-process connection manager for the initial single-worker deployment; load the durable roster from PostgreSQL on connection/reconnection.

**Rationale**: FastAPI supports dependencies, cookies, headers, and path parameters in WebSocket endpoints. Existing room state and authentication already require PostgreSQL and same-origin cookies. A local connection manager avoids a new broker for the currently specified scale, while a database snapshot repairs the roster after a reconnect. The deployment constraint must remain one API process until shared pub/sub is introduced.

**Alternatives considered**:

- Put a bearer token in the WebSocket query string; rejected because URLs can be recorded and the existing cookie session already provides authentication.
- Add Redis or PostgreSQL `LISTEN/NOTIFY` immediately; deferred because the current requirements give no multi-worker scale target and the repository has no broker infrastructure.
- Use browser polling; rejected because the user explicitly requires WebSocket-based live updates.

**Sources**:

- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/) documents WebSocket endpoints and use of dependencies, cookies, headers, and path parameters.
- [MDN WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSocket) documents connection and message events used by the SPA.
- [OWASP WebSocket Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html) recommends exact origin allowlists, session checks for long-lived connections, closing sockets on logout, and excluding tokens and sensitive message contents from logs.
- [PostgreSQL explicit locking](https://www.postgresql.org/docs/17/explicit-locking.html) documents row locks used to serialize competing seat allocations.

**Operational security**: Validate the `Origin` against the configured app origin, bind each socket to the authenticated session and member, and close it on logout or session expiry. Because the room socket has no client application messages, reject unexpected client data and enforce connection/idle limits.

## Browser Notifications

**Decision**: Let a signed-in room member opt in through an explicit control. Request notification permission only in response to that user action. When permission is `granted`, show a browser notification for another member's join/leave event received over the open room WebSocket. Otherwise, update the in-room roster without claiming that a browser notification was delivered.

**Rationale**: Browsers require user consent, and current browser guidance recommends requesting it only following an explicit gesture. A normal page WebSocket plus the Notifications API supports connected room pages in compatible browsers. Some mobile browsers do not support the non-persistent `Notification` constructor; those clients use roster updates without a system notification. Delivery while the app is closed would require a service worker and push service, which the request does not require.

**Alternatives considered**:

- Prompt automatically on page load; rejected because it is intrusive and may be blocked by browsers.
- Add service-worker push delivery for closed browsers; deferred because it adds a push subscription, service-worker, and push-provider lifecycle beyond the requested connected-room notifications.

**Sources**:

- [MDN: Using the Notifications API](https://developer.mozilla.org/en-US/docs/Web/API/Notifications_API/Using_the_Notifications_API) describes permission states, user-gesture permission requests, and persistent notifications through service workers.
- The same MDN guidance notes that the `Notification()` constructor is not supported on most mobile browsers; those clients must receive a graceful in-app fallback unless a later scope adds service-worker notifications.

## Existing Application Constraints

- `src/cs_avatar/api/auth.py` scopes the app session cookie to `/api/v1/auth`. Room routes outside that prefix would not receive it, so the cookie must be scoped to `/api/v1` and its logout deletion must use the same path.
- Validate the exact configured origin on state-changing room HTTP requests as well as WebSocket handshakes because the app session is cookie-authenticated.
- `vite.config.ts` proxies `/api`; the development proxy must enable WebSocket forwarding for the room event route.
- `src/cs_avatar/main.py` owns application lifespan and async database setup. Register room routes there and initialize/close the connection manager there.
- Existing sign-in returns to the SPA root. The invite path must survive the same-tab Steam redirect; preserve the validated room route in tab-scoped session storage and restore it only after the app session is confirmed.
- Existing tests use SQLite for fast backend coverage. Add a PostgreSQL-backed check for transaction/locking behavior because SQLite does not prove PostgreSQL row-lock semantics.
- Keep the room's current `leader_steam_id` in the room snapshot and leave event so all connected clients apply leader succession consistently.
