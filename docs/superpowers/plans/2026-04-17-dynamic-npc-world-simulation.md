# Dynamic NPC World Simulation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a dynamic NPC subsystem that seeds a living world population, simulates off-screen movement and availability, integrates NPCs into agenda pressure and world news, and exposes a dedicated NPC chat window with stable memory and appearance dossiers.

**Architecture:** Add a serializable NPC registry beside the existing `GameState`, keep off-screen world facts in a deterministic simulation module, and use the existing DeepSeek/mock backend only for NPC profile generation and direct dialogue. Wire the new NPC registry into term preparation through `GameEngine.build_agenda(...)`, then surface the active known NPCs through a dedicated `tkinter` window.

**Tech Stack:** Python, dataclasses, `tkinter`, existing DeepSeek/OpenAI-compatible backend in `llm.py`, existing engine/campaign flow, `unittest` tests executed through `pytest`

---

Repo note: this project is not under git, so each task ends with a local verification checkpoint instead of a commit step.

## File Structure

### Create

- `ruler_game/npc_models.py`
  - Serializable NPC dataclasses and helper methods.
- `ruler_game/npc_world.py`
  - Dynamic world seeding, per-term NPC simulation, status transitions, and agenda/news hooks.
- `ruler_game/npc_director.py`
  - Boundary layer between the engine and backend for NPC profile generation and dialogue.
- `ruler_game/ui_npc_window.py`
  - Dedicated NPC directory/chat window class.
- `tests/test_npc_models.py`
  - Save/load and data-shape coverage for the NPC registry.
- `tests/test_npc_world.py`
  - Seeding, movement, status changes, and hook generation coverage.
- `tests/test_npc_engine.py`
  - Engine-level coverage for registry bootstrapping, agenda integration, and NPC chat availability.

### Modify

- `ruler_game/models.py`
  - Add `npc_registry` to `GameState` and round-trip support.
- `ruler_game/engine.py`
  - Seed NPCs on campaign start, simulate NPCs on term build, expose NPC chat APIs.
- `ruler_game/court.py`
  - Accept NPC-generated hook inputs and merge them into the term agenda.
- `ruler_game/llm.py`
  - Extend `StoryBackend`, `DeepSeekStoryBackend`, and `MockStoryBackend` with NPC profile/dialogue methods.
- `ruler_game/prompts.py`
  - Add structured prompt builders for NPC creation and NPC dialogue.
- `ruler_game/agents.py`
  - Proxy new NPC backend calls through `CouncilDirector`.
- `ruler_game/ui.py`
  - Add NPC button, window lifecycle, refresh hooks, and busy-state handling.
- `ruler_game/ui_windows.py`
  - Re-export the new NPC window class.
- `tests/test_ui_modules.py`
  - Guard the new NPC window export boundary.

## Task 1: Add NPC Registry Models And Save-State Round-Trip

**Files:**
- Create: `ruler_game/npc_models.py`
- Create: `tests/test_npc_models.py`
- Modify: `ruler_game/models.py`

- [ ] **Step 1: Write the failing persistence test**

```python
import unittest

from ruler_game.models import GameState, RealmStats
from ruler_game.npc_models import (
    NpcAppearanceProfile,
    NpcMemoryDigest,
    NpcProfile,
    NpcRecord,
    NpcRegistry,
    NpcRelationshipState,
    NpcState,
)
from tests.test_campaign import _make_scenario


class NpcModelRoundTripTests(unittest.TestCase):
    def test_game_state_round_trips_npc_registry(self) -> None:
        registry = NpcRegistry(
            records={
                "npc-envoy-1": NpcRecord(
                    profile=NpcProfile(
                        npc_id="npc-envoy-1",
                        full_name="Lysander of Oris",
                        origin_realm="Oris",
                        origin_region="River March",
                        role="Envoy",
                        faction="Amber Court",
                        speech_style="Measured and ceremonious.",
                        temperament="Patient, cold, observant.",
                        ambitions=["Secure a river pact."],
                        fears=["Open humiliation."],
                        pressure_methods=["Ceremony", "Debt", "Delay"],
                        risk_tolerance="medium",
                        planning_horizon="long",
                        moral_flexibility="high",
                        appearance=NpcAppearanceProfile(
                            age_impression="around forty",
                            build="lean",
                            posture="upright military posture",
                            face="narrow face with severe cheekbones",
                            eyes="grey watchful eyes",
                            hair="dark hair combed straight back",
                            skin="weathered olive skin",
                            clothing="formal ambassadorial coat with river-silk trim",
                            status_markers=["amber signet", "sealed diplomatic sash"],
                            distinctive_features=["thin scar at the jaw"],
                            mannerisms=["taps two fingers before answering"],
                            visual_summary="A severe foreign envoy whose ceremonial precision feels like a threat.",
                        ),
                    ),
                    state=NpcState(
                        status="in_capital",
                        current_realm="Northreach",
                        current_region="Capital",
                        current_location_label="Royal citadel",
                        travel_target="",
                        travel_eta_terms=0,
                        is_alive=True,
                        is_known_to_player=True,
                        is_chat_available=True,
                        activity_tier="foreground",
                        current_goal="Win tariff concessions.",
                        current_pressure="diplomacy",
                        last_seen_turn=3,
                        availability_reason="Available at court.",
                    ),
                    relationship=NpcRelationshipState(
                        trust=1,
                        respect=2,
                        fear=0,
                        dependency=0,
                        hostility_hidden=1,
                        stance_to_player="guarded",
                        stance_to_court="transactional",
                        stance_to_faction="loyal",
                        notable_links=["amber-court", "river-guilds"],
                    ),
                    memory=NpcMemoryDigest(
                        key_events=["The ruler granted him a winter audience."],
                        player_promises=["Review the river tariffs."],
                        recent_offscreen_actions=["Sent coded reports back to Oris."],
                        conversation_log=[],
                    ),
                )
            },
            known_npc_ids=["npc-envoy-1"],
            active_npc_ids=["npc-envoy-1"],
            foreground_npc_ids=["npc-envoy-1"],
            last_simulated_turn=3,
            last_simulated_time_key="month",
        )

        state = GameState(
            scenario=_make_scenario(),
            turn=3,
            stats=RealmStats(),
            world_state="The realm is brittle.",
            active_crises=["Food shortages"],
            current_date_iso="0200-12-01",
            npc_registry=registry,
        )

        restored = GameState.from_dict(state.to_dict())

        self.assertEqual(restored.npc_registry.known_npc_ids, ["npc-envoy-1"])
        self.assertEqual(
            restored.npc_registry.records["npc-envoy-1"].profile.appearance.visual_summary,
            "A severe foreign envoy whose ceremonial precision feels like a threat.",
        )
        self.assertEqual(restored.npc_registry.records["npc-envoy-1"].state.status, "in_capital")
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_models.py::NpcModelRoundTripTests::test_game_state_round_trips_npc_registry -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'ruler_game.npc_models'` or `GameState.__init__() got an unexpected keyword argument 'npc_registry'`.

- [ ] **Step 3: Write the minimal NPC dataclasses and `GameState` support**

