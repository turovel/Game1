# LLM Agenda Regeneration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one-snapshot-per-term agenda generation with LLM-authored audiences and events that rebuild only after a turn changes the world state.

**Architecture:** Keep agenda mechanics deterministic in `court.py` and `engine.py`, then run a single JSON LLM pass that enriches those structural slots into vivid cards. Persist the finished term agenda in `GameState`, reuse it for the same term, clear it when a turn resolves, and rebuild from updated history, crises, and stats on the next term.

**Tech Stack:** Python 3, dataclasses, unittest, existing DeepSeek JSON/text client, tkinter UI consuming `GameEngine.build_agenda(...)`

---

## File Map

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\models.py`
  - Add `AgendaSnapshotMatter` and `AgendaSnapshot`
  - Store `agenda_snapshot` on `GameState`
  - Round-trip snapshot data in `to_dict()` and `from_dict()`
  - Clear stale snapshot inside `apply_resolution(...)`

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\campaign.py`
  - Ensure new campaigns start with no stale agenda snapshot

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\court.py`
  - Add `AgendaMatterBlueprint`
  - Split structural planning from rendered `CourtMatter` cards
  - Keep deterministic fallback rendering and effect envelopes

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\prompts.py`
  - Add a JSON prompt for agenda-card generation
  - Expand state snapshot/history payload with recent matter detail

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\llm.py`
  - Extend `StoryBackend` with agenda-card generation
  - Implement DeepSeek generation, validation, and mock fallback

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\engine.py`
  - Cache/reuse `agenda_snapshot`
  - Build new snapshots only for new terms or changed time-step requests
  - Run blueprint-to-card enrichment and persist the result

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_campaign.py`
  - Cover `GameState` snapshot persistence and engine caching behavior

- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_refactor_cleanup.py`
  - Cover snapshot invalidation when a turn resolves

- Create: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_llm_agenda.py`
  - Cover LLM payload validation, fallback rendering, and reactivity prompt data

### Task 1: Persist Agenda Snapshots In Game State

**Files:**
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\models.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\campaign.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_campaign.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_refactor_cleanup.py`

- [ ] **Step 1: Write the failing persistence tests**

```python
def test_game_state_round_trips_agenda_snapshot(self) -> None:
    from ruler_game.models import AgendaSnapshot, AgendaSnapshotMatter

    state = GameState(
        scenario=_make_scenario(),
        turn=3,
        stats=RealmStats(),
        world_state="The realm is brittle.",
        active_crises=["Food shortages"],
        current_date_iso="0200-10-01",
        agenda_snapshot=AgendaSnapshot(
            time_key="month",
            start_date_iso="0200-10-01",
            end_date_iso="0200-11-01",
            season_key="autumn",
            season_label="Осень",
            fingerprint="fp-month-3",
            audiences=[
                AgendaSnapshotMatter(
                    key="aud-1",
                    kind="audience",
                    title="Guild Petition",
                    source="Guild masters",
                    summary="The guild asks for river repairs.",
                    pressure_stat="treasury",
                    urgency=2,
                    options=[
                        {
                            "key": "fund",
                            "label": "Fund repairs",
                            "summary": "Release silver for repairs.",
                            "stat_changes": {"legitimacy": 1, "treasury": -2, "military": 0, "people": 1, "intrigue": 0, "diplomacy": 0},
                        }
                    ],
                )
            ],
            events=[],
        ),
    )

    restored = GameState.from_dict(state.to_dict())

    self.assertIsNotNone(restored.agenda_snapshot)
    self.assertEqual(restored.agenda_snapshot.time_key, "month")
    self.assertEqual(restored.agenda_snapshot.fingerprint, "fp-month-3")
    self.assertEqual(restored.agenda_snapshot.audiences[0].title, "Guild Petition")


def test_apply_turn_result_clears_stale_agenda_snapshot(self) -> None:
    from ruler_game.campaign import apply_turn_result, build_new_state
    from ruler_game.models import AgendaSnapshot

    state = build_new_state(_make_scenario(), RealmStats())
    state.agenda_snapshot = AgendaSnapshot(
        time_key="month",
        start_date_iso="0200-10-01",
        end_date_iso="0200-11-01",
        season_key="autumn",
        season_label="Осень",
        fingerprint="fp-month-1",
        audiences=[],
        events=[],
    )

    apply_turn_result(
        state,
        "Repair the frontier roads.",
        [_make_report()],
        _make_resolution(),
        context=_make_context(),
    )

    self.assertIsNone(state.agenda_snapshot)
```

