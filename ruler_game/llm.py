from __future__ import annotations

import json
import random
from typing import Callable, Protocol

from ruler_game.config import Settings
from ruler_game.court import TurnAgenda, TurnContext
from ruler_game.models import (
    STAT_KEYS,
    AdvisorReport,
    AdvisorSpec,
    GameState,
    RealmStats,
    Scenario,
    TurnResolution,
    as_clean_text_list,
    clamp,
)
from ruler_game.prompts import (
    agenda_generation_system_prompt,
    agenda_generation_user_prompt,
    advisor_dialogue_history_messages,
    advisor_dialogue_system_prompt,
    advisor_system_prompt,
    advisor_user_prompt,
    bootstrap_system_prompt,
    bootstrap_user_prompt,
    custom_matter_assessment_system_prompt,
    custom_matter_assessment_user_prompt,
    npc_creation_system_prompt,
    npc_creation_user_prompt,
    npc_dialogue_system_prompt,
    resolution_system_prompt,
    resolution_user_prompt,
    turn_journal_system_prompt,
    turn_journal_user_prompt,
)


class StoryBackend(Protocol):
    def bootstrap_world(self, ruler_name: str, realm_name: str, premise: str) -> tuple[Scenario, RealmStats]:
        ...

    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        ...

    def advisor_report(self, spec: AdvisorSpec, state: GameState, decree: str) -> AdvisorReport:
        ...

    def advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
    ) -> str:
        ...

    def stream_advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        ...

    def npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
    ) -> str:
        ...

    def stream_npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        ...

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
        ...

    def resolve_turn(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
    ) -> TurnResolution:
        ...

    def evaluate_custom_matters(
        self,
        state: GameState,
        decree: str,
        context: TurnContext,
    ) -> dict[str, dict]:
        ...

    def generate_agenda_cards(
        self,
        state: GameState,
        agenda: TurnAgenda,
    ) -> list[dict]:
        ...


class DeepSeekRequestError(RuntimeError):
    """Raised when the DeepSeek API fails or returns invalid data."""


