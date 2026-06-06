from __future__ import annotations

from dataclasses import dataclass
import os
import queue
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from ruler_game.agents import ADVISOR_BY_ID, ADVISOR_SPECS
from ruler_game.campaign import apply_turn_result
from ruler_game.config import Settings, save_api_key, set_mock_mode
from ruler_game.court import TIME_STEPS, CourtMatter, TurnAgenda, TurnContext, resolve_turn_context, short_stat_signature
from ruler_game.engine import AdvisorChatBundle, CampaignStartBundle, GameEngine, TurnJournalBundle, TurnResultBundle, format_stats_line
from ruler_game.models import GameState, HistoryEntry, STAT_LABELS, format_game_date, season_for_date
from ruler_game.ui_npc_window import NpcDirectoryWindow
from ruler_game.ui_rich_text import configure_rich_text as _configure_rich_text, render_rich_text as _render_rich_text
from ruler_game.ui_theme import (
    APP_BACKGROUND,
    BORDER,
    BORDER_SOFT,
    BRASS,
    BRASS_LIGHT,
    CARD_BACKGROUND,
    COAL,
    COPPER,
    COPPER_DARK,
    FIELD_BACKGROUND,
    HERO_IMAGE_PATH,
    PATINA,
    SteampunkScrollbar,
    TEXT_MUTED,
    TEXT_PRIMARY,
    apply_window_chrome,
    configure_listbox,
    configure_text_widget,
    configure_ttk_style,
    create_scrolled_text,
)


DEFAULT_RULER = "Аурелия"
DEFAULT_REALM = "Сумеречный Престол"
DEFAULT_PREMISE = "Империя трещит после династического переворота, а я удерживаю трон личной волей."


@dataclass(slots=True)
class TurnDisplayEntry:
    key: str
    label: str
    content: str

