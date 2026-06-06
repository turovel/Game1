from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ruler_game.npc_models import NpcRegistry


STAT_KEYS = (
    "legitimacy",
    "treasury",
    "military",
    "people",
    "intrigue",
    "diplomacy",
)

STAT_LABELS = {
    "legitimacy": "Легитимность",
    "treasury": "Казна",
    "military": "Армия",
    "people": "Народ",
    "intrigue": "Тайные игры",
    "diplomacy": "Дипломатия",
}

INITIAL_GAME_DATE = date(200, 10, 1)
MONTH_LABELS_RU = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def as_clean_text_list(values: Any, fallback: list[str] | None = None) -> list[str]:
    if not isinstance(values, list):
        return list(fallback or [])
    cleaned = [str(item).strip() for item in values if str(item).strip()]
    return cleaned or list(fallback or [])


def as_delta_map(raw: Any) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {key: 0 for key in STAT_KEYS}
    deltas: dict[str, int] = {}
    for key in STAT_KEYS:
        value = raw.get(key, 0)
        try:
            deltas[key] = clamp(int(round(float(value))), -12, 12)
        except (TypeError, ValueError):
            deltas[key] = 0
    return deltas


def parse_game_date(raw: Any) -> date:
    if isinstance(raw, date):
        return raw
    text = str(raw or "").strip()
    if not text:
        return INITIAL_GAME_DATE
    try:
        return date.fromisoformat(text)
    except ValueError:
        return INITIAL_GAME_DATE


def format_game_date(value: date | str) -> str:
    parsed = parse_game_date(value)
    return f"{parsed.day} {MONTH_LABELS_RU[parsed.month]} {parsed.year} года"


def add_months(value: date | str, months: int) -> date:
    parsed = parse_game_date(value)
    month_index = parsed.month - 1 + months
    year = parsed.year + month_index // 12
    month = month_index % 12 + 1
    day = min(parsed.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def season_for_date(value: date | str) -> tuple[str, str]:
    parsed = parse_game_date(value)
    if parsed.month in (12, 1, 2):
        return "winter", "Зима"
    if parsed.month in (3, 4, 5):
        return "spring", "Весна"
    if parsed.month in (6, 7, 8):
        return "summer", "Лето"
    return "autumn", "Осень"


@dataclass(slots=True)
class RealmStats:
    legitimacy: int = 50
    treasury: int = 50
    military: int = 50
    people: int = 50
    intrigue: int = 50
    diplomacy: int = 50

    def __post_init__(self) -> None:
        for key in STAT_KEYS:
            setattr(self, key, clamp(int(getattr(self, key)), 0, 100))

    def to_dict(self) -> dict[str, int]:
        return {key: int(getattr(self, key)) for key in STAT_KEYS}

    def apply(self, deltas: dict[str, int]) -> "RealmStats":
        updated = {
            key: clamp(self.to_dict()[key] + deltas.get(key, 0), 0, 100)
            for key in STAT_KEYS
        }
        return RealmStats(**updated)

    @classmethod
    def from_dict(cls, raw: Any) -> "RealmStats":
        if not isinstance(raw, dict):
            return cls()
        values = {}
        for key in STAT_KEYS:
            value = raw.get(key, 50)
            try:
                values[key] = clamp(int(round(float(value))), 0, 100)
            except (TypeError, ValueError):
                values[key] = 50
        return cls(**values)


@dataclass(slots=True, frozen=True)
class AdvisorSpec:
    identifier: str
    display_name: str
    title: str
    brief: str
    tone: str
    focus_stats: tuple[str, ...]


@dataclass(slots=True)
class Scenario:
    title: str
    ruler_name: str
    ruler_title: str
    realm_name: str
    era: str
    premise: str
    opening_scene: str
    world_state: str
    active_crises: list[str] = field(default_factory=list)
    opening_choices: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "ruler_name": self.ruler_name,
            "ruler_title": self.ruler_title,
            "realm_name": self.realm_name,
            "era": self.era,
            "premise": self.premise,
            "opening_scene": self.opening_scene,
            "world_state": self.world_state,
            "active_crises": list(self.active_crises),
            "opening_choices": list(self.opening_choices),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "Scenario":
        if not isinstance(raw, dict):
            raise ValueError("Scenario data is missing or invalid.")
        return cls(
            title=str(raw.get("title", "Безымянное царствование")).strip(),
            ruler_name=str(raw.get("ruler_name", "Аноним")).strip(),
            ruler_title=str(raw.get("ruler_title", "Правитель")).strip(),
            realm_name=str(raw.get("realm_name", "Неназванная держава")).strip(),
            era=str(raw.get("era", "Неопределенная эпоха")).strip(),
            premise=str(raw.get("premise", "")).strip(),
            opening_scene=str(raw.get("opening_scene", "")).strip(),
            world_state=str(raw.get("world_state", "")).strip(),
            active_crises=as_clean_text_list(raw.get("active_crises")),
            opening_choices=as_clean_text_list(raw.get("opening_choices")),
        )


@dataclass(slots=True)
class AdvisorReport:
    agent_id: str
    display_name: str
    title: str
    headline: str
    stance: str
    summary: str
    opportunities: list[str]
    risks: list[str]
    recommendation: str
    urgency: int
    predicted_impacts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "title": self.title,
            "headline": self.headline,
            "stance": self.stance,
            "summary": self.summary,
            "opportunities": list(self.opportunities),
            "risks": list(self.risks),
            "recommendation": self.recommendation,
            "urgency": self.urgency,
            "predicted_impacts": dict(self.predicted_impacts),
        }

    @classmethod
    def from_dict(cls, raw: Any, spec: AdvisorSpec) -> "AdvisorReport":
        if not isinstance(raw, dict):
            raw = {}
        urgency = raw.get("urgency", 5)
        try:
            urgency_value = clamp(int(round(float(urgency))), 1, 10)
        except (TypeError, ValueError):
            urgency_value = 5
        return cls(
            agent_id=spec.identifier,
            display_name=spec.display_name,
            title=spec.title,
            headline=str(raw.get("headline", "Совет без заголовка")).strip()
            or "Совет без заголовка",
            stance=str(raw.get("stance", "warn")).strip() or "warn",
            summary=str(raw.get("summary", "Советник промолчал.")).strip()
            or "Советник промолчал.",
            opportunities=as_clean_text_list(raw.get("opportunities")),
            risks=as_clean_text_list(raw.get("risks")),
            recommendation=str(raw.get("recommendation", "Действуйте осторожно.")).strip()
            or "Действуйте осторожно.",
            urgency=urgency_value,
            predicted_impacts=as_delta_map(raw.get("predicted_impacts")),
        )


