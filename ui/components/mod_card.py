# -*- coding: utf-8 -*-
"""Reusable mod card component for the Mods management view."""
from __future__ import annotations

from typing import Callable

import flet as ft

from core.i18n import t
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_PANEL, C_PANEL_2


class ModCard:
    """Card displaying a mod's metadata, enable switch, and optional parameter controls."""

    def __init__(
        self,
        mod_id: str,
        name: str,
        version: str = "",
        description: str = "",
        enabled: bool = False,
        param_controls: list[ft.Control] | None = None,
        on_toggle: Callable[[str, bool], None] | None = None,
    ):
        self.mod_id = mod_id
        self._on_toggle = on_toggle
        self._no_params_lbl = ft.Text(
            t("mods.card_no_params"), size=11, color=C_DIM
        )
        self.switch = ft.Switch(
            value=enabled,
            scale=0.85,
            on_change=self._handle_toggle,
        )
        title_row = ft.Row(
            [
                ft.Text(name, size=14, weight=ft.FontWeight.BOLD, color=C_FG),
                ft.Text(
                    f"v{version}" if version else "",
                    size=11,
                    color=C_DIM,
                ),
                ft.Container(expand=True),
                self.switch,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        body: list[ft.Control] = [title_row]
        if description:
            body.append(ft.Text(description, size=12, color=C_DIM))
        if param_controls:
            body.append(
                ft.Container(
                    padding=ft.Padding.all(8),
                    bgcolor=C_PANEL_2,
                    border_radius=8,
                    content=ft.Column(param_controls, spacing=6),
                )
            )
        else:
            body.append(self._no_params_lbl)

        self.control = ft.Container(
            padding=ft.Padding.all(14),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(body, spacing=8),
        )

    def _handle_toggle(self, e) -> None:
        if self._on_toggle is not None:
            self._on_toggle(self.mod_id, bool(e.control.value))

    def refresh_i18n(self) -> None:
        self._no_params_lbl.value = t("mods.card_no_params")
