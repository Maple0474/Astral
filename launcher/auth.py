# -*- coding: utf-8 -*-
"""STOVE authentication: QR login, password login, silent token renewal, and state persistence."""
from __future__ import annotations

import http.server
import json
import os
import re
import secrets
import socketserver
import threading
import time
import uuid
import webbrowser
import winreg
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from Crypto.Cipher import AES
from curl_cffi import CurlHttpVersion, requests

from core import config, events, paths
from core.i18n import t
from launcher import game

CONNECT_TIMEOUT = 10
READ_TIMEOUT = 20

_DEFAULT_GDS = {
    "is_default": False,
    "nation": "JP",
    "regulation": "ETC",
    "timezone": "Asia/Tokyo",
    "utc_offset": 540,
    "lang": "en",
}

PINE_ENCRYPT_KEY = "5d41037aadbc92a755ee6b86257d5ee9"


def get_api_base() -> str:
    return str(config.get("launcher", "platform", "api_base", default="https://s-api.onstove.com") or "https://s-api.onstove.com")


def get_api() -> str:
    return str(config.get("launcher", "platform", "api", default="https://api.onstove.com") or "https://api.onstove.com")


def get_client_id() -> str:
    return str(
        config.get(
            "launcher",
            "platform",
            "client_id",
            default="5faa0926311687ccc34a598d9640a48909a86a0e93afdf586ab088a3d01a93d3",
        )
        or "5faa0926311687ccc34a598d9640a48909a86a0e93afdf586ab088a3d01a93d3"
    )


def get_caller_id() -> str:
    return str(
        config.get("launcher", "platform", "caller_id", default="STOVE_LAUNCHER_VER.3.2.28.733")
        or "STOVE_LAUNCHER_VER.3.2.28.733"
    )


def get_gds_info() -> dict:
    cfg = config.get("launcher", "gds", default=None)
    return dict(cfg) if isinstance(cfg, dict) and cfg else dict(_DEFAULT_GDS)


def get_state_file() -> Path:
    override = config.get("launcher", "state_file", default=None)
    return paths.state_file(override)


def migrate_legacy_state() -> None:
    """Copy legacy ~/.czn-lite/state.json into current state_file once if missing."""
    try:
        sf = get_state_file()
        if sf.exists():
            return
        legacy = Path.home() / ".czn-lite" / "state.json"
        if legacy.exists():
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_bytes(legacy.read_bytes())
            print(t("auth.migrated_legacy", src=legacy, dst=sf))
    except Exception as e:
        print(t("auth.migrate_err", err=e))


def _caller_detail():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\SGUP")
        value, _ = winreg.QueryValueEx(key, "CallerDetail")
        winreg.CloseKey(key)
        return value
    except Exception:
        return None


def _ensure_caller_detail():
    value = _caller_detail()
    if value:
        return value
    value = secrets.token_hex(20)
    try:
        key = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, r"SOFTWARE\SGUP", 0, winreg.KEY_SET_VALUE
        )
        winreg.SetValueEx(key, "CallerDetail", 0, winreg.REG_SZ, value)
        winreg.CloseKey(key)
        print(t("auth.caller_generated"))
    except Exception as exc:
        print(t("auth.caller_write_err", err=exc))
    return value


def _rotate_caller_detail():
    value = secrets.token_hex(20)
    try:
        key = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, r"SOFTWARE\SGUP", 0, winreg.KEY_SET_VALUE
        )
        winreg.SetValueEx(key, "CallerDetail", 0, winreg.REG_SZ, value)
        winreg.CloseKey(key)
        print(t("auth.caller_rotated"))
    except Exception as exc:
        print(t("auth.caller_rotate_err", err=exc))
    return value


