# Feature Specification: Room Avatar Presets

**Feature Branch**: `[005-room-avatar-presets]`

**Created**: 2026-12-01

**Status**: Ready for planning

**Input**: User description: "As the room leader, select a themed preset of player names and profile pictures, preview the five roles in the room, and have every player approve before applying the names and pictures to their Steam profiles and Counter-Strike game. The first theme is Teenage Mutant Ninja Turtles, with Raphael, Splinter, Donatello, Leonardo, and Michelangelo and the five supplied images."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Browse and Preview a Theme (Priority: P1)

As a room leader, I want to browse presets with a name, description, and player previews, then select a preset so the whole room can see the proposed themed identities.

**Why this priority**: Seeing the available theme and its effect on the room is the core user value and must work before voting or account changes.

**Independent Test**: Open the preset list as a room leader, select the initial theme, and verify that each room seat shows its assigned themed name and picture while the proposal awaits votes.

**Acceptance Scenarios**:

1. **Given** an authenticated room with a leader, **When** the leader opens the preset list, **Then** each available preset shows its name, description, and the names and pictures of its player roles.
2. **Given** the initial five-role theme is available, **When** the leader selects it, **Then** occupied seats show Raphael, Splinter, Donatello, Leonardo, and Michelangelo with their corresponding supplied pictures in ascending seat order, and roles beyond the current membership remain unused.
3. **Given** a theme proposal is awaiting votes, **When** any room member views the room, **Then** that member sees the same proposed names, pictures, and voting status.
4. **Given** a preset contains a picture that is unavailable or not authorized for product use, **When** a leader browses presets, **Then** that preset is not offered for selection.

---

### User Story 2 - Vote on a Room Theme (Priority: P1)

As a room member, I want to approve or reject a proposed theme so no player's Steam profile is changed without unanimous consent from the room.

**Why this priority**: The vote protects every participant from an unwanted change to their public Steam identity.

**Independent Test**: Propose a theme with multiple members, cast votes from each member, and verify unanimous approval is required; one rejection must prevent all profile-update attempts.

**Acceptance Scenarios**:

1. **Given** a theme proposal is pending, **When** a room member votes yes, **Then** the vote is visible to the room and the proposal remains pending until every eligible member votes yes.
2. **Given** a theme proposal is pending, **When** any eligible member votes no, **Then** the proposal is rejected, the room preview returns to the members' current identities, and no Steam profile update is attempted.
3. **Given** all eligible members have voted yes, **When** the final yes vote is recorded, **Then** the proposal is approved and profile updates may begin only through an authorized Steam-supported method.
4. **Given** a proposal is pending, **When** the room leader cancels it or the room membership changes, **Then** the proposal is canceled, the preview returns to current identities, and no profile update is attempted.
5. **Given** a room member is not the leader, **When** they attempt to propose a preset, **Then** the proposal is denied and no room identity changes.
6. **Given** a member has multiple tabs or devices open, **When** they vote on a proposal, **Then** all instances show the same single vote for that member.

---

### User Story 3 - Apply an Approved Theme (Priority: P2)

As a room member, I want an unanimously approved preset to update my Steam name and picture so the themed identity is also reflected in Counter-Strike.

**Why this priority**: Applying the approved identity completes the experience, but it depends on an authorized way to update Steam profile data.

**Independent Test**: With a supported and authorized profile-update path available, approve a proposal unanimously and verify the result for each participating account; verify that an external failure is reported without claiming that every account changed.

**Acceptance Scenarios**:

1. **Given** every eligible member approved the proposal and authorized the required account action, **When** updates complete, **Then** each member sees whether their Steam name and picture were updated successfully.
2. **Given** an approved proposal has a profile update fail for one member, **When** the outcome is reported, **Then** the app identifies the actual result for each member and does not claim that failed or unattempted changes succeeded.
3. **Given** the Steam platform does not provide an authorized profile-update capability, **When** the proposal is approved, **Then** the app does not simulate a successful Steam change and explains that the profile update is unavailable.

---

### Edge Cases

