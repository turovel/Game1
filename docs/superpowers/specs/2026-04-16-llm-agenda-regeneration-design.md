# LLM Agenda Regeneration Design

## Goal

Replace template-only audiences and events with hybrid LLM-generated cards while keeping the turn structure stable and the balance under engine control.

The approved interaction model is:

- the agenda is generated once per term and stored in save state
- the same term does not re-roll when the player reopens the agenda window
- the next term is rebuilt from updated world state, crises, stats, court mood, and recent history after the previous turn resolves
- events remain mandatory
- audiences and events both use the same hybrid generation path

## Current Constraints

The current code already gives us useful structure:

- `court.py` builds deterministic agenda slots from crisis pressure, season, stats, and term length
- `engine.py` exposes a single `build_agenda(state, time_key)` entry point used by the UI
- `ui.py` keeps the agenda only in memory and refreshes it often
- `GameState` and `HistoryEntry` do not yet store the active agenda snapshot
- `llm.py` already has JSON-safe request helpers, fallback behavior, and a mock backend

This means the safest path is not to let the model invent the whole mechanic from scratch. Instead, the engine should keep ownership of slot count, matter kind, pressure stat, urgency, and effect envelopes, while the model fills in the card text and option wording.

## Recommended Architecture

### 1. Split agenda creation into two stages

Stage A: structural agenda planning in `court.py`

- Build neutral agenda slots for the selected term.
- Each slot keeps non-negotiable mechanics:
  - `kind`
  - `pressure_stat`
  - `urgency`
  - source tags such as `crisis`, `seasonal`, `court`, `regional`
  - a short structured brief for the model
  - a bounded effect profile for each option family

Stage B: narrative card generation in `llm.py`

- The model receives the current state snapshot plus the structural slots.
- For each slot it returns:
  - `title`
  - `summary`
  - exactly 3 options
  - per-option `label`
  - per-option `summary`
- The engine validates the JSON and maps the returned options onto precomputed effect envelopes from Stage A.

The engine remains the source of truth for balance. The model is responsible for vivid presentation, specificity, and situational flavor.

### 2. Persist an agenda snapshot in `GameState`

Add an `agenda_snapshot` field to `GameState` that stores:

- `time_key`
- `start_date_iso`
- `end_date_iso`
- `season_key`
- `season_label`
- serialized audiences
- serialized events
- a lightweight fingerprint of the state used to produce the snapshot

The fingerprint should be based on the term inputs that matter for generation:

- `turn`
- `current_date_iso`
- `time_key`
- `world_state`
- `active_crises`
- key stats
- recent history summary inputs

This snapshot is the canonical agenda for the active term. UI reloads and reopening the agenda window should only read it, not regenerate it.

### 3. Regenerate only when the term changes

Agenda regeneration should happen in these cases:

- a new campaign is created
- a save is loaded and no valid agenda snapshot exists for the active term
- the player changes the time step before the turn is submitted
- the previous turn resolves and the next term begins

Agenda regeneration should not happen in these cases:

- the user reopens the agenda window
- the summary text refreshes
- input widgets sync custom text or selected options

If the player changes the time step selector, the engine should treat that as a different requested term and build a new snapshot for that term only.

## Data Model Changes

### `court.py`

Introduce a structural type for pre-LLM matters named `AgendaMatterBlueprint`. Its shape should include:

- stable `key`
- `kind`
- `pressure_stat`
- `urgency`
- `source`
- `brief`
- three bounded option profiles with deterministic stat deltas

`CourtMatter` stays the post-generation UI model, but it should be serializable from both template fallback data and LLM-enriched data.

### `models.py`

Add serializable dataclasses for:

- `AgendaSnapshot`
- `AgendaSnapshotMatter`

`GameState.to_dict()` and `GameState.from_dict()` should round-trip the active snapshot.

### `HistoryEntry`

Keep storing resolved audiences and events as today. No behavior change is required, but recent history used for prompt context should now include enough matter detail to help the next term feel reactive.

## LLM Contract

### Prompt responsibilities

The prompt should tell the model to:

- write in the game language
- preserve continuity with current crises, court mood, and recent outcomes
- make each card feel concrete, political, and local
- avoid generic fantasy filler
- return compact JSON only
- produce exactly 3 options per matter
- keep options distinct in tone and political method

The prompt should explicitly forbid the model from assigning stat changes or creating extra hidden branches inside the payload.

### Validation responsibilities

The engine must validate:

- exact matter count matches the structural slots
- option count is exactly 3
- missing fields are replaced with fallback text
- overlong text is trimmed
- invalid JSON falls back cleanly

If the model output is invalid, the engine should degrade gracefully:

1. reuse deterministic template wording for the failed matters
2. keep the same keys and effect profiles
3. surface a non-blocking warning only when useful for diagnostics

## Runtime Flow

### Agenda build

1. UI requests agenda through `engine.build_agenda(state, time_key)`.
2. Engine checks for a matching snapshot in `GameState`.
3. If a matching snapshot exists, engine returns it.
4. Otherwise `court.py` builds structural slots.
5. `llm.py` enriches those slots into final cards.
6. Engine validates, stores the snapshot into `GameState`, and returns the agenda to UI.

### Turn resolve

1. Player resolves mandatory events and audiences against the stored snapshot.
2. `resolve_turn_context` converts the selected options into `ResolvedMatter`.
3. `play_turn` resolves the main decree plus context as it does today.
4. `GameState.apply_resolution(...)` advances world state and clears the stale agenda snapshot.
5. The next call to `build_agenda(...)` creates a fresh term agenda from the new consequences.

## Error Handling And Fallbacks

- If DeepSeek fails during agenda enrichment, fall back to the mock backend or template text for agenda cards only.
- A failed card-generation pass must not block the term from being playable.
- Regeneration should never happen midway through a term because of LLM failure.
- Save files without `agenda_snapshot` must still load and simply regenerate once on demand.

## Testing Strategy

Add tests before implementation for:

- `GameState` round-trip with `agenda_snapshot`
- `engine.build_agenda(...)` returns the cached snapshot for the same term
- changing the time step produces a different snapshot
- `apply_resolution(...)` clears or invalidates the old snapshot
- valid LLM card payloads become final `CourtMatter` objects
- invalid LLM payloads fall back to deterministic template text without changing effect envelopes
- recent crises and history are included in the generation payload

Smoke verification after implementation:

- one mock campaign start and two consecutive turns
- one real DeepSeek turn if API is available
- confirm the same term does not change on agenda reopen
- confirm the next term text visibly reacts to previous turn consequences

## Rollout Notes

This change increases LLM usage, so the first implementation should keep scope tight:

- generate agenda cards in a single batch request per term, not one request per matter
- reuse existing JSON request helpers and fallback wiring
- do not yet regenerate mid-term from partial player input
- do not yet introduce branching matter chains inside the same term

That keeps the system reactive between turns without turning the agenda into a moving target.