- [ ] **Step 2: Run the targeted tests to confirm failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_campaign tests.test_refactor_cleanup -v`

Expected: FAIL with `ImportError` or `TypeError` mentioning missing `AgendaSnapshot`, missing `agenda_snapshot`, or assertions failing because the snapshot is not preserved.

- [ ] **Step 3: Add snapshot dataclasses and round-trip support**

```python
@dataclass(slots=True)
class AgendaSnapshotMatter:
    key: str
    kind: str
    title: str
    source: str
    summary: str
    pressure_stat: str
    urgency: int
    options: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "summary": self.summary,
            "pressure_stat": self.pressure_stat,
            "urgency": self.urgency,
            "options": list(self.options),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "AgendaSnapshotMatter":
        raw = raw if isinstance(raw, dict) else {}
        return cls(
            key=str(raw.get("key", "")).strip(),
            kind=str(raw.get("kind", "")).strip(),
            title=str(raw.get("title", "")).strip(),
            source=str(raw.get("source", "")).strip(),
            summary=str(raw.get("summary", "")).strip(),
            pressure_stat=str(raw.get("pressure_stat", "")).strip(),
            urgency=clamp(int(raw.get("urgency", 1) or 1), 1, 5),
            options=list(raw.get("options", [])) if isinstance(raw.get("options"), list) else [],
        )


@dataclass(slots=True)
class AgendaSnapshot:
    time_key: str
    start_date_iso: str
    end_date_iso: str
    season_key: str
    season_label: str
    fingerprint: str
    audiences: list[AgendaSnapshotMatter] = field(default_factory=list)
    events: list[AgendaSnapshotMatter] = field(default_factory=list)
```

```python
@dataclass(slots=True)
class GameState:
    ...
    history: list[HistoryEntry] = field(default_factory=list)
    agenda_snapshot: AgendaSnapshot | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            ...
            "history": [entry.to_dict() for entry in self.history],
            "agenda_snapshot": self.agenda_snapshot.to_dict() if self.agenda_snapshot is not None else None,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "GameState":
        ...
        return cls(
            ...
            agenda_snapshot=AgendaSnapshot.from_dict(raw.get("agenda_snapshot")) if isinstance(raw.get("agenda_snapshot"), dict) else None,
        )

    def apply_resolution(...):
        ...
        self.agenda_snapshot = None
```

- [ ] **Step 4: Run the targeted tests again**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_campaign tests.test_refactor_cleanup -v`

Expected: PASS for the new snapshot round-trip and stale-snapshot invalidation tests.

- [ ] **Step 5: Commit**

```bash
git add ruler_game/models.py ruler_game/campaign.py tests/test_campaign.py tests/test_refactor_cleanup.py
git commit -m "feat: persist agenda snapshots in game state"
```

### Task 2: Split Structural Agenda Planning From Rendered Cards

**Files:**
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\court.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\engine.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_campaign.py`

- [ ] **Step 1: Write the failing caching tests**

```python
def test_build_agenda_reuses_cached_snapshot_for_same_term(self) -> None:
    from ruler_game.campaign import build_new_state

    engine = GameEngine(Settings.from_env(force_mock=True))
    state = build_new_state(_make_scenario(), RealmStats())

    first = engine.build_agenda(state, "month")
    state.active_crises = ["A different crisis that should not rewrite the current term"]
    second = engine.build_agenda(state, "month")

    self.assertEqual(first.audiences[0].title, second.audiences[0].title)
    self.assertEqual(first.events[0].summary, second.events[0].summary)
    self.assertIsNotNone(state.agenda_snapshot)


