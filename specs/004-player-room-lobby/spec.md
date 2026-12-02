# Feature Specification: Player Room Lobby

**Feature Branch**: `[004-player-room-lobby]`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "new user story. i want a user that has signed on to create a room of players. a room can have a max of five players. each has to be signed on using thier steam account. the player that creates a room join automatically the room as the leader of the room. the leader can send an invitation link to the room to other players. a button "copy room link" copies the room link in the leader clipboard. the room link must be unique and random so that unauthorized players cannot access the room. when a player navigates to the room link, the app verifies if he is signed in with his steam account. if not, he goes under the sign in with steam process. when a player joins a room, he takes a seat and other players in the rooms sees his avatar and account name in that seat. all players in the room can see players names and avatars. the room has max five seats. Follow-up: use a short URL pattern, WebSockets for real-time join/leave updates, and browser notifications for room activity."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Create and Invite Players (Priority: P1)

A signed-in player creates a room and is immediately seated as its leader. The leader copies the room's invitation link and shares it with other players.

**Why this priority**: Creating a room and sharing a way to join it establishes the core multiplayer session.

**Independent Test**: Sign in with a Steam account, create a room, and copy its invitation link. Verify the creator is shown as leader in one of the five seats and that the copied link opens that room.

**Acceptance Scenarios**:

1. **Given** a player is signed in with Steam and is not in a room, **When** they create a room, **Then** the room is created with five seats and the creator is seated as its leader.
2. **Given** the leader is in an active room, **When** they select "Copy room link", **Then** the invitation link for that room is copied to their clipboard and the app confirms the result.
3. **Given** two rooms are created, **When** their invitation links are compared, **Then** each link identifies only its corresponding room and is not predictably guessable.

---

### User Story 2 - Join an Invited Room (Priority: P1)

A player opens a room invitation link. If they are not signed in, they complete Steam sign-in and return to the invited room; if signed in, they can join directly. They occupy an available seat.

**Why this priority**: Invited players must be able to enter the room while room capacity and access remain controlled.

**Independent Test**: Open a valid room link with both signed-in and signed-out accounts. Complete sign-in when prompted, then verify the player joins the intended room only when a seat is available.

**Acceptance Scenarios**:

1. **Given** a valid invitation link and an available seat, **When** a signed-in player opens the link and joins, **Then** the player is assigned one of the room's available seats.
2. **Given** a valid invitation link and an available seat, **When** a signed-out player opens the link, **Then** the app starts Steam sign-in and returns the player to the invited room after successful sign-in.
3. **Given** a room already has five players, **When** another signed-in player opens its link, **Then** they are not admitted and are told the room is full.
4. **Given** an invalid or unknown invitation link, **When** a player opens it, **Then** they are not admitted to any room and are told the link is unavailable.
5. **Given** a player already occupies a seat in a room, **When** the same Steam account joins that room from another browser tab or device, **Then** the player keeps the existing seat and does not occupy another seat.

---

### User Story 3 - See the Room Roster (Priority: P2)

Players in a room can identify everyone occupying a seat by their Steam account name and avatar.

**Why this priority**: A shared, recognizable roster lets players confirm who has joined before playing together.

**Independent Test**: Join a room with multiple distinct Steam accounts and verify every player sees the same occupied seats with the corresponding account names and avatars.

**Acceptance Scenarios**:

1. **Given** two or more players occupy seats, **When** any player views the room, **Then** they can see each seated player's Steam account name and avatar in that player's seat.
2. **Given** a player joins an occupied room, **When** the room roster updates, **Then** the other players can see that player's account name and avatar in their seat.

---

### User Story 4 - Receive Room Activity Updates (Priority: P2)

Players see the room roster update when someone joins or leaves, and can receive a browser notification about that activity when they have enabled notifications.

**Why this priority**: Timely updates help players understand who is present without repeatedly checking the room.

**Independent Test**: Open the same room in two signed-in accounts, join or leave with one account, and verify the other account's roster updates and receives a browser notification when permission is granted.

**Acceptance Scenarios**:

1. **Given** at least two players are in a room, **When** a player joins or leaves, **Then** the other connected players see the roster update in real time.
2. **Given** a player has granted browser notification permission, **When** another player joins or leaves, **Then** the player receives a browser notification describing the activity.
3. **Given** browser notifications are unsupported or permission is denied, **When** a player joins or leaves, **Then** the connected roster still updates and the app does not repeatedly prompt for permission.
4. **Given** a player has the room open in more than one app instance, **When** one instance closes, **Then** the player keeps their seat while another instance remains connected; when all room instances close, the player leaves and others are notified.
5. **Given** the room leader leaves while other players remain, **When** the roster updates, **Then** leadership passes to the longest-standing remaining player; when the last player leaves, the room closes.

