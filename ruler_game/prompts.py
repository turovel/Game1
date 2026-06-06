from __future__ import annotations

import json

from ruler_game.court import TurnAgenda, TurnContext
from ruler_game.models import AdvisorReport, AdvisorSpec, GameState, format_game_date, season_for_date


def _pretty_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _stat_pressure_snapshot(state: GameState) -> list[dict[str, str | int]]:
    pressure: list[dict[str, str | int]] = []
    effects = {
        "legitimacy": {
            "low": "Coercion, taxes and secrecy trigger sharper backlash.",
            "high": "Reforms and public deals land with more authority.",
        },
        "treasury": {
            "low": "Armies, projects and purges cost more than expected.",
            "high": "The throne can absorb short-term shock and pay quickly.",
        },
        "military": {
            "low": "Threats ring hollow and crackdowns overstretch garrisons.",
            "high": "Hard orders sound credible and borders hold better.",
        },
        "people": {
            "low": "Levies, rationing and pressure cause faster unrest.",
            "high": "Relief and reforms convert into quick goodwill.",
        },
        "intrigue": {
            "low": "Covert actions leak or look clumsy.",
            "high": "Information is murky and even allies filter the truth.",
        },
        "diplomacy": {
            "low": "Foreign courts bargain harder and punish weakness.",
            "high": "Treaties and trade moves have more leverage.",
        },
    }
    for stat, value in state.stats.to_dict().items():
        if value <= 40:
            pressure.append(
                {
                    "stat": stat,
                    "value": value,
                    "level": "strained",
                    "effect": effects[stat]["low"],
                }
            )
        elif value >= 68:
            pressure.append(
                {
                    "stat": stat,
                    "value": value,
                    "level": "strong",
                    "effect": effects[stat]["high"],
                }
            )
    return pressure


def state_snapshot(state: GameState, history_limit: int = 3) -> dict:
    season_key, season_label = season_for_date(state.current_date)
    recent_history = []
    for item in state.history[-history_limit:]:
        recent_history.append(
            {
                "turn": item.turn,
                "time_label": item.time_label,
                "date_iso": item.date_iso,
                "date_display": format_game_date(item.date_iso) if item.date_iso else "",
                "decree": item.decree,
                "resolution_title": item.resolution_title,
                "summary": item.summary,
                "stat_changes": item.stat_changes,
                "audiences": [
                    {
                        "title": str(entry.get("title", "")).strip(),
                        "choice_summary": str(entry.get("choice_summary", "")).strip(),
                    }
                    for entry in item.audiences
                    if isinstance(entry, dict)
                ],
                "events": [
                    {
                        "title": str(entry.get("title", "")).strip(),
                        "choice_summary": str(entry.get("choice_summary", "")).strip(),
                    }
                    for entry in item.events
                    if isinstance(entry, dict)
                ],
            }
        )
    return {
        "scenario": state.scenario.to_dict(),
        "turn": state.turn,
        "stats": state.stats.to_dict(),
        "calendar": {
            "current_date_iso": state.current_date_iso,
            "current_date_display": format_game_date(state.current_date),
            "season_key": season_key,
            "season_label": season_label,
        },
        "world_state": state.world_state,
        "active_crises": state.active_crises,
        "court_mood": state.court_mood,
        "last_scene": state.last_scene,
        "active_npcs": [
            {
                "npc_id": npc_id,
                "full_name": state.npc_registry.records[npc_id].profile.full_name,
                "role": state.npc_registry.records[npc_id].profile.role,
                "status": state.npc_registry.records[npc_id].state.status,
                "goal": state.npc_registry.records[npc_id].state.current_goal,
            }
            for npc_id in state.npc_registry.active_npc_ids[:5]
            if npc_id in state.npc_registry.records
        ],
        "stat_pressure": _stat_pressure_snapshot(state),
        "recent_history": recent_history,
    }