def test_build_agenda_creates_new_snapshot_for_new_time_key(self) -> None:
    from ruler_game.campaign import build_new_state

    engine = GameEngine(Settings.from_env(force_mock=True))
    state = build_new_state(_make_scenario(), RealmStats())

    month = engine.build_agenda(state, "month")
    month_fingerprint = state.agenda_snapshot.fingerprint
    quarter = engine.build_agenda(state, "quarter")

    self.assertNotEqual(month.time_step.key, quarter.time_step.key)
    self.assertNotEqual(month_fingerprint, state.agenda_snapshot.fingerprint)
```

- [ ] **Step 2: Run the targeted cache tests to confirm failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_campaign -v`

Expected: FAIL because `GameEngine.build_agenda(...)` still rebuilds directly from `build_turn_agenda(...)` and no fingerprinted snapshot is consulted.

- [ ] **Step 3: Introduce blueprints and engine cache wiring**

```python
@dataclass(slots=True)
class AgendaMatterBlueprint:
    key: str
    kind: str
    source: str
    pressure_stat: str
    urgency: int
    brief: str
    option_profiles: list[MatterOption]


def build_turn_blueprints(state: GameState, time_key: str) -> tuple[TurnAgenda, list[AgendaMatterBlueprint], list[AgendaMatterBlueprint]]:
    time_step = TIME_STEPS.get(time_key, TIME_STEPS["month"])
    ...
    return agenda_shell, audience_blueprints, event_blueprints


def render_blueprint_fallback(blueprint: AgendaMatterBlueprint, *, season_key: str, realm_name: str) -> CourtMatter:
    return CourtMatter(
        key=blueprint.key,
        kind=blueprint.kind,
        title=_fallback_title_for_blueprint(blueprint),
        source=blueprint.source,
        summary=_seasonalize_summary(blueprint.brief, season_key, realm_name=realm_name, kind=blueprint.kind, pressure_stat=blueprint.pressure_stat),
        pressure_stat=blueprint.pressure_stat,
        urgency=blueprint.urgency,
        options=list(blueprint.option_profiles),
    )
```

```python
def build_agenda(self, state: GameState, time_key: str) -> TurnAgenda:
    fingerprint = self._agenda_fingerprint(state, time_key)
    cached = state.agenda_snapshot
    if cached is not None and cached.time_key == time_key and cached.fingerprint == fingerprint:
        return self._agenda_from_snapshot(cached)

    agenda_shell, audience_blueprints, event_blueprints = build_turn_blueprints(state, time_key)
    rendered_audiences = [render_blueprint_fallback(item, season_key=agenda_shell.season_key, realm_name=state.scenario.realm_name) for item in audience_blueprints]
    rendered_events = [render_blueprint_fallback(item, season_key=agenda_shell.season_key, realm_name=state.scenario.realm_name) for item in event_blueprints]
    agenda = TurnAgenda(
        time_step=agenda_shell.time_step,
        start_date_iso=agenda_shell.start_date_iso,
        end_date_iso=agenda_shell.end_date_iso,
        season_key=agenda_shell.season_key,
        season_label=agenda_shell.season_label,
        audiences=rendered_audiences,
        events=rendered_events,
    )
    state.agenda_snapshot = self._snapshot_from_agenda(agenda, time_key=time_key, fingerprint=fingerprint)
    return agenda
```

