# -*- coding: utf-8 -*-
"""Modloader backend: Toolkit boot hook + Safecut native patch + unified public mods/ composer."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from core import config, paths
from modloader import composer, pe_pipeline, registry
from modloader.models import ModManifest


def is_available() -> bool:
    """Return whether modloader patching/assembly functionality is implemented."""
    return True


def get_patch_status(install_root: str, game_exe_path: str | None = None) -> str:
    """Return current executable patch status ('vanilla'|'modloader'|'legacy_toolkit'|'safecut'|'modloader+safecut'|'legacy_toolkit+safecut'|'missing'|'unknown')."""
    return pe_pipeline.detect_status(
        install_root, game_exe_path, loader_script_name=get_loader_script_name()
    )["status"]


def invalidate_status_cache() -> None:
    pe_pipeline.invalidate_status_cache()


def get_patch_detail(install_root: str, game_exe_path: str | None = None) -> dict[str, Any]:
    loader_script_name = get_loader_script_name()
    detail = pe_pipeline.detect_status(
        install_root, game_exe_path, loader_script_name=loader_script_name
    )
    master_on = get_master_enabled()
    ucldr_on = get_use_ucldr()
    mod_states = config.get("modloader", "mods", default={}) or {}
    enabled_count = 0
    if master_on:
        all_mods = registry.discover_mods(paths.mods_dir())
        enabled_count = sum(1 for m in all_mods if registry.is_mod_enabled(m, mod_states))
    need_js = enabled_count > 0
    if ucldr_on:
        plan = "modloader" if need_js else "vanilla"
    else:
        plan = "modloader+safecut" if need_js else "safecut"
    detail["master_enabled"] = master_on
    detail["use_ucldr"] = ucldr_on
    detail["use_legacy_script_name"] = get_use_legacy_script_name()
    detail["loader_script_name"] = loader_script_name
    detail["safecut_tier"] = get_safecut_tier()
    detail["enabled_mod_count"] = enabled_count
    detail["next_launch_plan"] = plan
    return detail


def list_mods(mods_root: Path | None = None) -> list[ModManifest]:
    return registry.discover_mods(mods_root or paths.mods_dir())


def get_master_enabled() -> bool:
    return config.get_bool("modloader", "enabled", default=True)


def set_master_enabled(enabled: bool) -> bool:
    return bool(config.set_value("modloader", "enabled", value=bool(enabled)))


def get_use_ucldr() -> bool:
    return config.get_bool("modloader", "use_ucldr", default=False)


def set_use_ucldr(enabled: bool) -> bool:
    return bool(config.set_value("modloader", "use_ucldr", value=bool(enabled)))


def get_use_legacy_script_name() -> bool:
    """Whether the generated hook script uses the legacy ``speedmod.js`` name."""
    return config.get_bool("modloader", "use_legacy_script_name", default=False)


def set_use_legacy_script_name(enabled: bool) -> bool:
    return bool(
        config.set_value(
            "modloader", "use_legacy_script_name", value=bool(enabled)
        )
    )


def get_loader_script_name() -> str:
    """Return the configured hook script file name (modern or legacy)."""
    if get_use_legacy_script_name():
        return composer.LEGACY_SCRIPT_NAME
    return composer.LOADER_SCRIPT_NAME


def get_safecut_tier() -> int:
    tier = config.get_int("modloader", "safecut_tier", default=4)
    return max(1, min(4, tier))


def get_mod_enabled(manifest: ModManifest) -> bool:
    mod_states = config.get("modloader", "mods", default={})
    return registry.is_mod_enabled(manifest, mod_states)


def set_mod_enabled(mod_id: str, enabled: bool) -> bool:
    return bool(config.set_value("modloader", "mods", mod_id, "enabled", value=bool(enabled)))


def get_mod_options(manifest: ModManifest) -> dict[str, Any]:
    mod_states = config.get("modloader", "mods", default={})
    return registry.get_mod_options(manifest, mod_states)


def set_mod_option(mod_id: str, key: str, value: Any) -> Any:
    return config.set_value("modloader", "mods", mod_id, "options", key, value=value)


def restore_vanilla(
    install_root: str,
    game_exe_path: str | None = None,
    log: Callable[[str], None] | None = None,
) -> bool:
    return pe_pipeline.restore_vanilla(
        install_root, game_exe_path=game_exe_path, remove_speedmod=True, log=log
    )


def pre_launch(
    install_root: str,
    game_exe_path: str,
    log: Callable[[str], None] | None = None,
    use_ucldr: bool | None = None,
) -> bool:
    """Prepare exe PE patches (Toolkit + Safecut) and compose the loader script before launch."""
    try:
        master_on = get_master_enabled()
        ucldr_on = get_use_ucldr() if use_ucldr is None else bool(use_ucldr)
        sc_tier = get_safecut_tier()
        loader_script_name = get_loader_script_name()
        mod_states = config.get("modloader", "mods", default={}) or {}

        if master_on:
            all_mods = registry.discover_mods(paths.mods_dir(), log=log)
            enabled_mods = registry.resolve_enabled_mods(all_mods, mod_states)
        else:
            enabled_mods = []

        need_js_hook = bool(enabled_mods)
        variant = pe_pipeline.ensure_exe_state(
            install_root=install_root,
            game_exe_path=game_exe_path,
            use_ucldr=ucldr_on,
            need_js_hook=need_js_hook,
            safecut_tier=sc_tier,
            log=log,
            loader_script_name=loader_script_name,
        )

        content, loaded_ids = composer.compose_loader_js(enabled_mods, mod_states)
        out_js = composer.write_loader_js(
            Path(game_exe_path).parent,
            content,
            check_syntax=True,
            log=log,
            script_name=loader_script_name,
        )
        if log:
            mods_desc = ", ".join(loaded_ids) if loaded_ids else "none"
            log(f"[modloader] ready: exe={variant}, mods=[{mods_desc}], js={out_js.name}")
        return True
    except Exception as exc:
        if log:
            log(f"[modloader] pre_launch failed: {exc}")
        return False
