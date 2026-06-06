from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import hashlib
import random
import re

from ruler_game.models import (
    STAT_KEYS,
    STAT_LABELS,
    GameState,
    add_months,
    clamp,
    format_game_date,
    parse_game_date,
    season_for_date,
)


@dataclass(slots=True, frozen=True)
class TimeStep:
    key: str
    label: str
    lead: str
    audience_count: int
    event_count: int
    pressure: int


@dataclass(slots=True, frozen=True)
class MatterOption:
    key: str
    label: str
    summary: str
    stat_changes: dict[str, int]

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "summary": self.summary,
            "stat_changes": dict(self.stat_changes),
        }


@dataclass(slots=True)
class CourtMatter:
    key: str
    kind: str
    title: str
    source: str
    summary: str
    pressure_stat: str
    urgency: int
    options: list[MatterOption]

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "summary": self.summary,
            "pressure_stat": self.pressure_stat,
            "urgency": self.urgency,
            "options": [option.to_dict() for option in self.options],
        }


@dataclass(slots=True)
class ResolvedMatter:
    key: str
    kind: str
    title: str
    source: str
    pressure_stat: str
    choice_label: str
    choice_summary: str
    stat_changes: dict[str, int]
    is_custom: bool = False
    custom_text: str = ""

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "pressure_stat": self.pressure_stat,
            "choice_label": self.choice_label,
            "choice_summary": self.choice_summary,
            "stat_changes": dict(self.stat_changes),
            "is_custom": self.is_custom,
            "custom_text": self.custom_text,
        }


@dataclass(slots=True)
class TurnAgenda:
    time_step: TimeStep
    start_date_iso: str
    end_date_iso: str
    season_key: str
    season_label: str
    audiences: list[CourtMatter]
    events: list[CourtMatter]


@dataclass(slots=True)
class TurnContext:
    time_step: TimeStep
    start_date_iso: str
    end_date_iso: str
    season_key: str
    season_label: str
    audiences: list[ResolvedMatter]
    events: list[ResolvedMatter]
    stat_changes: dict[str, int]
    compiled_instruction: str

    def prompt_payload(self) -> dict:
        return {
            "time_step": {
                "key": self.time_step.key,
                "label": self.time_step.label,
                "lead": self.time_step.lead,
            },
            "calendar": {
                "start_date": self.start_date_iso,
                "end_date": self.end_date_iso,
                "season": self.season_label,
            },
            "audiences": [item.to_dict() for item in self.audiences],
            "events": [item.to_dict() for item in self.events],
            "stat_changes": dict(self.stat_changes),
        }

    def refresh_compiled_instruction(self, decree: str) -> None:
        self.stat_changes = summarize_matter_changes(self.audiences, self.events)
        self.compiled_instruction = _build_compiled_instruction(
            self.time_step,
            self.start_date_iso,
            self.end_date_iso,
            self.season_label,
            decree,
            self.audiences,
            self.events,
        )


TIME_STEPS: dict[str, TimeStep] = {
    "week": TimeStep("week", "Неделя", "Прошла неделя", audience_count=1, event_count=1, pressure=1),
    "month": TimeStep("month", "Месяц", "Прошел месяц", audience_count=2, event_count=1, pressure=2),
    "quarter": TimeStep("quarter", "Три месяца", "Прошло три месяца", audience_count=2, event_count=2, pressure=3),
    "half_year": TimeStep("half_year", "Полгода", "Прошло полгода", audience_count=2, event_count=3, pressure=4),
}


CRISIS_STAT_HINTS: dict[str, tuple[str, ...]] = {
    "military": (
        "границ",
        "набег",
        "налет",
        "гарниз",
        "арм",
        "осад",
        "войн",
        "border",
        "raid",
        "march",
        "army",
        "garrison",
        "siege",
        "war",
    ),
    "treasury": (
        "казн",
        "долг",
        "налог",
        "пошлин",
        "рынок",
        "торг",
        "караван",
        "harbor",
        "tax",
        "debt",
        "market",
        "trade",
        "coin",
        "caravan",
    ),
    "people": (
        "голод",
        "хлеб",
        "чум",
        "бежен",
        "семей",
        "бунт",
        "народ",
        "famine",
        "bread",
        "plague",
        "refugee",
        "hunger",
        "riot",
        "village",
    ),
    "intrigue": (
        "заговор",
        "шпион",
        "тайн",
        "утечк",
        "компром",
        "подкуп",
        "plot",
        "spy",
        "secret",
        "leak",
        "blackmail",
        "conspiracy",
    ),
    "diplomacy": (
        "посол",
        "союз",
        "договор",
        "чуж",
        "королев",
        "внешн",
        "envoy",
        "ally",
        "treaty",
        "foreign",
        "kingdom",
        "embassy",
    ),
    "legitimacy": (
        "закон",
        "прав",
        "мандат",
        "суд",
        "наслед",
        "наместн",
        "law",
        "charter",
        "succession",
        "mandate",
        "court",
        "rights",
    ),
}


