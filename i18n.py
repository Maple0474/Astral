#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# CZN Launcher Lite —— Chaos Zero Nightmare（STOVE 版）第三方极简启动器
# Copyright (C) 2026 CZN Launcher Lite contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 3 of the License.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Internationalization (i18n) runtime for Chinese (zh) and English (en).

Catalogs live in ``locales/zh_CN.py`` and ``locales/en_US.py`` with symmetric
semantic keys and ``str.format`` named placeholders:

* ``t("btn.export_log")`` → ``"导出日志"`` / ``"Export log"``
* ``t("panel.exe_found", exe=name)`` → ``"✓ ... 存在"`` / ``"✓ ... found"``
* ``lazy("cfg.not_found", path=p)`` → deferred object evaluated when rendered,
  used for module-init diagnostics recorded before ``config.json`` is parsed
  or re-rendered after a live language switch.

Language is controlled by ``config.json → gui.language`` (``"auto"``, ``"zh"``,
``"en"``) or ``--lang`` on the CLI.
"""
from __future__ import annotations

import locale
import os
import re
import string
import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from locales import CATALOGS, en_US, zh_CN

SUPPORTED_LANGUAGES = ("zh", "en")

_STATE_LOCK = threading.RLock()
_LANG = {"code": "zh"}
_LISTENERS: list[Callable[[str], None]] = []

DEFAULT_HELP_ZH = zh_CN.DEFAULT_HELP
DEFAULT_HELP_EN = en_US.DEFAULT_HELP


# ====================================================================
# Language detection & selection
# ====================================================================
def detect_system_language() -> str:
    """Detect OS UI language → ``"zh"`` for any Chinese locale, else ``"en"``."""
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        if lid:
            return "zh" if (lid & 0x3FF) == 0x04 else "en"
    except Exception:
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = os.environ.get(var, "").strip()
        if val and val.lower() not in ("c", "c.utf-8", "posix"):
            return "zh" if val.lower().startswith("zh") else "en"
    try:
        loc, _ = locale.getlocale()
        if loc:
            return "zh" if loc.lower().startswith(("zh", "chinese")) else "en"
    except Exception:
        pass
    return "zh"


def normalize(code: Any) -> str:
    """Normalize a language setting into ``"zh"``, ``"en"``, or ``"auto"``."""
    c = str(code or "auto").strip().lower().replace("_", "-")
    if c.startswith("zh") or c in ("cn", "chinese", "中文", "简体中文"):
        return "zh"
    if c.startswith("en") or c == "english":
        return "en"
    return "auto"


def add_listener(callback: Callable[[str], None]) -> None:
    """Register a callback invoked whenever active language changes."""
    with _STATE_LOCK:
        if callback not in _LISTENERS:
            _LISTENERS.append(callback)


def set_language(code: Any) -> str:
    """Set active language (resolving ``"auto"``) and notify listeners."""
    resolved = normalize(code)
    if resolved == "auto":
        resolved = detect_system_language()
    callbacks: list[Callable[[str], None]] = []
    with _STATE_LOCK:
        changed = _LANG["code"] != resolved
        _LANG["code"] = resolved
        if changed:
            callbacks = list(_LISTENERS)
    for cb in callbacks:
        try:
            cb(resolved)
        except Exception:
            pass
    return resolved


def lang() -> str:
    return _LANG["code"]


def is_en() -> bool:
    return _LANG["code"] == "en"


def is_zh() -> bool:
    return _LANG["code"] == "zh"


# ====================================================================
# Catalog lookup & lazy messages
# ====================================================================
def t_for(lang_code: str, key: str, /, **kwargs: Any) -> str:
    """Translate ``key`` explicitly in ``lang_code`` (``"zh"`` or ``"en"``)."""
    catalog = CATALOGS.get(lang_code) or zh_CN.MESSAGES
    tpl = catalog.get(key)
    if tpl is None:
        tpl = zh_CN.MESSAGES.get(key, key)
    if kwargs:
        resolved_kw = {
            k: (v.render(lang_code) if isinstance(v, LazyMessage) else v)
            for k, v in kwargs.items()
        }
        return tpl.format(**resolved_kw)
    if "{{" in tpl or "}}" in tpl:
        return tpl.format()
    return tpl


def t(key: str, /, **kwargs: Any) -> str:
    """Translate ``key`` in the currently active UI language."""
    return t_for(_LANG["code"], key, **kwargs)


@dataclass(frozen=True)
class LazyMessage:
    """Deferred message that renders in whichever language is active when read."""

    key: str
    kwargs: dict[str, Any] = field(default_factory=dict)

    def render(self, lang_code: str | None = None) -> str:
        return t_for(lang_code or _LANG["code"], self.key, **self.kwargs)

    def __str__(self) -> str:
        return self.render()


def lazy(key: str, /, **kwargs: Any) -> LazyMessage:
    """Create a deferred translatable message."""
    return LazyMessage(key=key, kwargs=dict(kwargs))


# ====================================================================
# Bidirectional line re-translation (for live GUI log switching & compat)
# ====================================================================
_FORMATTER = string.Formatter()
_REVERSE_LOCK = threading.Lock()
_COMPILED_PATTERNS: dict[str, tuple[dict[str, str], list[tuple[int, re.Pattern[str], str]]]] = {}


def _build_direction(src_lang: str) -> tuple[dict[str, str], list[tuple[int, re.Pattern[str], str]]]:
    """Build exact map and regex templates from ``src_lang`` → message key."""
    src_cat = CATALOGS[src_lang]
    exact: dict[str, str] = {}
    patterns: list[tuple[int, re.Pattern[str], str]] = []

    for key, tpl in src_cat.items():
        fields = [
            fname for _lit, fname, _spec, _conv in _FORMATTER.parse(tpl)
            if fname is not None
        ]
        if not fields:
            rendered = tpl.format() if ("{{" in tpl or "}}" in tpl) else tpl
            exact.setdefault(rendered, key)
            continue
        regex_parts: list[str] = []
        seen_names: set[str] = set()
        literal_len = 0
        valid = True
        for lit, fname, _spec, _conv in _FORMATTER.parse(tpl):
            if lit:
                regex_parts.append(re.escape(lit))
                literal_len += len(lit)
            if fname is not None:
                if not fname.isidentifier():
                    valid = False
                    break
                if fname in seen_names:
                    regex_parts.append(f"(?P={fname})")
                else:
                    seen_names.add(fname)
                    regex_parts.append(f"(?P<{fname}>.*?)")
        if valid and seen_names and literal_len >= 4:
            rx = re.compile("^" + "".join(regex_parts) + "$", re.S)
            patterns.append((literal_len, rx, key))

    patterns.sort(key=lambda item: -item[0])
    return exact, patterns


def _get_direction(src_lang: str):
    cached = _COMPILED_PATTERNS.get(src_lang)
    if cached is not None:
        return cached
    with _REVERSE_LOCK:
        cached = _COMPILED_PATTERNS.get(src_lang)
        if cached is None:
            cached = _build_direction(src_lang)
            _COMPILED_PATTERNS[src_lang] = cached
    return cached


def retranslate_line(line: str, target_lang: str | None = None, _depth: int = 0) -> str:
    """Re-translate a previously rendered plain-text line into ``target_lang``.

    Used when switching the GUI language live so already-printed stdout lines
    from worker threads flip cleanly in both directions (``zh → en`` and
    ``en → zh``).
    """
    if not isinstance(line, str) or not line or _depth > 3:
        return line
    dst = target_lang or _LANG["code"]
    src = "zh" if dst == "en" else "en"
    exact, patterns = _get_direction(src)

    hit_key = exact.get(line)
    if hit_key is not None:
        return t_for(dst, hit_key)

    dst_cat = CATALOGS[dst]
    for _lit_len, rx, key in patterns:
        m = rx.match(line)
        if not m:
            continue
        dst_tpl = dst_cat.get(key)
        if not dst_tpl:
            continue
        # Convert any !r conversion in destination template to plain substitution
        # because captured group values are already formatted strings.
        clean_tpl = re.sub(r"\{([a-zA-Z_]\w*)![rs]\}", r"{\1}", dst_tpl)
        vals = {
            k: retranslate_line(v, dst, _depth + 1)
            for k, v in m.groupdict().items()
        }
        try:
            return clean_tpl.format(**vals)
        except Exception:
            continue

    stripped = line.lstrip()
    if stripped and stripped != line:
        inner = retranslate_line(stripped, dst, _depth + 1)
        if inner != stripped:
            return line[:len(line) - len(stripped)] + inner
    if line.startswith("- "):
        inner = retranslate_line(line[2:], dst, _depth + 1)
        if inner != line[2:]:
            return "- " + inner
    return line


def _(text: str) -> str:
    """Compatibility helper: accepts a semantic key or a source string."""
    if not isinstance(text, str):
        return text
    cur = _LANG["code"]
    if text in CATALOGS[cur]:
        return CATALOGS[cur][text]
    return retranslate_line(text, cur) if cur == "en" else text


def tr_line(line: str) -> str:
    """Compatibility alias for ``retranslate_line`` into current language."""
    return retranslate_line(line, _LANG["code"])