```python
# ruler_game/npc_models.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class NpcAppearanceProfile:
    age_impression: str = ""
    build: str = ""
    posture: str = ""
    face: str = ""
    eyes: str = ""
    hair: str = ""
    skin: str = ""
    clothing: str = ""
    status_markers: list[str] = field(default_factory=list)
    distinctive_features: list[str] = field(default_factory=list)
    mannerisms: list[str] = field(default_factory=list)
    visual_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "age_impression": self.age_impression,
            "build": self.build,
            "posture": self.posture,
            "face": self.face,
            "eyes": self.eyes,
            "hair": self.hair,
            "skin": self.skin,
            "clothing": self.clothing,
            "status_markers": list(self.status_markers),
            "distinctive_features": list(self.distinctive_features),
            "mannerisms": list(self.mannerisms),
            "visual_summary": self.visual_summary,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcAppearanceProfile":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            age_impression=str(payload.get("age_impression", "")).strip(),
            build=str(payload.get("build", "")).strip(),
            posture=str(payload.get("posture", "")).strip(),
            face=str(payload.get("face", "")).strip(),
            eyes=str(payload.get("eyes", "")).strip(),
            hair=str(payload.get("hair", "")).strip(),
            skin=str(payload.get("skin", "")).strip(),
            clothing=str(payload.get("clothing", "")).strip(),
            status_markers=[str(item).strip() for item in payload.get("status_markers", []) if str(item).strip()],
            distinctive_features=[str(item).strip() for item in payload.get("distinctive_features", []) if str(item).strip()],
            mannerisms=[str(item).strip() for item in payload.get("mannerisms", []) if str(item).strip()],
            visual_summary=str(payload.get("visual_summary", "")).strip(),
        )


@dataclass(slots=True)
class NpcProfile:
    npc_id: str
    full_name: str
    origin_realm: str
    origin_region: str
    role: str
    faction: str
    speech_style: str
    temperament: str
    ambitions: list[str] = field(default_factory=list)
    fears: list[str] = field(default_factory=list)
    pressure_methods: list[str] = field(default_factory=list)
    risk_tolerance: str = ""
    planning_horizon: str = ""
    moral_flexibility: str = ""
    appearance: NpcAppearanceProfile = field(default_factory=NpcAppearanceProfile)


@dataclass(slots=True)
class NpcState:
    status: str = "unavailable"
    current_realm: str = ""
    current_region: str = ""
    current_location_label: str = ""
    travel_target: str = ""
    travel_eta_terms: int = 0
    is_alive: bool = True
    is_known_to_player: bool = False
    is_chat_available: bool = False
    activity_tier: str = "background"
    current_goal: str = ""
    current_pressure: str = ""
    last_seen_turn: int = 0
    availability_reason: str = ""


@dataclass(slots=True)
class NpcRelationshipState:
    trust: int = 0
    respect: int = 0
    fear: int = 0
    dependency: int = 0
    hostility_hidden: int = 0
    stance_to_player: str = "neutral"
    stance_to_court: str = "neutral"
    stance_to_faction: str = "neutral"
    notable_links: list[str] = field(default_factory=list)


@dataclass(slots=True)
class NpcMemoryDigest:
    key_events: list[str] = field(default_factory=list)
    player_promises: list[str] = field(default_factory=list)
    recent_offscreen_actions: list[str] = field(default_factory=list)
    conversation_log: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_events": list(self.key_events),
            "player_promises": list(self.player_promises),
            "recent_offscreen_actions": list(self.recent_offscreen_actions),
            "conversation_log": list(self.conversation_log),
        }


@dataclass(slots=True)
class NpcRecord:
    profile: NpcProfile
    state: NpcState = field(default_factory=NpcState)
    relationship: NpcRelationshipState = field(default_factory=NpcRelationshipState)
    memory: NpcMemoryDigest = field(default_factory=NpcMemoryDigest)


@dataclass(slots=True)
class NpcRegistry:
    records: dict[str, NpcRecord] = field(default_factory=dict)
    known_npc_ids: list[str] = field(default_factory=list)
    active_npc_ids: list[str] = field(default_factory=list)
    foreground_npc_ids: list[str] = field(default_factory=list)
    last_simulated_turn: int = 0
    last_simulated_time_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "records": {npc_id: record.profile.to_dict() for npc_id, record in self.records.items()},
            "known_npc_ids": list(self.known_npc_ids),
            "active_npc_ids": list(self.active_npc_ids),
            "foreground_npc_ids": list(self.foreground_npc_ids),
            "last_simulated_turn": self.last_simulated_turn,
            "last_simulated_time_key": self.last_simulated_time_key,
        }
```

```python
# ruler_game/models.py
from ruler_game.npc_models import NpcRegistry

@dataclass(slots=True)
class GameState:
    scenario: Scenario
    turn: int
    stats: RealmStats
    world_state: str
    active_crises: list[str] = field(default_factory=list)
    court_mood: str = ""
    last_scene: str = ""
    current_date_iso: str = INITIAL_GAME_DATE.isoformat()
    history: list[HistoryEntry] = field(default_factory=list)
    agenda_snapshot: AgendaSnapshot | None = None
    npc_registry: NpcRegistry = field(default_factory=NpcRegistry)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario.to_dict(),
            "turn": self.turn,
            "stats": self.stats.to_dict(),
            "world_state": self.world_state,
            "active_crises": list(self.active_crises),
            "court_mood": self.court_mood,
            "last_scene": self.last_scene,
            "current_date_iso": self.current_date_iso,
            "history": [entry.to_dict() for entry in self.history],
            "agenda_snapshot": self.agenda_snapshot.to_dict() if self.agenda_snapshot is not None else None,
            "npc_registry": self.npc_registry.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "GameState":
        return cls(
            scenario=Scenario.from_dict(raw.get("scenario", {})),
            turn=max(1, int(raw.get("turn", 1))),
            stats=RealmStats.from_dict(raw.get("stats", {})),
            world_state=str(raw.get("world_state", "")).strip(),
            active_crises=as_clean_text_list(raw.get("active_crises")),
            court_mood=str(raw.get("court_mood", "")).strip(),
            last_scene=str(raw.get("last_scene", "")).strip(),
            current_date_iso=str(raw.get("current_date_iso", INITIAL_GAME_DATE.isoformat())).strip() or INITIAL_GAME_DATE.isoformat(),
            history=[HistoryEntry.from_dict(item) for item in raw.get("history", []) if isinstance(item, dict)],
            agenda_snapshot=AgendaSnapshot.from_dict(raw.get("agenda_snapshot")) if isinstance(raw.get("agenda_snapshot"), dict) else None,
            npc_registry=NpcRegistry.from_dict(raw.get("npc_registry")),
        )
```

- [ ] **Step 4: Run the focused NPC model tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_models.py -q
```

Expected: PASS with `1 passed`.

- [ ] **Step 5: Local checkpoint**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_campaign.py::CampaignStateTests::test_game_state_round_trips_agenda_snapshot -q
```

Expected: PASS, confirming the new `GameState` field did not break existing snapshot persistence.

## Task 2: Seed A Dynamic NPC Population On Campaign Start

**Files:**
- Create: `ruler_game/npc_world.py`
- Create: `tests/test_npc_world.py`
- Modify: `ruler_game/engine.py`

- [ ] **Step 1: Write the failing seeding tests**

```python
import unittest

from ruler_game.config import Settings
from ruler_game.engine import GameEngine


class NpcWorldSeedTests(unittest.TestCase):
    def test_new_game_bootstraps_dynamic_npcs(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))

        bundle = engine.create_new_game("Aurelia", "Northreach", "The throne is unstable.")

        registry = bundle.state.npc_registry
        self.assertGreaterEqual(len(registry.records), 4)
        self.assertGreaterEqual(len(registry.known_npc_ids), 2)
        self.assertLess(len(registry.known_npc_ids), len(registry.records))
        self.assertEqual(len({record.profile.full_name for record in registry.records.values()}), len(registry.records))

    def test_seeded_npcs_include_stable_appearance_dossiers(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))

        bundle = engine.create_new_game("Aurelia", "Northreach", "The throne is unstable.")

        for record in bundle.state.npc_registry.records.values():
            self.assertTrue(record.profile.appearance.visual_summary)
            self.assertTrue(record.profile.appearance.clothing)
```