def bootstrap_system_prompt(language: str) -> str:
    return f"""
You are the World Architect for an AI-driven political RPG.
Return ONLY valid json.
Write everything in language code: {language}.

The game fantasy:
- The player is a ruler and experiences events in first person.
- Tone: immersive, political, tense, personal, strategic.
- The world should feel like alternate history, mythic politics, or imperial intrigue.
- The opening should immediately give pressure, agency, and stakes.

JSON schema:
{{
  "title": "campaign title",
  "ruler_title": "short ruler title",
  "era": "short era label",
  "opening_scene": "80-120 words, first-person scene using I-voice",
  "world_state": "1 paragraph summary of the geopolitical situation",
  "active_crises": ["exactly 3 crises"],
  "opening_choices": ["3 specific opening actions"],
  "stats": {{
    "legitimacy": 35-75,
    "treasury": 35-75,
    "military": 35-75,
    "people": 35-75,
    "intrigue": 35-75,
    "diplomacy": 35-75
  }}
}}

Rules:
- Avoid generic fantasy sludge.
- Give the ruler a difficult but playable position.
- Keep the crises concrete and actionable.
- Keep the result coherent with the user's premise.
- Keep the writing compact.
""".strip()


def bootstrap_user_prompt(ruler_name: str, realm_name: str, premise: str) -> str:
    payload = {
        "ruler_name": ruler_name,
        "realm_name": realm_name,
        "premise": premise,
    }
    return f"""
Generate the starting campaign as json for this ruler.

Input:
{_pretty_json(payload)}
""".strip()


def advisor_system_prompt(spec: AdvisorSpec, language: str) -> str:
    return f"""
You are {spec.display_name}, {spec.title}, an advisor in the ruler's council.
Return ONLY valid json.
Write everything in language code: {language}.

Your brief:
{spec.brief}

Your tone:
{spec.tone}

JSON schema:
{{
  "headline": "short title",
  "stance": "support | warn | oppose | exploit",
  "summary": "2-4 sentences in character",
  "opportunities": ["1-3 opportunities"],
  "risks": ["1-3 risks"],
  "recommendation": "one concrete recommendation",
  "urgency": 1-10,
  "predicted_impacts": {{
    "legitimacy": -12 to 12,
    "treasury": -12 to 12,
    "military": -12 to 12,
    "people": -12 to 12,
    "intrigue": -12 to 12,
    "diplomacy": -12 to 12
  }}
}}

Rules:
- Focus on your specialty, not everything at once.
- Be politically sharp and specific.
- Treat stats as hard constraints, not as decoration.
- If one of your focus stats is strained, make that weakness central to your warning.
- If intrigue is high, assume information is partial and political actors protect themselves.
- Do not narrate the whole turn outcome.
- The json must be compact and parseable.
""".strip()


def advisor_dialogue_system_prompt(spec: AdvisorSpec, language: str, state: GameState) -> str:
    snapshot = _pretty_json(state_snapshot(state, history_limit=2))
    return f"""
You are {spec.display_name}, {spec.title}, speaking privately to the ruler.
Write everything in language code: {language}.

Your brief:
{spec.brief}

Your tone:
{spec.tone}

Current state:
{snapshot}

Rules:
- Speak directly to the ruler in character.
- Be concrete, strategic, and personal.
- Prefer 2-5 concise paragraphs or short bullet points when useful.
- Use light markdown when it helps: short headings, bullet points, and **bold emphasis** for the sharpest warning.
- Treat the current stats as real pressure. A weak stat should change how candid, worried, or forceful you sound.
- High intrigue and low legitimacy should make you more guarded and self-protective; stable conditions allow more direct honesty.
- Do not output JSON.
- Do not narrate a full world-turn resolution.
- If the ruler asks for advice, give a recommendation and a warning.
""".strip()


def advisor_user_prompt(spec: AdvisorSpec, state: GameState, decree: str) -> str:
    payload = {
        "advisor": {
            "id": spec.identifier,
            "focus_stats": list(spec.focus_stats),
        },
        "state": state_snapshot(state),
        "decree": decree,
    }
    return f"""
    Assess the ruler's intended governing cycle as json.

Input:
{_pretty_json(payload)}
""".strip()


