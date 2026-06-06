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

    def test_npc_departure_and_return_preserve_identity_and_memory(self) -> None:
        from ruler_game.npc_world import advance_npc_world_for_term, apply_departure

        state = GameState(
            scenario=_make_scenario(),
            turn=4,
            stats=RealmStats(),
            world_state="The realm is brittle.",
            active_crises=["Food shortages"],
            current_date_iso="0201-01-01",
            npc_registry=NpcRegistry(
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
                            current_realm="Northreach",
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
                        memory=NpcMemoryDigest(
                            key_events=["The ruler promised a private audience."],
                        ),
                    )
                },
                known_npc_ids=["npc-1"],
                active_npc_ids=["npc-1"],
                foreground_npc_ids=["npc-1"],
            ),
        )

        record = state.npc_registry.records["npc-1"]
        apply_departure(record, destination="Oris")
        record.state.status = "traveling"
        record.state.current_location_label = "On the road"
        record.state.travel_target = state.scenario.realm_name
        record.state.travel_eta_terms = 1
        advance_npc_world_for_term(state, "month")

        restored = GameState.from_dict(state.to_dict())

        self.assertEqual(restored.npc_registry.records["npc-1"].profile.full_name, "Lysander of Oris")
        self.assertIn(
            "The ruler promised a private audience.",
            restored.npc_registry.records["npc-1"].memory.key_events,
        )
        self.assertEqual(restored.npc_registry.records["npc-1"].state.status, "in_capital")


if __name__ == "__main__":
    unittest.main()
