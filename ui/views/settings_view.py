# -*- coding: utf-8 -*-
"""Settings view: game path, language, tray preferences, and exe maintenance."""
from __future__ import annotations

from typing import Callable

import flet as ft

import modloader
from core import config, i18n
from core.i18n import t
from launcher import game
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_PANEL, C_PANEL_2


class SettingsView:
    """Application settings tab view."""

    def __init__(
        self,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
        on_choose_path: Callable,
        on_collect_offline: Callable,
        on_clear_offline: Callable,
        on_switch_language: Callable,
        on_toggle_tray: Callable,
        on_toggle_tray_confirm: Callable,
        on_toggle_launch_video: Callable,
        on_change_launch_video_volume: Callable[[int, bool], None],
        on_exe_restored: Callable[[], None] | None = None,
    ):
        self._log_msg = log_msg
        self._on_change_launch_video_volume = on_change_launch_video_volume
        self._on_exe_restored = on_exe_restored
        self._busy_controls: list[ft.Control] = []

        self.path_value_text = ft.Text(
            "", size=12, color=C_DIM, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS
        )
        btn_choose = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=16),
                    reg_text("btn.choose_path", size=13, no_wrap=True),
                ],
                spacing=6,
                tight=True,
            ),
            height=36,
            style=ft.ButtonStyle(
                bgcolor="#12233f",
                color="#8ab4ff",
                padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_choose_path,
        )
        btn_collect = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.SIM_CARD_DOWNLOAD, size=16),
                    reg_text("btn.collect_offline", size=13, no_wrap=True),
                ],
                spacing=6,
                tight=True,
            ),
            height=36,
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_collect_offline,
        )
        btn_clear = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.DELETE_SWEEP, size=16),
                    reg_text("btn.clear_offline", size=13, no_wrap=True),
                ],
                spacing=6,
                tight=True,
            ),
            height=36,
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_clear_offline,
        )
        self._busy_controls.extend([btn_choose, btn_collect, btn_clear])

        game_card = self._section_card(
            reg_text(
                "settings.section_game",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=C_FG,
            ),
            [
                self.path_value_text,
                ft.Row([btn_choose, btn_collect, btn_clear], spacing=10, wrap=True),
            ],
        )

        self._lang_label = ft.Text(self._language_display(), size=13, color=C_FG)
        self._lang_btn_lbl = ft.Text(
            "中文" if i18n.is_en() else "English", size=13, no_wrap=True
        )
        btn_lang = ft.FilledTonalButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.TRANSLATE, size=16), self._lang_btn_lbl],
                spacing=6,
                tight=True,
            ),
            height=36,
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=on_switch_language,
        )
        appearance_card = self._section_card(
            reg_text(
                "settings.section_appearance",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=C_FG,
            ),
            [
                ft.Row(
                    [self._lang_label, ft.Container(expand=True), btn_lang],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            ],
        )

        init_vol = config.get_launch_video_volume()
        self.launch_video_switch = ft.Switch(
            value=config.get_launch_video_enabled(),
            scale=0.85,
            on_change=on_toggle_launch_video,
        )
        self._video_volume_icon = ft.Icon(
            self._volume_icon_name(init_vol), size=18, color=C_DIM
        )
        self._video_volume_text = ft.Text(
            f"{init_vol}%",
            size=12.5,
            color=C_FG,
            width=42,
            text_align=ft.TextAlign.RIGHT,
        )
        self.launch_video_volume_slider = ft.Slider(
            min=0,
            max=100,
            divisions=100,
            value=init_vol,
            label="{value}%",
            width=200,
            on_change=self._on_volume_sliding,
            on_change_end=self._on_volume_commit,
        )
        video_card = self._section_card(
            reg_text(
                "settings.section_launch_video",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=C_FG,
            ),
            [
                ft.Row(
                    [
                        reg_text(
                            "settings.launch_video_enable_label",
                            size=13,
                            color=C_FG,
                        ),
                        ft.Container(expand=True),
                        self.launch_video_switch,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    [
                        reg_text(
                            "settings.launch_video_volume_label",
                            size=13,
                            color=C_FG,
                        ),
                        self._video_volume_icon,
                        self.launch_video_volume_slider,
                        self._video_volume_text,
                        ft.Container(expand=True),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                reg_text("settings.launch_video_hint", size=11.5, color=C_DIM),
            ],
        )

        self.tray_enable_switch = ft.Switch(
            value=config.get_bool("ui", "tray_enabled", default=False),
            scale=0.85,
            on_change=on_toggle_tray,
        )
        self.tray_confirm_switch = ft.Switch(
            value=config.get_bool("ui", "tray_confirm_on_hide", default=True),
            scale=0.85,
            on_change=on_toggle_tray_confirm,
        )
        tray_card = self._section_card(
            reg_text(
                "settings.section_tray",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=C_FG,
            ),
            [
                ft.Row(
                    [
                        reg_text("settings.tray_enable_label", size=13, color=C_FG),
                        ft.Container(expand=True),
                        self.tray_enable_switch,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    [
                        reg_text("settings.tray_confirm_label", size=13, color=C_FG),
                        ft.Container(expand=True),
                        self.tray_confirm_switch,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
        )

        btn_restore_exe = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.RESTORE, size=16),
                    reg_text("settings.restore_exe_btn", size=13, no_wrap=True),
                ],
                spacing=6,
                tight=True,
            ),
            height=36,
            disabled=not modloader.is_available(),
            style=ft.ButtonStyle(
                bgcolor=C_PANEL_2,
                color=C_FG,
                padding=ft.Padding.symmetric(horizontal=14, vertical=0),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=self._on_restore_exe,
        )
        maintenance_card = self._section_card(
            reg_text(
                "settings.section_maintenance",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=C_FG,
            ),
            [
                reg_text("settings.restore_exe_hint", size=12, color=C_DIM),
                ft.Row([btn_restore_exe]),
            ],
        )

        self.control = ft.Container(
            margin=ft.Margin.symmetric(horizontal=16),
            expand=True,
            content=ft.Column(
                [
                    reg_text(
                        "settings.title",
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=C_FG,
                    ),
                    game_card,
                    appearance_card,
                    video_card,
                    tray_card,
                    maintenance_card,
                ],
                spacing=12,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                scroll=ft.ScrollMode.AUTO,
            ),
        )

    @staticmethod
    def _section_card(title_ctrl: ft.Control, body: list[ft.Control]) -> ft.Container:
        return ft.Container(
            padding=ft.Padding.all(14),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column([title_ctrl, *body], spacing=10),
        )

    @staticmethod
    def _language_display() -> str:
        lang_name = "English" if i18n.is_en() else "简体中文"
        return t("settings.language_label", lang=lang_name)

    def refresh_path_display(self, text: str, ok: bool, do_update: bool = True) -> None:
        self.path_value_text.value = text
        self.path_value_text.color = C_FG if ok else C_DIM
        if do_update and self.path_value_text.page:
            self.path_value_text.update()

    def set_busy(self, running: bool) -> None:
        for ctrl in self._busy_controls:
            ctrl.disabled = running
            if ctrl.page:
                ctrl.update()

    def refresh_i18n(self) -> None:
        self._lang_label.value = self._language_display()
        self._lang_btn_lbl.value = "中文" if i18n.is_en() else "English"

    @staticmethod
    def _volume_icon_name(vol: int):
        if vol <= 0:
            return ft.Icons.VOLUME_OFF
        if vol <= 50:
            return ft.Icons.VOLUME_DOWN
        return ft.Icons.VOLUME_UP

    def _update_volume_display(self, vol: int) -> None:
        self._video_volume_icon.name = self._volume_icon_name(vol)
        self._video_volume_text.value = f"{vol}%"
        if self._video_volume_icon.page:
            self._video_volume_icon.update()
        if self._video_volume_text.page:
            self._video_volume_text.update()

    def _on_volume_sliding(self, e) -> None:
        vol = config.clamp_launch_video_volume(e.control.value)
        self._update_volume_display(vol)
        self._on_change_launch_video_volume(vol, False)

    def _on_volume_commit(self, e) -> None:
        vol = config.clamp_launch_video_volume(e.control.value)
        self._update_volume_display(vol)
        self._on_change_launch_video_volume(vol, True)

    def _on_restore_exe(self, e=None) -> None:
        if not modloader.is_available():
            self._log_msg("settings.restore_exe_unavailable")
            return
        try:
            ok = modloader.restore_vanilla(
                game.get_install_root(),
                game.get_game_exe_path(),
            )
            if ok:
                self._log_msg("settings.restore_exe_ok")
                if self._on_exe_restored is not None:
                    self._on_exe_restored()
            else:
                self._log_msg("settings.restore_exe_no_backup")
        except Exception as exc:
            self._log_msg("settings.restore_exe_err", err=exc)