- [ ] **Step 4: Run the targeted cache tests again**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_campaign -v`

Expected: PASS for the cache-hit and new-time-key tests, while existing agenda-count tests continue to pass.

- [ ] **Step 5: Commit**

```bash
git add ruler_game/court.py ruler_game/engine.py tests/test_campaign.py
git commit -m "feat: cache agenda snapshots by term fingerprint"
```

### Task 3: Let The LLM Author Agenda Cards And Option Text

**Files:**
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\prompts.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\llm.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\engine.py`
- Create: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_llm_agenda.py`

- [ ] **Step 1: Write the failing agenda-generation tests**

```python
def test_mock_backend_generates_three_options_per_matter(self) -> None:
    from ruler_game.court import AgendaMatterBlueprint, MatterOption, TIME_STEPS
    from ruler_game.llm import MockStoryBackend

    blueprints = [
        AgendaMatterBlueprint(
            key="evt-1",
            kind="event",
            source="Border wardens",
            pressure_stat="military",
            urgency=3,
            brief="Scouts report fresh movement across the northern pass.",
            option_profiles=[
                MatterOption("tighten", "Tighten the watch", "Move more sentries.", {"legitimacy": 0, "treasury": -1, "military": 1, "people": 0, "intrigue": 0, "diplomacy": 0}),
                MatterOption("parley", "Send envoys", "Probe intentions quietly.", {"legitimacy": 0, "treasury": 0, "military": 0, "people": 0, "intrigue": 1, "diplomacy": 1}),
                MatterOption("delay", "Delay action", "Wait for another report.", {"legitimacy": -1, "treasury": 0, "military": -1, "people": 0, "intrigue": 0, "diplomacy": 0}),
            ],
        )
    ]

    payload = MockStoryBackend().generate_agenda_cards(_make_state(), TIME_STEPS["month"], "autumn", blueprints)

    self.assertEqual(len(payload), 1)
    self.assertEqual(len(payload[0]["options"]), 3)
    self.assertTrue(payload[0]["title"])
    self.assertTrue(payload[0]["summary"])


def test_engine_falls_back_when_agenda_payload_is_invalid(self) -> None:
    from ruler_game.campaign import build_new_state

    class BrokenDirector:
        def generate_agenda_cards(self, state, time_step, season_key, blueprints):
            del state, time_step, season_key, blueprints
            return [{"key": "evt-1", "title": "", "options": []}]

    engine = GameEngine(Settings.from_env(force_mock=True))
    engine.director = BrokenDirector()
    state = build_new_state(_make_scenario(), RealmStats())

    agenda = engine.build_agenda(state, "month")

    self.assertEqual(len(agenda.events[0].options), 3)
    self.assertTrue(agenda.events[0].title)
    self.assertTrue(agenda.events[0].summary)
```

- [ ] **Step 2: Run the targeted LLM agenda tests to confirm failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_llm_agenda -v`

Expected: FAIL because no agenda-generation backend contract or fallback validator exists yet.

- [ ] **Step 3: Add prompt and backend support for agenda cards**

```python
def agenda_generation_system_prompt(language: str) -> str:
    return f"""
You are the Court Dramatist for a first-person ruler RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Your job:
- Turn structured agenda slots into vivid audiences and events.
- Keep continuity with the supplied world state, crises, court mood, and recent history.
- Produce exactly 3 options for each matter.
- Do not assign stat changes.

JSON schema:
{{
  "matters": [
    {{
      "key": "input key",
      "title": "short dramatic title",
      "summary": "2-4 sentences",
      "options": [
        {{"key": "input option key", "label": "player-facing label", "summary": "1-2 sentences"}},
        {{"key": "input option key", "label": "player-facing label", "summary": "1-2 sentences"}},
        {{"key": "input option key", "label": "player-facing label", "summary": "1-2 sentences"}}
      ]
    }}
  ]
}}
""".strip()
```

```python
class StoryBackend(Protocol):
    ...
    def generate_agenda_cards(
        self,
        state: GameState,
        time_step: TimeStep,
        season_key: str,
        blueprints: list[AgendaMatterBlueprint],
    ) -> list[dict]:
        ...
```