def build_turn_agenda(state: GameState, time_key: str, npc_hooks: list[dict[str, str]] | None = None) -> TurnAgenda:
    time_step = TIME_STEPS.get(time_key, TIME_STEPS["month"])
    rng = _rng_for(state, time_step.key)
    start_date = parse_game_date(state.current_date_iso)
    end_date = _advance_game_date(start_date, time_step.key)
    season_key, season_label = season_for_date(_midpoint_date(start_date, end_date))
    cycle_tag = f"{state.turn}-{start_date.isoformat()}-{time_step.key}"
    weakest = sorted(state.stats.to_dict().items(), key=lambda item: item[1])
    strongest = sorted(state.stats.to_dict().items(), key=lambda item: item[1], reverse=True)
    focus_stats = _dedupe_keep_order(
        [*_agenda_issue_stats(state, fallback=weakest[0][0]), *[key for key, _value in weakest[:3]], *[key for key, _value in strongest[:2]]]
    )
    issue_texts = _agenda_issue_texts(state)
    recent_audience_titles = _recent_matter_titles(state, "audiences")
    recent_event_titles = _recent_matter_titles(state, "events")
    used_audience_titles: set[str] = set()
    used_event_titles: set[str] = set()
    audiences: list[CourtMatter] = []
    events: list[CourtMatter] = []

    audience_offset = 0
    if issue_texts and time_step.audience_count > 0:
        variants = [0, 1]
        rng.shuffle(variants)
        crisis_audience = _pick_matter_variant(
            lambda variant: _make_crisis_audience(state, issue_texts[0], variant, 0, time_step, season_key, cycle_tag),
            variants,
            blocked_titles=recent_audience_titles | used_audience_titles,
        )
        audiences.append(crisis_audience)
        used_audience_titles.add(crisis_audience.title)
        audience_offset = 1

    for index in range(audience_offset, time_step.audience_count):
        stat_key = focus_stats[index % len(focus_stats)]
        variants = [0, 1]
        rng.shuffle(variants)
        matter = _pick_matter_variant(
            lambda variant: _make_audience(state, stat_key, variant, index, time_step, season_key, cycle_tag),
            variants,
            blocked_titles=recent_audience_titles | used_audience_titles,
        )
        audiences.append(matter)
        used_audience_titles.add(matter.title)

    if time_step.event_count > 0 and issue_texts:
        variants = [0, 1]
        rng.shuffle(variants)
        crisis_event = _pick_matter_variant(
            lambda variant: _make_crisis_event(state, issue_texts[0], variant, 0, time_step, season_key, cycle_tag),
            variants,
            blocked_titles=recent_event_titles | used_event_titles,
        )
        events.append(crisis_event)
        used_event_titles.add(crisis_event.title)

    if len(events) < time_step.event_count:
        seasonal_variants = [0, 1, 2]
        rng.shuffle(seasonal_variants)
        seasonal_event = _pick_matter_variant(
            lambda variant: _make_seasonal_event(state, season_key, variant, len(events), time_step, start_date, end_date, cycle_tag),
            seasonal_variants,
            blocked_titles=recent_event_titles | used_event_titles,
        )
        events.append(seasonal_event)
        used_event_titles.add(seasonal_event.title)

    for index in range(len(events), time_step.event_count):
        stat_key = focus_stats[(index + 1) % len(focus_stats)]
        variants = [0, 1]
        rng.shuffle(variants)
        matter = _pick_matter_variant(
            lambda variant: _make_event(state, stat_key, variant, index, time_step, season_key, cycle_tag),
            variants,
            blocked_titles=recent_event_titles | used_event_titles,
        )
        events.append(matter)
        used_event_titles.add(matter.title)

    agenda = TurnAgenda(
        time_step=time_step,
        start_date_iso=start_date.isoformat(),
        end_date_iso=end_date.isoformat(),
        season_key=season_key,
        season_label=season_label,
        audiences=audiences,
        events=events,
    )
    return _inject_npc_hooks(agenda, npc_hooks or [])


def _inject_npc_hooks(agenda: TurnAgenda, npc_hooks: list[dict[str, str]]) -> TurnAgenda:
    if not npc_hooks:
        return agenda

    audiences = list(agenda.audiences)
    events = list(agenda.events)
    for hook in npc_hooks[:2]:
        if not isinstance(hook, dict):
            continue
        npc_id = str(hook.get("npc_id", "")).strip()
        kind = str(hook.get("kind", "audience")).strip() or "audience"
        title = str(hook.get("title", "")).strip()
        summary = str(hook.get("summary", "")).strip()
        if not npc_id or not title or not summary:
            continue
        matter = CourtMatter(
            key=f"npc-{npc_id}",
            kind=kind,
            title=title,
            source=npc_id,
            summary=summary,
            pressure_stat="diplomacy",
            urgency=4,
            options=[
                _option(
                    "receive",
                    "Grant audience",
                    "Receive the visitor with formal honors.",
                    {"legitimacy": 1, "treasury": 0, "military": 0, "people": 0, "intrigue": 0, "diplomacy": 1},
                ),
                _option(
                    "delay",
                    "Make them wait",
                    "Keep the petitioner in ceremonial limbo.",
                    {"legitimacy": 0, "treasury": 0, "military": 0, "people": 0, "intrigue": 1, "diplomacy": -1},
                ),
                _option(
                    "snub",
                    "Refuse the audience",
                    "Turn status into a diplomatic slight.",
                    {"legitimacy": -1, "treasury": 0, "military": 0, "people": 0, "intrigue": 0, "diplomacy": -2},
                ),
            ],
        )
        if kind == "event":
            events.insert(0, matter)
        else:
            audiences.insert(0, matter)

    return TurnAgenda(
        time_step=agenda.time_step,
        start_date_iso=agenda.start_date_iso,
        end_date_iso=agenda.end_date_iso,
        season_key=agenda.season_key,
        season_label=agenda.season_label,
        audiences=audiences[: agenda.time_step.audience_count],
        events=events[: agenda.time_step.event_count],
    )


