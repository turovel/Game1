import unittest

from ruler_game.config import Settings
from ruler_game.court import ResolvedMatter, TIME_STEPS, TurnContext
from ruler_game.engine import GameEngine
from ruler_game.models import AdvisorReport, AdvisorSpec, GameState, RealmStats, Scenario, TurnResolution


def _make_scenario() -> Scenario:
    return Scenario(
        title="Test Campaign",
        ruler_name="Aurelia",
        ruler_title="Queen",
        realm_name="Northreach",
        era="Age of Ash",
        premise="The throne is unstable.",
        opening_scene="I enter the council chamber.",
        world_state="The realm is fragile.",
        active_crises=["Food shortages", "Border raids"],
        opening_choices=["Inspect granaries", "Summon the army"],
    )


def _make_report() -> AdvisorReport:
    spec = AdvisorSpec(
        identifier="chancellor",
        display_name="Chancellor",
        title="Keeper of Law",
        brief="Keeps order.",
        tone="Cold and precise.",
        focus_stats=("legitimacy",),
    )
    return AdvisorReport.from_dict(
        {
            "headline": "A warning from the court",
            "stance": "warn",
            "summary": "The nobles will resist.",
            "recommendation": "Move carefully.",
            "predicted_impacts": {"legitimacy": -2},
        },
        spec,
    )


def _make_resolution() -> TurnResolution:
    current = RealmStats(legitimacy=55, treasury=52, military=51, people=49, intrigue=48, diplomacy=50)
    return TurnResolution.from_dict(
        {
            "title": "The Decree Lands",
            "scene": "I sign the decree.",
            "council_echo": "The council is divided.",
            "outcome_summary": "The realm bends around the order.",
            "world_news": ["Merchants whisper about the change."],
            "private_reflection": "Power never feels light.",
            "court_mood": "The court watches in silence.",
            "updated_world_state": "Northreach enters a tense calm.",
            "new_crises": ["A tax dispute spreads."],
            "choices": ["Inspect the provinces."],
            "stat_changes": {"legitimacy": 2, "treasury": -1},
        },
        current,
    )


def _make_context() -> TurnContext:
    audience = ResolvedMatter(
        key="aud-1",
        kind="audience",
        title="Guild Petition",
        source="Guild masters",
        pressure_stat="treasury",
        choice_label="Fund repairs",
        choice_summary="Repair the river docks before winter.",
        stat_changes={"treasury": -1, "people": 1, "legitimacy": 1, "military": 0, "intrigue": 0, "diplomacy": 0},
    )
    event = ResolvedMatter(
        key="evt-1",
        kind="event",
        title="Border Alarm",
        source="Northern wardens",
        pressure_stat="military",
        choice_label="Reinforce watchtowers",
        choice_summary="Move scouts and supplies to the passes.",
        stat_changes={"military": 1, "treasury": -1, "legitimacy": 0, "people": 0, "intrigue": 0, "diplomacy": 0},
    )
    return TurnContext(
        time_step=TIME_STEPS["month"],
        start_date_iso="0200-10-01",
        end_date_iso="0200-11-01",
        season_key="autumn",
        season_label="Осень",
        audiences=[audience],
        events=[event],
        stat_changes={"legitimacy": 1, "treasury": -2, "military": 1, "people": 1, "intrigue": 0, "diplomacy": 0},
        compiled_instruction="The month was full of pressure.",
    )


