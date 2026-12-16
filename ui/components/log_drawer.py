# -*- coding: utf-8 -*-
"""Dedicated log viewer component for the Logs tab."""
from __future__ import annotations

import math
from typing import Callable

import flet as ft

from core import config, events
from core.i18n import LazyMessage, lang, retranslate_line, t_for
from ui.components.theme import (
    C_BORDER,
    C_DIM,
    C_FG,
    C_LOG,
    C_PANEL,
    C_PANEL_2,
    TAG_COLOR,
    pick_tag,
)


class LogDrawer:
    """Encapsulates the scrollable log view, clear/export actions, and latest-line callback.

    Smart tail-follow: new lines only pull the viewport down while the user is at
    (or very near) the bottom. Scrolling up pauses following and reveals a
    "jump to latest" chip; scrolling back to the bottom resumes it automatically.
    """

    # Pixels from the bottom still treated as "at the bottom" (rounding, padding).
    _BOTTOM_TOLERANCE = 24.0

    def __init__(
        self,
        font_family: str,
        reg_text: Callable[..., ft.Text],
        on_export_click: Callable,
        log_msg: Callable[..., None],
        on_latest_line: Callable[[str], None] | None = None,
    ):
        self._font_family = font_family
        self._log_msg = log_msg
        self._on_latest_line = on_latest_line
        self._log_entries: list[tuple] = []
        self._follow_tail = bool(config.get_bool("ui", "log_autoscroll", default=True))

        self.log_view = ft.ListView(
            expand=True,
            spacing=2,
            padding=ft.Padding.all(12),
            auto_scroll=self._follow_tail,
            on_scroll=self._on_log_scroll,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )

        self._jump_latest_btn = ft.TextButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=16, color=C_FG),
                    reg_text("logs.jump_latest", size=12, color=C_FG, no_wrap=True),
                ],
                spacing=4,
                tight=True,
            ),
            height=32,
            visible=False,
            on_click=self._jump_to_latest,
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=12, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=999),
            ),
        )

        btn_clear = ft.TextButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.DELETE_OUTLINE, size=15, color=C_DIM),
                    reg_text("logs.clear_btn", size=12, color=C_DIM, no_wrap=True),
                ],
                spacing=4,
                tight=True,
            ),
            height=32,
            on_click=self.clear_view,
            style=ft.ButtonStyle(
                color=C_DIM,
                padding=ft.Padding.symmetric(horizontal=10, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=6),
            ),
        )

        btn_export = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.IOS_SHARE, size=15),
                    reg_text("btn.export_log", size=12, no_wrap=True),
                ],
                spacing=5,
                tight=True,
            ),
            height=32,
            on_click=on_export_click,
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=12, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=6),
            ),
        )

        self.control = ft.Container(
            margin=ft.Margin.symmetric(horizontal=16),
            expand=True,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            reg_text(
                                "logs.title",
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color=C_FG,
                            ),
                            ft.Container(expand=True),
                            btn_clear,
                            btn_export,
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Container(
                        expand=True,
                        bgcolor=C_LOG,
                        border_radius=12,
                        border=ft.Border.all(1, C_BORDER),
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                        content=ft.Stack(
                            [
                                ft.Container(
                                    left=0,
                                    right=0,
                                    top=0,
                                    bottom=0,
                                    content=ft.SelectionArea(
                                        content=self.log_view, expand=True
                                    ),
                                ),
                                ft.Container(
                                    right=14,
                                    bottom=14,
                                    content=self._jump_latest_btn,
                                ),
                            ],
                            expand=True,
                            fit=ft.StackFit.EXPAND,
                        ),
                    ),
                ],
                spacing=10,
                expand=True,
            ),
        )

    def clear_view(self, e=None) -> None:
        self._log_entries.clear()
        self.log_view.controls.clear()
        self._follow_tail = bool(config.get_bool("ui", "log_autoscroll", default=True))
        self.log_view.auto_scroll = self._follow_tail
        self._set_jump_btn_visible(False)
        if self.log_view.page:
            self.log_view.update()

    def _set_jump_btn_visible(self, visible: bool) -> None:
        if self._jump_latest_btn.visible == visible:
            return
        self._jump_latest_btn.visible = visible
        if self._jump_latest_btn.page:
            self._jump_latest_btn.update()

    def _set_follow_tail(self, follow: bool, update: bool = True) -> None:
        self._follow_tail = follow
        self.log_view.auto_scroll = follow
        self._set_jump_btn_visible(not follow)
        if update and self.log_view.page:
            self.log_view.update()

    @classmethod
    def _is_at_bottom(cls, e) -> bool | None:
        """Best-effort at-bottom test from Flet's OnScrollEvent fields."""
        try:
            pixels = float(getattr(e, "pixels", 0.0) or 0.0)
            max_extent = float(getattr(e, "max_scroll_extent", 0.0) or 0.0)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(pixels) or not math.isfinite(max_extent):
            return None
        if max_extent <= 0:
            return True
        return (max_extent - pixels) <= cls._BOTTOM_TOLERANCE

    def _on_log_scroll(self, e) -> None:
        at_bottom = self._is_at_bottom(e)
        if at_bottom is None or at_bottom == self._follow_tail:
            return
        # User scrolled away from the tail -> stop pulling; scrolled back -> resume.
        self._set_follow_tail(at_bottom)

    def _jump_to_latest(self, e=None) -> None:
        self._set_follow_tail(True)

    def _render_entry(self, entry: tuple, lang_code: str | None = None) -> list[str]:
        lc = lang_code or lang()
        kind = entry[0]
        if kind == "msg":
            _, key, kwargs = entry
            return [t_for(lc, key, **kwargs)]
        if kind == "fmt":
            _, tpl, kwargs = entry
            resolved = {
                k: (v.render(lc) if isinstance(v, LazyMessage) else v)
                for k, v in kwargs.items()
            }
            return [tpl.format(**resolved)]
        if kind == "ev":
            _, ev = entry
            return events.render_ui(ev, lang_code=lc)
        _, raw_text, orig_lang = entry
        if orig_lang == lc:
            return [raw_text]
        return [retranslate_line(raw_text, lc)]

    def _log_text(self, ln: str) -> ft.Text:
        return ft.Text(
            ln,
            size=12.5,
            font_family="Consolas",
            font_family_fallback=[self._font_family],
            color=TAG_COLOR.get(pick_tag(ln), C_FG),
        )

    def append_entries(self, entries: list[tuple]) -> None:
        controls = self.log_view.controls
        last_line = ""
        for entry in entries:
            self._log_entries.append(entry)
            for ln in self._render_entry(entry):
                controls.append(self._log_text(ln))
                if ln.strip():
                    last_line = ln.strip()
        limit = max(200, config.get_int("ui", "ui_max_log_lines", default=2000))
        if len(controls) > limit:
            keep_entries = max(100, int(len(self._log_entries) * 0.75))
            self._log_entries = self._log_entries[-keep_entries:]
            controls[:] = [
                self._log_text(ln)
                for entry in self._log_entries
                for ln in self._render_entry(entry)
            ]
        if self.log_view.page:
            self.log_view.update()
        if not self._follow_tail:
            # User is reading history: keep their position and offer the jump chip.
            self._set_jump_btn_visible(True)
        if last_line and self._on_latest_line is not None:
            self._on_latest_line(last_line)

    def rerender_i18n(self) -> None:
        rendered = [
            ln
            for entry in self._log_entries
            for ln in self._render_entry(entry)
        ]
        self.log_view.controls = [self._log_text(ln) for ln in rendered]
        if self._on_latest_line is not None:
            non_empty = [ln.strip() for ln in rendered if ln.strip()]
            if non_empty:
                self._on_latest_line(non_empty[-1])