def resolve_turn_context(
    agenda: TurnAgenda,
    decree: str,
    audience_choices: dict[str, str],
    event_choices: dict[str, str],
    audience_custom: dict[str, str] | None = None,
    event_custom: dict[str, str] | None = None,
) -> TurnContext:
    audience_custom = audience_custom or {}
    event_custom = event_custom or {}
    resolved_audiences = [
        _resolve_matter(item, audience_choices.get(item.key), audience_custom.get(item.key, ""))
        for item in agenda.audiences
    ]
    resolved_events = [
        _resolve_matter(item, event_choices.get(item.key), event_custom.get(item.key, ""))
        for item in agenda.events
    ]
    stat_changes = summarize_matter_changes(resolved_audiences, resolved_events)

    compiled_instruction = _build_compiled_instruction(
        agenda.time_step,
        agenda.start_date_iso,
        agenda.end_date_iso,
        agenda.season_label,
        decree,
        resolved_audiences,
        resolved_events,
    )
    return TurnContext(
        time_step=agenda.time_step,
        start_date_iso=agenda.start_date_iso,
        end_date_iso=agenda.end_date_iso,
        season_key=agenda.season_key,
        season_label=agenda.season_label,
        audiences=resolved_audiences,
        events=resolved_events,
        stat_changes=stat_changes,
        compiled_instruction=compiled_instruction,
    )


def short_stat_signature(changes: dict[str, int]) -> str:
    parts: list[str] = []
    for key in STAT_KEYS:
        value = int(changes.get(key, 0))
        if value == 0:
            continue
        sign = "+" if value > 0 else ""
        parts.append(f"{STAT_LABELS[key]} {sign}{value}")
    return ", ".join(parts) if parts else "без заметного сдвига"


def summarize_matter_changes(audiences: list[ResolvedMatter], events: list[ResolvedMatter]) -> dict[str, int]:
    stat_changes = {key: 0 for key in STAT_KEYS}
    for item in [*audiences, *events]:
        for key, value in item.stat_changes.items():
            stat_changes[key] = clamp(stat_changes[key] + int(value), -8, 8)
    return stat_changes


def _rng_for(state: GameState, time_key: str) -> random.Random:
    seed_base = f"{state.scenario.title}|{state.scenario.realm_name}|{state.turn}|{time_key}|{state.current_date_iso}"
    seed = int(hashlib.sha256(seed_base.encode("utf-8")).hexdigest()[:12], 16)
    return random.Random(seed)