class CampaignStateTests(unittest.TestCase):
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
                                "stat_changes": {
                                    "legitimacy": 1,
                                    "treasury": -2,
                                    "military": 0,
                                    "people": 1,
                                    "intrigue": 0,
                                    "diplomacy": 0,
                                },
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

    def test_build_new_state_uses_scenario_defaults(self) -> None:
        from ruler_game.campaign import build_new_state

        scenario = _make_scenario()
        stats = RealmStats(legitimacy=61, treasury=57, military=52, people=46, intrigue=49, diplomacy=54)

        state = build_new_state(scenario, stats)

        self.assertEqual(state.turn, 1)
        self.assertEqual(state.scenario.title, scenario.title)
        self.assertEqual(state.world_state, scenario.world_state)
        self.assertEqual(state.active_crises, scenario.active_crises)
        self.assertEqual(state.last_scene, scenario.opening_scene)
        self.assertEqual(state.current_date_iso, "0200-10-01")
        self.assertEqual(state.stats.to_dict(), stats.to_dict())

    def test_apply_turn_result_persists_context_metadata(self) -> None:
        from ruler_game.campaign import apply_turn_result, build_new_state

        state = build_new_state(_make_scenario(), RealmStats())
        report = _make_report()
        resolution = _make_resolution()
        context = _make_context()

        apply_turn_result(
            state,
            "Repair the frontier roads.",
            [report],
            resolution,
            context=context,
            journal_entry="Journal content",
        )

        self.assertEqual(state.turn, 2)
        self.assertEqual(state.current_date_iso, context.end_date_iso)
        self.assertEqual(len(state.history), 1)
        entry = state.history[0]
        self.assertEqual(entry.turn, 1)
        self.assertEqual(entry.time_label, context.time_step.label)
        self.assertEqual(entry.date_iso, context.end_date_iso)
        self.assertEqual(entry.journal_entry, "Journal content")
        self.assertEqual(entry.audiences[0]["title"], "Guild Petition")
        self.assertEqual(entry.events[0]["title"], "Border Alarm")
        self.assertEqual(state.world_state, resolution.updated_world_state)

    def test_apply_turn_result_without_context_keeps_date_metadata_empty(self) -> None:
        from ruler_game.campaign import apply_turn_result, build_new_state

        state = build_new_state(_make_scenario(), RealmStats())
        original_date = state.current_date_iso

        apply_turn_result(
            state,
            "Hold the line.",
            [_make_report()],
            _make_resolution(),
        )

        self.assertEqual(state.turn, 2)
        self.assertEqual(state.current_date_iso, original_date)
        entry = state.history[0]
        self.assertEqual(entry.time_label, "")
        self.assertEqual(entry.date_iso, "")
        self.assertEqual(entry.audiences, [])
        self.assertEqual(entry.events, [])

    def test_build_turn_agenda_uses_crisis_text_and_lighter_audience_load(self) -> None:
        from ruler_game.campaign import build_new_state

        state = build_new_state(
            _make_scenario(),
            RealmStats(legitimacy=48, treasury=42, military=39, people=37, intrigue=51, diplomacy=44),
        )
        state.active_crises = ["Border raids along the northern marches"]

        month_agenda = GameEngine(Settings.from_env(force_mock=True)).build_agenda(state, "month")
        half_year_agenda = GameEngine(Settings.from_env(force_mock=True)).build_agenda(state, "half_year")

        self.assertEqual(len(month_agenda.audiences), 2)
        self.assertEqual(len(month_agenda.events), 1)
        self.assertEqual(len(half_year_agenda.audiences), 2)
        self.assertEqual(len(half_year_agenda.events), 3)

        visible_text = "\n".join(
            [item.title for item in month_agenda.audiences + month_agenda.events]
            + [item.summary for item in month_agenda.audiences + month_agenda.events]
        )
        self.assertIn("Border raids", visible_text)

    def test_build_agenda_reuses_cached_snapshot_for_same_term(self) -> None:
        from ruler_game.campaign import build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())
        state.active_crises = ["Border raids along the northern marches"]

        first = engine.build_agenda(state, "month")
        state.active_crises = ["Plague in the western harbor districts"]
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

    def test_new_term_after_resolution_builds_a_fresh_snapshot(self) -> None:
        from ruler_game.campaign import apply_turn_result, build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())

        first = engine.build_agenda(state, "month")
        first_fingerprint = state.agenda_snapshot.fingerprint
        apply_turn_result(state, "Reinforce the marches.", [_make_report()], _make_resolution(), context=_make_context())
        second = engine.build_agenda(state, "month")

        self.assertIsNotNone(state.agenda_snapshot)
        self.assertEqual(state.agenda_snapshot.time_key, "month")
        self.assertNotEqual(state.turn, 1)
        self.assertNotEqual(state.current_date_iso, "0200-10-01")
        self.assertNotEqual(first_fingerprint, state.agenda_snapshot.fingerprint)
        self.assertTrue(first.events[0].title)
        self.assertTrue(second.events[0].title)

    def test_play_turn_uses_main_decree_instead_of_compiled_context_as_primary_input(self) -> None:
        from ruler_game.campaign import build_new_state

        class CaptureDirector:
            def __init__(self) -> None:
                self.decrees: list[str] = []

            def gather_advice(self, state, decree):
                del state
                self.decrees.append(decree)
                return [_make_report()]

            def resolve_turn(self, state, decree, reports):
                del state, reports
                self.decrees.append(decree)
                return _make_resolution()

            def evaluate_custom_matters(self, state, decree, context):
                del state, decree, context
                return {}

        engine = GameEngine(Settings.from_env(force_mock=True))
        engine.director = CaptureDirector()

        decree = "Repair the frontier roads."
        bundle = engine.play_turn(build_new_state(_make_scenario(), RealmStats()), decree, context=_make_context())

        self.assertFalse(bundle.used_fallback)
        self.assertEqual(engine.director.decrees, [decree, decree])


if __name__ == "__main__":
    unittest.main()
