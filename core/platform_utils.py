#!/usr/bin/env python3
"""Cross-platform utilities: Wine/Proton detection, CJK font lookup, and Lutris desktop icon helper.

Note: This module MUST remain strictly Python standard-library-only at top level
so it can be copied to ``linux_desktop_icon.py`` in release builds and executed
directly on Linux with the system ``python3`` (NOT through Wine).

    python3 linux_desktop_icon.py            # set up
    python3 linux_desktop_icon.py --dry-run  # only show what would change
    python3 linux_desktop_icon.py --remove   # undo the desktop entry / icon
"""
from __future__ import annotations

import argparse
import codecs
import ctypes
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
APP_DIR = _HERE if (_HERE / "assets").is_dir() else _HERE.parent
ASSETS = APP_DIR / "assets"
DEFAULT_GAMEID = "umu-cznlite"
DESKTOP_ID = "czn-lite"
HOME = Path.home()
XDG_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
XDG_DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share")
APPS_DIR = XDG_DATA / "applications"
HICOLOR = XDG_DATA / "icons" / "hicolor"
DESKTOP_FILE = APPS_DIR / f"{DESKTOP_ID}.desktop"
FLATPAK = HOME / ".var" / "app" / "net.lutris.Lutris"
LUTRIS_DIRS = [
    XDG_CONFIG / "lutris",
    XDG_DATA / "lutris",
    FLATPAK / "config" / "lutris",
    FLATPAK / "data" / "lutris",
]
UMU_ID_RE = re.compile(r"^umu-[\w]+$")

# ====================================================================
# Wine / Proton detection & UI CJK font resolution
# ====================================================================
UI_FONT_FAMILY = "CznUiFont"
_FONT_EXTS = (".ttf", ".otf", ".ttc", ".otc")
_FONT_NAME_PREFS = (
    "msyh.ttc", "msyh.ttf", "deng.ttf", "simhei.ttf",
    "notosanssc-regular", "notosanscjksc-regular", "notosanscjk-regular",
    "notosanscjk-vf", "sourcehansanssc-regular", "sourcehansanscn-regular",
    "sourcehansans-regular", "wqy-microhei", "wqy-zenhei",
    "droidsansfallbackfull", "droidsansfallback", "simsun.ttc", "msjh.ttc",
)


def is_wine() -> bool:
    try:
        return hasattr(ctypes.windll.ntdll, "wine_get_version")
    except Exception:
        return False


def is_admin() -> bool:
    """Return True if the current process holds Windows Administrator privileges."""
    if os.name != "nt":
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(args: list[str] | None = None) -> bool:
    """Relaunch the current executable/script via Windows UAC (`runas`)."""
    if os.name != "nt":
        return False
    extra = list(args or [])
    if getattr(sys, "frozen", False):
        exe = sys.executable
        params = subprocess.list2cmdline(extra)
        cwd = os.path.dirname(os.path.abspath(exe))
    else:
        exe = sys.executable
        script = os.path.abspath(sys.argv[0])
        params = subprocess.list2cmdline([script, *extra])
        cwd = os.path.dirname(script)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
        return int(rc) > 32
    except Exception:
        return False


def _font_rank(name: str):
    n = name.lower()
    if not n.endswith(_FONT_EXTS):
        return None
    for i, pref in enumerate(_FONT_NAME_PREFS):
        if n.startswith(pref):
            heavy = any(
                w in n
                for w in ("bold", "black", "light", "thin", "medium", "heavy", "mono", "serif")
            )
            return i * 2 + (1 if heavy else 0)
    return None


def _best_font_in(dirs, max_files: int = 20000):
    best = None
    seen = 0
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        for root, _dirs, files in os.walk(d):
            for f in files:
                seen += 1
                r = _font_rank(f)
                if r is not None and (best is None or r < best[0]):
                    best = (r, os.path.join(root, f))
                if seen > max_files:
                    break
        if best is not None and best[0] < 4:
            break
    return best[1] if best else None


