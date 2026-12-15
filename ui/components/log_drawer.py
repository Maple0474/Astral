# -*- coding: utf-8 -*-
"""Log panel component with optional background launch animation video."""
from __future__ import annotations

import asyncio
import inspect
from typing import Callable

import flet as ft
import flet_video

from core import config, events, paths
from core.i18n import LazyMessage, t, t_for, lang, retranslate_line
from ui.components.theme import (
    C_BORDER,
    C_DIM,
    C_FG,
    C_LOG,
    C_PANEL_2,
    TAG_COLOR,
    pick_tag,
)


class LogDrawer:
    """Encapsulates the scrollable log view, show toggle, export button, and video layer."""

    def __init__(
        self,
        font_family: str,
        reg_text: Callable[..., ft.Text],
        on_export_click: Callable,
        log_msg: Callable[..., None],
    ):
        self._font_family = font_family
        self._log_msg = log_msg
        self._log_entries: list[tuple] = []
        self._video = None
        self._video_paths: list[str] = []
        self._video_token = 0
        self._launch_video_index = -1

        self.log_view = ft.ListView(
            expand=True,
            spacing=1,
            padding=ft.Padding.all(10),
            auto_scroll=bool(config.get_bool("ui", "log_autoscroll", default=True)),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        self.log_text_layer = ft.SelectionArea(content=self.log_view, expand=True)
        self.log_stack = ft.Stack(
            [self.log_text_layer],
            expand=True,
            fit=ft.StackFit.EXPAND,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        btn_export_lbl = reg_text("btn.export_log", size=12, color=C_DIM, no_wrap=True)
        btn_export = ft.TextButton(
            content=btn_export_lbl,
            height=30,
            on_click=on_export_click,
            style=ft.ButtonStyle(
                color=C_DIM,
                padding=ft.Padding.symmetric(horizontal=10, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=6),
            ),
        )
        self.control = ft.Container(
            expand=True,
            bgcolor=C_LOG,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        bgcolor=C_PANEL_2,
                        border_radius=ft.BorderRadius.all(10),
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.TERMINAL, size=16, color=C_DIM),
                                reg_text(
                                    "panel.log_title", size=12, color=C_DIM, no_wrap=True
                                ),
                                ft.Container(expand=True),
                                reg_text(
                                    "panel.show", size=11, color=C_DIM, no_wrap=True
                                ),
                                ft.Switch(
                                    value=True,
                                    scale=0.7,
                                    on_change=self._toggle_visible,
                                ),
                                btn_export,
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    ),
                    self.log_stack,
                ],
                spacing=0,
                expand=True,
            ),
        )

    def _toggle_visible(self, e=None) -> None:
        self.log_view.opacity = 1.0 if e.control.value else 0.0
        self.log_view.update()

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
        for entry in entries:
            self._log_entries.append(entry)
            for ln in self._render_entry(entry):
                controls.append(self._log_text(ln))
        limit = max(200, config.get_int("ui", "ui_max_log_lines", default=2000))
        if len(controls) > limit:
            keep_entries = max(100, int(len(self._log_entries) * 0.75))
            self._log_entries = self._log_entries[-keep_entries:]
            controls[:] = [
                self._log_text(ln)
                for entry in self._log_entries
                for ln in self._render_entry(entry)
            ]
        self.log_view.update()

    def rerender_i18n(self) -> None:
        self.log_view.controls = [
            self._log_text(ln)
            for entry in self._log_entries
            for ln in self._render_entry(entry)
        ]

    def _ensure_launch_video(self) -> None:
        if self._video is not None:
            return
        self._video_paths = []
        vdir = paths.videos_dir()
        for name in ("launch1.mp4", "launch2.mp4"):
            p = vdir / name
            if p.exists():
                self._video_paths.append("/videos/" + name)
        if not self._video_paths:
            self._log_msg("gui.log.video_missing")
            raise RuntimeError(t("gui.log.no_video_assets"))
        self._video = flet_video.Video(
            playlist=[flet_video.VideoMedia(resource=self._video_paths[0])],
            playlist_mode=flet_video.PlaylistMode.NONE,
            autoplay=False,
            muted=False,
            controls=None,
            fit=ft.BoxFit.CONTAIN,
            fill_color=ft.Colors.BLACK,
            visible=False,
            expand=True,
        )
        self.log_stack.controls.insert(0, self._video)
        self.log_stack.update()

    async def _video_call(self, name: str, *args):
        result = getattr(self._video, name)(*args)
        if inspect.iscoroutine(result):
            return await result
        return result

    async def play_launch_video(self) -> None:
        try:
            self._ensure_launch_video()
        except Exception as e:
            self._log_msg("gui.log.video_unavailable", err=e)
            return
        self._video_token += 1
        token = self._video_token
        try:
            idx = (self._launch_video_index + 1) % len(self._video_paths)
            self._launch_video_index = idx
            self._video.playlist = [
                flet_video.VideoMedia(resource=self._video_paths[idx])
            ]
            self._video.visible = True
            self._video.update()
            duration_s = 8.0
            for _tick in range(50):
                try:
                    d = await self._video_call("get_duration")
                    secs = int(getattr(d, "in_seconds", 0) or 0)
                except Exception:
                    secs = 0
                if secs > 0:
                    duration_s = float(secs)
                    break
                await asyncio.sleep(0.1)
            await self._video_call("play")
            await asyncio.sleep(min(duration_s + 0.6, 15.0))
            if token == self._video_token:
                await self._video_call("pause")
                self._video.visible = False
                self._video.update()
        except Exception as e:
            self._log_msg("gui.log.video_play_err", err=e)
