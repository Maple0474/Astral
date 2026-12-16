# -*- coding: utf-8 -*-
"""Home view: full-bleed Hero video canvas, floating status pills, QR overlay, and bottom launch dock."""
from __future__ import annotations

import asyncio
import base64
import inspect
import os
import time
from typing import Callable
from urllib.parse import quote

import flet as ft
import flet_video

import modloader
from core import config, paths
from core.i18n import t
from launcher import auth as auth_mod
from ui.components.theme import (
    C_ACCENT,
    C_ACCENT_SOFT,
    C_BORDER,
    C_DIM,
    C_FG,
    C_GAME,
    C_GLASS,
    C_OK,
    C_PANEL_2,
)


class HomeView:
    """Full-bleed modern Hero launcher home tab view."""

    def __init__(
        self,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
        on_launch_click: Callable,
        on_renew_click: Callable,
        on_stop_click: Callable,
        on_collect_click: Callable,
        on_reset_click: Callable,
        on_qrlogin_click: Callable,
        on_googlelogin_click: Callable,
        on_pwdlogin_click: Callable,
        on_choose_path_click: Callable,
    ):
        self._log_msg = log_msg
        self._qr_mtime = None
        self._qr_show = True
        self._qr_size = None
        self._video = None
        self._video_paths: list[str] = []
        self._video_token = 0
        self._launch_video_index = -1
        self._video_playing = False
        self.task_buttons: list[ft.Control] = []

        # --- Top floating overlay pills ---
        self._account_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_DIM
        )
        self._account_status_text = ft.Text(
            "", size=12, color=C_FG, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS
        )
        self._account_guid_text = ft.Text(
            "", size=11, color=C_DIM, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS
        )
        account_pill = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=7),
            bgcolor=C_GLASS,
            border_radius=999,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.ACCOUNT_CIRCLE_OUTLINED, size=16, color=C_DIM),
                    self._account_dot,
                    self._account_status_text,
                    self._account_guid_text,
                ],
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        self.path_text = ft.Text(
            "",
            size=11.5,
            color=C_DIM,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        path_pill = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=7),
            bgcolor=C_GLASS,
            border_radius=999,
            border=ft.Border.all(1, C_BORDER),
            on_click=on_choose_path_click,
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=15, color=C_DIM),
                    self.path_text,
                ],
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        self._video_btn_icon = ft.Icon(ft.Icons.PLAY_CIRCLE_OUTLINE, size=15, color=C_FG)
        self._video_btn_text = reg_text("home.preview_video", size=12, color=C_FG, no_wrap=True)
        btn_preview_video = ft.TextButton(
            content=ft.Row(
                [
                    self._video_btn_icon,
                    self._video_btn_text,
                ],
                spacing=5,
                tight=True,
            ),
            height=32,
            on_click=self._on_preview_video_click,
            style=ft.ButtonStyle(
                bgcolor=C_GLASS,
                padding=ft.Padding.symmetric(horizontal=12, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=999),
            ),
        )

        # --- Layer 0: Hero Backdrop ---
        icon_path = paths.assets_dir() / "icon.png"
        hero_children: list[ft.Control] = []
        if icon_path.is_file():
            hero_children.append(
                ft.Container(
                    width=96,
                    height=96,
                    border_radius=24,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    border=ft.Border.all(1, C_BORDER),
                    content=ft.Image(src="/icon.png", fit=ft.BoxFit.COVER),
                )
            )
        else:
            hero_children.append(
                ft.Container(
                    width=92,
                    height=92,
                    border_radius=24,
                    bgcolor=C_ACCENT_SOFT,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(ft.Icons.AUTO_AWESOME, size=44, color=C_ACCENT),
                )
            )
        hero_children.extend(
            [
                reg_text(
                    "home.hero_title",
                    size=34,
                    weight=ft.FontWeight.BOLD,
                    color=C_FG,
                    text_align=ft.TextAlign.CENTER,
                ),
                reg_text(
                    "home.hero_tagline",
                    size=13.5,
                    color=C_DIM,
                    text_align=ft.TextAlign.CENTER,
                ),
            ]
        )

        hero_backdrop = ft.Container(
            expand=True,
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.only(bottom=56),
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=["#0e172c", "#090d16", "#111c32"],
            ),
            content=ft.Column(
                hero_children,
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
        )

        # --- Layer 1: Full-Bleed Video Host (rebuilt per play with BoxFit.COVER) ---
        self._video_host = ft.Stack(
            [],
            expand=True,
            fit=ft.StackFit.EXPAND,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )

        # --- Layer 2: Bottom Gradient Scrim for sharp contrast over video ---
        bottom_scrim = ft.Container(
            left=0,
            right=0,
            bottom=0,
            height=150,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_CENTER,
                end=ft.Alignment.BOTTOM_CENTER,
                colors=["#00070a10", "#e6070a10"],
            ),
        )

        # --- Layer 4: Floating QR Overlay Card (visible only while qr.png exists) ---
        self.qr_image = ft.Image(
            src=base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ"
                "AAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
            ),
            fit=ft.BoxFit.CONTAIN,
            visible=False,
            gapless_playback=True,
        )
        self.qr_placeholder = ft.Container(
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(ft.Icons.QR_CODE_2, size=56, color="#2a2e38"),
        )
        self.qr_card = ft.Container(
            right=18,
            bottom=96,
            width=216,
            bgcolor=C_GLASS,
            border_radius=14,
            border=ft.Border.all(1, C_BORDER),
            padding=10,
            visible=False,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            reg_text("panel.qr_title", size=12, color=C_FG, no_wrap=True),
                            ft.Container(expand=True),
                            reg_text("panel.show", size=11, color=C_DIM, no_wrap=True),
                            ft.Switch(
                                value=True,
                                scale=0.68,
                                on_change=self._toggle_qr_visible,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.GestureDetector(
                        on_tap=self._on_qr_click,
                        content=ft.Container(
                            height=168,
                            alignment=ft.Alignment.CENTER,
                            bgcolor="#ffffff",
                            border_radius=8,
                            padding=6,
                            content=ft.Stack(
                                [self.qr_placeholder, self.qr_image],
                                alignment=ft.Alignment.CENTER,
                            ),
                        ),
                    ),
                    reg_text(
                        "panel.qr_click_hint",
                        size=11,
                        color=C_DIM,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        # --- Layer 5: Floating Bottom Launch Dock ---
        self.btn_launch = ft.FilledButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, size=24),
                    ft.Text(
                        t("btn.launch"),
                        size=17,
                        weight=ft.FontWeight.BOLD,
                        no_wrap=True,
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=6,
            ),
            width=210,
            height=48,
            style=ft.ButtonStyle(
                bgcolor=C_ACCENT,
                color="#ffffff",
                shape=ft.RoundedRectangleBorder(radius=12),
            ),
            on_click=on_launch_click,
        )
        self.task_buttons.append(self.btn_launch)
        self._launch_mode_badge = ft.Text(
            "", size=11, color=C_DIM, text_align=ft.TextAlign.CENTER, no_wrap=True
        )

        def pill_btn(label_key: str, cmd: Callable, icon=None, danger: bool = False):
            lbl = reg_text(
                label_key,
                size=12.5,
                no_wrap=True,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
            bg = "#3a1d1f" if danger else C_PANEL_2
            fg = "#f2888b" if danger else C_FG
            b = ft.FilledTonalButton(
                content=ft.Row(
                    ([ft.Icon(icon, size=15, color=fg)] if icon else []) + [lbl],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=5,
                    tight=True,
                ),
                height=36,
                style=ft.ButtonStyle(
                    bgcolor=bg,
                    color=fg,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=0),
                    shape=ft.RoundedRectangleBorder(radius=9),
                ),
                on_click=cmd,
            )
            self.task_buttons.append(b)
            return b

        self.btn_stop = pill_btn("btn.stop", on_stop_click, ft.Icons.STOP, danger=True)

        self._more_menu = ft.PopupMenuButton(
            content=ft.Container(
                height=36,
                padding=ft.Padding.symmetric(horizontal=12),
                bgcolor=C_PANEL_2,
                border_radius=9,
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.MORE_HORIZ, size=16, color=C_FG),
                        reg_text("home.more_actions", size=12.5, color=C_FG, no_wrap=True),
                    ],
                    spacing=5,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ),
            items=[
                ft.PopupMenuItem(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.SIM_CARD_DOWNLOAD, size=16, color=C_FG),
                            reg_text("btn.collect_offline", size=13, color=C_FG),
                        ],
                        spacing=8,
                        tight=True,
                    ),
                    on_click=on_collect_click,
                ),
                ft.PopupMenuItem(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.FOLDER_OPEN, size=16, color=C_FG),
                            reg_text("btn.choose_path", size=13, color=C_FG),
                        ],
                        spacing=8,
                        tight=True,
                    ),
                    on_click=on_choose_path_click,
                ),
                ft.PopupMenuItem(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.DELETE_SWEEP, size=16, color="#f2888b"),
                            reg_text("btn.clear_offline", size=13, color="#f2888b"),
                        ],
                        spacing=8,
                        tight=True,
                    ),
                    on_click=on_reset_click,
                ),
            ],
        )
        self.task_buttons.append(self._more_menu)

        floating_dock = ft.Container(
            left=16,
            right=16,
            bottom=14,
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            bgcolor=C_GLASS,
            border_radius=14,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Row(
                [
                    ft.Row(
                        [
                            pill_btn("btn.qr_login", on_qrlogin_click, ft.Icons.QR_CODE),
                            pill_btn("btn.google_login", on_googlelogin_click, ft.Icons.LOGIN),
                            pill_btn("btn.pwd_login", on_pwdlogin_click, ft.Icons.PERSON),
                            pill_btn("btn.renew", on_renew_click, ft.Icons.AUTORENEW),
                            self.btn_stop,
                            self._more_menu,
                        ],
                        spacing=8,
                        wrap=True,
                        expand=True,
                    ),
                    ft.Column(
                        [self.btn_launch, self._launch_mode_badge],
                        spacing=3,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ],
                spacing=14,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        self._hero_stack = ft.Stack(
            [
                hero_backdrop,
                self._video_host,
                bottom_scrim,
                ft.Container(
                    left=16,
                    right=16,
                    top=14,
                    content=ft.Row(
                        [
                            account_pill,
                            path_pill,
                            ft.Container(expand=True),
                            btn_preview_video,
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ),
                self.qr_card,
                floating_dock,
            ],
            expand=True,
            fit=ft.StackFit.EXPAND,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )

        self.control = ft.Container(
            margin=ft.Margin.symmetric(horizontal=16),
            expand=True,
            bgcolor="#090c12",
            border_radius=16,
            border=ft.Border.all(1, C_BORDER),
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=self._hero_stack,
        )
        self.refresh_account(do_update=False)
        self.refresh_launch_badge(do_update=False)

    def refresh_launch_badge(self, do_update: bool = True) -> None:
        master_on = modloader.get_master_enabled()
        ucldr_on = modloader.get_use_ucldr()
        enabled_count = 0
        if master_on:
            enabled_count = sum(1 for m in modloader.list_mods() if modloader.get_mod_enabled(m))
        mode_str = t("home.mode_ucldr" if ucldr_on else "home.mode_safecut")
        self._launch_mode_badge.value = t("home.mode_badge", mode=mode_str, mods=enabled_count)
        if do_update and self._launch_mode_badge.page:
            self._launch_mode_badge.update()

    def refresh_account(self, do_update: bool = True) -> None:
        summary = auth_mod.get_saved_account_summary()
        if summary and summary.get("has_refresh"):
            nick = summary.get("nickname") or summary.get("member_no") or "STOVE"
            guid = summary.get("guid") or "—"
            self._account_dot.bgcolor = C_OK
            self._account_status_text.value = t("home.account_logged_in", nickname=nick)
            self._account_guid_text.value = f"({guid})"
            self._account_guid_text.visible = True
        else:
            self._account_dot.bgcolor = C_DIM
            self._account_status_text.value = t("home.account_not_logged_in")
            self._account_guid_text.value = ""
            self._account_guid_text.visible = False
        if do_update and self._account_status_text.page:
            self._account_dot.update()
            self._account_status_text.update()
            self._account_guid_text.update()

    def refresh_path_display(self, text: str, ok: bool, do_update: bool = True) -> None:
        concise = " · ".join(ln.strip() for ln in str(text).splitlines() if ln.strip())
        self.path_text.value = concise
        self.path_text.color = C_FG if ok else C_DIM
        if do_update and self.path_text.page:
            self.path_text.update()

    def set_busy(self, running: bool, in_game: bool) -> None:
        for b in self.task_buttons:
            b.disabled = running
        self.btn_stop.disabled = False
        self.btn_launch.disabled = running or in_game
        for b in self.task_buttons + [self.btn_launch]:
            if b.page:
                b.update()
        if self.btn_stop.page:
            self.btn_stop.update()

    def update_launch_btn(self, in_game: bool, busy: bool, do_update: bool = True) -> None:
        if in_game:
            self.btn_launch.style.bgcolor = C_GAME
            self.btn_launch.content.controls = [
                ft.Icon(ft.Icons.SMART_TOY, size=20, color=C_DIM),
                ft.Text(
                    t("btn.game_running"),
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=C_DIM,
                    no_wrap=True,
                ),
            ]
            self.btn_launch.disabled = True
        else:
            self.btn_launch.style.bgcolor = C_ACCENT
            self.btn_launch.content.controls = [
                ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, size=24, color="#ffffff"),
                ft.Text(
                    t("btn.launch"),
                    size=17,
                    weight=ft.FontWeight.BOLD,
                    color="#ffffff",
                    no_wrap=True,
                ),
            ]
            self.btn_launch.disabled = busy
        if do_update and self.btn_launch.page:
            self.btn_launch.update()

    def refresh_i18n(self, in_game: bool, busy: bool) -> None:
        self.refresh_account(do_update=False)
        self.refresh_launch_badge(do_update=False)
        self.update_launch_btn(in_game=in_game, busy=busy, do_update=False)
        self._set_video_btn_state(self._video_playing)

    def apply_qr_size(self, page_w: float, page_h: float) -> None:
        try:
            size = int(max(130, min(page_h - 460, 200)))
        except (TypeError, ValueError):
            size = 160
        if self._qr_size == size:
            return
        self._qr_size = size
        self.qr_image.width = size
        self.qr_image.height = size
        if self.qr_image.page:
            self.qr_image.update()

    def _toggle_qr_visible(self, e) -> None:
        self._qr_show = bool(e.control.value)
        self.refresh_qr()

    def watch_qr(self) -> None:
        p = paths.qr_file()
        try:
            mtime = p.stat().st_mtime
        except OSError:
            mtime = None
        if mtime != self._qr_mtime:
            self._qr_mtime = mtime
            self.refresh_qr()

    def refresh_qr(self) -> None:
        p = paths.qr_file()
        img = None
        has_qr = p.exists()
        if self._qr_show and has_qr:
            try:
                img = p.read_bytes()
            except OSError as e:
                self._log_msg("gui.log.qr_read_err", err=e)
        self.qr_card.visible = has_qr
        if img is not None:
            self.qr_image.src = img
            self.qr_image.visible = True
            self.qr_placeholder.visible = False
        else:
            self.qr_image.visible = False
            self.qr_placeholder.visible = True
        if self.qr_card.page:
            self.qr_card.update()

    def _on_qr_click(self, e=None) -> None:
        p = paths.qr_file()
        if p.exists():
            self._log_msg("gui.log.qr_open_local", path=p)
            os.startfile(str(p))
        else:
            self._log_msg("gui.log.qr_none_local")

    def write_qr(self, qr: dict) -> None:
        img = base64.b64decode(qr["image"])
        p = paths.qr_file()
        p.write_bytes(img)
        self._log_msg("gui.log.qr_generated", path=p, size=len(img))

    def unlink_qr(self) -> bool:
        p = paths.qr_file()
        last = None
        for _attempt in range(3):
            try:
                p.unlink()
                return True
            except FileNotFoundError:
                return True
            except OSError as e:
                last = e
                time.sleep(0.2)
        self._log_msg("gui.log.qr_unlink_err", path=p, err=last)
        return False

    def _discover_videos(self) -> list[str]:
        files = paths.discover_launch_videos()
        if not files:
            self._log_msg("gui.log.video_missing")
            raise RuntimeError(t("gui.log.no_video_assets"))
        # Discovered fresh on every play so newly added launch*.mp4/webm/... files
        # (e.g. launch3.mp4, launch_intro.webm) are picked up without code changes.
        return ["/videos/" + quote(p.name) for p in files]

    def _set_video_btn_state(self, playing: bool) -> None:
        self._video_playing = playing
        self._video_btn_icon.name = (
            ft.Icons.STOP_CIRCLE_OUTLINED if playing else ft.Icons.PLAY_CIRCLE_OUTLINE
        )
        self._video_btn_text.value = t("home.stop_video" if playing else "home.preview_video")
        if self._video_btn_text.page:
            self._video_btn_icon.update()
            self._video_btn_text.update()

    async def _video_call(self, name: str, *args):
        if self._video is None:
            return None
        result = getattr(self._video, name)(*args)
        if inspect.iscoroutine(result):
            return await result
        return result

    async def stop_launch_video(self) -> None:
        self._video_token += 1
        vid = self._video
        self._video = None
        if vid is not None:
            try:
                res = vid.pause()
                if inspect.iscoroutine(res):
                    await res
            except Exception:
                pass
        if self._video_host.controls:
            self._video_host.controls.clear()
            if self._video_host.page:
                self._video_host.update()
        self._set_video_btn_state(False)

    async def _on_preview_video_click(self, e=None) -> None:
        if self._video_playing:
            await self.stop_launch_video()
        else:
            await self.play_launch_video()

    async def play_launch_video(self) -> None:
        try:
            self._video_paths = self._discover_videos()
        except Exception as e:
            self._log_msg("gui.log.video_unavailable", err=e)
            return

        await self.stop_launch_video()
        token = self._video_token
        try:
            idx = (self._launch_video_index + 1) % len(self._video_paths)
            self._launch_video_index = idx
            vol = config.get_launch_video_volume()
            video = flet_video.Video(
                playlist=[flet_video.VideoMedia(resource=self._video_paths[idx])],
                playlist_mode=flet_video.PlaylistMode.NONE,
                autoplay=True,
                volume=float(vol),
                muted=(vol <= 0),
                controls=None,
                fit=ft.BoxFit.COVER,
                fill_color=ft.Colors.TRANSPARENT,
                expand=True,
            )
            self._video = video
            self._video_host.controls = [video]
            self._video_host.update()
            self._set_video_btn_state(True)

            duration_s = 8.0
            for _tick in range(50):
                if token != self._video_token:
                    return
                try:
                    d = await self._video_call("get_duration")
                    secs = int(getattr(d, "in_seconds", 0) or 0)
                except Exception:
                    secs = 0
                if secs > 0:
                    duration_s = float(secs)
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(min(duration_s + 0.6, 15.0))
            if token == self._video_token:
                await self.stop_launch_video()
        except Exception as e:
            self._log_msg("gui.log.video_play_err", err=e)
            await self.stop_launch_video()

    def apply_video_volume(self, volume: int) -> None:
        vol = config.clamp_launch_video_volume(volume)
        vid = self._video
        if vid is None:
            return
        vid.volume = float(vol)
        vid.muted = vol <= 0
        if getattr(vid, "page", None):
            vid.update()