### Edge Cases

- When multiple players attempt to take the final available seat at the same time, no more than one is admitted to that seat and the room never exceeds five players.
- When Steam sign-in fails or is cancelled after a player opens an invitation link, the player is not admitted to the room.
- When the clipboard is unavailable or permission is denied, the app informs the leader that the link was not copied and provides an accessible way to retry or retrieve it.
- When a room link is malformed, expired, or refers to a room that is no longer available, the app denies entry and explains that the link is unavailable.
- When a player's avatar cannot be loaded, the roster still identifies the player by account name and displays a fallback avatar.
- When a WebSocket connection is interrupted, the client reconnects and refreshes the current room roster without creating a duplicate seat.
- When browser notification permission is denied or unavailable, roster updates continue without showing a browser notification.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow only players signed in with a Steam account to create a room or occupy a room seat.
- **FR-002**: The system MUST create a room with exactly five seats and automatically seat its creator as the room leader.
- **FR-003**: The system MUST provide the room leader with a "Copy room link" action that copies the room's invitation link and reports whether the copy succeeded.
- **FR-004**: The system MUST give each room a unique, randomly generated invitation link that cannot be feasibly guessed by an unauthorized person.
- **FR-005**: The system MUST admit a player using a valid room invitation link only after successful Steam sign-in and only if a seat is available.
- **FR-006**: For a player who opens an invitation link while signed out, the system MUST resume that room-joining flow after successful Steam sign-in.
- **FR-007**: The system MUST prevent a room from containing more than five players, including its leader, even when join attempts happen concurrently.
- **FR-008**: The system MUST show all seated players the Steam account name and avatar of each player in the room.
- **FR-009**: The system MUST deny entry through an invalid, unavailable, or full-room link and provide a clear, non-sensitive explanation.
- **FR-010**: The system MUST NOT grant room access based only on knowing a room name or other public room information.
- **FR-011**: The system MUST provide a compact, unique invitation link for each room using an unguessable random code.
- **FR-012**: The system MUST assign no more than one seat in a room to the same Steam account, including when that account joins from multiple browser tabs or devices.
- **FR-013**: A player MUST be able to leave a room using an exit action; the system MUST also remove that player after all of their open room instances disconnect.
- **FR-014**: The system MUST update connected room members' rosters in real time when a player joins or leaves.
- **FR-015**: The system MUST offer browser notifications for join and leave events, requesting permission only after a player action.
- **FR-016**: If browser notifications are unsupported or permission is not granted, the system MUST continue to update the in-room roster without claiming that a browser notification was delivered.
- **FR-017**: When the room leader leaves, the system MUST assign leadership to the longest-standing remaining player; when the final player leaves, the room MUST close and its invitation link MUST no longer admit players.

### Key Entities

- **Room**: A private gathering of up to five Steam-authenticated players, including one leader, with a unique invitation link.
- **Seat**: One of five positions in a room, occupied by at most one player.
- **Player**: A person represented in the room by their signed-in Steam account name and avatar.
- **Invitation link**: A unique, unguessable link used to identify and request entry to its associated room.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In all tested combinations of one through five players, a room never displays or admits more than five occupied seats.
- **SC-002**: In 100% of tested join attempts using an invalid link, a full room, or an unsuccessful Steam sign-in, the requester is not admitted.
- **SC-003**: In usability testing, at least 90% of signed-in leaders can create a room and copy its invitation link within one minute without assistance.
- **SC-004**: After a player joins or leaves, all other connected players see the updated roster within two seconds in at least 95% of test events.
- **SC-005**: In browsers that support notifications and where permission is granted, at least 95% of join and leave events produce a browser notification for other connected players within two seconds.

## Assumptions

- Steam sign-in and the Steam account profile information (account name and avatar) are available from the existing sign-in experience.
- Possession of a valid invitation link is the authorization to request entry; no separate named-player allowlist or invitation approval step is required.
- Browser notifications require the player's permission and an active connection to the room; delivering notifications while the application is closed is outside this feature's scope.
- A room closes when its last player leaves. If the leader leaves while other players remain, leadership transfers to the longest-standing remaining player.
- A backend process restart closes its active rooms; players create a new room after a restart.
- Link expiration policies, kicking players, and public room discovery are outside this feature's scope.
- If an avatar is unavailable, the room can use a fallback image while continuing to show the player's account name.
