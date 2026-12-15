# -*- coding: utf-8 -*-
"""Named pipe server, REQUIRED_INFO/env assembly, pre-launch modloader hook, and game process launch."""
from __future__ import annotations

import argparse
import base64
import ctypes
import json
import os
import struct
import subprocess
import threading
import time
import types
import uuid
from typing import Callable

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA

import modloader
from core import config, events, i18n, paths
from core.i18n import lazy, t
from launcher import auth as auth_mod
from launcher import game


def _b64_any(text: str) -> bytes:
    """Support both PEM and raw base64 public key formats."""
    text = text.strip()
    if "-----BEGIN" in text:
        return RSA.import_key(text).export_key("DER")
    return base64.b64decode(text.replace("\n", "").replace("\r", ""))


class PipeServer(threading.Thread):
    """Named pipe server handling STOVE handshake 1000 -> 2000 -> 2001 and 1001 heartbeat."""

    AES_KEY_TEXT = "0123456789abcdef0123456789abcdef"

    def __init__(self, required_info: dict):
        super().__init__(daemon=True)
        self.info = required_info
        self.aes_key_text = self.AES_KEY_TEXT
        self.aes_key = self.aes_key_text.encode("ascii")
        self.aes_iv = self.aes_key[:16]
        self.game_pubkey = None
        self.game_pid = None
        self.running = True
        self.handshake_done = threading.Event()
        self.frames = []
        self._pipe_handle = None
        self._watchdog_thread = None
        self._watchdog_stop = threading.Event()
        self._pipe_dup = None

    def run(self):
        self.serve()

    def serve(self):
        import pywintypes
        import win32file
        import win32pipe

        pipe_name = game.get_pipe_name()
        security = pywintypes.SECURITY_ATTRIBUTES()
        security.SetSecurityDescriptorDacl(True, None, False)
        handle = win32pipe.CreateNamedPipe(
            pipe_name,
            win32pipe.PIPE_ACCESS_DUPLEX,
            win32pipe.PIPE_TYPE_MESSAGE
            | win32pipe.PIPE_READMODE_MESSAGE
            | win32pipe.PIPE_WAIT,
            255,
            65536,
            65536,
            5000,
            security,
        )
        self._pipe_handle = handle
        self._pipe_dup = self._dup_handle(handle)
        print(t("pipe.listening", pipe=pipe_name))
        while self.running:
            try:
                win32pipe.ConnectNamedPipe(handle, None)
            except Exception:
                break
            if not self.running:
                break
            try:
                while self.running:
                    frame = self._read_frame(handle)
                    if frame is None:
                        break
                    packet, payload = frame
                    if packet == 1000:
                        self._handle_1000(handle, payload)
                    elif packet == 1001:
                        pass
                    else:
                        print(t("pipe.unknown_pkt", packet=packet))
            except Exception as e:
                print(t("pipe.session_err", err=e))
            try:
                self.handshake_done.clear()
                self.game_pid = None
                win32pipe.DisconnectNamedPipe(handle)
            except Exception:
                pass
        try:
            win32file.CloseHandle(handle)
        except Exception:
            pass
        self._pipe_handle = None

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        try:
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            try:
                code = ctypes.c_ulong()
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == 259
                return True
            finally:
                k32.CloseHandle(h)
        except Exception:
            return True

    def _dup_handle(self, handle):
        try:
            k32 = ctypes.windll.kernel32
            k32.DuplicateHandle.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32,
            ]
            dup = ctypes.c_void_p()
            cur = k32.GetCurrentProcess()
            ok = k32.DuplicateHandle(
                cur, ctypes.c_void_p(int(handle)), cur, ctypes.byref(dup), 0, False, 2
            )
            return dup.value if ok else None
        except Exception:
            return None

    def _watch_game_pid(self):
        while not self._watchdog_stop.wait(3):
            pid = self.game_pid
            if not pid:
                return
            if not self._pid_alive(int(pid)):
                print(t("pipe.game_exited_log", pid=pid))
                events.record("pipe", event=lazy("pipe.game_exited_ev"), pid=pid)
                self.handshake_done.clear()
                self.game_pid = None
                try:
                    if self._pipe_dup is not None:
                        k32 = ctypes.windll.kernel32
                        k32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                        k32.CancelIoEx(ctypes.c_void_p(self._pipe_dup), None)
                except Exception:
                    pass
                return

    def stop(self):
        pipe_name = game.get_pipe_name()
        self.running = False
        self._watchdog_stop.set()
        t_wd = self._watchdog_thread
        if t_wd and t_wd.is_alive():
            t_wd.join(4)
        try:
            if self._pipe_dup is not None:
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self._pipe_dup))
        except Exception:
            pass
        self._pipe_dup = None

        def _wake():
            try:
                import win32file

                handle = win32file.CreateFile(
                    pipe_name, 0, 0, None, win32file.OPEN_EXISTING, 0, None
                )
                win32file.CloseHandle(handle)
            except Exception:
                pass

        threading.Thread(target=_wake, daemon=True).start()

    def _read_frame(self, handle):
        import win32file

        try:
            _, raw = win32file.ReadFile(handle, 65536)
        except Exception:
            return None
        if not raw:
            return None
        self.frames.append(("recv", len(raw), raw[:64]))
        if len(raw) >= 4 and raw[4:5] in (b"{", b"["):
            total, packet = struct.unpack("<HH", raw[:4])
            json_len = total - 4 if 4 <= total <= len(raw) else len(raw) - 4
            return packet, raw[4:4 + json_len]
        if raw[:1] in (b"{", b"["):
            try:
                data = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                data = {}
            if "publicKey" in data:
                return 1000, raw
            if "code" in data and "message" in data:
                return 1001, raw
            return 9999, raw
        self.frames.append(("recv_unknown", raw[:64].hex()))
        return None

    def _write_frame(self, handle, packet_id: int, payload: bytes):
        import win32file

        frame = struct.pack("<HH", len(payload) + 4, packet_id) + payload
        win32file.WriteFile(handle, frame)
        self.frames.append(("send", packet_id, payload[:200]))

    @staticmethod
    def _envelope(code: int, message: str, value) -> bytes:
        return json.dumps(
            {"code": code, "message": message, "value": value},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()

    def _handle_1000(self, handle, payload: bytes):
        print(t("pipe.got_1000", size=len(payload)))
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = payload.decode("utf-16-le")
            except Exception:
                text = payload.decode("utf-8", "replace")
        print(t("pipe.1000_content", text=text[:200]))
        data = json.loads(text)
        value = data.get("value") if isinstance(data.get("value"), dict) else {}
        self.game_pubkey = (
            value.get("publicKey")
            or data.get("publicKey")
            or value.get("public_key")
            or ""
        )
        self.game_pid = value.get("pid")
        if not self.game_pubkey:
            print(t("pipe.no_pubkey", keys=list(value.keys())))
            return
        print(t("pipe.pubkey_ok", length=len(self.game_pubkey)))

        public_key = RSA.import_key(_b64_any(self.game_pubkey))
        aes_json = json.dumps(
            {"aesKey": self.aes_key_text}, separators=(",", ":")
        ).encode("ascii")
        cipher = PKCS1_v1_5.new(public_key).encrypt(aes_json)
        encoded = base64.b64encode(cipher).decode()
        wrapped = "\\n".join(
            encoded[i:i + 72] for i in range(0, len(encoded), 72)
        ) + "\\n"
        self._write_frame(handle, 2000, self._envelope(0, "Success", wrapped))

        time.sleep(0.02)

        plain = json.dumps(
            self.info, ensure_ascii=False, separators=(",", ":")
        ).encode()
        pad = 16 - len(plain) % 16
        plain += bytes([pad]) * pad
        encrypted = AES.new(self.aes_key, AES.MODE_CBC, self.aes_iv).encrypt(plain)
        self._write_frame(
            handle, 2001, self._envelope(0, "Success", encrypted.hex().upper())
        )
        self.handshake_done.set()
        t_wd = self._watchdog_thread
        if not (t_wd and t_wd.is_alive()):
            self._watchdog_thread = threading.Thread(
                target=self._watch_game_pid, daemon=True, name="pipesrv-watchdog"
            )
            self._watchdog_thread.start()
        print(t("pipe.handshake_done"))


def build_env(auth, gds: dict) -> dict[str, str]:
    """Assemble the 31 environment variables required by the game process."""
    game_access = getattr(auth, "game_access_token", None)
    game_refresh = getattr(auth, "game_refresh_token", None)
    game_member_no = getattr(auth, "game_member_no", None)
    game_guid = getattr(auth, "game_guid", None)
    game_nickname = getattr(auth, "game_nickname", None)

    raw_expire = (
        str(getattr(auth, "game_expire_in", None) or "")
        or str(getattr(auth, "expire_in", None) or "")
        or "21599"
    )
    expire_value = int(raw_expire) if raw_expire.isdigit() else 21599
    expire_seconds = (
        str(expire_value // 1000) if expire_value > 100000 else str(expire_value)
    )
    expire_millis = (
        str(expire_value) if expire_value > 100000 else str(expire_value * 1000)
    )

    return {
        "StoveLauncherData": "FromEnvironment",
        "access_token": game_access or auth.launcher_access,
        "refresh_token": game_refresh or auth.launcher_refresh,
        "game_id": game.get_game_id(),
        "game_no": game.get_game_no(),
        "market_game_id": game.get_market_game_id(),
        "member_no": game_member_no or auth.member_no or "",
        "member_nickname": game_nickname or getattr(auth, "nickname", None) or "",
        "guid": game_guid or auth.guid or "",
        "account_type": "11",
        "country_cd": getattr(auth, "country_cd", None) or gds.get("country_cd", "JP"),
        "language": "zh-cn",
        "game_type": "ONLINE",
        "service_protocol": "shortcut",
        "gds_isdefault_yn": "n",
        "gds_nation": gds.get("nation", "JP"),
        "gds_regulation": gds.get("regulation", "ETC"),
        "gds_timezone": gds.get("timezone", "Asia/Tokyo"),
        "gds_utcoffset": str(gds.get("utc_offset", 540)),
        "store_opt": "STOVE",
        "ref_session_id": str(uuid.uuid4()),
        "ref_source_type": "stove_launcher",
        "expire_in": expire_seconds,
        "expires_in": expire_millis,
        "dlc_list": "",
        "cafe_key": "",
        "power_save_yn": "n",
        "streaming_yn": "n",
        "studio_game_yn": "n",
        "uuid": "",
    }


class _SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("fMask", ctypes.c_ulong),
        ("hwnd", ctypes.c_void_p),
        ("lpVerb", ctypes.c_wchar_p),
        ("lpFile", ctypes.c_wchar_p),
        ("lpParameters", ctypes.c_wchar_p),
        ("lpDirectory", ctypes.c_wchar_p),
        ("nShow", ctypes.c_int),
        ("hInstApp", ctypes.c_void_p),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", ctypes.c_void_p),
        ("hkeyClass", ctypes.c_ulong),
        ("dwHotKey", ctypes.c_ulong),
        ("hIconOrMonitor", ctypes.c_void_p),
        ("hProcess", ctypes.c_void_p),
    ]


def get_use_ucldr() -> bool:
    return config.get_bool("modloader", "use_ucldr", default=False)


def run_pre_launch(
    log: Callable[[str], None] | None = None,
    use_ucldr: bool | None = None,
) -> bool:
    """Invoke modloader pre-launch hook before starting the game."""
    resolved_ucldr = get_use_ucldr() if use_ucldr is None else bool(use_ucldr)
    return bool(
        modloader.pre_launch(
            game.get_install_root(),
            game.get_game_exe_path(),
            log=log,
            use_ucldr=resolved_ucldr,
        )
    )


def launch_with_pipeline(
    env: dict,
    wait_seconds: int = 12,
    log: Callable[[str], None] | None = None,
    use_ucldr: bool | None = None,
) -> bool:
    """Run modloader pre_launch hook then start the game executable."""
    resolved_ucldr = get_use_ucldr() if use_ucldr is None else bool(use_ucldr)
    if not run_pre_launch(log=log, use_ucldr=resolved_ucldr):
        return False
    return launch_game(env, wait_seconds=wait_seconds, use_ucldr=resolved_ucldr)


def _launch_via_shellexec(
    file_path: str,
    parameters: str | None,
    working_dir: str | None,
    verb: str = "open",
    wait_seconds: int = 12,
) -> tuple[bool, int, object]:
    sei = _SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x40
    sei.lpVerb = verb
    sei.lpFile = file_path
    sei.lpParameters = parameters
    sei.lpDirectory = working_dir
    sei.nShow = 1

    outcome: dict = {}

    def _try():
        ok_exec = ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei))
        outcome["done"] = True
        outcome["ok"] = bool(ok_exec and sei.hProcess)
        outcome["error"] = 0 if ok_exec else ctypes.GetLastError()

    worker = threading.Thread(target=_try, daemon=True)
    worker.start()
    worker.join(wait_seconds)
    return bool(outcome.get("done")), int(outcome.get("error", 0)), (sei.hProcess if outcome.get("ok") else None)


