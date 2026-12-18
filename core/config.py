# -*- coding: utf-8 -*-
"""Partitioned config.json management (launcher / modloader / ui) with fault tolerance."""
from __future__ import annotations

import copy
import json
import re
import threading
from pathlib import Path
from typing import Any

from core import paths
from core.i18n import lazy

_LONE_ESCAPE = re.compile(r"(?<!\\)\\(?!\\)")

_PATH_KEYS = (
    "install_root",
    "game_exe",
    "loader_exe",
    "loader_args",
    "game_path",
    "install_path",
    "path",
    "working_dir",
    "font_file",
    "state_file",
)

_LAUNCHER_SUBKEYS = ("game", "platform", "gds", "log", "update")


def _decode_config(raw: bytes, notes: list | None = None) -> str | None:
    """Decode config.json bytes to text (utf-8-sig first to strip Notepad BOM)."""
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp936", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc != "utf-8-sig" and notes is not None:
                notes.append(lazy("cfg.decoded_as", enc=enc))
            return text
        except UnicodeDecodeError:
            continue
    return None


def _repair_path_values(text: str) -> str:
    """Escape lone backslashes inside known path-valued JSON strings."""
    pat = re.compile(r'"(%s)"(\s*:\s*)"([^"]*)"' % "|".join(_PATH_KEYS))

    def _fix(m: re.Match[str]) -> str:
        key, sep, val = m.group(1), m.group(2), m.group(3)
        return '"%s"%s"%s"' % (key, sep, _LONE_ESCAPE.sub(lambda _m: "\\\\", val))

    return pat.sub(_fix, text)


def _loads_config(text: str, notes: list | None = None) -> Any:
    """Parse config JSON tolerating common manual-editing mistakes."""

    def _try(candidate: str):
        try:
            return json.loads(candidate), None
        except Exception as e:
            return None, e

    def _note(msg):
        if notes is not None:
            notes.append(msg)

    repaired = _repair_path_values(text)
    no_comma = re.sub(r",(\s*[}\]])", r"\1", text)

    if repaired != text:
        data, err = _try(repaired)
        if data is not None:
            _note(lazy("cfg.fixed_backslash"))
            return data
        _note(lazy("cfg.backslash_still_err", err=err))

    data, err = _try(text)
    if data is not None:
        return data
    _note(lazy("cfg.strict_parse_err", err=err))

    if no_comma != text:
        data, err = _try(no_comma)
        if data is not None:
            _note(lazy("cfg.fixed_trailing_comma"))
            return data
        _note(lazy("cfg.comma_still_err", err=err))

    if repaired != text:
        both = re.sub(r",(\s*[}\]])", r"\1", repaired)
        if both != repaired:
            data, err = _try(both)
            if data is not None:
                _note(lazy("cfg.fixed_both"))
                return data
            _note(lazy("cfg.both_still_err", err=err))

    generic = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", repaired)
    if generic != repaired:
        data, err = _try(generic)
        if data is not None:
            _note(lazy("cfg.fixed_escape"))
            return data
        _note(lazy("cfg.generic_still_err", err=err))

    return None


def _deep_merge_into(dst: dict, src: dict) -> None:
    """Merge src into dst without overwriting keys already present in dst."""
    for key, val in src.items():
        if key not in dst:
            dst[key] = copy.deepcopy(val)
        elif isinstance(dst[key], dict) and isinstance(val, dict):
            _deep_merge_into(dst[key], val)


def _normalize_sections(raw: dict) -> dict:
    """Normalize legacy top-level keys into launcher / modloader / ui partitions."""
    data = copy.deepcopy(raw) if isinstance(raw, dict) else {}

    launcher = data.get("launcher")
    if not isinstance(launcher, dict):
        launcher = {}
        data["launcher"] = launcher

    for subkey in _LAUNCHER_SUBKEYS:
        legacy = data.pop(subkey, None)
        if isinstance(legacy, dict):
            target = launcher.get(subkey)
            if isinstance(target, dict):
                _deep_merge_into(target, legacy)
            else:
                launcher[subkey] = legacy

    legacy_state = data.pop("state_file", None)
    if legacy_state is not None and "state_file" not in launcher:
        launcher["state_file"] = legacy_state

    ui = data.get("ui")
    if not isinstance(ui, dict):
        ui = {}
        data["ui"] = ui
    legacy_gui = data.pop("gui", None)
    if isinstance(legacy_gui, dict):
        _deep_merge_into(ui, legacy_gui)

    modloader = data.get("modloader")
    if not isinstance(modloader, dict):
        modloader = {}
        data["modloader"] = modloader
    modloader.setdefault("enabled", True)
    modloader.setdefault("use_ucldr", False)
    modloader.setdefault("use_legacy_script_name", False)
    modloader.setdefault("safecut_tier", 4)
    if not isinstance(modloader.get("mods"), dict):
        modloader["mods"] = {}

    if not isinstance(data.get("app"), dict):
        data["app"] = {}

    return data


