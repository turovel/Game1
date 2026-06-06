import unittest

from ruler_game.config import Settings
from ruler_game.engine import GameEngine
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
        rendered = "\n".join(
            [item.title for item in agenda.audiences + agenda.events]
            + [item.summary for item in agenda.audiences + agenda.events]
        )

        self.assertIn("Audience with", rendered)
        self.assertIn("npc-1", state.npc_registry.active_npc_ids)


class NpcChatEngineTests(unittest.TestCase):
    def state_with_known_capital_npc(self):
        from ruler_game.campaign import build_new_state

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
        self.assertEqual(len(state.npc_registry.records["npc-1"].memory.conversation_log), 2)
        self.assertEqual(state.npc_registry.records["npc-1"].state.last_seen_turn, state.turn)

    def test_chat_with_unavailable_npc_returns_warning(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))
        state = self.state_with_known_abroad_npc()

        bundle = engine.chat_with_npc(state, "npc-1", "Why are you really here?")

        self.assertEqual(bundle.reply, "")
        self.assertEqual(bundle.warning, "Этот NPC сейчас недоступен для разговора.")


if __name__ == "__main__":
    unittest.main()
