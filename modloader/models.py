# -*- coding: utf-8 -*-
"""Mod manifest models and loader for the unified public mods/ directory."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class ModManifestError(ValueError):
    """Raised when a mod.json manifest is malformed or unsafe."""


@dataclass(frozen=True)
class ModOption:
    key: str
    type: str = "bool"
    default: Any = False
    label: str = ""
    description: str = ""


@dataclass(frozen=True)
class ModManifest:
    id: str
    name: str
    version: str
    description: str
    order: int
    entry: str
    root_dir: Path
    author: str = ""
    requires: tuple[str, ...] = ()
    templates: dict[str, Any] = field(default_factory=dict)
    options: tuple[ModOption, ...] = ()
    default_enabled: bool = True
    is_single_file: bool = False

    def resolve_rel_path(self, rel: str) -> Path:
        """Resolve a relative file path safely inside this mod's root_dir."""
        rel_path = Path(rel)
        if rel_path.is_absolute():
            raise ModManifestError(f"Absolute path not allowed in mod {self.id!r}: {rel!r}")
        root_resolved = self.root_dir.resolve()
        target = (root_resolved / rel_path).resolve()
        try:
            target.relative_to(root_resolved)
        except ValueError as exc:
            raise ModManifestError(
                f"Path escapes mod directory in {self.id!r}: {rel!r}"
            ) from exc
        return target

    @property
    def entry_path(self) -> Path:
        if self.is_single_file:
            return self.root_dir / self.entry
        return self.resolve_rel_path(self.entry)


def _parse_option(raw: Any, mod_id: str) -> ModOption:
    if not isinstance(raw, dict) or not raw.get("key"):
        raise ModManifestError(f"Invalid option entry in mod {mod_id!r}")
    key = str(raw["key"]).strip()
    opt_type = str(raw.get("type", "bool")).strip().lower()
    default = raw.get("default", False if opt_type == "bool" else "")
    return ModOption(
        key=key,
        type=opt_type,
        default=default,
        label=str(raw.get("label") or key),
        description=str(raw.get("description") or ""),
    )


def load_manifest(mod_dir: Path) -> ModManifest:
    """Parse and validate `<mod_dir>/mod.json`."""
    manifest_file = mod_dir / "mod.json"
    try:
        raw = json.loads(manifest_file.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise ModManifestError(f"Failed to parse {manifest_file}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ModManifestError(f"{manifest_file} must be a JSON object")

    mod_id = str(raw.get("id") or mod_dir.name).strip()
    if not mod_id or not _SAFE_ID_RE.match(mod_id):
        raise ModManifestError(f"Invalid mod id {mod_id!r} in {manifest_file}")

    entry = str(raw.get("entry") or "entry.js").strip()
    if not entry:
        raise ModManifestError(f"Missing entry in {manifest_file}")

    try:
        order = int(raw.get("order", 100))
    except (TypeError, ValueError) as exc:
        raise ModManifestError(f"Invalid order in {manifest_file}") from exc

    requires_raw = raw.get("requires") or []
    if not isinstance(requires_raw, list):
        raise ModManifestError(f"'requires' must be a list in {manifest_file}")
    requires = tuple(str(x).strip() for x in requires_raw if str(x).strip())

    templates = raw.get("templates") or {}
    if not isinstance(templates, dict):
        raise ModManifestError(f"'templates' must be an object in {manifest_file}")

    options_raw = raw.get("options") or []
    if not isinstance(options_raw, list):
        raise ModManifestError(f"'options' must be a list in {manifest_file}")
    options = tuple(_parse_option(item, mod_id) for item in options_raw)

    manifest = ModManifest(
        id=mod_id,
        name=str(raw.get("name") or mod_id),
        version=str(raw.get("version") or "1.0.0"),
        description=str(raw.get("description") or ""),
        order=order,
        entry=entry,
        root_dir=mod_dir,
        author=str(raw.get("author") or "").strip(),
        requires=requires,
        templates=dict(templates),
        options=options,
        default_enabled=bool(raw.get("default_enabled", True)),
        is_single_file=False,
    )
    if not manifest.entry_path.is_file():
        raise ModManifestError(
            f"Mod {mod_id!r} entry file not found: {manifest.entry_path}"
        )
    return manifest


def load_single_file_mod(js_path: Path) -> ModManifest:
    """Wrap a standalone `<mods>/<name>.js` file as a drop-in ModManifest."""
    stem = js_path.stem
    mod_id = re.sub(r"[^A-Za-z0-9._-]+", "_", stem) or "custom_mod"
    return ModManifest(
        id=mod_id,
        name=js_path.name,
        version="custom",
        description=f"Single-file JS mod ({js_path.name})",
        order=100,
        entry=js_path.name,
        root_dir=js_path.parent,
        requires=(),
        templates={},
        options=(),
        default_enabled=True,
        is_single_file=True,
    )
