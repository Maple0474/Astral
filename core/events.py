# -*- coding: utf-8 -*-
"""Structured event log, field-level redaction, and diagnostic report export."""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from core import config, paths
from core.i18n import LazyMessage, lazy, t

_STAGE_KEY_ALIASES = {
    "启动": "stage.startup",
    "静默续期": "stage.silent_renew",
    "扫码登录": "stage.qr_login",
    "账号密码登录": "stage.pwd_login",
    "启动游戏": "stage.launch_game",
    "获取离线信息": "stage.collect_offline",
    "令牌续期": "stage.token_renew",
    "兑换游戏级令牌": "stage.token_exchange",
}

_STAGE = {"key": "stage.startup"}

_EVENTS: collections.deque = collections.deque(
    maxlen=max(100, config.get_int("launcher", "log", "ring_size", default=5000))
)
_EV_SEQ = [0]
_EV_LOCK = threading.Lock()
EVENT_SINK: Callable[[dict[str, Any]], None] | None = None

_LEN_ONLY = {
    "access-token", "refresh-token", "launcher-refresh", "launcher-access",
    "game-access-token", "game-refresh-token", "password", "captcha-token",
    "captcha-key", "captcha-value", "authorization", "bearer", "token",
}
_KEEP_TAIL = {"member-no", "guid", "game-member-no", "game-guid"}
_FULL_MASK = {"nickname", "member-nickname", "birth-dt", "reg-dt", "machine-guid"}
_PREFIX8 = {
    "session", "qr-login-session", "device-key", "transaction-id",
    "session-tid", "ref-session-id",
}
_URL_USERINFO = re.compile(r"://[^/@\s:]+:[^/@\s]*@")

_LEAD_KEYS = (
    "stage", "method", "url", "host", "status",
    "ms", "code", "message", "tag", "event", "what", "step", "ok",
    "type", "where", "source", "detail", "value_len", "keys",
)

_LOG_FILE: dict[str, Any] = {"path": None, "size": 0}
_LOG_FILE_LOCK = threading.Lock()


def set_stage(name: str) -> None:
    """Annotate the active workflow stage for structured event grouping."""
    s = str(name)
    _STAGE["key"] = _STAGE_KEY_ALIASES.get(s, s)


def stage():
    key = _STAGE["key"]
    return lazy(key) if key.startswith("stage.") else key


def set_event_sink(sink: Callable[[dict[str, Any]], None] | None) -> None:
    global EVENT_SINK
    EVENT_SINK = sink


def record(kind: str, **fields: Any) -> dict[str, Any]:
    """Record a structured event and forward it to EVENT_SINK if attached."""
    with _EV_LOCK:
        _EV_SEQ[0] += 1
        ev = {"seq": _EV_SEQ[0], "t": time.time(), "kind": kind, "f": fields}
        _EVENTS.append(ev)
    sink = EVENT_SINK
    if sink is not None:
        try:
            sink(ev)
        except Exception:
            pass
    _write_log_file(ev)
    return ev


def events() -> list[dict[str, Any]]:
    with _EV_LOCK:
        return list(_EVENTS)


def clear_events() -> None:
    with _EV_LOCK:
        _EVENTS.clear()
        _EV_SEQ[0] = 0


def mask_value(key: str, value: Any) -> Any:
    """Redact sensitive field values by key name for exported reports."""
    if isinstance(value, LazyMessage):
        value = str(value)
    if isinstance(value, str):
        value = _URL_USERINFO.sub("://***:***@", value)
    name = str(key or "").strip().lower().replace("_", "-")
    text = "" if value is None else str(value)

    if name in _LEN_ONLY:
        return "<len=%d>" % len(text)
    if name == "caller-detail":
        return "<len=%d sha256:%s>" % (
            len(text),
            hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()[:8],
        )
    if name in ("user-id", "userid", "email", "member-account"):
        if "@" in text:
            local, _, domain = text.partition("@")
            return (local[:1] or "*") + "***@" + domain
        return "***"
    if name in _KEEP_TAIL:
        keep = max(0, config.get_int("launcher", "log", "mask_keep_tail", default=4))
        if keep == 0 or len(text) <= keep:
            return "***"
        return "*" * (len(text) - keep) + text[-keep:]
    if name in _FULL_MASK:
        return "***"
    if name in _PREFIX8:
        return (text[:8] + "…") if len(text) > 8 else "…"
    return value


def mask_obj(obj: Any, depth: int = 0) -> Any:
    if depth > 6:
        return "…"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out[k] = (
                mask_obj(v, depth + 1)
                if isinstance(v, (dict, list))
                else mask_value(k, v)
            )
        return out
    if isinstance(obj, (list, tuple)):
        return [mask_obj(x, depth + 1) for x in obj]
    return obj


def _fmt_ts(ts: float) -> str:
    base = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    if config.get_bool("launcher", "log", "timestamp_ms", default=True):
        return base + (".%03d" % int((ts % 1) * 1000))
    return base


def _resolve_lazy(obj: Any, lang_code: str | None = None) -> Any:
    if isinstance(obj, LazyMessage):
        return obj.render(lang_code)
    if isinstance(obj, dict):
        return {k: _resolve_lazy(v, lang_code) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_lazy(x, lang_code) for x in obj]
    if isinstance(obj, tuple):
        return tuple(_resolve_lazy(x, lang_code) for x in obj)
    return obj