@dataclass(slots=True)
class TurnResolution:
    title: str
    scene: str
    council_echo: str
    outcome_summary: str
    world_news: list[str]
    private_reflection: str
    court_mood: str
    updated_world_state: str
    new_crises: list[str]
    choices: list[str]
    stat_changes: dict[str, int]
    updated_stats: RealmStats

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "scene": self.scene,
            "council_echo": self.council_echo,
            "outcome_summary": self.outcome_summary,
            "world_news": list(self.world_news),
            "private_reflection": self.private_reflection,
            "court_mood": self.court_mood,
            "updated_world_state": self.updated_world_state,
            "new_crises": list(self.new_crises),
            "choices": list(self.choices),
            "stat_changes": dict(self.stat_changes),
            "updated_stats": self.updated_stats.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Any, current_stats: RealmStats) -> "TurnResolution":
        if not isinstance(raw, dict):
            raw = {}
        stat_changes = as_delta_map(raw.get("stat_changes"))
        updated_stats_raw = raw.get("updated_stats")
        if isinstance(updated_stats_raw, dict):
            updated_stats = RealmStats.from_dict(updated_stats_raw)
        else:
            updated_stats = current_stats.apply(stat_changes)
        return cls(
            title=str(raw.get("title", "Последствия указа")).strip()
            or "Последствия указа",
            scene=str(raw.get("scene", "")).strip()
            or "Я ощутил, как власть снова требует цены.",
            council_echo=str(raw.get("council_echo", "")).strip()
            or "Совет спорил, но ждал лишь моего слова.",
            outcome_summary=str(raw.get("outcome_summary", "")).strip()
            or "Указ изменил равновесие во дворце.",
            world_news=as_clean_text_list(raw.get("world_news")),
            private_reflection=str(raw.get("private_reflection", "")).strip()
            or "Власть не позволяет роскоши сомневаться слишком долго.",
            court_mood=str(raw.get("court_mood", "")).strip()
            or "Двор настороженно следит за каждым жестом.",
            updated_world_state=str(raw.get("updated_world_state", "")).strip()
            or "Мир затаил дыхание.",
            new_crises=as_clean_text_list(raw.get("new_crises")),
            choices=as_clean_text_list(raw.get("choices")),
            stat_changes=stat_changes,
            updated_stats=updated_stats if updated_stats.to_dict() != RealmStats().to_dict() else current_stats.apply(stat_changes),
        )