- [ ] **Step 2: Run the seed tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py::NpcWorldSeedTests -q
```

Expected: FAIL because the registry is still empty after `create_new_game(...)`.

- [ ] **Step 3: Add deterministic seed generation in `npc_world.py` and call it from `create_new_game(...)`**

```python
# ruler_game/npc_world.py
from __future__ import annotations

import hashlib
import random

from ruler_game.models import RealmStats, Scenario
from ruler_game.npc_models import (
    NpcAppearanceProfile,
    NpcMemoryDigest,
    NpcProfile,
    NpcRecord,
    NpcRegistry,
    NpcRelationshipState,
    NpcState,
)


def seed_initial_npc_registry(scenario: Scenario, stats: RealmStats) -> NpcRegistry:
    seed_text = f"{scenario.title}|{scenario.realm_name}|{scenario.ruler_name}|{scenario.premise}"
    seed = int(hashlib.sha256(seed_text.encode('utf-8')).hexdigest()[:12], 16)
    rng = random.Random(seed)
    del stats

    foreign_realms = ["Oris", "Velas", "Ilyr", scenario.realm_name]
    regions = ["Capital", "River March", "Ash Frontier", "Southern Port", "Monastery Vale"]
    factions = ["Amber Court", "River Guilds", "Border League", "Cathedral Chapter", "Silent Ledger"]
    speech_styles = ["Measured and ceremonious.", "Soft-spoken and dangerous.", "Brisk and practical.", "Warm, precise, and too observant."]
    temperaments = ["Patient, cold, observant.", "Restless, charming, opportunistic.", "Severe and disciplined.", "Calm until crossed."]
    ambitions = ["Secure a river pact.", "Expand guild influence.", "Win a provincial command.", "Bind the throne to a favor."]
    fears = ["Open humiliation.", "Loss of patronage.", "Being stranded abroad.", "Becoming politically useless."]
    pressure_methods = ["Ceremony", "Debt", "Delay", "Rumor", "Favor trading"]
    ages = ["around thirty", "around forty", "past fifty", "young but battle-worn"]
    builds = ["lean", "broad-shouldered", "thin and severe", "compact and restless"]
    postures = ["upright military posture", "careful court poise", "merchant's guarded ease", "prayer-still composure"]
    faces = ["narrow face with severe cheekbones", "round face with calculating eyes", "sharp jaw and tired smile", "lined face that never fully softens"]
    eyes = ["grey watchful eyes", "dark hooded eyes", "pale steady eyes", "amber eyes that linger too long"]
    hairs = ["dark hair combed straight back", "silver hair under a traveling hood", "close-cropped black hair", "copper hair braided with thread"]
    skins = ["weathered olive skin", "pale court-kept skin", "sun-marked skin from the roads", "freckled skin roughened by wind"]
    clothings = {
        "Envoy": "formal ambassadorial coat with river-silk trim",
        "Merchant Prince": "layered trade robes cut for travel and display",
        "Courtier": "tailored court silks with understated house colors",
        "Border Captain": "service cloak over scarred field armor",
        "Abbess": "dark ceremonial robes edged with old gold thread",
    }
    status_markers = {
        "Envoy": "sealed diplomatic sash",
        "Merchant Prince": "ledger rings and stamped trade seals",
        "Courtier": "house signet and perfumed gloves",
        "Border Captain": "campaign clasp and frontier medals",
        "Abbess": "ivory prayer tokens and abbey seal",
    }
    features = ["thin scar at the jaw", "burn mark hidden near one temple", "missing fingertip on the left hand", "habit of never blinking first"]
    mannerisms = ["taps two fingers before answering", "tilts the chin before disagreeing", "smooths a sleeve when buying time", "smiles without showing warmth"]
    visual_summaries = {
        "Envoy": "A severe foreign envoy whose ceremonial precision feels like a threat.",
        "Merchant Prince": "A rich traveler who dresses like a treaty and watches like a spy.",
        "Courtier": "A polished court insider who looks harmless only from a distance.",
        "Border Captain": "A scarred officer who carries the frontier into every room.",
        "Abbess": "A composed spiritual authority whose stillness feels heavier than armor.",
    }
    goals = {
        "Envoy": "Win tariff concessions.",
        "Merchant Prince": "Open a profitable corridor.",
        "Courtier": "Climb closer to the throne.",
        "Border Captain": "Secure men and grain for the marches.",
        "Abbess": "Shape the court's moral language without open war.",
    }
    pressure_channels = ["diplomacy", "treasury", "intrigue", "people", "legitimacy"]

    roles = [
        ("Envoy", "abroad", False),
        ("Merchant Prince", "abroad", False),
        ("Courtier", "in_capital", True),
        ("Border Captain", "traveling", False),
        ("Abbess", "in_capital", True),
    ]
    records: dict[str, NpcRecord] = {}
    known_ids: list[str] = []

    for index, (role, status, known) in enumerate(roles, start=1):
        npc_id = f"npc-{index}"
        full_name = f"{rng.choice(['Lysander', 'Mira', 'Seren', 'Corvin', 'Iria', 'Talos'])} {rng.choice(['Vane', 'Oris', 'Damar', 'Sel', 'Kareth', 'Ilyr'])}"
        record = NpcRecord(
            profile=NpcProfile(
                npc_id=npc_id,
                full_name=full_name,
                origin_realm=rng.choice(foreign_realms),
                origin_region=rng.choice(regions),
                role=role,
                faction=rng.choice(factions),
                speech_style=rng.choice(speech_styles),
                temperament=rng.choice(temperaments),
                ambitions=[rng.choice(ambitions)],
                fears=[rng.choice(fears)],
                pressure_methods=[rng.choice(pressure_methods)],
                risk_tolerance=rng.choice(["low", "medium", "high"]),
                planning_horizon=rng.choice(["short", "medium", "long"]),
                moral_flexibility=rng.choice(["low", "medium", "high"]),
                appearance=NpcAppearanceProfile(
                    age_impression=rng.choice(ages),
                    build=rng.choice(builds),
                    posture=rng.choice(postures),
                    face=rng.choice(faces),
                    eyes=rng.choice(eyes),
                    hair=rng.choice(hairs),
                    skin=rng.choice(skins),
                    clothing=clothings[role],
                    status_markers=[status_markers[role]],
                    distinctive_features=[rng.choice(features)],
                    mannerisms=[rng.choice(mannerisms)],
                    visual_summary=visual_summaries[role],
                ),
            ),
            state=NpcState(
                status=status,
                current_realm=scenario.realm_name if status == "in_capital" else rng.choice(foreign_realms),
                current_region="Capital" if status == "in_capital" else rng.choice(regions),
                current_location_label="Royal citadel" if status == "in_capital" else "On the road",
                travel_target=scenario.realm_name if status == "traveling" else "",
                travel_eta_terms=1 if status == "traveling" else 0,
                is_alive=True,
                is_known_to_player=known,
                is_chat_available=status == "in_capital" and known,
                activity_tier="foreground" if status == "in_capital" and known else "background",
                current_goal=goals[role],
                current_pressure=rng.choice(pressure_channels),
                last_seen_turn=1 if known else 0,
                availability_reason="Available at court." if status == "in_capital" else "Not present in the capital.",
            ),
            relationship=NpcRelationshipState(),
            memory=NpcMemoryDigest(),
        )
        records[npc_id] = record
        if known:
            known_ids.append(npc_id)

    return NpcRegistry(
        records=records,
        known_npc_ids=known_ids,
        active_npc_ids=list(known_ids),
        foreground_npc_ids(list(known_ids)),
        last_simulated_turn=0,
        last_simulated_time_key="",
    )
