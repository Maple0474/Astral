# -*- coding: utf-8 -*-
"""Game directory detection, path normalization, registry lookup, and local info collection."""
from __future__ import annotations

import glob
import json
import os
import winreg

from core import config
from core.i18n import lazy, t


def get_game_id() -> str:
    return str(config.get("launcher", "game", "game_id", default="STOVE_CHAOSZERO") or "STOVE_CHAOSZERO")


def get_game_no() -> str:
    return str(config.get("launcher", "game", "game_no", default="6583") or "6583")


def get_market_game_id() -> str:
    return str(
        config.get("launcher", "game", "market_game_id", default="com.smilegate.chaoszero.stove.pc")
        or "com.smilegate.chaoszero.stove.pc"
    )


def get_pipe_guid() -> str:
    return str(
        config.get("launcher", "game", "pipe_guid", default="15BADE76-0E87-422B-A75B-B2049FE5F5F5")
        or "15BADE76-0E87-422B-A75B-B2049FE5F5F5"
    )


def get_pipe_name() -> str:
    return r"\\.\pipe\%s\%s" % (get_pipe_guid(), get_game_id())


def get_app_key() -> str:
    return str(
        config.get(
            "launcher",
            "game",
            "app_key",
            default="def9dc2a3eac179de3ae4f54e75de3929bd56cced5ef09b0470ad66c3ec7e2da",
        )
        or "def9dc2a3eac179de3ae4f54e75de3929bd56cced5ef09b0470ad66c3ec7e2da"
    )


def get_game_exe_rel() -> str:
    return str(config.get("launcher", "game", "game_exe", default=r"bin\ssr-stove-shield.exe") or r"bin\ssr-stove-shield.exe")


def get_install_root() -> str:
    raw = config.get("launcher", "game", "install_root", default="")
    norm, _notes = normalize_install_root(raw)
    return norm


def get_game_exe_path() -> str:
    root = get_install_root()
    exe_rel = get_game_exe_rel()
    return os.path.join(root, exe_rel) if root else exe_rel


def get_ucldr_exe_rel() -> str:
    return str(
        config.get("launcher", "game", "ucldr_exe", default=r"bin\ucldr_ChaosZeroNightmare_GL_loader_x64.exe")
        or r"bin\ucldr_ChaosZeroNightmare_GL_loader_x64.exe"
    )


def get_ucldr_exe_path() -> str:
    root = get_install_root()
    exe_rel = get_ucldr_exe_rel()
    return os.path.join(root, exe_rel) if root else exe_rel


def ucldr_exe_probe(root: str, exe_rel: str | None = None) -> tuple[bool, str]:
    if not root:
        return False, t("path.empty_root")
    exe = os.path.join(root, exe_rel or get_ucldr_exe_rel())
    return os.path.exists(exe), exe


def normalize_install_root(raw):
    """Normalize user-entered install_root paths to the game root directory."""
    notes = []
    if not raw:
        return "", notes
    s = str(raw).strip().strip('"').strip("'").strip()
    if not s:
        return "", notes
    if s != str(raw).strip():
        notes.append(lazy("path.stripped_quotes", raw=raw, cleaned=s))
    s = os.path.expandvars(os.path.expanduser(s))
    if "/" in s:
        notes.append(lazy("path.slash_converted"))
        s = s.replace("/", "\\")

    if s.lower().endswith(".exe"):
        notes.append(lazy("path.up_from_exe"))
        s = os.path.dirname(os.path.dirname(s))
    elif os.path.basename(s.rstrip("\\/")).lower() == "bin":
        notes.append(lazy("path.up_from_bin"))
        s = os.path.dirname(s.rstrip("\\/"))

    norm = os.path.normpath(s)
    if norm != s:
        notes.append(lazy("path.normpath", before=s, after=norm))
    return norm, notes


def game_exe_probe(root, exe_rel=None):
    """Check whether the game executable exists under ``root``."""
    if not root:
        return False, t("path.empty_root")
    exe = os.path.join(root, exe_rel or get_game_exe_rel())
    return os.path.exists(exe), exe


def game_exe_name() -> str:
    return os.path.basename(get_game_exe_rel())


def detect_install_root_from_registry():
    """Read official STOVE GamePath from HKCU\\SOFTWARE\\SGUP\\apps\\<GAME_ID>."""
    if os.name != "nt":
        return "", t("path.not_windows")
    sub = r"SOFTWARE\SGUP\apps\%s" % get_game_id()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as key:
            gp, _ = winreg.QueryValueEx(key, "GamePath")
    except OSError as e:
        return "", t("path.reg_read_err", sub=sub, err=e)
    if not gp:
        return "", t("path.reg_empty")
    gp, _n = normalize_install_root(gp)
    ok, detail = game_exe_probe(gp)
    if ok:
        return gp, t("path.reg_source", sub=sub)
    return "", t("path.reg_no_exe", gp=gp, detail=detail)