def _recent_matter_titles(state: GameState, field_name: str, limit: int = 4) -> set[str]:
    titles: set[str] = set()
    for entry in state.history[-limit:]:
        items = getattr(entry, field_name, [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            if title:
                titles.add(title)
    return titles


def _dedupe_keep_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        cleaned = str(value).strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        ordered.append(cleaned)
    return ordered


def _agenda_issue_texts(state: GameState, limit: int = 2) -> list[str]:
    return _dedupe_keep_order([*state.active_crises, state.world_state])[:limit]


def _agenda_issue_stats(state: GameState, fallback: str) -> list[str]:
    return [_infer_pressure_stat(text, fallback=fallback) for text in _agenda_issue_texts(state)]


def _infer_pressure_stat(text: str, *, fallback: str) -> str:
    lowered = str(text or "").casefold()
    best_stat = fallback
    best_score = 0
    for stat, hints in CRISIS_STAT_HINTS.items():
        score = sum(1 for hint in hints if hint in lowered)
        if score > best_score:
            best_stat = stat
            best_score = score
    return best_stat


def _crisis_label(text: str, limit: int = 56) -> str:
    cleaned = " ".join(str(text or "").split()).strip(" .,:;")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _crisis_audience_title(stat_key: str) -> str:
    titles = {
        "people": "Просители требуют ответа по кризису",
        "treasury": "Казначейство зовет на срочный разбор",
        "military": "Военные просят личного решения",
        "intrigue": "Тайная служба просит тихой аудиенции",
        "diplomacy": "Послы требуют немедленной реакции",
        "legitimacy": "Двор требует узаконить ответ",
    }
    return titles.get(stat_key, "Двор требует ответа по кризису")


def _crisis_event_title(stat_key: str) -> str:
    titles = {
        "people": "Кризис прорвался на улицы",
        "treasury": "Кризис ударил по денежному потоку",
        "military": "Кризис перешел в открытую тревогу",
        "intrigue": "Кризис оброс тайной игрой",
        "diplomacy": "Кризис стал внешним сигналом",
        "legitimacy": "Кризис стал спором о праве трона",
    }
    return titles.get(stat_key, "Кризис вошел в острую фазу")


def _pick_matter_variant(factory, variants: list[int], blocked_titles: set[str]) -> CourtMatter:
    fallback: CourtMatter | None = None
    for variant in variants:
        matter = factory(variant)
        if fallback is None:
            fallback = matter
        if matter.title not in blocked_titles:
            return matter
    return fallback if fallback is not None else factory(variants[0] if variants else 0)


def _advance_game_date(start_date, time_key: str):
    if time_key == "week":
        return start_date + timedelta(days=7)
    if time_key == "quarter":
        return add_months(start_date, 3)
    if time_key == "half_year":
        return add_months(start_date, 6)
    return add_months(start_date, 1)


def _midpoint_date(start_date, end_date):
    return start_date + timedelta(days=max(0, (end_date - start_date).days // 2))


def _seasonalize_summary(summary: str, season_key: str, *, realm_name: str, kind: str, pressure_stat: str) -> str:
    summary_clean = " ".join(summary.split())
    seasonal_pressure_notes = {
        "winter": {
            "people": "Зимой даже осторожная просьба о хлебе звучит как предупреждение.",
            "treasury": "В морозы любой расход спорит с запасами на топливо, обозы и зимние склады.",
            "military": "Холод особенно быстро показывает, где приказ опирается на строй, а где только на голос.",
            "legitimacy": "В суровые месяцы люди строже судят, кому дозволено требовать терпения и жертв.",
            "intrigue": "Зимой слухи ходят тише, но яд в них гуще, чем в открытое время года.",
            "diplomacy": "В холода чужие дворы особенно внимательно смотрят, кто мерзнет первым и кто просит мира раньше срока.",
        },
        "spring": {
            "people": "Весной раздражение растет так же быстро, как вода в реках и грязь на дорогах.",
            "treasury": "После зимы каждая монета уже имеет назначение, и двор это прекрасно понимает.",
            "military": "В распутицу любой приказ сразу упирается в дороги, мосты и терпение гарнизонов.",
            "legitimacy": "Время талой воды особенно быстро смывает уважение к слабому или путаному решению.",
            "intrigue": "Весенний беспорядок удобен тем, кто любит прятать истинный замысел за шумом случайностей.",
            "diplomacy": "С открытием дорог соседи охотнее проверяют, насколько уверенно звучит ваш двор.",
        },
        "summer": {
            "people": "В жару толпа вспыхивает быстрее, а терпение тает раньше вечера.",
            "treasury": "Летом деньги особенно быстро уходят на воду, охрану полей и срочное снабжение.",
            "military": "В сухой сезон сила выглядит убедительно лишь там, где ее можно показать сразу.",
            "legitimacy": "Под палящим солнцем любую ошибку запоминают резче и повторяют громче.",
            "intrigue": "Летняя суета делает донос похожим на случайный слух, а случайный слух — на оружие.",
            "diplomacy": "В теплые месяцы чужие дворы охотнее торгуются, пока у вас заняты руки внутренними заботами.",
        },
        "autumn": {
            "people": "Осенью любая жалоба сразу пахнет будущей зимой и потому звучит тяжелее обычного.",
            "treasury": "В пору сборов каждая уступка быстро превращается в спор о запасах, рынках и цене зимы.",
            "military": "Перед холодами особенно ясно видно, готовы ли гарнизоны к длинному напряжению.",
            "legitimacy": "Осенью люди охотнее спрашивают, кому достанется излишек и по какому праву вы решаете это за всех.",
            "intrigue": "Во время урожая и счетов слишком легко спрятать заговор в обычную суету двора.",
            "diplomacy": "В сезон запасов и караванов соседи чаще измеряют ваш тон выгодой и уязвимостью, чем одним только этикетом.",
        },
    }
    note = seasonal_pressure_notes.get(season_key, seasonal_pressure_notes["autumn"]).get(pressure_stat, "")
    if not note:
        return summary_clean
    if note.casefold() in summary_clean.casefold():
        return summary_clean
    if kind == "audience":
        return f"{summary_clean} {note}"
    return f"{note} {summary_clean}"


def _make_audience(
    state: GameState,
    stat_key: str,
    variant: int,
    index: int,
    time_step: TimeStep,
    season_key: str,
    cycle_tag: str,
) -> CourtMatter:
    realm = state.scenario.realm_name
    if stat_key == "people":
        title = "Хлебные прошения из ремесленных кварталов" if variant == 0 else "Жалоба деревень на новый оброк"
        source = "Староста городских пекарей" if variant == 0 else "Делегация пригородных старост"
        summary = (
            f"Подданные из {realm} просят облегчить давление на семьи и склады. "
            "Они не говорят о бунте вслух, но голод и усталость уже слышны в тоне просителей."
        )
        options = [
            _option("aid", "Открыть помощь из амбаров", "Снять напряжение хлебом и льготами.", {"people": 3, "legitimacy": 2, "treasury": -3}),
            _option("partial", "Дать частичную уступку", "Успокоить кварталы, не распечатывая все запасы.", {"people": 1, "legitimacy": 1, "treasury": -1}),
            _option("deny", "Отказать и ужесточить сбор", "Показать твердость ценой раздражения.", {"treasury": 2, "people": -3, "legitimacy": -1}),
        ]
    elif stat_key == "treasury":
        title = "Торговый спор о пошлинах" if variant == 0 else "Купцы требуют пересмотра долгов"
        source = "Союз портовых домов" if variant == 0 else "Гильдия расчетчиков и складов"
        summary = (
            "Казначейство просит быстрое решение: доходы можно выбить сейчас, "
            "но слишком грубый шаг ударит по поставкам и доверию к трону."
        )
        options = [
            _option("squeeze", "Сжать купцов ради дохода", "Взять деньги сейчас и не думать о мягкости.", {"treasury": 3, "people": -1, "diplomacy": -1}),
            _option("deal", "Заключить тяжелый, но мирный торг", "Сохранить поток товаров и часть дохода.", {"treasury": 1, "diplomacy": 1}),
            _option("relief", "Снизить давление ради рынка", "Пожертвовать доходом ради устойчивости торговли.", {"treasury": -2, "people": 1, "diplomacy": 1}),
        ]
    elif stat_key == "military":
        title = "Прошение гарнизона о жалованье" if variant == 0 else "Жалоба комендантов на растянутую границу"
        source = "Старшие офицеры внутреннего кольца" if variant == 0 else "Пограничные коменданты"
        summary = (
            "Военные требуют решить вопрос до того, как слухи о слабости станут привычкой. "
            "Любая задержка читается как приглашение к чужой проверке."
        )
        options = [
            _option("fund", "Закрыть вопрос деньгами и снабжением", "Подкрепить лояльность ресурсом.", {"military": 3, "treasury": -2}),
            _option("rotate", "Перебросить силы и выиграть время", "Временно удержать строй без больших трат.", {"military": 1, "treasury": -1}),
            _option("ignore", "Потребовать терпения и дисциплины", "Сэкономить сегодня, рискуя духом войск.", {"treasury": 1, "military": -3, "legitimacy": -1}),
        ]
    elif stat_key == "diplomacy":
        title = "Послы просят ясного сигнала союзникам" if variant == 0 else "Иностранный брак требует решения"
        source = "Круг внешних послов" if variant == 0 else "Дом церемоний и договоров"
        summary = (
            "Внешние дворы внимательно считают ваши паузы. "
            "Если тянуть слишком долго, соседи решат, что у трона нет линии."
        )
        options = [
            _option("envoys", "Отправить сильную делегацию", "Купить время уважением и личным вниманием.", {"diplomacy": 3, "treasury": -1}),
            _option("balance", "Дать осторожный дипломатический ответ", "Сохранить лицо и не переплатить.", {"diplomacy": 1}),
            _option("snub", "Остудить двор холодным тоном", "Показать гордость ценой связей.", {"diplomacy": -3, "legitimacy": -1, "military": 1}),
        ]
    elif stat_key == "intrigue":
        title = "Тайная записка о заговоре в резиденции" if variant == 0 else "Донос о покупке чиновников"
        source = "Шепот тайной канцелярии" if variant == 0 else "Скрытый агент из счетной палаты"
        summary = (
            "Шпионмейстер приносит дело, которое нельзя ни игнорировать, ни вывернуть слишком шумно. "
            "Неправильный жест либо спугнет добычу, либо отравит двор."
        )
        options = [
            _option("quiet", "Провести тихую проверку", "Работать в тени и не раскрывать сеть.", {"intrigue": 3, "treasury": -1}),
            _option("mixed", "Нажать выборочно", "Собрать часть имен и сохранить пространство для маневра.", {"intrigue": 1, "legitimacy": 1}),
            _option("purge", "Устроить показательную чистку", "Ударить громко, но с шумом и страхом.", {"legitimacy": -1, "people": -1, "intrigue": -2}),
        ]
    else:
        title = "Прошение о законности нового распоряжения" if variant == 0 else "Спор о правах наместников"
        source = "Судебная палата дворца" if variant == 0 else "Совет провинциальных старшин"
        summary = (
            "Канцлер предупреждает: еще один расплывчатый шаг может дорого обойтись трону. "
            "Вопрос не срочный на вид, но очень опасный по накоплению."
        )
        options = [
            _option("law", "Созвать открытый разбор", "Подкрепить власть процедурой и публичностью.", {"legitimacy": 3, "people": 1, "treasury": -1}),
            _option("patch", "Смягчить формулировки кулуарно", "Снять напряжение без большого шума.", {"legitimacy": 1}),
            _option("impose", "Продавить решение без обсуждения", "Сэкономить время, но испортить след в памяти элит.", {"legitimacy": -3, "intrigue": 1}),
        ]

    summary = _seasonalize_summary(summary, season_key, realm_name=realm, kind="audience", pressure_stat=stat_key)

    return CourtMatter(
        key=f"audience-{cycle_tag}-{stat_key}-{variant}-{index}",
        kind="audience",
        title=title,
        source=source,
        summary=summary,
        pressure_stat=stat_key,
        urgency=min(10, time_step.pressure + 3),
        options=options,
    )


def _make_event(
    state: GameState,
    stat_key: str,
    variant: int,
    index: int,
    time_step: TimeStep,
    season_key: str,
    cycle_tag: str,
) -> CourtMatter:
    realm = state.scenario.realm_name
    if stat_key == "people":
        title = "В столице вспыхнул рынок слухов и драки за хлеб" if variant == 0 else "Из провинций пришли вести о бегстве семей"
        source = "Городская стража" if variant == 0 else "Письма наместников"
        summary = (
            f"В {realm} напряжение среди подданных стало публичным событием. "
            "Сейчас важно решить, что важнее: быстрый порядок или долгий запас доверия."
        )
        options = [
            _option("calm", "Смягчить удар и раздать помощь", "Погасить волну сочувствием и зерном.", {"people": 3, "legitimacy": 1, "treasury": -2}),
            _option("balance", "Сочетать помощь и надзор", "Не дать улицам раскачаться слишком сильно.", {"people": 1, "intrigue": 1, "treasury": -1}),
            _option("crackdown", "Разогнать толпу силой", "Вернуть тишину немедленно и дорого.", {"military": 1, "people": -3, "legitimacy": -2}),
        ]
    elif stat_key == "treasury":
        title = "Срыв поставок ударил по дворцовым складам" if variant == 0 else "Сборщики податей просят чрезвычайный мандат"
        source = "Казначейство" if variant == 0 else "Палата сборов"
        summary = (
            "Это уже не бумажный спор, а заметная трещина в денежном потоке. "
            "Каждый ответ либо даст воздух, либо ускорит удушье."
        )
        options = [
            _option("emergency", "Резко перекроить сборы", "Спасти казну любой ценой в ближайшие недели.", {"treasury": 3, "people": -2, "legitimacy": -1}),
            _option("restructure", "Перестроить платежи и поставки", "Снизить удар без паники.", {"treasury": 1, "diplomacy": 1}),
            _option("absorb", "Покрыть разрыв из резерва", "Заплатить за стабильность здесь и сейчас.", {"treasury": -2, "legitimacy": 1, "people": 1}),
        ]
    elif stat_key == "military":
        title = "Приграничный налет проверил вашу реакцию" if variant == 0 else "Наемники ушли из контракта в разгар тревоги"
        source = "Пограничный доклад" if variant == 0 else "Военное ведомство"
        summary = (
            "Событие нельзя спрятать от двора и соседей. "
            "Любая пауза будет прочитана как показатель вашей готовности."
        )
        options = [
            _option("strike", "Быстро ответить силой", "Вернуть страх и инициативу.", {"military": 3, "treasury": -2, "diplomacy": -1}),
            _option("fortify", "Укрепить рубеж и выиграть время", "Закрыть брешь без резкой эскалации.", {"military": 1, "treasury": -1}),
            _option("delay", "Отложить резкий ответ", "Беречь ресурсы, рискуя репутацией силы.", {"treasury": 1, "military": -2, "legitimacy": -1}),
        ]
    elif stat_key == "diplomacy":
        title = "Соседний двор выдвинул внезапное требование" if variant == 0 else "Союзники требуют подтверждения верности"
        source = "Иностранное посольство"
        summary = (
            "Угроза еще не стала войной, но уже стала проверкой тона и статуса. "
            "Слишком слабый ответ будет стоить вам следующего разговора."
        )
        options = [
            _option("parley", "Сразу открыть переговоры", "Перехватить инициативу словом.", {"diplomacy": 3, "legitimacy": 1}),
            _option("hedge", "Ответить жестко, но без разрыва", "Сохранить пространство для маневра.", {"diplomacy": 1, "military": 1}),
            _option("yield", "Сделать болезненную уступку", "Покупать тишину чужой выгодой.", {"diplomacy": -1, "treasury": -2, "people": -1}),
        ]
    elif stat_key == "intrigue":
        title = "Во дворце всплыло письмо с опасными именами" if variant == 0 else "Придворная сеть слила ваши намерения наружу"
        source = "Тайная канцелярия"
        summary = (
            "Это событие уже пахнет заговором и личной игрой элит. "
            "Нужно выбрать, как много света вы готовы пустить на эту грязь."
        )
        options = [
            _option("shadow", "Поймать нити тихо", "Работать сетью против сети.", {"intrigue": 3, "legitimacy": 1}),
            _option("display", "Показать публике найденных виновных", "Дать двору зрелище и страх.", {"intrigue": -1, "legitimacy": 1, "people": -1}),
            _option("weaponize", "Использовать утечку в свою пользу", "Обратить скандал в рычаг против соперников.", {"intrigue": 1, "diplomacy": -1, "legitimacy": -1}),
        ]
    else:
        title = "Решение трона оспорили публично" if variant == 0 else "Провинциальные элиты начали спор о ваших полномочиях"
        source = "Канцелярия и палата прошений"
        summary = (
            "Событие бьет прямо по восприятию вашей власти. "
            "Сейчас уже важно не только победить спор, но и то, как именно вы это сделаете."
        )
        options = [
            _option("public", "Ответить открыто и процедурно", "Заставить сомнение пройти через закон.", {"legitimacy": 3, "people": 1}),
            _option("trade", "Купить мир уступками элитам", "Удержать трещину от раскола.", {"legitimacy": 1, "treasury": -1, "intrigue": 1}),
            _option("command", "Задавить спор приказом", "Сломать сопротивление без согласия.", {"legitimacy": -3, "military": 1}),
        ]

    summary = _seasonalize_summary(summary, season_key, realm_name=realm, kind="event", pressure_stat=stat_key)

    return CourtMatter(
        key=f"event-{cycle_tag}-{stat_key}-{variant}-{index}",
        kind="event",
        title=title,
        source=source,
        summary=summary,
        pressure_stat=stat_key,
        urgency=min(10, time_step.pressure + 4),
        options=options,
    )


def _make_seasonal_event(
    state: GameState,
    season_key: str,
    variant: int,
    index: int,
    time_step: TimeStep,
    start_date,
    end_date,
    cycle_tag: str,
) -> CourtMatter:
    realm = state.scenario.realm_name
    if season_key == "winter":
        titles = [
            "Холод сжал столицу и пригородные тракты",
            "Дровяные дворы опустели раньше срока",
            "Мороз остановил обозы на дальних подступах",
        ]
        source = "Смотрители амбаров и городской стражи"
        summary = (
            f"Между {format_game_date(start_date)} и {format_game_date(end_date)} зима придавила {realm} белой тяжестью: "
            "оконницы трещат от ветра, бедные кварталы жгут мебель, а обозы приходят позже, чем обещали. "
            "Двор ждет, решите ли вы спасать людей теплом и хлебом или позволите холоду самому навести порядок."
        )
        options = [
            _option("warmth", "Открыть зимние склады и печи", "Смягчить удар морозов и переждать холод вместе с городом.", {"people": 3, "legitimacy": 1, "treasury": -2}),
            _option("ration", "Ввести строгий зимний порядок", "Растянуть ресурсы по неделям и держать толпу в узде.", {"treasury": 1, "people": -1, "intrigue": 1}),
            _option("abandon", "Пусть слабые выживут сами", "Сохранить припасы сегодня, но ожесточить память о власти.", {"treasury": 2, "people": -3, "legitimacy": -2}),
        ]
        pressure_stat = "people"
    elif season_key == "spring":
        titles = [
            "Талая вода рвет дороги и мосты",
            "Разлив рек затопил низкие поля",
            "Весенний лед унес часть переправ",
        ]
        source = "Наместники речных провинций"
        summary = (
            f"Весна в {realm} пришла не мягкой зеленью, а бурой водой и грязью по колено. "
            "Крестьяне просят людей и лес на мосты, купцы требуют открыть путь баржам, а гарнизоны жалуются, что обозы вязнут быстрее врагов."
        )
        options = [
            _option("rebuild", "Бросить силы на переправы и дороги", "Перехватить весенний хаос работой и приказом.", {"people": 1, "treasury": -2, "diplomacy": 1}),
            _option("levy", "Согнать местных на срочные работы", "Скрепить тракты людской повинностью и страхом наказания.", {"treasury": 1, "people": -2, "legitimacy": -1}),
            _option("wait", "Переждать разлив и беречь казну", "Не рвать ресурсы, пока реки сами не успокоятся.", {"treasury": 1, "diplomacy": -1, "people": -1}),
        ]
        pressure_stat = "treasury"
    elif season_key == "summer":
        titles = [
            "Жара сушит поля и тревожит колодцы",
            "Летний дым поднялся над зерновыми окраинами",
            "Солнце выжгло пастбища раньше срока",
        ]
        source = "Сельские старосты и пожарные дозоры"
        summary = (
            f"Лето в {realm} пахнет не медом, а гарью и горячей пылью. "
            "Колодцы мелеют, пастбища желтеют, а вдоль трактов уже шепчут, что плохой урожай сделает осень злой еще до первого дождя."
        )
        options = [
            _option("water", "Бросить людей на воду и охрану полей", "Удержать самые уязвимые земли от полного выгорания.", {"people": 2, "treasury": -1, "legitimacy": 1}),
            _option("grain", "Скупить запас зерна заранее", "Купить спокойствие сейчас, пока цены еще не взбесились.", {"treasury": -2, "people": 1}),
            _option("campaign", "Не менять курс и оставить все рынку", "Сохранить темп правления, надеясь, что жара сломается раньше подданных.", {"treasury": 1, "people": -2, "legitimacy": -1}),
        ]
        pressure_stat = "people"
    else:
        titles = [
            "Амбары ломятся от зерна, но дороги спорят о цене",
            "Осенние караваны застряли между прибылью и гнилью",
            "Купцы и наместники делят право на урожай",
        ]
        source = "Союз амбарщиков и речных купцов"
        summary = (
            f"Осень в {realm} принесла тяжесть полных телег и сладкий запах влажного зерна. "
            "Но вместе с изобилием пришла и старая драка: кому достанется лишнее, что пустить на продажу, а что сохранить на черный день, пока дороги еще держатся."
        )
        options = [
            _option("store", "Запереть избыток в царских амбарах", "Собрать осень под печать трона и готовить запас на зиму.", {"treasury": 2, "people": -1, "legitimacy": 1}),
            _option("trade", "Вывести избыток на рынок и реки", "Обратить урожай в звон монет и союз с торговыми домами.", {"treasury": 2, "diplomacy": 1}),
            _option("feast", "Раздать часть излишков провинциям и столице", "Купить благодарность там, где ее обычно не хватает.", {"people": 2, "legitimacy": 2, "treasury": -2}),
        ]
        pressure_stat = "treasury"

    title = titles[variant % len(titles)]
    return CourtMatter(
        key=f"event-season-{cycle_tag}-{season_key}-{variant}-{index}",
        kind="event",
        title=title,
        source=source,
        summary=summary,
        pressure_stat=pressure_stat,
        urgency=min(10, time_step.pressure + 4),
        options=options,
    )


def _make_crisis_audience(
    state: GameState,
    crisis_text: str,
    variant: int,
    index: int,
    time_step: TimeStep,
    season_key: str,
    cycle_tag: str,
) -> CourtMatter:
    fallback = min(state.stats.to_dict().items(), key=lambda item: item[1])[0]
    stat_key = _infer_pressure_stat(crisis_text, fallback=fallback)
    base = _make_audience(state, stat_key, variant, index, time_step, season_key, cycle_tag)
    label = _crisis_label(crisis_text)
    return CourtMatter(
        key=f"audience-crisis-{cycle_tag}-{stat_key}-{variant}-{index}",
        kind="audience",
        title=f"{_crisis_audience_title(stat_key)}: {label}",
        source=base.source,
        summary=f"Кризис «{label}» уже добрался до приемной. {base.summary}",
        pressure_stat=stat_key,
        urgency=min(10, base.urgency + 1),
        options=base.options,
    )


def _make_crisis_event(
    state: GameState,
    crisis_text: str,
    variant: int,
    index: int,
    time_step: TimeStep,
    season_key: str,
    cycle_tag: str,
) -> CourtMatter:
    fallback = min(state.stats.to_dict().items(), key=lambda item: item[1])[0]
    stat_key = _infer_pressure_stat(crisis_text, fallback=fallback)
    base = _make_event(state, stat_key, variant, index, time_step, season_key, cycle_tag)
    label = _crisis_label(crisis_text)
    return CourtMatter(
        key=f"event-crisis-{cycle_tag}-{stat_key}-{variant}-{index}",
        kind="event",
        title=f"{_crisis_event_title(stat_key)}: {label}",
        source=base.source,
        summary=f"Кризис «{label}» вошел в фазу, которую уже нельзя считать только слухом. {base.summary}",
        pressure_stat=stat_key,
        urgency=min(10, base.urgency + 1),
        options=base.options,
    )


def _option(key: str, label: str, summary: str, changes: dict[str, int]) -> MatterOption:
    return MatterOption(key=key, label=label, summary=summary, stat_changes=changes)


def _short_changes(changes: dict[str, int]) -> str:
    parts: list[str] = []
    for key, value in changes.items():
        if value == 0:
            continue
        sign = "+" if value > 0 else ""
        parts.append(f"{STAT_LABELS[key]} {sign}{value}")
    return ", ".join(parts)


TOKEN_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ]{3,}")
SUPPORT_WORDS = (
    "помощ", "поддерж", "смягч", "уступ", "компенс", "накорм", "льгот", "амбар", "прост",
    "help", "aid", "relief", "support", "mercy", "grain",
)
HARSH_WORDS = (
    "сил", "подав", "казн", "арест", "запрет", "чистк", "давлен", "разогн", "удар", "карат",
    "force", "crack", "purge", "arrest", "punish", "strike",
)
SECRET_WORDS = (
    "тайн", "скрыт", "шпион", "агент", "донос", "наблюд", "перехват",
    "secret", "spy", "agent", "shadow", "covert",
)
LAW_WORDS = (
    "закон", "суд", "совет", "слушан", "процедур", "указ", "харт", "мандат",
    "law", "court", "council", "charter", "hearing",
)
DIPLOMACY_WORDS = (
    "посол", "переговор", "союз", "брак", "договор", "делегац", "посоль",
    "treaty", "ally", "envoy", "parley", "diplom",
)
TREASURY_WORDS = (
    "налог", "сбор", "казн", "монет", "долг", "рынок", "пошлин", "резерв", "жалован",
    "tax", "treasury", "market", "debt", "reserve", "revenue",
)
DELAY_WORDS = (
    "позже", "отлож", "пережд", "выждат", "пауза", "времен", "постепенн",
    "later", "delay", "wait", "pause", "gradual",
)


def _resolve_matter(matter: CourtMatter, selected_key: str | None, custom_text: str = "") -> ResolvedMatter:
    custom_clean = " ".join(custom_text.split())
    if custom_clean:
        return ResolvedMatter(
            key=matter.key,
            kind=matter.kind,
            title=matter.title,
            source=matter.source,
            pressure_stat=matter.pressure_stat,
            choice_label="Свой ответ",
            choice_summary=custom_clean,
            stat_changes=_infer_custom_changes(matter, custom_clean),
            is_custom=True,
            custom_text=custom_clean,
        )
    option = matter.options[0]
    for candidate in matter.options:
        if candidate.key == selected_key:
            option = candidate
            break
    return ResolvedMatter(
        key=matter.key,
        kind=matter.kind,
        title=matter.title,
        source=matter.source,
        pressure_stat=matter.pressure_stat,
        choice_label=option.label,
        choice_summary=option.summary,
        stat_changes=dict(option.stat_changes),
    )


def _infer_custom_changes(matter: CourtMatter, custom_text: str) -> dict[str, int]:
    reference = _match_reference_option(matter, custom_text)
    changes = _soften_changes(reference.stat_changes)
    lowered = custom_text.casefold()

    if _contains_any(lowered, SUPPORT_WORDS):
        changes["people"] = clamp(changes.get("people", 0) + 1, -3, 3)
        changes["legitimacy"] = clamp(changes.get("legitimacy", 0) + 1, -3, 3)
        if matter.pressure_stat in {"people", "legitimacy"}:
            changes[matter.pressure_stat] = clamp(changes.get(matter.pressure_stat, 0) + 1, -3, 3)
        elif matter.pressure_stat in {"treasury", "military"}:
            changes["treasury"] = clamp(changes.get("treasury", 0) - 1, -3, 3)

    if _contains_any(lowered, HARSH_WORDS):
        changes["military"] = clamp(changes.get("military", 0) + 1, -3, 3)
        changes["people"] = clamp(changes.get("people", 0) - 1, -3, 3)
        changes["legitimacy"] = clamp(changes.get("legitimacy", 0) - 1, -3, 3)
        if matter.pressure_stat == "intrigue":
            changes["intrigue"] = clamp(changes.get("intrigue", 0) + 1, -3, 3)

    if _contains_any(lowered, SECRET_WORDS):
        changes["intrigue"] = clamp(changes.get("intrigue", 0) + 1, -3, 3)

    if _contains_any(lowered, LAW_WORDS):
        changes["legitimacy"] = clamp(changes.get("legitimacy", 0) + 1, -3, 3)

    if _contains_any(lowered, DIPLOMACY_WORDS):
        changes["diplomacy"] = clamp(changes.get("diplomacy", 0) + 1, -3, 3)

    if _contains_any(lowered, TREASURY_WORDS):
        changes["treasury"] = clamp(changes.get("treasury", 0) + 1, -3, 3)

    if _contains_any(lowered, DELAY_WORDS):
        changes[matter.pressure_stat] = clamp(changes.get(matter.pressure_stat, 0) - 1, -3, 3)
        changes["legitimacy"] = clamp(changes.get("legitimacy", 0) - 1, -3, 3)

    if all(int(value) == 0 for value in changes.values()):
        changes[matter.pressure_stat] = 1

    return {key: clamp(int(value), -3, 3) for key, value in changes.items()}


def _match_reference_option(matter: CourtMatter, custom_text: str) -> MatterOption:
    text_tokens = _token_set(custom_text)
    fallback = matter.options[min(1, len(matter.options) - 1)]
    best_option = fallback
    best_score = -1
    for option in matter.options:
        option_tokens = _token_set(f"{option.label} {option.summary}")
        score = len(text_tokens & option_tokens)
        if score > best_score:
            best_option = option
            best_score = score
    return best_option


def _soften_changes(changes: dict[str, int]) -> dict[str, int]:
    softened = {key: 0 for key in STAT_KEYS}
    for key in STAT_KEYS:
        value = int(changes.get(key, 0))
        if value > 0:
            softened[key] = max(1, value - 1)
        elif value < 0:
            softened[key] = min(-1, value + 1)
    return softened


def _contains_any(text: str, needles: tuple[str, ...]) -> bool:
    return any(needle in text for needle in needles)


def _token_set(text: str) -> set[str]:
    return {token.casefold() for token in TOKEN_RE.findall(text)}


def _build_compiled_instruction(
    time_step: TimeStep,
    start_date_iso: str,
    end_date_iso: str,
    season_label: str,
    decree: str,
    audiences: list[ResolvedMatter],
    events: list[ResolvedMatter],
) -> str:
    lines = [
        f"Срок правления: {time_step.label}.",
        f"Календарь срока: с {format_game_date(start_date_iso)} по {format_game_date(end_date_iso)}. Сезон: {season_label}.",
        f"За это время: {time_step.lead.lower()}.",
        "Календарный контекст обязателен: сезон влияет на дороги, урожай, снабжение, настроение двора и поведение подданных.",
        "",
        "Аудиенции перед указом:",
    ]
    for item in audiences:
        prefix = "Собственный ответ правителя" if item.is_custom else item.choice_label
        lines.append(f"- {item.title}: {prefix} — {item.choice_summary} [{short_stat_signature(item.stat_changes)}]")
    lines.extend(["", "События, на которые пришлось ответить:"])
    for item in events:
        prefix = "Собственный ответ правителя" if item.is_custom else item.choice_label
        lines.append(f"- {item.title}: {prefix} — {item.choice_summary} [{short_stat_signature(item.stat_changes)}]")
    lines.extend(["", f"Главный указ правителя: {decree.strip()}"])
    return "\n".join(lines)
