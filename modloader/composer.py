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
from modloader.boot_jbin import LEGACY_SCRIPT_NAME, LOADER_SCRIPT_NAME, SCRIPT_NAMES
from modloader.models import ModManifest, ModManifestError
from modloader.registry import get_mod_options

EMPTY_SPEEDMOD_HEADER = "// CZN ModLoader: no active mods\n"
_LEFTOVER_TOKENS = ("__SKIN_TABLE__", "/* __INJECT_T2S_DICT__ */", "@V@")
_REGEX_PREV_CHARS = set("([{},;:=!?&|^~+-*/%<>")
_REGEX_PREV_KEYWORDS = {
    "return", "case", "throw", "else", "do", "yield", "await",
    "typeof", "void", "delete", "in", "instanceof", "new", "of",
}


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


def validate_js_source(content: str) -> tuple[bool, str]:
    """Fast pure-Python JS lexical, placeholder, and bracket-balance validator."""
    if not content or not content.strip():
        return False, "empty JS source"
    for tok in _LEFTOVER_TOKENS:
        if tok in content:
            return False, f"unexpanded template token: {tok}"

    n = len(content)
    i = 0
    stack: list[tuple[str, int]] = []
    # Track template literal brace nesting depths: each entry is stack depth when `${` opened
    tpl_expr_depths: list[int] = []
    prev_kind = "op"  # 'op' | 'val' | 'kw'
    prev_word = ""
    pairs = {"(": ")", "[": "]", "{": "}"}
    closing = {")": "(", "]": "[", "}": "{"}

    def _scan_template(start: int) -> tuple[int, bool]:
        """Scan from after backtick or after `}` resuming template; return (next_i, entered_expr)."""
        j = start
        while j < n:
            c = content[j]
            if c == "\\":
                j += 2
                continue
            if c == "`":
                return j + 1, False
            if c == "$" and j + 1 < n and content[j + 1] == "{":
                return j + 2, True
            j += 1
        raise ValueError("unclosed template literal")

    try:
        while i < n:
            ch = content[i]
            if ch in " \t\r\n":
                i += 1
                continue

            if ch == "/":
                nxt = content[i + 1] if i + 1 < n else ""
                if nxt == "/":
                    nl = content.find("\n", i + 2)
                    i = n if nl < 0 else nl + 1
                    continue
                if nxt == "*":
                    end = content.find("*/", i + 2)
                    if end < 0:
                        return False, "unclosed block comment"
                    i = end + 2
                    continue
                is_regex = prev_kind in ("op", "kw") and (prev_kind != "kw" or prev_word in _REGEX_PREV_KEYWORDS)
                if is_regex:
                    j = i + 1
                    in_class = False
                    closed = False
                    while j < n:
                        rc = content[j]
                        if rc == "\\":
                            j += 2
                            continue
                        if rc == "\n" or rc == "\r":
                            break
                        if rc == "[" and not in_class:
                            in_class = True
                        elif rc == "]" and in_class:
                            in_class = False
                        elif rc == "/" and not in_class:
                            j += 1
                            while j < n and content[j].isalpha():
                                j += 1
                            closed = True
                            break
                        j += 1
                    if not closed:
                        return False, "unclosed regex literal"
                    i = j
                    prev_kind = "val"
                    prev_word = ""
                    continue

            if ch in ("'", '"'):
                quote = ch
                j = i + 1
                closed = False
                while j < n:
                    sc = content[j]
                    if sc == "\\":
                        if j + 1 < n and content[j + 1] == "\r" and j + 2 < n and content[j + 2] == "\n":
                            j += 3
                        else:
                            j += 2
                        continue
                    if sc == "\n" or sc == "\r":
                        return False, f"unclosed string literal ({quote})"
                    if sc == quote:
                        j += 1
                        closed = True
                        break
                    j += 1
                if not closed:
                    return False, f"unclosed string literal ({quote})"
                i = j
                prev_kind = "val"
                prev_word = ""
                continue

            if ch == "`":
                i, entered = _scan_template(i + 1)
                if entered:
                    stack.append(("{", i - 1))
                    tpl_expr_depths.append(len(stack))
                    prev_kind = "op"
                else:
                    prev_kind = "val"
                prev_word = ""
                continue

            if ch in pairs:
                stack.append((ch, i))
                i += 1
                prev_kind = "op"
                prev_word = ""
                continue

            if ch in closing:
                if not stack or stack[-1][0] != closing[ch]:
                    return False, f"unexpected closing {ch!r}"
                if ch == "}" and tpl_expr_depths and len(stack) == tpl_expr_depths[-1]:
                    stack.pop()
                    tpl_expr_depths.pop()
                    i, entered = _scan_template(i + 1)
                    if entered:
                        stack.append(("{", i - 1))
                        tpl_expr_depths.append(len(stack))
                        prev_kind = "op"
                    else:
                        prev_kind = "val"
                    prev_word = ""
                    continue
                stack.pop()
                i += 1
                prev_kind = "op" if ch == "}" else "val"
                prev_word = ""
                continue

            if ch.isalpha() or ch in ("_", "$"):
                j = i + 1
                while j < n and (content[j].isalnum() or content[j] in ("_", "$")):
                    j += 1
                word = content[i:j]
                if word in _REGEX_PREV_KEYWORDS:
                    prev_kind = "kw"
                    prev_word = word
                else:
                    prev_kind = "val"
                    prev_word = ""
                i = j
                continue

            if ch.isdigit():
                j = i + 1
                while j < n and (content[j].isalnum() or content[j] in (".", "_")):
                    j += 1
                i = j
                prev_kind = "val"
                prev_word = ""
                continue

            if ch in _REGEX_PREV_CHARS:
                prev_kind = "op"
            else:
                prev_kind = "op"
            prev_word = ""
            i += 1
    except ValueError as exc:
        return False, str(exc)

    if stack:
        return False, f"unclosed {stack[-1][0]!r}"
    return True, "ok"


def check_js_syntax(content: str, node_bin: str | None = None) -> tuple[bool, str]:
    """Dev/test helper: run ``node --check`` without flashing a console window."""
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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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
    script_name: str = LOADER_SCRIPT_NAME,
) -> Path:
    """Atomically write ``<game_bin_dir>/<script_name>`` after pure-Python JS validation."""
    if script_name not in SCRIPT_NAMES:
        raise ValueError(f"Unsupported loader script name: {script_name!r}")
    if check_syntax:
        ok, detail = validate_js_source(content)
        if not ok:
            raise RuntimeError(f"Composed {script_name} failed validation: {detail}")
        if log:
            log("[modloader] JS validation passed (pure-Python)")

    game_bin_dir.mkdir(parents=True, exist_ok=True)
    target = game_bin_dir / script_name
    tmp = game_bin_dir / f"{script_name}.tmp"
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, target)
    return target


write_speedmod_js = write_loader_js
