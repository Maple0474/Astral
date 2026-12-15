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
from modloader import safecut_patch, toolkit_patch


class PEPipelineError(RuntimeError):
    """Raised when the game executable cannot be verified, backed up, or patched."""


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


def _variant_key(use_ucldr: bool, need_js_hook: bool, safecut_tier: int) -> str:
    if use_ucldr:
        return "modloader" if need_js_hook else "vanilla"
    return f"modloader_safecut_v{safecut_tier}" if need_js_hook else f"safecut_v{safecut_tier}"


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


def detect_status(install_root: str, game_exe_path: str | None = None) -> dict:
    """Inspect current game executable patch status without modifying any files."""
    if not install_root and not game_exe_path:
        return {
            "status": "missing",
            "exe_exists": False,
            "has_toolkit": False,
            "has_safecut": False,
            "has_backup": False,
        }
    exe_path = Path(game_exe_path) if game_exe_path else (Path(install_root) / "bin" / "ssr-stove-shield.exe")
    if not exe_path.is_file():
        return {
            "status": "missing",
            "exe_exists": False,
            "has_toolkit": False,
            "has_safecut": False,
            "has_backup": False,
        }

    cur_bytes = exe_path.read_bytes()
    orig_file, _ = _backup_paths(exe_path.name)
    bin_orig = exe_path.parent / f"{exe_path.name}.orig"
    orig_bytes = None
    if orig_file.is_file():
        orig_bytes = orig_file.read_bytes()
    elif bin_orig.is_file():
        orig_bytes = bin_orig.read_bytes()

    has_tk = toolkit_patch.has_toolkit_hook(cur_bytes)
    has_sc = safecut_patch.is_safecut_applied(cur_bytes, orig_bytes)
    if has_tk and has_sc:
        status = "toolkit+safecut"
    elif has_tk:
        status = "toolkit"
    elif has_sc:
        status = "safecut"
    elif _is_clean_vanilla(cur_bytes):
        status = "vanilla"
    else:
        status = "unknown"

    return {
        "status": status,
        "exe_exists": True,
        "has_toolkit": has_tk,
        "has_safecut": has_sc,
        "has_backup": orig_bytes is not None,
    }


def ensure_exe_state(
    install_root: str,
    game_exe_path: str,
    use_ucldr: bool,
    need_js_hook: bool,
    safecut_tier: int = 4,
    log: Callable[[str], None] | None = None,
) -> str:
    """Ensure ``game_exe_path`` matches the required (use_ucldr, need_js_hook) state."""
    exe_path = Path(game_exe_path)
    if not exe_path.is_file():
        raise PEPipelineError(f"Game executable not found: {exe_path}")

    orig_bytes, orig_sha = _sync_vanilla_backup(exe_path, log=log)
    tier = max(1, min(4, int(safecut_tier)))
    variant = _variant_key(use_ucldr, need_js_hook, tier)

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
                work = toolkit_patch.patch_exe_bytes(work)
                if log:
                    log("[modloader] applied RES(242,241) modloader.js hook")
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
    if log:
        log(f"[modloader] restored clean vanilla {exe_path.name}")
    return True