def resolve_ui_font(
    base_dir: Path, custom_font: str = ""
) -> tuple[str, str | None, str | None, str | None]:
    """Return ``(font_family, font_path_or_none, note_or_none, missing_custom_path)``."""
    missing_custom = None
    custom = str(custom_font or "").strip()
    if custom:
        if os.path.isfile(custom):
            return UI_FONT_FAMILY, custom, "config ui.font_file", None
        missing_custom = custom
    local = base_dir / "assets" / "fonts"
    if local.is_dir():
        files = sorted(f for f in local.iterdir() if f.suffix.lower() in _FONT_EXTS)
        if files:
            ranked = sorted(
                files,
                key=lambda f: (_font_rank(f.name) is None, _font_rank(f.name) or 0),
            )
            return UI_FONT_FAMILY, str(ranked[0]), "assets/fonts", missing_custom
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    win_fonts = os.path.join(windir, "Fonts")
    wine = is_wine()
    if not wine and os.path.exists(os.path.join(win_fonts, "msyh.ttc")):
        return "Microsoft YaHei UI", None, "system (Microsoft YaHei UI)", missing_custom
    dirs = [win_fonts]
    if wine or os.name != "nt":
        z = "Z:" if os.name == "nt" else ""
        home = os.environ.get("HOME", "")
        linux_dirs = [
            "/run/host/fonts", "/run/host/local-fonts",
            "/run/host/user-fonts", "/run/host/usr/share/fonts",
            "/usr/share/fonts", "/usr/local/share/fonts",
        ]
        if home.startswith("/"):
            linux_dirs += [home + "/.local/share/fonts", home + "/.fonts"]
        dirs += [z + d.replace("/", os.sep) if z else d for d in linux_dirs]
    found = _best_font_in(dirs)
    if found:
        return UI_FONT_FAMILY, found, found, missing_custom
    return "Microsoft YaHei UI", None, None, missing_custom


