# -*- coding: utf-8 -*-
"""Shared dark-mode palette, log tag coloring, status dot mapping, and PIL helpers."""
from __future__ import annotations

import io

C_BG = "#0b0e14"
C_PANEL = "#131822"
C_PANEL_2 = "#1a2130"
C_LOG = "#090c11"
C_FG = "#e6e8ee"
C_DIM = "#8d96a8"
C_ACCENT = "#3b82f6"
C_ACCENT_SOFT = "#172540"
C_GLASS = "#cc10151f"
C_OK = "#3fb950"
C_ERR = "#f85149"
C_WARN = "#d29922"
C_BORDER = "#242d3d"
C_GAME = "#2a3140"

TAG_RULES = [
    ("dbg", ("[dbg]",), "#7d8590"),
    ("ok", ("[+]",), C_OK),
    ("warn", ("[!]",), C_WARN),
    ("err", ("[x]", "[-]"), C_ERR),
    ("info", ("[*]",), "#58a6ff"),
]

TAG_COLOR = {tag: color for tag, _prefixes, color in TAG_RULES}

_STATUS_OK_KEYS = {"status.game_running_pipe"}
_STATUS_ERR_KEYS = {
    "status.renew_failed",
    "status.captcha_missing",
    "status.captcha_failed",
    "status.login_failed",
    "status.exe_missing",
    "status.launch_failed",
    "status.game_dir_not_found",
    "status.export_failed",
    "status.task_failed",
    "status.task_error",
}
_STATUS_ACTIVE_KEYS = {
    "status.running",
    "status.renewing",
    "status.requesting_qr",
    "status.waiting_qr",
    "status.waiting_google",
    "status.logging_in_pwd",
    "status.waiting_captcha",
    "status.game_already_running",
    "status.exchanging_token",
    "status.starting_pipe",
    "status.launching_game",
    "status.collecting_offline",
    "status.clearing_offline",
}


def pick_tag(line: str) -> str:
    for tag, prefixes, _c in TAG_RULES:
        if line.startswith(prefixes):
            return tag
    return ""


def status_color_for_key(key: str) -> str:
    if key in _STATUS_OK_KEYS:
        return C_OK
    if key in _STATUS_ERR_KEYS:
        return C_ERR
    if key in _STATUS_ACTIVE_KEYS:
        return C_ACCENT
    return C_DIM


def pil_from_bytes(data: bytes | None):
    if not data:
        return None
    from PIL import Image

    return Image.open(io.BytesIO(data)).convert("RGBA")


def pil_to_png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
