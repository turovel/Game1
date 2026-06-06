from __future__ import annotations

import argparse
import sys
import textwrap

from ruler_game.campaign import apply_turn_result
from ruler_game.config import Settings
from ruler_game.engine import GameEngine
from ruler_game.models import GameState, RealmStats, STAT_KEYS, STAT_LABELS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AI RPG о правителе с советом агентов и интеграцией DeepSeek."
    )
    parser.add_argument("--new", action="store_true", help="Начать новую кампанию.")
    parser.add_argument("--mock", action="store_true", help="Принудительно использовать mock-режим.")
    parser.add_argument("--ruler", type=str, help="Имя правителя.")
    parser.add_argument("--realm", type=str, help="Название державы.")
    parser.add_argument("--premise", type=str, help="Стартовый замысел мира.")
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings.from_env(force_mock=args.mock)
    app = RulerGameApp(settings)
    return app.run(args)


def configure_stdio() -> None:
    for stream_name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")


class RulerGameApp:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = GameEngine(settings)

    def run(self, args: argparse.Namespace) -> int:
        self._show_boot_message()
        state = self._load_or_create_state(args)
        self._render_campaign_intro(state)

        while True:
            self._render_status(state)
            decree = input("\nВаш указ или действие > ").strip()
            if not decree:
                print("Пустой ход не считается. Сформулируйте указ, интригу или приказ.")
                continue

            command = decree.lower()
            if command in {"quit", "exit", "q", "выход"}:
                self._save_state(state)
                print("Кампания сохранена. Трон подождет вашего возвращения.")
                return 0
            if command in {"save", "сохранить"}:
                self._save_state(state)
                print(f"Состояние сохранено в {self.settings.autosave_path}.")
                continue
            if command in {"status", "статус"}:
                self._render_status(state, verbose=True)
                continue
            if command in {"history", "история"}:
                self._render_history(state)
                continue
            if command in {"help", "помощь"}:
                self._render_help()
                continue

            bundle = self.engine.play_turn(state, decree)
            if bundle.warning:
                print(f"\n{bundle.warning}")

            self._render_advisor_reports(bundle.reports)
            self._render_resolution(bundle.resolution)
            apply_turn_result(
                state,
                decree,
                bundle.reports,
                bundle.resolution,
                context=bundle.context,
            )
            self._save_state(state)

    def _show_boot_message(self) -> None:
        print("=" * 88)
        print("ПРАВИТЕЛЬ ТЕНЕЙ")
        print("=" * 88)
        print("Текстовая RPG о правителе от первого лица с несколькими ИИ-советниками.")
        if self.engine.running_with_deepseek:
            print(
                f"Режим: DeepSeek активен. Основная модель: {self.settings.primary_model},"
                f" совет: {self.settings.council_model}."
            )
        else:
            print("Режим: mock. Добавьте DEEPSEEK_API_KEY в .env, чтобы включить DeepSeek.")

    def _load_or_create_state(self, args: argparse.Namespace) -> GameState:
        if self.settings.autosave_path.exists() and not args.new:
            choice = input("Найдена сохраненная кампания. Загрузить ее? [Y/n] ").strip().lower()
            if choice in {"", "y", "yes", "д", "да"}:
                return self.engine.load_state()

        ruler = args.ruler or input("Имя правителя [Аурелия] > ").strip() or "Аурелия"
        realm = args.realm or input("Название державы [Сумеречный Престол] > ").strip() or "Сумеречный Престол"
        premise = (
            args.premise
            or input(
                "Замысел мира [Империя трещит после династического переворота, а я удерживаю трон личной волей] > "
            ).strip()
            or "Империя трещит после династического переворота, а я удерживаю трон личной волей."
        )

        bundle = self.engine.create_new_game(ruler, realm, premise)
        if bundle.warning:
            print(bundle.warning)
        return bundle.state

    def _save_state(self, state: GameState) -> None:
        self.engine.save_state(state)

    def _render_campaign_intro(self, state: GameState) -> None:
        print("\n" + "-" * 88)
        print(f"{state.scenario.title}")
        print(
            f"{state.scenario.ruler_title} {state.scenario.ruler_name} | "
            f"{state.scenario.realm_name} | {state.scenario.era}"
        )
        print("-" * 88)
        print(self._wrap(state.scenario.opening_scene))
        print("\nСостояние мира:")
        print(self._wrap(state.world_state))
        print("\nАктуальные кризисы:")
        for crisis in state.active_crises:
            print(f"- {crisis}")
        if state.scenario.opening_choices:
            print("\nПервые идеи для хода:")
            for choice in state.scenario.opening_choices[:3]:
                print(f"- {choice}")
        self._render_help()

    def _render_help(self) -> None:
        print("\nКоманды: `status`, `history`, `save`, `quit`.")
        print("Обычный ввод считается вашим указом, интригой, реформой или политическим ходом.")

    def _render_status(self, state: GameState, *, verbose: bool = False) -> None:
        print("\n" + "-" * 88)
        print(f"Ход {state.turn} | {state.scenario.realm_name} | {state.scenario.ruler_name}")
        print(self._format_stats(state.stats))
        print(f"Настроение двора: {state.court_mood}")
        print(self._wrap(f"Политическая картина: {state.world_state}"))
        if verbose and state.active_crises:
            print("Кризисы:")
            for crisis in state.active_crises:
                print(f"- {crisis}")

    def _render_history(self, state: GameState) -> None:
        if not state.history:
            print("История пока пуста. Власть еще не оставила след.")
            return
        print("\nПоследние ходы:")
        for entry in state.history[-5:]:
            delta_summary = ", ".join(
                f"{STAT_LABELS[key]} {entry.stat_changes.get(key, 0):+d}"
                for key in STAT_KEYS
                if entry.stat_changes.get(key, 0)
            ) or "без резких сдвигов"
            print(f"- Ход {entry.turn}: {entry.resolution_title}")
            print(f"  Указ: {entry.decree}")
            print(f"  Итог: {entry.summary}")
            print(f"  Сдвиг: {delta_summary}")

    def _render_advisor_reports(self, reports) -> None:
        print("\nСовет отвечает:")
        for report in reports:
            print(f"\n[{report.display_name} — {report.title}]")
            print(f"{report.headline} | срочность {report.urgency}/10 | позиция: {report.stance}")
            print(self._wrap(report.summary))
            if report.opportunities:
                print("Возможности:")
                for item in report.opportunities[:3]:
                    print(f"- {item}")
            if report.risks:
                print("Риски:")
                for item in report.risks[:3]:
                    print(f"- {item}")
            print(f"Рекомендация: {report.recommendation}")

    def _render_resolution(self, resolution) -> None:
        print("\n" + "=" * 88)
        print(resolution.title)
        print("=" * 88)
        print(self._wrap(resolution.scene))
        print(f"\nЭхо совета: {self._wrap(resolution.council_echo)}")
        print(f"\nИтог: {self._wrap(resolution.outcome_summary)}")
        print(f"\nЛичная мысль: {self._wrap(resolution.private_reflection)}")
        if resolution.world_news:
            print("\nНовости мира:")
            for item in resolution.world_news[:4]:
                print(f"- {item}")
        print(f"\nОбновленное состояние мира: {self._wrap(resolution.updated_world_state)}")
        print(f"\nНастроение двора: {resolution.court_mood}")
        print(f"\nСдвиг показателей: {self._format_delta_summary(resolution.stat_changes)}")
        print(f"Новые показатели: {self._format_stats(resolution.updated_stats)}")
        if resolution.new_crises:
            print("\nНовые кризисы:")
            for crisis in resolution.new_crises[:4]:
                print(f"- {crisis}")
        if resolution.choices:
            print("\nЧто можно сделать дальше:")
            for choice in resolution.choices[:3]:
                print(f"- {choice}")

    def _format_stats(self, stats: RealmStats) -> str:
        parts = [f"{STAT_LABELS[key]} {stats.to_dict()[key]:>3}" for key in STAT_KEYS]
        return " | ".join(parts)

    def _format_delta_summary(self, deltas: dict[str, int]) -> str:
        parts = [f"{STAT_LABELS[key]} {deltas.get(key, 0):+d}" for key in STAT_KEYS if deltas.get(key, 0)]
        return " | ".join(parts) if parts else "без заметных изменений"

    def _wrap(self, text: str, width: int = 92) -> str:
        cleaned = " ".join(text.split())
        return textwrap.fill(cleaned, width=width)
