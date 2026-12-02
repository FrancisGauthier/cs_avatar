# Data Model: Room Avatar Presets

## Preset Catalog

The canonical catalog is stored in `src/cs_avatar/data/room_avatar_presets.json` and validated when the API starts.

| Field | Type/constraint | Meaning |
|---|---|---|
| `PresetCatalog.schemaVersion` | Integer, currently `1` | Catalog format version |
| `PresetCatalog.presets` | Array of presets | Themes selectable by room leaders |
| `Preset.id` | Unique lowercase slug | Stable identifier submitted by the client |
| `Preset.name` | Non-empty string, maximum 80 characters | Theme label |
| `Preset.description` | Non-empty string, maximum 280 characters | Theme description |
| `Preset.roles` | Exactly five ordered roles | Ordered themed identities; the first role is assigned to the lowest occupied room seat |
| `Role.position` | Unique integer, 1–5 | Role order within the preset, independent of the member's actual seat number |
| `Role.playerName` | Non-empty string, maximum 128 characters | In-room themed display name |
| `Role.image` | Local same-origin path under `/room-avatar-presets/assets/` | In-room themed picture |

Catalog validation rejects duplicate preset IDs, duplicate role positions, missing role slots, unsafe image paths, invalid field lengths, and malformed JSON. The backend serves the validated catalog to authenticated room members and resolves proposal requests by `presetId`; clients cannot override role names or image paths. Only presets with product-approved, present image assets may be included.

The initial catalog entry is `tmnt` and follows the specification's five-role order: Raphael (`Raphael.jpg`), Splinter (`Splinter.jpg`), Donatello (`Donatello.jpg`), Leonardo (`leonardo.jpg`), and Michelangelo (`Michelangelo.jpg`). The five supplied images are included in the local asset directory after product-use authorization was confirmed. At proposal creation, order the occupied members by actual seat number and map them to roles by ascending `position`; any roles beyond the member count remain unused.

## Existing Entity: RoomMember

Add nullable room-presentation overrides to the existing member record:

| Field | Type/constraint | Meaning |
|---|---|---|
| `theme_name` | Nullable string, maximum 128 characters | Current in-room themed display name |
| `theme_image_path` | Nullable local path, maximum 2048 characters | Current in-room themed picture |

The original Steam `persona_name` and `avatar_url` remain unchanged. The room response includes both source profile data and the optional theme overrides; the UI displays the theme values when present and otherwise displays the Steam profile snapshot. A newly joining member has no theme override until included in a later unanimously approved proposal.

## Entity: RoomAvatarProposal

Represents one room-scoped proposal and its immutable role snapshot.

| Field | Type/constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Proposal identifier |
| `room_id` | Foreign key to `Room.id` | Owning room |
| `proposer_steam_id` | Foreign key to `SteamIdentity.steam_id` | Leader who created the proposal |
| `preset_id` | Catalog preset ID | Selected theme |
| `preset_name` | String snapshot | Display name retained if the catalog later changes |
| `roles_snapshot` | JSON object/array snapshot | Canonical seat, name, and image assignments at proposal creation |
| `status` | `PENDING`, `APPROVED`, `REJECTED`, or `CANCELLED` | Proposal lifecycle state |
| `created_at` | Timestamp with timezone | Proposal creation time |
| `resolved_at` | Nullable timestamp with timezone | Resolution or cancellation time |

At most one proposal per room may be `PENDING`. A database constraint and transactional room-level checks prevent concurrent proposals from both becoming active. Terminal proposals remain available as the latest outcome until a later proposal is created.

## Entity: RoomAvatarVote

Represents one frozen electorate member's current vote.

| Field | Type/constraint | Meaning |
|---|---|---|
| `proposal_id` | Foreign key to `RoomAvatarProposal.id` | Proposal being voted on |
| `steam_id` | Foreign key to `SteamIdentity.steam_id` | Eligible room member, independent of browser session |
| `seat_number` | Integer, 1–5 | Seat captured when the proposal was created |
| `vote` | Nullable `YES` or `NO` | Current vote; null means not yet voted |
| `updated_at` | Timestamp with timezone | Latest vote change |

The composite key `(proposal_id, steam_id)` ensures one vote per account across tabs/devices. The rows are inserted from current room membership when the proposal is created and cannot be expanded after that point. A `NO` vote rejects immediately; all `YES` votes approve.

## Entity: ProfileUpdateOutcome

Reports the external Steam account update result for a participating member without implying a write occurred.

| Field | Type/constraint | Meaning |
|---|---|---|
| `proposal_id` | Foreign key to `RoomAvatarProposal.id` | Approved proposal |
| `steam_id` | Foreign key to `SteamIdentity.steam_id` | Participating member |
| `status` | `UNAVAILABLE` | The account profile could not be changed because no supported authorized write capability exists |
| `message` | Nullable safe, user-facing message | Explanation of unavailable or failed update |
| `updated_at` | Timestamp with timezone | Outcome recording time |

For the planned release, every unanimously approved proposal records `UNAVAILABLE`, because no official authorized Steam profile-write capability was found. The system makes no profile-write request and must not report a success. If Valve later documents a supported write capability, its outcomes require a separately planned contract change.

## State Transitions

```text
PENDING
  ├─ any eligible member votes NO -> REJECTED
  ├─ all eligible members vote YES -> APPROVED
  ├─ leader cancels -> CANCELLED
  └─ room membership changes -> CANCELLED
```

On approval, the service updates only the participating `RoomMember` theme overrides and records each Steam profile outcome as `UNAVAILABLE`. On rejection or cancellation, it leaves existing room theme overrides unchanged. Pending-proposal cancellation and membership changes commit in the same database transaction. A member who joins after approval has no override until a later proposal is approved.

## Validation and Security Invariants

- Authenticate API and WebSocket operations with the existing non-expired Steam app session and verify current room membership.
- Only the current room leader may create or cancel a proposal.
- Only members in the frozen electorate may vote; use the authenticated Steam ID, never a client-supplied voter ID.
- Accept only a catalog `presetId` and canonical catalog role data; reject arbitrary client image paths or names.
- Validate the JSON catalog at startup and constrain all image paths to the local preset asset prefix.
- Apply room display overrides only after unanimous approval. Never change the stored Steam profile snapshot.
- Do not use Steam passwords, browser Steam cookies, undocumented/private endpoints, or claim a Steam profile change.
- Commit proposal, vote, cancellation, and membership state before emitting WebSocket updates.
