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
        self.assertEqual(
            len({record.profile.full_name for record in registry.records.values()}),
            len(registry.records),
        )

    def test_seeded_npcs_include_stable_appearance_dossiers(self) -> None:
        engine = GameEngine(Settings.from_env(force_mock=True))

        bundle = engine.create_new_game("Aurelia", "Northreach", "The throne is unstable.")

        for record in bundle.state.npc_registry.records.values():
            self.assertTrue(record.profile.appearance.visual_summary)
            self.assertTrue(record.profile.appearance.clothing)


class NpcWorldAdvanceTests(unittest.TestCase):
    def _make_state_with_registry(
        self,
        status: str,
        known: bool,
        role: str = "Envoy",
        travel_eta_terms: int = 0,
        travel_target: str = "",
    ):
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

    def test_abroad_envoy_can_enter_story_by_traveling_to_capital(self) -> None:
        from ruler_game.npc_world import advance_npc_world_for_term

        state = self._make_state_with_registry(status="abroad", role="Envoy", known=False)

        first_update = advance_npc_world_for_term(state, "month")
        record = state.npc_registry.records["npc-1"]
        self.assertEqual(record.state.status, "traveling")
        self.assertEqual(record.state.travel_target, state.scenario.realm_name)
        self.assertTrue(first_update.world_news)

        second_update = advance_npc_world_for_term(state, "month")
        self.assertEqual(record.state.status, "in_capital")
        self.assertTrue(record.state.is_known_to_player)
        self.assertIn("npc-1", state.npc_registry.known_npc_ids)
        self.assertIn("npc-1", second_update.arrivals)


if __name__ == "__main__":
    unittest.main()