```

```python
# ruler_game/engine.py
from ruler_game.npc_world import seed_initial_npc_registry

def create_new_game(self, ruler: str, realm: str, premise: str) -> CampaignStartBundle:
    try:
        scenario, stats = self.director.bootstrap_world(ruler, realm, premise)
        used_fallback = False
        warning = None
    except DeepSeekRequestError:
        scenario, stats = self.fallback_director.bootstrap_world(ruler, realm, premise)
        used_fallback = True
        warning = (
            "DeepSeek did not return a valid world bootstrap in time. "
            "The campaign was created through the local mock path."
        )

    state = build_new_state(scenario, stats)
    state.npc_registry = seed_initial_npc_registry(scenario, stats)
    return CampaignStartBundle(state=state, used_fallback=used_fallback, warning=warning)
```

- [ ] **Step 4: Run the seed tests and fix the constructor typo immediately**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py::NpcWorldSeedTests -q
```

Expected: FAIL once with a constructor error because `foreground_npc_ids(list(known_ids))` is missing `=`.

Then apply the minimal fix:

```python
return NpcRegistry(
    records=records,
    known_npc_ids=known_ids,
    active_npc_ids=list(known_ids),
    foreground_npc_ids=list(known_ids),
    last_simulated_turn=0,
    last_simulated_time_key="",
)
```

- [ ] **Step 5: Re-run the seed tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py::NpcWorldSeedTests -q
```

Expected: PASS with `2 passed`.

## Task 3: Add NPC LLM Prompts, Backend Methods, And NPC Director

**Files:**
- Create: `ruler_game/npc_director.py`
- Modify: `ruler_game/prompts.py`
- Modify: `ruler_game/llm.py`
- Modify: `ruler_game/agents.py`
- Modify: `tests/test_llm_agenda.py`

- [ ] **Step 1: Write the failing backend contract tests**

```python
class NpcLlmContractTests(unittest.TestCase):
    def test_mock_backend_generates_structured_npc_profile(self) -> None:
        from ruler_game.llm import MockStoryBackend

        backend = MockStoryBackend(seed=5)
        payload = backend.generate_npc_profile(
            realm_name="Northreach",
            world_state="The frontier is brittle.",
            role_hint="Envoy",
        )

        self.assertTrue(payload["full_name"])
        self.assertTrue(payload["appearance"]["visual_summary"])
        self.assertEqual(payload["role"], "Envoy")

    def test_mock_backend_generates_npc_dialogue_text(self) -> None:
        from ruler_game.campaign import build_new_state
        from ruler_game.llm import MockStoryBackend
        from ruler_game.models import RealmStats
        from tests.test_campaign import _make_scenario

        backend = MockStoryBackend(seed=5)
        state = build_new_state(_make_scenario(), RealmStats())
        reply = backend.npc_dialogue(
            state=state,
            npc_summary={
                "full_name": "Lysander of Oris",
                "role": "Envoy",
                "speech_style": "Measured and ceremonious.",
                "status": "in_capital",
                "goal": "Win tariff concessions.",
            },
            user_message="What do you really want from this visit?",
        )

        self.assertIn("Lysander", reply)
        self.assertTrue(len(reply) > 20)
```

- [ ] **Step 2: Run the backend contract tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_llm_agenda.py::NpcLlmContractTests -q
```

Expected: FAIL because `MockStoryBackend` has no NPC methods yet.

- [ ] **Step 3: Add prompt builders and backend protocol methods**

```python
# ruler_game/prompts.py
def npc_creation_system_prompt(language: str) -> str:
    return f"""
You generate a unique political NPC for a first-person ruler RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Required fields:
- full_name
- origin_realm
- origin_region
- role
- faction
- speech_style
- temperament
- ambitions
- fears
- pressure_methods
- risk_tolerance
- planning_horizon
- moral_flexibility
- appearance

The appearance object must include:
- age_impression
- build
- posture
- face
- eyes
- hair
- skin
- clothing
- status_markers
- distinctive_features
- mannerisms
- visual_summary
""".strip()


def npc_creation_user_prompt(realm_name: str, world_state: str, role_hint: str) -> str:
    return _pretty_json(
        {
            "realm_name": realm_name,
            "world_state": world_state,
            "role_hint": role_hint,
        }
    )


def npc_dialogue_system_prompt(language: str, npc_snapshot: dict, state: GameState) -> str:
    return f"""
You are {npc_snapshot["full_name"]}, a living NPC in a political ruler RPG.
Write everything in language code: {language}.

NPC snapshot:
{_pretty_json(npc_snapshot)}

World snapshot:
{_pretty_json(state_snapshot(state, history_limit=2))}

Rules:
- Speak only from what this NPC would know.
- Keep the established speech style and motives.
- Do not contradict the NPC status or location.
""".strip()
```

```python
# ruler_game/llm.py
class StoryBackend(Protocol):
    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        pass

    def npc_dialogue(self, state: GameState, npc_summary: dict, user_message: str) -> str:
        pass

    def stream_npc_dialogue(self, state: GameState, npc_summary: dict, user_message: str, on_delta: Callable[[str], None]) -> str:
        pass
```

- [ ] **Step 4: Implement the minimal mock and DeepSeek behavior plus the director wrapper**

```python
# ruler_game/llm.py
class DeepSeekStoryBackend:
    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        return self._json_request(
            model=self.settings.council_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=npc_creation_system_prompt(self.settings.language),
            user_prompt=npc_creation_user_prompt(realm_name, world_state, role_hint),
            max_tokens=1400,
        )

    def npc_dialogue(self, state: GameState, npc_summary: dict, user_message: str) -> str:
        messages = [
            {"role": "system", "content": npc_dialogue_system_prompt(self.settings.language, npc_summary, state)},
            {"role": "user", "content": user_message.strip()},
        ]
        return self._text_request(
            model=self.settings.council_model,
            fallback_model=self.settings.primary_model,
            messages=messages,
            max_tokens=800,
        )
```

```python
# ruler_game/npc_director.py
from __future__ import annotations

from ruler_game.agents import CouncilDirector
from ruler_game.llm import DeepSeekRequestError


class NpcDirector:
    def __init__(self, primary: CouncilDirector, fallback: CouncilDirector):
        self.primary = primary
        self.fallback = fallback

    def generate_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        try:
            return self.primary.generate_npc_profile(realm_name, world_state, role_hint)
        except DeepSeekRequestError:
            return self.fallback.generate_npc_profile(realm_name, world_state, role_hint)
```

```python
# ruler_game/agents.py
class CouncilDirector:
    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        return self.backend.generate_npc_profile(realm_name, world_state, role_hint)
```