def launch_game(
    env: dict,
    wait_seconds: int = 12,
    use_ucldr: bool | None = None,
) -> bool:
    """Launch the game (either via ucldr loader or directly)."""
    install_root = game.get_install_root()
    game_exe_path = game.get_game_exe_path()
    game_exe_rel = game.get_game_exe_rel()
    resolved_ucldr = get_use_ucldr() if use_ucldr is None else bool(use_ucldr)

    ok, detail = game.game_exe_probe(install_root)
    if not ok:
        print(t("launch.cannot_launch", exe=game.game_exe_name()))
        print("    install_root = %r" % install_root)
        print(t("launch.expected_exe", exe=game.game_exe_name(), detail=detail))
        if install_root:
            print(t("launch.dir_exists", exists=os.path.isdir(install_root)))
            print(t("launch.bin_exists", exists=os.path.isdir(os.path.join(install_root, "bin"))))
        else:
            print(t("launch.set_root_hint"))
        return False

    if resolved_ucldr:
        ucldr_ok, ucldr_path = game.ucldr_exe_probe(install_root)
        if not ucldr_ok:
            print(t("launch.ucldr_missing", exe=ucldr_path))
            return False
        for key, value in env.items():
            if value is not None:
                os.environ[key] = str(value)
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        breakaway = 0x01000000
        try:
            proc = subprocess.Popen(
                [ucldr_path, game_exe_rel],
                cwd=install_root or None,
                creationflags=flags | breakaway,
                close_fds=True,
            )
            print(t("launch.ucldr_ok", pid=proc.pid))
            return True
        except OSError as exc:
            if getattr(exc, "winerror", None) == 740:
                done, err_code, h_proc = _launch_via_shellexec(
                    ucldr_path, game_exe_rel, install_root or None, verb="runas", wait_seconds=wait_seconds
                )
                if done and h_proc:
                    print(t("launch.uac_fallback"))
                    return True
                print(t("launch.failed_detail", err=f"WinError 740 / runas={err_code}", file=ucldr_path, dir=install_root))
                return False
            proc = subprocess.Popen(
                [ucldr_path, game_exe_rel],
                cwd=install_root or None,
                creationflags=flags,
                close_fds=True,
            )
            print(t("launch.ucldr_ok", pid=proc.pid))
            return True

    for key, value in env.items():
        if value is not None:
            os.environ[key] = str(value)

    done, err_code, h_proc = _launch_via_shellexec(
        game_exe_path, None, install_root or None, verb="open", wait_seconds=wait_seconds
    )
    if done:
        if h_proc:
            print(t("launch.shellexec_ok", handle=h_proc))
            return True
        if err_code == 740:
            done_uac, err_uac, h_uac = _launch_via_shellexec(
                game_exe_path, None, install_root or None, verb="runas", wait_seconds=wait_seconds
            )
            if done_uac and h_uac:
                print(t("launch.uac_fallback"))
                return True
            err_code = err_uac
        print(t("launch.shellexec_err", code=err_code))
    else:
        print(t("launch.shellexec_timeout", seconds=wait_seconds))

    listing = (
        subprocess.run(
            ["tasklist"],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        .stdout.decode("utf-8", errors="replace")
        .lower()
    )
    probe = os.path.basename(game_exe_rel).lower()
    if probe in listing:
        print(t("launch.already_running", exe=probe))
        return True

    try:
        process = subprocess.Popen([game_exe_path], cwd=install_root or None)
        print(t("launch.createproc_ok", pid=process.pid))
        return True
    except OSError as e:
        if getattr(e, "winerror", None) == 740:
            done_uac, _err_uac, h_uac = _launch_via_shellexec(
                game_exe_path, None, install_root or None, verb="runas", wait_seconds=wait_seconds
            )
            if done_uac and h_uac:
                print(t("launch.uac_fallback"))
                return True
        print(t("launch.failed_detail", err=e, file=game_exe_path, dir=install_root))
        return False
    except Exception as e:
        print(t("launch.failed_detail", err=e, file=game_exe_path, dir=install_root))
        return False


def launch_game_capture_stdout(env: dict, out_path: str | None = None):
    install_root = game.get_install_root()
    game_exe_path = game.get_game_exe_path()
    for key, value in env.items():
        if value is not None:
            os.environ[key] = str(value)
    out_path = out_path or str(paths.app_dir() / "game_stdout.log")
    log = open(out_path, "wb")
    print(t("launch.diag_stdout", path=out_path))
    process = subprocess.Popen(
        [game_exe_path],
        cwd=install_root or None,
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
    )
    print(t("launch.main_pid", pid=process.pid))
    return process


def build_required_info(auth) -> dict:
    """Build the 39-field REQUIRED_INFO payload for pipe frame 2001."""
    gds_info = auth_mod.get_gds_info()
    game_access = getattr(auth, "game_access_token", None)
    game_refresh = getattr(auth, "game_refresh_token", None)
    game_guid = getattr(auth, "game_guid", None)
    game_member_no = getattr(auth, "game_member_no", None)
    game_nickname = getattr(auth, "game_nickname", None)
    game_expire_in = getattr(auth, "game_expire_in", None)

    if not game_access:
        print(t("launch.no_game_token_warn"))

    member_no = game_member_no or auth.member_no or "0"
    nickname = game_nickname or getattr(auth, "nickname", None) or ""
    guid = game_guid or auth.guid or ""

    def member_field(key, default):
        game_member = getattr(auth, "game_member", None) or {}
        if isinstance(game_member, dict) and game_member.get(key) is not None:
            return game_member.get(key)
        value = getattr(auth, key, None)
        return value if value is not None else default

    def yes_no(value, default="n"):
        if value is None:
            return default
        text = str(value).strip().lower()
        if text in ("y", "yes", "true", "1"):
            return "y"
        if text in ("n", "no", "false", "0"):
            return "n"
        return default

    expire_seconds, expire_millis = None, None
    for candidate in (game_expire_in, getattr(auth, "expire_in", None)):
        if candidate and str(candidate).isdigit():
            value = int(candidate)
            if value > 100000:
                expire_seconds, expire_millis = str(value // 1000), str(value)
            else:
                expire_seconds, expire_millis = str(value), str(value * 1000)
            break
    expire_seconds = expire_seconds or "21599"
    expire_millis = expire_millis or str(int(expire_seconds) * 1000)
    expire_time_ms = str(int(time.time() * 1000) + int(expire_millis))

    provider_cd = getattr(auth, "required_provider_cd", None) or "SO"

    return {
        "caller_id": auth_mod.get_caller_id(),
        "game_id": game.get_game_id(),
        "market_game_id": game.get_market_game_id(),
        "env": "live",
        "game_type": "ONLINE",
        "heartbeat_interval": "300",
        "playtime_interval": "1800",
        "playtime_retry_interval": "300",
        "exit_when_launcher_yn": "y",
        "ref_session_id": str(uuid.uuid4()),
        "ref_source_type": "stove_launcher",
        "uuid": "",
        "service_protocol": "shortcut",
        "studio_game_yn": "n",
        "gds_isdefault_yn": "n",
        "gds_nation": gds_info["nation"],
        "gds_regulation": gds_info["regulation"],
        "gds_timezone": gds_info["timezone"],
        "gds_utcoffset": str(gds_info["utc_offset"]),
        "language": "zh-cn",
        "gds_language": "en",
        "access_token": game_access or auth.launcher_access,
        "refresh_token": game_refresh or auth.launcher_refresh,
        "expire_in": expire_seconds,
        "expires_in": expire_millis,
        "expire_time": expire_time_ms,
        "account_type": "11",
        "guid": guid,
        "cloud_saving_path": "",
        "provider_cd": str(provider_cd),
        "country_cd": member_field("country_cd", "JP"),
        "member_no": str(member_no),
        "member_nickname": nickname or "0",
        "person_verify_yn": yes_no(member_field("person_verify_yn", None), "n"),
        "parent_verify_yn": yes_no(member_field("parent_verify_yn", None), "n"),
        "email_verify_yn": yes_no(member_field("email_verify_yn", None), "y"),
        "reg_dt": str(member_field("reg_dt", "") or ""),
        "birth_dt": str(member_field("birth_dt", "") or ""),
        "streaming_yn": "n",
    }


RI_MUST_HAVE = [
    "expire_in", "expire_time", "heartbeat_interval",
    "playtime_interval", "playtime_retry_interval",
    "access_token", "refresh_token", "guid", "market_game_id",
    "member_no", "game_type", "reg_dt", "birth_dt",
]
RI_NUMERIC = [
    "expire_time", "member_no", "gds_utcoffset", "account_type",
    "heartbeat_interval", "playtime_interval", "playtime_retry_interval",
]
RI_PROTOCOL_KEYS = set(RI_MUST_HAVE) | {
    "caller_id", "game_id", "env", "exit_when_launcher_yn", "ref_session_id",
    "ref_source_type", "uuid", "service_protocol", "studio_game_yn",
    "dlc_list", "gds_isdefault_yn", "gds_nation", "gds_regulation",
    "gds_timezone", "gds_utcoffset", "language", "gds_language",
    "expire_in", "expires_in", "account_type", "cloud_saving_path",
    "provider_cd", "country_cd", "member_nickname", "person_verify_yn",
    "parent_verify_yn", "email_verify_yn", "reg_dt", "birth_dt",
    "streaming_yn",
}


def validate_required_info(info: dict) -> None:
    for key in RI_MUST_HAVE:
        value = info.get(key)
        assert value, t("ri.missing_field", key=key)
    for key in RI_NUMERIC:
        value = str(info.get(key) or "")
        assert value.lstrip("-").isdigit(), t("ri.not_numeric", key=key, value=value)
    for key in info:
        if key not in RI_PROTOCOL_KEYS:
            print(t("ri.unknown_field", key=key))


def dry_run():
    print(t("cli.dryrun_banner"))
    fake_auth = types.SimpleNamespace(
        launcher_access="FAKE_LAUNCHER_" + "x" * 280,
        launcher_refresh="FAKE_REFRESH_" + "y" * 280,
        member_no="100000001",
        guid="100000002",
        nickname="DemoUser",
        user_id="100000002",
        expire_in="21599",
        provider_cd=0,
        country_cd="JP",
        person_verify_yn="y",
        email_verify_yn="y",
        cafe_key="",
        game_access_token="FAKE_GAME_" + "z" * 360,
        game_refresh_token="FAKE_GAME_REFRESH_" + "w" * 340,
        game_member_no="100000001",
        game_guid="100000002",
        game_nickname="DemoUser",
        game_expire_in="21599",
        game_cafe_key="",
        game_provider_cd=0,
        game_account_type="11",
        game_member={
            "reg_dt": "1700000000000",
            "birth_dt": "946684800000",
            "member_nickname": "DemoUser",
            "country_cd": "JP",
            "person_verify_yn": "n",
            "parent_verify_yn": "n",
            "email_verify_yn": "y",
        },
        reg_dt="",
        birth_dt="",
    )

    env = build_env(fake_auth, {})
    assert len(env) >= 29, len(env)
    assert env["access_token"].startswith("FAKE_GAME_")
    print(t("cli.dryrun_env_ok", count=len(env)))
    assert game.machine_guid() or os.name != "nt", t("cli.dryrun_mguid_err")
    print("[+] MachineGuid = %s" % (game.machine_guid() or t("cli.not_windows")))

    required = build_required_info(fake_auth)
    validate_required_info(required)
    assert required["access_token"].startswith("FAKE_GAME_")
    print(t("cli.dryrun_ri_ok", count=len(required)))

    server = PipeServer(required)
    server.start()
    time.sleep(0.3)

    import win32file

    pair = RSA.generate(2048)
    public_b64 = base64.b64encode(pair.publickey().export_key("DER")).decode()
    handle = win32file.CreateFile(
        game.get_pipe_name(),
        win32file.GENERIC_READ | win32file.GENERIC_WRITE,
        0,
        None,
        win32file.OPEN_EXISTING,
        0,
        None,
    )

    def send(packet, payload):
        win32file.WriteFile(handle, struct.pack("<HH", len(payload) + 4, packet) + payload)

    def recv():
        buffer = b""
        while len(buffer) < 4:
            _, chunk = win32file.ReadFile(handle, 65536)
            buffer += chunk
        total, packet = struct.unpack("<HH", buffer[:4])
        while len(buffer) < total:
            _, chunk = win32file.ReadFile(handle, 65536)
            if not chunk:
                break
            buffer += chunk
        return packet, buffer[4:total]

    send(
        1000,
        json.dumps(
            {"code": 0, "message": "Success", "publicKey": public_b64, "pid": os.getpid()}
        ).encode(),
    )
    packet, payload = recv()
    assert packet == 2000
    value = json.loads(payload.decode())["value"]
    cipher_b64 = value.replace("\\n", "")
    key_json = PKCS1_v1_5.new(pair).decrypt(base64.b64decode(cipher_b64), b"FAIL")
    key_text = json.loads(key_json.decode("ascii"))["aesKey"]
    assert len(key_text) >= 32, t("cli.dryrun_aes_err")
    aes_key = key_text.encode("ascii")[:32]
    aes_iv = key_text.encode("ascii")[:16]
    packet, payload = recv()
    assert packet == 2001
    plain = AES.new(aes_key, AES.MODE_CBC, aes_iv).decrypt(
        bytes.fromhex(json.loads(payload.decode())["value"])
    )
    info = json.loads(plain[:-plain[-1]].decode())
    assert info["access_token"] == fake_auth.game_access_token
    validate_required_info(info)
    win32file.CloseHandle(handle)
    server.running = False
    print(t("cli.dryrun_pipe_ok"))
    install_root = game.get_install_root()
    game_exe_path = game.get_game_exe_path()
    print(t("cli.dryrun_shellexec", file=game_exe_path, dir=install_root))
    print(
        t(
            "cli.dryrun_exe_exists",
            exe=game.game_exe_name(),
            exists=os.path.exists(game_exe_path),
        )
    )
    print("=== DRY RUN PASS ===")


def cli_main(argv=None):
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=("auto", "zh", "en"))
    pre_args, _ = pre.parse_known_args(argv)
    if pre_args.lang:
        i18n.set_language(pre_args.lang)

    parser = argparse.ArgumentParser(description=t("cli.desc"))
    parser.add_argument("--cli", action="store_true", help="Run in console mode")
    parser.add_argument("--keepalive-only", action="store_true", help=t("cli.arg_keepalive"))
    parser.add_argument("--dry-run", action="store_true", help=t("cli.arg_dryrun"))
    parser.add_argument("--offline", action="store_true", help=t("cli.arg_offline"))
    parser.add_argument("--no-launch", action="store_true", help=t("cli.arg_nolaunch"))
    parser.add_argument("--guid", help=t("cli.arg_guid"))
    parser.add_argument("--capture-stdout", action="store_true", help=t("cli.arg_capture"))
    parser.add_argument("--lang", choices=("auto", "zh", "en"), help=t("cli.arg_lang"))
    args = parser.parse_args(argv)
    if args.lang:
        i18n.set_language(args.lang)

    if args.dry_run:
        dry_run()
        return

    auth = auth_mod.StoveAuth()
    if args.offline:
        auth.load(offline=True)
        args.no_launch = True
        print(t("cli.offline_mode"))
    elif not auth.load():
        print(t("cli.no_creds_qr"))
        qr = auth.qr_create()
        image = base64.b64decode(qr["image"])
        qr_file = paths.qr_file()
        try:
            qr_file.write_bytes(image)
            print(t("cli.qr_saved", path=qr_file, size=len(image)))
            print(t("cli.qr_url", url=qr.get("url", "")))
            os.startfile(str(qr_file))
            session = qr["session"]
            while True:
                time.sleep(2)
                status = auth.qr_status(session).get("value", {}).get("status")
                print("[qr] %s" % status)
                if status == "success":
                    auth.signin_qr(session)
                    break
                if status in ("expired", "close"):
                    print(
                        t(
                            "cli.qr_regenerating",
                            reason=auth_mod.qr_status_label(status),
                        )
                    )
                    qr = auth.qr_create()
                    qr_file.write_bytes(base64.b64decode(qr["image"]))
                    os.startfile(str(qr_file))
                    session = qr["session"]
        finally:
            if qr_file.exists():
                qr_file.unlink()
                print(t("cli.qr_cleaned", path=qr_file))
        auth.save()
        print(
            t(
                "cli.login_ok",
                member_no=auth.member_no,
                guid=auth.guid,
                nickname=auth.nickname,
            )
        )
    else:
        print(t("gui.log.silent_renew_ok"))

    if not args.offline:
        print(t("cli.exchanging_token"))
        token = auth.game_token()
        if token:
            auth.apply_game_token(token)
        else:
            print(t("cli.exchange_failed"))

    auth.resolve_guid(explicit=args.guid)
    auth.import_member_fields_from_official_log()
    auth.save()

    required = build_required_info(auth)
    validate_required_info(required)
    print(t("cli.ri_ok", count=len(required)))
    print(
        t(
            "cli.ri_summary",
            guid=required["guid"],
            member_no=required["member_no"],
            provider_cd=required["provider_cd"],
            length=len(str(required["access_token"])),
        )
    )

    env = build_env(auth, {})
    print(t("cli.env_ok", count=len(env)))

    if args.keepalive_only:
        if args.offline:
            print(t("cli.keepalive_offline_err"))
            return
        print(t("cli.keepalive_only"))
        server = PipeServer(required)
        server.start()
        print(t("cli.pipe_keepalive_wait"))
        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            print(t("cli.exit"))
        return

    if args.offline or args.no_launch:
        print(t("cli.stop_before_launch"))
        return

    server = PipeServer(required)
    server.start()
    print(t("cli.launching_in_3s"))
    time.sleep(3)
    if args.capture_stdout:
        run_pre_launch()
        launch_game_capture_stdout(env)
    elif launch_with_pipeline(env):
        print(t("cli.game_launched"))
    else:
        print(t("cli.launch_failed"))
        return
    print(t("cli.main_keepalive_wait"))
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        print(t("cli.exit"))
