# -*- coding: utf-8 -*-
"""Home view: log drawer (with launch video background), account status, actions, and QR panel."""
from __future__ import annotations

import base64
import os
import time
from typing import Callable

import flet as ft

from core import paths
from core.i18n import t
from launcher import auth as auth_mod
from ui.components.log_drawer import LogDrawer
from ui.components.theme import C_ACCENT, C_BORDER, C_DIM, C_FG, C_GAME, C_OK, C_PANEL, C_PANEL_2


class HomeView:
    """Main launch tab view."""

    def __init__(
        self,
        log_drawer: LogDrawer,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
        on_launch_click: Callable,
        on_renew_click: Callable,
        on_stop_click: Callable,
        on_collect_click: Callable,
        on_reset_click: Callable,
        on_qrlogin_click: Callable,
        on_pwdlogin_click: Callable,
        on_choose_path_click: Callable,
    ):
        self.log_drawer = log_drawer
        self._log_msg = log_msg
        self._qr_mtime = None
        self._qr_show = True
        self._qr_size = None
        self.task_buttons: list[ft.Control] = []

        # Account status card
        self._account_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_DIM
        )
        self._account_status_text = ft.Text(
            "", size=12, color=C_FG, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True
        )
        self._account_guid_text = ft.Text(
            "", size=11, color=C_DIM, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS
        )
        account_card = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            bgcolor=C_PANEL,
            border_radius=8,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.ACCOUNT_CIRCLE_OUTLINED, size=14, color=C_DIM),
                            reg_text("home.account_title", size=11.5, color=C_DIM, no_wrap=True),
                        ],
                        spacing=6,
                    ),
                    ft.Row(
                        [self._account_dot, self._account_status_text],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self._account_guid_text,
                ],
                spacing=3,
            ),
        )

        # Primary 3-state launch button
        self.btn_launch = ft.FilledButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.PLAY_ARROW, size=22),
                    ft.Text(
                        t("btn.launch"),
                        size=17,
                        weight=ft.FontWeight.BOLD,
                        no_wrap=True,
                    ),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=8,
            ),
            height=48,
            style=ft.ButtonStyle(
                bgcolor=C_ACCENT,
                color="#ffffff",
                shape=ft.RoundedRectangleBorder(radius=10),
            ),
            on_click=on_launch_click,
        )
        self.task_buttons.append(self.btn_launch)

        def small(label_key: str, cmd: Callable, icon=None, danger: bool = False):
            lbl = reg_text(
                label_key,
                size=13,
                no_wrap=True,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
            b = ft.FilledTonalButton(
                content=ft.Row(
                    (
                        [
                            ft.Icon(
                                icon,
                                size=16,
                                color="#f2888b" if danger else None,
                            )
                        ]
                        if icon
                        else []
                    )
                    + [lbl],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=5,
                    tight=True,
                ),
                height=36,
                expand=True,
                style=ft.ButtonStyle(
                    bgcolor="#3a1d1f" if danger else C_PANEL_2,
                    color="#f2888b" if danger else C_FG,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=0),
                    shape=ft.RoundedRectangleBorder(radius=8),
                ),
                on_click=cmd,
            )
            self.task_buttons.append(b)
            return b

        self.btn_stop = small("btn.stop", on_stop_click, ft.Icons.STOP, danger=True)

        self.btn_choose_path = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=16),
                    reg_text("btn.choose_path", size=13, no_wrap=True),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=5,
            ),
            height=36,
            style=ft.ButtonStyle(
                bgcolor="#12233f",
                color="#8ab4ff",
                padding=ft.Padding.symmetric(horizontal=12, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_choose_path_click,
        )
        self.task_buttons.append(self.btn_choose_path)

        self.path_text = ft.Text(
            "",
            size=11,
            color=C_DIM,
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self._path_box = ft.Container(
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            bgcolor=C_PANEL,
            border_radius=8,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Row(
                [ft.Icon(ft.Icons.FOLDER, size=14, color=C_DIM), self.path_text],
                spacing=6,
            ),
        )

        # QR panel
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
            left=0,
            right=0,
            top=0,
            bottom=0,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.QR_CODE_2, size=64, color="#2a2e38"),
                    reg_text(
                        "panel.qr_placeholder",
                        size=12,
                        color=C_DIM,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
            ),
        )
        self.qr_card = ft.Container(
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            padding=8,
            expand=True,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            reg_text("panel.qr_title", size=12, color=C_DIM, no_wrap=True),
                            ft.Container(expand=True),
                            reg_text("panel.show", size=11, color=C_DIM, no_wrap=True),
                            ft.Switch(
                                value=True,
                                scale=0.7,
                                on_change=self._toggle_qr_visible,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.GestureDetector(
                        on_tap=self._on_qr_click,
                        content=ft.Stack(
                            [self.qr_placeholder, self.qr_image],
                            alignment=ft.Alignment.CENTER,
                        ),
                        expand=True,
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

        right = ft.Container(
            width=368,
            padding=ft.Padding.only(left=6),
            content=ft.Column(
                [
                    account_card,
                    self.btn_launch,
                    ft.Row(
                        [
                            small("btn.renew", on_renew_click, ft.Icons.AUTORENEW),
                            self.btn_stop,
                        ],
                        spacing=8,
                    ),
                    ft.Row(
                        [
                            small(
                                "btn.collect_offline",
                                on_collect_click,
                                ft.Icons.SIM_CARD_DOWNLOAD,
                            ),
                            small(
                                "btn.clear_offline",
                                on_reset_click,
                                ft.Icons.DELETE_SWEEP,
                            ),
                        ],
                        spacing=8,
                    ),
                    ft.Row(
                        [
                            small("btn.qr_login", on_qrlogin_click, ft.Icons.QR_CODE),
                            small("btn.pwd_login", on_pwdlogin_click, ft.Icons.PERSON),
                        ],
                        spacing=8,
                    ),
                    self.btn_choose_path,
                    self._path_box,
                    self.qr_card,
                ],
                spacing=7,
                expand=True,
            ),
        )

        self.control = ft.Container(
            margin=ft.Margin.symmetric(horizontal=16),
            expand=True,
            content=ft.Row(
                [self.log_drawer.control, right],
                spacing=6,
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
        )
        self.refresh_account(do_update=False)

    def refresh_account(self, do_update: bool = True) -> None:
        summary = auth_mod.get_saved_account_summary()
        if summary and summary.get("has_refresh"):
            nick = summary.get("nickname") or summary.get("member_no") or "STOVE"
            guid = summary.get("guid") or "—"
            self._account_dot.bgcolor = C_OK
            self._account_status_text.value = t("home.account_logged_in", nickname=nick)
            self._account_guid_text.value = t("home.account_guid", guid=guid)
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
        self.path_text.value = text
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
                ft.Icon(ft.Icons.PLAY_ARROW, size=22, color="#ffffff"),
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
        self.update_launch_btn(in_game=in_game, busy=busy, do_update=False)

    def apply_qr_size(self, page_w: float, page_h: float) -> None:
        try:
            size = int(max(140, min(page_h - 560, 460)))
        except (TypeError, ValueError):
            size = 190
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
        if self._qr_show and p.exists():
            try:
                img = p.read_bytes()
            except OSError as e:
                self._log_msg("gui.log.qr_read_err", err=e)
        if img is not None:
            self.qr_image.src = img
            self.qr_image.visible = True
            self.qr_placeholder.visible = False
        else:
            self.qr_image.visible = False
            self.qr_placeholder.visible = True
        if self.qr_image.page:
            self.qr_image.update()
            self.qr_placeholder.update()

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