def stove_password_field(password: str, pine_key: str = PINE_ENCRYPT_KEY) -> str:
    """Encrypt plaintext password using AES-128-ECB + PKCS7 -> uppercase hex."""
    key = bytes.fromhex(pine_key)
    if len(key) != 16:
        raise ValueError(t("auth.pine_key_err"))
    data = password.encode("utf-8")
    pad = 16 - len(data) % 16
    return AES.new(key, AES.MODE_ECB).encrypt(data + bytes([pad]) * pad).hex().upper()


def _host_of(url: str) -> str:
    m = re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://([^/:?#]+)", str(url or ""))
    return m.group(1).lower() if m else ""


def qr_status_label(status: str) -> str:
    if status == "expired":
        return t("word.qr_expired")
    if status == "close":
        return t("word.qr_closed")
    return str(status)


def get_saved_account_summary() -> dict | None:
    """Safely read state.json and return a non-sensitive summary for UI display."""
    sf = get_state_file()
    if not sf.exists():
        return None
    try:
        state = json.loads(sf.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            return None
        return {
            "has_refresh": bool(state.get("launcher_refresh")),
            "member_no": state.get("member_no") or "",
            "guid": state.get("guid") or "",
            "nickname": state.get("nickname") or state.get("member_nickname") or "",
        }
    except Exception:
        return None


class _LoggedSession:
    """Wrapper around curl_cffi Session that logs structured request/response events."""

    def __init__(self, session):
        self._s = session

    @property
    def headers(self):
        return self._s.headers

    @property
    def cookies(self):
        return self._s.cookies

    def __getattr__(self, name):
        return getattr(self._s, name)

    def get(self, url, **kw):
        return self._request("GET", url, **kw)

    def post(self, url, **kw):
        return self._request("POST", url, **kw)

    def request(self, method, url, **kw):
        return self._request(method, url, **kw)

    def _request(self, method, url, **kw):
        host = _host_of(url)
        read_t = kw.get("timeout") or READ_TIMEOUT
        if CONNECT_TIMEOUT > 0 and isinstance(read_t, (int, float)):
            kw["timeout"] = (min(CONNECT_TIMEOUT, read_t), read_t)
        else:
            kw["timeout"] = read_t

        body = kw.get("json")
        sent_headers = dict(self._s.headers or {})
        sent_headers.update(kw.get("headers") or {})
        events.record(
            "req",
            stage=events.stage(),
            method=method,
            url=url,
            host=host,
            headers=sent_headers,
            body=body if isinstance(body, dict) else None,
            params=kw.get("params"),
        )
        started = time.time()
        try:
            resp = self._s.request(method, url, **kw)
        except Exception as e:
            events.record(
                "error",
                stage=events.stage(),
                where="%s %s" % (method, url),
                type=type(e).__name__,
                message=str(e)[:400],
                ms=int((time.time() - started) * 1000),
            )
            raise
        events.record(
            "resp",
            stage=events.stage(),
            method=method,
            host=host,
            status=getattr(resp, "status_code", None),
            ms=int((time.time() - started) * 1000),
        )
        return resp


class StoveAuth:
    """STOVE auth: QR login, password login, token renewal, and game token exchange."""

    def __init__(self, gds=None):
        self.s = _LoggedSession(
            requests.Session(
                impersonate="chrome",
                default_headers=False,
                http_version=CurlHttpVersion.V1_1,
            )
        )
        self.s.headers.clear()
        self.gds = gds or get_gds_info()
        self.session_tid = str(uuid.uuid4())

        self.launcher_access = None
        self.launcher_refresh = None
        self.member_no = None
        self.guid = None
        self.nickname = None
        self.user_id = None
        self.expire_in = None
        self.provider_cd = None
        self.required_provider_cd = None
        self.country_cd = None
        self.cafe_key = None
        self.person_verify_yn = None
        self.email_verify_yn = None
        self.parent_verify_yn = None
        self.reg_dt = None
        self.birth_dt = None
        self.member_account_type = None
        self.signin_provider_cd = None

        self.game_access_token = None
        self.game_refresh_token = None
        self.game_member_no = None
        self.game_guid = None
        self.game_nickname = None
        self.game_expire_in = None
        self.game_cafe_key = None
        self.game_provider_cd = None
        self.game_account_type = None
        self.game_member = None

    def _api_headers(self):
        headers = {
            "Caller-ID": get_caller_id(),
            "X-Lang": "zh-cn",
            "X-Nation": self.gds.get("nation", "JP"),
            "X-Timezone": self.gds.get("timezone", "Asia/Tokyo"),
            "X-Utc-Offset": str(int(self.gds.get("utc_offset", 540))),
        }
        caller_detail = _ensure_caller_detail()
        if caller_detail:
            headers["Caller-Detail"] = caller_detail
        headers["Transaction-ID"] = self.session_tid
        return headers

    def _official_headers(self, extra=None):
        headers = {
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Accept-Language": "zh-CN",
            "Content-Type": "application/json",
            "User-Agent": "STOVEAPIClient/3.0",
        }
        headers.update(self._api_headers())
        if extra:
            headers.update(extra)
        return dict(sorted(headers.items(), key=lambda kv: kv[0].lower()))

    def _parse(self, response, tag):
        try:
            data = response.json()
        except Exception:
            raise RuntimeError(
                t(
                    "auth.non_json_resp",
                    tag=tag,
                    status=response.status_code,
                    body=response.text[:200],
                )
            )
        events.record_api(tag, response.status_code, data)
        limit = 2000 if ("signin" in tag or "refresh" in tag) else 400
        print(
            "[dbg][%s] HTTP %d: %s"
            % (tag, response.status_code, json.dumps(data, ensure_ascii=False)[:limit])
        )
        if response.status_code != 200:
            raise RuntimeError("[%s] HTTP %d" % (tag, response.status_code))
        return data

    def qr_create(self):
        events.set_stage("stage.qr_login")
        body = {
            "login_type": "QR_LOGIN_LAUNCHER",
            "gds_info": self.gds,
            "width": 180,
            "height": 180,
        }
        r = self.s.post(
            get_api() + "/auth-secure/v1.0/qr",
            json=body,
            headers=self._official_headers(),
            timeout=15,
        )
        return self._parse(r, "qr_create").get("value", {})

    def qr_status(self, session):
        r = self.s.get(
            get_api() + "/auth-secure/v1.0/qr/status",
            params={"session": session},
            headers=self._official_headers(),
            timeout=15,
        )
        return self._parse(r, "qr_status")

    def signin_qr(self, qr_session):
        events.set_stage("stage.qr_login")
        return self._signin("QR", {"qr_login_session": qr_session})

    def signin_google(
        self,
        timeout_sec: int = 300,
        cancel_event: threading.Event | None = None,
        log_cb=None,
    ):
        """Google OAuth browser login via STOVE /sim/oauth/code -> /sl/check -> GP signin."""
        events.set_stage("stage.google_login")
        api = get_api()
        api_base = get_api_base()
        client_id = get_client_id()
        hit_event = threading.Event()

        class _DoneHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hit_event.set()
                body = (
                    "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                    "<title>Login Complete</title></head>"
                    "<body style='font-family:system-ui,sans-serif;background:#0b0e14;"
                    "color:#e6e8ee;display:flex;align-items:center;justify-content:center;"
                    "height:100vh;margin:0'><div style='text-align:center'>"
                    "<h2>Google 授权已完成 / Authorization Complete</h2>"
                    "<p>正在获取 STOVE 会话，你可以关闭此标签页。</p>"
                    "</div></body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        class _ReusableTCPServer(socketserver.TCPServer):
            allow_reuse_address = True

        def _cancelled() -> bool:
            return cancel_event is not None and cancel_event.is_set()

        httpd = _ReusableTCPServer(("127.0.0.1", 0), _DoneHandler)
        port = httpd.server_address[1]
        srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        srv_thread.start()
        try:
            if _cancelled():
                return None
            sim_headers = {
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Origin": "https://accounts.onstove.com",
                "Referer": "https://accounts.onstove.com/",
            }
            code_payload = {
                "client_id": client_id,
                "sns_type": "google",
                "callback_url": api + "/sim/oauth/callback",
                "redirect_url": f"http://127.0.0.1:{port}/done",
                "inflow_path": "LAUNCHER",
                "sign_type": "sl",
                "forever": True,
                "game_no": 0,
            }
            r = self.s.post(
                api + "/sim/oauth/code",
                json=code_payload,
                headers=sim_headers,
                timeout=15,
            )
            data = self._parse(r, "oauth_code")
            if data.get("code") not in (0, None):
                raise RuntimeError(
                    f"[oauth_code] code={data.get('code')} msg={data.get('message')}"
                )
            val = data.get("value") or {}
            popup_url = str(val.get("popup_url") or "")
            state = str(
                val.get("state")
                or parse_qs(urlparse(popup_url).query).get("state", [""])[0]
            )
            if not popup_url or not state:
                raise RuntimeError("[oauth_code] missing popup_url or state")

            if log_cb:
                log_cb(t("gui.log.google_open_browser", url=popup_url))
            webbrowser.open(popup_url, new=1, autoraise=True)

            deadline = time.time() + timeout_sec
            sns_access_token = ""
            check_url = f"{api}/sim/oauth/sl/check/{state}"
            while time.time() < deadline:
                if _cancelled():
                    return None
                rc = self.s.get(check_url, headers=sim_headers, timeout=15)
                cdata = self._parse(rc, "oauth_sl_check")
                ccode = cdata.get("code")
                if ccode in (0, None):
                    cval = cdata.get("value") or {}
                    sns_access_token = str(cval.get("sns_access_token") or "")
                    if sns_access_token:
                        break
                elif ccode == 91032:
                    pass
                else:
                    raise RuntimeError(
                        f"[oauth_sl_check] code={ccode} msg={cdata.get('message')}"
                    )

                wait_until = min(deadline, time.time() + 1.2)
                while time.time() < wait_until:
                    if _cancelled():
                        return None
                    if hit_event.wait(0.2):
                        hit_event.clear()
                        break

            if _cancelled():
                return None
            if not sns_access_token:
                raise TimeoutError(f"Google OAuth timed out ({timeout_sec}s)")

            signin_body = {
                "client_id": client_id,
                "service_id": "Launcher",
                "provider_cd": "GP",
                "provider_data": {"token": sns_access_token},
                "inflow_path": "LAUNCHER",
                "game_no": 0,
                "gds_info": self.gds,
            }
            rs = self.s.post(
                api_base + "/sign/v2.1/pc/signin",
                json=signin_body,
                headers=self._official_headers(),
                timeout=20,
            )
            sdata = self._parse(rs, "signin_gp")
            if sdata.get("code") not in (0, None):
                raise RuntimeError(
                    f"[signin_gp] code={sdata.get('code')} msg={sdata.get('message')}"
                )
            self.signin_provider_cd = "GP"
            self._apply_launcher(sdata)
            return sdata
        finally:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass

    def signin_password(self, user_id, password, captcha_token=None):
        events.set_stage("stage.pwd_login")
        body = {
            "client_id": get_client_id(),
            "service_id": "Launcher",
            "provider_cd": "SO",
            "provider_data": {
                "user_id": user_id,
                "password": stove_password_field(password),
            },
            "gds_info": self.gds,
        }
        extra = {"Captcha-Token": captcha_token} if captcha_token else None
        r = self.s.post(
            get_api_base() + "/sign/v2.1/pc/signin",
            json=body,
            headers=self._official_headers(extra),
            timeout=20,
        )
        data = self._parse(r, "signin_so")
        if data.get("code") in (0, None):
            self.signin_provider_cd = "SO"
            self._apply_launcher(data)
        return data

    def _signin(self, provider_cd, provider_data):
        client_id = get_client_id()
        api_base = get_api_base()
        for _attempt in range(3):
            body = {
                "client_id": client_id,
                "service_id": "Launcher",
                "provider_cd": provider_cd,
                "provider_data": provider_data,
                "gds_info": self.gds,
            }
            extra = None
            if getattr(self, "_captcha_token", None):
                extra = {"Captcha-Token": self._captcha_token}
            r = self.s.post(
                api_base + "/sign/v2.1/pc/signin",
                json=body,
                headers=self._official_headers(extra),
                timeout=15,
            )
            data = self._parse(r, "signin")
            if data.get("code") == 49700:
                print(t("auth.image_captcha_req"))
                self._captcha_token = self._do_image_captcha()
                continue
            if data.get("code") not in (0, None):
                raise RuntimeError(
                    "[signin] code=%s msg=%s" % (data.get("code"), data.get("message"))
                )
            self.signin_provider_cd = provider_cd
            self._apply_launcher(data)
            return data
        raise RuntimeError(t("auth.captcha_3_fails"))

    def _do_image_captcha(self):
        api = get_api()
        data = self.captcha_keys().get("value", {})
        captcha_key = data.get("captcha_key")
        image_url = data.get("image_url")
        if not image_url:
            raise RuntimeError(t("auth.captcha_no_url"))
        png = paths.app_dir() / "captcha.png"
        try:
            png.write_bytes(
                self.s.get(
                    image_url, timeout=15, headers=self._official_headers()
                ).content
            )
            print(t("auth.captcha_saved", path=png, size=png.stat().st_size))
            os.startfile(str(png))
            answer = input(t("auth.captcha_input_prompt")).strip()
            r = self.s.post(
                api + "/blockchecker/v3.0/captcha/verify",
                json={"captcha_key": captcha_key, "captcha_value": answer},
                headers=self._official_headers(),
                timeout=15,
            )
            result = self._parse(r, "captcha_verify")
            token = (
                result.get("value", {}).get("captcha_token")
                or result.get("value", {}).get("token")
            )
            if not token:
                raise RuntimeError(
                    t("auth.captcha_no_token", data=json.dumps(result)[:200])
                )
            return token
        finally:
            if png.exists():
                png.unlink()
                print(t("auth.captcha_cleaned", path=png))

    def captcha_keys(self):
        r = self.s.post(
            get_api() + "/blockchecker/v1.0/captcha/keys",
            headers=self._official_headers(),
            timeout=15,
        )
        return self._parse(r, "captcha_keys")

    def captcha_verify(self, captcha_key, user_input):
        r = self.s.post(
            get_api() + "/blockchecker/v1.0/captcha/verify",
            json={"captcha_key": captcha_key, "input": user_input},
            headers=self._official_headers(),
            timeout=15,
        )
        return self._parse(r, "captcha_verify")

    def _apply_launcher(self, data):
        def find(obj, keys):
            found = {}
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if key in keys and isinstance(value, (str, int)):
                        found[key] = value
                    elif isinstance(value, (dict, list)):
                        found.update(find(value, keys))
            elif isinstance(obj, list):
                for item in obj:
                    found.update(find(item, keys))
            return found

        flat = find(
            data,
            {
                "access_token", "refresh_token", "member_no", "memberNumber",
                "guid", "user_id", "userId", "nickname", "expires_in", "expire_in",
                "provider_cd", "country_cd", "cafe_key", "account_type", "reg_dt",
                "birth_dt", "person_verify_yn", "email_verify_yn", "parent_verify_yn",
            },
        )
        self.launcher_access = flat.get("access_token") or self.launcher_access
        self.launcher_refresh = flat.get("refresh_token") or self.launcher_refresh
        if not self.member_no:
            self.member_no = str(flat.get("member_no") or flat.get("memberNumber") or "")
        guid = flat.get("guid") or flat.get("user_id") or flat.get("userId") or self.guid
        self.guid = str(guid) if guid is not None else self.guid
        self.nickname = flat.get("nickname") or self.nickname
        self.expire_in = flat.get("expires_in") or flat.get("expire_in") or self.expire_in
        if flat.get("provider_cd") is not None:
            self.provider_cd = flat.get("provider_cd")
        self.country_cd = flat.get("country_cd") or self.country_cd
        self.cafe_key = flat.get("cafe_key") or self.cafe_key
        self.person_verify_yn = flat.get("person_verify_yn") or self.person_verify_yn
        self.email_verify_yn = flat.get("email_verify_yn") or self.email_verify_yn
        self.parent_verify_yn = flat.get("parent_verify_yn") or self.parent_verify_yn
        if flat.get("reg_dt") is not None:
            self.reg_dt = flat.get("reg_dt")
        if flat.get("birth_dt") is not None:
            self.birth_dt = flat.get("birth_dt")
        if flat.get("account_type") is not None:
            self.member_account_type = flat.get("account_type")

    def renew_by_signin_rt(self):
        events.set_stage("stage.token_renew")
        if not self.launcher_refresh:
            print(t("auth.no_rt_skip"))
            return None
        body = {
            "client_id": get_client_id(),
            "service_id": "Launcher",
            "provider_cd": "RT",
            "provider_data": {"refresh_token": self.launcher_refresh},
            "gds_info": self.gds,
        }
        r = self.s.post(
            get_api_base() + "/sign/v2.1/pc/signin",
            json=body,
            headers=self._official_headers(),
            timeout=15,
        )
        data = self._parse(r, "signin_RT")
        if data.get("code") not in (0, None):
            print(t("auth.renew_failed", code=data.get("code"), msg=data.get("message")))
            if data.get("code") == 44010:
                print(t("auth.renew_44010"))
            return None
        value = data.get("value") or {}
        if not isinstance(value, dict):
            return None
        member = value.get("member") if isinstance(value.get("member"), dict) else {}
        user = value.get("user") if isinstance(value.get("user"), dict) else {}
        if not user and member.get("user"):
            user = member["user"]
        access, refresh = value.get("access_token"), value.get("refresh_token")
        self._last_token_response = value
        print(
            t(
                "auth.renew_ok",
                member_no=member.get("member_no"),
                user_id=user.get("user_id"),
            )
        )
        return access, refresh, member, user

    def game_check(self, skip_provider=False, skip_session=False):
        events.set_stage("stage.token_exchange")
        body = {
            "device_info": {"device_key": str(self.session_tid)},
            "gds_info": {
                "is_default": bool(self.gds.get("is_default", False)),
                "nation": self.gds.get("nation", "JP"),
                "regulation": self.gds.get("regulation", "ETC"),
                "timezone": self.gds.get("timezone", "Asia/Tokyo"),
                "utc_offset": int(self.gds.get("utc_offset", 540)),
                "lang": self.gds.get("lang", "en"),
            },
            "skip_provider_check": bool(skip_provider),
            "skip_session_check": bool(skip_session),
        }
        token = self.launcher_access or self.game_access_token
        auth = {"Authorization": "bearer " + str(token)} if token else {}
        print(t("auth.gc_tid_dbg", tid=self.session_tid))
        headers = self._official_headers(
            {**auth, "market-name": "PC_MARKET", "Captcha-Token": ""}
        )
        url = get_api_base() + "/gc/v1.4/check/" + game.get_game_id()
        r = self.s.post(url, json=body, headers=headers, timeout=20)
        try:
            data = r.json()
        except Exception:
            data = None
        if isinstance(data, dict) and str(data.get("code")) == "70702":
            if _rotate_caller_detail():
                headers = self._official_headers(
                    {**auth, "market-name": "PC_MARKET", "Captcha-Token": ""}
                )
                r = self.s.post(url, json=body, headers=headers, timeout=20)
                try:
                    data = r.json()
                except Exception:
                    data = None
        return r.status_code, data, r.text

    def game_token(self):
        renewed = self.renew_by_signin_rt()
        if renewed:
            self.launcher_access = renewed[0]
            if renewed[1]:
                self.launcher_refresh = renewed[1]
            print(t("auth.launcher_token_len", length=len(str(renewed[0]))))

        try:
            status, data, _text = self.game_check()
            if isinstance(data, dict) and isinstance(data.get("value"), dict):
                value = data["value"]
                access = value.get("access_token")
                if access:
                    print(t("auth.game_token_ok", length=len(access)))
                    return (
                        access,
                        value.get("refresh_token")
                        or (renewed[1] if renewed else self.launcher_refresh),
                        value.get("member") or (renewed[2] if renewed else {}),
                        value.get("user") or (renewed[3] if renewed else {}),
                    )
            print(t("auth.gc_no_token", status=status))
        except Exception as e:
            print(t("auth.gc_err_fallback", err=e))

        if renewed:
            return renewed
        if not self.launcher_refresh:
            print(t("auth.no_rt_for_game"))
            return None
        gds = {
            "is_default": bool(self.gds.get("is_default", False)),
            "nation": self.gds.get("nation", "JP"),
            "regulation": self.gds.get("regulation", "ETC"),
            "timezone": self.gds.get("timezone", "Asia/Tokyo"),
            "utc_offset": int(self.gds.get("utc_offset", 540)),
            "lang": self.gds.get("lang", "en"),
        }
        body = {
            "client_id": get_client_id(),
            "service_id": "Launcher",
            "refresh_token": self.launcher_refresh,
            "is_default": gds["is_default"],
            "nation": gds["nation"],
            "regulation": gds["regulation"],
            "timezone": gds["timezone"],
            "utc_offset": gds["utc_offset"],
            "lang": gds["lang"],
            "gds_info": gds,
        }
        r = self.s.post(
            get_api_base() + "/sign/v2.0/pc/refresh",
            json=body,
            headers=self._official_headers(),
            timeout=15,
        )
        data = self._parse(r, "refresh_game_token")
        if data.get("code") not in (0, None):
            print(t("auth.refresh_failed", code=data.get("code"), msg=data.get("message")))
            return None
        value = data.get("value") or {}
        if not isinstance(value, dict):
            return None
        member = value.get("member") if isinstance(value.get("member"), dict) else {}
        user = value.get("user") if isinstance(value.get("user"), dict) else {}
        if not user and isinstance(member, dict):
            user = member.get("user") if isinstance(member.get("user"), dict) else {}
        access, refresh = value.get("access_token"), value.get("refresh_token")
        if refresh:
            self.launcher_refresh = refresh
        self._last_token_response = value
        print(
            t(
                "auth.fallback_refresh_ok",
                member_no=member.get("member_no"),
                user_id=user.get("user_id"),
            )
        )
        return access, refresh, member, user

    def apply_game_token(self, result):
        if not result:
            return False
        access, refresh, member, user = result
        member = member if isinstance(member, dict) else {}
        user = user if isinstance(user, dict) else {}
        self.game_access_token = access
        self.game_refresh_token = refresh
        if access:
            self.launcher_access = access
        self.game_member_no = str(
            member.get("member_no") or member.get("memberNumber") or ""
        )
        self.game_nickname = member.get("nickname") or ""
        last = getattr(self, "_last_token_response", None) or {}
        expire = last.get("expires_in") or last.get("expire_in")
        self.game_expire_in = str(expire) if expire else None
        self.game_cafe_key = member.get("cafe_key") or ""
        provider = member.get("provider_cd")
        self.game_provider_cd = (
            int(provider) if str(provider).lstrip("-").isdigit() else None
        )
        self.game_member = member
        self.game_person_verify_yn = member.get("person_verify_yn")
        self.game_parent_verify_yn = member.get("parent_verify_yn")
        self.game_email_verify_yn = member.get("email_verify_yn")
        self.game_reg_dt = member.get("reg_dt")
        self.game_birth_dt = member.get("birth_dt")
        self.game_member_account_type = member.get("account_type")
        guid = user.get("user_id") or user.get("userId") or member.get("guid")
        self.game_guid = str(guid) if guid else None
        if self.game_member_no:
            self.member_no = self.game_member_no
        if self.game_guid:
            self.guid = self.game_guid
        if self.game_nickname:
            self.nickname = self.game_nickname
        print(
            t(
                "auth.game_token_applied",
                guid=self.game_guid,
                member_no=self.game_member_no,
            )
        )
        return True

    def resolve_guid(self, explicit=None):
        if explicit:
            self.guid = str(explicit)
        if not self.guid or self.guid == self.member_no:
            guid = game.import_guid_from_official_log()
            if guid:
                self.guid = guid
        self.game_guid = self.guid
        if self.guid:
            print("[*] REQUIRED_INFO.guid = %s" % self.guid)
        else:
            print(t("auth.guid_unresolved"))
        return self.guid

    def import_member_fields_from_official_log(self):
        data = game.import_required_info_from_official_log()
        if not data:
            print(t("auth.no_official_ri"))
            return False
        member = getattr(self, "game_member", None)
        if not isinstance(member, dict):
            member = {}
        filled = []
        for key in (
            "reg_dt", "birth_dt", "member_nickname", "country_cd",
            "account_type", "person_verify_yn", "parent_verify_yn",
            "email_verify_yn", "member_no",
        ):
            value = data.get(key)
            if value in (None, ""):
                continue
            current = member.get(key)
            if current in (None, "") or key in ("reg_dt", "birth_dt"):
                member[key] = value
                filled.append("%s=%s" % (key, value))
        self.game_member = member
        if member.get("member_no"):
            self.game_member_no = str(member["member_no"])
            self.member_no = self.game_member_no
        if member.get("member_nickname"):
            self.game_nickname = member["member_nickname"]
            self.nickname = self.game_nickname
        if member.get("reg_dt"):
            self.game_reg_dt = member["reg_dt"]
            self.reg_dt = member["reg_dt"]
        if member.get("birth_dt"):
            self.game_birth_dt = member["birth_dt"]
            self.birth_dt = member["birth_dt"]
        if filled:
            print(t("auth.filled_from_official", fields=", ".join(filled)))
        return True

    def save(self):
        sf = get_state_file()
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(
            json.dumps(
                {
                    "launcher_refresh": self.launcher_refresh,
                    "member_no": self.member_no,
                    "guid": self.guid,
                    "provider_cd": self.required_provider_cd,
                    "reg_dt": self.reg_dt,
                    "birth_dt": self.birth_dt,
                    "nickname": self.nickname,
                    "country_cd": self.country_cd,
                    "expire_in": self.expire_in,
                    "person_verify_yn": self.person_verify_yn,
                    "parent_verify_yn": self.parent_verify_yn,
                    "email_verify_yn": self.email_verify_yn,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )

    def load(self, offline=False):
        sf = get_state_file()
        if not sf.exists():
            return False
        try:
            state = json.loads(sf.read_text(encoding="utf-8"))
            self.member_no = state.get("member_no")
            self.guid = state.get("guid")
            self.required_provider_cd = state.get("provider_cd")
            for key in (
                "reg_dt", "birth_dt", "nickname", "country_cd",
                "expire_in", "person_verify_yn", "parent_verify_yn",
                "email_verify_yn",
            ):
                value = state.get(key)
                if value is not None and getattr(self, key, None) in (None, ""):
                    setattr(self, key, value)
            refresh = state.get("launcher_refresh")
            if refresh:
                self.launcher_refresh = refresh
                if offline:
                    self.launcher_access = refresh
                    return True
                result = self.game_token()
                if result:
                    self.launcher_access = result[0]
                    self.apply_game_token(result)
                    self.save()
                    return True
        except Exception as e:
            print(t("auth.silent_renew_err", err=e))
        return False