# ---------------------------------------------------------------- tiny YAML
def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_content(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith("#")


def _find_key(lines, key, start, end, indent):
    """Index of `key:` at exactly `indent` within lines[start:end], or None."""
    pat = re.compile(r"^ {%d}%s:(\s|$)" % (indent, re.escape(key)))
    for i in range(start, end):
        if pat.match(lines[i]):
            return i
    return None


def _block_end(lines, key_idx):
    """End (exclusive) of the block that starts at lines[key_idx]."""
    base = _indent(lines[key_idx])
    i = key_idx + 1
    while i < len(lines):
        ln = lines[i]
        if _is_content(ln) and _indent(ln) <= base and not (
            _indent(ln) == base and ln.lstrip().startswith("- ")
        ):
            break
        i += 1
    return i


def _child_indent(lines, key_idx, end):
    for i in range(key_idx + 1, end):
        if _is_content(lines[i]):
            return _indent(lines[i])
    return _indent(lines[key_idx]) + 2


def _scalar(line: str) -> str:
    v = line.split(":", 1)[1].strip()
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return codecs.decode(v[1:-1].encode("ascii", "backslashreplace"), "unicode_escape")
    return v


def yaml_get(lines, *path):
    """Scalar at a nested key path, or None."""
    start, end, indent = 0, len(lines), 0
    idx = None
    for depth, key in enumerate(path):
        idx = _find_key(lines, key, start, end, indent)
        if idx is None:
            return None
        if depth < len(path) - 1:
            end = _block_end(lines, idx)
            start = idx + 1
            indent = _child_indent(lines, idx, end)
    return _scalar(lines[idx])


def _quote(v: str) -> str:
    return v if re.fullmatch(r"[A-Za-z0-9_.\-/]+", v) else "'" + v.replace("'", "''") + "'"


def yaml_set_env(lines, name, value):
    """Set system.env.<name> = value. Returns the new list of lines."""
    lines = list(lines)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    sys_i = _find_key(lines, "system", 0, len(lines), 0)
    if sys_i is None:
        return lines + ["system:\n", "  env:\n", f"    {name}: {_quote(value)}\n"]
    if _scalar(lines[sys_i]) not in ("", "{}"):
        raise ValueError("unexpected 'system:' format (inline mapping)")
    if _scalar(lines[sys_i]) == "{}":
        lines[sys_i] = "system:\n"
    sys_end = _block_end(lines, sys_i)
    ci = _child_indent(lines, sys_i, sys_end)
    env_i = _find_key(lines, "env", sys_i + 1, sys_end, ci)
    if env_i is None:
        lines[sys_i + 1:sys_i + 1] = [
            " " * ci + "env:\n",
            " " * (ci * 2) + f"{name}: {_quote(value)}\n",
        ]
        return lines
    inline = _scalar(lines[env_i])
    if inline not in ("", "{}"):
        raise ValueError("unexpected 'env:' format (inline mapping)")
    if inline == "{}":
        lines[env_i] = " " * ci + "env:\n"
    env_end = _block_end(lines, env_i)
    ei = _child_indent(lines, env_i, env_end)
    if ei <= ci:
        ei = ci * 2
    var_i = _find_key(lines, name, env_i + 1, env_end, ei)
    new = " " * ei + f"{name}: {_quote(value)}\n"
    if var_i is None:
        lines.insert(env_i + 1, new)
    else:
        lines[var_i] = new
    return lines


# ---------------------------------------------------------------- Lutris
def game_configs():
    seen = set()
    for base in LUTRIS_DIRS:
        d = base / "games"
        if d.is_dir():
            for f in sorted(d.glob("*.yml")):
                if f.resolve() not in seen:
                    seen.add(f.resolve())
                    yield f


def _resolve_exe(exe, lines):
    p = Path(os.path.expanduser(exe))
    if p.is_absolute():
        return p
    for key in ("working_dir", "prefix"):
        base = yaml_get(lines, "game", key)
        if base:
            cand = Path(os.path.expanduser(base)) / p
            if cand.exists():
                return cand
    return p


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def find_game():
    """[(config_file, lines)] of Lutris games whose exe is in APP_DIR."""
    hits = []
    for f in game_configs():
        try:
            lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
        except (OSError, UnicodeDecodeError):
            continue
        exe = yaml_get(lines, "game", "exe")
        if exe and _same_dir(_resolve_exe(exe, lines).parent, APP_DIR):
            hits.append((f, lines))
    return hits


def game_name(cfg: Path) -> str:
    return re.sub(r"-\d+$", "", cfg.stem)


def wine_version(lines, cfg: Path):
    v = yaml_get(lines, "wine", "version")
    if v:
        return v
    runner_cfg = cfg.parent.parent / "runners" / "wine.yml"
    try:
        return yaml_get(
            runner_cfg.read_text(encoding="utf-8").splitlines(True), "wine", "version"
        )
    except (OSError, UnicodeDecodeError):
        return None


def uses_proton(version) -> bool:
    if not version:
        return True
    v = version.lower()
    return "proton" in v or "umu" in v


# ---------------------------------------------------------------- icon
def icon_file(size: int) -> Path:
    return HICOLOR / f"{size}x{size}" / "apps" / f"{DESKTOP_ID}.png"


def _png_size(blob: bytes):
    if blob[:8] != b"\x89PNG\r\n\x1a\n" or blob[12:16] != b"IHDR":
        return None
    return struct.unpack(">2I", blob[16:24])


def extract_icon():
    png = ASSETS / "icon.png"
    if png.is_file():
        blob = png.read_bytes()
        wh = _png_size(blob)
        if wh and wh[0] == wh[1]:
            return wh[0], blob
    ico = ASSETS / "icon.ico"
    data = ico.read_bytes()
    _, typ, count = struct.unpack_from("<3H", data, 0)
    if typ != 1:
        raise ValueError(f"{ico} is not an icon file")
    best = None
    for i in range(count):
        w, h, _c, _r, _p, _b, size, off = struct.unpack_from("<4B2H2I", data, 6 + 16 * i)
        w, h = w or 256, h or 256
        blob = data[off:off + size]
        if blob.startswith(b"\x89PNG") and (best is None or w * h > best[0]):
            best = (w * h, w, blob)
    if best is None:
        raise ValueError(f"{ico} has no PNG-compressed image to use")
    return best[1], best[2]


def desktop_entry(wm_class: str, icon: Path) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=CZN Launcher Lite\n"
        "Comment=Window icon for CZN Launcher Lite (created by linux_desktop_icon.py)\n"
        f"Icon={icon}\n"
        "Exec=lutris\n"
        f"StartupWMClass={wm_class}\n"
        "NoDisplay=true\n"
        "Terminal=false\n"
    )


