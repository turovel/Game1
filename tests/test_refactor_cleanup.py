import unittest
from pathlib import Path

from ruler_game.config import Settings
from ruler_game.court import ResolvedMatter, TIME_STEPS, TurnContext, _seasonalize_summary
from ruler_game.engine import GameEngine
from ruler_game.models import RealmStats, format_game_date

from tests.test_campaign import _make_context, _make_report, _make_resolution, _make_scenario


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class LegacyCleanupTests(unittest.TestCase):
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

    def test_core_modules_no_longer_contain_legacy_markers(self) -> None:
        targets = (
            PROJECT_ROOT / "ruler_game" / "engine.py",
            PROJECT_ROOT / "ruler_game" / "court.py",
            PROJECT_ROOT / "ruler_game" / "ui.py",
        )

        for path in targets:
            with self.subTest(path=path.name):
                self.assertNotIn("_legacy", path.read_text(encoding="utf-8"))

    def test_apply_context_effects_preserves_active_behavior(self) -> None:
        from ruler_game.campaign import build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())
        resolution = _make_resolution()
        context = _make_context()

        updated = engine._apply_context_effects(state, resolution, context)

        self.assertEqual(updated.stat_changes["legitimacy"], 3)
        self.assertEqual(updated.stat_changes["treasury"], -3)
        self.assertEqual(updated.stat_changes["military"], 1)
        self.assertEqual(updated.stat_changes["people"], 1)
        self.assertEqual(updated.updated_stats.legitimacy, 53)
        self.assertEqual(updated.updated_stats.treasury, 47)
        self.assertIn(format_game_date(context.start_date_iso), updated.outcome_summary)
        self.assertIn(format_game_date(context.end_date_iso), updated.outcome_summary)
        self.assertIn("Guild Petition", updated.world_news[1])
        self.assertIn("Border Alarm", updated.world_news[0])
        self.assertIn(context.season_label.lower(), updated.private_reflection.lower())

    def test_apply_context_effects_mentions_multiple_key_matters(self) -> None:
        from ruler_game.campaign import build_new_state

        engine = GameEngine(Settings.from_env(force_mock=True))
        state = build_new_state(_make_scenario(), RealmStats())
        resolution = _make_resolution()
        context = TurnContext(
            time_step=TIME_STEPS["half_year"],
            start_date_iso="0200-10-01",
            end_date_iso="0201-04-01",
            season_key="winter",
            season_label="Зима",
            audiences=[
                ResolvedMatter(
                    key="aud-1",
                    kind="audience",
                    title="Guild Petition",
                    source="Guild masters",
                    pressure_stat="treasury",
                    choice_label="Fund repairs",
                    choice_summary="Repair the river docks before winter.",
                    stat_changes={"treasury": -2, "people": 1, "legitimacy": 1, "military": 0, "intrigue": 0, "diplomacy": 0},
                ),
                ResolvedMatter(
                    key="aud-2",
                    kind="audience",
                    title="Village Plea",
                    source="Village elders",
                    pressure_stat="people",
                    choice_label="Send grain",
                    choice_summary="Send grain caravans into the floodplain.",
                    stat_changes={"treasury": -1, "people": 2, "legitimacy": 1, "military": 0, "intrigue": 0, "diplomacy": 0},
                ),
            ],
            events=[
                ResolvedMatter(
                    key="evt-1",
                    kind="event",
                    title="Border Alarm",
                    source="Northern wardens",
                    pressure_stat="military",
                    choice_label="Reinforce watchtowers",
                    choice_summary="Move scouts and supplies to the passes.",
                    stat_changes={"military": 2, "treasury": -1, "legitimacy": 0, "people": 0, "intrigue": 0, "diplomacy": 0},
                ),
                ResolvedMatter(
                    key="evt-2",
                    kind="event",
                    title="Harbor Fire",
                    source="Dock watch",
                    pressure_stat="treasury",
                    choice_label="Quench it fast",
                    choice_summary="Quench the blaze before the granaries ignite.",
                    stat_changes={"treasury": -2, "people": 1, "legitimacy": 0, "military": 0, "intrigue": 0, "diplomacy": 0},
                ),
            ],
            stat_changes={"legitimacy": 2, "treasury": -6, "military": 2, "people": 4, "intrigue": 0, "diplomacy": 0},
            compiled_instruction="The half-year was heavy.",
        )

        updated = engine._apply_context_effects(state, resolution, context)
        joined_news = "\n".join(updated.world_news)

        self.assertIn("Guild Petition", joined_news)
        self.assertIn("Village Plea", joined_news)
        self.assertIn("Border Alarm", joined_news)
        self.assertIn("Harbor Fire", joined_news)

    def test_seasonalize_summary_keeps_current_note_placement(self) -> None:
        summary = "Совет завершился под напряженное молчание."
        winter_people_note = (
            "Зимой даже осторожная просьба о хлебе звучит как предупреждение."
        )

        audience_text = _seasonalize_summary(
            summary,
            "winter",
            realm_name="Northreach",
            kind="audience",
            pressure_stat="people",
        )
        event_text = _seasonalize_summary(
            summary,
            "winter",
            realm_name="Northreach",
            kind="event",
            pressure_stat="people",
        )
        duplicate_note_text = _seasonalize_summary(
            f"{summary} {winter_people_note}",
            "winter",
            realm_name="Northreach",
            kind="audience",
            pressure_stat="people",
        )

        self.assertTrue(audience_text.startswith(summary))
        self.assertTrue(audience_text.endswith(winter_people_note))
        self.assertTrue(event_text.startswith(winter_people_note))
        self.assertTrue(event_text.endswith(summary))
        self.assertEqual(duplicate_note_text, f"{summary} {winter_people_note}")


if __name__ == "__main__":
    unittest.main()
