# -*- coding: utf-8 -*-
"""Mods management view: exe patch status bar, ucldr toggle, public mods/ dir, and mod cards."""
from __future__ import annotations

import os
from typing import Callable

import flet as ft

import modloader
from core import paths
from core.i18n import lazy, t
from launcher import game
from modloader.models import ModManifest
from ui.components.mod_card import ModCard
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_OK, C_PANEL, C_PANEL_2, C_WARN


class ModsView:
    """Mod management tab view wired to modloader backend."""

    def __init__(
        self,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
    ):
        self._reg_text = reg_text
        self._log_msg = log_msg
        self._cards: list[ModCard] = []

        self._patch_badge_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_WARN
        )
        self._patch_status_text = ft.Text("", size=12.5, color=C_FG)
        self._patch_hint_text = ft.Text(
            t("mods.patch_status_coming_soon"), size=12, color=C_DIM
        )

        btn_refresh = ft.FilledTonalButton(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.REFRESH, size=16),
                    reg_text("mods.refresh_btn", size=13, no_wrap=True),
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
            on_click=self._on_refresh_click,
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
            on_click=self._open_mods_dir,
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
                    btn_refresh,
                    btn_open_dir,
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        self._master_switch = ft.Switch(
            value=modloader.get_master_enabled(),
            scale=0.85,
            on_change=self._on_master_toggle,
        )
        self._ucldr_switch = ft.Switch(
            value=modloader.get_use_ucldr(),
            scale=0.85,
            on_change=self._on_ucldr_toggle,
        )
        self._ucldr_hint_text = ft.Text(
            self._ucldr_hint_value(), size=11.5, color=C_DIM
        )

        controls_bar = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            reg_text("mods.master_enable_label", size=13, color=C_FG),
                            ft.Container(expand=True),
                            self._master_switch,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(
                        [
                            reg_text("mods.use_ucldr_label", size=13, color=C_FG),
                            ft.Container(expand=True),
                            self._ucldr_switch,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self._ucldr_hint_text,
                ],
                spacing=6,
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
                    controls_bar,
                    self._mods_list,
                ],
                spacing=12,
                expand=True,
            ),
        )
        self.refresh_patch_status(do_update=False)
        self.reload_mods(do_update=False)

    def _ucldr_hint_value(self) -> str:
        return (
            t("mods.use_ucldr_hint_on")
            if modloader.get_use_ucldr()
            else t("mods.use_ucldr_hint_off")
        )

    def _build_option_controls(self, manifest: ModManifest) -> list[ft.Control]:
        opts = modloader.get_mod_options(manifest)
        ctrls: list[ft.Control] = []
        for opt in manifest.options:
            if opt.type == "bool":
                sw = ft.Switch(
                    label=opt.label or opt.key,
                    value=bool(opts.get(opt.key, opt.default)),
                    scale=0.82,
                    on_change=lambda e, mid=manifest.id, k=opt.key: self._on_option_change(
                        mid, k, bool(e.control.value)
                    ),
                )
                ctrls.append(sw)
        return ctrls

    def reload_mods(self, do_update: bool = True) -> None:
        manifests = modloader.list_mods()
        self._cards = []
        if not manifests:
            self._mods_list.controls = [self._empty_state]
        else:
            cards_controls: list[ft.Control] = []
            for manifest in manifests:
                card = ModCard(
                    mod_id=manifest.id,
                    name=manifest.name,
                    version=manifest.version,
                    description=manifest.description,
                    enabled=modloader.get_mod_enabled(manifest),
                    param_controls=self._build_option_controls(manifest),
                    on_toggle=self._on_mod_toggle,
                )
                self._cards.append(card)
                cards_controls.append(card.control)
            self._mods_list.controls = cards_controls

        if do_update and self._mods_list.page:
            self._mods_list.update()

    def refresh_patch_status(self, do_update: bool = True) -> None:
        status = modloader.get_patch_status(
            game.get_install_root(), game.get_game_exe_path()
        )
        status_map = {
            "vanilla": ("mods.patch_status_vanilla", C_DIM),
            "toolkit": ("mods.patch_status_toolkit", C_OK),
            "safecut": ("mods.patch_status_safecut", C_OK),
            "toolkit+safecut": ("mods.patch_status_toolkit_safecut", C_OK),
            "missing": ("mods.patch_status_missing", C_WARN),
            "unknown": ("mods.patch_status_unknown", C_WARN),
        }
        key, dot_col = status_map.get(status, ("mods.patch_status_unpatched", C_WARN))
        self._patch_badge_dot.bgcolor = dot_col
        self._patch_status_text.value = t(key)
        self._patch_hint_text.value = t("mods.patch_status_coming_soon")
        self._master_switch.value = modloader.get_master_enabled()
        self._ucldr_switch.value = modloader.get_use_ucldr()
        self._ucldr_hint_text.value = self._ucldr_hint_value()

        if do_update and self._patch_status_text.page:
            self._patch_badge_dot.update()
            self._patch_status_text.update()
            self._patch_hint_text.update()
            self._master_switch.update()
            self._ucldr_switch.update()
            self._ucldr_hint_text.update()

    def refresh_i18n(self) -> None:
        self.refresh_patch_status(do_update=False)
        for card in self._cards:
            card.refresh_i18n()

    def _on_refresh_click(self, e=None) -> None:
        self.refresh_patch_status(do_update=True)
        self.reload_mods(do_update=True)

    def _on_master_toggle(self, e) -> None:
        val = bool(e.control.value)
        modloader.set_master_enabled(val)
        self._log_msg("mods.master_log", state=lazy("word.enabled" if val else "word.disabled"))

    def _on_ucldr_toggle(self, e) -> None:
        val = bool(e.control.value)
        modloader.set_use_ucldr(val)
        self._ucldr_hint_text.value = self._ucldr_hint_value()
        if self._ucldr_hint_text.page:
            self._ucldr_hint_text.update()
        self._log_msg("mods.ucldr_log", state=lazy("word.enabled" if val else "word.disabled"))

    def _on_mod_toggle(self, mod_id: str, enabled: bool) -> None:
        modloader.set_mod_enabled(mod_id, enabled)
        self._log_msg(
            "mods.toggle_log",
            mod_id=mod_id,
            state=lazy("word.enabled" if enabled else "word.disabled"),
        )

    def _on_option_change(self, mod_id: str, key: str, value: bool) -> None:
        modloader.set_mod_option(mod_id, key, value)
        self._log_msg("mods.option_log", mod_id=mod_id, key=key, value=value)

    def _open_mods_dir(self, e=None) -> None:
        mods_dir = paths.mods_dir()
        try:
            mods_dir.mkdir(parents=True, exist_ok=True)
            os.startfile(str(mods_dir))
            self._log_msg("mods.open_user_dir_log", path=mods_dir)
        except Exception as exc:
            self._log_msg("mods.open_user_dir_err", err=exc)
