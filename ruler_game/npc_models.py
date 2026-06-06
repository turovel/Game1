from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _clean_text_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(item).strip() for item in values if str(item).strip()]


def _clean_conversation_log(values: Any) -> list[dict[str, str]]:
    if not isinstance(values, list):
        return []
    cleaned: list[dict[str, str]] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        if role and content:
            cleaned.append({"role": role, "content": content})
    return cleaned


@dataclass(slots=True)
class NpcAppearanceProfile:
    age_impression: str = ""
    build: str = ""
    posture: str = ""
    face: str = ""
    eyes: str = ""
    hair: str = ""
    skin: str = ""
    clothing: str = ""
    status_markers: list[str] = field(default_factory=list)
    distinctive_features: list[str] = field(default_factory=list)
    mannerisms: list[str] = field(default_factory=list)
    visual_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "age_impression": self.age_impression,
            "build": self.build,
            "posture": self.posture,
            "face": self.face,
            "eyes": self.eyes,
            "hair": self.hair,
            "skin": self.skin,
            "clothing": self.clothing,
            "status_markers": list(self.status_markers),
            "distinctive_features": list(self.distinctive_features),
            "mannerisms": list(self.mannerisms),
            "visual_summary": self.visual_summary,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcAppearanceProfile":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            age_impression=str(payload.get("age_impression", "")).strip(),
            build=str(payload.get("build", "")).strip(),
            posture=str(payload.get("posture", "")).strip(),
            face=str(payload.get("face", "")).strip(),
            eyes=str(payload.get("eyes", "")).strip(),
            hair=str(payload.get("hair", "")).strip(),
            skin=str(payload.get("skin", "")).strip(),
            clothing=str(payload.get("clothing", "")).strip(),
            status_markers=_clean_text_list(payload.get("status_markers")),
            distinctive_features=_clean_text_list(payload.get("distinctive_features")),
            mannerisms=_clean_text_list(payload.get("mannerisms")),
            visual_summary=str(payload.get("visual_summary", "")).strip(),
        )


@dataclass(slots=True)
class NpcProfile:
    npc_id: str = ""
    full_name: str = ""
    origin_realm: str = ""
    origin_region: str = ""
    role: str = ""
    faction: str = ""
    speech_style: str = ""
    temperament: str = ""
    ambitions: list[str] = field(default_factory=list)
    fears: list[str] = field(default_factory=list)
    pressure_methods: list[str] = field(default_factory=list)
    risk_tolerance: str = ""
    planning_horizon: str = ""
    moral_flexibility: str = ""
    appearance: NpcAppearanceProfile = field(default_factory=NpcAppearanceProfile)

    def to_dict(self) -> dict[str, Any]:
        return {
            "npc_id": self.npc_id,
            "full_name": self.full_name,
            "origin_realm": self.origin_realm,
            "origin_region": self.origin_region,
            "role": self.role,
            "faction": self.faction,
            "speech_style": self.speech_style,
            "temperament": self.temperament,
            "ambitions": list(self.ambitions),
            "fears": list(self.fears),
            "pressure_methods": list(self.pressure_methods),
            "risk_tolerance": self.risk_tolerance,
            "planning_horizon": self.planning_horizon,
            "moral_flexibility": self.moral_flexibility,
            "appearance": self.appearance.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcProfile":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            npc_id=str(payload.get("npc_id", "")).strip(),
            full_name=str(payload.get("full_name", "")).strip(),
            origin_realm=str(payload.get("origin_realm", "")).strip(),
            origin_region=str(payload.get("origin_region", "")).strip(),
            role=str(payload.get("role", "")).strip(),
            faction=str(payload.get("faction", "")).strip(),
            speech_style=str(payload.get("speech_style", "")).strip(),
            temperament=str(payload.get("temperament", "")).strip(),
            ambitions=_clean_text_list(payload.get("ambitions")),
            fears=_clean_text_list(payload.get("fears")),
            pressure_methods=_clean_text_list(payload.get("pressure_methods")),
            risk_tolerance=str(payload.get("risk_tolerance", "")).strip(),
            planning_horizon=str(payload.get("planning_horizon", "")).strip(),
            moral_flexibility=str(payload.get("moral_flexibility", "")).strip(),
            appearance=NpcAppearanceProfile.from_dict(payload.get("appearance")),
        )