- [ ] **Step 5: Re-run the backend contract tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_llm_agenda.py::NpcLlmContractTests -q
```

Expected: PASS with `2 passed`.

## Task 4: Implement Per-Term NPC Simulation And Agenda Hooks

**Files:**
- Modify: `ruler_game/npc_models.py`
- Modify: `ruler_game/npc_world.py`
- Modify: `tests/test_npc_world.py`

- [ ] **Step 1: Write the failing world-simulation tests**

```python
class NpcWorldAdvanceTests(unittest.TestCase):
    def _make_state_with_registry(self, status: str, known: bool, role: str = "Envoy", travel_eta_terms: int = 0, travel_target: str = ""):
        from ruler_game.campaign import build_new_state
        from ruler_game.models import RealmStats
        from ruler_game.npc_models import (
            NpcAppearanceProfile,
            NpcMemoryDigest,
            NpcProfile,
            NpcRecord,
            NpcRegistry,
            NpcRelationshipState,
            NpcState,
        )
        from tests.test_campaign import _make_scenario

        state = build_new_state(_make_scenario(), RealmStats())
        state.npc_registry = NpcRegistry(
            records={
                "npc-1": NpcRecord(
                    profile=NpcProfile(
                        npc_id="npc-1",
                        full_name="Lysander of Oris",
                        origin_realm="Oris",
                        origin_region="River March",
                        role=role,
                        faction="Amber Court",
                        speech_style="Measured and ceremonious.",
                        temperament="Patient, cold, observant.",
                        appearance=NpcAppearanceProfile(
                            clothing="formal ambassadorial coat with river-silk trim",
                            visual_summary="A severe foreign envoy whose ceremonial precision feels like a threat.",
                        ),
                    ),
                    state=NpcState(
                        status=status,
                        current_realm="Oris" if status != "in_capital" else state.scenario.realm_name,
                        current_region="Capital" if status == "in_capital" else "River March",
                        current_location_label="Royal citadel" if status == "in_capital" else "On the road",
                        travel_target=travel_target,
                        travel_eta_terms=travel_eta_terms,
                        is_alive=True,
                        is_known_to_player=known,
                        is_chat_available=status == "in_capital" and known,
                        activity_tier="foreground" if status == "in_capital" and known else "active",
                        current_goal="Win tariff concessions.",
                        current_pressure="diplomacy",
                        availability_reason="Available at court." if status == "in_capital" else "Not present in the capital.",
                    ),
                    relationship=NpcRelationshipState(),
                    memory=NpcMemoryDigest(),
                )
            },
            known_npc_ids=["npc-1"] if known else [],
        )
        return state

    def test_traveling_npc_arrives_in_capital_when_eta_expires(self) -> None:
        from ruler_game.npc_world import advance_npc_world_for_term

        state = self._make_state_with_registry(
            status="traveling",
            travel_eta_terms=1,
            travel_target="Northreach",
            known=True,
        )

        update = advance_npc_world_for_term(state, "month")
        record = state.npc_registry.records["npc-1"]

        self.assertEqual(record.state.status, "in_capital")
        self.assertTrue(record.state.is_chat_available)
        self.assertIn("npc-1", update.arrivals)

    def test_known_departed_npc_stays_visible_but_unavailable(self) -> None:
        from ruler_game.npc_world import apply_departure

        state = self._make_state_with_registry(status="in_capital", known=True)
        apply_departure(state.npc_registry.records["npc-1"], destination="Oris")

        record = state.npc_registry.records["npc-1"]
        self.assertEqual(record.state.status, "abroad")
        self.assertTrue(record.state.is_known_to_player)
        self.assertFalse(record.state.is_chat_available)

    def test_active_foreign_envoy_creates_an_agenda_hook(self) -> None:
        from ruler_game.npc_world import advance_npc_world_for_term

        state = self._make_state_with_registry(status="in_capital", role="Envoy", known=True)
        update = advance_npc_world_for_term(state, "month")

        self.assertTrue(update.agenda_hooks)
        self.assertIn("npc-1", [hook["npc_id"] for hook in update.agenda_hooks])
```

- [ ] **Step 2: Run the world-simulation tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py::NpcWorldAdvanceTests -q
```

Expected: FAIL because `advance_npc_world_for_term(...)`, `apply_departure(...)`, and `agenda_hooks` do not exist yet.

- [ ] **Step 3: Add `NpcWorldUpdate`, status helpers, and deterministic term advancement**

```python
# ruler_game/npc_models.py
@dataclass(slots=True)
class NpcWorldUpdate:
    arrivals: list[str] = field(default_factory=list)
    departures: list[str] = field(default_factory=list)
    agenda_hooks: list[dict[str, str]] = field(default_factory=list)
    world_news: list[str] = field(default_factory=list)


# ruler_game/npc_world.py
def apply_departure(record: NpcRecord, destination: str) -> None:
    record.state.status = "abroad"
    record.state.current_realm = destination
    record.state.current_region = "Foreign court"
    record.state.current_location_label = destination
    record.state.travel_target = ""
    record.state.travel_eta_terms = 0
    record.state.is_chat_available = False
    record.state.activity_tier = "active"
    record.state.availability_reason = f"{record.profile.full_name} is outside the capital."


def advance_npc_world_for_term(state: GameState, time_key: str) -> NpcWorldUpdate:
    update = NpcWorldUpdate()
    for npc_id, record in state.npc_registry.records.items():
        if not record.state.is_alive:
            continue
        if record.state.status == "traveling":
            record.state.travel_eta_terms = max(0, record.state.travel_eta_terms - 1)
            if record.state.travel_eta_terms == 0 and record.state.travel_target == state.scenario.realm_name:
                record.state.status = "in_capital"
                record.state.current_realm = state.scenario.realm_name
                record.state.current_region = "Capital"
                record.state.current_location_label = "Royal citadel"
                record.state.is_chat_available = record.state.is_known_to_player
                record.state.activity_tier = "foreground" if record.state.is_known_to_player else "active"
                record.state.availability_reason = "Available at court."
                update.arrivals.append(npc_id)
                update.world_news.append(f"{record.profile.full_name} arrived in the capital.")
        if record.profile.role == "Envoy" and record.state.status == "in_capital":
            update.agenda_hooks.append(
                {
                    "npc_id": npc_id,
                    "kind": "audience",
                    "title": f"Audience with {record.profile.full_name}",
                    "summary": f"{record.profile.full_name} presses {record.state.current_goal.lower()}",
                }
            )
        latest = state.history[-1] if state.history else None
        if latest and record.state.is_known_to_player and record.profile.role == "Envoy":
            if any(word in latest.decree.casefold() for word in ("мир", "союз", "договор", "trade", "peace", "treaty")):
                record.relationship.trust = min(3, record.relationship.trust + 1)
                record.relationship.respect = min(3, record.relationship.respect + 1)
            if any(word in latest.decree.casefold() for word in ("казнь", "арест", "ban", "purge", "execution")):
                record.relationship.fear = min(3, record.relationship.fear + 1)
                record.relationship.hostility_hidden = min(3, record.relationship.hostility_hidden + 1)
    state.npc_registry.active_npc_ids = [npc_id for npc_id, record in state.npc_registry.records.items() if record.state.activity_tier in {"active", "foreground"}]
    state.npc_registry.foreground_npc_ids = [npc_id for npc_id, record in state.npc_registry.records.items() if record.state.activity_tier == "foreground"]
    state.npc_registry.last_simulated_turn = state.turn
    state.npc_registry.last_simulated_time_key = time_key
    return update
```

- [ ] **Step 4: Run the world-simulation tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py::NpcWorldAdvanceTests -q
```

Expected: PASS with `3 passed`.

- [ ] **Step 5: Local checkpoint**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_world.py -q
```

Expected: PASS for the full NPC world test file before engine integration.

## Task 5: Integrate NPC Simulation Into Agenda Build And Engine APIs

**Files:**
- Modify: `ruler_game/court.py`
- Modify: `ruler_game/engine.py`
- Modify: `ruler_game/prompts.py`
- Create: `tests/test_npc_engine.py`

- [ ] **Step 1: Write the failing engine integration tests**

