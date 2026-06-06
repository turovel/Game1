import unittest

from ruler_game.config import Settings
from ruler_game.court import CourtMatter, MatterOption, TIME_STEPS, TurnAgenda
from ruler_game.engine import GameEngine
from ruler_game.llm import MockStoryBackend
from ruler_game.models import HistoryEntry, RealmStats

from tests.test_campaign import _make_scenario


def _make_state():
    from ruler_game.campaign import build_new_state

    return build_new_state(_make_scenario(), RealmStats())


class AgendaLlmTests(unittest.TestCase):
    def test_mock_backend_generates_three_options_per_matter(self) -> None:
        backend = MockStoryBackend(seed=7)
        agenda = TurnAgenda(
            time_step=TIME_STEPS["month"],
            start_date_iso="0200-10-01",
            end_date_iso="0200-11-01",
            season_key="autumn",
            season_label="Осень",
            audiences=[],
            events=[
                CourtMatter(
                    key="evt-1",
                    kind="event",
                    title="Border Alarm",
                    source="Border wardens",
                    summary="Scouts report fresh movement across the northern pass.",
                    pressure_stat="military",
                    urgency=3,
                    options=[
                        MatterOption(
                            key="tighten",
                            label="Tighten the watch",
                            summary="Move more sentries.",
                            stat_changes={"legitimacy": 0, "treasury": -1, "military": 1, "people": 0, "intrigue": 0, "diplomacy": 0},
                        ),
                        MatterOption(
                            key="parley",
                            label="Send envoys",
                            summary="Probe intentions quietly.",
                            stat_changes={"legitimacy": 0, "treasury": 0, "military": 0, "people": 0, "intrigue": 1, "diplomacy": 1},
                        ),
                        MatterOption(
                            key="delay",
                            label="Delay action",
                            summary="Wait for another report.",
                            stat_changes={"legitimacy": -1, "treasury": 0, "military": -1, "people": 0, "intrigue": 0, "diplomacy": 0},
                        ),
                    ],
                )
            ],
        )

        payload = backend.generate_agenda_cards(_make_state(), agenda)

        self.assertEqual(len(payload), 1)
        self.assertEqual(len(payload[0]["options"]), 3)
        self.assertTrue(payload[0]["title"])
        self.assertTrue(payload[0]["summary"])

    def test_engine_falls_back_when_agenda_payload_is_invalid(self) -> None:
        from ruler_game.campaign import build_new_state

        class BrokenDirector:
            def generate_agenda_cards(self, state, agenda):
                del state, agenda
                return [{"key": "evt-1", "title": "", "options": []}]

        engine = GameEngine(Settings.from_env(force_mock=True))
        engine.director = BrokenDirector()
        state = build_new_state(_make_scenario(), RealmStats())

        agenda = engine.build_agenda(state, "month")

        self.assertEqual(len(agenda.events[0].options), 3)
        self.assertTrue(agenda.events[0].title)
        self.assertTrue(agenda.events[0].summary)
        self.assertIsNotNone(state.agenda_snapshot)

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


class NpcLlmContractTests(unittest.TestCase):
    def test_mock_backend_generates_structured_npc_profile(self) -> None:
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


if __name__ == "__main__":
    unittest.main()