class ConfigStore:
    """Thread-safe configuration store for partitioned config.json."""

    def __init__(self, path: Path | None = None):
        self._lock = threading.RLock()
        self._path = Path(path) if path else paths.config_file()
        self._data: dict[str, Any] = _normalize_sections({})
        self.notes: list[Any] = []

    @property
    def path(self) -> Path:
        return self._path

    def _read_raw(self, target: Path, record_notes: bool = True) -> dict[str, Any]:
        notes = self.notes if record_notes else []
        try:
            if target.exists():
                raw = target.read_bytes()
                text = _decode_config(raw, notes=notes if record_notes else None)
                parsed = _loads_config(text, notes=notes if record_notes else None) if text else None
                if parsed is None:
                    if record_notes:
                        notes.append(lazy("cfg.fallback_defaults"))
                    return _normalize_sections({})
                if not isinstance(parsed, dict):
                    if record_notes:
                        notes.append(lazy("cfg.not_json_object"))
                    return _normalize_sections({})
                return _normalize_sections(parsed)
            if record_notes:
                notes.append(lazy("cfg.not_found", path=target))
            return _normalize_sections({})
        except Exception as e:
            if record_notes:
                notes.append(lazy("cfg.read_err", err=e))
            return _normalize_sections({})

    def load(self, path: Path | None = None) -> dict[str, Any]:
        with self._lock:
            if path is not None:
                self._path = Path(path)
            self.notes.clear()
            self._data = self._read_raw(self._path, record_notes=True)
            return copy.deepcopy(self._data)

    def get(self, *keys: str, default: Any = None) -> Any:
        with self._lock:
            node: Any = self._data
            for key in keys:
                if not isinstance(node, dict) or key not in node:
                    return default
                node = node[key]
            return node

    def get_bool(self, *keys: str, default: bool = False) -> bool:
        value = self.get(*keys, default=default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "y", "on")
        return default if value is None else bool(value)

    def get_int(self, *keys: str, default: int = 0) -> int:
        try:
            return int(self.get(*keys, default=default))
        except (TypeError, ValueError):
            return default

    def set_value(self, *keys: str, value: Any, persist: bool = True) -> Any:
        if not keys:
            raise ValueError("At least one key is required")
        with self._lock:
            base = self._read_raw(self._path, record_notes=False) if (persist and self._path.exists()) else copy.deepcopy(self._data)
            node = base
            for key in keys[:-1]:
                child = node.get(key)
                if not isinstance(child, dict):
                    child = {}
                    node[key] = child
                node = child
            node[keys[-1]] = value
            normalized = _normalize_sections(base)
            if persist:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.write_text(
                    json.dumps(normalized, ensure_ascii=False, indent=1),
                    encoding="utf-8",
                )
            self._data = normalized
            return value


_DEFAULT_STORE = ConfigStore()
_DEFAULT_STORE.load()

CONFIG_NOTES = _DEFAULT_STORE.notes


def load(path: Path | None = None) -> dict[str, Any]:
    return _DEFAULT_STORE.load(path)


def get(*keys: str, default: Any = None) -> Any:
    return _DEFAULT_STORE.get(*keys, default=default)


def get_bool(*keys: str, default: bool = False) -> bool:
    return _DEFAULT_STORE.get_bool(*keys, default=default)


def get_int(*keys: str, default: int = 0) -> int:
    return _DEFAULT_STORE.get_int(*keys, default=default)


def set_value(*keys: str, value: Any, persist: bool = True) -> Any:
    return _DEFAULT_STORE.set_value(*keys, value=value, persist=persist)


def save_ui_setting(key: str, value: Any) -> Any:
    return set_value("ui", key, value=value, persist=True)


DEFAULT_LAUNCH_VIDEO_ENABLED = True
DEFAULT_LAUNCH_VIDEO_VOLUME = 30


def clamp_launch_video_volume(
    value: Any, default: int = DEFAULT_LAUNCH_VIDEO_VOLUME
) -> int:
    if isinstance(value, bool):
        return default
    try:
        vol = int(round(float(value)))
    except (TypeError, ValueError):
        vol = default
    return max(0, min(100, vol))


def get_launch_video_enabled() -> bool:
    return get_bool(
        "ui", "launch_video_enabled", default=DEFAULT_LAUNCH_VIDEO_ENABLED
    )


def get_launch_video_volume() -> int:
    return clamp_launch_video_volume(
        get("ui", "launch_video_volume", default=DEFAULT_LAUNCH_VIDEO_VOLUME)
    )


def get_config_file() -> Path:
    return _DEFAULT_STORE.path


def get_notes() -> list[Any]:
    return _DEFAULT_STORE.notes
