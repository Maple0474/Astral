# -*- coding: utf-8 -*-
"""Mod discovery and dependency resolution for the single public mods/ directory."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from modloader.models import (
    ModManifest,
    ModManifestError,
    load_manifest,
    load_single_file_mod,
)


class ModDependencyError(RuntimeError):
    """Raised when an enabled mod is missing a required dependency."""


def discover_mods(
    mods_root: Path,
    log: Callable[[str], None] | None = None,
) -> list[ModManifest]:
    """Scan ``mods_root`` for folder mods (mod.json) and top-level ``*.js`` mods."""
    if not mods_root.is_dir():
        return []

    found: dict[str, ModManifest] = {}
    for entry in sorted(mods_root.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir() and (entry / "mod.json").is_file():
            try:
                manifest = load_manifest(entry)
            except ModManifestError as exc:
                if log:
                    log(f"[modloader] skip invalid mod {entry.name}: {exc}")
                continue
            if manifest.id in found:
                if log:
                    log(f"[modloader] duplicate mod id {manifest.id!r} at {entry}, skipping")
                continue
            found[manifest.id] = manifest
        elif entry.is_file() and entry.suffix.lower() == ".js":
            manifest = load_single_file_mod(entry)
            if manifest.id in found:
                if log:
                    log(f"[modloader] duplicate mod id {manifest.id!r} at {entry.name}, skipping")
                continue
            found[manifest.id] = manifest

    return sorted(found.values(), key=lambda m: (m.order, m.id.lower()))


def is_mod_enabled(manifest: ModManifest, mod_states: dict[str, Any] | None) -> bool:
    if isinstance(mod_states, dict):
        st = mod_states.get(manifest.id)
        if isinstance(st, dict) and "enabled" in st:
            return bool(st["enabled"])
    return manifest.default_enabled


def get_mod_options(manifest: ModManifest, mod_states: dict[str, Any] | None) -> dict[str, Any]:
    opts = {opt.key: opt.default for opt in manifest.options}
    if isinstance(mod_states, dict):
        st = mod_states.get(manifest.id)
        if isinstance(st, dict) and isinstance(st.get("options"), dict):
            for k, v in st["options"].items():
                opts[k] = v
    return opts


def resolve_enabled_mods(
    manifests: list[ModManifest],
    mod_states: dict[str, Any] | None = None,
) -> list[ModManifest]:
    """Return enabled mods sorted deterministically, validating ``requires``."""
    enabled = [m for m in manifests if is_mod_enabled(m, mod_states)]
    enabled_ids = {m.id for m in enabled}
    for m in enabled:
        missing = [req for req in m.requires if req not in enabled_ids]
        if missing:
            raise ModDependencyError(
                f"Mod {m.id!r} requires enabled mod(s): {', '.join(missing)}"
            )
    return sorted(enabled, key=lambda m: (m.order, m.id.lower()))
