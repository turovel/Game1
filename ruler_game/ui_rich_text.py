from __future__ import annotations

import re
import tkinter as tk
from tkinter import font as tkfont

from ruler_game.ui_theme import (
    BRASS,
    BRASS_LIGHT,
    COPPER,
    DOCUMENT_BACKGROUND,
    FIELD_BACKGROUND,
    PATINA,
    TEXT_MUTED,
    TEXT_PRIMARY,
)


INLINE_MARKUP_RE = re.compile(r"(\*\*.+?\*\*|`.+?`|(?<!\*)\*[^*\n]+?\*(?!\*))")


def configure_rich_text(widget: tk.Text) -> None:
    base_font = tkfont.Font(font=widget.cget("font"))
    base_size = abs(int(base_font.cget("size")))

    fonts = {
        "h1": tkfont.Font(font=base_font),
        "h2": tkfont.Font(font=base_font),
        "h3": tkfont.Font(font=base_font),
        "bold": tkfont.Font(font=base_font),
        "italic": tkfont.Font(font=base_font),
        "banner": tkfont.Font(font=base_font),
        "speaker": tkfont.Font(font=base_font),
        "code": tkfont.Font(family="Cascadia Mono", size=max(base_size - 1, 10)),
    }
    fonts["h1"].configure(size=base_size + 6, weight="bold")
    fonts["h2"].configure(size=base_size + 4, weight="bold")
    fonts["h3"].configure(size=base_size + 2, weight="bold")
    fonts["bold"].configure(weight="bold")
    fonts["italic"].configure(slant="italic")
    fonts["banner"].configure(weight="bold")
    fonts["speaker"].configure(weight="bold")
    widget._rich_fonts = fonts  # type: ignore[attr-defined]

    widget.tag_configure("rt_body", spacing1=2, spacing3=5)
    widget.tag_configure("rt_h1", font=fonts["h1"], foreground=BRASS_LIGHT, spacing1=12, spacing3=7)
    widget.tag_configure("rt_h2", font=fonts["h2"], foreground=BRASS, spacing1=10, spacing3=6)
    widget.tag_configure("rt_h3", font=fonts["h3"], foreground=COPPER, spacing1=8, spacing3=4)
    widget.tag_configure("rt_bold", font=fonts["bold"], foreground=TEXT_PRIMARY)
    widget.tag_configure("rt_italic", font=fonts["italic"], foreground=TEXT_MUTED)
    widget.tag_configure(
        "rt_code",
        font=fonts["code"],
        foreground=BRASS_LIGHT,
        background=FIELD_BACKGROUND,
        lmargin1=6,
        lmargin2=6,
    )
    widget.tag_configure("rt_bullet", lmargin1=18, lmargin2=34, spacing1=2, spacing3=3)
    widget.tag_configure("rt_quote", foreground=TEXT_MUTED, background=DOCUMENT_BACKGROUND, lmargin1=18, lmargin2=30, spacing1=2, spacing3=3)
    widget.tag_configure("rt_banner", font=fonts["banner"], foreground=PATINA, justify="center", spacing1=12, spacing3=10)
    widget.tag_configure("rt_speaker", font=fonts["speaker"], foreground=BRASS_LIGHT, spacing1=8, spacing3=3)


def render_rich_text(widget: tk.Text, text: str) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    normalized = text.replace("\r\n", "\n")
    lines = normalized.split("\n")
    for index, line in enumerate(lines):
        _insert_rich_line(widget, line)
        if index != len(lines) - 1:
            widget.insert("end", "\n")
    widget.configure(state="disabled")
    widget.see("end")


def _insert_rich_line(widget: tk.Text, line: str) -> None:
    stripped = line.strip()
    if not stripped:
        return
    if stripped.startswith("### "):
        _insert_inline_markup(widget, stripped[4:], ("rt_h3",))
        return
    if stripped.startswith("## "):
        _insert_inline_markup(widget, stripped[3:], ("rt_h2",))
        return
    if stripped.startswith("# "):
        _insert_inline_markup(widget, stripped[2:], ("rt_h1",))
        return
    if stripped.startswith("> "):
        widget.insert("end", "▎ ", ("rt_quote",))
        _insert_inline_markup(widget, stripped[2:], ("rt_quote",))
        return
    if stripped.startswith("- ") or stripped.startswith("* "):
        widget.insert("end", "• ", ("rt_bullet",))
        _insert_inline_markup(widget, stripped[2:], ("rt_bullet",))
        return
    if _looks_like_banner(stripped):
        banner_text = stripped.strip("=~- ").strip() or stripped
        _insert_inline_markup(widget, banner_text, ("rt_banner",))
        return
    _insert_inline_markup(widget, stripped, ("rt_body",))


def _insert_inline_markup(widget: tk.Text, text: str, base_tags: tuple[str, ...]) -> None:
    cursor = 0
    for match in INLINE_MARKUP_RE.finditer(text):
        if match.start() > cursor:
            widget.insert("end", text[cursor:match.start()], base_tags)
        token = match.group(0)
        if token.startswith("**") and token.endswith("**"):
            widget.insert("end", token[2:-2], base_tags + ("rt_bold",))
        elif token.startswith("`") and token.endswith("`"):
            widget.insert("end", token[1:-1], base_tags + ("rt_code",))
        elif token.startswith("*") and token.endswith("*"):
            widget.insert("end", token[1:-1], base_tags + ("rt_italic",))
        else:
            widget.insert("end", token, base_tags)
        cursor = match.end()
    if cursor < len(text):
        widget.insert("end", text[cursor:], base_tags)


def _looks_like_banner(line: str) -> bool:
    if len(line) < 12:
        return False
    return (
        (line.startswith("=") and line.endswith("="))
        or (line.startswith("-") and line.endswith("-"))
        or (line.startswith("~") and line.endswith("~"))
    )


__all__ = ["configure_rich_text", "render_rich_text"]
