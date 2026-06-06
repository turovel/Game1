from __future__ import annotations

import hashlib
import random

from ruler_game.models import GameState, RealmStats, Scenario
from ruler_game.npc_models import (
    NpcAppearanceProfile,
    NpcMemoryDigest,
    NpcProfile,
    NpcRecord,
    NpcRegistry,
    NpcRelationshipState,
    NpcState,
    NpcWorldUpdate,
)


def seed_initial_npc_registry(scenario: Scenario, stats: RealmStats) -> NpcRegistry:
    seed_text = f"{scenario.title}|{scenario.realm_name}|{scenario.ruler_name}|{scenario.premise}"
    seed = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:12], 16)
    rng = random.Random(seed)
    del stats

    foreign_realms = ["Oris", "Velas", "Ilyr", scenario.realm_name]
    regions = ["Capital", "River March", "Ash Frontier", "Southern Port", "Monastery Vale"]
    factions = ["Amber Court", "River Guilds", "Border League", "Cathedral Chapter", "Silent Ledger"]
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
        "Win a provincial command.",
        "Bind the throne to a favor.",
    ]
    fears = [
        "Open humiliation.",
        "Loss of patronage.",
        "Being stranded abroad.",
        "Becoming politically useless.",
    ]
    pressure_methods = ["Ceremony", "Debt", "Delay", "Rumor", "Favor trading"]
    ages = ["around thirty", "around forty", "past fifty", "young but battle-worn"]
    builds = ["lean", "broad-shouldered", "thin and severe", "compact and restless"]
    postures = [
        "upright military posture",
        "careful court poise",
        "merchant's guarded ease",
        "prayer-still composure",
    ]
    faces = [
        "narrow face with severe cheekbones",
        "round face with calculating eyes",
        "sharp jaw and tired smile",
        "lined face that never fully softens",
    ]
    eyes = ["grey watchful eyes", "dark hooded eyes", "pale steady eyes", "amber eyes that linger too long"]
    hairs = [
        "dark hair combed straight back",
        "silver hair under a traveling hood",
        "close-cropped black hair",
        "copper hair braided with thread",
    ]
    skins = [
        "weathered olive skin",
        "pale court-kept skin",
        "sun-marked skin from the roads",
        "freckled skin roughened by wind",
    ]
    clothings = {
        "Envoy": "formal ambassadorial coat with river-silk trim",
        "Merchant Prince": "layered trade robes cut for travel and display",
        "Courtier": "tailored court silks with understated house colors",
        "Border Captain": "service cloak over scarred field armor",
        "Abbess": "dark ceremonial robes edged with old gold thread",
    }
    status_markers = {
        "Envoy": "sealed diplomatic sash",
        "Merchant Prince": "ledger rings and stamped trade seals",
        "Courtier": "house signet and perfumed gloves",
        "Border Captain": "campaign clasp and frontier medals",
        "Abbess": "ivory prayer tokens and abbey seal",
    }
    features = [
        "thin scar at the jaw",
        "burn mark hidden near one temple",
        "missing fingertip on the left hand",
        "habit of never blinking first",
    ]
    mannerisms = [
        "taps two fingers before answering",
        "tilts the chin before disagreeing",
        "smooths a sleeve when buying time",
        "smiles without showing warmth",
    ]
    visual_summaries = {
        "Envoy": "A severe foreign envoy whose ceremonial precision feels like a threat.",
        "Merchant Prince": "A rich traveler who dresses like a treaty and watches like a spy.",
        "Courtier": "A polished court insider who looks harmless only from a distance.",
        "Border Captain": "A scarred officer who carries the frontier into every room.",
        "Abbess": "A composed spiritual authority whose stillness feels heavier than armor.",
    }
    goals = {
        "Envoy": "Win tariff concessions.",
        "Merchant Prince": "Open a profitable corridor.",
        "Courtier": "Climb closer to the throne.",
        "Border Captain": "Secure men and grain for the marches.",
        "Abbess": "Shape the court's moral language without open war.",
    }
    pressure_channels = ["diplomacy", "treasury", "intrigue", "people", "legitimacy"]
    roles = [
        ("Envoy", "abroad", False),
        ("Merchant Prince", "abroad", False),
        ("Courtier", "in_capital", True),
        ("Border Captain", "traveling", False),
        ("Abbess", "in_capital", True),
    ]

    records: dict[str, NpcRecord] = {}
    known_ids: list[str] = []
    used_names: set[str] = set()

    for index, (role, status, known) in enumerate(roles, start=1):
        npc_id = f"npc-{index}"
        full_name = _unique_full_name(rng, used_names)
        current_realm = scenario.realm_name if status == "in_capital" else rng.choice(foreign_realms)
        current_region = "Capital" if status == "in_capital" else rng.choice(regions)
        current_location_label = "Royal citadel" if status == "in_capital" else "On the road"
        record = NpcRecord(
            profile=NpcProfile(
                npc_id=npc_id,
                full_name=full_name,
                origin_realm=rng.choice(foreign_realms),
                origin_region=rng.choice(regions),
                role=role,
                faction=rng.choice(factions),
                speech_style=rng.choice(speech_styles),
                temperament=rng.choice(temperaments),
                ambitions=[rng.choice(ambitions)],
                fears=[rng.choice(fears)],
                pressure_methods=[rng.choice(pressure_methods)],
                risk_tolerance=rng.choice(["low", "medium", "high"]),
                planning_horizon=rng.choice(["short", "medium", "long"]),
                moral_flexibility=rng.choice(["low", "medium", "high"]),
                appearance=NpcAppearanceProfile(
                    age_impression=rng.choice(ages),
                    build=rng.choice(builds),
                    posture=rng.choice(postures),
                    face=rng.choice(faces),
                    eyes=rng.choice(eyes),
                    hair=rng.choice(hairs),
                    skin=rng.choice(skins),
                    clothing=clothings[role],
                    status_markers=[status_markers[role]],
                    distinctive_features=[rng.choice(features)],
                    mannerisms=[rng.choice(mannerisms)],
                    visual_summary=visual_summaries[role],
                ),
            ),
            state=NpcState(
                status=status,
                current_realm=current_realm,
                current_region=current_region,
                current_location_label=current_location_label,
                travel_target=scenario.realm_name if status == "traveling" else "",
                travel_eta_terms=1 if status == "traveling" else 0,
                is_alive=True,
                is_known_to_player=known,
                is_chat_available=status == "in_capital" and known,
                activity_tier="foreground" if status == "in_capital" and known else "background",
                current_goal=goals[role],
                current_pressure=rng.choice(pressure_channels),
                last_seen_turn=1 if known else 0,
                availability_reason="Available at court." if status == "in_capital" else "Not present in the capital.",
            ),
            relationship=NpcRelationshipState(),
            memory=NpcMemoryDigest(),
        )
        records[npc_id] = record
        if known:
            known_ids.append(npc_id)

    return NpcRegistry(
        records=records,
        known_npc_ids=known_ids,
        active_npc_ids=list(known_ids),
        foreground_npc_ids=list(known_ids),
        last_simulated_turn=0,
        last_simulated_time_key="",
    )


