from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from ruler_game.ui_rich_text import configure_rich_text as _configure_rich_text, render_rich_text as _render_rich_text
from ruler_game.ui_theme import (
    BRASS_LIGHT,
    COPPER_DARK,
    FIELD_BACKGROUND,
    SteampunkScrollbar,
    TEXT_PRIMARY,
    apply_window_chrome,
    configure_listbox,
    configure_text_widget,
    create_scrolled_text,
)

if TYPE_CHECKING:
    from ruler_game.ui import RulerDesktopApp


STATUS_LABELS = {
    "all": "Все",
    "in_capital": "В столице",
    "traveling": "В пути",
    "abroad": "За границей",
    "unavailable": "Недоступен",
}


class NpcDirectoryWindow:
    def __init__(self, app: RulerDesktopApp) -> None:
        self.app = app
        self.is_alive = True
        self.busy = False
        self.current_npc_id: str | None = None
        self.visible_npc_ids: list[str] = []
        self.filter_label_var = tk.StringVar(value=STATUS_LABELS["all"])
        self.filter_key_by_label = {label: key for key, label in STATUS_LABELS.items()}
        self.status_var = tk.StringVar(value="Выберите персонажа, чтобы открыть его досье.")

        self.window = tk.Toplevel(app.root)
        self.window.title("Персонажи мира")
        self.window.geometry("1080x780")
        self.window.minsize(820, 620)
        apply_window_chrome(self.window)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        wrapper = ttk.Frame(self.window, style="App.TFrame", padding=16)
        wrapper.pack(fill="both", expand=True)
        wrapper.columnconfigure(0, weight=0)
        wrapper.columnconfigure(1, weight=1)
        wrapper.rowconfigure(1, weight=1)

        header = ttk.Frame(wrapper, style="Panel.TFrame", padding=14)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="Персонажи мира", style="PanelTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.filter_combo = ttk.Combobox(
            header,
            textvariable=self.filter_label_var,
            values=list(STATUS_LABELS.values()),
            state="readonly",
            font=("Segoe UI", 10),
            width=18,
        )
        self.filter_combo.grid(row=0, column=1, sticky="e")
        self.filter_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        roster_card = ttk.Frame(wrapper, style="Card.TFrame", padding=14)
        roster_card.grid(row=1, column=0, sticky="nsew", padx=(0, 12), pady=(12, 0))
        roster_card.columnconfigure(0, weight=1)
        roster_card.columnconfigure(1, weight=0)
        roster_card.rowconfigure(1, weight=1)
        ttk.Label(roster_card, text="Известные NPC", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.npc_listbox = tk.Listbox(
            roster_card,
            width=30,
            activestyle="none",
            exportselection=False,
            font=("Segoe UI", 10),
            bg=FIELD_BACKGROUND,
            fg=TEXT_PRIMARY,
            selectbackground=COPPER_DARK,
            selectforeground=TEXT_PRIMARY,
            relief="flat",
            highlightthickness=0,
        )
        configure_listbox(self.npc_listbox)
        self.npc_listbox.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        self.npc_scrollbar = SteampunkScrollbar(roster_card, command=self.npc_listbox.yview)
        self.npc_scrollbar.grid(row=1, column=1, sticky="ns", padx=(8, 0), pady=(12, 0))
        self.npc_listbox.configure(yscrollcommand=self.npc_scrollbar.set)
        self.npc_listbox.bind("<<ListboxSelect>>", self._on_select)

        detail_area = ttk.Frame(wrapper, style="App.TFrame")
        detail_area.grid(row=1, column=1, sticky="nsew", pady=(12, 0))
        detail_area.columnconfigure(0, weight=1)
        detail_area.rowconfigure(0, weight=1)

        dossier_card = ttk.Frame(detail_area, style="Card.TFrame", padding=12)
        dossier_card.grid(row=0, column=0, sticky="nsew")
        dossier_card.columnconfigure(0, weight=1)
        dossier_card.columnconfigure(1, weight=0)
        dossier_card.rowconfigure(0, weight=1)
        self.detail_text, self.detail_scrollbar = create_scrolled_text(
            dossier_card,
            font=("Georgia", 11),
        )
        self.detail_text.grid(row=0, column=0, sticky="nsew")
        self.detail_scrollbar.grid(row=0, column=1, sticky="ns", padx=(8, 0))
        self.detail_text.configure(state="disabled")
        _configure_rich_text(self.detail_text)

        compose_card = ttk.Frame(detail_area, style="Card.TFrame", padding=12)
        compose_card.grid(row=1, column=0, sticky="ew", pady=(12, 0))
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

        status_bar = ttk.Frame(wrapper, style="Panel.TFrame", padding=12)
        status_bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Label(status_bar, textvariable=self.status_var, style="Info.TLabel", wraplength=980, justify="left").pack(anchor="w")

        self.refresh()
        self.set_app_busy(app.busy)

    def focus(self) -> None:
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def close(self) -> None:
        self.is_alive = False
        self.window.destroy()
        if getattr(self.app, "npc_window", None) is self:
            self.app.npc_window = None

    def refresh(self, select_npc_id: str | None = None) -> None:
        if not self.is_alive:
            return
        if self.app.state is None:
            self.visible_npc_ids = []
            self.current_npc_id = None
            self.npc_listbox.delete(0, "end")
            _render_rich_text(self.detail_text, "### Нет кампании\nСначала начните новую игру или загрузите сохранение.")
            self.status_var.set("Нет активной кампании.")
            self._sync_controls()
            return

        target_npc_id = select_npc_id or self.current_npc_id
        selected_filter = self.filter_key_by_label.get(self.filter_label_var.get(), "all")
        registry = self.app.state.npc_registry
        self.visible_npc_ids = []
        self.npc_listbox.delete(0, "end")

        for npc_id in registry.known_npc_ids:
            record = registry.records.get(npc_id)
            if record is None:
                continue
            if selected_filter != "all" and record.state.status != selected_filter:
                continue
            self.visible_npc_ids.append(npc_id)
            label = f"{record.profile.full_name} • {record.profile.role} • {STATUS_LABELS.get(record.state.status, record.state.status)}"
            self.npc_listbox.insert("end", label)

        if not self.visible_npc_ids:
            self.current_npc_id = None
            _render_rich_text(self.detail_text, "### Персонажи не найдены\nПопробуйте другой фильтр или дождитесь новых визитов.")
            self.status_var.set("По текущему фильтру подходящих NPC нет.")
            self._sync_controls()
            return

        if target_npc_id not in self.visible_npc_ids:
            target_npc_id = self.visible_npc_ids[0]
        self.current_npc_id = target_npc_id
        selected_index = self.visible_npc_ids.index(target_npc_id)
        self.npc_listbox.selection_clear(0, "end")
        self.npc_listbox.selection_set(selected_index)
        self.npc_listbox.activate(selected_index)
        self.npc_listbox.see(selected_index)
        self._render_current_npc()

    def set_app_busy(self, busy: bool) -> None:
        del busy
        if not self.is_alive:
            return
        self._sync_controls()

    def _sync_controls(self) -> None:
        record = self._current_record()
        can_chat = (
            record is not None
            and record.state.is_chat_available
            and not self.app.busy
            and not self.busy
        )
        try:
            if can_chat:
                self.send_button.state(["!disabled"])
                self.message_input.configure(state="normal")
            else:
                self.send_button.state(["disabled"])
                self.message_input.configure(state="disabled")
        except Exception:
            self.message_input.configure(state="normal" if can_chat else "disabled")

    def _on_filter_changed(self, _event=None) -> None:
        self.refresh()

    def _on_select(self, _event=None) -> None:
        selection = self.npc_listbox.curselection()
        if not selection:
            return
        index = int(selection[0])
        if 0 <= index < len(self.visible_npc_ids):
            self.current_npc_id = self.visible_npc_ids[index]
            self._render_current_npc()

    def _current_record(self):
        if self.app.state is None or not self.current_npc_id:
            return None
        return self.app.state.npc_registry.records.get(self.current_npc_id)

    def _render_current_npc(self) -> None:
        record = self._current_record()
        if record is None:
            _render_rich_text(self.detail_text, "### Персонаж не найден")
            self.status_var.set("Не удалось открыть досье персонажа.")
            self._sync_controls()
            return

        lines = [
            f"## {record.profile.full_name}",
            f"**Роль:** {record.profile.role}",
            f"**Статус:** {STATUS_LABELS.get(record.state.status, record.state.status)}",
            f"**Где сейчас:** {record.state.current_location_label or 'неизвестно'}",
            f"**Происхождение:** {record.profile.origin_realm}, {record.profile.origin_region}",
            f"**Фракция:** {record.profile.faction}",
            f"**Манера речи:** {record.profile.speech_style or 'неизвестно'}",
            f"**Темперамент:** {record.profile.temperament or 'неизвестно'}",
            "",
            "### Замысел",
            f"- Текущая цель: {record.state.current_goal or 'не раскрыта'}",
            f"- Канал давления: {record.state.current_pressure or 'неясен'}",
            f"- Причина доступности: {record.state.availability_reason or 'нет данных'}",
            "",
            "### Внешность",
            record.profile.appearance.visual_summary or "Внешность пока не описана.",
            f"- Возраст: {record.profile.appearance.age_impression or 'неизвестно'}",
            f"- Телосложение: {record.profile.appearance.build or 'неизвестно'}",
            f"- Осанка: {record.profile.appearance.posture or 'неизвестно'}",
            f"- Лицо: {record.profile.appearance.face or 'неизвестно'}",
            f"- Глаза: {record.profile.appearance.eyes or 'неизвестно'}",
            f"- Волосы: {record.profile.appearance.hair or 'неизвестно'}",
            f"- Кожа: {record.profile.appearance.skin or 'неизвестно'}",
            f"- Одежда: {record.profile.appearance.clothing or 'неизвестно'}",
        ]

        if record.profile.appearance.status_markers:
            lines.append(f"- Знаки статуса: {', '.join(record.profile.appearance.status_markers)}")
        if record.profile.appearance.distinctive_features:
            lines.append(f"- Отличительные черты: {', '.join(record.profile.appearance.distinctive_features)}")
        if record.profile.appearance.mannerisms:
            lines.append(f"- Манеры: {', '.join(record.profile.appearance.mannerisms)}")

        lines.extend(["", "### Память и слухи"])
        if record.memory.key_events:
            lines.extend(f"- {item}" for item in record.memory.key_events[:4])
        if record.memory.recent_offscreen_actions:
            lines.extend(f"- Вне экрана: {item}" for item in record.memory.recent_offscreen_actions[:4])
        if not record.memory.key_events and not record.memory.recent_offscreen_actions:
            lines.append("- Существенных следов в памяти пока нет.")

        lines.extend(["", "### Разговоры"])
        if record.memory.conversation_log:
            for item in record.memory.conversation_log[-8:]:
                speaker = "Вы" if item.get("role") == "user" else record.profile.full_name
                lines.extend([f"#### {speaker}", str(item.get("content", "")).strip()])
        else:
            lines.append("Разговоров с этим NPC пока не было.")

        _render_rich_text(self.detail_text, "\n\n".join(part for part in lines if part.strip()))
        if record.state.is_chat_available:
            self.status_var.set(f"{record.profile.full_name} доступен для разговора в столице.")
        else:
            self.status_var.set(record.state.availability_reason or "Этот NPC сейчас недоступен.")
        self._sync_controls()

    def _send_message(self) -> None:
        if self.app.state is None:
            messagebox.showinfo("Нет кампании", "Сначала начните новую игру или загрузите сохранение.")
            return
        if self.busy or self.app.busy:
            return
        record = self._current_record()
        if record is None or self.current_npc_id is None:
            messagebox.showinfo("Нет персонажа", "Сначала выберите NPC из списка.")
            return
        if not record.state.is_chat_available:
            self.status_var.set(record.state.availability_reason or "Этот NPC сейчас недоступен.")
            self._sync_controls()
            return

        prompt = self.message_input.get("1.0", "end").strip()
        if not prompt:
            messagebox.showwarning("Пустой вопрос", "Введите текст, прежде чем отправлять его NPC.")
            return

        npc_id = self.current_npc_id
        self.busy = True
        self.status_var.set(f"{record.profile.full_name} обдумывает ответ.")
        self.message_input.delete("1.0", "end")
        self._sync_controls()

        def worker() -> None:
            try:
                bundle = self.app.engine.chat_with_npc(self.app.state, npc_id, prompt)
                self.app._post_ui_event(self._on_reply, {"npc_id": npc_id, "bundle": bundle})
            except Exception as exc:
                self.app._post_ui_event(self._on_error, exc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_reply(self, payload) -> None:
        if not self.is_alive:
            return
        self.busy = False
        npc_id = str(payload.get("npc_id", "")).strip()
        bundle = payload.get("bundle")
        self.refresh(select_npc_id=npc_id or self.current_npc_id)
        if bundle is not None and getattr(bundle, "warning", None):
            self.status_var.set(bundle.warning)
        else:
            record = self._current_record()
            if record is not None:
                self.status_var.set(f"{record.profile.full_name} ответил и запомнил этот разговор.")
        self._sync_controls()

    def _on_error(self, exc: Exception) -> None:
        if not self.is_alive:
            return
        self.busy = False
        self.status_var.set("Разговор с NPC сорвался из-за ошибки.")
        self._sync_controls()
        messagebox.showerror("Ошибка разговора", str(exc))
