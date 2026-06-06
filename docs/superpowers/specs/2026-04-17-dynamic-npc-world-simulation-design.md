# Dynamic NPC World Simulation Design

## Goal

Introduce a dynamic NPC ecosystem that makes the world feel alive outside the player, while keeping runtime and cost under control through a hybrid simulation plus LLM-enhancement model.

The approved interaction model is:

- every NPC is generated dynamically; there is no fixed named cast
- the world can create, move, and retire NPCs without direct player input
- NPCs can participate in events, crises, court pressure, and background world change
- the player gets a dedicated NPC window similar to the advisor window
- each NPC has an availability status shown in UI:
  - `in_capital`
  - `traveling`
  - `abroad`
  - `unavailable`
- direct chat is allowed only while an NPC is physically present in the capital
- if an NPC leaves, they remain the same person with the same memory and relationship state
- if the NPC later returns, chat resumes with continuity intact
- each NPC stores a stable appearance dossier detailed enough to support future portrait generation
- the system uses lightweight simulation for the full population and LLM calls only for active, foreground, or high-drama moments

## Current Constraints

The current code already gives us useful structure:

- `models.py` persists `GameState`, `HistoryEntry`, stats, scenario data, and agenda snapshots
- `court.py` already owns per-term world pressure, audiences, events, and compiled term context
- `engine.py` is the central runtime entry point for campaign start, turn resolution, agenda building, and advisor chat
- `ui.py` already contains large multi-window desktop UI logic, while `ui_windows.py` re-exports window classes
- `llm.py` already has JSON-safe generation helpers, fallback behavior, and mock support
- tests already cover state round-tripping, agenda behavior, and UI module import boundaries

This means the safest design is to integrate NPCs into the existing turn pipeline instead of building a parallel world layer that bypasses `GameState`, `GameEngine`, or `court.py`.

## Recommended Architecture

### 1. Split the NPC system into three layers

#### Data and persistence layer: `npc_models.py`

Add dedicated dataclasses for NPC state instead of continuing to grow `models.py` with unrelated responsibilities.

Recommended types:

- `NpcAppearanceProfile`
- `NpcProfile`
- `NpcState`
- `NpcRelationshipState`
- `NpcMemoryItem`
- `NpcMemoryDigest`
- `NpcConversationEntry`
- `NpcRecord`
- `NpcRegistry`
- `NpcWorldUpdate`

Key rules:

- every NPC gets a stable `npc_id`
- every NPC record is serializable
- the registry stores both known and unknown NPCs
- only known NPCs appear in the player's NPC window

#### World simulation layer: `npc_world.py`

This module advances the entire NPC population between turns without requiring a full LLM pass for each character.

Responsibilities:

- create new NPCs when the world needs them
- advance travel and status changes
- update current goals and pressure
- update relationship state from resolved events
- produce hooks for arrivals, departures, rumors, petitions, incidents, and diplomatic visits
- select which NPCs move from background into active or foreground play

#### LLM interpretation layer: `npc_director.py`

This module is the boundary between factual simulation and LLM-driven character behavior.

Responsibilities:

- generate a new NPC profile when the simulation decides a new actor is needed
- enrich an active NPC with scene-ready voice, intent, and behavioral framing
- produce direct dialogue replies for player conversations
- generate dramatic NPC-centered beats for journal text, event flavor, and world reactions

The key boundary is:

- simulation owns world facts
- LLM owns characterization, dialogue, subtext, and dramatic interpretation

### 2. Extend `GameState` with an NPC registry

`GameState` should gain an `npc_registry` field that round-trips through save files.

The registry should include:

- all current NPC records
- discovered or known NPC ids
- active NPC ids for the current term
- foreground NPC ids currently eligible for direct player interaction
- a lightweight sequence counter or fingerprint to support deterministic updates inside one term

This keeps NPC continuity tied to the campaign save, not to the UI session.

### 3. Use activity tiers to control scope

All NPCs should be assigned one of three activity tiers:

- `background`: simulated, but not directly surfaced to the player
- `active`: currently influencing this term through events, crises, travel, rumors, or politics
- `foreground`: directly visible and interactable, including capital visitors and other available contacts

Only `active` and `foreground` NPCs should regularly trigger LLM work. `background` NPCs stay cheap and systemic.