@dataclass(slots=True)
class AgendaSnapshotMatter:
    key: str
    kind: str
    title: str
    source: str
    summary: str
    pressure_stat: str
    urgency: int
    options: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "title": self.title,
            "source": self.source,
            "summary": self.summary,
            "pressure_stat": self.pressure_stat,
            "urgency": self.urgency,
            "options": list(self.options),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "AgendaSnapshotMatter":
        payload = raw if isinstance(raw, dict) else {}
        urgency_raw = payload.get("urgency", 1)
        try:
            urgency_value = clamp(int(urgency_raw), 1, 5)
        except (TypeError, ValueError):
            urgency_value = 1
        return cls(
            key=str(payload.get("key", "")).strip(),
            kind=str(payload.get("kind", "")).strip(),
            title=str(payload.get("title", "")).strip(),
            source=str(payload.get("source", "")).strip(),
            summary=str(payload.get("summary", "")).strip(),
            pressure_stat=str(payload.get("pressure_stat", "")).strip(),
            urgency=urgency_value,
            options=list(payload.get("options", [])) if isinstance(payload.get("options"), list) else [],
        )


@dataclass(slots=True)
class AgendaSnapshot:
    time_key: str
    start_date_iso: str
    end_date_iso: str
    season_key: str
    season_label: str
    fingerprint: str
    audiences: list[AgendaSnapshotMatter] = field(default_factory=list)
    events: list[AgendaSnapshotMatter] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "time_key": self.time_key,
            "start_date_iso": self.start_date_iso,
            "end_date_iso": self.end_date_iso,
            "season_key": self.season_key,
            "season_label": self.season_label,
            "fingerprint": self.fingerprint,
            "audiences": [item.to_dict() for item in self.audiences],
            "events": [item.to_dict() for item in self.events],
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "AgendaSnapshot":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            time_key=str(payload.get("time_key", "")).strip(),
            start_date_iso=str(payload.get("start_date_iso", "")).strip(),
            end_date_iso=str(payload.get("end_date_iso", "")).strip(),
            season_key=str(payload.get("season_key", "")).strip(),
            season_label=str(payload.get("season_label", "")).strip(),
            fingerprint=str(payload.get("fingerprint", "")).strip(),
            audiences=[
                AgendaSnapshotMatter.from_dict(item)
                for item in payload.get("audiences", [])
                if isinstance(item, dict)
            ],
            events=[
                AgendaSnapshotMatter.from_dict(item)
                for item in payload.get("events", [])
                if isinstance(item, dict)
            ],
        )


@dataclass(slots=True)
class HistoryEntry:
    turn: int
    decree: str
    resolution_title: str
    summary: str
    stat_changes: dict[str, int]
    advisors: list[dict[str, Any]]
    time_label: str = ""
    date_iso: str = ""
    audiences: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    journal_entry: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn": self.turn,
            "decree": self.decree,
            "resolution_title": self.resolution_title,
            "summary": self.summary,
            "stat_changes": dict(self.stat_changes),
            "advisors": list(self.advisors),
            "time_label": self.time_label,
            "date_iso": self.date_iso,
            "audiences": list(self.audiences),
            "events": list(self.events),
            "journal_entry": self.journal_entry,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "HistoryEntry":
        if not isinstance(raw, dict):
            raise ValueError("History entry is invalid.")
        turn = raw.get("turn", 1)
        try:
            turn_value = max(1, int(turn))
        except (TypeError, ValueError):
            turn_value = 1
        return cls(
            turn=turn_value,
            decree=str(raw.get("decree", "")).strip(),
            resolution_title=str(raw.get("resolution_title", "")).strip(),
            summary=str(raw.get("summary", "")).strip(),
            stat_changes=as_delta_map(raw.get("stat_changes")),
            advisors=list(raw.get("advisors", [])) if isinstance(raw.get("advisors"), list) else [],
            time_label=str(raw.get("time_label", "")).strip(),
            date_iso=str(raw.get("date_iso", "")).strip(),
            audiences=list(raw.get("audiences", [])) if isinstance(raw.get("audiences"), list) else [],
            events=list(raw.get("events", [])) if isinstance(raw.get("events"), list) else [],
            journal_entry=str(raw.get("journal_entry", "")).strip(),
        )