```python
def _merge_generated_matter(
    blueprint: AgendaMatterBlueprint,
    generated: dict | None,
    *,
    season_key: str,
    realm_name: str,
) -> CourtMatter:
    fallback = render_blueprint_fallback(blueprint, season_key=season_key, realm_name=realm_name)
    if not isinstance(generated, dict):
        return fallback
    options = generated.get("options")
    if not isinstance(options, list) or len(options) != len(blueprint.option_profiles):
        return fallback
    merged_options: list[MatterOption] = []
    for profile in blueprint.option_profiles:
        raw = next((item for item in options if str(item.get("key", "")).strip() == profile.key), None)
        if not isinstance(raw, dict):
            return fallback
        merged_options.append(
            MatterOption(
                key=profile.key,
                label=str(raw.get("label", profile.label)).strip() or profile.label,
                summary=str(raw.get("summary", profile.summary)).strip() or profile.summary,
                stat_changes=dict(profile.stat_changes),
            )
        )
    return CourtMatter(
        key=blueprint.key,
        kind=blueprint.kind,
        title=str(generated.get("title", fallback.title)).strip() or fallback.title,
        source=blueprint.source,
        summary=str(generated.get("summary", fallback.summary)).strip() or fallback.summary,
        pressure_stat=blueprint.pressure_stat,
        urgency=blueprint.urgency,
        options=merged_options,
    )
```

- [ ] **Step 4: Run the targeted LLM agenda tests again**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_llm_agenda -v`

Expected: PASS for three-option generation and invalid-payload fallback behavior.

- [ ] **Step 5: Commit**

```bash
git add ruler_game/prompts.py ruler_game/llm.py ruler_game/engine.py tests/test_llm_agenda.py
git commit -m "feat: generate agenda cards through llm enrichment"
```

### Task 4: Feed Recent Consequences Into The Next Term And Verify End To End

**Files:**
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\prompts.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\ruler_game\engine.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_llm_agenda.py`
- Modify: `C:\Users\user\PycharmProjects\AIAgent1.1\tests\test_campaign.py`

- [ ] **Step 1: Write the failing reactivity tests**

```python
def test_state_snapshot_includes_recent_resolved_matters_for_agenda_prompts(self) -> None:
    from ruler_game.prompts import state_snapshot

    state = _make_state()
    state.history.append(
        HistoryEntry(
            turn=1,
            decree="Hold the passes.",
            resolution_title="Winter Pressure",
            summary="The frontier hardens.",
            stat_changes={"legitimacy": 0, "treasury": -1, "military": 1, "people": 0, "intrigue": 0, "diplomacy": 0},
            advisors=[],
            time_label="Month",
            date_iso="0200-11-01",
            audiences=[{"title": "Guild Petition", "choice_summary": "Fund the river docks."}],
            events=[{"title": "Border Alarm", "choice_summary": "Reinforce the watchtowers."}],
        )
    )

    snapshot = state_snapshot(state, history_limit=2)
    recent = snapshot["recent_history"][0]

    self.assertEqual(recent["audiences"][0]["title"], "Guild Petition")
    self.assertEqual(recent["events"][0]["title"], "Border Alarm")


def test_new_term_after_resolution_builds_a_fresh_snapshot(self) -> None:
    from ruler_game.campaign import apply_turn_result, build_new_state

    engine = GameEngine(Settings.from_env(force_mock=True))
    state = build_new_state(_make_scenario(), RealmStats())

    first = engine.build_agenda(state, "month")
    first_title = first.events[0].title
    apply_turn_result(state, "Reinforce the marches.", [_make_report()], _make_resolution(), context=_make_context())
    second = engine.build_agenda(state, "month")

    self.assertIsNotNone(state.agenda_snapshot)
    self.assertEqual(state.agenda_snapshot.time_key, "month")
    self.assertNotEqual(state.turn, 1)
    self.assertNotEqual(state.current_date_iso, "0200-10-01")
    self.assertTrue(second.events[0].title)
    self.assertTrue(first_title)
```

