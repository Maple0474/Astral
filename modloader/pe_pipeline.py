# -*- coding: utf-8 -*-
"""Unified PE state machine: clean .orig backup, Toolkit+Safecut composition, and cache."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Callable

from core import paths
from modloader import pe_utils, safecut_patch, toolkit_patch


class PEPipelineError(RuntimeError):
    """Raised when the game executable cannot be verified, backed up, or patched."""


_STATUS_CACHE: dict[tuple, dict] = {}


def invalidate_status_cache() -> None:
    """Clear cached executable status inspections."""
    _STATUS_CACHE.clear()


def _stat_sig(path: Path | None) -> tuple[str, int, int] | None:
    if path is None:
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    return (str(path), st.st_size, st.st_mtime_ns)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _backup_paths(exe_name: str = "ssr-stove-shield.exe") -> tuple[Path, Path]:
    bdir = paths.backups_dir()
    return bdir / f"{exe_name}.orig", bdir / f"{exe_name}.orig.json"


def _resolve_script_name(loader_script_name: str | None) -> str:
    if loader_script_name in toolkit_patch.SCRIPT_NAMES:
        return loader_script_name
    return toolkit_patch.LOADER_SCRIPT_NAME


def _variant_key(
    use_ucldr: bool,
    need_js_hook: bool,
    safecut_tier: int,
    loader_script_name: str = toolkit_patch.LOADER_SCRIPT_NAME,
) -> str:
    suffix = (
        ""
        if loader_script_name == toolkit_patch.LOADER_SCRIPT_NAME
        else "_legacy"
    )
    if use_ucldr:
        return (f"modloader{suffix}") if need_js_hook else "vanilla"
    return (
        f"modloader{suffix}_safecut_v{safecut_tier}"
        if need_js_hook
        else f"safecut_v{safecut_tier}"
    )


def _variant_cache_path(orig_sha256: str, variant: str) -> Path:
    return paths.cache_dir() / "exe" / f"{orig_sha256[:12]}_{variant}.exe"


def _prune_stale_cache(current_prefix: str) -> None:
    cdir = paths.cache_dir() / "exe"
    if not cdir.is_dir():
        return
    for item in cdir.iterdir():
        if item.is_file() and not item.name.startswith(current_prefix):
            try:
                item.unlink()
            except OSError:
                pass


def _save_orig_backup(orig_bytes: bytes, orig_sha: str, exe_name: str) -> Path:
    orig_file, meta_file = _backup_paths(exe_name)
    orig_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = orig_file.with_suffix(".orig.tmp")
    tmp.write_bytes(orig_bytes)
    os.replace(tmp, orig_file)
    meta_file.write_text(
        json.dumps({"sha256": orig_sha, "size": len(orig_bytes)}, indent=1),
        encoding="utf-8",
    )
    _prune_stale_cache(orig_sha[:12] + "_")
    return orig_file


def _is_clean_vanilla(exe_bytes: bytes) -> bool:
    try:
        return toolkit_patch.is_exe_vanilla(exe_bytes) and not safecut_patch.is_safecut_applied(exe_bytes)
    except Exception:
        return False


def _sync_vanilla_backup(
    game_exe: Path,
    log: Callable[[str], None] | None = None,
) -> tuple[bytes, str]:
    """Return ``(orig_bytes, orig_sha256)``, refreshing backup if game updated."""
    exe_name = game_exe.name
    orig_file, _meta_file = _backup_paths(exe_name)
    cur_bytes = game_exe.read_bytes()

    if _is_clean_vanilla(cur_bytes):
        cur_sha = _sha256(cur_bytes)
        if not orig_file.is_file() or _file_sha256(orig_file) != cur_sha:
            _save_orig_backup(cur_bytes, cur_sha, exe_name)
            if log:
                log(f"[modloader] saved clean vanilla backup ({len(cur_bytes):,} B)")
        return cur_bytes, cur_sha

    if orig_file.is_file():
        orig_bytes = orig_file.read_bytes()
        if _is_clean_vanilla(orig_bytes):
            return orig_bytes, _sha256(orig_bytes)

    # Check if Toolkit already saved a clean .orig next to the game executable
    bin_orig = game_exe.parent / f"{exe_name}.orig"
    if bin_orig.is_file():
        bin_bytes = bin_orig.read_bytes()
        if _is_clean_vanilla(bin_bytes):
            bin_sha = _sha256(bin_bytes)
            _save_orig_backup(bin_bytes, bin_sha, exe_name)
            if log:
                log(f"[modloader] imported vanilla backup from {bin_orig.name}")
            return bin_bytes, bin_sha

    raise PEPipelineError(
        f"{exe_name} is already modified and no clean vanilla backup was found in backups/ or bin/."
    )


def _section_diff_summary(
    cur_bytes: bytes,
    orig_bytes: bytes | None,
    has_hook: bool,
    has_sc: bool,
) -> tuple[bool | None, bool | None, int | None]:
    if orig_bytes is None or len(orig_bytes) != len(cur_bytes):
        return (has_hook if has_hook else None, has_sc if has_sc else None, None)
    if cur_bytes == orig_bytes:
        return False, False, 0
    diff_bytes = sum(e - s for s, e in pe_utils.diff_ranges(cur_bytes, orig_bytes))
    rsrc_mod: bool | None = has_hook
    text_mod: bool | None = has_sc
    try:
        pe_cur = pe_utils.PE(cur_bytes)
        pe_orig = pe_utils.PE(orig_bytes)
        for sec_name in (".rsrc", ".text"):
            s_cur = next((x for x in pe_cur.sections if x["n"] == sec_name), None)
            s_orig = next((x for x in pe_orig.sections if x["n"] == sec_name), None)
            if s_cur and s_orig and s_cur["rp"] == s_orig["rp"] and s_cur["rs"] == s_orig["rs"]:
                changed = (
                    cur_bytes[s_cur["rp"] : s_cur["rp"] + s_cur["rs"]]
                    != orig_bytes[s_orig["rp"] : s_orig["rp"] + s_orig["rs"]]
                )
                if sec_name == ".rsrc":
                    rsrc_mod = changed
                else:
                    text_mod = changed
    except pe_utils.PEError:
        pass
    return rsrc_mod, text_mod, diff_bytes


def detect_status(
    install_root: str,
    game_exe_path: str | None = None,
    loader_script_name: str = toolkit_patch.LOADER_SCRIPT_NAME,
) -> dict:
    """Inspect current game executable patch status without modifying any files.

    ``loader_script_name`` is the configured hook script name. A speedmod.js hook
    is reported as legacy only while modloader.js is selected; when speedmod.js
    is selected it counts as the active ModLoader hook.
    """
    exe_name = Path(game_exe_path).name if game_exe_path else "ssr-stove-shield.exe"
    selected_script = _resolve_script_name(loader_script_name)
    other_script = (
        toolkit_patch.LEGACY_SCRIPT_NAME
        if selected_script == toolkit_patch.LOADER_SCRIPT_NAME
        else toolkit_patch.LOADER_SCRIPT_NAME
    )
    empty = {
        "status": "missing",
        "exe_exists": False,
        "exe_name": exe_name,
        "loader_script_name": selected_script,
        "exe_size": 0,
        "exe_sha256": "",
        "js_hook": "none",
        "has_toolkit": False,
        "has_legacy_hook": False,
        "has_safecut": False,
        "has_backup": False,
        "backup_sha256": "",
        "rsrc_modified": None,
        "text_modified": None,
        "diff_bytes": None,
        "loader_script_exists": False,
        "loader_script_size": 0,
    }
    if not install_root and not game_exe_path:
        return empty
    exe_path = Path(game_exe_path) if game_exe_path else (Path(install_root) / "bin" / "ssr-stove-shield.exe")
    exe_sig = _stat_sig(exe_path)
    if exe_sig is None:
        return empty

    orig_file, _ = _backup_paths(exe_path.name)
    bin_orig = exe_path.parent / f"{exe_path.name}.orig"
    orig_src = orig_file if orig_file.is_file() else (bin_orig if bin_orig.is_file() else None)
    orig_sig = _stat_sig(orig_src)
    loader_sig = _stat_sig(exe_path.parent / selected_script)
    other_sig = _stat_sig(exe_path.parent / other_script)
    cache_key = (exe_sig, orig_sig, selected_script, loader_sig, other_sig)
    cached = _STATUS_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    cur_bytes = exe_path.read_bytes()
    cur_sha = _sha256(cur_bytes)
    orig_bytes = orig_src.read_bytes() if orig_src is not None else None
    orig_sha = _sha256(orig_bytes) if orig_bytes is not None else ""

    if orig_bytes is not None and cur_bytes == orig_bytes:
        js_hook = "none"
        has_tk = False
        has_legacy = False
        has_sc = False
        status = "vanilla"
        rsrc_mod, text_mod, diff_bytes = False, False, 0
    else:
        js_hook = toolkit_patch.detect_js_hook(cur_bytes)
        # Any speedmod.js hook is only "legacy" while modloader.js is the selected
        # name; when speedmod.js is selected it is the active ModLoader hook.
        has_legacy = (
            js_hook == toolkit_patch.LEGACY_SCRIPT_NAME
            and selected_script == toolkit_patch.LOADER_SCRIPT_NAME
        )
        has_tk = js_hook in toolkit_patch.SCRIPT_NAMES and not has_legacy
        has_sc = safecut_patch.is_safecut_applied(cur_bytes, orig_bytes)
        if has_tk and has_sc:
            status = "modloader+safecut"
        elif has_legacy and has_sc:
            status = "legacy_toolkit+safecut"
        elif has_tk:
            status = "modloader"
        elif has_legacy:
            status = "legacy_toolkit"
        elif has_sc:
            status = "safecut"
        elif _is_clean_vanilla(cur_bytes):
            status = "vanilla"
        else:
            status = "unknown"

        rsrc_mod, text_mod, diff_bytes = _section_diff_summary(
            cur_bytes, orig_bytes, has_tk or has_legacy, has_sc
        )

    loader_exists = loader_sig is not None
    loader_size = loader_sig[1] if loader_sig is not None else 0

    result = {
        "status": status,
        "exe_exists": True,
        "exe_name": exe_path.name,
        "exe_size": len(cur_bytes),
        "exe_sha256": cur_sha,
        "loader_script_name": selected_script,
        "js_hook": js_hook,
        "has_toolkit": has_tk,
        "has_legacy_hook": has_legacy,
        "has_safecut": has_sc,
        "has_backup": orig_bytes is not None,
        "backup_sha256": orig_sha,
        "rsrc_modified": rsrc_mod,
        "text_modified": text_mod,
        "diff_bytes": diff_bytes,
        "loader_script_exists": loader_exists,
        "loader_script_size": loader_size,
    }
    _STATUS_CACHE[cache_key] = dict(result)
    return result


def ensure_exe_state(
    install_root: str,
    game_exe_path: str,
    use_ucldr: bool,
    need_js_hook: bool,
    safecut_tier: int = 4,
    log: Callable[[str], None] | None = None,
    loader_script_name: str = toolkit_patch.LOADER_SCRIPT_NAME,
) -> str:
    """Ensure ``game_exe_path`` matches the required patch state.

    The boot hook targets ``loader_script_name`` (``modloader.js`` or the legacy
    ``speedmod.js``); legacy hooks are cached separately from modern ones.
    """
    if loader_script_name not in toolkit_patch.SCRIPT_NAMES:
        raise PEPipelineError(f"Unsupported loader script name: {loader_script_name!r}")
    exe_path = Path(game_exe_path)
    if not exe_path.is_file():
        raise PEPipelineError(f"Game executable not found: {exe_path}")

    orig_bytes, orig_sha = _sync_vanilla_backup(exe_path, log=log)
    tier = max(1, min(4, int(safecut_tier)))
    variant = _variant_key(use_ucldr, need_js_hook, tier, loader_script_name)

    if variant == "vanilla":
        target_bytes = orig_bytes
    else:
        cached = _variant_cache_path(orig_sha, variant)
        if cached.is_file() and cached.stat().st_size == len(orig_bytes):
            target_bytes = cached.read_bytes()
            if log:
                log(f"[modloader] exe cache hit ({variant})")
        else:
            work = orig_bytes
            if need_js_hook:
                work = toolkit_patch.patch_exe_bytes(
                    work, script_name=loader_script_name
                )
                if log:
                    log(f"[modloader] applied RES(242,241) {loader_script_name} hook")
            if not use_ucldr:
                work, sc_meta = safecut_patch.patch_exe_bytes(work, tier=tier)
                if log:
                    log(
                        f"[modloader] applied Safecut V{sc_meta['tier']} "
                        f"({sc_meta['writes']} writes, ck_write={sc_meta['ck_write']})"
                    )
            cached.parent.mkdir(parents=True, exist_ok=True)
            tmp_cache = cached.with_suffix(".exe.tmp")
            tmp_cache.write_bytes(work)
            os.replace(tmp_cache, cached)
            target_bytes = work

    if _file_sha256(exe_path) != _sha256(target_bytes):
        tmp_exe = exe_path.with_suffix(".exe.patching")
        tmp_exe.write_bytes(target_bytes)
        os.replace(tmp_exe, exe_path)
        invalidate_status_cache()
        if log:
            log(f"[modloader] deployed exe variant: {variant}")
    elif log:
        log(f"[modloader] exe already up to date ({variant})")

    return variant


def restore_vanilla(
    install_root: str,
    game_exe_path: str | None = None,
    remove_speedmod: bool = True,
    log: Callable[[str], None] | None = None,
) -> bool:
    """Restore clean vanilla ``ssr-stove-shield.exe`` from backup."""
    exe_path = Path(game_exe_path) if game_exe_path else (Path(install_root) / "bin" / "ssr-stove-shield.exe")
    orig_file, _ = _backup_paths(exe_path.name)
    bin_orig = exe_path.parent / f"{exe_path.name}.orig"

    src = orig_file if orig_file.is_file() else (bin_orig if bin_orig.is_file() else None)
    if src is None:
        return False

    tmp = exe_path.with_suffix(".exe.restoring")
    shutil.copyfile(src, tmp)
    os.replace(tmp, exe_path)
    if remove_speedmod:
        for script_name in ("modloader.js", "speedmod.js"):
            sm = exe_path.parent / script_name
            if sm.is_file():
                sm.unlink()
    invalidate_status_cache()
    if log:
        log(f"[modloader] restored clean vanilla {exe_path.name}")
    return True
