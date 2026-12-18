# -*- coding: utf-8 -*-
"""Mods management view: async exe status card, ucldr toggle, public mods/ dir, and mod cards."""
from __future__ import annotations

import os
from typing import Callable

import flet as ft

import modloader
from core import config, paths
from core.i18n import lazy, t
from modloader.models import ModManifest
from ui.components.mod_card import ModCard
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_OK, C_PANEL, C_PANEL_2, C_WARN


def _fmt_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


class ModsView:
    """Mod management tab view wired to modloader backend (non-blocking)."""

    def __init__(
        self,
        reg_text: Callable[..., ft.Text],
        log_msg: Callable[..., None],
        on_request_refresh: Callable[[bool], None] | None = None,
        on_config_changed: Callable[[], None] | None = None,
    ):
        self._reg_text = reg_text
        self._log_msg = log_msg
        self._on_request_refresh = on_request_refresh
        self._on_config_changed = on_config_changed
        self._cards: list[ModCard] = []
        self._last_detail: dict | None = None
        self._settings_expanded = config.get_bool(
            "ui", "mods_settings_expanded", default=False
        )
        self._patch_detail_expanded = config.get_bool(
            "ui", "mods_patch_detail_expanded", default=False
        )

        self._patch_badge_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_DIM
        )
        self._patch_status_text = ft.Text(
            t("mods.patch_status_checking"), size=12.5, weight=ft.FontWeight.BOLD, color=C_FG
        )
        self._patch_hint_text = ft.Text(
            t("mods.patch_status_coming_soon"), size=11.5, color=C_DIM
        )
        self._detail_file_text = ft.Text("", size=11.5, color=C_DIM, visible=False)
        self._detail_hook_text = ft.Text("", size=11.5, color=C_DIM, visible=False)
        self._detail_safecut_text = ft.Text("", size=11.5, color=C_DIM, visible=False)
        self._detail_backup_text = ft.Text("", size=11.5, color=C_DIM, visible=False)
        self._detail_plan_text = ft.Text("", size=11.5, color=C_FG)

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

        self._patch_detail_chevron = ft.Icon(
            ft.Icons.EXPAND_LESS
            if self._patch_detail_expanded
            else ft.Icons.EXPAND_MORE,
            size=20,
            color=C_DIM,
        )
        self._patch_header = ft.Container(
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
                        spacing=3,
                        expand=True,
                    ),
                    self._patch_detail_chevron,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            on_click=self._on_toggle_patch_detail,
        )

        self._exe_detail_box = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            bgcolor=C_PANEL_2,
            border_radius=8,
            visible=self._patch_detail_expanded,
            content=ft.Column(
                [
                    self._detail_file_text,
                    self._detail_hook_text,
                    self._detail_safecut_text,
                    self._detail_backup_text,
                    self._detail_plan_text,
                ],
                spacing=3,
            ),
        )

        self._patch_bar = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [self._patch_header, self._exe_detail_box],
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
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
        self._legacy_script_switch = ft.Switch(
            value=modloader.get_use_legacy_script_name(),
            scale=0.85,
            on_change=self._on_legacy_script_toggle,
        )
        self._legacy_script_hint_text = ft.Text(
            self._legacy_script_hint_value(), size=11.5, color=C_DIM
        )

        self._settings_summary_text = ft.Text(
            self._global_settings_summary(),
            size=11.5,
            color=C_DIM,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self._settings_chevron = ft.Icon(
            ft.Icons.EXPAND_LESS if self._settings_expanded else ft.Icons.EXPAND_MORE,
            size=20,
            color=C_DIM,
        )
        self._settings_header = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.TUNE, size=16, color=C_DIM),
                    reg_text(
                        "mods.global_settings_title",
                        size=13,
                        weight=ft.FontWeight.BOLD,
                        color=C_FG,
                    ),
                    self._settings_summary_text,
                    self._settings_chevron,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=4, vertical=6),
            border_radius=8,
            on_click=self._on_toggle_global_settings,
        )
        self._settings_divider = ft.Container(
            height=1,
            bgcolor=C_BORDER,
            visible=self._settings_expanded,
        )
        self._settings_body = ft.Column(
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
                ft.Row(
                    [
                        reg_text(
                            "mods.use_legacy_script_label", size=13, color=C_FG
                        ),
                        ft.Container(expand=True),
                        self._legacy_script_switch,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                self._legacy_script_hint_text,
            ],
            spacing=6,
            visible=self._settings_expanded,
        )
        self._settings_card = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(
                [
                    self._settings_header,
                    self._settings_divider,
                    self._settings_body,
                ],
                spacing=8,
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
            spacing=8,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

        self._mods_count_text = ft.Text("0", size=11, color=C_DIM)
        mods_header = ft.Row(
            [
                ft.Icon(ft.Icons.EXTENSION_OUTLINED, size=16, color=C_DIM),
                reg_text(
                    "mods.list_title",
                    size=13,
                    weight=ft.FontWeight.BOLD,
                    color=C_FG,
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    bgcolor=C_PANEL_2,
                    border_radius=999,
                    content=self._mods_count_text,
                ),
                ft.Container(expand=True),
                btn_refresh,
                btn_open_dir,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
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
                    self._patch_bar,
                    self._settings_card,
                    mods_header,
                    self._mods_list,
                ],
                spacing=10,
                expand=True,
            ),
        )
        self.refresh_plan_only(do_update=False)
        self.reload_mods(do_update=False)

    def _ucldr_hint_value(self) -> str:
        return (
            t("mods.use_ucldr_hint_on")
            if modloader.get_use_ucldr()
            else t("mods.use_ucldr_hint_off")
        )

    def _legacy_script_hint_value(self) -> str:
        return (
            t("mods.use_legacy_script_hint_on")
            if modloader.get_use_legacy_script_name()
            else t("mods.use_legacy_script_hint_off")
        )

    def _global_settings_summary(self) -> str:
        state = (
            t("word.enabled")
            if modloader.get_master_enabled()
            else t("word.disabled")
        )
        mode = t("home.mode_ucldr") if modloader.get_use_ucldr() else t("home.mode_safecut")
        return t(
            "mods.global_summary",
            state=state,
            mode=mode,
            script=modloader.get_loader_script_name(),
        )

    def _on_toggle_patch_detail(self, e=None) -> None:
        self._patch_detail_expanded = not self._patch_detail_expanded
        try:
            config.save_ui_setting(
                "mods_patch_detail_expanded", self._patch_detail_expanded
            )
        except Exception as exc:
            self._log_msg("gui.log.config_write_err", err=exc)
        self._exe_detail_box.visible = self._patch_detail_expanded
        self._patch_detail_chevron.icon = (
            ft.Icons.EXPAND_LESS
            if self._patch_detail_expanded
            else ft.Icons.EXPAND_MORE
        )
        if self._patch_bar.page:
            self._patch_bar.update()

    def _on_toggle_global_settings(self, e=None) -> None:
        self._settings_expanded = not self._settings_expanded
        try:
            config.save_ui_setting(
                "mods_settings_expanded", self._settings_expanded
            )
        except Exception as exc:
            self._log_msg("gui.log.config_write_err", err=exc)
        self._settings_body.visible = self._settings_expanded
        self._settings_divider.visible = self._settings_expanded
        self._settings_chevron.icon = (
            ft.Icons.EXPAND_LESS
            if self._settings_expanded
            else ft.Icons.EXPAND_MORE
        )
        if self._settings_card.page:
            self._settings_card.update()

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
        self._mods_count_text.value = str(len(manifests))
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
                    author=manifest.author,
                    enabled=modloader.get_mod_enabled(manifest),
                    param_controls=self._build_option_controls(manifest),
                    on_toggle=self._on_mod_toggle,
                )
                self._cards.append(card)
                cards_controls.append(card.control)
            self._mods_list.controls = cards_controls

        if do_update and self._mods_list.page:
            self._mods_count_text.update()
            self._mods_list.update()

    def set_checking(self, do_update: bool = True) -> None:
        self._patch_badge_dot.bgcolor = C_DIM
        self._patch_status_text.value = t("mods.patch_status_checking")
        if do_update and self._patch_status_text.page:
            self._patch_badge_dot.update()
            self._patch_status_text.update()

    def refresh_plan_only(self, do_update: bool = True) -> None:
        """Update launch plan and switches immediately with zero exe disk reads."""
        master_on = modloader.get_master_enabled()
        ucldr_on = modloader.get_use_ucldr()
        legacy_script_on = modloader.get_use_legacy_script_name()
        tier = modloader.get_safecut_tier()
        enabled_count = 0
        if master_on:
            enabled_count = sum(1 for m in modloader.list_mods() if modloader.get_mod_enabled(m))
        need_js = enabled_count > 0
        if ucldr_on:
            plan = "modloader" if need_js else "vanilla"
        else:
            plan = "modloader+safecut" if need_js else "safecut"

        self._master_switch.value = master_on
        self._ucldr_switch.value = ucldr_on
        self._ucldr_hint_text.value = self._ucldr_hint_value()
        self._legacy_script_switch.value = legacy_script_on
        self._legacy_script_hint_text.value = self._legacy_script_hint_value()
        self._settings_summary_text.value = self._global_settings_summary()
        plan_text_map = {
            "vanilla": t("mods.plan_vanilla"),
            "modloader": t("mods.plan_modloader", count=enabled_count),
            "safecut": t("mods.plan_safecut", tier=tier),
            "modloader+safecut": t("mods.plan_modloader_safecut", tier=tier, count=enabled_count),
        }
        self._detail_plan_text.value = t(
            "mods.exe_detail_plan", plan=plan_text_map.get(plan, plan)
        )
        self._patch_hint_text.value = t("mods.patch_status_coming_soon")

        if do_update and self._detail_plan_text.page:
            self._master_switch.update()
            self._ucldr_switch.update()
            self._ucldr_hint_text.update()
            self._legacy_script_switch.update()
            self._legacy_script_hint_text.update()
            self._settings_summary_text.update()
            self._detail_plan_text.update()
            self._patch_hint_text.update()

    def apply_patch_detail(self, detail: dict, do_update: bool = True) -> None:
        """Render pre-computed exe patch status dict on UI thread (zero disk I/O)."""
        self._last_detail = dict(detail)
        status = detail["status"]
        script_name = str(
            detail.get("loader_script_name") or modloader.get_loader_script_name()
        )
        legacy_name_active = detail.get("js_hook") == "speedmod.js" and status in (
            "modloader",
            "modloader+safecut",
        )
        status_map = {
            "vanilla": ("mods.patch_status_vanilla", C_DIM),
            "modloader": (
                "mods.patch_status_modloader_legacy"
                if legacy_name_active
                else "mods.patch_status_modloader",
                C_OK,
            ),
            "legacy_toolkit": ("mods.patch_status_legacy_toolkit", C_WARN),
            "safecut": ("mods.patch_status_safecut", C_OK),
            "modloader+safecut": (
                "mods.patch_status_modloader_safecut_legacy"
                if legacy_name_active
                else "mods.patch_status_modloader_safecut",
                C_OK,
            ),
            "legacy_toolkit+safecut": ("mods.patch_status_legacy_toolkit_safecut", C_WARN),
            "missing": ("mods.patch_status_missing", C_WARN),
            "unknown": ("mods.patch_status_unknown", C_WARN),
        }
        key, dot_col = status_map.get(status, ("mods.patch_status_unpatched", C_WARN))
        self._patch_badge_dot.bgcolor = dot_col
        self._patch_status_text.value = t(key)

        if detail.get("exe_exists"):
            self._detail_file_text.visible = True
            self._detail_hook_text.visible = True
            self._detail_safecut_text.visible = True
            self._detail_backup_text.visible = True
            self._detail_file_text.value = t(
                "mods.exe_detail_file",
                name=detail.get("exe_name", "ssr-stove-shield.exe"),
                size=_fmt_size(int(detail.get("exe_size") or 0)),
                sha=str(detail.get("exe_sha256") or "")[:12],
            )
            hook_map = {
                "modloader.js": t("mods.hook_modloader"),
                "speedmod.js": (
                    t("mods.hook_speedmod_active")
                    if script_name == "speedmod.js"
                    else t("mods.hook_legacy")
                ),
                "none": t("mods.hook_none"),
            }
            script_desc = (
                t(
                    "mods.script_present",
                    name=script_name,
                    size=_fmt_size(int(detail.get("loader_script_size") or 0)),
                )
                if detail.get("loader_script_exists")
                else t("mods.script_missing", name=script_name)
            )
            self._detail_hook_text.value = t(
                "mods.exe_detail_hook",
                hook=hook_map.get(detail.get("js_hook", "none"), t("mods.hook_none")),
                script=script_desc,
            )
            self._detail_safecut_text.value = t(
                "mods.exe_detail_safecut",
                state=t("mods.safecut_on") if detail.get("has_safecut") else t("mods.safecut_off"),
            )
            backup_desc = (
                t("mods.backup_ready", sha=str(detail.get("backup_sha256") or "")[:12])
                if detail.get("has_backup")
                else t("mods.backup_none")
            )
            diff_val = detail.get("diff_bytes")
            if diff_val is None:
                diff_desc = t("mods.diff_unknown")
            elif diff_val == 0:
                diff_desc = t("mods.diff_none")
            else:
                secs = []
                if detail.get("rsrc_modified"):
                    secs.append(".rsrc")
                if detail.get("text_modified"):
                    secs.append(".text")
                sec_str = f" ({'+'.join(secs)})" if secs else ""
                diff_desc = t("mods.diff_bytes", bytes=format(diff_val, ","), sections=sec_str)
            self._detail_backup_text.value = t(
                "mods.exe_detail_backup", backup=backup_desc, diff=diff_desc
            )
        else:
            self._detail_file_text.visible = False
            self._detail_hook_text.visible = False
            self._detail_safecut_text.visible = False
            self._detail_backup_text.visible = False

        self.refresh_plan_only(do_update=False)

        if do_update and self._patch_status_text.page:
            self._patch_badge_dot.update()
            self._patch_status_text.update()
            self._patch_hint_text.update()
            self._master_switch.update()
            self._ucldr_switch.update()
            self._ucldr_hint_text.update()
            self._legacy_script_switch.update()
            self._legacy_script_hint_text.update()
            self._detail_file_text.update()
            self._detail_hook_text.update()
            self._detail_safecut_text.update()
            self._detail_backup_text.update()
            self._detail_plan_text.update()

    def refresh_i18n(self) -> None:
        if self._last_detail is not None:
            self.apply_patch_detail(self._last_detail, do_update=False)
        else:
            self.set_checking(do_update=False)
            self.refresh_plan_only(do_update=False)
        for card in self._cards:
            card.refresh_i18n()

    def _on_refresh_click(self, e=None) -> None:
        self.reload_mods(do_update=True)
        if self._on_request_refresh is not None:
            self._on_request_refresh(True)

    def _notify_config_changed(self) -> None:
        self.refresh_plan_only(do_update=True)
        if self._on_config_changed is not None:
            self._on_config_changed()

    def _on_master_toggle(self, e) -> None:
        val = bool(e.control.value)
        modloader.set_master_enabled(val)
        self._notify_config_changed()
        self._log_msg("mods.master_log", state=lazy("word.enabled" if val else "word.disabled"))

    def _on_ucldr_toggle(self, e) -> None:
        val = bool(e.control.value)
        modloader.set_use_ucldr(val)
        self._notify_config_changed()
        self._log_msg("mods.ucldr_log", state=lazy("word.enabled" if val else "word.disabled"))

    def _on_legacy_script_toggle(self, e) -> None:
        val = bool(e.control.value)
        modloader.set_use_legacy_script_name(val)
        self._notify_config_changed()
        self._log_msg(
            "mods.legacy_script_log",
            state=lazy("word.enabled" if val else "word.disabled"),
        )
        # Re-interpret the current exe hook relative to the newly selected script name.
        if self._on_request_refresh is not None:
            self._on_request_refresh(False)

    def _on_mod_toggle(self, mod_id: str, enabled: bool) -> None:
        modloader.set_mod_enabled(mod_id, enabled)
        self._notify_config_changed()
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