def detect_install_root():
    """Locate game installation folder via registry then bounded drive scan."""
    trace = []

    reg_path, reg_note = detect_install_root_from_registry()
    trace.append(t("path.trace_reg", note=reg_note))
    if reg_path:
        return reg_path, trace

    drives = []
    for letter in "CDEFGHIJ":
        d = letter + ":\\"
        if os.path.exists(d):
            drives.append(letter + ":")
    trace.append(t("path.trace_drives", drives=drives))

    exe_rel = get_game_exe_rel()
    exe_name = os.path.basename(exe_rel)
    trace.append(t("path.trace_target", target=exe_rel))
    patterns = [
        r"{d}\ChaosZeroNightmare\bin\{e}",
        r"{d}\Games\ChaosZeroNightmare\bin\{e}",
        r"{d}\Games\*\bin\{e}",
        r"{d}\*\Games\ChaosZeroNightmare\bin\{e}",
        r"{d}\*\*\Games\ChaosZeroNightmare\bin\{e}",
        r"{d}\*\Games\*\bin\{e}",
        r"{d}\Games\*\*\bin\{e}",
        r"{d}\SteamLibrary\steamapps\common\ChaosZeroNightmare\bin\{e}",
    ]
    for tpl in patterns:
        for d in drives:
            pat = tpl.format(d=d, e=exe_name)
            try:
                hits = glob.glob(pat)
            except Exception as e:
                trace.append(t("path.trace_err", pat=pat, err=e))
                continue
            if hits:
                found = os.path.dirname(os.path.dirname(hits[0]))
                trace.append(t("path.trace_hit", pat=pat, found=found))
                return found, trace
    trace.append(t("path.trace_no_match", patterns=len(patterns), drives=len(drives)))
    return "", trace


def set_install_root(root: str) -> str:
    """Normalize and persist launcher.game.install_root to config.json."""
    root, _notes = normalize_install_root(root)
    config.set_value("launcher", "game", "install_root", value=root)
    return root


def clear_device_config() -> None:
    """Reset dynamic device configuration (install_root -> empty)."""
    set_install_root("")


def machine_guid() -> str:
    """Read HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid for diagnostics."""
    if os.name != "nt":
        return ""
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        ) as key:
            return winreg.QueryValueEx(key, "MachineGuid")[0]
    except Exception as e:
        print(t("auth.machine_guid_err", err=e))
        return ""


def import_required_info_from_official_log():
    """Read-only parse of official StoveLauncher logs for REQUIRED_INFO fields."""
    base = os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "STOVE", "Logs", "StoveLauncher"
    )
    if not os.path.isdir(base):
        return None
    marker = "sendRequiredInfo decrypted value : "
    best = None
    for fn in glob.glob(os.path.join(base, "StoveLauncher*.log")):
        try:
            with open(fn, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    pos = line.find(marker)
                    if pos < 0:
                        continue
                    try:
                        data = json.loads(line[pos + len(marker):].strip())
                    except Exception:
                        continue
                    if not data.get("guid"):
                        continue
                    mtime = os.path.getmtime(fn)
                    if best is None or mtime >= best[0]:
                        best = (mtime, data)
        except Exception:
            continue
    return best[1] if best else None


def import_guid_from_official_log():
    """Extract publisher guid from official launcher logs if present."""
    data = import_required_info_from_official_log()
    if not data:
        return None
    guid = str(data.get("guid"))
    print(t("auth.imported_guid", guid=guid))
    return guid


def collect_local_info(caller_detail_fn=None) -> dict:
    """Collect read-only local machine and official log metadata (zero network)."""
    info = {}
    machine_guid_value = machine_guid()
    if machine_guid_value:
        info["machine_guid"] = machine_guid_value
    if caller_detail_fn is not None:
        caller_detail = caller_detail_fn()
        if caller_detail:
            info["caller_detail"] = caller_detail

    log_data = import_required_info_from_official_log()
    info["official_log_found"] = bool(log_data)
    if log_data:
        for key in (
            "guid", "reg_dt", "birth_dt", "member_no", "member_nickname",
            "country_cd", "account_type", "provider_cd",
            "person_verify_yn", "parent_verify_yn", "email_verify_yn",
        ):
            if log_data.get(key) not in (None, ""):
                info[key] = log_data[key]

    install_root = get_install_root()
    exe_path = get_game_exe_path()
    info["install_root"] = install_root
    info["game_exe_found"] = os.path.exists(exe_path)
    if not info["game_exe_found"]:
        detected, trace = detect_install_root()
        if not detected:
            trace.append(t("path.detect_all_failed"))
        info["install_root_detected"] = detected
        info["detect_trace"] = trace
    return info