```python
import unittest

from ruler_game.config import Settings
from ruler_game.engine import GameEngine
from ruler_game.npc_models import (
    NpcAppearanceProfile,
    NpcMemoryDigest,
    NpcProfile,
    NpcRecord,
    NpcRegistry,
    NpcRelationshipState,
    NpcState,
)
from ruler_game.models import RealmStats
from tests.test_campaign import _make_scenario


class NpcEngineIntegrationTests(unittest.TestCase):
    def seeded_registry_with_traveling_envoy(self):
        return NpcRegistry(
            records={
                "npc-1": NpcRecord(
                    profile=NpcProfile(
                        npc_id="npc-1",
                        full_name="Lysander of Oris",
                        origin_realm="Oris",
                        origin_region="River March",
                        role="Envoy",
                        faction="Amber Court",
                        speech_style="Measured and ceremonious.",
                        temperament="Patient, cold, observant.",
                        appearance=NpcAppearanceProfile(
                            clothing="formal ambassadorial coat with river-silk trim",
                            visual_summary="A severe foreign envoy whose ceremonial precision feels like a threat.",
                        ),
                    ),
                    state=NpcState(
                        status="traveling",
                        current_realm="Oris",
                        current_region="River March",
                        current_location_label="On the road",
                        travel_target="Northreach",
                        travel_eta_terms=1,
                        is_alive=True,
                        is_known_to_player=True,
                        is_chat_available=False,
                        activity_tier="active",
                        current_goal="Win tariff concessions.",
                        current_pressure="diplomacy",
                        availability_reason="Traveling to court.",
                    ),
                    relationship=NpcRelationshipState(),
                    memory=NpcMemoryDigest(),
                )
            },
            known_npc_ids=["npc-1"],
        )

    def seeded_registry_with_capital_envoy(self):
        registry = self.seeded_registry_with_traveling_envoy()
        record = registry.records["npc-1"]
        record.state.status = "in_capital"
        record.state.current_realm = "Northreach"
        record.state.current_region = "Capital"
        record.state.current_location_label = "Royal citadel"
        record.state.travel_eta_terms = 0
        record.state.is_chat_available = True
        record.state.activity_tier = "foreground"
        return registry

    def test_build_agenda_advances_npc_world_once_for_new_term(self) -> None:
        from ruler_game.campaign import build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())
        state.npc_registry = self.seeded_registry_with_traveling_envoy()

        engine.build_agenda(state, "month")

        self.assertEqual(state.npc_registry.last_simulated_turn, state.turn)
        self.assertEqual(state.npc_registry.last_simulated_time_key, "month")
        self.assertEqual(state.npc_registry.records["npc-1"].state.status, "in_capital")

    def test_build_agenda_surfaces_npc_hook_text(self) -> None:
        from ruler_game.campaign import build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())
        state.npc_registry = self.seeded_registry_with_capital_envoy()

        agenda = engine.build_agenda(state, "month")
        rendered = "\n".join([item.title for item in agenda.audiences + agenda.events] + [item.summary for item in agenda.audiences + agenda.events])

        self.assertIn("Audience with", rendered)
        self.assertIn("npc-1", state.npc_registry.active_npc_ids)
```

- [ ] **Step 2: Run the engine integration tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_engine.py::NpcEngineIntegrationTests -q
```

Expected: FAIL because `build_agenda(...)` does not yet call the NPC simulation or merge NPC hooks into agenda cards.

- [ ] **Step 3: Inject NPC world advancement into `GameEngine.build_agenda(...)` and merge hook matter cards in `court.py`**

```python
# ruler_game/engine.py
from ruler_game.npc_world import advance_npc_world_for_term

def build_agenda(self, state: GameState, time_key: str) -> TurnAgenda:
    cached = state.agenda_snapshot
    if cached is not None and cached.time_key == time_key:
        return self._agenda_from_snapshot(cached)

    npc_update = advance_npc_world_for_term(state, time_key)
    if npc_update.world_news:
        state.world_state = _merge_sentence(state.world_state, " ".join(npc_update.world_news[:1]))
    agenda = build_turn_agenda(state, time_key, npc_hooks=npc_update.agenda_hooks)
    agenda = self._enrich_agenda(state, agenda)
    state.agenda_snapshot = self._snapshot_from_agenda(agenda)
    return agenda
```

```python
# ruler_game/court.py
def build_turn_agenda(state: GameState, time_key: str, npc_hooks: list[dict[str, str]] | None = None) -> TurnAgenda:
    agenda = TurnAgenda(
        time_step=time_step,
        start_date_iso=start_date.isoformat(),
        end_date_iso=end_date.isoformat(),
        season_key=season_key,
        season_label=season_label,
        audiences=audiences,
        events=events,
    )
    return _inject_npc_hooks(agenda, npc_hooks or [])


def _inject_npc_hooks(agenda: TurnAgenda, npc_hooks: list[dict[str, str]]) -> TurnAgenda:
    if not npc_hooks:
        return agenda
    injected = list(agenda.audiences)
    for hook in npc_hooks[:1]:
        injected.insert(
            0,
            CourtMatter(
                key=f"npc-{hook['npc_id']}",
                kind=hook["kind"],
                title=hook["title"],
                source=hook["npc_id"],
                summary=hook["summary"],
                pressure_stat="diplomacy",
                urgency=4,
                options=[
                    _option("receive", "Grant audience", "Receive the visitor with formal honors.", {"diplomacy": 1, "legitimacy": 1}),
                    _option("delay", "Make them wait", "Keep the petitioner in ceremonial limbo.", {"intrigue": 1, "diplomacy": -1}),
                    _option("snub", "Refuse the audience", "Turn status into a diplomatic slight.", {"legitimacy": -1, "diplomacy": -2}),
                ],
            )
        )
    return TurnAgenda(
        time_step=agenda.time_step,
        start_date_iso=agenda.start_date_iso,
        end_date_iso=agenda.end_date_iso,
        season_key=agenda.season_key,
        season_label=agenda.season_label,
        audiences=injected[: agenda.time_step.audience_count],
        events=agenda.events,
    )
```

- [ ] **Step 4: Add the NPC-aware engine APIs and prompt snapshot context**

```python
# ruler_game/engine.py
@dataclass(slots=True)
class NpcChatBundle:
    npc_id: str
    reply: str
    used_fallback: bool
    warning: str | None = None


def chat_with_npc(self, state: GameState, npc_id: str, user_message: str) -> NpcChatBundle:
    record = state.npc_registry.records.get(npc_id)
    if record is None or not record.state.is_chat_available:
        return NpcChatBundle(
            npc_id=npc_id,
            reply="",
            used_fallback=False,
            warning="Этот NPC сейчас недоступен для разговора.",
        )
    reply = self.npc_director.chat(state, record, user_message)
    return NpcChatBundle(npc_id=npc_id, reply=reply, used_fallback=False, warning=None)
```

```python
# ruler_game/prompts.py
def state_snapshot(state: GameState, history_limit: int = 3) -> dict:
    return {
        "scenario": state.scenario.to_dict(),
        "turn": state.turn,
        "stats": state.stats.to_dict(),
        "calendar": {
            "current_date_iso": state.current_date_iso,
            "current_date_display": format_game_date(state.current_date),
        },
        "world_state": state.world_state,
        "active_crises": state.active_crises,
        "court_mood": state.court_mood,
        "last_scene": state.last_scene,
        "recent_history": [
            {
                "turn": item.turn,
                "decree": item.decree,
                "summary": item.summary,
                "resolution_title": item.resolution_title,
            }
            for item in state.history[-history_limit:]
        ],
        "active_npcs": [
            {
                "npc_id": npc_id,
                "full_name": state.npc_registry.records[npc_id].profile.full_name,
                "role": state.npc_registry.records[npc_id].profile.role,
                "status": state.npc_registry.records[npc_id].state.status,
                "goal": state.npc_registry.records[npc_id].state.current_goal,
            }
            for npc_id in state.npc_registry.active_npc_ids[:5]
            if npc_id in state.npc_registry.records
        ],
    }
