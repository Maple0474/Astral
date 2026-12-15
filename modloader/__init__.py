# -*- coding: utf-8 -*-
"""Modloader backend stub (pure backend, zero UI/Flet or launcher dependencies).

This package will later host the unique exe hook patcher and mod assembly pipeline.
"""
from __future__ import annotations

from typing import Callable


def is_available() -> bool:
    """Return whether modloader patching/assembly functionality is implemented."""
    return False


def get_patch_status(install_root: str) -> str:
    """Return current executable patch status ('unpatched' | 'patched' | 'unavailable')."""
    _ = install_root
    return "unpatched"


def pre_launch(
    install_root: str,
    game_exe_path: str,
    log: Callable[[str], None] | None = None,
) -> bool:
    """Pre-launch hook invoked before starting the game process.

    Currently a no-op placeholder returning True so the launcher pipeline runs normally.
    """
    _ = (install_root, game_exe_path, log)
    return True
