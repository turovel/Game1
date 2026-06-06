from __future__ import annotations

from collections.abc import Callable

from ruler_game.agents import CouncilDirector
from ruler_game.llm import DeepSeekRequestError
from ruler_game.models import GameState
from ruler_game.npc_models import NpcRecord


class NpcDirector:
    def __init__(self, primary: CouncilDirector, fallback: CouncilDirector):
        self.primary = primary
        self.fallback = fallback

    def generate_profile(self, realm_name: str, world_state: str, role_hint: str) -> dict:
        try:
            return self.primary.generate_npc_profile(realm_name, world_state, role_hint)
        except DeepSeekRequestError:
            return self.fallback.generate_npc_profile(realm_name, world_state, role_hint)

    def chat(self, state: GameState, record: NpcRecord, user_message: str) -> str:
        npc_summary = self._npc_summary(record)
        try:
            return self.primary.npc_dialogue(state, npc_summary, user_message)
        except DeepSeekRequestError:
            return self.fallback.npc_dialogue(state, npc_summary, user_message)

    def stream_chat(
        self,
        state: GameState,
        record: NpcRecord,
        user_message: str,
        on_delta: Callable[[str], None],
    ) -> str:
        npc_summary = self._npc_summary(record)
        try:
            return self.primary.stream_npc_dialogue(state, npc_summary, user_message, on_delta)
        except DeepSeekRequestError:
            return self.fallback.stream_npc_dialogue(state, npc_summary, user_message, on_delta)

    def _npc_summary(self, record: NpcRecord) -> dict:
        return {
            "npc_id": record.profile.npc_id,
            "full_name": record.profile.full_name,
            "role": record.profile.role,
            "speech_style": record.profile.speech_style,
            "temperament": record.profile.temperament,
            "goal": record.state.current_goal,
            "status": record.state.status,
            "location": record.state.current_location_label,
            "memory": record.memory.to_dict(),
        }