- [ ] **Step 2: Run the targeted reactivity tests to confirm failure**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_llm_agenda tests.test_campaign -v`

Expected: FAIL because `state_snapshot(...)` does not yet include resolved matter detail in recent history.

- [ ] **Step 3: Extend prompt payloads and snapshot fingerprint inputs**

```python
def state_snapshot(state: GameState, history_limit: int = 3) -> dict:
    season_key, season_label = season_for_date(state.current_date)
    recent_history = []
    for item in state.history[-history_limit:]:
        recent_history.append(
            {
                "turn": item.turn,
                "time_label": item.time_label,
                "date_iso": item.date_iso,
                "date_display": format_game_date(item.date_iso) if item.date_iso else "",
                "decree": item.decree,
                "resolution_title": item.resolution_title,
                "summary": item.summary,
                "stat_changes": item.stat_changes,
                "audiences": [
                    {"title": entry.get("title", ""), "choice_summary": entry.get("choice_summary", "")}
                    for entry in item.audiences
                    if isinstance(entry, dict)
                ],
                "events": [
                    {"title": entry.get("title", ""), "choice_summary": entry.get("choice_summary", "")}
                    for entry in item.events
                    if isinstance(entry, dict)
                ],
            }
        )
    ...
```

```python
def _agenda_fingerprint(self, state: GameState, time_key: str) -> str:
    payload = {
        "turn": state.turn,
        "time_key": time_key,
        "current_date_iso": state.current_date_iso,
        "world_state": state.world_state,
        "active_crises": list(state.active_crises),
        "stats": state.stats.to_dict(),
        "court_mood": state.court_mood,
        "recent_history": state_snapshot(state, history_limit=2)["recent_history"],
    }
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
```

- [ ] **Step 4: Run the full automated suite and smoke checks**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`

Expected: PASS with the new agenda snapshot, LLM agenda, and reactivity tests included.

Run: `.\.venv\Scripts\python.exe -c "from ruler_game.config import Settings; from ruler_game.engine import GameEngine; from ruler_game.campaign import build_new_state, apply_turn_result; from tests.test_campaign import _make_context, _make_report, _make_resolution, _make_scenario; from ruler_game.models import RealmStats; engine=GameEngine(Settings.from_env(force_mock=True)); state=build_new_state(_make_scenario(), RealmStats()); first=engine.build_agenda(state,'month'); print('FIRST', first.audiences[0].title, first.events[0].title); apply_turn_result(state, 'Reinforce the marches.', [_make_report()], _make_resolution(), context=_make_context()); second=engine.build_agenda(state,'month'); print('SECOND', second.audiences[0].title, second.events[0].title); print('SNAPSHOT', state.agenda_snapshot.time_key, state.agenda_snapshot.fingerprint[:8])"`

Expected: prints a stable first-term agenda, then a newly built second-term agenda and a fresh snapshot fingerprint.

- [ ] **Step 5: Commit**

```bash
git add ruler_game/prompts.py ruler_game/engine.py tests/test_llm_agenda.py tests/test_campaign.py
git commit -m "feat: rebuild next-term agenda from new consequences"
```

## Self-Review

- Spec coverage:
  - one agenda snapshot per term: Task 1 and Task 2
  - regenerate only after term/state change: Task 1, Task 2, Task 4
  - hybrid deterministic mechanics plus LLM text: Task 2 and Task 3
  - recent history/crises continuity: Task 3 and Task 4
  - graceful fallback on invalid LLM output: Task 3
  - verification and smoke tests: Task 4

- Placeholder scan:
  - no placeholder markers remain
  - each test step includes concrete code and run commands

- Type consistency:
  - `AgendaSnapshotMatter`, `AgendaSnapshot`, and `AgendaMatterBlueprint` are named consistently
  - `generate_agenda_cards(...)` is the backend entry point throughout the plan
  - `state.agenda_snapshot` is the canonical cached term snapshot in every task