```

- [ ] **Step 5: Re-run engine integration tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_engine.py -q
```

Expected: PASS, including agenda hook rendering and one-term NPC advancement.

## Task 6: Add Availability-Gated NPC Chat Through The Engine

**Files:**
- Modify: `ruler_game/npc_director.py`
- Modify: `ruler_game/engine.py`
- Modify: `tests/test_npc_engine.py`

- [ ] **Step 1: Write the failing NPC chat tests**

```python
class NpcChatEngineTests(unittest.TestCase):
    def state_with_known_capital_npc(self):
        from ruler_game.campaign import build_new_state
        from ruler_game.models import RealmStats
        from tests.test_campaign import _make_scenario

        state = build_new_state(_make_scenario(), RealmStats())
        state.npc_registry = NpcRegistry(
            records={
                "npc-1": NpcRecord(
                    profile=NpcProfile(
                        npc_id="npc-1",
                        full_name="Lysander of Oris",
                        origin_realm="Oris",
                        origin_region="River March",
                        role="Envoy",
                        faction="Amber Court",
                        speech_style="Measured and ceremonious.",
                        temperament="Patient, cold, observant.",
                        appearance=NpcAppearanceProfile(
                            clothing="formal ambassadorial coat with river-silk trim",
                            visual_summary="A severe foreign envoy whose ceremonial precision feels like a threat.",
                        ),
                    ),
                    state=NpcState(
                        status="in_capital",
                        current_realm=state.scenario.realm_name,
                        current_region="Capital",
                        current_location_label="Royal citadel",
                        is_alive=True,
                        is_known_to_player=True,
                        is_chat_available=True,
                        activity_tier="foreground",
                        current_goal="Win tariff concessions.",
                        current_pressure="diplomacy",
                        availability_reason="Available at court.",
                    ),
                    relationship=NpcRelationshipState(),
                    memory=NpcMemoryDigest(),
                )
            },
            known_npc_ids=["npc-1"],
        )
        return state

    def state_with_known_abroad_npc(self):
        state = self.state_with_known_capital_npc()
        record = state.npc_registry.records["npc-1"]
        record.state.status = "abroad"
        record.state.current_realm = "Oris"
        record.state.current_region = "River March"
        record.state.current_location_label = "Foreign court"
        record.state.is_chat_available = False
        record.state.activity_tier = "active"
        record.state.availability_reason = "Outside the capital."
        return state

    def test_chat_with_capital_npc_returns_reply(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))
        state = self.state_with_known_capital_npc()

        bundle = engine.chat_with_npc(state, "npc-1", "Why are you really here?")

        self.assertEqual(bundle.npc_id, "npc-1")
        self.assertTrue(bundle.reply)
        self.assertIsNone(bundle.warning)

    def test_chat_with_unavailable_npc_returns_warning(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))
        state = self.state_with_known_abroad_npc()

        bundle = engine.chat_with_npc(state, "npc-1", "Why are you really here?")

        self.assertEqual(bundle.reply, "")
        self.assertEqual(bundle.warning, "Этот NPC сейчас недоступен для разговора.")
```

- [ ] **Step 2: Run the NPC chat tests to verify they fail**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_engine.py::NpcChatEngineTests -q
```

Expected: FAIL because `NpcDirector.chat(...)` and the availability-gated engine path are not complete.

- [ ] **Step 3: Implement the minimal `NpcDirector.chat(...)` and stream variant**

```python
# ruler_game/npc_director.py
class NpcDirector:
    def chat(self, state: GameState, record: NpcRecord, user_message: str) -> str:
        npc_summary = {
            "npc_id": record.profile.npc_id,
            "full_name": record.profile.full_name,
            "role": record.profile.role,
            "speech_style": record.profile.speech_style,
            "temperament": record.profile.temperament,
            "goal": record.state.current_goal,
            "status": record.state.status,
            "location": record.state.current_location_label,
            "memory": record.memory.to_dict(),
        }
        try:
            return self.primary.npc_dialogue(state, npc_summary, user_message)
        except DeepSeekRequestError:
            return self.fallback.npc_dialogue(state, npc_summary, user_message)
```

```python
# ruler_game/agents.py
class CouncilDirector:
    def npc_dialogue(self, state: GameState, npc_summary: dict, user_message: str) -> str:
        return self.backend.npc_dialogue(state, npc_summary, user_message)
```

- [ ] **Step 4: Persist the conversation in NPC memory after a successful reply**

```python
# ruler_game/engine.py
def chat_with_npc(self, state: GameState, npc_id: str, user_message: str) -> NpcChatBundle:
    record = state.npc_registry.records.get(npc_id)
    if record is None or not record.state.is_chat_available:
        return NpcChatBundle(npc_id=npc_id, reply="", used_fallback=False, warning="Этот NPC сейчас недоступен для разговора.")

    reply = self.npc_director.chat(state, record, user_message)
    record.memory.conversation_log.extend(
        [
            {"role": "user", "content": user_message.strip()},
            {"role": "assistant", "content": reply},
        ]
    )
    record.state.last_seen_turn = state.turn
    return NpcChatBundle(npc_id=npc_id, reply=reply, used_fallback=False, warning=None)
```

- [ ] **Step 5: Re-run the NPC chat tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_engine.py::NpcChatEngineTests -q
```

Expected: PASS with `2 passed`.

## Task 7: Build The Dedicated NPC Window And Wire It Into The Desktop UI

**Files:**
- Create: `ruler_game/ui_npc_window.py`
- Modify: `ruler_game/ui.py`
- Modify: `ruler_game/ui_windows.py`
- Modify: `tests/test_ui_modules.py`

- [ ] **Step 1: Write the failing UI boundary test**

```python
class UiModuleImportTests(unittest.TestCase):
    def test_npc_window_is_available_in_dedicated_module(self) -> None:
        from ruler_game import ui_windows

        self.assertTrue(hasattr(ui_windows, "NpcDirectoryWindow"))
```

- [ ] **Step 2: Run the UI boundary test to verify it fails**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_ui_modules.py::UiModuleImportTests::test_npc_window_is_available_in_dedicated_module -q
```

Expected: FAIL because `NpcDirectoryWindow` is not defined or re-exported yet.

- [ ] **Step 3: Create the dedicated NPC window module**

```python
# ruler_game/ui_npc_window.py
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


