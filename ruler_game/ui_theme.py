from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk


ASSET_DIR = Path(__file__).resolve().parent / "assets"
HERO_IMAGE_PATH = ASSET_DIR / "steampunk_throne_room.png"

APP_BACKGROUND = "#100d0b"
CARD_BACKGROUND = "#211912"
PANEL_BACKGROUND = "#2a2118"
INSET_BACKGROUND = "#15110e"
DOCUMENT_BACKGROUND = "#101414"
FIELD_BACKGROUND = "#19130f"

TEXT_PRIMARY = "#f3e4cc"
TEXT_MUTED = "#c9b799"
TEXT_DIM = "#92806a"
TEXT_DISABLED = "#816f5c"

BRASS = "#d5a04f"
BRASS_LIGHT = "#f1c878"
COPPER = "#b76a3e"
COPPER_DARK = "#753a26"
PATINA = "#3c7f78"
BURGUNDY = "#5a2632"
COAL = "#0a0908"
BORDER = "#6d5130"
BORDER_SOFT = "#3a2f23"
SCROLLBAR_WIDTH = 13
SCROLLBAR_MIN_THUMB = 34


def apply_window_chrome(widget: tk.Misc) -> None:
    widget.configure(bg=APP_BACKGROUND)


class SteampunkScrollbar(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        *,
        command=None,
        orient: str = "vertical",
        auto_hide: bool = True,
        width: int = SCROLLBAR_WIDTH,
    ) -> None:
        if orient != "vertical":
            raise ValueError("SteampunkScrollbar currently supports only vertical orientation")
        super().__init__(
            parent,
            width=width,
            bg=CARD_BACKGROUND,
            bd=0,
            highlightthickness=0,
            relief="flat",
            cursor="hand2",
        )
        self.command = command
        self.auto_hide = auto_hide
        self._first = 0.0
        self._last = 1.0
        self._drag_y: int | None = None
        self._drag_first = 0.0
        self._grid_options: dict | None = None
        self._pack_options: dict | None = None
        self._manager: str | None = None
        self._visible = True

        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def grid(self, **kwargs) -> None:  # type: ignore[override]
        self._manager = "grid"
        self._grid_options = dict(kwargs)
        if self._visible:
            super().grid(**kwargs)

    def pack(self, **kwargs) -> None:  # type: ignore[override]
        self._manager = "pack"
        self._pack_options = dict(kwargs)
        if self._visible:
            super().pack(**kwargs)

    def set(self, first: str | float, last: str | float) -> None:
        self._first = max(0.0, min(1.0, float(first)))
        self._last = max(self._first, min(1.0, float(last)))
        self._sync_visibility()
        self._draw()

    def _sync_visibility(self) -> None:
        should_show = not self.auto_hide or self._first > 0.001 or self._last < 0.999
        if should_show == self._visible:
            return
        self._visible = should_show
        if should_show:
            if self._manager == "grid" and self._grid_options is not None:
                super().grid(**self._grid_options)
            elif self._manager == "pack" and self._pack_options is not None:
                super().pack(**self._pack_options)
        else:
            if self._manager == "grid":
                super().grid_remove()
            elif self._manager == "pack":
                super().pack_forget()

    def _thumb_bounds(self) -> tuple[int, int]:
        height = max(1, self.winfo_height())
        track_top = 8
        track_bottom = max(track_top + 1, height - 8)
        track_height = track_bottom - track_top
        visible_fraction = max(0.04, min(1.0, self._last - self._first))
        thumb_height = max(SCROLLBAR_MIN_THUMB, int(track_height * visible_fraction))
        thumb_height = min(track_height, thumb_height)
        movable = max(1, track_height - thumb_height)
        top = track_top + int(movable * self._first / max(0.0001, 1.0 - visible_fraction))
        bottom = min(track_bottom, top + thumb_height)
        return top, bottom

    def _draw(self) -> None:
        self.delete("all")
        width = max(1, self.winfo_width() or SCROLLBAR_WIDTH)
        height = max(1, self.winfo_height())
        center = width // 2
        self.create_line(center, 8, center, height - 8, fill=BORDER_SOFT, width=3)
        self.create_line(center, 10, center, height - 10, fill=INSET_BACKGROUND, width=1)
        if self._last - self._first >= 0.999 and self.auto_hide:
            return
        top, bottom = self._thumb_bounds()
        self.create_line(center, top, center, bottom, fill=BRASS, width=7, capstyle="round")
        self.create_line(center, top + 3, center, bottom - 3, fill=BRASS_LIGHT, width=2, capstyle="round")
        for y in (top + 8, bottom - 8):
            if top < y < bottom:
                self.create_oval(center - 2, y - 2, center + 2, y + 2, fill=COPPER_DARK, outline="")

    def _on_press(self, event: tk.Event) -> None:
        top, bottom = self._thumb_bounds()
        y = int(event.y)
        if top <= y <= bottom:
            self._drag_y = y
            self._drag_first = self._first
            return
        page = max(0.05, self._last - self._first)
        direction = -1 if y < top else 1
        self._moveto(self._first + direction * page)

    def _on_drag(self, event: tk.Event) -> None:
        if self._drag_y is None:
            return
        top, bottom = self._thumb_bounds()
        track_height = max(1, self.winfo_height() - 16)
        thumb_height = max(1, bottom - top)
        movable = max(1, track_height - thumb_height)
        fraction = max(0.0001, self._last - self._first)
        delta = (int(event.y) - self._drag_y) / movable * (1.0 - fraction)
        self._moveto(self._drag_first + delta)

    def _on_release(self, _event: tk.Event) -> None:
        self._drag_y = None

    def _moveto(self, first: float) -> None:
        fraction = max(0.0001, self._last - self._first)
        target = max(0.0, min(1.0 - fraction, first))
        if self.command is not None:
            self.command("moveto", f"{target:.6f}")