def apply_departure(record: NpcRecord, destination: str) -> None:
    full_name = record.profile.full_name.strip() or "This figure"
    record.state.status = "abroad"
    record.state.current_realm = destination.strip()
    record.state.current_region = "Foreign court"
    record.state.current_location_label = destination.strip()
    record.state.travel_target = ""
    record.state.travel_eta_terms = 0
    record.state.is_chat_available = False
    record.state.activity_tier = "active"
    record.state.availability_reason = f"{full_name} is outside the capital."


def advance_npc_world_for_term(state: GameState, time_key: str) -> NpcWorldUpdate:
    update = NpcWorldUpdate()

    for npc_id, record in state.npc_registry.records.items():
        if not record.state.is_alive:
            continue

        if record.state.status == "traveling":
            record.state.travel_eta_terms = max(0, record.state.travel_eta_terms - 1)
            if record.state.travel_eta_terms == 0 and record.state.travel_target == state.scenario.realm_name:
                record.state.status = "in_capital"
                record.state.current_realm = state.scenario.realm_name
                record.state.current_region = "Capital"
                record.state.current_location_label = "Royal citadel"
                if not record.state.is_known_to_player:
                    record.state.is_known_to_player = True
                    if npc_id not in state.npc_registry.known_npc_ids:
                        state.npc_registry.known_npc_ids.append(npc_id)
                record.state.is_chat_available = record.state.is_known_to_player
                record.state.activity_tier = "foreground" if record.state.is_known_to_player else "active"
                record.state.availability_reason = "Available at court."
                update.arrivals.append(npc_id)
                update.world_news.append(f"{record.profile.full_name} arrived in the capital.")

        elif record.state.status == "abroad" and record.profile.role == "Envoy":
            record.state.status = "traveling"
            record.state.current_location_label = "On the road"
            record.state.travel_target = state.scenario.realm_name
            record.state.travel_eta_terms = max(1, record.state.travel_eta_terms or 1)
            record.state.is_chat_available = False
            record.state.activity_tier = "active"
            record.state.availability_reason = "Traveling to court."
            update.world_news.append(f"{record.profile.full_name} set out for the capital.")

        if record.profile.role == "Envoy" and record.state.status == "in_capital":
            goal = record.state.current_goal.strip()
            update.agenda_hooks.append(
                {
                    "npc_id": npc_id,
                    "kind": "audience",
                    "title": f"Audience with {record.profile.full_name}",
                    "summary": f"{record.profile.full_name} presses {goal.lower()}" if goal else f"{record.profile.full_name} requests an audience at court.",
                }
            )

        latest = state.history[-1] if state.history else None
        if latest and record.state.is_known_to_player and record.profile.role == "Envoy":
            decree_lower = latest.decree.casefold()
            if any(word in decree_lower for word in ("мир", "союз", "договор", "trade", "peace", "treaty")):
                record.relationship.trust = min(3, record.relationship.trust + 1)
                record.relationship.respect = min(3, record.relationship.respect + 1)
            if any(word in decree_lower for word in ("казнь", "арест", "ban", "purge", "execution")):
                record.relationship.fear = min(3, record.relationship.fear + 1)
                record.relationship.hostility_hidden = min(3, record.relationship.hostility_hidden + 1)

    state.npc_registry.active_npc_ids = [
        npc_id
        for npc_id, record in state.npc_registry.records.items()
        if record.state.activity_tier in {"active", "foreground"}
    ]
    state.npc_registry.foreground_npc_ids = [
        npc_id
        for npc_id, record in state.npc_registry.records.items()
        if record.state.activity_tier == "foreground"
    ]
    state.npc_registry.last_simulated_turn = state.turn
    state.npc_registry.last_simulated_time_key = time_key
    return update


def _unique_full_name(rng: random.Random, used_names: set[str]) -> str:
    first_names = ["Lysander", "Mira", "Seren", "Corvin", "Iria", "Talos", "Veya", "Cassian"]
    last_names = ["Oris", "Vane", "Damar", "Sel", "Kareth", "Ilyr", "Thorne", "Marrow"]
    while True:
        candidate = f"{rng.choice(first_names)} {rng.choice(last_names)}"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate
