# -*- coding: utf-8 -*-
"""Template expansion, error-isolated composition, and atomic deployment of bin/modloader.js."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from core import paths
from modloader.models import ModManifest, ModManifestError
from modloader.registry import get_mod_options

LOADER_SCRIPT_NAME = "modloader.js"
EMPTY_SPEEDMOD_HEADER = "// CZN ModLoader: no active mods\n"


def default_runtime_js_path() -> Path:
    bundled = paths.bundle_dir() / "modloader" / "runtime.js"
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parent / "runtime.js"


def _resolve_template_value(
    manifest: ModManifest,
    spec: Any,
    options: dict[str, Any],
) -> str:
    if isinstance(spec, str):
        return spec
    if not isinstance(spec, dict):
        raise ModManifestError(f"Unsupported template spec in {manifest.id!r}: {spec!r}")

    when_opt = spec.get("when_option")
    if when_opt is not None and not bool(options.get(str(when_opt), False)):
        return str(spec.get("else_text", ""))

    rel_file = spec.get("file")
    if not rel_file:
        return str(spec.get("value", ""))

    target = manifest.resolve_rel_path(str(rel_file))
    if not target.is_file():
        raise ModManifestError(f"Template asset missing for {manifest.id!r}: {target}")

    raw_text = target.read_text(encoding="utf-8-sig")
    fmt = str(spec.get("format", "raw")).strip().lower()
    if fmt == "raw":
        return raw_text
    if fmt == "json_minify":
        parsed = json.loads(raw_text)
        return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
    raise ModManifestError(f"Unknown template format {fmt!r} in {manifest.id!r}")


def expand_mod_source(manifest: ModManifest, options: dict[str, Any] | None = None) -> str:
    """Read a mod's entry script and apply declarative template substitutions."""
    opts = options or {}
    source = manifest.entry_path.read_text(encoding="utf-8-sig")
    for token, spec in manifest.templates.items():
        replacement = _resolve_template_value(manifest, spec, opts)
        source = source.replace(token, replacement)
    return source.replace("\r\n", "\n").replace("\r", "\n").strip("\n")


def _wrap_mod_block(manifest: ModManifest, expanded_body: str, options: dict[str, Any]) -> str:
    opts_json = json.dumps(options, ensure_ascii=False, separators=(",", ":"))
    mod_id_json = json.dumps(manifest.id, ensure_ascii=False)
    return (
        f"/* ==== MOD-BEGIN {manifest.id} ({manifest.version}) ==== */\n"
        f"try {{\n"
        f"  globalThis.__CZN_MOD_OPTIONS__ = globalThis.__CZN_MOD_OPTIONS__ || Object.create(null);\n"
        f"  globalThis.__CZN_MOD_OPTIONS__[{mod_id_json}] = {opts_json};\n"
        f"{expanded_body}\n"
        f"  if (globalThis.CznModLoader && Array.isArray(globalThis.CznModLoader.loaded)) {{\n"
        f"    globalThis.CznModLoader.loaded.push({mod_id_json});\n"
        f"  }}\n"
        f"}} catch (__mod_err) {{\n"
        f"  if (globalThis.CznModLoader && typeof globalThis.CznModLoader.error === 'function') {{\n"
        f"    globalThis.CznModLoader.error({mod_id_json}, __mod_err);\n"
        f"  }}\n"
        f"}}\n"
        f"/* ==== MOD-END {manifest.id} ==== */"
    )


def compose_loader_js(
    enabled_mods: list[ModManifest],
    mod_states: dict[str, Any] | None = None,
    runtime_js_path: Path | None = None,
) -> tuple[str, list[str]]:
    """Compose the full ``modloader.js`` payload from active mods."""
    if not enabled_mods:
        return EMPTY_SPEEDMOD_HEADER, []

    rt_path = runtime_js_path or default_runtime_js_path()
    parts: list[str] = []
    if rt_path.is_file():
        rt_text = rt_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip("\n")
        if rt_text:
            parts.append(rt_text)

    loaded_ids: list[str] = []
    for manifest in enabled_mods:
        opts = get_mod_options(manifest, mod_states)
        body = expand_mod_source(manifest, opts)
        parts.append(_wrap_mod_block(manifest, body, opts))
        loaded_ids.append(manifest.id)

    return "\n\n".join(parts) + "\n", loaded_ids


compose_speedmod_js = compose_loader_js


def check_js_syntax(content: str, node_bin: str | None = None) -> tuple[bool, str]:
    """Run ``node --check`` on composed JS if Node.js is available on the machine."""
    node = node_bin or shutil.which("node")
    if not node:
        return True, "node_not_found_skipped"

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", encoding="utf-8", newline="\n", delete=False
        ) as tf:
            tf.write(content)
            tmp_path = tf.name
        res = subprocess.run(
            [node, "--check", tmp_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip()
            return False, err[:400] or f"node exited with code {res.returncode}"
        return True, "ok"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def write_loader_js(
    game_bin_dir: Path,
    content: str,
    check_syntax: bool = True,
    log: Callable[[str], None] | None = None,
) -> Path:
    """Atomically write ``<game_bin_dir>/modloader.js`` after optional syntax check."""
    if check_syntax:
        ok, detail = check_js_syntax(content)
        if not ok:
            raise RuntimeError(f"Composed {LOADER_SCRIPT_NAME} failed syntax check: {detail}")
        if log and detail == "ok":
            log("[modloader] node --check passed")

    game_bin_dir.mkdir(parents=True, exist_ok=True)
    target = game_bin_dir / LOADER_SCRIPT_NAME
    tmp = game_bin_dir / f"{LOADER_SCRIPT_NAME}.tmp"
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, target)
    return target


write_speedmod_js = write_loader_js
