from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ruler_game.agents import CouncilDirector
from ruler_game.campaign import build_new_state
from ruler_game.config import Settings
from ruler_game.court import CourtMatter, MatterOption, TIME_STEPS, TurnAgenda, TurnContext, build_turn_agenda
from ruler_game.llm import DeepSeekRequestError, DeepSeekStoryBackend, MockStoryBackend
from ruler_game.models import AgendaSnapshot, AgendaSnapshotMatter, STAT_LABELS, AdvisorReport, GameState, RealmStats, TurnResolution, clamp, format_game_date
from ruler_game.npc_director import NpcDirector
from ruler_game.npc_world import advance_npc_world_for_term, seed_initial_npc_registry


@dataclass(slots=True)
class TurnResultBundle:
    reports: list[AdvisorReport]
    resolution: TurnResolution
    context: TurnContext | None
    used_fallback: bool
    warning: str | None = None


@dataclass(slots=True)
class CampaignStartBundle:
    state: GameState
    used_fallback: bool
    warning: str | None = None


@dataclass(slots=True)
class AdvisorChatBundle:
    advisor_id: str
    reply: str
    used_fallback: bool
    warning: str | None = None


@dataclass(slots=True)
class NpcChatBundle:
    npc_id: str
    reply: str
    used_fallback: bool
    warning: str | None = None


@dataclass(slots=True)
class TurnJournalBundle:
    content: str
    used_fallback: bool
    warning: str | None = None


DECREE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "force": (
        "вой",
        "арм",
        "гарниз",
        "поход",
        "мобилиз",
        "флот",
        "осад",
        "штурм",
        "удар",
        "подав",
        "карат",
        "war",
        "army",
        "fleet",
        "mobil",
        "siege",
        "strike",
    ),
    "finance": (
        "налог",
        "подат",
        "казн",
        "золот",
        "монет",
        "сбор",
        "пошлин",
        "долг",
        "заем",
        "финанс",
        "снабж",
        "стро",
        "порт",
        "tax",
        "treasury",
        "loan",
        "fund",
        "build",
        "supply",
    ),
    "people": (
        "народ",
        "хлеб",
        "голод",
        "помощ",
        "льгот",
        "амнист",
        "помил",
        "реформ",
        "послаб",
        "раздач",
        "people",
        "bread",
        "relief",
        "amnesty",
        "reform",
    ),
    "intrigue": (
        "тайн",
        "шпион",
        "донос",
        "заговор",
        "подкуп",
        "секрет",
        "слеж",
        "компромат",
        "агент",
        "spy",
        "secret",
        "plot",
        "blackmail",
    ),
    "diplomacy": (
        "посол",
        "союз",
        "договор",
        "переговор",
        "мир",
        "брак",
        "дань",
        "торгов",
        "границ",
        "диплом",
        "ally",
        "treaty",
        "peace",
        "trade",
        "border",
        "envoy",
    ),
    "harsh": (
        "казн",
        "конфиск",
        "арест",
        "запрет",
        "подав",
        "карат",
        "реквиз",
        "чистк",
        "пыт",
        "execution",
        "arrest",
        "ban",
        "purge",
        "confisc",
        "repress",
    ),
    "relief": (
        "амнист",
        "помил",
        "хлеб",
        "пособ",
        "помощ",
        "льгот",
        "снижен",
        "прост",
        "relief",
        "amnesty",
        "pardon",
        "aid",
        "reduce",
    ),
    "reform": (
        "реформ",
        "суд",
        "харти",
        "совет",
        "закон",
        "учрежд",
        "школ",
        "дорог",
        "reform",
        "charter",
        "law",
        "council",
        "school",
        "road",
    ),
}


def _decree_flags(decree: str) -> set[str]:
    lowered = decree.casefold()
    flags: set[str] = set()
    for flag, keywords in DECREE_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            flags.add(flag)
    return flags


def _low_severity(value: int) -> int:
    if value <= 25:
        return 3
    if value <= 40:
        return 2
    if value <= 55:
        return 1
    return 0