def _render(ev: dict[str, Any], mask: bool, lang_code: str | None = None) -> list[str]:
    kind, fields = ev["kind"], _resolve_lazy(dict(ev["f"]), lang_code)
    if mask:
        fields = mask_obj(fields)
    lead = []
    for key in _LEAD_KEYS:
        if key in fields:
            lead.append("%s=%s" % (key, fields.pop(key)))
    head = "%s  #%04d [%-5s]" % (_fmt_ts(ev["t"]), ev["seq"], kind)
    lines = [head + ("  " + " ".join(lead) if lead else "")]
    for key, val in fields.items():
        if isinstance(val, (dict, list)):
            lines.append("      %-12s %s" % (key, json.dumps(val, ensure_ascii=False)))
        else:
            lines.append("      %-12s %s" % (key, val))
    return lines


def render_ui(ev: dict[str, Any], lang_code: str | None = None) -> list[str]:
    """Render an event unredacted for the on-screen UI log."""
    return _render(ev, mask=False, lang_code=lang_code)


def render_report(ev: dict[str, Any], reveal: bool | None = None) -> list[str]:
    """Render an event with field-level redaction for feedback exports."""
    if reveal is None:
        reveal = config.get_bool("launcher", "log", "export_reveal_secrets", default=False)
    return _render(ev, mask=not reveal)


def _write_log_file(ev: dict[str, Any]) -> None:
    if not config.get_bool("launcher", "log", "file_enabled", default=False):
        return
    try:
        with _LOG_FILE_LOCK:
            path = _LOG_FILE["path"]
            max_mb = config.get_int("launcher", "log", "file_max_mb", default=8)
            limit = max(1, max_mb) * 1048576
            if path is None or _LOG_FILE["size"] > limit:
                path = paths.app_dir() / (
                    "czn-lite-session-%s.log" % time.strftime("%Y%m%d-%H%M%S")
                )
                _LOG_FILE["path"] = path
                fresh = not path.exists()
                _LOG_FILE["size"] = path.stat().st_size if not fresh else 0
                if fresh:
                    app_ver = str(config.get("app", "version", default="") or "")
                    reveal = config.get_bool("launcher", "log", "export_reveal_secrets", default=False)
                    with open(path, "a", encoding="utf-8") as f:
                        f.write(t("report.session_header"))
                        f.write(t(
                            "report.session_meta",
                            time=time.strftime("%Y-%m-%d %H:%M:%S"),
                            version=app_ver or t("report.unspecified"),
                            redaction=t("report.redact_off") if reveal else t("report.redact_on"),
                        ))
                        _LOG_FILE["size"] = f.tell()
            text = "\n".join(render_report(ev)) + "\n"
            with open(path, "a", encoding="utf-8") as f:
                f.write(text)
            _LOG_FILE["size"] += len(text.encode("utf-8"))
    except Exception:
        pass


def env_snapshot() -> dict[str, Any]:
    if not config.get_bool("launcher", "log", "include_env_snapshot", default=True):
        return {}
    return {
        "platform": sys.platform,
        "python": sys.version.split()[0],
    }


def export_report(out_dir: str | Path | None = None, revealed: bool | None = None) -> Path:
    out_path = Path(out_dir) if out_dir else paths.app_dir()
    reveal_cfg = config.get_bool("launcher", "log", "export_reveal_secrets", default=False)
    reveal = reveal_cfg if revealed is None else bool(revealed)
    app_ver = str(config.get("app", "version", default="") or "")
    name = "czn-lite-report-%s%s.txt" % (
        (app_ver + "-") if app_ver else "",
        time.strftime("%Y%m%d-%H%M%S"),
    )
    path = out_path / name

    lines = [
        t("report.title"),
        t("report.generated_at", time=time.strftime("%Y-%m-%d %H:%M:%S")),
        t("report.version", version=app_ver or t("report.unspecified")),
        t("report.executable", exe=sys.executable),
        t("report.frozen", frozen=paths.is_frozen()),
        t(
            "report.redaction",
            state=t("report.state_unredacted") if reveal else t("report.state_redacted"),
        ),
        t("report.note"),
        "",
    ]
    if config.get_bool("launcher", "log", "include_env_snapshot", default=True):
        lines.append(t("report.section_env"))
        for key, val in mask_obj(env_snapshot()).items():
            lines.append("%-14s %s" % (key, val))
        lines.append("")
    lines.append(t("report.section_events"))
    for ev in events():
        lines.extend(render_report(ev, reveal=reveal))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def record_api(tag: str, status: int, data: Any) -> None:
    fields: dict[str, Any] = {"stage": stage(), "tag": tag, "status": status}
    if isinstance(data, dict):
        fields["code"] = data.get("code")
        fields["message"] = str(data.get("message") or "")[:120]
        value = data.get("value")
        if isinstance(value, dict):
            fields["keys"] = sorted(value.keys())[:20]
            for key in ("access_token", "refresh_token"):
                if value.get(key):
                    fields[key] = value[key]
    record("api", **fields)
