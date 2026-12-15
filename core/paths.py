# -*- coding: utf-8 -*-
"""Unified path resolution for read-only bundled assets vs writable runtime dirs."""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def app_dir() -> Path:
    """Writable runtime directory (next to exe when frozen, repo root otherwise)."""
    return project_root()


def bundle_dir() -> Path:
    """Read-only resource root (PyInstaller _MEIPASS when frozen, else app_dir)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return app_dir()


def assets_dir() -> Path:
    local = app_dir() / "assets"
    if local.exists():
        return local
    return bundle_dir() / "assets"


def mods_dir() -> Path:
    """Single public Mods directory next to the executable (or repo root)."""
    return app_dir() / "mods"


def builtin_mods_dir() -> Path:
    return mods_dir()


def user_mods_dir() -> Path:
    return mods_dir()


def cache_dir() -> Path:
    return app_dir() / "cache"


def backups_dir() -> Path:
    return app_dir() / "backups"


def config_file() -> Path:
    return app_dir() / "config.json"


def state_file(override: str | None = None) -> Path:
    if override:
        return Path(override).expanduser()
    return app_dir() / "state.json"


def qr_file() -> Path:
    return app_dir() / "qr.png"


def icon_file() -> Path | None:
    ico = assets_dir() / "icon.ico"
    return ico if ico.exists() else None


def videos_dir() -> Path:
    return assets_dir() / "videos"


def fonts_dir() -> Path:
    return assets_dir() / "fonts"