class RulerDesktopApp:
    def __init__(self) -> None:
        configure_tk_runtime()
        self.root = tk.Tk()
        self.root.title("Правитель Теней")
        self.root.geometry("1380x920")
        self.root.minsize(1040, 700)
        apply_window_chrome(self.root)

        self.settings = Settings.from_env()
        self.engine = GameEngine(self.settings)
        self.state: GameState | None = None
        self.advisor_threads: dict[str, list[dict[str, str]]] = {spec.identifier: [] for spec in ADVISOR_SPECS}
        self.advisor_window: AdvisorChatWindow | None = None
        self.agenda_window: CourtAgendaWindow | None = None
        self.npc_window: NpcDirectoryWindow | None = None
        self.turn_entries: list[TurnDisplayEntry] = []
        self.selected_turn_key: str | None = None
        self.turn_list_refreshing = False
        self.live_turn_stream_key: str | None = None
        self.current_agenda: TurnAgenda | None = None
        self.current_time_key = "month"
        self.time_label_by_key = {key: step.label for key, step in TIME_STEPS.items()}
        self.time_key_by_label = {step.label: key for key, step in TIME_STEPS.items()}
        self.audience_option_vars: dict[str, tk.StringVar] = {}
        self.event_option_vars: dict[str, tk.StringVar] = {}
        self.audience_custom_inputs: dict[str, tk.Text] = {}
        self.event_custom_inputs: dict[str, tk.Text] = {}
        self.audience_custom_values: dict[str, str] = {}
        self.event_custom_values: dict[str, str] = {}
        self.audience_option_maps: dict[str, dict[str, str]] = {}
        self.event_option_maps: dict[str, dict[str, str]] = {}

        self.worker_queue: queue.Queue = queue.Queue()
        self.busy = False

        self.status_var = tk.StringVar(value="Готов к запуску новой кампании.")
        self.api_status_var = tk.StringVar()
        self.runtime_var = tk.StringVar()
        self.save_status_var = tk.StringVar()
        self.diagnostics_var = tk.StringVar(value="Проверка соединения еще не запускалась.")
        self.stats_var = tk.StringVar(value="Статы появятся после старта партии.")
        self.court_var = tk.StringVar(value="Двор еще молчит.")
        self.world_var = tk.StringVar(value="Создайте или загрузите кампанию, чтобы увидеть политическую картину.")
        self.crises_var = tk.StringVar(value="Кризисы появятся после старта кампании.")
        self.choices_var = tk.StringVar(value="Следующие возможности появятся после первого решения.")
        self.agenda_summary_var = tk.StringVar(value="Аудиенции и события появятся после старта кампании.")

        self.ruler_var = tk.StringVar(value=DEFAULT_RULER)
        self.realm_var = tk.StringVar(value=DEFAULT_REALM)
        self.time_step_var = tk.StringVar(value=self.time_label_by_key[self.current_time_key])
        self.activity_var = tk.StringVar(value="Ожидание вашего решения.")

        self.controlled_widgets: list[tk.Widget] = []
        self.dynamic_controlled_widgets: list[tk.Widget] = []
        self.hero_image: tk.PhotoImage | None = None
        self.hero_canvas: tk.Canvas | None = None

        self._load_visual_assets()
        self._configure_style()
        self._build_layout()
        self._refresh_start_screen()
        self._show_start_screen()

        self.root.after(120, self._poll_worker_queue)
        if not self.settings.api_key:
            self.root.after(180, self._show_api_key_dialog)

    def run(self) -> int:
        self.root.mainloop()
        return 0

    def _configure_style(self) -> None:
        style = ttk.Style()
        configure_ttk_style(style)

    def _load_visual_assets(self) -> None:
        if not HERO_IMAGE_PATH.exists():
            return
        try:
            self.hero_image = tk.PhotoImage(file=str(HERO_IMAGE_PATH))
        except tk.TclError:
            self.hero_image = None

    def _build_layout(self) -> None:
        self.container = ttk.Frame(self.root, style="App.TFrame", padding=18)
        self.container.pack(fill="both", expand=True)

        self.start_frame = ttk.Frame(self.container, style="App.TFrame")
        self.game_frame = ttk.Frame(self.container, style="App.TFrame")

        self._build_start_screen()
        self._build_game_screen()

    def _build_start_screen(self) -> None:
        frame = self.start_frame
        frame.columnconfigure(0, weight=3)
        frame.columnconfigure(1, weight=4)
        frame.rowconfigure(1, weight=1)
        frame.rowconfigure(2, weight=0)

        hero = ttk.Frame(frame, style="App.TFrame")
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 18))
        ttk.Label(hero, text="Правитель Теней", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            hero,
            text="Политическая RPG от первого лица: трон, интриги и совет ИИ-агентов в одном окне.",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 0))
        hero.destroy()

        self.hero_canvas = tk.Canvas(
            frame,
            height=270,
            bg=APP_BACKGROUND,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER_SOFT,
        )
        self.hero_canvas.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 18))
        self.hero_canvas.bind("<Configure>", self._draw_start_hero)
        self._draw_start_hero()

        deepseek_card = ttk.Frame(frame, style="Card.TFrame", padding=18)
        deepseek_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        ttk.Label(deepseek_card, text="Подключение DeepSeek", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(
            deepseek_card,
            textvariable=self.api_status_var,
            style="Body.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(10, 8), fill="x")
        ttk.Label(
            deepseek_card,
            textvariable=self.runtime_var,
            style="Body.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(0, 16), fill="x")
        ttk.Label(
            deepseek_card,
            textvariable=self.diagnostics_var,
            style="Body.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(0, 16), fill="x")

        action_row = ttk.Frame(deepseek_card, style="Card.TFrame")
        action_row.pack(fill="x")
        self.api_button = ttk.Button(
            action_row,
            text="Настроить API ключ",
            style="Accent.TButton",
            command=self._show_api_key_dialog,
        )
        self.api_button.pack(side="left")
        self.demo_button = ttk.Button(
            action_row,
            text="Включить demo/mock",
            style="Muted.TButton",
            command=self._enable_demo_mode,
        )
        self.demo_button.pack(side="left", padx=(10, 0))
        self.reload_button = ttk.Button(
            action_row,
            text="Обновить режим",
            style="Muted.TButton",
            command=self._reload_settings_from_env,
        )
        self.reload_button.pack(side="left", padx=(10, 0))

        ttk.Label(
            deepseek_card,
            text="Если ключа нет, приложение спросит его сразу после запуска и сохранит в .env.",
            style="Body.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(16, 0))

        campaign_card = ttk.Frame(frame, style="Card.TFrame", padding=18)
        campaign_card.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        campaign_card.columnconfigure(0, weight=1)
        campaign_card.rowconfigure(6, weight=1)
        ttk.Label(campaign_card, text="Новая кампания", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")

        ttk.Label(campaign_card, text="Имя правителя", style="Body.TLabel").grid(row=1, column=0, sticky="w", pady=(12, 4))
        self.ruler_entry = ttk.Entry(campaign_card, textvariable=self.ruler_var, font=("Segoe UI", 11))
        self.ruler_entry.grid(row=2, column=0, sticky="ew")

        ttk.Label(campaign_card, text="Название державы", style="Body.TLabel").grid(row=3, column=0, sticky="w", pady=(12, 4))
        self.realm_entry = ttk.Entry(campaign_card, textvariable=self.realm_var, font=("Segoe UI", 11))
        self.realm_entry.grid(row=4, column=0, sticky="ew")

        ttk.Label(campaign_card, text="Замысел мира", style="Body.TLabel").grid(row=5, column=0, sticky="w", pady=(12, 4))
        self.premise_text = tk.Text(
            campaign_card,
            height=7,
            wrap="word",
            font=("Segoe UI", 11),
            bg=FIELD_BACKGROUND,
            fg=TEXT_PRIMARY,
            insertbackground=BRASS_LIGHT,
            relief="flat",
            padx=10,
            pady=10,
        )
        configure_text_widget(self.premise_text)
        self.premise_text.grid(row=6, column=0, sticky="nsew")
        self.premise_text.insert("1.0", DEFAULT_PREMISE)

        button_row = ttk.Frame(campaign_card, style="Card.TFrame")
        button_row.grid(row=7, column=0, sticky="ew", pady=(16, 0))
        self.start_button = ttk.Button(
            button_row,
            text="Начать новую игру",
            style="Accent.TButton",
            command=self._start_new_game,
        )
        self.start_button.pack(side="left")
        self.load_button = ttk.Button(
            button_row,
            text="Загрузить сохранение",
            style="Muted.TButton",
            command=self._load_saved_game,
        )
        self.load_button.pack(side="left", padx=(10, 0))

        footer = ttk.Frame(frame, style="Panel.TFrame", padding=14)
        footer.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(18, 0))
        footer.columnconfigure(0, weight=1)
        ttk.Label(
            footer,
            textvariable=self.save_status_var,
            style="Info.TLabel",
            wraplength=1160,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            footer,
            textvariable=self.status_var,
            style="Info.TLabel",
            wraplength=1160,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

        self.controlled_widgets.extend(
            [
                self.api_button,
                self.demo_button,
                self.reload_button,
                self.start_button,
                self.load_button,
                self.ruler_entry,
                self.realm_entry,
                self.premise_text,
            ]
        )

    def _draw_start_hero(self, event=None) -> None:
        if self.hero_canvas is None:
            return
        canvas = self.hero_canvas
        width = int(getattr(event, "width", 0)) or canvas.winfo_width() or 1180
        height = int(getattr(event, "height", 0)) or canvas.winfo_height() or 270
        width = max(width, 360)
        height = max(height, 220)
        canvas.delete("all")

        if self.hero_image is not None:
            canvas.create_image(width // 2, height // 2, image=self.hero_image, anchor="center")
        else:
            canvas.create_rectangle(0, 0, width, height, fill=APP_BACKGROUND, outline="")
            for x in range(-80, width + 80, 72):
                canvas.create_line(x, height, x + 210, 0, fill=BORDER_SOFT, width=1)

        canvas.create_rectangle(0, 0, width, height, fill=COAL, stipple="gray25", outline="")
        canvas.create_rectangle(0, 0, min(width, 720), height, fill=APP_BACKGROUND, stipple="gray50", outline="")
        canvas.create_rectangle(18, 18, width - 18, height - 18, outline=BORDER, width=1)
        canvas.create_line(42, 40, min(width - 42, 690), 40, fill=BRASS, width=2)
        canvas.create_line(42, height - 38, min(width - 42, 690), height - 38, fill=PATINA, width=1)

        title_size = 32 if width >= 900 else 26
        canvas.create_text(
            44,
            66,
            text="Правитель Теней",
            anchor="nw",
            fill=TEXT_PRIMARY,
            font=("Georgia", title_size, "bold"),
        )
        canvas.create_text(
            46,
            126,
            text="Медный трон, дымные столицы и тайный совет, где каждый указ запускает новую шестерню власти.",
            anchor="nw",
            width=max(320, min(650, width - 90)),
            fill=TEXT_MUTED,
            font=("Segoe UI", 12),
        )
        canvas.create_text(
            46,
            height - 70,
            text="Интриги двора / аудиенции / летопись сроков",
            anchor="nw",
            fill=BRASS_LIGHT,
            font=("Segoe UI Semibold", 10),
        )

        gauge_x = max(width - 170, 780)
        for radius, color in ((48, BRASS), (34, BORDER), (20, PATINA)):
            canvas.create_oval(
                gauge_x - radius,
                62 - radius,
                gauge_x + radius,
                62 + radius,
                outline=color,
                width=2 if radius == 48 else 1,
            )
        canvas.create_line(gauge_x, 62, gauge_x + 30, 38, fill=BRASS_LIGHT, width=2)
        canvas.create_line(gauge_x, 62, gauge_x - 18, 30, fill=COPPER, width=2)

    def _build_game_screen(self) -> None:
        frame = self.game_frame
        frame.columnconfigure(0, weight=7)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)

        header = ttk.Frame(frame, style="Panel.TFrame", padding=16)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, textvariable=self.stats_var, style="Info.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, textvariable=self.court_var, style="Info.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        activity_row = ttk.Frame(header, style="Panel.TFrame")
        activity_row.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        activity_row.columnconfigure(1, weight=1)
        ttk.Label(activity_row, text="DeepSeek", style="Info.TLabel").grid(row=0, column=0, sticky="w")
        self.activity_bar = ttk.Progressbar(activity_row, mode="indeterminate", style="Loading.Horizontal.TProgressbar", length=180)
        self.activity_bar.grid(row=0, column=1, sticky="ew", padx=(10, 10))
        ttk.Label(activity_row, textvariable=self.activity_var, style="Info.TLabel", wraplength=540, justify="left").grid(row=0, column=2, sticky="w")
        top_buttons = ttk.Frame(header, style="Panel.TFrame")
        top_buttons.grid(row=3, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.advisor_button = ttk.Button(top_buttons, text="Советники", style="Muted.TButton", command=self._open_advisor_window)
        self.advisor_button.pack(side="left")
        self.npc_button = ttk.Button(top_buttons, text="NPC", style="Muted.TButton", command=self._open_npc_window)
        self.npc_button.pack(side="left", padx=(10, 0))
        self.save_game_button = ttk.Button(top_buttons, text="Сохранить", style="Muted.TButton", command=self._save_current_game)
        self.save_game_button.pack(side="left", padx=(10, 0))
        self.history_button = ttk.Button(top_buttons, text="История", style="Muted.TButton", command=self._show_history_dialog)
        self.history_button.pack(side="left", padx=(10, 0))
        self.skip_stream_button = ttk.Button(
            top_buttons,
            text="Живой вывод",
            style="Muted.TButton",
            command=self._finish_log_stream,
        )
        self.skip_stream_button.pack(side="left", padx=(10, 0))
        self.skip_stream_button.state(["disabled"])
        self.home_button = ttk.Button(top_buttons, text="На старт", style="Muted.TButton", command=self._return_to_start)
        self.home_button.pack(side="left", padx=(10, 0))

        narrative_card = ttk.Frame(frame, style="Card.TFrame", padding=14)
        narrative_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        narrative_card.rowconfigure(0, weight=1)
        narrative_card.columnconfigure(0, weight=0)
        narrative_card.columnconfigure(1, weight=1)

        turns_panel = ttk.Frame(narrative_card, style="Card.TFrame")
        turns_panel.grid(row=0, column=0, sticky="nsw", padx=(0, 14))
        turns_panel.rowconfigure(1, weight=1)
        turns_panel.columnconfigure(0, weight=1)
        turns_panel.columnconfigure(1, weight=0)
        ttk.Label(turns_panel, text="Летопись сроков", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 10))
        self.turns_listbox = tk.Listbox(
            turns_panel,
            width=16,
            activestyle="none",
            exportselection=False,
            font=("Segoe UI", 11),
            bg=FIELD_BACKGROUND,
            fg=TEXT_PRIMARY,
            selectbackground=COPPER_DARK,
            selectforeground=TEXT_PRIMARY,
            relief="flat",
            highlightthickness=0,
        )
        configure_listbox(self.turns_listbox)
        self.turns_listbox.grid(row=1, column=0, sticky="nsew")
        self.turns_scrollbar = SteampunkScrollbar(turns_panel, command=self.turns_listbox.yview)
        self.turns_scrollbar.grid(row=1, column=1, sticky="ns", padx=(6, 0))
        self.turns_listbox.configure(yscrollcommand=self.turns_scrollbar.set)
        self.turns_listbox.bind("<<ListboxSelect>>", self._on_turn_selected)

        viewer_panel = ttk.Frame(narrative_card, style="Card.TFrame")
        viewer_panel.grid(row=0, column=1, sticky="nsew")
        viewer_panel.rowconfigure(1, weight=1)
        viewer_panel.columnconfigure(0, weight=1)
        viewer_panel.columnconfigure(1, weight=0)
        self.turn_title_var = tk.StringVar(value="Летопись сроков появится после старта кампании.")
        ttk.Label(viewer_panel, textvariable=self.turn_title_var, style="CardTitle.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 10))
        self.log_text, self.log_scrollbar = create_scrolled_text(
            viewer_panel,
            font=("Georgia", 12),
            padx=18,
            pady=18,
        )
        self.log_text.grid(row=1, column=0, sticky="nsew")
        self.log_scrollbar.grid(row=1, column=1, sticky="ns", padx=(8, 0))
        self.log_text.configure(state="disabled")
        _configure_rich_text(self.log_text)

        decree_row = ttk.Frame(narrative_card, style="Card.TFrame")
        decree_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        decree_row.columnconfigure(0, weight=1)
        timing_row = ttk.Frame(decree_row, style="Card.TFrame")
        timing_row.grid(row=0, column=0, columnspan=2, sticky="ew")
        timing_row.columnconfigure(1, weight=1)
        ttk.Label(timing_row, text="Сколько времени пройдет", style="Body.TLabel").grid(row=0, column=0, sticky="w")
        self.time_combo = ttk.Combobox(
            timing_row,
            textvariable=self.time_step_var,
            values=[step.label for step in TIME_STEPS.values()],
            state="readonly",
            font=("Segoe UI", 10),
        )
        self.time_combo.grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.time_combo.bind("<<ComboboxSelected>>", self._on_time_step_changed)
        self.agenda_button = ttk.Button(
            timing_row,
            text="Аудиенции и события",
            style="Muted.TButton",
            command=self._open_agenda_window,
        )
        self.agenda_button.grid(row=0, column=2, sticky="e", padx=(12, 0))
        ttk.Label(
            timing_row,
            textvariable=self.agenda_summary_var,
            style="Body.TLabel",
            wraplength=760,
            justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        ttk.Label(decree_row, text="Прямой указ правителя", style="Body.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(14, 4))

        self.decree_input = tk.Text(
            decree_row,
            height=6,
            wrap="word",
            font=("Segoe UI", 11),
            bg=FIELD_BACKGROUND,
            fg=TEXT_PRIMARY,
            insertbackground=BRASS_LIGHT,
            relief="flat",
            padx=12,
            pady=10,
        )
        configure_text_widget(self.decree_input)
        self.decree_input.grid(row=2, column=0, sticky="ew", pady=(0, 0))
        self.send_button = ttk.Button(
            decree_row,
            text="Провести срок и издать указ",
            style="Accent.TButton",
            command=self._submit_turn,
        )
        self.send_button.grid(row=2, column=1, sticky="ns", padx=(12, 0))

        sidebar = ttk.Frame(frame, style="App.TFrame")
        sidebar.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        sidebar.rowconfigure(1, weight=1)
        sidebar.rowconfigure(2, weight=1)
        sidebar.rowconfigure(3, weight=0)
        sidebar.columnconfigure(0, weight=1)

        world_card = ttk.Frame(sidebar, style="Card.TFrame", padding=16)
        world_card.grid(row=0, column=0, sticky="ew")
        ttk.Label(world_card, text="Политическая картина", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(world_card, textvariable=self.world_var, style="Body.TLabel", wraplength=250, justify="left").pack(anchor="w", pady=(10, 0))

        crises_card = ttk.Frame(sidebar, style="Card.TFrame", padding=16)
        crises_card.grid(row=1, column=0, sticky="nsew", pady=(14, 0))
        ttk.Label(crises_card, text="Актуальные кризисы", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(crises_card, textvariable=self.crises_var, style="Body.TLabel", wraplength=250, justify="left").pack(anchor="w", pady=(10, 0), fill="both")

        choices_card = ttk.Frame(sidebar, style="Card.TFrame", padding=16)
        choices_card.grid(row=2, column=0, sticky="nsew", pady=(14, 0))
        ttk.Label(choices_card, text="Следующие возможности", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(choices_card, textvariable=self.choices_var, style="Body.TLabel", wraplength=250, justify="left").pack(anchor="w", pady=(10, 0), fill="both")

        status_card = ttk.Frame(sidebar, style="Panel.TFrame", padding=14)
        status_card.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        ttk.Label(status_card, textvariable=self.status_var, style="Info.TLabel", wraplength=250, justify="left").pack(anchor="w")

        self.controlled_widgets.extend(
            [
                self.save_game_button,
                self.history_button,
                self.advisor_button,
                self.npc_button,
                self.skip_stream_button,
                self.home_button,
                self.time_combo,
                self.agenda_button,
                self.send_button,
                self.decree_input,
            ]
        )

    def _show_start_screen(self) -> None:
        self.game_frame.pack_forget()
        self.start_frame.pack(fill="both", expand=True)

    def _show_game_screen(self) -> None:
        self.start_frame.pack_forget()
        self.game_frame.pack(fill="both", expand=True)

    def _refresh_start_screen(self) -> None:
        has_key = bool(self.settings.api_key)
        if has_key:
            self.api_status_var.set("DeepSeek ключ найден. Генерация мира и ходов будет использовать живую модель, если mock-режим отключен.")
        else:
            self.api_status_var.set("DeepSeek ключ не найден. При первом запуске приложение сразу запросит его и сохранит в .env.")

        if self.engine.running_with_deepseek:
            self.runtime_var.set(
                f"Сейчас активен DeepSeek: старт `{self.settings.bootstrap_model}`, логика `{self.settings.primary_model}`, совет `{self.settings.council_model}`, живой вывод `{self.settings.stream_model}`."
            )
            self.diagnostics_var.set(
                f"Таймаут запроса: {self.settings.request_timeout:.0f} сек. Попыток: {self.settings.request_retries}. Fallback JSON: `{self.settings.json_fallback_model}`."
            )
        elif self.settings.use_mock:
            self.runtime_var.set("Сейчас активен demo/mock режим. Его можно отключить после сохранения ключа.")
            self.diagnostics_var.set("Живой DeepSeek сейчас отключен настройкой USE_MOCK_LLM=true.")
        else:
            self.runtime_var.set("Сейчас будет использоваться локальный fallback/mock, пока ключ не добавлен или API недоступен.")
            self.diagnostics_var.set(
                f"Если DeepSeek зависает, приложение теперь ждет не дольше {self.settings.request_timeout:.0f} сек. на попытку."
            )

        if self.engine.save_exists:
            self.save_status_var.set(f"Найдено сохранение: {self.settings.autosave_path}. Можно продолжить кампанию с последнего хода.")
            if not self.busy:
                self.load_button.state(["!disabled"])
        else:
            self.save_status_var.set("Сохранение пока не найдено. Начните новую кампанию, и приложение создаст его автоматически.")
            self.load_button.state(["disabled"])

    def _show_api_key_dialog(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Подключение DeepSeek")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        apply_window_chrome(dialog)

        wrapper = ttk.Frame(dialog, style="Card.TFrame", padding=20)
        wrapper.pack(fill="both", expand=True)
        ttk.Label(wrapper, text="Введите DeepSeek API key", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(
            wrapper,
            text="Если ключ отсутствует, игра все равно сможет запуститься в demo/mock режиме, но живой DeepSeek будет недоступен.",
            style="Body.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(10, 12))

        entry = ttk.Entry(wrapper, width=54, font=("Segoe UI", 11))
        entry.pack(fill="x")
        if self.settings.api_key:
            entry.insert(0, self.settings.api_key)
        entry.focus_set()

        info_var = tk.StringVar(value="Ключ будет сохранен в локальный файл .env.")
        ttk.Label(wrapper, textvariable=info_var, style="Body.TLabel").pack(anchor="w", pady=(10, 0))

        button_row = ttk.Frame(wrapper, style="Card.TFrame")
        button_row.pack(fill="x", pady=(16, 0))

        def save_and_close() -> None:
            api_key = entry.get().strip()
            if not api_key:
                messagebox.showerror("Ключ не введен", "Введите DeepSeek API key или выберите demo/mock режим.")
                return
            save_api_key(api_key)
            self.settings = Settings.from_env()
            self.engine.refresh_settings(self.settings)
            self._refresh_start_screen()
            self.status_var.set("DeepSeek ключ сохранен. Можно запускать кампанию.")
            dialog.destroy()

        def enable_demo() -> None:
            set_mock_mode(True)
            self.settings = Settings.from_env()
            self.engine.refresh_settings(self.settings)
            self._refresh_start_screen()
            self.status_var.set("Включен demo/mock режим. DeepSeek можно настроить позже.")
            dialog.destroy()

        ttk.Button(button_row, text="Сохранить ключ", style="Accent.TButton", command=save_and_close).pack(side="left")
        ttk.Button(button_row, text="Demo/mock", style="Muted.TButton", command=enable_demo).pack(side="left", padx=(10, 0))
        ttk.Button(button_row, text="Закрыть", style="Muted.TButton", command=dialog.destroy).pack(side="right")

        dialog.bind("<Return>", lambda _event: save_and_close())
        dialog.wait_window()

    def _enable_demo_mode(self) -> None:
        set_mock_mode(True)
        self.settings = Settings.from_env()
        self.engine.refresh_settings(self.settings)
        self._refresh_start_screen()
        self.status_var.set("Demo/mock режим активирован.")

    def _reload_settings_from_env(self) -> None:
        self.settings = Settings.from_env()
        self.engine.refresh_settings(self.settings)
        self._refresh_start_screen()
        self.status_var.set("Настройки перечитаны из .env.")

    def _start_new_game(self) -> None:
        ruler = self.ruler_var.get().strip() or DEFAULT_RULER
        realm = self.realm_var.get().strip() or DEFAULT_REALM
        premise = self.premise_text.get("1.0", "end").strip() or DEFAULT_PREMISE
        self._run_in_background(
            "Создаю новую кампанию и поднимаю мир вокруг трона...",
            lambda: self.engine.create_new_game(ruler, realm, premise),
            self._on_new_game_ready,
        )

    def _load_saved_game(self) -> None:
        if not self.engine.save_exists:
            messagebox.showinfo("Сохранение не найдено", "Сначала начните хотя бы одну кампанию.")
            return
        self._run_in_background(
            "Загружаю последнюю кампанию...",
            self.engine.load_state,
            self._on_saved_game_loaded,
        )

    def _on_new_game_ready(self, bundle: CampaignStartBundle) -> None:
        self.state = bundle.state
        self._reset_advisor_threads()
        self._show_game_screen()
        self._render_state_snapshot(bundle.state)
        self._load_turn_entries(bundle.state)
        self._refresh_agenda(force=True)
        self._refresh_advisor_window()
        self._refresh_npc_window()
        if bundle.used_fallback and bundle.warning:
            self.status_var.set(bundle.warning)
            messagebox.showwarning("DeepSeek недоступен", bundle.warning)
        else:
            self.status_var.set("Кампания запущена. Ваш первый указ определит темп правления.")

    def _on_saved_game_loaded(self, state: GameState) -> None:
        self.state = state
        self._reset_advisor_threads()
        self._show_game_screen()
        self._render_state_snapshot(state)
        self._load_turn_entries(state)
        self._refresh_agenda(force=True)
        self._refresh_advisor_window()
        self._refresh_npc_window()
        self.status_var.set("Сохраненная кампания загружена. Можно продолжать правление.")

    def _on_time_step_changed(self, _event=None) -> None:
        selected_label = self.time_step_var.get().strip()
        self.current_time_key = self.time_key_by_label.get(selected_label, "month")
        self._refresh_agenda(force=True)
        if self.state is not None:
            self._render_state_snapshot(self.state)

    def _refresh_agenda(self, *, force: bool = False) -> None:
        if self.state is None:
            self.agenda_summary_var.set("Аудиенции и события появятся после старта кампании.")
            return
        selected_label = self.time_step_var.get().strip()
        requested = self.time_key_by_label.get(selected_label, self.current_time_key)
        if requested not in TIME_STEPS:
            requested = "month"
        self.current_time_key = requested
        expected_label = self.time_label_by_key.get(requested, TIME_STEPS["month"].label)
        if self.time_step_var.get() != expected_label:
            self.time_step_var.set(expected_label)
        if not force and self.current_agenda is not None and self.current_agenda.time_step.key == requested:
            self._prepare_agenda_state(self.current_agenda)
            self._update_agenda_summary()
            self._refresh_agenda_window()
            return
        self.current_agenda = self.engine.build_agenda(self.state, requested)
        self._prepare_agenda_state(self.current_agenda)
        self._update_agenda_summary()
        self._refresh_agenda_window()

    def _prepare_agenda_state(self, agenda: TurnAgenda) -> None:
        self._sync_agenda_inputs_from_window()
        previous_audiences = {key: var.get() for key, var in self.audience_option_vars.items()}
        previous_events = {key: var.get() for key, var in self.event_option_vars.items()}
        audience_keys = {matter.key for matter in agenda.audiences}
        event_keys = {matter.key for matter in agenda.events}
        self.audience_option_vars = {key: var for key, var in self.audience_option_vars.items() if key in audience_keys}
        self.event_option_vars = {key: var for key, var in self.event_option_vars.items() if key in event_keys}
        self.audience_option_maps = {key: mapping for key, mapping in self.audience_option_maps.items() if key in audience_keys}
        self.event_option_maps = {key: mapping for key, mapping in self.event_option_maps.items() if key in event_keys}
        self.audience_custom_values = {key: value for key, value in self.audience_custom_values.items() if key in audience_keys}
        self.event_custom_values = {key: value for key, value in self.event_custom_values.items() if key in event_keys}
        for matter in agenda.audiences:
            if matter.key not in self.audience_option_vars:
                self.audience_option_vars[matter.key] = tk.StringVar(value=previous_audiences.get(matter.key, ""))
            self.audience_option_maps[matter.key] = {option.label: option.key for option in matter.options}
            self.audience_custom_values.setdefault(matter.key, "")
        for matter in agenda.events:
            if matter.key not in self.event_option_vars:
                self.event_option_vars[matter.key] = tk.StringVar(value=previous_events.get(matter.key, ""))
            self.event_option_maps[matter.key] = {option.label: option.key for option in matter.options}
            self.event_custom_values.setdefault(matter.key, "")

    def _refresh_agenda_window(self) -> None:
        if self.agenda_window is not None and self.agenda_window.is_alive:
            self.agenda_window.refresh()

    def _render_agenda(self, agenda: TurnAgenda) -> None:
        if self.agenda_window is None or not self.agenda_window.is_alive:
            return
        self._clear_children(self.agenda_window.audience_list_frame)
        self._clear_children(self.agenda_window.event_list_frame)
        self.dynamic_controlled_widgets = []
        self.audience_custom_inputs = {}
        self.event_custom_inputs = {}
        self._render_matter_group(
            self.agenda_window.audience_list_frame,
            agenda.audiences,
            self.audience_option_vars,
            self.audience_option_maps,
            self.audience_custom_inputs,
            self.audience_custom_values,
        )
        self._render_matter_group(
            self.agenda_window.event_list_frame,
            agenda.events,
            self.event_option_vars,
            self.event_option_maps,
            self.event_custom_inputs,
            self.event_custom_values,
        )

    def _render_matter_group(
        self,
        parent: ttk.Frame,
        matters: list[CourtMatter],
        target_vars: dict[str, tk.StringVar],
        target_maps: dict[str, dict[str, str]],
        custom_inputs: dict[str, tk.Text],
        custom_values: dict[str, str],
    ) -> None:
        if not matters:
            ttk.Label(parent, text="На этот срок не выпало срочных дел.", style="Body.TLabel", wraplength=520, justify="left").grid(row=0, column=0, sticky="w")
            return
        for index, matter in enumerate(matters):
            card = ttk.Frame(parent, style="Card.TFrame", padding=10)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 8))
            card.columnconfigure(0, weight=1)
            matter_kind_label = "обязательное событие срока" if matter.kind == "event" else "дело двора"
            ttk.Label(card, text=matter.title, style="Body.TLabel", wraplength=520, justify="left").grid(row=0, column=0, sticky="w")
            ttk.Label(
                card,
                text=f"{matter.source} • {matter_kind_label} • давление на {STAT_LABELS.get(matter.pressure_stat, matter.pressure_stat).lower()}",
                style="CardInfo.TLabel",
                wraplength=520,
                justify="left",
            ).grid(row=1, column=0, sticky="w", pady=(4, 0))
            ttk.Label(card, text=matter.summary, style="Body.TLabel", wraplength=520, justify="left").grid(row=2, column=0, sticky="w", pady=(6, 0))
            option_map = target_maps[matter.key]
            option_var = target_vars[matter.key]
            combo = ttk.Combobox(card, textvariable=option_var, values=list(option_map.keys()), state="readonly", font=("Segoe UI", 10))
            combo.grid(row=3, column=0, sticky="ew", pady=(8, 0))
            combo.bind("<<ComboboxSelected>>", lambda _event: self._update_agenda_summary())
            self.dynamic_controlled_widgets.append(combo)
            ttk.Label(
                card,
                text="Или впишите собственный ответ. Если поле ниже заполнено, игра возьмет именно его.",
                style="CardInfo.TLabel",
                wraplength=520,
                justify="left",
            ).grid(row=4, column=0, sticky="w", pady=(8, 0))
            custom_input = tk.Text(
                card,
                height=3,
                wrap="word",
                font=("Segoe UI", 10),
                bg=FIELD_BACKGROUND,
                fg=TEXT_PRIMARY,
                insertbackground=BRASS_LIGHT,
                relief="flat",
                padx=10,
                pady=8,
            )
            configure_text_widget(custom_input)
            custom_input.grid(row=5, column=0, sticky="ew", pady=(6, 0))
            previous_custom = custom_values.get(matter.key, "")
            if previous_custom:
                custom_input.insert("1.0", previous_custom)
            custom_input.bind("<KeyRelease>", lambda _event, key=matter.key, widget=custom_input, store=custom_values: self._on_agenda_custom_changed(key, widget, store))
            custom_inputs[matter.key] = custom_input
            self.dynamic_controlled_widgets.append(custom_input)

    def _clear_children(self, widget: ttk.Frame) -> None:
        for child in widget.winfo_children():
            child.destroy()

    def _on_agenda_custom_changed(self, key: str, widget: tk.Text, store: dict[str, str]) -> None:
        store[key] = widget.get("1.0", "end").strip()
        self._update_agenda_summary()

    def _sync_agenda_inputs_from_window(self) -> None:
        for key, widget in self.audience_custom_inputs.items():
            self.audience_custom_values[key] = widget.get("1.0", "end").strip()
        for key, widget in self.event_custom_inputs.items():
            self.event_custom_values[key] = widget.get("1.0", "end").strip()

    def _matter_is_resolved(
        self,
        matter: CourtMatter,
        option_vars: dict[str, tk.StringVar],
        option_maps: dict[str, dict[str, str]],
        custom_values: dict[str, str],
    ) -> bool:
        if custom_values.get(matter.key, "").strip():
            return True
        selected_label = option_vars.get(matter.key, tk.StringVar()).get().strip()
        return bool(option_maps.get(matter.key, {}).get(selected_label))

    def _agenda_period_text(self, agenda: TurnAgenda) -> str:
        return f"{format_game_date(agenda.start_date_iso)} — {format_game_date(agenda.end_date_iso)}, {agenda.season_label.lower()}"

    def _update_agenda_summary(self) -> None:
        if self.current_agenda is None:
            self.agenda_summary_var.set("Аудиенции и события появятся после старта кампании.")
            return
        self._sync_agenda_inputs_from_window()
        period_text = self._agenda_period_text(self.current_agenda)
        audience_total = len(self.current_agenda.audiences)
        event_total = len(self.current_agenda.events)
        total = audience_total + event_total
        resolved_audiences = sum(
            1
            for matter in self.current_agenda.audiences
            if self._matter_is_resolved(matter, self.audience_option_vars, self.audience_option_maps, self.audience_custom_values)
        )
        resolved_events = sum(
            1
            for matter in self.current_agenda.events
            if self._matter_is_resolved(matter, self.event_option_vars, self.event_option_maps, self.event_custom_values)
        )
        resolved_total = resolved_audiences + resolved_events
        if total == 0:
            self.agenda_summary_var.set(f"{self.current_agenda.time_step.label}: {period_text}. Срочных дел на этот срок не выпало.")
            return
        if resolved_total >= total:
            self.agenda_summary_var.set(
                f"{self.current_agenda.time_step.label}: {period_text}. "
                f"События {resolved_events}/{event_total} закрыты, аудиенции {resolved_audiences}/{audience_total}. "
                "Можно отдавать прямой указ."
            )
            return
        remaining_events = max(0, event_total - resolved_events)
        remaining_audiences = max(0, audience_total - resolved_audiences)
        remaining_parts: list[str] = []
        if remaining_events:
            remaining_parts.append(f"{remaining_events} обязательн. событий")
        if remaining_audiences:
            remaining_parts.append(f"{remaining_audiences} аудиенций")
        remaining_text = " и ".join(remaining_parts) if remaining_parts else "дела срока"
        self.agenda_summary_var.set(
            f"{self.current_agenda.time_step.label}: {period_text}. "
            f"События {resolved_events}/{event_total} обязательны, аудиенции {resolved_audiences}/{audience_total}. "
            f"Осталось закрыть {remaining_text}."
        )

    def _open_agenda_window(self) -> None:
        if self.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        self._refresh_agenda(force=False)
        if self.agenda_window is not None and self.agenda_window.is_alive:
            self.agenda_window.focus()
            return
        window = CourtAgendaWindow(self)
        self.agenda_window = window
        window.refresh()

    def _close_agenda_window(self) -> None:
        if self.agenda_window is not None and self.agenda_window.is_alive:
            self.agenda_window.close()
        self.agenda_window = None

    def _collect_turn_context(self, decree: str):
        if self.state is None:
            return None, None
        self._refresh_agenda()
        if self.current_agenda is None:
            return None, "Двор не смог собрать аудиенции и события для этого срока."
        self._sync_agenda_inputs_from_window()
        audience_choices: dict[str, str] = {}
        audience_custom: dict[str, str] = {}
        for matter in self.current_agenda.audiences:
            selected_label = self.audience_option_vars.get(matter.key, tk.StringVar()).get().strip()
            selected_key = self.audience_option_maps.get(matter.key, {}).get(selected_label)
            custom_value = self.audience_custom_values.get(matter.key, "").strip()
            if custom_value:
                audience_custom[matter.key] = custom_value
                continue
            if not selected_key:
                return None, f"Для аудиенции «{matter.title}» выберите готовое решение или впишите свое."
            audience_choices[matter.key] = selected_key
        event_choices: dict[str, str] = {}
        event_custom: dict[str, str] = {}
        for matter in self.current_agenda.events:
            selected_label = self.event_option_vars.get(matter.key, tk.StringVar()).get().strip()
            selected_key = self.event_option_maps.get(matter.key, {}).get(selected_label)
            custom_value = self.event_custom_values.get(matter.key, "").strip()
            if custom_value:
                event_custom[matter.key] = custom_value
                continue
            if not selected_key:
                return None, f"Для события «{matter.title}» выберите готовое решение или впишите свое."
            event_choices[matter.key] = selected_key
        return resolve_turn_context(
            self.current_agenda,
            decree,
            audience_choices,
            event_choices,
            audience_custom,
            event_custom,
        ), None

    def _submit_turn(self) -> None:
        if self.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        decree = self.decree_input.get("1.0", "end").strip()
        if not decree:
            messagebox.showwarning("Пустой указ", "Введите приказ, интригу или политический ход.")
            return
        context, error = self._collect_turn_context(decree)
        if error:
            messagebox.showwarning("Незавершенный срок", error)
            return
        time_label = context.time_step.label if context is not None else "Решение"
        self._finish_log_stream()
        self._upsert_turn_entry(
            TurnDisplayEntry(
                key=f"turn-{self.state.turn}",
                label=self._turn_entry_label(self.state.turn, time_label if context is not None else ""),
                content=self._format_turn_start_block(self.state.turn, decree, context=context),
            ),
            select=True,
            stream=True,
        )
        self._run_in_background(
            "Двор разбирает аудиенции, события срока и ваш главный указ...",
            lambda: self.engine.play_turn(self.state, decree, context),
            lambda bundle: self._apply_turn_result(decree, bundle),
        )

    def _apply_turn_result(self, decree: str, bundle: TurnResultBundle) -> None:
        if self.state is None:
            return
        turn_number = self.state.turn
        context = bundle.context
        time_label = context.time_step.label if context is not None else ""
        apply_turn_result(
            self.state,
            decree,
            bundle.reports,
            bundle.resolution,
            context=context,
            journal_entry="",
        )
        self.engine.save_state(self.state)
        self._render_state_snapshot(self.state, choices=bundle.resolution.choices)
        self._upsert_turn_entry(
            TurnDisplayEntry(
                key=f"turn-{turn_number}",
                label=self._turn_entry_label(turn_number, time_label),
                content="Летописец собирает живой ответ DeepSeek...",
            ),
            select=True,
            stream=False,
        )
        self._start_turn_journal_stream(turn_number, decree, bundle)
        self._refresh_advisor_window()
        self._refresh_agenda(force=True)
        self.decree_input.delete("1.0", "end")
        if bundle.used_fallback:
            warning = bundle.warning or "DeepSeek сейчас не ответил корректно, поэтому срок был просчитан локальным mock-режимом."
            self.status_var.set(warning)
            messagebox.showwarning("Срок в fallback-режиме", warning)
        elif bundle.warning:
            self.status_var.set(f"Срок завершен. {bundle.warning}")
        else:
            self.status_var.set("Срок завершен. Двор уже готовит почву под следующий выбор.")

    def _save_current_game(self) -> None:
        if self.state is None:
            return
        self.engine.save_state(self.state)
        self.status_var.set(f"Кампания сохранена в {self.settings.autosave_path}.")
        self._refresh_start_screen()

    def _return_to_start(self) -> None:
        if self.state is not None:
            self.engine.save_state(self.state)
        self._close_agenda_window()
        self._close_advisor_window()
        self._close_npc_window()
        self._refresh_start_screen()
        self._show_start_screen()
        self.status_var.set("Вы вернулись на стартовый экран. Кампания сохранена.")

    def _reset_advisor_threads(self) -> None:
        self.advisor_threads = {spec.identifier: [] for spec in ADVISOR_SPECS}

    def _start_turn_journal_stream(self, turn_number: int, decree: str, bundle: TurnResultBundle) -> None:
        if self.state is None:
            return
        turn_key = f"turn-{turn_number}"
        state_snapshot = self.state
        self.busy = True
        self.live_turn_stream_key = turn_key
        self._start_activity("DeepSeek собирает живую летопись срока...")
        self._set_controls_enabled(False)
        entry_index = self._find_turn_entry_index(turn_key)
        entry_label = self.turn_entries[entry_index].label if entry_index is not None else self._turn_entry_label(turn_number)
        self._show_text_now(self.turn_entries[entry_index].content if entry_index is not None else "", title=entry_label)

        def on_delta(chunk: str) -> None:
            self._post_ui_event(self._on_turn_journal_chunk, (turn_key, chunk))

        def worker() -> None:
            try:
                journal_bundle = self.engine.stream_turn_journal(
                    state_snapshot,
                    decree,
                    bundle.reports,
                    bundle.resolution,
                    turn_number=turn_number,
                    on_delta=on_delta,
                )
                self._post_ui_event(
                    self._on_turn_journal_complete,
                    (turn_key, turn_number, decree, bundle, journal_bundle),
                )
            except Exception as exc:
                self._post_ui_event(self._on_turn_journal_error, (turn_key, exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_turn_journal_chunk(self, payload) -> None:
        turn_key, chunk = payload
        index = self._find_turn_entry_index(turn_key)
        if index is None:
            return
        current = self.turn_entries[index]
        updated = TurnDisplayEntry(key=current.key, label=current.label, content=current.content + chunk)
        self.turn_entries[index] = updated
        if self.selected_turn_key == turn_key:
            self._show_text_now(updated.content, title=updated.label)

    def _on_turn_journal_complete(self, payload) -> None:
        if self.state is None:
            return
        self.busy = False
        self._stop_activity()
        self._set_controls_enabled(True)
        turn_key, turn_number, decree, bundle, journal_bundle = payload
        index = self._find_turn_entry_index(turn_key)
        if index is None:
            return
        self.live_turn_stream_key = None
        entry = self.turn_entries[index]
        content = self._compose_turn_journal_content(turn_number, decree, bundle, journal_bundle.content)
        self.turn_entries[index] = TurnDisplayEntry(key=entry.key, label=entry.label, content=content)
        if self.selected_turn_key == turn_key:
            self._show_text_now(content, title=entry.label)
        history_index = turn_number - 1
        if 0 <= history_index < len(self.state.history):
            self.state.history[history_index].journal_entry = content
            self.engine.save_state(self.state)
        if journal_bundle.used_fallback and journal_bundle.warning:
            self.status_var.set(journal_bundle.warning)
        elif self.status_var.get().startswith("Срок завершен"):
            self.status_var.set("Живая летопись срока собрана и сохранена.")

    def _on_turn_journal_error(self, payload) -> None:
        self.busy = False
        self._stop_activity()
        self._set_controls_enabled(True)
        turn_key, exc = payload
        self.live_turn_stream_key = None
        index = self._find_turn_entry_index(turn_key)
        if index is not None:
            current = self.turn_entries[index]
            self.turn_entries[index] = TurnDisplayEntry(
                key=current.key,
                label=current.label,
                content="\n\n".join(
                    part for part in [current.content.strip(), "> Летопись этого срока оборвалась из-за ошибки стриминга."] if part
                ),
            )
            if self.selected_turn_key == turn_key:
                self._show_text_now(self.turn_entries[index].content, title=self.turn_entries[index].label)
        self.status_var.set("Срок завершился, но живая летопись не смогла дойти до экрана.")
        messagebox.showwarning("Ошибка стриминга", str(exc))

    def _load_turn_entries(self, state: GameState) -> None:
        self.live_turn_stream_key = None
        entries = [TurnDisplayEntry(key="prologue", label="Пролог", content=self._format_intro_block(state))]
        for entry in state.history:
            content = entry.journal_entry.strip() or self._format_history_turn_fallback(entry)
            entries.append(
                TurnDisplayEntry(
                    key=f"turn-{entry.turn}",
                    label=self._turn_entry_label(entry.turn, entry.time_label),
                    content=content,
                )
            )
        self.turn_entries = entries
        target_key = entries[-1].key if entries else None
        self._refresh_turns_list(target_key)
        if target_key is not None:
            self._show_turn_entry(target_key, stream=False)
        else:
            self.turn_title_var.set("Летопись сроков появится после старта кампании.")
            self._show_text_now("", title=self.turn_title_var.get())

    def _upsert_turn_entry(self, entry: TurnDisplayEntry, *, select: bool, stream: bool) -> None:
        index = self._find_turn_entry_index(entry.key)
        if index is None:
            self.turn_entries.append(entry)
        else:
            self.turn_entries[index] = entry
        target_key = entry.key if select else self.selected_turn_key or entry.key
        self._refresh_turns_list(target_key)
        if select:
            self._show_turn_entry(entry.key, stream=stream)

    def _find_turn_entry_index(self, key: str) -> int | None:
        for index, entry in enumerate(self.turn_entries):
            if entry.key == key:
                return index
        return None

    def _refresh_turns_list(self, target_key: str | None = None) -> None:
        self.turn_list_refreshing = True
        try:
            self.turns_listbox.delete(0, "end")
            for entry in self.turn_entries:
                self.turns_listbox.insert("end", entry.label)
            selected_index = self._find_turn_entry_index(target_key) if target_key is not None else None
            if selected_index is not None:
                self.turns_listbox.selection_clear(0, "end")
                self.turns_listbox.selection_set(selected_index)
                self.turns_listbox.activate(selected_index)
                self.turns_listbox.see(selected_index)
        finally:
            self.turn_list_refreshing = False

    def _on_turn_selected(self, _event=None) -> None:
        if self.turn_list_refreshing:
            return
        selection = self.turns_listbox.curselection()
        if not selection:
            return
        entry = self.turn_entries[selection[0]]
        self._show_turn_entry(entry.key, stream=False)

    def _show_turn_entry(self, key: str, *, stream: bool) -> None:
        index = self._find_turn_entry_index(key)
        if index is None:
            return
        entry = self.turn_entries[index]
        self.selected_turn_key = entry.key
        self.turn_title_var.set(entry.label)
        self._show_text_now(entry.content, title=entry.label)

    def _open_advisor_window(self) -> None:
        if self.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        if self.advisor_window is not None and self.advisor_window.is_alive:
            self.advisor_window.focus()
            return
        self.advisor_window = AdvisorChatWindow(self)

    def _refresh_advisor_window(self) -> None:
        if self.advisor_window is not None and self.advisor_window.is_alive:
            self.advisor_window.refresh()

    def _close_advisor_window(self) -> None:
        if self.advisor_window is not None and self.advisor_window.is_alive:
            self.advisor_window.close()
        self.advisor_window = None

    def _open_npc_window(self) -> None:
        if self.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        if self.npc_window is not None and self.npc_window.is_alive:
            self.npc_window.focus()
            return
        self.npc_window = NpcDirectoryWindow(self)

    def _refresh_npc_window(self) -> None:
        if self.npc_window is not None and self.npc_window.is_alive:
            self.npc_window.refresh()

    def _close_npc_window(self) -> None:
        if self.npc_window is not None and self.npc_window.is_alive:
            self.npc_window.close()
        self.npc_window = None

    def _show_history_dialog(self) -> None:
        if self.state is None:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("История правления")
        dialog.geometry("900x640")
        apply_window_chrome(dialog)

        wrapper = ttk.Frame(dialog, style="Card.TFrame", padding=16)
        wrapper.pack(fill="both", expand=True)
        ttk.Label(wrapper, text="История правления", style="CardTitle.TLabel").pack(anchor="w")

        history_holder = ttk.Frame(wrapper, style="Inset.TFrame")
        history_holder.pack(fill="both", expand=True, pady=(12, 0))
        history_holder.rowconfigure(0, weight=1)
        history_holder.columnconfigure(0, weight=1)
        history_text, history_scrollbar = create_scrolled_text(
            history_holder,
            font=("Georgia", 11),
        )
        history_text.grid(row=0, column=0, sticky="nsew")
        history_scrollbar.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        _configure_rich_text(history_text)
        _render_rich_text(history_text, self._format_history_block())

    def _render_state_snapshot(self, state: GameState, *, choices: list[str] | None = None) -> None:
        next_term = self.time_label_by_key.get(self.current_time_key, TIME_STEPS["month"].label)
        _season_key, season_label = season_for_date(state.current_date)
        current_date_text = format_game_date(state.current_date)
        self.stats_var.set(f"Дата: {current_date_text} | сезон: {season_label.lower()} | следующее решение {state.turn} | срок: {next_term} | {format_stats_line(state.stats)}")
        self.court_var.set(f"Настроение двора: {state.court_mood}")
        self.world_var.set(state.world_state)
        self.crises_var.set(self._bullet_join(state.active_crises))
        self.choices_var.set(self._bullet_join(choices or state.scenario.opening_choices))
        self._refresh_npc_window()
        return
        next_term = self.time_label_by_key.get(self.current_time_key, TIME_STEPS["month"].label)
        self.stats_var.set(f"Следующее решение {state.turn} | срок: {next_term} | {format_stats_line(state.stats)}")
        self.court_var.set(f"Настроение двора: {state.court_mood}")
        self.world_var.set(state.world_state)
        self.crises_var.set(self._bullet_join(state.active_crises))
        self.choices_var.set(self._bullet_join(choices or state.scenario.opening_choices))

    def _set_log(self, text: str) -> None:
        self._show_text_now(text)

    def _show_text_now(self, text: str, *, title: str | None = None) -> None:
        if title is not None:
            self.turn_title_var.set(title)
        _render_rich_text(self.log_text, text)

    def _start_activity(self, message: str) -> None:
        self.activity_var.set(message)
        try:
            self.activity_bar.start(10)
        except Exception:
            pass

    def _stop_activity(self) -> None:
        self.activity_var.set("Ожидание вашего решения.")
        try:
            self.activity_bar.stop()
        except Exception:
            pass

    def _finish_log_stream(self) -> None:
        self.skip_stream_button.state(["disabled"])

    def _format_intro_block(self, state: GameState) -> str:
        block = [
            self._section_banner("Пролог: начало"),
            state.scenario.title,
            f"{state.scenario.ruler_title} {state.scenario.ruler_name} | {state.scenario.realm_name} | {state.scenario.era}",
            "",
            self._wrap(state.scenario.opening_scene),
            "",
            "Состояние мира:",
            self._wrap(state.scenario.world_state),
            "",
            "Актуальные кризисы:",
            self._bullet_join(state.scenario.active_crises),
            "",
            "Первые возможности:",
            self._bullet_join(state.scenario.opening_choices),
            "",
            self._section_banner("Пролог: конец"),
        ]
        return "\n".join(block)

    def _format_loaded_block(self, state: GameState) -> str:
        lines = [
            self._section_banner("Кампания восстановлена"),
            f"Кампания восстановлена: {state.scenario.title}",
            f"{state.scenario.ruler_title} {state.scenario.ruler_name} | {state.scenario.realm_name}",
            "",
            "Последняя политическая картина:",
            self._wrap(state.world_state),
            "",
            "Последняя сцена:",
            self._wrap(state.last_scene or "Двор ждет нового указа."),
            "",
            self._section_banner("Мир снова ждет вашего решения"),
        ]
        return "\n".join(lines)

    def _format_turn_start_block(self, turn_number: int, decree: str, *, context: TurnContext | None = None) -> str:
        time_label = context.time_step.label if context is not None else ""
        lines = [
            self._turn_banner(turn_number, "начало срока", time_label),
        ]
        if context is not None:
            lines.extend(
                [
                    f"Прошел срок: **{context.time_step.label}**",
                    f"Период: **{format_game_date(context.start_date_iso)} — {format_game_date(context.end_date_iso)}**",
                    f"Сезон: **{context.season_label}**",
                    self._wrap(f"{context.time_step.lead}, и двор принес на стол мелкие беды и внезапные события."),
                    "",
                ]
            )
        lines.append(f"Главный указ: {decree}")
        if context is not None:
            if context.audiences:
                lines.extend(["", "Аудиенции подданных:", *self._format_resolved_matters(context.audiences)])
            if context.events:
                lines.extend(["", "События срока:", *self._format_resolved_matters(context.events)])
            lines.extend(["", f"Фоновый сдвиг показателей: {short_stat_signature(context.stat_changes)}"])
        lines.extend(["", "Совет закрывает двери, а мир начинает считать цену ваших решений."])
        return "\n".join(lines)

    def _format_turn_journal_entry(self, turn_number: int, decree: str, bundle: TurnResultBundle) -> str:
        return "\n\n".join(
            [
                self._format_turn_start_block(turn_number, decree, context=bundle.context),
                self._format_turn_block(turn_number, decree, bundle),
            ]
        )

    def _format_turn_block(self, turn_number: int, decree: str, bundle: TurnResultBundle) -> str:
        resolution = bundle.resolution
        time_label = bundle.context.time_step.label if bundle.context is not None else ""
        sections = [
            self._turn_banner(turn_number, "итог", time_label),
            f"Срок завершен: {resolution.title}",
            "",
            f"Главный указ: {decree}",
            "",
            self._wrap(resolution.scene),
            "",
            f"Эхо совета: {self._wrap(resolution.council_echo)}",
            f"Итог: {self._wrap(resolution.outcome_summary)}",
            f"Личная мысль: {self._wrap(resolution.private_reflection)}",
            "",
            "Советники:",
        ]
        for report in bundle.reports:
            sections.append(f"- {report.display_name}: {report.headline}. {report.recommendation}")
        sections.extend(
            [
                "",
                "Новости мира:",
                self._bullet_join(resolution.world_news),
                "",
                "Новые кризисы:",
                self._bullet_join(resolution.new_crises),
                "",
                "Следующие возможности:",
                self._bullet_join(resolution.choices),
                "",
                self._turn_banner(turn_number, "конец срока", time_label),
            ]
        )
        return "\n".join(sections)

    def _format_history_block(self) -> str:
        if self.state is None or not self.state.history:
            return "История пока пуста."
        lines: list[str] = [self._section_banner("Архив правления")]
        for entry in self.state.history:
            lines.append(entry.journal_entry.strip() or self._format_history_turn_fallback(entry))
            lines.append("")
        return "\n".join(lines).strip()

    def _format_history_turn_fallback(self, entry: HistoryEntry) -> str:
        advisors = [
            f"- {item.get('display_name', 'Советник')}: {item.get('headline', 'Без заголовка')}"
            for item in entry.advisors[:4]
            if isinstance(item, dict)
        ]
        time_label = entry.time_label or ""
        sections = [
            self._turn_banner(entry.turn, "архив", time_label),
            f"{self._turn_heading(entry.turn, time_label)}: {entry.resolution_title or 'Последствия указа'}",
            "",
            f"Главный указ: {entry.decree or 'Данные указа не сохранились.'}",
        ]
        if entry.audiences:
            sections.extend(["", "Аудиенции подданных:", *self._format_stored_matters(entry.audiences)])
        if entry.events:
            sections.extend(["", "События срока:", *self._format_stored_matters(entry.events)])
        sections.extend(
            [
                "",
                f"Итог: {self._wrap(entry.summary or 'Подробный текст этого срока не сохранился в старом формате сохранения.')}",
            ]
        )
        if advisors:
            sections.extend(["", "Советники:", *advisors])
        sections.extend(["", self._turn_banner(entry.turn, "конец архива", time_label)])
        return "\n".join(sections)

    def _format_resolved_matters(self, matters) -> list[str]:
        lines: list[str] = []
        for item in matters:
            if getattr(item, "is_custom", False):
                lines.append(f"- **{item.title}** — **свой ответ**. {self._wrap(item.choice_summary)}")
            else:
                lines.append(f"- **{item.title}** — {item.choice_label}. {self._wrap(item.choice_summary)}")
        return lines or ["- Пока ничего не произошло."]

    def _format_stored_matters(self, matters: list[dict[str, object]]) -> list[str]:
        lines: list[str] = []
        for item in matters:
            title = str(item.get("title", "Неизвестное дело")).strip()
            choice_label = str(item.get("choice_label", "Без решения")).strip()
            choice_summary = self._wrap(str(item.get("choice_summary", "")).strip())
            if bool(item.get("is_custom")):
                line = f"- **{title}** — **свой ответ**"
            else:
                line = f"- **{title}** — {choice_label}"
            if choice_summary:
                line = f"{line}. {choice_summary}"
            lines.append(line)
        return lines or ["- Пока ничего не сохранилось."]

    def _compose_turn_journal_content(
        self,
        turn_number: int,
        decree: str,
        bundle: TurnResultBundle,
        journal_content: str,
    ) -> str:
        start_block = self._format_turn_start_block(turn_number, decree, context=bundle.context)
        journal_text = journal_content.strip()
        if not journal_text:
            return "\n\n".join([start_block, self._format_turn_block(turn_number, decree, bundle)])
        if journal_text.startswith(self._turn_banner(turn_number, "начало срока", bundle.context.time_step.label if bundle.context else "")):
            return journal_text
        return "\n\n".join([start_block, journal_text])

    def _bullet_join(self, items: list[str]) -> str:
        if not items:
            return "- Пока ничего нет."
        return "\n".join(f"- {item}" for item in items)

    def _wrap(self, text: str, width: int = 100) -> str:
        del width
        return " ".join(text.split())

    def _section_banner(self, title: str, fill: str = "=") -> str:
        return f" {title.upper()} ".center(84, fill)

    def _turn_entry_label(self, turn_number: int, time_label: str = "") -> str:
        return f"{time_label or 'Решение'} · {turn_number}"

    def _turn_heading(self, turn_number: int, time_label: str = "") -> str:
        if time_label:
            return f"{time_label}, решение {turn_number}"
        return f"Решение {turn_number}"

    def _turn_banner(self, turn_number: int, label: str, time_label: str = "") -> str:
        return self._section_banner(f"{self._turn_heading(turn_number, time_label).lower()}: {label}")

    def _run_in_background(self, message: str, func, callback) -> None:
        if self.busy:
            return
        self.busy = True
        self.status_var.set(message)
        self._start_activity(message)
        self._set_controls_enabled(False)

        def worker() -> None:
            try:
                result = func()
                self.worker_queue.put(("success", callback, result))
            except Exception as exc:
                self.worker_queue.put(("error", exc))

        threading.Thread(target=worker, daemon=True).start()

    def _post_ui_event(self, handler, payload) -> None:
        self.worker_queue.put(("event", handler, payload))

    def _poll_worker_queue(self) -> None:
        try:
            while True:
                item = self.worker_queue.get_nowait()
                kind = item[0]
                if kind == "event":
                    _, handler, payload = item
                    handler(payload)
                    continue
                self.busy = False
                self._stop_activity()
                self._set_controls_enabled(True)
                if kind == "success":
                    _, callback, result = item
                    try:
                        callback(result)
                    except Exception as exc:
                        messagebox.showerror("Ошибка интерфейса", str(exc))
                        self.status_var.set("Произошла ошибка при обновлении интерфейса после ответа.")
                else:
                    _, exc = item
                    messagebox.showerror("Ошибка", str(exc))
                    self.status_var.set("Операция завершилась с ошибкой. Подробности показаны в диалоге.")
        except queue.Empty:
            pass
        finally:
            self.root.after(120, self._poll_worker_queue)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in [*self.controlled_widgets, *self.dynamic_controlled_widgets]:
            try:
                if enabled:
                    widget.state(["!disabled"])
                else:
                    widget.state(["disabled"])
            except Exception:
                if isinstance(widget, tk.Text):
                    widget.configure(state="normal" if enabled else "disabled")
        if self.advisor_window is not None and self.advisor_window.is_alive:
            self.advisor_window.set_app_busy(not enabled)
        if self.npc_window is not None and self.npc_window.is_alive:
            self.npc_window.set_app_busy(not enabled)
        if enabled:
            self._refresh_start_screen()


class ScrollableCardFrame:
    def __init__(self, parent: tk.Misc, *, background: str = CARD_BACKGROUND) -> None:
        self.container = ttk.Frame(parent, style="Card.TFrame")
        self.container.columnconfigure(0, weight=1)
        self.container.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self.container,
            bg=background,
            highlightthickness=0,
            bd=0,
            relief="flat",
        )
        self.scrollbar = SteampunkScrollbar(self.container, command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Card.TFrame")
        self.inner.columnconfigure(0, weight=1)
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(8, 0))

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)
        self.inner.bind("<Enter>", self._bind_mousewheel)
        self.inner.bind("<Leave>", self._unbind_mousewheel)

    def grid(self, **kwargs) -> None:
        self.container.grid(**kwargs)

    def _on_inner_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self.window_id, width=event.width)

    def _bind_mousewheel(self, _event=None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event=None) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        delta = int(-event.delta / 120) if getattr(event, "delta", 0) else 0
        if delta == 0:
            delta = -1
        self.canvas.yview_scroll(delta, "units")


class CourtAgendaWindow:
    def __init__(self, app: RulerDesktopApp) -> None:
        self.app = app
        self.is_alive = True

        self.window = tk.Toplevel(app.root)
        self.window.title("Аудиенции и события срока")
        self.window.geometry("1180x820")
        self.window.minsize(900, 640)
        apply_window_chrome(self.window)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        wrapper = ttk.Frame(self.window, style="App.TFrame", padding=16)
        wrapper.pack(fill="both", expand=True)
        wrapper.columnconfigure(0, weight=1)
        wrapper.columnconfigure(1, weight=1)
        wrapper.rowconfigure(1, weight=1)

        header = ttk.Frame(wrapper, style="Panel.TFrame", padding=14)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Аудиенции и события срока", style="PanelTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            textvariable=self.app.agenda_summary_var,
            style="Info.TLabel",
            wraplength=880,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Button(header, text="Закрыть", style="Muted.TButton", command=self.close).grid(row=0, column=1, rowspan=2, sticky="e", padx=(14, 0))

        audience_card = ttk.Frame(wrapper, style="Card.TFrame", padding=14)
        audience_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(14, 0))
        audience_card.columnconfigure(0, weight=1)
        audience_card.rowconfigure(1, weight=1)
        ttk.Label(audience_card, text="Аудиенции подданных", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.audience_scroll = ScrollableCardFrame(audience_card)
        self.audience_scroll.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        self.audience_list_frame = self.audience_scroll.inner
        self.audience_list_frame.columnconfigure(0, weight=1)

        event_card = ttk.Frame(wrapper, style="Card.TFrame", padding=14)
        event_card.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(14, 0))
        event_card.columnconfigure(0, weight=1)
        event_card.rowconfigure(1, weight=1)
        ttk.Label(event_card, text="События срока", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.event_scroll = ScrollableCardFrame(event_card)
        self.event_scroll.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        self.event_list_frame = self.event_scroll.inner
        self.event_list_frame.columnconfigure(0, weight=1)

        footer = ttk.Frame(wrapper, style="Panel.TFrame", padding=12)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ttk.Label(
            footer,
            text="События срока обязательны. Аудиенции оставлены короче, чтобы ход не распадался на рутину: разберите дела здесь, затем вернитесь к главному экрану и отдайте прямой указ.",
            style="Info.TLabel",
            wraplength=1080,
            justify="left",
        ).pack(anchor="w")

    def focus(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def refresh(self) -> None:
        if not self.is_alive:
            return
        if self.app.current_agenda is None and self.app.state is not None:
            self.app._refresh_agenda(force=False)
        if self.app.current_agenda is None:
            self.app._clear_children(self.audience_list_frame)
            self.app._clear_children(self.event_list_frame)
            ttk.Label(self.audience_list_frame, text="Срок еще не подготовлен.", style="Body.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Label(self.event_list_frame, text="Срок еще не подготовлен.", style="Body.TLabel").grid(row=0, column=0, sticky="w")
            return
        self.app._render_agenda(self.app.current_agenda)

    def close(self) -> None:
        self.app._sync_agenda_inputs_from_window()
        self.is_alive = False
        self.audience_scroll._unbind_mousewheel()
        self.event_scroll._unbind_mousewheel()
        self.window.destroy()
        self.app.audience_custom_inputs = {}
        self.app.event_custom_inputs = {}
        self.app.dynamic_controlled_widgets = []
        if self.app.agenda_window is self:
            self.app.agenda_window = None


class AdvisorChatWindow:
    def __init__(self, app: RulerDesktopApp) -> None:
        self.app = app
        self.busy = False
        self.live_reply_buffer = ""
        self.live_speaker_name = ""
        self.current_advisor_id = ADVISOR_SPECS[0].identifier
        self.is_alive = True
        self.option_by_label = {spec.display_name: spec.identifier for spec in ADVISOR_SPECS}

        self.window = tk.Toplevel(app.root)
        self.window.title("Приватный совет")
        self.window.geometry("920x720")
        self.window.minsize(720, 580)
        apply_window_chrome(self.window)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        self.advisor_var = tk.StringVar(value=ADVISOR_BY_ID[self.current_advisor_id].display_name)
        self.summary_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Выберите тон разговора и задайте вопрос советнику.")

        wrapper = ttk.Frame(self.window, style="App.TFrame", padding=16)
        wrapper.pack(fill="both", expand=True)
        wrapper.columnconfigure(0, weight=1)
        wrapper.rowconfigure(2, weight=1)

        header = ttk.Frame(wrapper, style="Panel.TFrame", padding=14)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="Личный разговор с советником", style="PanelTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.advisor_combo = ttk.Combobox(
            header,
            textvariable=self.advisor_var,
            values=[spec.display_name for spec in ADVISOR_SPECS],
            state="readonly",
            font=("Segoe UI", 10),
        )
        self.advisor_combo.grid(row=0, column=1, sticky="ew", padx=(14, 0))
        self.advisor_combo.bind("<<ComboboxSelected>>", self._on_advisor_selected)

        info_card = ttk.Frame(wrapper, style="Card.TFrame", padding=14)
        info_card.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(info_card, textvariable=self.summary_var, style="Body.TLabel", wraplength=840, justify="left").pack(anchor="w")

        transcript_card = ttk.Frame(wrapper, style="Card.TFrame", padding=12)
        transcript_card.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        transcript_card.columnconfigure(0, weight=1)
        transcript_card.columnconfigure(1, weight=0)
        transcript_card.rowconfigure(0, weight=1)
        self.chat_text, self.chat_scrollbar = create_scrolled_text(
            transcript_card,
            font=("Georgia", 11),
        )
        self.chat_text.grid(row=0, column=0, sticky="nsew")
        self.chat_scrollbar.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        self.chat_text.configure(state="disabled")
        _configure_rich_text(self.chat_text)

        compose_card = ttk.Frame(wrapper, style="Card.TFrame", padding=12)
        compose_card.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        compose_card.columnconfigure(0, weight=1)
        self.message_input = tk.Text(
            compose_card,
            height=5,
            wrap="word",
            font=("Segoe UI", 11),
            bg=FIELD_BACKGROUND,
            fg=TEXT_PRIMARY,
            insertbackground=BRASS_LIGHT,
            relief="flat",
            padx=12,
            pady=10,
        )
        configure_text_widget(self.message_input)
        self.message_input.grid(row=0, column=0, sticky="ew")
        self.message_input.bind("<Control-Return>", lambda _event: self._send_message())
        action_col = ttk.Frame(compose_card, style="Card.TFrame")
        action_col.grid(row=0, column=1, sticky="ns", padx=(12, 0))
        self.send_button = ttk.Button(action_col, text="Спросить", style="Accent.TButton", command=self._send_message)
        self.send_button.pack(fill="x")
        self.skip_button = ttk.Button(action_col, text="Живой ответ", style="Muted.TButton", command=self._finish_stream)
        self.skip_button.pack(fill="x", pady=(10, 0))
        self.skip_button.state(["disabled"])

        status_bar = ttk.Frame(wrapper, style="Panel.TFrame", padding=12)
        status_bar.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(status_bar, textvariable=self.status_var, style="Info.TLabel", wraplength=840, justify="left").pack(anchor="w")

        self.refresh()
        self.set_app_busy(app.busy)
        self.message_input.focus_set()

    def focus(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def close(self) -> None:
        self._finish_stream()
        self.is_alive = False
        self.window.destroy()
        if self.app.advisor_window is self:
            self.app.advisor_window = None

    def refresh(self) -> None:
        if not self.is_alive:
            return
        self._finish_stream()
        spec = ADVISOR_BY_ID[self.current_advisor_id]
        self.summary_var.set(f"{spec.display_name} — {spec.title}. {spec.brief}")
        self._render_thread()

    def set_app_busy(self, busy: bool) -> None:
        if not self.is_alive:
            return
        self._sync_controls()

    def _sync_controls(self) -> None:
        enabled = not self.app.busy and not self.busy
        try:
            if enabled:
                self.send_button.state(["!disabled"])
                self.advisor_combo.state(["!disabled", "readonly"])
                self.message_input.configure(state="normal")
            else:
                self.send_button.state(["disabled"])
                self.advisor_combo.state(["disabled"])
                self.message_input.configure(state="disabled")
        except Exception:
            if isinstance(self.message_input, tk.Text):
                self.message_input.configure(state="normal" if enabled else "disabled")
        self.skip_button.state(["disabled"])

    def _on_advisor_selected(self, _event=None) -> None:
        label = self.advisor_var.get().strip()
        advisor_id = self.option_by_label.get(label)
        if advisor_id is None:
            return
        self.current_advisor_id = advisor_id
        self.refresh()

    def _render_thread(self) -> None:
        _render_rich_text(self.chat_text, self._compose_thread_text())

    def _compose_thread_text(self) -> str:
        spec = ADVISOR_BY_ID[self.current_advisor_id]
        history = self.app.advisor_threads.get(self.current_advisor_id, [])
        parts = [self._section_banner(f"личный совет: {spec.display_name}")]
        if not history:
            parts.extend(
                [
                    f"{spec.display_name} ждет вопроса наедине.",
                    "",
                    self._format_block(
                        "Советник",
                        "Спросите о кризисе, слабом месте державы, следующем сроке или о том, кому сейчас нельзя доверять.",
                    ),
                ]
            )
        else:
            for item in history:
                speaker = "Вы" if item.get("role") == "user" else spec.display_name
                parts.append(self._format_block(speaker, str(item.get("content", ""))))
        if self.live_speaker_name:
            parts.append(self._format_block(self.live_speaker_name, self.live_reply_buffer))
        return "\n\n".join(part for part in parts if part.strip())

    def _send_message(self) -> None:
        if self.app.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        if self.busy or self.app.busy:
            return
        user_message = self.message_input.get("1.0", "end").strip()
        if not user_message:
            messagebox.showwarning("Пустой вопрос", "Введите вопрос советнику.")
            return

        advisor_id = self.current_advisor_id
        state = self.app.state
        history_before = list(self.app.advisor_threads.get(advisor_id, []))
        self.app.advisor_threads.setdefault(advisor_id, []).append({"role": "user", "content": user_message})
        self._append_block_now("Вы", user_message)
        self.message_input.delete("1.0", "end")
        self.busy = True
        self.status_var.set("Советник обдумывает ответ и выбирает, насколько откровенным быть.")
        self._sync_controls()
        speaker = ADVISOR_BY_ID[advisor_id].display_name
        self._begin_live_reply(speaker)

        def worker() -> None:
            try:
                bundle = self.app.engine.stream_chat_with_advisor(
                    state,
                    advisor_id,
                    history_before,
                    user_message,
                    on_delta=lambda chunk: self.app._post_ui_event(self._on_stream_chunk, chunk),
                )
                self.app._post_ui_event(self._on_reply, bundle)
            except Exception as exc:
                self.app._post_ui_event(self._on_error, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_stream_chunk(self, chunk: str) -> None:
        if not self.is_alive:
            return
        self.live_reply_buffer += chunk
        self._render_thread()

    def _on_reply(self, bundle: AdvisorChatBundle) -> None:
        if not self.is_alive:
            return
        self.busy = False
        self.app.advisor_threads.setdefault(bundle.advisor_id, []).append({"role": "assistant", "content": bundle.reply})
        speaker = ADVISOR_BY_ID[bundle.advisor_id].display_name
        self.live_speaker_name = ""
        self.live_reply_buffer = bundle.reply
        self._render_thread()
        if bundle.used_fallback and bundle.warning:
            self.status_var.set(bundle.warning)
            self.app.status_var.set(bundle.warning)
        else:
            self.status_var.set(f"{speaker} закончил и ждет вашего следующего вопроса.")
        self._sync_controls()

    def _on_error(self, exc: Exception) -> None:
        if not self.is_alive:
            return
        self.busy = False
        partial_reply = self.live_reply_buffer.strip()
        self.live_speaker_name = ""
        self.live_reply_buffer = ""
        note = "> Ответ оборвался из-за ошибки соединения."
        if partial_reply:
            self.app.advisor_threads.setdefault(self.current_advisor_id, []).append(
                {"role": "assistant", "content": f"{partial_reply}\n\n{note}"}
            )
        else:
            self.app.advisor_threads.setdefault(self.current_advisor_id, []).append({"role": "assistant", "content": note})
        self._render_thread()
        self.status_var.set("Разговор сорвался из-за ошибки. Подробности показаны в диалоге.")
        self._sync_controls()
        messagebox.showerror("Ошибка разговора", str(exc))

    def _append_block_now(self, speaker: str, content: str) -> None:
        del speaker, content
        self._render_thread()

    def _begin_live_reply(self, speaker: str) -> None:
        self.live_speaker_name = speaker
        self.live_reply_buffer = ""
        self._render_thread()

    def _finish_stream(self) -> None:
        self.live_speaker_name = ""
        self.live_reply_buffer = ""
        self._sync_controls()

    def _format_block(self, speaker: str, content: str) -> str:
        return f"### {speaker}\n{self._format_content(content)}"

    def _format_content(self, content: str, width: int = 78) -> str:
        del width
        lines: list[str] = []
        for paragraph in content.splitlines():
            cleaned = paragraph.strip()
            if not cleaned:
                lines.append("")
                continue
            if cleaned.startswith(("#", "-", "*", ">", "`")):
                lines.append(cleaned)
            else:
                lines.append(" ".join(cleaned.split()))
        return "\n".join(lines).strip()

    def _section_banner(self, title: str) -> str:
        return f" {title.upper()} ".center(84, "=")


def main() -> int:
    return RulerDesktopApp().run()


def configure_tk_runtime() -> None:
    if os.environ.get("TCL_LIBRARY") and os.environ.get("TK_LIBRARY"):
        return

    candidates = [
        Path(sys.base_prefix),
        Path(sys.base_exec_prefix),
        Path(sys.executable).resolve().parent.parent,
    ]
    checked: set[str] = set()
    for base in candidates:
        key = str(base)
        if key in checked:
            continue
        checked.add(key)
        if not os.environ.get("TCL_LIBRARY"):
            for path in list(base.glob("tcl/tcl*")) + list(base.glob("lib/tcl*")):
                if (path / "init.tcl").exists():
                    os.environ["TCL_LIBRARY"] = str(path)
                    break
        if not os.environ.get("TK_LIBRARY"):
            for path in list(base.glob("tcl/tk*")) + list(base.glob("lib/tk*")):
                if path.exists():
                    os.environ["TK_LIBRARY"] = str(path)
                    break
        if os.environ.get("TCL_LIBRARY") and os.environ.get("TK_LIBRARY"):
            return