def configure_ttk_style(style: ttk.Style) -> None:
    style.theme_use("clam")

    style.configure("App.TFrame", background=APP_BACKGROUND)
    style.configure("Card.TFrame", background=CARD_BACKGROUND, relief="solid", borderwidth=1)
    style.configure("Panel.TFrame", background=PANEL_BACKGROUND, relief="solid", borderwidth=1)
    style.configure("Inset.TFrame", background=INSET_BACKGROUND)

    style.configure(
        "Title.TLabel",
        background=APP_BACKGROUND,
        foreground=TEXT_PRIMARY,
        font=("Georgia", 28, "bold"),
    )
    style.configure(
        "Subtitle.TLabel",
        background=APP_BACKGROUND,
        foreground=TEXT_MUTED,
        font=("Segoe UI", 11),
    )
    style.configure(
        "CardTitle.TLabel",
        background=CARD_BACKGROUND,
        foreground=BRASS_LIGHT,
        font=("Georgia", 16, "bold"),
    )
    style.configure(
        "PanelTitle.TLabel",
        background=PANEL_BACKGROUND,
        foreground=BRASS_LIGHT,
        font=("Georgia", 15, "bold"),
    )
    style.configure("Body.TLabel", background=CARD_BACKGROUND, foreground=TEXT_PRIMARY, font=("Segoe UI", 10))
    style.configure("CardInfo.TLabel", background=CARD_BACKGROUND, foreground=TEXT_MUTED, font=("Segoe UI", 10))
    style.configure("Info.TLabel", background=PANEL_BACKGROUND, foreground=TEXT_MUTED, font=("Segoe UI", 10))
    style.configure("Accent.TLabel", background=CARD_BACKGROUND, foreground=BRASS, font=("Segoe UI Semibold", 10))

    style.configure(
        "Accent.TButton",
        font=("Segoe UI Semibold", 10),
        padding=(18, 12),
        background=COPPER,
        foreground="#fff4df",
        borderwidth=1,
        relief="flat",
        focusthickness=0,
        focuscolor=APP_BACKGROUND,
        lightcolor=BRASS_LIGHT,
        darkcolor=COPPER_DARK,
        bordercolor=BRASS,
    )
    style.configure(
        "Muted.TButton",
        font=("Segoe UI", 10),
        padding=(16, 11),
        background="#26352f",
        foreground=TEXT_PRIMARY,
        borderwidth=1,
        relief="flat",
        focusthickness=0,
        focuscolor=APP_BACKGROUND,
        lightcolor=PATINA,
        darkcolor="#17231f",
        bordercolor="#4b756d",
    )
    style.map(
        "Accent.TButton",
        background=[
            ("disabled", "#4b3429"),
            ("pressed", COPPER_DARK),
            ("active", "#cc7a48"),
            ("!disabled", COPPER),
        ],
        foreground=[("disabled", TEXT_DISABLED), ("!disabled", "#fff4df")],
        bordercolor=[("pressed", BRASS_LIGHT), ("active", BRASS_LIGHT), ("!disabled", BRASS)],
        lightcolor=[("pressed", COPPER), ("active", BRASS_LIGHT), ("!disabled", BRASS)],
        darkcolor=[("pressed", COAL), ("active", COPPER_DARK), ("!disabled", COPPER_DARK)],
    )
    style.map(
        "Muted.TButton",
        background=[
            ("disabled", "#1a1714"),
            ("pressed", "#1e2a26"),
            ("active", "#30483f"),
            ("!disabled", "#26352f"),
        ],
        foreground=[("disabled", TEXT_DISABLED), ("!disabled", TEXT_PRIMARY)],
        bordercolor=[("pressed", PATINA), ("active", BRASS), ("!disabled", "#4b756d")],
        lightcolor=[("pressed", "#355c54"), ("active", PATINA), ("!disabled", PATINA)],
        darkcolor=[("pressed", COAL), ("active", "#22332e"), ("!disabled", "#17231f")],
    )

    style.configure(
        "TEntry",
        fieldbackground=FIELD_BACKGROUND,
        background=FIELD_BACKGROUND,
        foreground=TEXT_PRIMARY,
        bordercolor=BORDER_SOFT,
        lightcolor=BORDER,
        darkcolor=COAL,
        insertcolor=BRASS_LIGHT,
        padding=(8, 7),
    )
    style.map(
        "TEntry",
        fieldbackground=[("disabled", "#1a1714"), ("!disabled", FIELD_BACKGROUND)],
        foreground=[("disabled", TEXT_DISABLED), ("!disabled", TEXT_PRIMARY)],
        bordercolor=[("focus", BRASS), ("!focus", BORDER_SOFT)],
    )

    style.configure(
        "TCombobox",
        fieldbackground=FIELD_BACKGROUND,
        background=PANEL_BACKGROUND,
        foreground=TEXT_PRIMARY,
        arrowcolor=BRASS,
        bordercolor=BORDER_SOFT,
        lightcolor=BORDER,
        darkcolor=COAL,
        padding=(8, 6),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", FIELD_BACKGROUND), ("disabled", "#1a1714")],
        foreground=[("disabled", TEXT_DISABLED), ("readonly", TEXT_PRIMARY)],
        arrowcolor=[("disabled", TEXT_DISABLED), ("!disabled", BRASS_LIGHT)],
        bordercolor=[("focus", BRASS), ("!focus", BORDER_SOFT)],
    )

    style.configure(
        "Loading.Horizontal.TProgressbar",
        troughcolor=INSET_BACKGROUND,
        background=BRASS,
        bordercolor=BORDER_SOFT,
        lightcolor=BRASS_LIGHT,
        darkcolor=COPPER_DARK,
    )
    style.configure(
        "Vertical.TScrollbar",
        gripcount=0,
        background=PANEL_BACKGROUND,
        darkcolor=COAL,
        lightcolor=BORDER,
        troughcolor=INSET_BACKGROUND,
        bordercolor=BORDER_SOFT,
        arrowcolor=BRASS_LIGHT,
    )