@dataclass(slots=True)
class NpcState:
    status: str = "unavailable"
    current_realm: str = ""
    current_region: str = ""
    current_location_label: str = ""
    travel_target: str = ""
    travel_eta_terms: int = 0
    is_alive: bool = True
    is_known_to_player: bool = False
    is_chat_available: bool = False
    activity_tier: str = "background"
    current_goal: str = ""
    current_pressure: str = ""
    last_seen_turn: int = 0
    availability_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "current_realm": self.current_realm,
            "current_region": self.current_region,
            "current_location_label": self.current_location_label,
            "travel_target": self.travel_target,
            "travel_eta_terms": self.travel_eta_terms,
            "is_alive": self.is_alive,
            "is_known_to_player": self.is_known_to_player,
            "is_chat_available": self.is_chat_available,
            "activity_tier": self.activity_tier,
            "current_goal": self.current_goal,
            "current_pressure": self.current_pressure,
            "last_seen_turn": self.last_seen_turn,
            "availability_reason": self.availability_reason,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcState":
        payload = raw if isinstance(raw, dict) else {}
        try:
            travel_eta_terms = max(0, int(payload.get("travel_eta_terms", 0)))
        except (TypeError, ValueError):
            travel_eta_terms = 0
        try:
            last_seen_turn = max(0, int(payload.get("last_seen_turn", 0)))
        except (TypeError, ValueError):
            last_seen_turn = 0
        return cls(
            status=str(payload.get("status", "unavailable")).strip() or "unavailable",
            current_realm=str(payload.get("current_realm", "")).strip(),
            current_region=str(payload.get("current_region", "")).strip(),
            current_location_label=str(payload.get("current_location_label", "")).strip(),
            travel_target=str(payload.get("travel_target", "")).strip(),
            travel_eta_terms=travel_eta_terms,
            is_alive=bool(payload.get("is_alive", True)),
            is_known_to_player=bool(payload.get("is_known_to_player", False)),
            is_chat_available=bool(payload.get("is_chat_available", False)),
            activity_tier=str(payload.get("activity_tier", "background")).strip() or "background",
            current_goal=str(payload.get("current_goal", "")).strip(),
            current_pressure=str(payload.get("current_pressure", "")).strip(),
            last_seen_turn=last_seen_turn,
            availability_reason=str(payload.get("availability_reason", "")).strip(),
        )


@dataclass(slots=True)
class NpcRelationshipState:
    trust: int = 0
    respect: int = 0
    fear: int = 0
    dependency: int = 0
    hostility_hidden: int = 0
    stance_to_player: str = "neutral"
    stance_to_court: str = "neutral"
    stance_to_faction: str = "neutral"
    notable_links: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trust": self.trust,
            "respect": self.respect,
            "fear": self.fear,
            "dependency": self.dependency,
            "hostility_hidden": self.hostility_hidden,
            "stance_to_player": self.stance_to_player,
            "stance_to_court": self.stance_to_court,
            "stance_to_faction": self.stance_to_faction,
            "notable_links": list(self.notable_links),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcRelationshipState":
        payload = raw if isinstance(raw, dict) else {}

        def parse_int(key: str) -> int:
            try:
                return int(payload.get(key, 0))
            except (TypeError, ValueError):
                return 0

        return cls(
            trust=parse_int("trust"),
            respect=parse_int("respect"),
            fear=parse_int("fear"),
            dependency=parse_int("dependency"),
            hostility_hidden=parse_int("hostility_hidden"),
            stance_to_player=str(payload.get("stance_to_player", "neutral")).strip() or "neutral",
            stance_to_court=str(payload.get("stance_to_court", "neutral")).strip() or "neutral",
            stance_to_faction=str(payload.get("stance_to_faction", "neutral")).strip() or "neutral",
            notable_links=_clean_text_list(payload.get("notable_links")),
        )