@dataclass(slots=True)
class GameState:
    scenario: Scenario
    turn: int
    stats: RealmStats
    world_state: str
    active_crises: list[str] = field(default_factory=list)
    court_mood: str = ""
    last_scene: str = ""
    current_date_iso: str = INITIAL_GAME_DATE.isoformat()
    history: list[HistoryEntry] = field(default_factory=list)
    agenda_snapshot: AgendaSnapshot | None = None
    npc_registry: NpcRegistry = field(default_factory=NpcRegistry)

    @property
    def current_date(self) -> date:
        return parse_game_date(self.current_date_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario.to_dict(),
            "turn": self.turn,
            "stats": self.stats.to_dict(),
            "world_state": self.world_state,
            "active_crises": list(self.active_crises),
            "court_mood": self.court_mood,
            "last_scene": self.last_scene,
            "current_date_iso": self.current_date_iso,
            "history": [entry.to_dict() for entry in self.history],
            "agenda_snapshot": self.agenda_snapshot.to_dict() if self.agenda_snapshot is not None else None,
            "npc_registry": self.npc_registry.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "GameState":
        if not isinstance(raw, dict):
            raise ValueError("Game state is missing or invalid.")
        turn = raw.get("turn", 1)
        try:
            turn_value = max(1, int(turn))
        except (TypeError, ValueError):
            turn_value = 1
        return cls(
            scenario=Scenario.from_dict(raw.get("scenario", {})),
            turn=turn_value,
            stats=RealmStats.from_dict(raw.get("stats", {})),
            world_state=str(raw.get("world_state", "")).strip(),
            active_crises=as_clean_text_list(raw.get("active_crises")),
            court_mood=str(raw.get("court_mood", "")).strip(),
            last_scene=str(raw.get("last_scene", "")).strip(),
            current_date_iso=str(raw.get("current_date_iso", INITIAL_GAME_DATE.isoformat())).strip() or INITIAL_GAME_DATE.isoformat(),
            history=[
                HistoryEntry.from_dict(item)
                for item in raw.get("history", [])
                if isinstance(item, dict)
            ],
            agenda_snapshot=AgendaSnapshot.from_dict(raw.get("agenda_snapshot"))
            if isinstance(raw.get("agenda_snapshot"), dict)
            else None,
            npc_registry=NpcRegistry.from_dict(raw.get("npc_registry")),
        )

    def apply_resolution(
        self,
        decree: str,
        reports: list[AdvisorReport],
        resolution: TurnResolution,
        journal_entry: str = "",
        *,
        time_label: str = "",
        current_date_iso: str = "",
        audiences: list[dict[str, Any]] | None = None,
        events: list[dict[str, Any]] | None = None,
    ) -> None:
        self.history.append(
            HistoryEntry(
                turn=self.turn,
                decree=decree,
                resolution_title=resolution.title,
                summary=resolution.outcome_summary,
                stat_changes=dict(resolution.stat_changes),
                advisors=[report.to_dict() for report in reports],
                time_label=time_label,
                date_iso=current_date_iso,
                audiences=list(audiences or []),
                events=list(events or []),
                journal_entry=journal_entry,
            )
        )
        self.turn += 1
        self.stats = resolution.updated_stats
        self.world_state = resolution.updated_world_state
        self.active_crises = list(resolution.new_crises)
        self.court_mood = resolution.court_mood
        self.last_scene = resolution.scene
        self.agenda_snapshot = None
        if current_date_iso:
            self.current_date_iso = current_date_iso
