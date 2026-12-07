# -*- coding: utf-8 -*-
"""Translation catalogs for CZN Launcher Lite (zh_CN, en_US)."""
from __future__ import annotations

from . import en_US, zh_CN

CATALOGS: dict[str, dict[str, str]] = {
    "zh": zh_CN.MESSAGES,
    "en": en_US.MESSAGES,
}

__all__ = ["CATALOGS", "zh_CN", "en_US"]