@dataclass(slots=True)
class NpcMemoryDigest:
    key_events: list[str] = field(default_factory=list)
    player_promises: list[str] = field(default_factory=list)
    recent_offscreen_actions: list[str] = field(default_factory=list)
    conversation_log: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_events": list(self.key_events),
            "player_promises": list(self.player_promises),
            "recent_offscreen_actions": list(self.recent_offscreen_actions),
            "conversation_log": list(self.conversation_log),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcMemoryDigest":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            key_events=_clean_text_list(payload.get("key_events")),
            player_promises=_clean_text_list(payload.get("player_promises")),
            recent_offscreen_actions=_clean_text_list(payload.get("recent_offscreen_actions")),
            conversation_log=_clean_conversation_log(payload.get("conversation_log")),
        )


@dataclass(slots=True)
class NpcRecord:
    profile: NpcProfile = field(default_factory=NpcProfile)
    state: NpcState = field(default_factory=NpcState)
    relationship: NpcRelationshipState = field(default_factory=NpcRelationshipState)
    memory: NpcMemoryDigest = field(default_factory=NpcMemoryDigest)

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile.to_dict(),
            "state": self.state.to_dict(),
            "relationship": self.relationship.to_dict(),
            "memory": self.memory.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcRecord":
        payload = raw if isinstance(raw, dict) else {}
        return cls(
            profile=NpcProfile.from_dict(payload.get("profile")),
            state=NpcState.from_dict(payload.get("state")),
            relationship=NpcRelationshipState.from_dict(payload.get("relationship")),
            memory=NpcMemoryDigest.from_dict(payload.get("memory")),
        )


@dataclass(slots=True)
class NpcRegistry:
    records: dict[str, NpcRecord] = field(default_factory=dict)
    known_npc_ids: list[str] = field(default_factory=list)
    active_npc_ids: list[str] = field(default_factory=list)
    foreground_npc_ids: list[str] = field(default_factory=list)
    last_simulated_turn: int = 0
    last_simulated_time_key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "records": {
                npc_id: record.to_dict()
                for npc_id, record in self.records.items()
            },
            "known_npc_ids": list(self.known_npc_ids),
            "active_npc_ids": list(self.active_npc_ids),
            "foreground_npc_ids": list(self.foreground_npc_ids),
            "last_simulated_turn": self.last_simulated_turn,
            "last_simulated_time_key": self.last_simulated_time_key,
        }

    @classmethod
    def from_dict(cls, raw: Any) -> "NpcRegistry":
        payload = raw if isinstance(raw, dict) else {}
        records_raw = payload.get("records", {})
        records = {
            str(npc_id).strip(): NpcRecord.from_dict(record)
            for npc_id, record in records_raw.items()
            if str(npc_id).strip() and isinstance(record, dict)
        } if isinstance(records_raw, dict) else {}
        try:
            last_simulated_turn = max(0, int(payload.get("last_simulated_turn", 0)))
        except (TypeError, ValueError):
            last_simulated_turn = 0
        return cls(
            records=records,
            known_npc_ids=_clean_text_list(payload.get("known_npc_ids")),
            active_npc_ids=_clean_text_list(payload.get("active_npc_ids")),
            foreground_npc_ids=_clean_text_list(payload.get("foreground_npc_ids")),
            last_simulated_turn=last_simulated_turn,
            last_simulated_time_key=str(payload.get("last_simulated_time_key", "")).strip(),
        )


@dataclass(slots=True)
class NpcWorldUpdate:
    arrivals: list[str] = field(default_factory=list)
    departures: list[str] = field(default_factory=list)
    agenda_hooks: list[dict[str, str]] = field(default_factory=list)
    world_news: list[str] = field(default_factory=list)
