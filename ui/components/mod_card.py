# -*- coding: utf-8 -*-
"""Reusable mod card component for the Mods management view."""
from __future__ import annotations

from typing import Callable

import flet as ft

from core.i18n import t
from ui.components.theme import C_BORDER, C_DIM, C_FG, C_PANEL, C_PANEL_2


class ModCard:
    """Card displaying a mod's metadata, author badge, enable switch, and optional parameters."""

    def __init__(
        self,
        mod_id: str,
        name: str,
        version: str = "",
        description: str = "",
        author: str = "",
        enabled: bool = False,
        param_controls: list[ft.Control] | None = None,
        on_toggle: Callable[[str, bool], None] | None = None,
    ):
        self.mod_id = mod_id
        self._author = author.strip()
        self._on_toggle = on_toggle
        self._author_lbl = (
            ft.Text(t("mods.author_label", author=self._author), size=11, color=C_DIM)
            if self._author
            else None
        )
        self.switch = ft.Switch(
            value=enabled,
            scale=0.85,
            on_change=self._handle_toggle,
        )
        title_items: list[ft.Control] = [
            ft.Text(name, size=14, weight=ft.FontWeight.BOLD, color=C_FG),
        ]
        if version:
            title_items.append(ft.Text(f"v{version}", size=11, color=C_DIM))
        if self._author_lbl is not None:
            title_items.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    bgcolor=C_PANEL_2,
                    border_radius=999,
                    border=ft.Border.all(1, C_BORDER),
                    content=self._author_lbl,
                )
            )
        title_items.extend([ft.Container(expand=True), self.switch])

        title_row = ft.Row(
            title_items,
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

        self.control = ft.Container(
            padding=ft.Padding.symmetric(horizontal=14, vertical=11),
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Column(body, spacing=7),
        )

    def _handle_toggle(self, e) -> None:
        if self._on_toggle is not None:
            self._on_toggle(self.mod_id, bool(e.control.value))

    def refresh_i18n(self) -> None:
        if self._author_lbl is not None:
            self._author_lbl.value = t("mods.author_label", author=self._author)