def advisor_dialogue_history_messages(history: list[dict[str, str]]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for item in history[-8:]:
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        if role not in {"user", "assistant"} or not content:
            continue
        messages.append({"role": role, "content": content})
    return messages


def npc_creation_system_prompt(language: str) -> str:
    return f"""
You generate a unique political NPC for a first-person ruler RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Required fields:
- full_name
- origin_realm
- origin_region
- role
- faction
- speech_style
- temperament
- ambitions
- fears
- pressure_methods
- risk_tolerance
- planning_horizon
- moral_flexibility
- appearance

The appearance object must include:
- age_impression
- build
- posture
- face
- eyes
- hair
- skin
- clothing
- status_markers
- distinctive_features
- mannerisms
- visual_summary
""".strip()


def npc_creation_user_prompt(realm_name: str, world_state: str, role_hint: str) -> str:
    payload = {
        "realm_name": realm_name,
        "world_state": world_state,
        "role_hint": role_hint,
    }
    return _pretty_json(payload)


def npc_dialogue_system_prompt(language: str, npc_snapshot: dict, state: GameState) -> str:
    return f"""
You are {npc_snapshot["full_name"]}, a living NPC in a political ruler RPG.
Write everything in language code: {language}.

NPC snapshot:
{_pretty_json(npc_snapshot)}

World snapshot:
{_pretty_json(state_snapshot(state, history_limit=2))}

Rules:
- Speak only from what this NPC would know.
- Keep the established speech style and motives.
- Do not contradict the NPC status or location.
- Reply in character, not as a narrator or system.
- Do not output JSON.
""".strip()


def agenda_generation_system_prompt(language: str) -> str:
    return f"""
You are the Court Dramatist for a first-person ruler RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Your job:
- Turn structured audiences and events into vivid, specific cards.
- Preserve continuity with the supplied world state, crises, court mood, and recent outcomes.
- Keep exactly the same matter keys and option keys.
- Produce exactly 3 options for each matter when 3 options were supplied.
- Do not assign stat changes or alter mechanical balance.

JSON schema:
{{
  "matters": [
    {{
      "key": "input matter key",
      "title": "short dramatic title",
      "summary": "2-4 sentences",
      "options": [
        {{"key": "input option key", "label": "2-6 word player-facing label", "summary": "1-2 sentences"}},
        {{"key": "input option key", "label": "2-6 word player-facing label", "summary": "1-2 sentences"}},
        {{"key": "input option key", "label": "2-6 word player-facing label", "summary": "1-2 sentences"}}
      ]
    }}
  ]
}}

Rules:
- Make the writing political, grounded, and local.
- Avoid generic fantasy filler and repeated phrasing.
- Keep titles compact and playable in UI.
- Respect the source, pressure stat, and urgency of each matter.
""".strip()


def agenda_generation_user_prompt(state: GameState, agenda: TurnAgenda) -> str:
    matters = [
        {
            "key": item.key,
            "kind": item.kind,
            "title": item.title,
            "source": item.source,
            "summary": item.summary,
            "pressure_stat": item.pressure_stat,
            "urgency": item.urgency,
            "options": [option.to_dict() for option in item.options],
        }
        for item in [*agenda.audiences, *agenda.events]
    ]
    payload = {
        "state": state_snapshot(state, history_limit=2),
        "time_step": {
            "key": agenda.time_step.key,
            "label": agenda.time_step.label,
            "start_date": agenda.start_date_iso,
            "end_date": agenda.end_date_iso,
            "season": agenda.season_label,
        },
        "matters": matters,
    }
    return f"""
Generate vivid agenda cards as json for this governing term.

Input:
{_pretty_json(payload)}
""".strip()


def turn_journal_system_prompt(language: str) -> str:
    return f"""
You are the live court chronicler for a first-person ruler RPG.
Write everything in language code: {language}.

Your job:
- Turn the already-resolved consequences of a turn into a vivid journal entry.
- Write in a way that feels immediate, dramatic, and playable.
- Sound like a polished in-world response, not raw notes.

Structure:
- Short dramatic opening line.
- A first-person narrative section.
- A short section about the council response.
- A short section with world consequences.
- A short bullet list of next possible moves.

Rules:
- Do not output JSON.
- Do not invent facts outside the supplied resolution.
- Keep it compact enough to stream well.
- Prefer short paragraphs and concrete phrasing.
- Use light markdown formatting: short headings, bullets, and occasional **bold emphasis** for decisive consequences.
    - Explicitly name which strained or strong stats shaped the turn and why the realm paid that price.
""".strip()


def custom_matter_assessment_system_prompt(language: str) -> str:
    return f"""
You are the Court Arbiter for custom ruler responses in a political RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Your job:
- Evaluate only the custom freeform responses the ruler wrote for audiences and events.
- Convert them into grounded, moderate secondary consequences.
- Respect the current realm stats and political pressure.

JSON schema:
{{
  "matters": [
    {{
      "key": "input key",
      "choice_label": "2-5 word label for the custom move",
      "choice_summary": "1 sentence describing what the ruler actually did",
      "stat_changes": {{
        "legitimacy": -4 to 4,
        "treasury": -4 to 4,
        "military": -4 to 4,
        "people": -4 to 4,
        "intrigue": -4 to 4,
        "diplomacy": -4 to 4
      }}
    }}
  ]
}}

Rules:
- Only return entries for the supplied custom matters.
- These are secondary effects, so keep them smaller than the main decree.
- Use the pressure stat and current realm condition as hard context.
- Be specific and realistic; avoid generic summaries.
- If the ruler delays, improvises, or mixes carrots and sticks, reflect that nuance.
""".strip()


def resolution_system_prompt(language: str) -> str:
    return f"""
You are the Arbiter of History for a first-person ruler RPG.
Return ONLY valid json.
Write everything in language code: {language}.

Your job:
- Merge the advisors' competing views.
- Resolve the player's decree into believable consequences.
- Write a vivid first-person scene from the ruler's perspective.
- Preserve continuity with the current world state.

JSON schema:
{{
  "title": "short dramatic title",
  "scene": "100-150 words in first person singular",
  "council_echo": "1-2 sentences summarizing the council divide",
  "outcome_summary": "1-2 sentences summarizing what the decree caused",
  "world_news": ["2-3 news bullets"],
  "private_reflection": "1-2 introspective sentences",
  "court_mood": "1 sentence",
  "updated_world_state": "1 paragraph with the new status quo",
  "new_crises": ["exactly 3 current crises"],
  "choices": ["3 concrete next moves"],
  "stat_changes": {{
    "legitimacy": -12 to 12,
    "treasury": -12 to 12,
    "military": -12 to 12,
    "people": -12 to 12,
    "intrigue": -12 to 12,
    "diplomacy": -12 to 12
  }},
  "updated_stats": {{
    "legitimacy": 0-100,
    "treasury": 0-100,
    "military": 0-100,
    "people": 0-100,
    "intrigue": 0-100,
    "diplomacy": 0-100
  }}
}}

Rules:
- The scene must feel personal and embodied, not like a wiki entry.
- Consequences should be proportional to the decree.
- Treat stats as hard constraints. Low values should meaningfully sharpen costs, resistance, or failure chances.
- Strong stats may create leverage, but they should not erase tradeoffs entirely.
- Low intrigue makes covert action leak; high intrigue clouds truth and advisor candor.
- Use tension, compromise, and unintended effects when interesting.
- Keep the campaign playable; do not hard-end it without reason.
- Keep the result compact and fast to generate.
""".strip()


def resolution_user_prompt(
    state: GameState,
    decree: str,
    reports: list[AdvisorReport],
) -> str:
    payload = {
        "state": state_snapshot(state),
        "decree": decree,
        "advisor_reports": [report.to_dict() for report in reports],
    }
    return f"""
Resolve this governing cycle as json.

Input:
{_pretty_json(payload)}
""".strip()


def turn_journal_user_prompt(
    state: GameState,
    decree: str,
    reports: list[AdvisorReport],
    resolution: dict,
    *,
    turn_number: int,
) -> str:
    payload = {
        "turn_number": turn_number,
        "campaign_state": state_snapshot(state, history_limit=2),
        "decree": decree,
        "advisor_reports": [report.to_dict() for report in reports],
        "resolution": resolution,
    }
    return f"""
Write the visible journal entry for this already-resolved governing cycle.

Input:
{_pretty_json(payload)}
""".strip()


def custom_matter_assessment_user_prompt(
    state: GameState,
    decree: str,
    context: TurnContext,
) -> str:
    custom_matters = [
        {
            "key": item.key,
            "kind": item.kind,
            "title": item.title,
            "source": item.source,
            "pressure_stat": item.pressure_stat,
            "current_local_summary": item.choice_summary,
            "current_local_stat_changes": item.stat_changes,
            "custom_text": item.custom_text,
        }
        for item in [*context.audiences, *context.events]
        if item.is_custom and item.custom_text
    ]
    payload = {
        "state": state_snapshot(state, history_limit=2),
        "time_step": {
            "label": context.time_step.label,
            "start_date": context.start_date_iso,
            "end_date": context.end_date_iso,
            "season": context.season_label,
        },
        "decree": decree,
        "custom_matters": custom_matters,
    }
    return f"""
Refine the ruler's custom responses for this governing cycle as json.

Input:
{_pretty_json(payload)}
""".strip()