class DeepSeekStoryBackend:
    def __init__(self, settings: Settings):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise DeepSeekRequestError(
                "Пакет openai не установлен. Сначала установите зависимости."
            ) from exc

        if not settings.api_key:
            raise DeepSeekRequestError("Не найден DEEPSEEK_API_KEY.")

        self.settings = settings
        self.client = OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            timeout=settings.request_timeout,
        )

    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        return self._json_request(
            model=self.settings.council_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=npc_creation_system_prompt(self.settings.language),
            user_prompt=npc_creation_user_prompt(realm_name, world_state, role_hint),
            max_tokens=1400,
        )

    def bootstrap_world(
        self,
        ruler_name: str,
        realm_name: str,
        premise: str,
    ) -> tuple[Scenario, RealmStats]:
        raw = self._json_request(
            model=self.settings.bootstrap_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=bootstrap_system_prompt(self.settings.language),
            user_prompt=bootstrap_user_prompt(ruler_name, realm_name, premise),
            max_tokens=1400,
        )
        scenario = Scenario(
            title=str(raw.get("title", f"Хроники державы {realm_name}")).strip()
            or f"Хроники державы {realm_name}",
            ruler_name=ruler_name,
            ruler_title=str(raw.get("ruler_title", "Правитель")).strip() or "Правитель",
            realm_name=realm_name,
            era=str(raw.get("era", "Смутная эпоха")).strip() or "Смутная эпоха",
            premise=premise,
            opening_scene=str(raw.get("opening_scene", "")).strip()
            or "Я вошел в зал, где каждая тень уже решала мою судьбу раньше меня.",
            world_state=str(raw.get("world_state", "")).strip()
            or "Мир дрожит на грани новой переделки власти.",
            active_crises=as_clean_text_list(
                raw.get("active_crises"),
                [
                    "Провинциальные элиты сомневаются в вашей силе.",
                    "Соседнее государство проверяет границы на прочность.",
                    "Казна истощена прежними обещаниями.",
                ],
            ),
            opening_choices=as_clean_text_list(
                raw.get("opening_choices"),
                [
                    "Созвать совет и переписать порядок налогов.",
                    "Провести смотр войск на тревожной границе.",
                    "Начать скрытую чистку двора.",
                ],
            ),
        )
        stats = RealmStats.from_dict(raw.get("stats", {}))
        return scenario, stats

    def advisor_report(self, spec: AdvisorSpec, state: GameState, decree: str) -> AdvisorReport:
        raw = self._json_request(
            model=self.settings.council_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=advisor_system_prompt(spec, self.settings.language),
            user_prompt=advisor_user_prompt(spec, state, decree),
            max_tokens=900,
        )
        return AdvisorReport.from_dict(raw, spec)

    def advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
    ) -> str:
        fallback_model = self.settings.primary_model
        if fallback_model == self.settings.council_model:
            fallback_model = self.settings.json_fallback_model
        messages = [
            {"role": "system", "content": advisor_dialogue_system_prompt(spec, self.settings.language, state)},
            *advisor_dialogue_history_messages(history),
            {"role": "user", "content": user_message.strip()},
        ]
        return self._text_request(
            model=self.settings.council_model,
            fallback_model=fallback_model,
            messages=messages,
            max_tokens=900,
        )

    def stream_advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        fallback_model = self.settings.stream_model
        if fallback_model == self.settings.council_model:
            fallback_model = self.settings.json_fallback_model
        messages = [
            {"role": "system", "content": advisor_dialogue_system_prompt(spec, self.settings.language, state)},
            *advisor_dialogue_history_messages(history),
            {"role": "user", "content": user_message.strip()},
        ]
        return self._stream_text_request(
            model=self.settings.stream_model,
            fallback_model=fallback_model,
            messages=messages,
            max_tokens=1000,
            on_delta=on_delta,
        )

    def npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
    ) -> str:
        fallback_model = self.settings.primary_model
        if fallback_model == self.settings.council_model:
            fallback_model = self.settings.json_fallback_model
        messages = [
            {"role": "system", "content": npc_dialogue_system_prompt(self.settings.language, npc_summary, state)},
            {"role": "user", "content": user_message.strip()},
        ]
        return self._text_request(
            model=self.settings.council_model,
            fallback_model=fallback_model,
            messages=messages,
            max_tokens=800,
        )

    def stream_npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        fallback_model = self.settings.stream_model
        if fallback_model == self.settings.council_model:
            fallback_model = self.settings.json_fallback_model
        messages = [
            {"role": "system", "content": npc_dialogue_system_prompt(self.settings.language, npc_summary, state)},
            {"role": "user", "content": user_message.strip()},
        ]
        return self._stream_text_request(
            model=self.settings.stream_model,
            fallback_model=fallback_model,
            messages=messages,
            max_tokens=900,
            on_delta=on_delta,
        )

    def resolve_turn(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
    ) -> TurnResolution:
        raw = self._json_request(
            model=self.settings.primary_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=resolution_system_prompt(self.settings.language),
            user_prompt=resolution_user_prompt(state, decree, reports),
            max_tokens=1700,
        )
        resolution = TurnResolution.from_dict(raw, state.stats)
        if resolution.updated_stats.to_dict() == RealmStats().to_dict() and state.stats.to_dict() != RealmStats().to_dict():
            resolution.updated_stats = state.stats.apply(resolution.stat_changes)
        return resolution

    def evaluate_custom_matters(
        self,
        state: GameState,
        decree: str,
        context: TurnContext,
    ) -> dict[str, dict]:
        raw = self._json_request(
            model=self.settings.primary_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=custom_matter_assessment_system_prompt(self.settings.language),
            user_prompt=custom_matter_assessment_user_prompt(state, decree, context),
            max_tokens=1200,
        )
        updates: dict[str, dict] = {}
        matters = raw.get("matters", [])
        if not isinstance(matters, list):
            return updates
        for item in matters:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key", "")).strip()
            if not key:
                continue
            updates[key] = {
                "choice_label": str(item.get("choice_label", "Свой ответ")).strip() or "Свой ответ",
                "choice_summary": str(item.get("choice_summary", "")).strip(),
                "stat_changes": _bounded_delta_map(item.get("stat_changes"), limit=4),
            }
        return updates

    def generate_agenda_cards(
        self,
        state: GameState,
        agenda: TurnAgenda,
    ) -> list[dict]:
        raw = self._json_request(
            model=self.settings.council_model,
            fallback_model=self.settings.json_fallback_model,
            system_prompt=agenda_generation_system_prompt(self.settings.language),
            user_prompt=agenda_generation_user_prompt(state, agenda),
            max_tokens=1800,
        )
        matters = raw.get("matters", [])
        return matters if isinstance(matters, list) else []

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
        fallback_model = self.settings.council_model
        if fallback_model == self.settings.stream_model:
            fallback_model = self.settings.json_fallback_model
        messages = [
            {"role": "system", "content": turn_journal_system_prompt(self.settings.language)},
            {
                "role": "user",
                "content": turn_journal_user_prompt(
                    state,
                    decree,
                    reports,
                    resolution.to_dict(),
                    turn_number=turn_number,
                ),
            },
        ]
        return self._stream_text_request(
            model=self.settings.stream_model,
            fallback_model=fallback_model,
            messages=messages,
            max_tokens=1500,
            on_delta=on_delta,
        )

    def _json_request(
        self,
        *,
        model: str,
        fallback_model: str | None,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> dict:
        candidates = [model]
        if fallback_model and fallback_model not in candidates:
            candidates.append(fallback_model)

        errors: list[str] = []
        for candidate in candidates:
            try:
                content = self._request_content(
                    model=candidate,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_tokens=max_tokens,
                )
                return self._parse_json_content(content)
            except Exception as exc:  # pragma: no cover - network / API dependent
                errors.append(f"{candidate}: {self._format_error(exc)}")

        message = "DeepSeek не смог вернуть корректный JSON-ответ: " + " | ".join(errors)
        raise DeepSeekRequestError(message)

    def _text_request(
        self,
        *,
        model: str,
        fallback_model: str | None,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> str:
        candidates = [model]
        if fallback_model and fallback_model not in candidates:
            candidates.append(fallback_model)

        errors: list[str] = []
        for candidate in candidates:
            try:
                return self._request_messages_content(
                    model=candidate,
                    messages=messages,
                    max_tokens=max_tokens,
                    json_mode=False,
                )
            except Exception as exc:  # pragma: no cover - network / API dependent
                errors.append(f"{candidate}: {self._format_error(exc)}")

        message = "DeepSeek не смог вернуть текстовый ответ: " + " | ".join(errors)
        raise DeepSeekRequestError(message)

    def _stream_text_request(
        self,
        *,
        model: str,
        fallback_model: str | None,
        messages: list[dict[str, str]],
        max_tokens: int,
        on_delta: Callable[[str], None],
    ) -> str:
        candidates = [model]
        if fallback_model and fallback_model not in candidates:
            candidates.append(fallback_model)

        errors: list[str] = []
        for candidate in candidates:
            emitted_any = False

            def wrapped_delta(chunk: str) -> None:
                nonlocal emitted_any
                emitted_any = True
                on_delta(chunk)

            try:
                return self._request_messages_content(
                    model=candidate,
                    messages=messages,
                    max_tokens=max_tokens,
                    json_mode=False,
                    on_delta=wrapped_delta,
                )
            except Exception as exc:  # pragma: no cover - network / API dependent
                if emitted_any:
                    raise DeepSeekRequestError(
                        f"DeepSeek прервал потоковый ответ после начала генерации: {self._format_error(exc)}"
                    ) from exc
                errors.append(f"{candidate}: {self._format_error(exc)}")

        message = "DeepSeek не смог запустить потоковый текстовый ответ: " + " | ".join(errors)
        raise DeepSeekRequestError(message)

    def _request_content(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return self._request_messages_content(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            json_mode=True,
        )

    def _request_messages_content(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        json_mode: bool,
        on_delta: Callable[[str], None] | None = None,
    ) -> str:
        last_error: Exception | None = None
        for _ in range(self.settings.request_retries):
            try:
                content = self._stream_content(
                    model=model,
                    messages=messages,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    on_delta=on_delta,
                )
                if not content:
                    raise ValueError("DeepSeek returned an empty final answer.")
                return content
            except Exception as exc:  # pragma: no cover - network / API dependent
                last_error = exc
        detail = self._format_error(last_error)
        message = f"DeepSeek request failed: {detail}"
        raise DeepSeekRequestError(message) from last_error

    def _stream_content(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        json_mode: bool,
        on_delta: Callable[[str], None] | None,
    ) -> str:
        request_kwargs = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if json_mode:
            request_kwargs["response_format"] = {"type": "json_object"}
        response = self.client.chat.completions.create(**request_kwargs)
        content_parts: list[str] = []
        saw_reasoning = False
        for chunk in response:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            reasoning = getattr(delta, "reasoning_content", None)
            content = getattr(delta, "content", None)
            if reasoning:
                saw_reasoning = True
            if content:
                content_parts.append(content)
                if on_delta is not None and not json_mode:
                    on_delta(content)
        final_content = "".join(content_parts).strip()
        if not final_content and saw_reasoning:
            raise ValueError(
                "Reasoning model exhausted output on internal thinking and did not emit a final answer."
            )
        return final_content

    def _parse_json_content(self, content: str) -> dict:
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(content[start : end + 1])
            raise

    def _format_error(self, error: Exception | None) -> str:
        if error is None:
            return "неизвестная ошибка"
        text = str(error).strip()
        if text:
            return text
        return error.__class__.__name__


class MockStoryBackend:
    def __init__(self, seed: int = 42):
        self.random = random.Random(seed)

    def generate_npc_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        first_names = ["Lysander", "Mira", "Seren", "Corvin", "Iria", "Talos"]
        surnames = ["of Oris", "Vale", "Damar", "Sel", "Kareth", "Thorne"]
        origin_regions = ["River March", "Ash Frontier", "Southern Port", "Monastery Vale"]
        factions = ["Amber Court", "River Guilds", "Border League", "Cathedral Chapter"]
        speech_styles = [
            "Measured and ceremonious.",
            "Soft-spoken and dangerous.",
            "Brisk and practical.",
            "Warm, precise, and too observant.",
        ]
        temperaments = [
            "Patient, cold, observant.",
            "Restless, charming, opportunistic.",
            "Severe and disciplined.",
            "Calm until crossed.",
        ]
        ambitions = [
            "Secure a river pact.",
            "Expand guild influence.",
            "Bind the throne to a favor.",
            "Win tariff concessions.",
        ]
        fears = [
            "Open humiliation.",
            "Loss of patronage.",
            "Being stranded abroad.",
            "Becoming politically useless.",
        ]
        pressure_methods = ["Ceremony", "Debt", "Delay", "Rumor", "Favor trading"]
        appearance = {
            "age_impression": self.random.choice(["around thirty", "around forty", "past fifty"]),
            "build": self.random.choice(["lean", "broad-shouldered", "thin and severe"]),
            "posture": self.random.choice(
                ["upright military posture", "careful court poise", "merchant's guarded ease"]
            ),
            "face": self.random.choice(
                [
                    "narrow face with severe cheekbones",
                    "round face with calculating eyes",
                    "lined face that never fully softens",
                ]
            ),
            "eyes": self.random.choice(["grey watchful eyes", "dark hooded eyes", "pale steady eyes"]),
            "hair": self.random.choice(
                ["dark hair combed straight back", "silver hair under a traveling hood", "close-cropped black hair"]
            ),
            "skin": self.random.choice(["weathered olive skin", "pale court-kept skin", "sun-marked skin from the roads"]),
            "clothing": self.random.choice(
                [
                    "formal ambassadorial coat with river-silk trim",
                    "layered trade robes cut for travel and display",
                    "tailored court silks with understated house colors",
                ]
            ),
            "status_markers": [self.random.choice(["amber signet", "sealed diplomatic sash", "abbey seal"])],
            "distinctive_features": [self.random.choice(["thin scar at the jaw", "habit of never blinking first"])],
            "mannerisms": [self.random.choice(["taps two fingers before answering", "smooths a sleeve when buying time"])],
            "visual_summary": (
                f"A politically dangerous {role_hint.lower()} whose presence suggests that {world_state[:50].rstrip('.')}."
            ),
        }
        return {
            "full_name": f"{self.random.choice(first_names)} {self.random.choice(surnames)}",
            "origin_realm": self.random.choice([realm_name, "Oris", "Velas", "Ilyr"]),
            "origin_region": self.random.choice(origin_regions),
            "role": role_hint.strip() or "Courtier",
            "faction": self.random.choice(factions),
            "speech_style": self.random.choice(speech_styles),
            "temperament": self.random.choice(temperaments),
            "ambitions": [self.random.choice(ambitions)],
            "fears": [self.random.choice(fears)],
            "pressure_methods": self.random.sample(pressure_methods, k=2),
            "risk_tolerance": self.random.choice(["low", "medium", "high"]),
            "planning_horizon": self.random.choice(["short", "medium", "long"]),
            "moral_flexibility": self.random.choice(["low", "medium", "high"]),
            "appearance": appearance,
        }

    def bootstrap_world(
        self,
        ruler_name: str,
        realm_name: str,
        premise: str,
    ) -> tuple[Scenario, RealmStats]:
        scenario = Scenario(
            title=f"Трон над трещинами: {realm_name}",
            ruler_name=ruler_name,
            ruler_title="Верховный правитель",
            realm_name=realm_name,
            era="Переломный век",
            premise=premise,
            opening_scene=(
                f"Я вошел в ночной зал аудиенций {realm_name}, и свечи в бронзовых чашах"
                f" дрогнули так, будто двор уже знал то, чего не знал я. У моих сапог"
                f" еще хранилась дорожная пыль инспекции, а на столе лежали три"
                f" неразорванные печати: от армии, от казначейства и от тайной канцелярии."
                f" Из коридора тянуло холодом, пахло мокрым камнем и воском. Каждая"
                f" минута промедления обещала кому-то смелость, кому-то голод, а кому-то"
                f" заговор. Мне досталось государство, которое еще держится, но уже"
                f" привыкло ждать слабости в каждом приказе."
            ),
            world_state=(
                f"{realm_name} стоит между внутренним износом и внешним давлением."
                f" Двор фрагментирован, провинции считают монеты лучше столицы, а соседи"
                f" проверяют, насколько тверда новая рука на троне. Основа замысла:"
                f" {premise}"
            ),
            active_crises=[
                "Провинциальные наместники торгуются за верность.",
                "Граница гудит слухами о чужой мобилизации.",
                "Казна выдержит лишь несколько дорогих ошибок.",
            ],
            opening_choices=[
                "Подавить мятежные кланы показательной реформой.",
                "Укрепить войска и провести жесткий смотр границ.",
                "Запустить скрытую чистку двора и сети доносчиков.",
            ],
        )
        stats = RealmStats(
            legitimacy=56,
            treasury=48,
            military=54,
            people=51,
            intrigue=58,
            diplomacy=44,
        )
        return scenario, stats

    def advisor_report(self, spec: AdvisorSpec, state: GameState, decree: str) -> AdvisorReport:
        keyword_effects, tags = self._keyword_profile(decree)
        filtered = {key: keyword_effects.get(key, 0) for key in STAT_KEYS}
        focus_bonus = 0
        focused_signals = [filtered[key] for key in spec.focus_stats]
        score = sum(focused_signals)
        if score >= 4:
            stance = "support"
            headline = "Можно обратить кризис себе на пользу"
        elif score <= -4:
            stance = "oppose"
            headline = "Цена указа может оказаться выше выгоды"
        else:
            stance = "warn"
            headline = "Замысел силен, но просит точной настройки"

        if any("тайн" in tag for tag in tags) and spec.identifier == "spymaster":
            focus_bonus = 3
        if any("арм" in tag for tag in tags) and spec.identifier == "marshal":
            focus_bonus = 3
        if any("казн" in tag for tag in tags) and spec.identifier == "treasurer":
            focus_bonus = 3
        if any("реформ" in tag for tag in tags) and spec.identifier == "chancellor":
            focus_bonus = 3

        predicted = {}
        for key in STAT_KEYS:
            base = filtered[key]
            if key in spec.focus_stats:
                base += focus_bonus if base >= 0 else -focus_bonus
            predicted[key] = clamp(base, -10, 10)

        opportunities = self._opportunities_for(spec)
        risks = self._risks_for(spec, state)
        urgency = clamp(4 + abs(score) + focus_bonus // 2, 1, 10)
        summary = (
            f"{spec.display_name} оценивает указ через призму своей должности."
            f" Он видит в нем {self._stance_phrase(stance)} и советует помнить,"
            f" что власть редко платит только один раз."
        )
        recommendation = self._recommendation_for(spec)
        return AdvisorReport(
            agent_id=spec.identifier,
            display_name=spec.display_name,
            title=spec.title,
            headline=headline,
            stance=stance,
            summary=summary,
            opportunities=opportunities,
            risks=risks,
            recommendation=recommendation,
            urgency=urgency,
            predicted_impacts=predicted,
        )

    def advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
    ) -> str:
        strongest_crisis = state.active_crises[0] if state.active_crises else "ситуация еще не оформилась в явный кризис"
        weakest_stat = min(state.stats.to_dict().items(), key=lambda item: item[1])[0]
        weakest_label = {
            "legitimacy": "легитимность",
            "treasury": "казна",
            "military": "армия",
            "people": "народ",
            "intrigue": "тайные сети",
            "diplomacy": "дипломатия",
        }.get(weakest_stat, "опора трона")
        user_text = " ".join(user_message.strip().split())
        opening = self._mock_dialogue_opening(spec)
        recommendation = self._recommendation_for(spec)
        return (
            f"{opening}\n\n"
            f"Сейчас я бы держал в уме одно: {strongest_crisis.lower()}.\n\n"
            f"Из вашего вопроса я слышу следующее: «{user_text}».\n"
            f"Мой совет: {recommendation}\n\n"
            f"И предупреждение тоже будет прямым. Наше самое слабое место сейчас, по моему счету, это {weakest_label}. "
            f"Если действовать резко и не закрепить второй ход, противники очень быстро почувствуют щель."
        )

    def stream_advisor_dialogue(
        self,
        spec: AdvisorSpec,
        state: GameState,
        history: list[dict[str, str]],
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        reply = self.advisor_dialogue(spec, state, history, user_message)
        for chunk_start in range(0, len(reply), 40):
            on_delta(reply[chunk_start : chunk_start + 40])
        return reply

    def npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
    ) -> str:
        del state
        full_name = str(npc_summary.get("full_name", "Unknown")).strip() or "Unknown"
        role = str(npc_summary.get("role", "courtier")).strip() or "courtier"
        speech_style = str(npc_summary.get("speech_style", "")).strip()
        goal = str(npc_summary.get("goal", "")).strip()
        question = " ".join(user_message.strip().split())
        lead = speech_style if speech_style else "Measured and careful."
        goal_line = f"Моя цель здесь проста: {goal}" if goal else "Я не приезжаю без расчета."
        return (
            f"{full_name} отвечает без спешки. {lead}\n\n"
            f"Я здесь как {role.lower()}, а не как праздный гость. {goal_line}\n\n"
            f"Вы спросили: «{question}». Я хочу, чтобы этот визит изменил равновесие сил в мою пользу, "
            f"и я предпочел бы, чтобы это случилось при вашем участии, а не вопреки вам."
        )

    def stream_npc_dialogue(
        self,
        state: GameState,
        npc_summary: dict,
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        reply = self.npc_dialogue(state, npc_summary, user_message)
        for chunk_start in range(0, len(reply), 40):
            on_delta(reply[chunk_start : chunk_start + 40])
        return reply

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
        journal = "\n\n".join(
            [
                f"Ход {turn_number}: {resolution.title}",
                f"Ваш указ: {decree}",
                resolution.scene,
                f"Эхо совета: {resolution.council_echo}",
                f"Итог: {resolution.outcome_summary}",
                "Следующие ходы:\n" + "\n".join(f"- {item}" for item in resolution.choices),
            ]
        )
        for chunk_start in range(0, len(journal), 40):
            on_delta(journal[chunk_start : chunk_start + 40])
        return journal

    def resolve_turn(
        self,
        state: GameState,
        decree: str,
        reports: list[AdvisorReport],
    ) -> TurnResolution:
        combined = {key: 0 for key in STAT_KEYS}
        for report in reports:
            for key in STAT_KEYS:
                combined[key] += report.predicted_impacts.get(key, 0)
        deltas = {
            key: clamp(int(round(combined[key] / max(1, len(reports))) + self.random.randint(-1, 1)), -10, 10)
            for key in STAT_KEYS
        }
        updated_stats = state.stats.apply(deltas)
        new_crises = self._next_crises(state.active_crises, updated_stats)
        decree_short = decree.strip().split(".")[0][:70] or "Мой указ"
        strongest_agent = max(reports, key=lambda item: item.urgency)
        scene = (
            f"Я произнес указ вслух, и в зале стало так тихо, будто камень под ногами"
            f" тоже ждал моей ошибки. Слова о том, что нужно {decree_short},"
            f" разошлись по рядам советников быстрее, чем шепот слуг у дверей."
            f" {strongest_agent.display_name} первым уловил, где эта воля ударит сильнее"
            f" всего, и именно по его лицу я понял, какую цену придется заплатить уже"
            f" завтра. Пока писцы сушили чернила на копиях приказа, двор мерил меня"
            f" взглядами: одни искали в моем решении силу, другие примеряли к нему"
            f" собственную выгоду. Я почувствовал, как государство снова стало не картой,"
            f" а телом, в котором каждый нерв отзывается на власть по-своему."
        )
        council_echo = (
            f"Совет раскололся между осторожностью и нажимом, но особенно настойчиво"
            f" звучал голос {strongest_agent.display_name}."
        )
        outcome_summary = (
            f"Указ изменил расстановку сил вокруг трона. Немедленная выгода заметна,"
            f" но вместе с ней выросла и цена следующего шага."
        )
        world_news = [
            f"Столица обсуждает приказ: {decree_short}.",
            f"Провинции реагируют через старые обиды и новые ожидания.",
            f"Во дворце усилился интерес к тем, кто окажется рядом с вашим решением.",
        ]
        private_reflection = (
            "Я снова убедился, что правитель распоряжается не фактами, а людьми,"
            " а люди всегда дороже собственных обещаний."
        )
        court_mood = self._court_mood(updated_stats)
        updated_world_state = (
            f"{state.scenario.realm_name} вступает в новый виток напряжения."
            f" Легитимность держится на восприятии силы, казна требует дисциплины,"
            f" а элиты уже пересчитывают, кто выиграл от моего решения первым."
        )
        choices = self._next_choices(updated_stats)
        return TurnResolution(
            title=f"Эхо указа: {decree_short[:40]}",
            scene=scene,
            council_echo=council_echo,
            outcome_summary=outcome_summary,
            world_news=world_news,
            private_reflection=private_reflection,
            court_mood=court_mood,
            updated_world_state=updated_world_state,
            new_crises=new_crises,
            choices=choices,
            stat_changes=deltas,
            updated_stats=updated_stats,
        )

    def evaluate_custom_matters(
        self,
        state: GameState,
        decree: str,
        context: TurnContext,
    ) -> dict[str, dict]:
        del state, decree
        updates: dict[str, dict] = {}
        for item in [*context.audiences, *context.events]:
            if not item.is_custom or not item.custom_text:
                continue
            effects, _tags = self._keyword_profile(item.custom_text)
            combined = {}
            for key in STAT_KEYS:
                base = int(item.stat_changes.get(key, 0))
                overlay = int(round(effects.get(key, 0) / 4))
                combined[key] = clamp(base + overlay, -4, 4)
            if all(value == 0 for value in combined.values()):
                combined[item.pressure_stat] = 1
            updates[item.key] = {
                "choice_label": "Собственный ход",
                "choice_summary": self._summarize_custom_move(item),
                "stat_changes": combined,
            }
        return updates

    def generate_agenda_cards(
        self,
        state: GameState,
        agenda: TurnAgenda,
    ) -> list[dict]:
        del state
        matters: list[dict] = []
        for item in [*agenda.audiences, *agenda.events]:
            flavor = self.random.choice(
                [
                    "Двор чувствует, что вопрос уже созрел и скоро ударит по всем сторонам власти.",
                    "Даже осторожные голоса признают, что откладывать разбор становится опасно.",
                    "Срок сжимается, и этот вопрос быстро превращается в меру вашей воли.",
                ]
            )
            options = []
            for option in item.options:
                tone = self.random.choice(
                    [
                        "Это решение даст быстрый и заметный эффект.",
                        "Ход выглядит умеренным, но потребует дисциплины в исполнении.",
                        "Выбор звучит осторожно, хотя политическая цена все равно останется.",
                    ]
                )
                options.append(
                    {
                        "key": option.key,
                        "label": option.label,
                        "summary": f"{option.summary} {tone}".strip(),
                    }
                )
            matters.append(
                {
                    "key": item.key,
                    "title": f"{item.title}: {item.source}",
                    "summary": f"{item.summary} {flavor}".strip(),
                    "options": options,
                }
            )
        return matters

    def _keyword_profile(self, decree: str) -> tuple[dict[str, int], list[str]]:
        lower = decree.lower()
        effects = {key: 0 for key in STAT_KEYS}
        tags: list[str] = []

        if any(word in lower for word in ("налог", "пошлин", "казн", "золот", "монет", "сбор")):
            effects["treasury"] += 7
            effects["people"] -= 5
            effects["legitimacy"] -= 2
            tags.append("казн-нажим")
        if any(word in lower for word in ("арм", "войн", "флот", "мобил", "гарниз", "границ")):
            effects["military"] += 7
            effects["treasury"] -= 4
            effects["diplomacy"] -= 3
            tags.append("арм-давление")
        if any(word in lower for word in ("союз", "мир", "договор", "посол", "переговор", "брак")):
            effects["diplomacy"] += 8
            effects["legitimacy"] += 2
            effects["military"] -= 2
            tags.append("диплом-сближение")
        if any(word in lower for word in ("шпион", "тайн", "донос", "чистк", "заговор", "служб")):
            effects["intrigue"] += 8
            effects["legitimacy"] -= 2
            effects["people"] -= 1
            tags.append("тайн-контроль")
        if any(word in lower for word in ("реформ", "закон", "суд", "амнист", "прав", "конститу")):
            effects["legitimacy"] += 6
            effects["people"] += 5
            effects["treasury"] -= 2
            tags.append("реформ-курс")
        if any(word in lower for word in ("дорог", "порт", "ирригац", "зерн", "строит", "мануф")):
            effects["treasury"] += 2
            effects["people"] += 5
            effects["legitimacy"] += 2
            effects["treasury"] -= 4
            tags.append("инфра-рывок")
        if not tags:
            effects["legitimacy"] += 1
            effects["people"] += 1
            tags.append("общий-маневр")

        return effects, tags

    def _stance_phrase(self, stance: str) -> str:
        phrases = {
            "support": "возможность усилить трон",
            "warn": "управляемый риск",
            "oppose": "опасную трещину в основании власти",
            "exploit": "редкий шанс поймать врага на движении",
        }
        return phrases.get(stance, "скрытую цену")

    def _opportunities_for(self, spec: AdvisorSpec) -> list[str]:
        baseline = [
            f"{spec.display_name} видит окно для усиления вашего влияния.",
            "Решительный приказ может заставить сомневающихся выбрать сторону.",
        ]
        if spec.identifier == "marshal":
            baseline.append("Показ силы способен остановить внешнюю разведку соседей.")
        elif spec.identifier == "treasurer":
            baseline.append("Даже жесткий шаг можно превратить в долгую финансовую опору.")
        elif spec.identifier == "spymaster":
            baseline.append("Тот, кто испугается указа, сам покажет свою уязвимость.")
        else:
            baseline.append("Правильно оформленный указ даст вам моральное превосходство.")
        return baseline[:3]

    def _risks_for(self, spec: AdvisorSpec, state: GameState) -> list[str]:
        risks = [
            "Слишком быстрый нажим может родить молчаливое сопротивление.",
            "Элиты попытаются приватизировать вашу победу раньше, чем вы закрепите ее.",
        ]
        if state.stats.people < 45:
            risks.append("Низкое терпение народа делает любой просчет громче обычного.")
        if spec.identifier == "treasurer":
            risks.append("Краткая выгода может открыть длинную дыру в поставках.")
        return risks[:3]

    def _recommendation_for(self, spec: AdvisorSpec) -> str:
        mapping = {
            "chancellor": "Оформите указ как законный порядок, а не как личную вспышку воли.",
            "marshal": "Покажите готовность к силе, но не раскрывайте все резервы заранее.",
            "treasurer": "Сразу назначьте, кто заплатит цену, и кто получит видимую выгоду.",
            "spymaster": "Запустите параллельную проверку лояльности тех, кто слишком быстро согласится.",
        }
        return mapping.get(spec.identifier, "Закрепите решение вторым, менее заметным ходом.")

    def _mock_dialogue_opening(self, spec: AdvisorSpec) -> str:
        mapping = {
            "chancellor": "Я скажу без украшений: трон держится не только на страхе, но и на форме приказа.",
            "marshal": "Скажу прямо: каждое ваше слово кто-то уже примеряет к границе и к строю.",
            "treasurer": "Я считаю не только монеты, но и срок, через который решение начнет кусать вас за руку.",
            "spymaster": "Тишина после вопроса полезнее шума после ошибки, мой правитель.",
        }
        return mapping.get(spec.identifier, f"{spec.display_name} склоняет голову и ждет вашего следующего слова.")

    def _next_crises(self, active_crises: list[str], updated_stats: RealmStats) -> list[str]:
        crises = list(active_crises[:2])
        if updated_stats.people < 40:
            crises.append("Городские кварталы становятся восприимчивы к слухам и бунтам.")
        if updated_stats.treasury < 40:
            crises.append("Казначейство предупреждает о дефиците на ближайшие кампании.")
        if updated_stats.military < 40:
            crises.append("Граница начинает чувствовать нехватку дисциплины и снабжения.")
        if updated_stats.intrigue > 65:
            crises.append("Тайная канцелярия разрослась настолько, что сама требует контроля.")
        if len(crises) < 3:
            crises.append("Соседние державы ждут, не окажется ли ваш следующий ход ошибкой.")
        return crises[:4]

    def _next_choices(self, updated_stats: RealmStats) -> list[str]:
        options = [
            "Созвать узкий совет и закрепить выгоду вторым приказом.",
            "Сделать публичный жест, чтобы направить слухи в нужную сторону.",
            "Проверить, кто из элит уже начал торговать вашим решением.",
        ]
        if updated_stats.people < 45:
            options[1] = "Смягчить удар по улицам хлебной, налоговой или судебной уступкой."
        if updated_stats.military < 45:
            options[0] = "Немедленно укрепить командование и снабжение на опасном направлении."
        if updated_stats.diplomacy < 45:
            options[2] = "Послать тихий дипломатический сигнал, чтобы не дать соседям сыграть на вашей паузе."
        return options

    def _court_mood(self, updated_stats: RealmStats) -> str:
        if updated_stats.legitimacy >= 65 and updated_stats.intrigue <= 60:
            return "Двор подчинился без восторга, но с заметным уважением."
        if updated_stats.intrigue >= 65:
            return "Улыбок стало больше, а доверия меньше."
        if updated_stats.people < 40:
            return "Даже лояльные лица выглядят так, будто слушают далекий ропот улиц."
        return "Придворные еще не решили, был ли это блестящий маневр или начало дорогой ошибки."

    def _summarize_custom_move(self, item) -> str:
        text = " ".join(item.custom_text.split())
        if not text:
            return item.choice_summary
        return f"Правитель распорядился так: {text[:220]}"


def _bounded_delta_map(raw: object, *, limit: int) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {key: 0 for key in STAT_KEYS}
    deltas: dict[str, int] = {}
    for key in STAT_KEYS:
        value = raw.get(key, 0)
        try:
            deltas[key] = clamp(int(round(float(value))), -limit, limit)
        except (TypeError, ValueError):
            deltas[key] = 0
    return deltas