def configure_text_widget(widget: tk.Text, *, variant: str = "field") -> None:
    background = DOCUMENT_BACKGROUND if variant == "document" else FIELD_BACKGROUND
    widget.configure(
        bg=background,
        fg=TEXT_PRIMARY,
        insertbackground=BRASS_LIGHT,
        selectbackground=BURGUNDY,
        selectforeground="#fff4df",
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER_SOFT,
        highlightcolor=BRASS,
    )


def create_scrolled_text(
    parent: tk.Misc,
    *,
    font: tuple[str, int] | tuple[str, int, str],
    variant: str = "document",
    padx: int = 16,
    pady: int = 16,
    wrap: str = "word",
) -> tuple[tk.Text, SteampunkScrollbar]:
    background = DOCUMENT_BACKGROUND if variant == "document" else FIELD_BACKGROUND
    text = tk.Text(
        parent,
        wrap=wrap,
        font=font,
        bg=background,
        fg=TEXT_PRIMARY,
        insertbackground=BRASS_LIGHT,
        relief="flat",
        padx=padx,
        pady=pady,
    )
    configure_text_widget(text, variant=variant)
    scrollbar = SteampunkScrollbar(parent, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    return text, scrollbar


def configure_listbox(widget: tk.Listbox) -> None:
    widget.configure(
        bg=FIELD_BACKGROUND,
        fg=TEXT_PRIMARY,
        selectbackground=BURGUNDY,
        selectforeground="#fff4df",
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=BORDER_SOFT,
        highlightcolor=BRASS,
        activestyle="none",
    )