class NpcDirectoryWindow:
    def __init__(self, app) -> None:
        self.app = app
        self.current_npc_id: str | None = None
        self.window = tk.Toplevel(app.root)
        self.window.title("Персонажи мира")
        self.window.geometry("980x760")
        self.window.minsize(820, 620)
        self.window.configure(bg="#10161F")
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        wrapper = ttk.Frame(self.window, style="App.TFrame", padding=16)
        wrapper.pack(fill="both", expand=True)
        wrapper.columnconfigure(0, weight=0)
        wrapper.columnconfigure(1, weight=1)
        wrapper.rowconfigure(1, weight=1)

        self.status_filter_var = tk.StringVar(value="all")
        self.filter_combo = ttk.Combobox(
            wrapper,
            textvariable=self.status_filter_var,
            values=["all", "in_capital", "traveling", "abroad", "unavailable"],
            state="readonly",
        )
        self.filter_combo.grid(row=0, column=0, sticky="ew")
        self.filter_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        self.npc_listbox = tk.Listbox(wrapper, width=28, exportselection=False)
        self.npc_listbox.grid(row=1, column=0, sticky="nsw")
        self.npc_listbox.bind("<<ListboxSelect>>", self._on_select)

        self.detail_text = ScrolledText(wrapper, wrap="word", state="disabled")
        self.detail_text.grid(row=1, column=1, sticky="nsew", padx=(14, 0))

        self.input_text = tk.Text(wrapper, height=4, wrap="word")
        self.input_text.grid(row=2, column=1, sticky="ew", padx=(14, 0), pady=(12, 0))
        self.send_button = ttk.Button(wrapper, text="Спросить", style="Accent.TButton", command=self._send_message)
        self.send_button.grid(row=3, column=1, sticky="e", padx=(14, 0), pady=(10, 0))

        self.refresh()

    def refresh(self) -> None:
        self.npc_listbox.delete(0, "end")
        for npc_id in self.app.state.npc_registry.known_npc_ids:
            record = self.app.state.npc_registry.records[npc_id]
            if self.status_filter_var.get() != "all" and record.state.status != self.status_filter_var.get():
                continue
            self.npc_listbox.insert("end", f"{record.profile.full_name} [{record.state.status}]")

    def _on_select(self, _event=None) -> None:
        selection = self.npc_listbox.curselection()
        if not selection:
            return
        self.current_npc_id = self.app.state.npc_registry.known_npc_ids[selection[0]]
        record = self.app.state.npc_registry.records[self.current_npc_id]
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert(
            "1.0",
            f"{record.profile.full_name}\n{record.profile.role}\nСтатус: {record.state.status}\n\nВнешность:\n{record.profile.appearance.visual_summary}",
        )
        self.detail_text.configure(state="disabled")
        self.input_text.configure(state="normal" if record.state.is_chat_available else "disabled")
        if record.state.is_chat_available:
            self.send_button.state(["!disabled"])
        else:
            self.send_button.state(["disabled"])

    def _send_message(self) -> None:
        if not self.current_npc_id:
            return
        prompt = self.input_text.get("1.0", "end").strip()
        if not prompt:
            return
        bundle = self.app.engine.chat_with_npc(self.app.state, self.current_npc_id, prompt)
        if bundle.reply:
            self.input_text.delete("1.0", "end")
            self._on_select()

    def close(self) -> None:
        self.window.destroy()
        if getattr(self.app, "npc_window", None) is self:
            self.app.npc_window = None
```

- [ ] **Step 4: Wire the window into `ui.py` and re-export it**

```python
# ruler_game/ui.py
from ruler_game.ui_npc_window import NpcDirectoryWindow

class RulerDesktopApp:
    def __init__(self) -> None:
        self.settings = Settings.from_env()
        self.engine = GameEngine(self.settings)
        self.state: GameState | None = None
        self.advisor_window: AdvisorChatWindow | None = None
        self.agenda_window: CourtAgendaWindow | None = None
        self.npc_window: NpcDirectoryWindow | None = None

    def _build_game_screen(self) -> None:
        header = ttk.Frame(self.game_frame, style="Panel.TFrame", padding=16)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        top_buttons = ttk.Frame(header, style="Panel.TFrame")
        top_buttons.grid(row=0, column=1, rowspan=2, sticky="e")
        self.npc_button = ttk.Button(top_buttons, text="NPC", style="Muted.TButton", command=self._open_npc_window)
        self.npc_button.pack(side="left", padx=(10, 0))

    def _open_npc_window(self) -> None:
        if self.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        if self.npc_window is not None and getattr(self.npc_window, "window", None) is not None:
            self.npc_window.refresh()
            self.npc_window.window.deiconify()
            self.npc_window.window.lift()
            return
        self.npc_window = NpcDirectoryWindow(self)
```

```python
# ruler_game/ui_windows.py
from ruler_game.ui import AdvisorChatWindow, CourtAgendaWindow, ScrollableCardFrame
from ruler_game.ui_npc_window import NpcDirectoryWindow

__all__ = ["ScrollableCardFrame", "CourtAgendaWindow", "AdvisorChatWindow", "NpcDirectoryWindow"]
```

- [ ] **Step 5: Re-run the UI boundary tests**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_ui_modules.py -q
```

Expected: PASS, including the new NPC window export test.

## Task 8: Final Regression Sweep And Manual Smoke Verification

**Files:**
- Modify: `tests/test_campaign.py`
- Modify: `tests/test_ui_modules.py`
- Modify: `tests/test_llm_agenda.py`
- Modify: `tests/test_npc_models.py`
- Modify: `tests/test_npc_world.py`
- Modify: `tests/test_npc_engine.py`

- [ ] **Step 1: Add one regression test that save/load preserves an NPC across departure and return**

```python
def test_npc_departure_and_return_preserve_identity_and_memory(self) -> None:
    from ruler_game.campaign import build_new_state
    from ruler_game.models import RealmStats
    from tests.test_campaign import _make_scenario

    state = build_new_state(_make_scenario(), RealmStats())
    state.npc_registry = NpcRegistry(
        records={
            "npc-1": NpcRecord(
                profile=NpcProfile(
                    npc_id="npc-1",
                    full_name="Lysander of Oris",
                    origin_realm="Oris",
                    origin_region="River March",
                    role="Envoy",
                    faction="Amber Court",
                    speech_style="Measured and ceremonious.",
                    temperament="Patient, cold, observant.",
                    appearance=NpcAppearanceProfile(
                        clothing="formal ambassadorial coat with river-silk trim",
                        visual_summary="A severe foreign envoy whose ceremonial precision feels like a threat.",
                    ),
                ),
                state=NpcState(
                    status="in_capital",
                    current_realm=state.scenario.realm_name,
                    current_region="Capital",
                    current_location_label="Royal citadel",
                    is_alive=True,
                    is_known_to_player=True,
                    is_chat_available=True,
                    activity_tier="foreground",
                    current_goal="Win tariff concessions.",
                    current_pressure="diplomacy",
                    availability_reason="Available at court.",
                ),
                relationship=NpcRelationshipState(),
                memory=NpcMemoryDigest(),
            )
        },
        known_npc_ids=["npc-1"],
    )
    record = state.npc_registry.records["npc-1"]
    record.memory.key_events.append("The ruler promised a private audience.")

    apply_departure(record, destination="Oris")
    record.state.status = "traveling"
    record.state.travel_target = state.scenario.realm_name
    record.state.travel_eta_terms = 1
    advance_npc_world_for_term(state, "month")

    restored = GameState.from_dict(state.to_dict())
    self.assertEqual(restored.npc_registry.records["npc-1"].profile.full_name, record.profile.full_name)
    self.assertIn("The ruler promised a private audience.", restored.npc_registry.records["npc-1"].memory.key_events)
    self.assertEqual(restored.npc_registry.records["npc-1"].state.status, "in_capital")
```

- [ ] **Step 2: Run the full automated suite**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests -q
```

Expected: PASS across the existing agenda, campaign, UI, and new NPC tests.

- [ ] **Step 3: Run a manual mock-campaign smoke test**

Run:

```powershell
.venv\Scripts\python.exe main.py
```

Expected manual checks:

- a new game starts without crashes
- the `NPC` button appears in the main header
- the NPC window shows a populated list
- at least one `in_capital` NPC can be opened and chatted with
- after advancing turns, some NPC statuses change between `in_capital`, `traveling`, `abroad`, and `unavailable`

- [ ] **Step 4: Run a save/reload smoke test**

Run:

```powershell
.venv\Scripts\python.exe main.py
```

Expected manual checks:

- talk to one capital NPC
- save the campaign
- reload the campaign
- confirm the same NPC still shows the same name, appearance summary, and conversation history

- [ ] **Step 5: Local completion checkpoint**

Run:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_npc_models.py tests/test_npc_world.py tests/test_npc_engine.py tests/test_ui_modules.py -q
```

Expected: PASS on the focused NPC-related suite immediately before handoff.