def refresh_caches():
    for cmd in (
        ["update-desktop-database", str(APPS_DIR)],
        ["gtk-update-icon-cache", "-q", "-t", str(HICOLOR)],
        ["kbuildsycoca6"],
        ["kbuildsycoca5"],
    ):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="show changes, write nothing")
    ap.add_argument(
        "--remove",
        action="store_true",
        help="delete the .desktop file and icon (GAMEID is left as is)",
    )
    ap.add_argument(
        "--gameid",
        default=DEFAULT_GAMEID,
        help=f"umu GAMEID to set (default {DEFAULT_GAMEID})",
    )
    ap.add_argument(
        "--wm-class",
        help="skip Lutris, use this WM_CLASS (see: xprop WM_CLASS)",
    )
    args = ap.parse_args()

    if os.name == "nt":
        print("[x] Run this on Linux with the system python3, not through Wine.")
        return 1

    if args.remove:
        for f in [DESKTOP_FILE, *sorted(HICOLOR.glob(f"*/apps/{DESKTOP_ID}.png"))]:
            if f.exists():
                print(f"[-] removing {f}")
                if not args.dry_run:
                    f.unlink()
        if not args.dry_run:
            refresh_caches()
        return 0

    if not UMU_ID_RE.match(args.gameid) or args.gameid == "umu-default":
        print(f"[x] --gameid must look like umu-<letters/digits>, got {args.gameid!r}")
        return 1

    wm_class = args.wm_class
    if not wm_class:
        hits = find_game()
        if not hits:
            print(f"[x] No Lutris game found whose executable is in:\n      {APP_DIR}")
            print("    Searched: " + ", ".join(str(d / "games") for d in LUTRIS_DIRS))
            print(
                "    Add the launcher to Lutris first, or pass --wm-class "
                "(get it from: xprop WM_CLASS)."
            )
            return 1
        if len(hits) > 1:
            print("[!] Several Lutris games point into this folder; updating all of them:")
        for cfg, lines in hits:
            version = wine_version(lines, cfg)
            print(f"[+] Lutris game: {game_name(cfg)}  ({cfg})")
            print(f"    Wine version: {version or '(default)'}")
            if not uses_proton(version):
                wm_class = wm_class or "flet.exe"
                print("    Plain Wine (not Proton): window class is 'flet.exe', GAMEID not needed.")
                continue
            current = yaml_get(lines, "system", "env", "GAMEID")
            if current and UMU_ID_RE.match(current) and current != "umu-default":
                gameid = current
                print(f"    GAMEID already set: {current} (kept)")
            else:
                gameid = args.gameid
                print(f"    GAMEID: {current or '(unset -> umu-default)'} -> {gameid}")
                try:
                    new = yaml_set_env(lines, "GAMEID", gameid)
                except ValueError as e:
                    print(f"[x] Could not edit {cfg}: {e}")
                    print(
                        f"    Set it by hand: Configure -> System options -> "
                        f"Environment variables: GAMEID = {gameid}"
                    )
                    return 1
                if not args.dry_run:
                    shutil.copy2(cfg, cfg.with_name(cfg.name + ".bak"))
                    tmp = cfg.with_name(cfg.name + ".tmp")
                    tmp.write_text("".join(new), encoding="utf-8")
                    os.replace(tmp, cfg)
                    print(f"    saved (backup: {cfg.name}.bak)")
            wm_class = wm_class or f"steam_app_{gameid[gameid.find('-') + 1:]}"

    print(f"[+] window class: {wm_class}")
    try:
        size, icon_bytes = extract_icon()
        icon = icon_file(size)
    except (OSError, ValueError, struct.error) as e:
        print(f"[x] Could not read the icon from {ASSETS}: {e}")
        return 1
    print(f"[+] icon ({size} px) -> {icon}")
    print(f"[+] desktop entry -> {DESKTOP_FILE}")
    if args.dry_run:
        print("\n(dry run: nothing written)")
        print(desktop_entry(wm_class, icon))
        return 0
    for old in HICOLOR.glob(f"*/apps/{DESKTOP_ID}.png"):
        if old != icon:
            old.unlink()
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(icon_bytes)
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    DESKTOP_FILE.write_text(desktop_entry(wm_class, icon), encoding="utf-8")
    refresh_caches()
    print("\nDone. Restart the launcher from Lutris (if the Lutris configure dialog for")
    print("this game is open, close it without saving). Check with:  xprop WM_CLASS")
    print(f'It should print: "{wm_class}", "{wm_class}"')
    print("On KDE, if the old icon is still cached, log out and back in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
