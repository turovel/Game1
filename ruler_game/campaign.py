from __future__ import annotations

from ruler_game.court import TurnContext
from ruler_game.models import INITIAL_GAME_DATE, AdvisorReport, GameState, RealmStats, Scenario, TurnResolution


INITIAL_COURT_MOOD = "Двор еще не понял, какой именно правитель сел на трон."


def build_new_state(scenario: Scenario, stats: RealmStats) -> GameState:
    return GameState(
        scenario=scenario,
        turn=1,
        stats=stats,
        world_state=scenario.world_state,
        active_crises=list(scenario.active_crises),
        court_mood=INITIAL_COURT_MOOD,
        last_scene=scenario.opening_scene,
        current_date_iso=INITIAL_GAME_DATE.isoformat(),
        history=[],
    )


def apply_turn_result(
    state: GameState,
    decree: str,
    reports: list[AdvisorReport],
    resolution: TurnResolution,
    *,
    context: TurnContext | None = None,
    journal_entry: str = "",
) -> None:
    state.apply_resolution(
        decree,
        reports,
        resolution,
        journal_entry=journal_entry,
        time_label=context.time_step.label if context is not None else "",
        current_date_iso=context.end_date_iso if context is not None else "",
        audiences=[item.to_dict() for item in context.audiences] if context is not None else [],
        events=[item.to_dict() for item in context.events] if context is not None else [],
    )