### 4. Generate a small dynamic world seed at campaign start

A new campaign should not start with a fully empty NPC world.

Instead:

- bootstrap a small background population dynamically from the scenario, realm, surrounding powers, and current crises
- mark only a subset as known to the player at campaign start
- let the rest remain undiscovered until they surface through story, intelligence, diplomacy, or events

This preserves the "no pre-authored cast" requirement while preventing an empty-feeling world.

## Data Model

### `NpcAppearanceProfile`

This is a required part of every NPC and must be stable across saves and future turns.

Suggested fields:

- `age_impression`
- `build`
- `posture`
- `face`
- `eyes`
- `hair`
- `skin`
- `clothing`
- `status_markers`
- `distinctive_features`
- `mannerisms`
- `visual_summary`

Rules:

- generated once when the NPC is born
- only updated when a world event materially changes appearance
- written as canonical descriptive text, not as transient chat prose

This profile is intended to support a future portrait-generation feature without rewriting existing NPC canon.

### `NpcProfile`

Suggested fields:

- `npc_id`
- `full_name`
- `origin_realm`
- `origin_region`
- `role`
- `faction`
- `speech_style`
- `temperament`
- `ambitions`
- `fears`
- `pressure_methods`
- `risk_tolerance`
- `planning_horizon`
- `moral_flexibility`
- `appearance`

These fields should remain stable and serve as the NPC's core identity.

### `NpcState`

Suggested fields:

- `status`
- `current_realm`
- `current_region`
- `current_location_label`
- `travel_target`
- `travel_eta_terms`
- `is_alive`
- `is_known_to_player`
- `is_chat_available`
- `activity_tier`
- `current_goal`
- `current_pressure`
- `last_seen_term`
- `availability_reason`

Status values should use stable code enums such as:

- `in_capital`
- `traveling`
- `abroad`
- `unavailable`

UI can render Russian labels from those code values.

### `NpcRelationshipState`

The system should not reduce relationships to a single number.

Suggested axes:

- `trust`
- `respect`
- `fear`
- `dependency`
- `hostility_hidden`

Also include:

- `stance_to_player`
- `stance_to_court`
- `stance_to_faction`
- sparse links to a few named allies, rivals, or patrons

V1 should avoid a full dense all-to-all NPC graph. Sparse important links are enough.

### `NpcMemoryDigest`

Memory should stay compact and useful.

Suggested contents:

- recent direct conversations with the player
- promises made or broken
- humiliations, favors, debts, threats, rescues
- recent world events that directly affected the NPC
- a short rolling digest of the last major off-screen actions

Conversation storage should preserve enough recent exchanges to make returning NPCs feel continuous, while also supporting pruning or summarization to control save size.

## Runtime Flow

### Campaign start

1. Scenario bootstraps as it does today.
2. NPC world seeding creates an initial dynamic population.
3. Some NPCs start as known, some remain undiscovered.
4. `GameState` stores the resulting registry.

### Term preparation

1. The player selects or keeps the current term length.
2. `npc_world.py` advances background simulation for the term.
3. The simulation outputs an `NpcWorldUpdate` containing:
   - status changes
   - arrivals
   - departures
   - active hooks
   - journal beats
   - event and audience influence cues
4. `court.py` consumes those cues when building or enriching the agenda.
5. The agenda may now include concrete NPC-linked matters instead of anonymous-only pressure.

### Turn resolution

1. The player resolves events, audiences, and the main decree.
2. Turn outcomes affect NPC memory, goals, and relationships.
3. NPC availability and tier assignment are recalculated for the next term.
4. NPC-driven journal beats can appear in the world news or narrative output.

### Direct NPC conversation

1. The player opens the NPC window.
2. Only known NPCs are listed.
3. The selected NPC shows dossier, status, known facts, and interaction history.
4. If the status is `in_capital`, chat input is enabled.
5. Otherwise chat stays disabled and the UI explains why the NPC cannot currently be reached.

## NPC Event Integration

NPCs should not be a disconnected chat directory. They must feed the main world loop.

The system should support NPC involvement in:

- event cards
- audience cards
- diplomatic visits
- intrigue incidents
- trade pressure
- faction requests
- rumors and world news
- arrivals and departures that matter politically

Examples:

