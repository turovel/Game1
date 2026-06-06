from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from ruler_game.court import TurnAgenda, TurnContext
from ruler_game.llm import StoryBackend
from ruler_game.models import AdvisorReport, AdvisorSpec, GameState, RealmStats, Scenario, TurnResolution


ADVISOR_SPECS: tuple[AdvisorSpec, ...] = (
    AdvisorSpec(
        identifier="chancellor",
        display_name="Канцлер Элиан Восс",
        title="хранитель законов и легитимности",
        brief=(
            "Следи за законностью, общественным восприятием власти, устойчивостью институций,"
            " балансом между реформой и произволом."
        ),
        tone="Холодный юридический расчет, но без сухости. Говорит как человек, который знает цену порядку.",
        focus_stats=("legitimacy", "people", "diplomacy"),
    ),
    AdvisorSpec(
        identifier="marshal",
        display_name="Маршал Радан Крейн",
        title="повелитель войск и пограничной силы",
        brief=(
            "Оценивай войну, безопасность границ, цену силы, боевой дух и то,"
            " как решения правителя читаются врагами."
        ),
        tone="Прямой, жесткий, дисциплинированный. Уважает решительность и презирает расплывчатость.",
        focus_stats=("military", "legitimacy", "diplomacy"),
    ),
    AdvisorSpec(
        identifier="treasurer",
        display_name="Казначей Мирра Сол",
        title="хозяйка казны и потоков снабжения",
        brief=(
            "Смотри на цену указов, издержки, торговлю, хлеб, строительство, скрытую стоимость и срок окупаемости."
        ),
        tone="Спокойный прагматизм. Видит империю как систему обязательств, которые нужно суметь оплатить.",
        focus_stats=("treasury", "people", "legitimacy"),
    ),
    AdvisorSpec(
        identifier="spymaster",
        display_name="Шпионмейстер Саэль Торн",
        title="мастер тайной канцелярии и придворных теней",
        brief=(
            "Анализируй заговоры, скрытых выгодоприобретателей, поведение элит, риск саботажа и возможности скрытого давления."
        ),
        tone="Тихая уверенность и опасная наблюдательность. Говорит так, будто уже знает, кто солгал.",
        focus_stats=("intrigue", "legitimacy", "diplomacy"),
    ),
)

ADVISOR_BY_ID: dict[str, AdvisorSpec] = {spec.identifier: spec for spec in ADVISOR_SPECS}


class CouncilDirector:
    def __init__(self, backend: StoryBackend):
        self.backend = backend

    def bootstrap_world(
        self,
        ruler_name: str,
        realm_name: str,
        premise: str,
    ) -> tuple[Scenario, RealmStats]:
        return self.backend.bootstrap_world(ruler_name, realm_name, premise)

    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        return self.backend.generate_npc_profile(realm_name, world_state, role_hint)

    def gather_advice(self, state: GameState, decree: str) -> list[AdvisorReport]:
        with ThreadPoolExecutor(max_workers=len(ADVISOR_SPECS)) as executor:
            futures = [
                executor.submit(self.backend.advisor_report, spec, state, decree)
                for spec in ADVISOR_SPECS
            ]
            return [future.result() for future in futures]

    def advisor_dialogue(
        self,
        state: GameState,
        advisor_id: str,
        history: list[dict[str, str]],
        user_message: str,
    ) -> str:
        spec = ADVISOR_BY_ID.get(advisor_id)
        if spec is None:
            raise ValueError(f"Unknown advisor id: {advisor_id}")
        return self.backend.advisor_dialogue(spec, state, history, user_message)

    def stream_advisor_dialogue(
        self,
        state: GameState,
        advisor_id: str,
        history: list[dict[str, str]],
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        spec = ADVISOR_BY_ID.get(advisor_id)
        if spec is None:
            raise ValueError(f"Unknown advisor id: {advisor_id}")
        return self.backend.stream_advisor_dialogue(spec, state, history, user_message, on_delta)

    def npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
    ) -> str:
        return self.backend.npc_dialogue(state, npc_summary, user_message)

    def stream_npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        return self.backend.stream_npc_dialogue(state, npc_summary, user_message, on_delta)

    def stream_turn_journal(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
        resolution: TurnResolution,
        *,
        turn_number: int,
        on_delta: Callable[[str], None],
    ) -> str:
        return self.backend.stream_turn_journal(
            state,
            decree,
            reports,
            resolution,
            turn_number=turn_number,
            on_delta=on_delta,
        )

    def resolve_turn(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
    ) -> TurnResolution:
        return self.backend.resolve_turn(state, decree, reports)

    def evaluate_custom_matters(
        self,
        state: GameState,
        decree: str,
        context: TurnContext,
    ) -> dict[str, dict]:
        return self.backend.evaluate_custom_matters(state, decree, context)

    def generate_agenda_cards(
        self,
        state: GameState,
        agenda: TurnAgenda,
    ) -> list[dict]:
        return self.backend.generate_agenda_cards(state, agenda)
