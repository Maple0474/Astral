# -*- coding: utf-8 -*-
"""Mods management view: exe patch status bar, external Mods directory, and mod cards list."""
from __future__ import annotations

import os
from typing import Callable

import flet as ft

import modloader
from core import paths
from core.i18n import t
from launcher import game
from ui.components.mod_card import ModCard
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_OK, C_PANEL, C_PANEL_2, C_WARN


class ModsView:
    """Mod management tab view (ready for modloader backend)."""

    def __init__(
        self,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
    ):
        self._log_msg = log_msg
        self._cards: list[ModCard] = []

        self._patch_badge_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_WARN
        )
        self._patch_status_text = ft.Text("", size=12.5, color=C_FG)
        self._patch_hint_text = ft.Text(
            t("mods.patch_status_coming_soon"), size=12, color=C_DIM
        )

        btn_open_dir = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=16),
                    reg_text("mods.open_user_dir", size=13, no_wrap=True),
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
            on_click=self._open_user_mods_dir,
        )

        patch_bar = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    reg_text(
                                        "mods.patch_status_label",
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color=C_FG,
                                    ),
                                    self._patch_badge_dot,
                                    self._patch_status_text,
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            self._patch_hint_text,
                        ],
                        spacing=4,
                        expand=True,
                    ),
                    btn_open_dir,
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        self._empty_state = ft.Container(
            expand=True,
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.all(32),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.EXTENSION_OUTLINED, size=56, color="#2a2e38"),
                    reg_text(
                        "mods.empty_title",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=C_FG,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    reg_text(
                        "mods.empty_desc",
                        size=12.5,
                        color=C_DIM,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
        )

        self._mods_list = ft.Column(
            [self._empty_state],
            spacing=10,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

        self.control = ft.Container(
            margin=ft.Margin.symmetric(horizontal=16),
            expand=True,
            content=ft.Column(
                [
                    reg_text(
                        "mods.title",
                        size=18,
                        weight=ft.FontWeight.BOLD,
                        color=C_FG,
                    ),
                    patch_bar,
                    self._mods_list,
                ],
                spacing=12,
                expand=True,
            ),
        )
        self.refresh_patch_status(do_update=False)

    def refresh_patch_status(self, do_update: bool = True) -> None:
        status = modloader.get_patch_status(game.get_install_root())
        if status == "patched":
            self._patch_badge_dot.bgcolor = C_OK
        else:
            self._patch_badge_dot.bgcolor = C_WARN
        self._patch_status_text.value = t("mods.patch_status_unpatched")
        self._patch_hint_text.value = t("mods.patch_status_coming_soon")
        if do_update and self._patch_status_text.page:
            self._patch_badge_dot.update()
            self._patch_status_text.update()
            self._patch_hint_text.update()

    def refresh_i18n(self) -> None:
        self.refresh_patch_status(do_update=False)
        for card in self._cards:
            card.refresh_i18n()

    def _open_user_mods_dir(self, e=None) -> None:
        user_dir = paths.user_mods_dir()
        try:
            user_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(user_dir))
            self._log_msg("mods.open_user_dir_log", path=user_dir)
        except Exception as exc:
            self._log_msg("mods.open_user_dir_err", err=exc)