- a neighboring envoy arrives and becomes chat-available while in the capital
- the same envoy leaves after a failed negotiation and becomes unavailable
- a merchant prince remains abroad but still shifts treasury pressure
- an unseen conspirator stays background-only until rumors or intelligence expose them

This keeps the world alive without forcing every NPC into direct dialogue.

## LLM Contract

### NPC creation prompt responsibilities

When the simulation decides to create a new NPC, the LLM should return structured data for:

- identity and role
- origin and faction context
- personality and speech style
- goals and leverage
- appearance profile
- a concise canonical visual summary

The prompt must forbid:

- changing established world facts
- introducing impossible travel state
- returning unstructured prose when JSON is required

### Scene and dialogue prompt responsibilities

When the player talks to an NPC or when an NPC becomes dramatically important, the LLM should receive:

- stable profile fields
- current factual status and location
- relationship state
- memory digest
- current goal
- latest relevant world events

The prompt should explicitly state:

- the NPC cannot mention facts they would not know
- the NPC cannot contradict current location or availability
- the NPC should speak consistently with the stored style and motives

### Fallback behavior

If LLM generation fails:

- NPC simulation still advances
- status changes still apply
- the world remains playable
- dialogue can degrade gracefully to a compact fallback response or temporary warning
- no save data should become invalid

## UI Design

Add a dedicated NPC directory window launched from the main game header alongside the advisor and history controls.

Recommended layout:

- left column:
  - known NPC list
  - filters by status
  - sorting by recency, importance, or current availability
- right panel:
  - name, role, origin, faction
  - current status and location
  - relationship summary
  - appearance block
  - known facts block
  - recent interaction history
  - chat panel

Behavior rules:

- an NPC remains visible after departure if already known
- status changes update the list without creating a duplicate entry
- unavailable NPCs remain inspectable even when not chat-available
- the same NPC returns with the same dossier, memory, and thread continuity

Implementation note:

- the main orchestration and button wiring stay in `ui.py`
- the new NPC window should be extracted into its own class and re-exported through `ui_windows.py`, instead of making `ui.py` even larger

## Realism Rules

To preserve believable story development:

- location, travel, status, and survival are system facts
- the LLM does not decide whether an NPC is in the capital
- the LLM does not create impossible appearances or disappearances
- the LLM does not overwrite stored appearance canon
- off-screen NPC actions must come from simulation outputs, not spontaneous dialogue invention

This keeps the world coherent while still allowing rich AI-driven characterization.

## First Implementation Scope

V1 should include:

- serializable NPC models and registry
- dynamic NPC world seeding for new campaigns
- lightweight per-term NPC simulation
- status transitions and travel gating
- dedicated NPC directory window
- direct chat with available NPCs only
- NPC memory and relationship updates
- NPC hooks into agenda/events/world news
- stable appearance dossier in every NPC profile

V1 should not include:

- generated portraits
- image galleries
- a full dense relationship graph between every NPC
- map-accurate route simulation
- a separate economy or combat engine for each NPC

## Testing Strategy

Add tests before implementation for:

- `GameState` round-trip with `npc_registry`
- dynamic campaign bootstrap creates an NPC population without relying on a fixed named roster
- only known NPCs appear in the player-facing directory data
- status transitions correctly gate chat availability
- an NPC can leave, remain saved, and later return as the same identity
- relationship and memory updates persist across save/load
- appearance profiles are present and stable after serialization
- NPC world updates can surface concrete hooks for agenda or journal generation
- fallback behavior keeps the term playable when NPC LLM generation fails

Smoke verification after implementation:

- start one mock campaign and confirm the NPC directory is populated
- advance multiple turns and observe arrivals, departures, and status changes
- chat with an `in_capital` NPC, then confirm chat disables after departure
- reload a save and confirm the same NPC keeps memory, status, and appearance

## Rollout Notes

To keep the feature shippable:

- keep NPC simulation deterministic enough for tests where possible
- use compact summaries instead of full transcripts for long-term storage
- batch or reuse LLM calls for active NPC generation when practical
- prefer sparse, explainable state over opaque emergent chaos

The target outcome is not "every NPC fully simulated by LLM at all times." The target outcome is a believable living world where the player experiences dynamic, unique, persistent NPCs whose presence and absence make narrative sense.