- A preset has five distinct roles but the room may contain fewer than five members; assign the first roles in ascending seat order and leave the remaining roles unused.
- A member disconnects, leaves, or a new member joins while a vote is pending; cancel the proposal and restore the current identities.
- A member has already voted yes and changes their vote to no before the proposal resolves; the no vote rejects the proposal.
- A member does not vote; the proposal remains pending until the leader cancels it or membership changes.
- A member joins after a theme has been approved; do not silently assign a role or change that member's Steam profile. The leader may propose the theme again for the current membership.
- The same Steam account appears in multiple browser tabs; the member has one vote for the room, not one vote per tab.
- A participant's current Steam profile is unavailable or missing a picture; the preset preview still shows the themed identity and the failure to update must be reported.
- A Steam profile update succeeds for some accounts and fails for others; report per-account outcomes without promising rollback or atomic updates.
- A supplied picture is unavailable or not authorized for use; do not publish or apply the affected preset until an approved picture is available.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST present each available preset with its theme name, description, and a preview of every role's player name and picture.
- **FR-002**: The initial Teenage Mutant Ninja Turtles preset MUST contain five distinct roles, in this order: Raphael (`Raphael.jpg`), Splinter (`Splinter.jpg`), Donatello (`Donatello.jpg`), Leonardo (`leonardo.jpg`), and Michelangelo (`Michelangelo.jpg`). The corresponding supplied picture MUST be shown for each role, subject to the project's authorized-asset requirement.
- **FR-003**: Only the current room leader MUST be able to propose a preset for that room.
- **FR-004**: A selected preset MUST appear as a proposal in the room, showing the proposed names and pictures for the participating seats without changing any member's Steam profile before unanimous approval.
- **FR-005**: The system MUST identify the room members eligible to vote when a proposal is created and allow each eligible member one current yes/no vote, shared across that member's tabs and devices.
- **FR-006**: The system MUST approve a proposal only after every eligible member has voted yes.
- **FR-007**: A no vote MUST reject the proposal and prevent any Steam profile-update attempt for that proposal.
- **FR-008**: The system MUST allow the leader to cancel a pending proposal. A proposal MUST also be canceled if room membership changes before the vote resolves.
- **FR-009**: When a proposal is canceled or rejected, the room MUST restore each member's current identity and show the proposal outcome to all room members.
- **FR-010**: Once a proposal is unanimously approved, the system MUST update each participating Steam profile name and picture only when a supported, explicitly authorized Steam profile-editing capability is available. If no such capability is confirmed, the system MUST NOT attempt an account change or claim that a Steam profile changed; the approved names and pictures may remain a room-only theme preview.
- **FR-011**: The system MUST report profile-update outcomes per member and MUST NOT claim success for an update that was unavailable or failed.
- **FR-012**: The preset MUST be available when a room has fewer than five members. It MUST assign the first roles to occupied seats in ascending seat-number order and leave roles beyond the current membership unused.
- **FR-013**: Presets MUST use only pictures authorized for use in the product; a preset with an unavailable or unauthorized picture MUST NOT be offered for selection.

### Key Entities *(include if feature involves data)*

- **Preset**: A named theme with a description and a set of player roles.
- **Preset role**: A themed player name and picture associated with a unique position in a preset.
- **Theme proposal**: A room-scoped selection, its proposer, participating members, votes, and outcome.
- **Member vote**: One room member's current yes/no response to a proposal.
- **Profile update outcome**: The per-member result of applying an approved themed name and picture.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of available preset list entries show the theme name, description, and every role's name and picture without requiring a separate detail view.
- **SC-002**: In all tested rooms, every member sees the same proposed role assignment and vote status within two seconds of a proposal or vote change.
- **SC-003**: In 100% of tested proposals, no profile update is attempted before all eligible members have voted yes.
- **SC-004**: In 100% of tested proposals containing a no vote, zero Steam profile updates are attempted and the room returns to current identities.
- **SC-005**: After a unanimous vote, 100% of participants receive an accurate per-account outcome, and no failed update is reported as successful.

## Assumptions

- The feature reuses the existing authenticated room membership and leader role.
- A member's seat determines their preset role; duplicate roles are not allowed within a room.
- A proposal's eligible voters are the room members present when the proposal is created. Any membership change cancels the proposal rather than silently changing the electorate.
- A yes vote can be changed to no while the proposal is pending; a no vote immediately rejects the proposal.
- Preset previews are temporary room presentation state until a unanimous vote is completed.
- When a member joins after a theme has been approved, that member retains their current identity until the leader proposes a theme for the current membership and all eligible members approve it.
- The provided image files are user-supplied references; production use requires confirmation that the product is authorized to use them.
- Steam profile changes remain unavailable until a supported and explicitly authorized profile-editing capability is confirmed; room-only previews do not imply that Steam or Counter-Strike account data changed.
- The app cannot guarantee an atomic rollback if an external profile update succeeds for some accounts and fails for others; it must report each actual outcome.