def _high_severity(value: int) -> int:
    if value >= 80:
        return 2
    if value >= 68:
        return 1
    return 0


def _merge_sentence(base: str, addition: str) -> str:
    base_clean = base.strip()
    addition_clean = addition.strip()
    if not addition_clean:
        return base_clean
    if not base_clean:
        return addition_clean
    if addition_clean.casefold() in base_clean.casefold():
        return base_clean
    return f"{base_clean} {addition_clean}".strip()


def _merge_unique(existing: list[str], additions: list[str], *, limit: int | None = None, additions_first: bool = False) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    ordered = list(additions) + list(existing) if additions_first else list(existing) + list(additions)
    for item in ordered:
        cleaned = str(item).strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        merged.append(cleaned)
        if limit is not None and len(merged) >= limit:
            break
    return merged


def _matter_intensity(item) -> int:
    return sum(abs(int(value)) for value in getattr(item, "stat_changes", {}).values())


def _top_context_matters(items, limit: int = 2) -> list:
    ordered = sorted(items, key=_matter_intensity, reverse=True)
    return ordered[:limit]


class GameEngine:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.fallback_director = CouncilDirector(MockStoryBackend())
        self.director = self._make_primary_director()
        self.npc_director = NpcDirector(self.director, self.fallback_director)

    def refresh_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.director = self._make_primary_director()
        self.npc_director = NpcDirector(self.director, self.fallback_director)

    @property
    def save_exists(self) -> bool:
        return self.settings.autosave_path.exists()

    @property
    def running_with_deepseek(self) -> bool:
        return self.settings.deepseek_enabled and self.director is not self.fallback_director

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

    def _agenda_from_snapshot(self, snapshot: AgendaSnapshot) -> TurnAgenda:
        return TurnAgenda(
            time_step=TIME_STEPS.get(snapshot.time_key, TIME_STEPS["month"]),
            start_date_iso=snapshot.start_date_iso,
            end_date_iso=snapshot.end_date_iso,
            season_key=snapshot.season_key,
            season_label=snapshot.season_label,
            audiences=[self._court_matter_from_snapshot(item) for item in snapshot.audiences],
            events=[self._court_matter_from_snapshot(item) for item in snapshot.events],
        )

    def _court_matter_from_snapshot(self, item: AgendaSnapshotMatter) -> CourtMatter:
        return CourtMatter(
            key=item.key,
            kind=item.kind,
            title=item.title,
            source=item.source,
            summary=item.summary,
            pressure_stat=item.pressure_stat,
            urgency=item.urgency,
            options=[
                MatterOption(
                    key=str(option.get("key", "")).strip(),
                    label=str(option.get("label", "")).strip(),
                    summary=str(option.get("summary", "")).strip(),
                    stat_changes=dict(option.get("stat_changes", {})) if isinstance(option, dict) else {},
                )
                for option in item.options
                if isinstance(option, dict)
            ],
        )

    def _snapshot_from_agenda(self, agenda: TurnAgenda) -> AgendaSnapshot:
        return AgendaSnapshot(
            time_key=agenda.time_step.key,
            start_date_iso=agenda.start_date_iso,
            end_date_iso=agenda.end_date_iso,
            season_key=agenda.season_key,
            season_label=agenda.season_label,
            fingerprint=self._agenda_fingerprint(agenda.time_step.key, agenda.start_date_iso),
            audiences=[self._snapshot_matter(item) for item in agenda.audiences],
            events=[self._snapshot_matter(item) for item in agenda.events],
        )

    def _snapshot_matter(self, item: CourtMatter) -> AgendaSnapshotMatter:
        return AgendaSnapshotMatter(
            key=item.key,
            kind=item.kind,
            title=item.title,
            source=item.source,
            summary=item.summary,
            pressure_stat=item.pressure_stat,
            urgency=item.urgency,
            options=[option.to_dict() for option in item.options],
        )

    def _agenda_fingerprint(self, time_key: str, start_date_iso: str) -> str:
        payload = {"time_key": time_key, "start_date_iso": start_date_iso}
        return hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()

    def _enrich_agenda(self, state: GameState, agenda: TurnAgenda) -> TurnAgenda:
        payload = self._generate_agenda_cards(state, agenda)
        if not payload:
            return agenda
        generated = {
            str(item.get("key", "")).strip(): item
            for item in payload
            if isinstance(item, dict) and str(item.get("key", "")).strip()
        }
        return TurnAgenda(
            time_step=agenda.time_step,
            start_date_iso=agenda.start_date_iso,
            end_date_iso=agenda.end_date_iso,
            season_key=agenda.season_key,
            season_label=agenda.season_label,
            audiences=[self._merge_generated_matter(item, generated.get(item.key)) for item in agenda.audiences],
            events=[self._merge_generated_matter(item, generated.get(item.key)) for item in agenda.events],
        )

    def _generate_agenda_cards(self, state: GameState, agenda: TurnAgenda) -> list[dict]:
        generator = getattr(self.director, "generate_agenda_cards", None)
        if not callable(generator):
            return []
        try:
            payload = generator(state, agenda)
        except DeepSeekRequestError:
            fallback = getattr(self.fallback_director, "generate_agenda_cards", None)
            if not callable(fallback):
                return []
            payload = fallback(state, agenda)
        return payload if isinstance(payload, list) else []

    def _merge_generated_matter(self, base: CourtMatter, generated: dict | None) -> CourtMatter:
        if not isinstance(generated, dict):
            return base
        options_raw = generated.get("options")
        if not isinstance(options_raw, list) or len(options_raw) != len(base.options):
            return base
        options_by_key = {
            str(item.get("key", "")).strip(): item
            for item in options_raw
            if isinstance(item, dict) and str(item.get("key", "")).strip()
        }
        merged_options: list[MatterOption] = []
        for option in base.options:
            generated_option = options_by_key.get(option.key)
            if not isinstance(generated_option, dict):
                return base
            merged_options.append(
                MatterOption(
                    key=option.key,
                    label=str(generated_option.get("label", "")).strip() or option.label,
                    summary=str(generated_option.get("summary", "")).strip() or option.summary,
                    stat_changes=dict(option.stat_changes),
                )
            )
        return CourtMatter(
            key=base.key,
            kind=base.kind,
            title=str(generated.get("title", "")).strip() or base.title,
            source=base.source,
            summary=str(generated.get("summary", "")).strip() or base.summary,
            pressure_stat=base.pressure_stat,
            urgency=base.urgency,
            options=merged_options,
        )

    def create_new_game(self, ruler: str, realm: str, premise: str) -> CampaignStartBundle:
        try:
            scenario, stats = self.director.bootstrap_world(ruler, realm, premise)
            used_fallback = False
            warning = None
        except DeepSeekRequestError:
            scenario, stats = self.fallback_director.bootstrap_world(ruler, realm, premise)
            used_fallback = True
            warning = (
                "DeepSeek не ответил корректно во время генерации мира. "
                "Кампания была создана через локальный mock-режим."
            )

        state = build_new_state(scenario, stats)
        state.npc_registry = seed_initial_npc_registry(scenario, stats)
        return CampaignStartBundle(state=state, used_fallback=used_fallback, warning=warning)

    def load_state(self, path: Path | None = None) -> GameState:
        target = path or self.settings.autosave_path
        raw = json.loads(target.read_text(encoding="utf-8"))
        return GameState.from_dict(raw)

    def save_state(self, state: GameState, path: Path | None = None) -> None:
        target = path or self.settings.autosave_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def play_turn(self, state: GameState, decree: str, context: TurnContext | None = None) -> TurnResultBundle:
        context, context_warning = self._refine_custom_context(state, decree, context)
        decree_for_model = decree
        try:
            reports = self.director.gather_advice(state, decree_for_model)
            resolution = self.director.resolve_turn(state, decree_for_model, reports)
            resolution = self._apply_context_effects(state, resolution, context)
            resolution = self._reinforce_resolution(state, decree_for_model, resolution)
            return TurnResultBundle(reports=reports, resolution=resolution, context=context, used_fallback=False, warning=context_warning)
        except DeepSeekRequestError:
            reports = self.fallback_director.gather_advice(state, decree_for_model)
            resolution = self.fallback_director.resolve_turn(state, decree_for_model, reports)
            resolution = self._apply_context_effects(state, resolution, context)
            resolution = self._reinforce_resolution(state, decree_for_model, resolution)
            warning = self._join_warnings(
                context_warning,
                "DeepSeek не смог завершить ход, поэтому последствия были просчитаны локальным mock-режимом.",
            )
            return TurnResultBundle(reports=reports, resolution=resolution, context=context, used_fallback=True, warning=warning)

    def chat_with_advisor(
        self,
        state: GameState,
        advisor_id: str,
        history: list[dict[str, str]],
        user_message: str,
    ) -> AdvisorChatBundle:
        try:
            reply = self.director.advisor_dialogue(state, advisor_id, history, user_message)
            return AdvisorChatBundle(advisor_id=advisor_id, reply=reply, used_fallback=False, warning=None)
        except DeepSeekRequestError:
            reply = self.fallback_director.advisor_dialogue(state, advisor_id, history, user_message)
            warning = (
                "DeepSeek не смог ответить в приватном разговоре, поэтому советник временно говорит через mock-режим."
            )
            return AdvisorChatBundle(advisor_id=advisor_id, reply=reply, used_fallback=True, warning=warning)

    def stream_chat_with_advisor(
        self,
        state: GameState,
        advisor_id: str,
        history: list[dict[str, str]],
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> AdvisorChatBundle:
        try:
            reply = self.director.stream_advisor_dialogue(state, advisor_id, history, user_message, on_delta)
            return AdvisorChatBundle(advisor_id=advisor_id, reply=reply, used_fallback=False, warning=None)
        except DeepSeekRequestError:
            reply = self.fallback_director.stream_advisor_dialogue(state, advisor_id, history, user_message, on_delta)
            warning = (
                "DeepSeek не смог ответить в приватном разговоре, поэтому советник временно говорит через mock-режим."
            )
            return AdvisorChatBundle(advisor_id=advisor_id, reply=reply, used_fallback=True, warning=warning)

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
        record.memory.conversation_log.extend(
            [
                {"role": "user", "content": user_message.strip()},
                {"role": "assistant", "content": reply},
            ]
        )
        record.state.last_seen_turn = state.turn
        return NpcChatBundle(npc_id=npc_id, reply=reply, used_fallback=False, warning=None)

    def stream_turn_journal(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
        resolution: TurnResolution,
        *,
        turn_number: int,
        on_delta: Callable[[str], None],
    ) -> TurnJournalBundle:
        try:
            content = self.director.stream_turn_journal(
                state,
                decree,
                reports,
                resolution,
                turn_number=turn_number,
                on_delta=on_delta,
            )
            return TurnJournalBundle(content=content, used_fallback=False, warning=None)
        except DeepSeekRequestError:
            content = self.fallback_director.stream_turn_journal(
                state,
                decree,
                reports,
                resolution,
                turn_number=turn_number,
                on_delta=on_delta,
            )
            warning = (
                "DeepSeek не смог вывести живую летопись хода, поэтому текст был собран через mock-режим."
            )
            return TurnJournalBundle(content=content, used_fallback=True, warning=warning)

    def _apply_context_effects(
        self,
        state: GameState,
        resolution: TurnResolution,
        context: TurnContext | None,
    ) -> TurnResolution:
        if context is None:
            return resolution

        combined = dict(resolution.stat_changes)
        for key, value in context.stat_changes.items():
            combined[key] = clamp(int(combined.get(key, 0)) + int(value), -12, 12)

        resolution.stat_changes = combined
        resolution.updated_stats = state.stats.apply(combined)
        start_date_text = format_game_date(context.start_date_iso)
        end_date_text = format_game_date(context.end_date_iso)
        audience_highlights = _top_context_matters(context.audiences, limit=2)
        event_highlights = _top_context_matters(context.events, limit=2)
        resolution.outcome_summary = _merge_sentence(
            resolution.outcome_summary,
            (
                f"{context.time_step.lead} с {start_date_text} по {end_date_text}, "
                f"и двор успел прожить через {len(context.audiences)} аудиенции "
                f"и {len(context.events)} события до того, как ваш главный указ закрепил общий итог."
            ),
        )
        if audience_highlights or event_highlights:
            highlight_parts: list[str] = []
            if audience_highlights:
                audience_titles = ", ".join(f"«{item.title}»" for item in audience_highlights)
                highlight_parts.append(f"аудиенции {audience_titles}")
            if event_highlights:
                event_titles = ", ".join(f"«{item.title}»" for item in event_highlights)
                highlight_parts.append(f"обязательные события {event_titles}")
            resolution.outcome_summary = _merge_sentence(
                resolution.outcome_summary,
                f"Сильнее всего общий тон срока задали {' и '.join(highlight_parts)}.",
            )

        if audience_highlights:
            resolution.world_news = _merge_unique(
                resolution.world_news,
                [
                    (
                        f"В дни с {start_date_text} по {end_date_text} аудиенция «{item.title}» "
                        f"заставила двор запомнить ваш выбор: {item.choice_summary.lower()}."
                    )
                    for item in audience_highlights
                ],
                limit=5,
                additions_first=True,
            )
        if event_highlights:
            resolution.world_news = _merge_unique(
                resolution.world_news,
                [
                    (
                        f"На фоне сезона «{context.season_label}» событие «{item.title}» "
                        f"уже изменило тон двора: {item.choice_summary.lower()}."
                    )
                    for item in event_highlights
                ],
                limit=5,
                additions_first=True,
            )

        resolution.private_reflection = _merge_sentence(
            resolution.private_reflection,
            (
                "Даже до большого указа мне пришлось выбирать, какие малые трещины трона "
                f"лечить этой {context.season_label.lower()}, а какие терпеть до худших времен."
            ),
        )
        if audience_highlights or event_highlights:
            named_matters = ", ".join(item.title for item in [*event_highlights, *audience_highlights][:3])
            resolution.private_reflection = _merge_sentence(
                resolution.private_reflection,
                f"Я слишком ясно запомнил, как дела {named_matters} меняли цену даже большого решения.",
            )
        if event_highlights:
            resolution.choices = _merge_unique(
                resolution.choices,
                [f"Вернуться к делу «{event_highlights[0].title}» и закрепить последствия до нового обострения."],
                limit=4,
                additions_first=True,
            )
        return resolution

    def _refine_custom_context(
        self,
        state: GameState,
        decree: str,
        context: TurnContext | None,
    ) -> tuple[TurnContext | None, str | None]:
        if context is None:
            return None, None
        custom_entries = [item for item in [*context.audiences, *context.events] if getattr(item, "is_custom", False) and item.custom_text]
        if not custom_entries:
            return context, None
        try:
            updates = self.director.evaluate_custom_matters(state, decree, context)
            self._apply_custom_matter_updates(context, decree, updates)
            return context, None
        except DeepSeekRequestError:
            try:
                updates = self.fallback_director.evaluate_custom_matters(state, decree, context)
                self._apply_custom_matter_updates(context, decree, updates)
            except Exception:
                context.refresh_compiled_instruction(decree)
            return context, "DeepSeek не смог отдельно уточнить ваши свободные ответы, поэтому их локальные последствия были оценены по упрощенной схеме."

    def _apply_custom_matter_updates(
        self,
        context: TurnContext,
        decree: str,
        updates: dict[str, dict],
    ) -> None:
        if not updates:
            context.refresh_compiled_instruction(decree)
            return
        for item in [*context.audiences, *context.events]:
            if not item.is_custom:
                continue
            update = updates.get(item.key)
            if not isinstance(update, dict):
                continue
            choice_label = str(update.get("choice_label", "")).strip()
            choice_summary = str(update.get("choice_summary", "")).strip()
            stat_changes = update.get("stat_changes")
            if choice_label:
                item.choice_label = choice_label
            if choice_summary:
                item.choice_summary = choice_summary
            if isinstance(stat_changes, dict):
                bounded: dict[str, int] = {}
                for key in STAT_LABELS:
                    raw_value = stat_changes.get(key, 0)
                    try:
                        bounded[key] = clamp(int(round(float(raw_value))), -4, 4)
                    except (TypeError, ValueError):
                        bounded[key] = 0
                item.stat_changes = bounded
        context.refresh_compiled_instruction(decree)

    def _join_warnings(self, *parts: str | None) -> str | None:
        cleaned = [part.strip() for part in parts if isinstance(part, str) and part.strip()]
        if not cleaned:
            return None
        return " ".join(cleaned)

    def _reinforce_resolution(
        self,
        state: GameState,
        decree: str,
        resolution: TurnResolution,
    ) -> TurnResolution:
        flags = _decree_flags(decree)
        stats = state.stats
        impacts = dict(resolution.stat_changes)
        world_news = list(resolution.world_news)
        crises = list(resolution.new_crises)
        choices = list(resolution.choices)
        outcome_notes: list[str] = []
        council_notes: list[str] = []
        world_notes: list[str] = []
        reflection_notes: list[str] = []

        def adjust(stat_key: str, delta: int) -> None:
            impacts[stat_key] = clamp(int(impacts.get(stat_key, 0)) + delta, -12, 12)

        def add_pressure_note(
            *,
            outcome: str | None = None,
            council: str | None = None,
            world: str | None = None,
            reflection: str | None = None,
            news: str | None = None,
            crisis: str | None = None,
            choice: str | None = None,
        ) -> None:
            if outcome:
                outcome_notes.append(outcome)
            if council:
                council_notes.append(council)
            if world:
                world_notes.append(world)
            if reflection:
                reflection_notes.append(reflection)
            if news:
                world_news.append(news)
            if crisis:
                crises.append(crisis)
            if choice:
                choices.append(choice)

        low_legitimacy = _low_severity(stats.legitimacy)
        low_treasury = _low_severity(stats.treasury)
        low_military = _low_severity(stats.military)
        low_people = _low_severity(stats.people)
        low_intrigue = _low_severity(stats.intrigue)
        low_diplomacy = _low_severity(stats.diplomacy)

        high_legitimacy = _high_severity(stats.legitimacy)
        high_treasury = _high_severity(stats.treasury)
        high_military = _high_severity(stats.military)
        high_people = _high_severity(stats.people)
        high_intrigue = _high_severity(stats.intrigue)
        high_diplomacy = _high_severity(stats.diplomacy)

        if low_intrigue and "intrigue" in flags:
            adjust("intrigue", -low_intrigue)
            adjust("legitimacy", -1)
            add_pressure_note(
                outcome="Тайная часть замысла вышла грубее и заметнее из-за слабой сети осведомителей.",
                council="Шпионмейстер был вынужден говорить прямее обычного: прикрыть такую операцию почти нечем.",
                world="Придворные слишком быстро поняли, что в тени у трона остались пустоты.",
                reflection="Я почувствовал, как плохо работает приказ, который должен был остаться невидимым.",
                news="Тайная канцелярия не смогла спрятать все следы операции.",
                crisis="Сеть осведомителей требует срочного восстановления.",
                choice="Укрепить тайную канцелярию и заново собрать верных осведомителей.",
            )

        if high_intrigue:
            council_notes.append("Высокие интриги сделали совет осторожнее: даже полезная правда дошла до вас не целиком.")
            world_news = _merge_unique(
                world_news,
                ["Двор разносит сразу несколько версий ваших намерений, и каждая выгодна чьей-то фракции."],
                limit=5,
            )
            if "intrigue" in flags:
                adjust("intrigue", high_intrigue)
                add_pressure_note(
                    outcome="Густая сеть теней помогла приказу пройти там, где открытая власть споткнулась бы.",
                    reflection="Я знал, что в этот раз мной работали не только законы, но и страх невидимой руки.",
                )
            elif low_legitimacy:
                adjust("legitimacy", -1)

        if low_legitimacy and flags.intersection({"harsh", "finance", "intrigue", "force"}):
            adjust("legitimacy", -low_legitimacy)
            if "intrigue" in flags:
                adjust("intrigue", 1)
            add_pressure_note(
                outcome="Шаткая легитимность заставила людей спорить не только о приказе, но и о вашем праве его отдавать.",
                council="Даже союзники говорили с оглядкой: при слабой легитимности никто не хочет тонуть вместе с троном.",
                world="Каждая жесткая мера теперь звучит для провинций как испытание вашего мандата на власть.",
                reflection="Я снова увидел, что сила указа измеряется не сургучом, а верой в мой трон.",
                news="Юристы, жрецы и вельможи по-разному толкуют пределы вашей власти.",
                crisis="Спор о законности вашего курса раскалывает элиты и города.",
                choice="Собрать публичный совет и заново укрепить право трона говорить от имени державы.",
            )

        if high_legitimacy and flags.intersection({"reform", "diplomacy", "people", "relief"}):
            adjust("legitimacy", high_legitimacy)
            adjust("people", 1)
            add_pressure_note(
                outcome="Высокая легитимность позволила превратить уступку в проявление силы, а не слабости.",
                world="Даже недовольные дома были вынуждены признать, что указ опирается на власть, а не на случай.",
            )

        if low_treasury and flags.intersection({"finance", "force", "reform"}):
            adjust("treasury", -low_treasury)
            if "force" in flags:
                adjust("military", -1)
            if "finance" in flags or "harsh" in flags:
                adjust("people", -1)
            add_pressure_note(
                outcome="Слабая казна сделала цену указа выше, чем обещали в зале совета.",
                council="Казначей считал не выгоду замысла, а то, сколько еще дней продержатся запасы и кредиторы.",
                world="Поставщики, сборщики податей и провинциальные склады отреагировали быстрее, чем успели остыть печати на указе.",
                reflection="Я услышал под словами советников скрип пустеющих сундуков.",
                news="Казначейство предупреждает о дорогих займах, задержках жалованья и жестком рынке снабжения.",
                crisis="Казна трещит под новыми обязательствами и риском перебоев снабжения.",
                choice="Срезать расходы двора и найти быстрый источник дохода, пока казна не задушила сам приказ.",
            )

        if high_treasury and flags.intersection({"finance", "force", "reform"}):
            adjust("treasury", high_treasury)
            add_pressure_note(
                outcome="Полные резервы смягчили удар цены и дали вашему решению больше воздуха.",
                world="Торговые дома и подрядчики подчинились быстрее, когда увидели, что у трона есть чем платить.",
            )

        if low_military and flags.intersection({"force", "harsh"}):
            adjust("military", -low_military)
            adjust("legitimacy", -1)
            add_pressure_note(
                outcome="Слабая армия не позволила приказу звучать так грозно, как вы рассчитывали.",
                council="Маршал видел в указе не только волю трона, но и слишком тонкую линию гарнизонов.",
                world="Границы и гарнизоны почувствовали, что на них навесили больше страха, чем реальной силы.",
                reflection="Я понял, что угрозу легко произнести и куда труднее подкрепить строем и железом.",
                news="Гарнизоны жалуются на растянутые цепочки снабжения и нехватку опытных командиров.",
                crisis="Пограничные силы надорваны и больше не внушают прежний страх.",
                choice="Перестроить гарнизоны и восстановить боеспособность до следующего жесткого шага.",
            )

        if high_military and "force" in flags:
            adjust("military", high_military)
            adjust("legitimacy", 1)
            add_pressure_note(
                outcome="Сильная армия придала указу вес: приказ прозвучал как обещание действия, а не как пустая угроза.",
                world="Соседи и мятежные дома считывают вашу волю через строй, а не только через слухи.",
            )

        if low_people and flags.intersection({"force", "finance", "harsh"}):
            adjust("people", -(low_people + 1))
            adjust("legitimacy", -1)
            add_pressure_note(
                outcome="Изможденный народ принял этот шаг тяжелее обычного и начал платить не только серебром, но и терпением.",
                council="Канцлер видел в указе риск не мгновенного бунта, а медленного отказа людей верить двору.",
                world="Городские рынки, очереди за хлебом и провинциальные старосты первыми показали цену этого решения.",
                reflection="Я почувствовал, как легко добрать последнее с тех, у кого уже нечего брать.",
                news="В столице и провинциях растет усталость от поборов, повинностей и жестких приказов.",
                crisis="Народное терпение истончилось до опасного предела.",
                choice="Смягчить давление на города и деревни, пока недовольство не стало организованным.",
            )

        if high_people and flags.intersection({"people", "relief", "reform"}):
            adjust("people", high_people)
            adjust("legitimacy", 1)
            add_pressure_note(
                outcome="Поддержка людей помогла указу пустить корни быстрее, чем ожидал даже двор.",
                world="Города и общины восприняли шаг как долгожданный знак, а не как очередную игру знати.",
            )

        if low_diplomacy and "diplomacy" in flags:
            adjust("diplomacy", -low_diplomacy)
            adjust("legitimacy", -1)
            add_pressure_note(
                outcome="Слабая дипломатия превратила переговорный жест в торг на чужих условиях.",
                council="Послы и канцлер слышали в чужих улыбках не уважение, а попытку купить время за ваш счет.",
                world="Соседи почувствовали нехватку связей и поддержки при дворе послов.",
                reflection="Я увидел, как дорог бывает мир, если на столе не хватает уважения к вашей стороне.",
                news="Посольства отвечают осторожно и закладывают в договоры слишком дорогие уступки.",
                crisis="Внешние дворы пользуются вашей дипломатической слабостью.",
                choice="Срочно укрепить союзников, посольства и каналы переговоров перед новой сделкой.",
            )

        if high_diplomacy and "diplomacy" in flags:
            adjust("diplomacy", high_diplomacy)
            adjust("treasury", 1)
            add_pressure_note(
                outcome="Сильная дипломатия дала вам пространство для выгоды, а не только для уступок.",
                world="Послы смогли превратить ваш жест в сигнал силы и выгодного расчета.",
            )

        weakest = sorted(stats.to_dict().items(), key=lambda item: item[1])[:2]
        if weakest:
            weakest_names = ", ".join(STAT_LABELS[key] for key, _value in weakest)
            reflection_notes.append(f"Слабые места державы сейчас слишком ясны: {weakest_names.lower()} уже диктуют цену почти каждому решению.")

        resolution.stat_changes = {key: clamp(int(impacts.get(key, 0)), -12, 12) for key in impacts}
        resolution.updated_stats = state.stats.apply(resolution.stat_changes)
        resolution.outcome_summary = _merge_sentence(resolution.outcome_summary, " ".join(outcome_notes))
        resolution.council_echo = _merge_sentence(resolution.council_echo, " ".join(council_notes))
        resolution.updated_world_state = _merge_sentence(resolution.updated_world_state, " ".join(world_notes))
        resolution.private_reflection = _merge_sentence(resolution.private_reflection, " ".join(reflection_notes))
        resolution.world_news = _merge_unique(world_news, [], limit=5)
        resolution.new_crises = _merge_unique(resolution.new_crises, crises, limit=3, additions_first=True)
        resolution.choices = _merge_unique(resolution.choices, choices, limit=4)
        return resolution

    def _make_primary_director(self) -> CouncilDirector:
        if not self.settings.deepseek_enabled:
            return self.fallback_director
        try:
            return CouncilDirector(DeepSeekStoryBackend(self.settings))
        except DeepSeekRequestError:
            return self.fallback_director


def format_stats_line(stats: RealmStats) -> str:
    labels = {
        "legitimacy": "Легитимность",
        "treasury": "Казна",
        "military": "Армия",
        "people": "Народ",
        "intrigue": "Тайные игры",
        "diplomacy": "Дипломатия",
    }
    return " | ".join(f"{labels[key]} {stats.to_dict()[key]:>3}" for key in labels)
