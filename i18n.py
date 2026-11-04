#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# CZN Launcher Lite —— Chaos Zero Nightmare（STOVE 版）第三方极简启动器
# Copyright (C) 2026 CZN Launcher Lite contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 3 of the License.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
r"""界面语言 / UI language (zh | en).

The Chinese source string *is* the message id (gettext style), so code keeps
its original Chinese text and wraps it:  ``_("启动游戏")``.

Two lookups:

* ``_(text)``      exact match. Use it on string literals *before* % formatting:
                   ``_("[+] 游戏路径已设定: %s") % root``
* ``tr_line(line)`` translates an already formatted line (for example output
                   printed by czn_lite.py). Every catalogue entry that contains
                   %-placeholders is compiled into a regex; the captured values
                   are translated recursively and re-inserted into the English
                   template. Lines without CJK characters are returned as is.

Language is chosen by ``config.json → gui.language``: ``"auto"`` (default,
follows the Windows UI language — under Wine/Proton that is your ``LANG``),
``"zh"`` or ``"en"``.
"""
from __future__ import annotations

import os
import re
import threading

_LANG = {"code": "zh"}
_CJK = re.compile(r"[　-〿一-鿿＀-￯]")


# ====================================================================
# 语言选择
# ====================================================================
def detect_system_language() -> str:
    """Windows UI language → "zh" for any Chinese locale, otherwise "en"."""
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "zh" if (lid & 0x3FF) == 0x04 else "en"
    except Exception:
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        v = os.environ.get(var, "")
        if v:
            return "zh" if v.lower().startswith("zh") else "en"
    return "zh"


def normalize(code) -> str:
    c = str(code or "auto").strip().lower()
    if c.startswith("zh") or c in ("cn", "chinese", "中文"):
        return "zh"
    if c.startswith("en") or c == "english":
        return "en"
    return "auto"


def set_language(code) -> str:
    c = normalize(code)
    if c == "auto":
        c = detect_system_language()
    _LANG["code"] = c
    return c


def lang() -> str:
    return _LANG["code"]


def is_en() -> bool:
    return _LANG["code"] == "en"


# ====================================================================
# 查表
# ====================================================================
def _(text):
    """Exact lookup. Untranslated or Chinese mode → original text."""
    if _LANG["code"] != "en" or not isinstance(text, str):
        return text
    return EN.get(text, text)


_PLACEHOLDER = re.compile(r"%(?:%|[-#0 +]*\d*(?:\.\d+)?[sdrfx])")
_TEMPLATES = None
_TPL_LOCK = threading.Lock()


def _compile_templates():
    out = []
    for zh, en in EN.items():
        if "%" not in zh:
            continue
        parts, pos, n = [], 0, 0
        for m in _PLACEHOLDER.finditer(zh):
            parts.append(re.escape(zh[pos:m.start()]))
            if m.group() == "%%":
                parts.append("%")
            else:
                parts.append("(.*?)")
                n += 1
            pos = m.end()
        parts.append(re.escape(zh[pos:]))
        if n == 0:
            continue
        # 所有占位符统一当 %s 回填（捕获到的已是格式化后的文本）
        en_tpl = _PLACEHOLDER.sub(lambda m: "%%" if m.group() == "%%" else "%s", en)
        literal = len(_PLACEHOLDER.sub("", zh))
        out.append((literal, re.compile("^" + "".join(parts) + "$", re.S), en_tpl))
    out.sort(key=lambda t: -t[0])          # 字面量越长越具体，优先匹配
    return out


def tr_line(line, _depth=0):
    """Translate a fully formatted line. See module docstring."""
    global _TEMPLATES
    if _LANG["code"] != "en" or not isinstance(line, str) or not _CJK.search(line):
        return line
    hit = EN.get(line)
    if hit is not None:
        return hit
    if _depth > 4:
        return line
    if _TEMPLATES is None:
        with _TPL_LOCK:
            if _TEMPLATES is None:
                _TEMPLATES = _compile_templates()
    for _lit, rx, en_tpl in _TEMPLATES:
        m = rx.match(line)
        if m:
            vals = tuple(tr_line(g, _depth + 1) for g in m.groups())
            try:
                return en_tpl % vals
            except (TypeError, ValueError):
                return line
    # 前缀 + 已知短语，如 "    - xxx" / 前导空白
    stripped = line.lstrip()
    if stripped != line:
        inner = tr_line(stripped, _depth + 1)
        if inner != stripped:
            return line[:len(line) - len(stripped)] + inner
    # 模板已先被 _() 译过、只剩值是中文（如路由来源「默认直连」）
    return _replace_phrases(line)


def _replace_phrases(line):
    for zh in _PHRASES_BY_LEN:
        if zh in line:
            line = line.replace(zh, EN.get(zh, zh))
    return line


# 结构化事件行（"stage=扫码登录 source=默认直连 …"）里的值：只替换这些
# 已知短语，避免误伤响应体里的昵称等任意中文。
EVENT_PHRASES = (
    "启动", "静默续期", "扫码登录", "账号密码登录", "启动游戏", "获取离线信息",
    "令牌续期", "兑换游戏级令牌", "系统代理", "系统(WinINET)", "系统(PAC)",
    "系统(WPAD)", "按域名覆盖", "手动代理", "默认直连", "直连",
    "游戏进程退出，结束管道会话",
)


_PHRASES_BY_LEN = sorted(EVENT_PHRASES, key=len, reverse=True)


def tr_event_line(line):
    if _LANG["code"] != "en" or not _CJK.search(line or ""):
        return line
    return _replace_phrases(line)


DEFAULT_HELP_EN = (
    "1. First run: click \"Collect offline info\" to auto-detect the game install "
    "path and save it to the config. If nothing is found, click \"Choose game "
    "path\" and pick the game root folder in the system dialog (the folder that "
    "contains the bin sub-folder; a wrong level is corrected automatically).\n"
    "2. Log in with either method: \"QR login\" — scan the QR code on the right "
    "with the STOVE mobile app; \"Password login\" — enter your STOVE account and "
    "password, and if a captcha window pops up, click / rotate the image as "
    "instructed and submit.\n"
    "3. Click \"Launch game\": silent token renewal, token exchange, pipe service "
    "and game launch happen in one go. While the game runs the button shows "
    "\"Game running\" and goes back to normal after you close the game. \"Stop\" "
    "only aborts the current task; it does not affect a game that is already "
    "running.\n"
    "4. \"Renew\" silently refreshes your saved credentials (requires a previous "
    "login). \"Clear offline info\" deletes local credentials and resets the "
    "launcher to its freshly-unpacked state.\n"
    "5. state.json contains your login credentials — treat it like your password "
    "and never upload it. The on-screen log is plain text (includes credentials); "
    "\"Export log\" writes a redacted feedback log that is safe to share.\n"
    "6. Proxy settings live under \"Network\" at the bottom right of the status "
    "bar: Direct / Follow system proxy / Manual. Changes apply immediately and "
    "only affect the launcher's own requests, not the game's traffic.\n"
    "7. Language: use the language button in the top bar to switch between "
    "Chinese and English.\n"
    "8. This project is for personal study only; any commercial use is "
    "prohibited. You bear all legal responsibility arising from its use."
)


# ====================================================================
# 中 → 英 词条（键 = 源码里的中文原文，占位符顺序必须一致）
# ====================================================================
EN = {
    # ---------------- gui_flet.py：界面 ----------------
    "ChaosZeroNightmareLauncher-Lite 卡厄思梦境极简启动器":
        "ChaosZeroNightmareLauncher-Lite — Chaos Zero Nightmare minimal launcher",
    "Chaos Zero Nightmare · 第三方极简启动器":
        "Chaos Zero Nightmare · third-party minimal launcher",
    "使用说明": "Help",
    "托盘": "Tray",
    "运行日志": "Log",
    "显示": "Show",
    "导出日志": "Export log",
    "启动游戏": "Launch game",
    "游戏运行中": "Game running",
    "停止": "Stop",
    "续期": "Renew",
    "获取离线信息": "Collect offline info",
    "清空离线信息": "Clear offline info",
    "扫码登录": "QR login",
    "账号密码登录": "Password login",
    "选择游戏路径": "Choose game path",
    "登录二维码\n显示在这里": "Login QR code\nappears here",
    "点击二维码打开本地png": "Click the QR code to open the local png",
    "状态: 就绪": "Status: ready",
    "网络: —": "Network: —",
    "网络: %s": "Network: %s",
    "网络: 解析失败": "Network: resolve failed",
    "直连": "direct",
    "未配置（获取离线信息 / 选择游戏路径）":
        "Not set (Collect offline info / Choose game path)",
    "✓ %s 存在": "✓ %s found",
    "✗ %s 缺失": "✗ %s missing",
    "取消": "Cancel",
    "确定": "OK",
    "登录": "Log in",
    "重来": "Reset",
    "提交": "Submit",
    "保存": "Save",
    "关闭": "Close",
    "STOVE 账号（邮箱）": "STOVE account (email)",
    "密码": "Password",
    "用户名": "Username",
    "目标形状": "Target shape",
    "角度": "Angle",
    "也可以直接在左侧图上按住拖动旋转": "You can also drag on the image to rotate",
    "至少点选一个位置": "Click at least one position",
    "已点 0 个（点错了按「重来」）": "0 clicked (press \"Reset\" if you mis-click)",
    "已点 %d 个（点错了按「重来」）": "%d clicked (press \"Reset\" if you mis-click)",
    "当前角度 0°": "Angle 0°",
    "当前角度 %d°": "Angle %d°",
    "验证码 — %s（第 %d/%d 步）": "Captcha — %s (step %d/%d)",
    "在左侧场景图里，按从左向右的顺序依次点击所有与右侧「目标形状」相同的图案"
    "（可点多个，但不要多选和漏选，请注意顺序；点错了按「重来」）":
        "In the picture on the left, click every pattern that matches the "
        "\"Target shape\" on the right, in order from left to right (there may be "
        "several — don't miss any or add extras, and mind the order; press "
        "\"Reset\" if you mis-click).",
    "拖动下方滑杆（或直接在图上按住左右拖动），把中间圆图转到与背景对齐；对齐后点「提交」":
        "Drag the slider below (or drag left/right on the image) until the round "
        "piece in the middle lines up with the background, then click \"Submit\".",
    "网络设置": "Network settings",
    "网络路径": "Network route",
    "直连（默认；显式锁定，忽略系统代理与环境变量）":
        "Direct (default; ignores system proxy and environment variables)",
    "跟随系统代理（WinINET / PAC / WPAD）": "Follow system proxy (WinINET / PAC / WPAD)",
    "手动指定代理": "Manual proxy",
    "代理地址（手动模式用，如 http://127.0.0.1:7890 / socks5://127.0.0.1:1080）":
        "Proxy URL (manual mode, e.g. http://127.0.0.1:7890 / socks5://127.0.0.1:1080)",
    "绕过表（分号分隔，支持 * 通配；留空表示不绕过）":
        "Bypass list (semicolon separated, * wildcard; empty = no bypass)",
    "代理账号/密码（可选，仅手动模式；明文存于 config.json）":
        "Proxy username/password (optional, manual mode only; stored in plain text "
        "in config.json)",
    "使用说明待配置。\n\n在 config.json 的 \"gui\": { \"help_text\": \"...\" } 里填入\n"
    "纯文本内容(支持多行), 保存后重新打开本窗口即可。":
        "No help text configured.\n\nPut plain text (multi-line is fine) into "
        "config.json → \"gui\": { \"help_text_en\": \"...\" }, save, and reopen "
        "this window.",
    "将删除本地凭据(state.json)与运行时产物, 恢复到分发初始状态。\n下次启动需重新扫码登录。确定继续?":
        "This deletes local credentials (state.json) and runtime files and resets "
        "the launcher to its initial state.\nYou will need to log in again next "
        "time. Continue?",
    "选择游戏安装目录（包含 bin 子目录的那一层）":
        "Choose the game install folder (the one that contains the bin sub-folder)",
    "启用托盘模式": "Enable tray mode",
    "启用后：\n· 点窗口关闭按钮不再退出，而是先询问是否隐藏到托盘\n"
    "· 隐藏后程序继续在后台运行，游戏会话不会中断\n· 要真正退出：右键托盘图标 → 退出\n\n"
    "确定启用托盘模式吗？":
        "When enabled:\n· Closing the window no longer quits; you are asked whether "
        "to hide it to the tray\n· While hidden the launcher keeps running in the "
        "background and the game session is not interrupted\n· To really quit: "
        "right-click the tray icon → Quit\n\nEnable tray mode?",
    "托盘模式已启用 —— 关闭窗口将先询问":
        "Tray mode enabled — closing the window will ask first",
    "隐藏到托盘": "Hide to tray",
    "将把窗口隐藏到托盘，程序继续在后台运行。\n正在执行的任务与游戏会话不会中断。\n\n"
    "要真正退出：右键托盘图标 → 退出。\n\n确定隐藏到托盘吗？":
        "The window will be hidden to the tray and the launcher keeps running in "
        "the background.\nRunning tasks and the game session are not "
        "interrupted.\n\nTo really quit: right-click the tray icon → Quit.\n\n"
        "Hide to tray?",
    "存在": "found",
    "缺失": "missing",
    "仍缺失": "still missing",
    "存在 ✓": "found ✓",
    "缺失 ✗": "missing ✗",
    "有": "yes",
    "无": "no",
    "未配置(先获取离线信息)": "not set (collect offline info first)",
    "(仅内置默认值)": "(built-in defaults only)",
    "未配置 —— 点『获取离线信息』自动探测或点『选择游戏路径』手动指定":
        "not set — click \"Collect offline info\" to detect it, or \"Choose game "
        "path\" to set it manually",
    " (game.install_root → 空)": " (game.install_root → empty)",
    "无启动动画素材": "no launch animation files",
    "语言": "Language",

    # ---------------- gui_flet.py：状态栏 ----------------
    "状态: 运行中…": "Status: running…",
    "状态: 已请求停止": "Status: stop requested",
    "状态: 静默续期中…": "Status: renewing…",
    "状态: 申请二维码…": "Status: requesting QR code…",
    "状态: 已登录 (扫码)": "Status: logged in (QR)",
    "状态: 账号密码登录中…": "Status: logging in with password…",
    "状态: 等待验证码…": "Status: waiting for captcha…",
    "状态: 登录失败": "Status: login failed",
    "状态: 已登录 (账密)": "Status: logged in (password)",
    "状态: 兑换游戏级 token…": "Status: exchanging game token…",
    "状态: 开启管道服务…": "Status: starting pipe service…",
    "状态: 拉起游戏…": "Status: launching game…",
    "状态: 采集离线信息 (零联网)…": "Status: collecting offline info (no network)…",
    "状态: 离线信息已写入 json (零联网)": "Status: offline info saved (no network)",
    "状态: 清空离线信息…": "Status: clearing offline info…",
    "状态: 已恢复初始状态": "Status: reset to initial state",
    "状态: 游戏路径已设定": "Status: game path set",
    "状态: 托盘模式已启用": "Status: tray mode enabled",
    "状态: 已关闭托盘模式": "Status: tray mode disabled",
    "状态: 已从托盘恢复": "Status: restored from tray",
    "状态: 已打开 GitHub": "Status: GitHub opened",
    "状态: GitHub 地址未配置": "Status: GitHub URL not configured",
    "状态: 无凭据, 请扫码登录": "Status: no credentials, please use QR login",
    "状态: 已续期": "Status: renewed",
    "状态: 续期失败, 请扫码登录": "Status: renew failed, please use QR login",
    "状态: 已取消": "Status: cancelled",
    "状态: 验证码未通过": "Status: captcha failed",
    "状态: 验证码模块缺失": "Status: captcha module missing",
    "状态: 游戏已在大厅/运行中": "Status: game already running",
    "状态: 等待手机扫码…": "Status: waiting for phone scan…",
    "状态: 游戏运行中 (管道保活中)": "Status: game running (pipe keep-alive)",
    "状态: 启动失败": "Status: launch failed",
    "状态: 未找到游戏目录": "Status: game folder not found",
    "状态: 已导出反馈日志": "Status: feedback log exported",
    "状态: 导出失败": "Status: export failed",
    "状态: 任务失败": "Status: task failed",
    "状态: 任务异常": "Status: task error",
    "状态: %s 缺失": "Status: %s missing",
    "状态: 语言已切换": "Status: language switched",

    # ---------------- gui_flet.py：日志 ----------------
    "[*] czn-lite GUI 就绪 (Flet)": "[*] czn-lite GUI ready (Flet)",
    "[!] 配置: %s": "[!] Config: %s",
    "[dbg] state.json : %s (凭据 + 设备信息; 删除它 = 退出登录)":
        "[dbg] state.json : %s (credentials + device info; delete it = log out)",
    "[dbg] 提示: 启动游戏 = 静默续期/扫码 → 兑换384 → 管道 → 拉起, 一键全流程":
        "[dbg] Tip: Launch game = silent renew/QR → token exchange → pipe → start "
        "game, all in one click",
    "[x] 界面异常: %s": "[x] UI error: %s",
    "[x] 内部泵异常（已恢复）：%s": "[x] Internal pump error (recovered): %s",
    "[+] 检测到游戏管道会话 —— 游戏运行中": "[+] Game pipe session detected — game running",
    "[*] 游戏管道会话结束": "[*] Game pipe session ended",
    "[!] 网络路径解析失败：%s": "[!] Failed to resolve network route: %s",
    "[*] 网络路径变化: %s（%s）": "[*] Network route changed: %s (%s)",
    "[*] 网络路径: %s → %s": "[*] Network route: %s → %s",
    "[!] 对话框打开失败（可能已有一个在开）：%s":
        "[!] Could not open dialog (another one may already be open): %s",
    "[x] 验证码图片解码失败: %s": "[x] Failed to decode captcha image: %s",
    "[x] 缺少场景图 m_url，无法显示": "[x] Captcha scene image (m_url) missing, cannot show it",
    "[x] 未知验证码类型：%s": "[x] Unknown captcha type: %s",
    "[!] 手动模式需要填代理地址 —— 已按直连处理":
        "[!] Manual mode needs a proxy URL — falling back to direct",
    "[*] 网络设置已保存并即时生效": "[*] Network settings saved and applied",
    "[!] GitHub 地址未配置 —— config.json → gui.github_url":
        "[!] GitHub URL not configured — config.json → gui.github_url",
    "[*] 打开 GitHub: %s": "[*] Opening GitHub: %s",
    "[!] 已有任务在运行, 请先停止": "[!] A task is already running, stop it first",
    "[x] 任务断言失败: %s": "[x] Task assertion failed: %s",
    "[x] 任务异常：%s": "[x] Task error: %s",
    "[*] 已请求停止 (已拉起的游戏进程不受影响)":
        "[*] Stop requested (an already launched game is not affected)",
    "[dbg]   state.json 读取失败: %s": "[dbg]   failed to read state.json: %s",
    "[*] 前置条件检查:": "[*] Precondition check:",
    "[%s] 网络预检: %s": "[%s] Network preflight: %s",
    "静默续期": "silent renew",
    "[x] 无本地凭据 —— 续期无从谈起, 请点『扫码登录』完成首次登录":
        "[x] No local credentials — nothing to renew. Click \"QR login\" to log in "
        "first",
    "[+] 静默续期成功 (新凭据已写回 state.json)":
        "[+] Silent renew succeeded (new credentials saved to state.json)",
    "[x] 续期失败 —— 凭据已失效(官方启动器在别处登录过 / 放置过久)。请点『扫码登录』重新登录":
        "[x] Renew failed — credentials expired (logged in elsewhere with the "
        "official launcher / unused for too long). Click \"QR login\" to log in "
        "again",
    "[*] 扫码登录: 全新登录, 不依赖本地凭据 (凭据失效时也用它)":
        "[*] QR login: fresh login, no local credentials needed (also use it when "
        "credentials expired)",
    "[*] 请用手机 STOVE App 扫码 (二维码已在右侧显示)":
        "[*] Scan with the STOVE mobile app (QR code is shown on the right)",
    "[-] 二维码 %s — 重新生成": "[-] QR code %s — regenerating",
    "[*] 扫码已取消": "[*] QR login cancelled",
    "[+] 扫码登录成功 member_no=%s guid=%s(启动器级) nickname=%s":
        "[+] QR login succeeded member_no=%s guid=%s (launcher level) nickname=%s",
    "[*] 账号密码登录（provider_cd=SO）": "[*] Password login (provider_cd=SO)",
    "[*] 已取消": "[*] Cancelled",
    "[x] 登录失败 code=%s msg=%s": "[x] Login failed code=%s msg=%s",
    "[!] 服务端要求验证码（49700）—— 弹出验证码窗口":
        "[!] Server requires a captcha (49700) — opening captcha window",
    "[x] 验证码模块不可用: %s": "[x] Captcha module unavailable: %s",
    "[x] 验证码未通过": "[x] Captcha not passed",
    "[*] 拿到验证码 token（%d 字符），重试登录…":
        "[*] Got captcha token (%d chars), retrying login…",
    "[x] 带验证码仍失败 code=%s msg=%s": "[x] Still failing with captcha code=%s msg=%s",
    "    ⇒ token 未被接受：可能头名不对，或已过期/被消费":
        "    ⇒ token rejected: wrong header name, or expired / already used",
    "[+] 账号密码登录成功 member_no=%s guid=%s(启动器级) nickname=%s":
        "[+] Password login succeeded member_no=%s guid=%s (launcher level) "
        "nickname=%s",
    "[dbg] 凭据已写回 state.json": "[dbg] Credentials saved to state.json",
    "[!] 游戏会话进行中 —— 请先关闭游戏或点停止":
        "[!] A game session is active — close the game or click Stop first",
    "[x] 游戏安装路径/%s 缺失 —— 请先点『获取离线信息』探测, 点『选择游戏路径』手动指定, "
    "或改 config.json → game.install_root":
        "[x] Game install path / %s missing — click \"Collect offline info\" to "
        "detect it, \"Choose game path\" to set it manually, or edit config.json → "
        "game.install_root",
    "[+] 静默续期成功": "[+] Silent renew succeeded",
    "[*] 已取消 (管道保持监听)": "[*] Cancelled (pipe keeps listening)",
    "[+] 登录成功 member_no=%s guid=%s(启动器级) nickname=%s":
        "[+] Login succeeded member_no=%s guid=%s (launcher level) nickname=%s",
    "[!] 兑换失败 — 继续, 游戏后端极可能 41002":
        "[!] Token exchange failed — continuing, the game backend will very likely "
        "return 41002",
    "[*] REQUIRED_INFO 自检通过 (%d 字段) access len=%d":
        "[*] REQUIRED_INFO self-check passed (%d fields) access len=%d",
    "[+] 游戏已拉起 (直接启动主程序)": "[+] Game launched (main executable started directly)",
    "[dbg] 成功判据: %LOCALAPPDATA%\\STOVEPCSDK3\\logs\\STOVE_CHAOSZERO\\BaseSDK_*.log "
    "出现 Base_SetGameProfileCpp":
        "[dbg] Success criterion: Base_SetGameProfileCpp appears in "
        "%LOCALAPPDATA%\\STOVEPCSDK3\\logs\\STOVE_CHAOSZERO\\BaseSDK_*.log",
    "[x] 启动失败": "[x] Launch failed",
    "[+] 离线信息已写入 json: %s": "[+] Offline info written to json: %s",
    "[x] 未能定位游戏目录 —— 请点『选择游戏路径』手动指定，或手动修改 config.json 的 "
    "game.install_root（填包含 bin 子目录的那一层）":
        "[x] Could not locate the game folder — click \"Choose game path\", or edit "
        "game.install_root in config.json (the folder that contains bin)",
    "[*] 检测到安装路径: %s —— 写入 config.json":
        "[*] Install path detected: %s — writing to config.json",
    "[+] 已写入并即时生效 (%s %s)": "[+] Saved and applied (%s %s)",
    "[x] 写入 config.json 失败：%s": "[x] Failed to write config.json: %s",
    "[+] 已清除 %d 个本地文件, 恢复到分发初始状态:":
        "[+] Removed %d local file(s), reset to initial state:",
    "[*] 下次启动将进入首次登录流程 (QR); install_root 已置空, 用『获取离线信息』重新探测安装路径":
        "[*] Next launch starts with a fresh (QR) login; install_root cleared — use "
        "\"Collect offline info\" to detect the install path again",
    "[x] 导出反馈日志失败：%s": "[x] Failed to export feedback log: %s",
    "[+] 反馈日志已导出（已脱敏，可直接发送）: %s":
        "[+] Feedback log exported (redacted, safe to share): %s",
    "[dbg] 界面日志为明文（含凭据），外发请用上面这个文件":
        "[dbg] The on-screen log is plain text (contains credentials); share the "
        "file above instead",
    "[!] 启动动画素材缺失（assets/videos/*.mp4），跳过":
        "[!] Launch animation missing (assets/videos/*.mp4), skipped",
    "[!] 启动动画不可用：%s": "[!] Launch animation unavailable: %s",
    "[!] 启动动画播放失败：%s": "[!] Launch animation failed to play: %s",
    "[!] QR 读取失败: %s": "[!] Failed to read QR: %s",
    "[*] 打开本地二维码: %s": "[*] Opening local QR code: %s",
    "[dbg] 本地暂无 qr.png (面板空白)": "[dbg] No local qr.png yet (panel empty)",
    "[+] 二维码已生成: %s (%d bytes)": "[+] QR code generated: %s (%d bytes)",
    "[!] 二维码文件未能删除(可能被看图软件占用, 关掉它再试): %s (%s)":
        "[!] Could not delete the QR file (maybe an image viewer has it open; close "
        "it and retry): %s (%s)",
    "[*] 选择游戏路径: 请在弹出的窗口中选择游戏安装目录（包含 bin 子目录的那一层）":
        "[*] Choose game path: pick the game install folder in the dialog (the one "
        "that contains bin)",
    "[x] 打开目录选择窗口失败：%s": "[x] Failed to open folder picker: %s",
    "[*] 已取消选择游戏路径": "[*] Game path selection cancelled",
    "[!] 该目录下未找到 %s（%s）—— 仍将写入配置；请确认选的是包含 bin 子目录的那一层":
        "[!] %s not found in this folder (%s) — saving anyway; make sure you chose "
        "the folder that contains bin",
    "[+] 游戏路径已设定: %s (%s %s)": "[+] Game path set: %s (%s %s)",
    "[x] 托盘启用失败：%s": "[x] Failed to enable tray: %s",
    "[*] 托盘模式已启用：关闭窗口将先询问，再决定是否隐藏":
        "[*] Tray mode enabled: closing the window will ask whether to hide it",
    "[*] 托盘模式已关闭：关闭窗口将直接退出":
        "[*] Tray mode disabled: closing the window quits",
    "[*] 已隐藏到托盘 —— 程序仍在后台运行，游戏会话保持":
        "[*] Hidden to tray — still running in the background, game session kept",
    "[*] 界面语言已切换为英文": "[*] UI language switched to English",
    "[*] 界面语言已切换为中文": "[*] UI language switched to Chinese",
    "[dbg] 界面字体: %s": "[dbg] UI font: %s",
    "gui.font_file 不存在：%s": "gui.font_file does not exist: %s",
    "[!] 未找到可用的中文字体，中文可能显示为方块/缺字；"
    "可安装 Noto Sans CJK，或把字体文件放到 assets/fonts/ 下":
        "[!] No CJK font found, Chinese text may render with missing glyphs; "
        "install Noto Sans CJK, or put a font file into assets/fonts/",

    "最小化到任务栏": "Minimize to taskbar",
    "将把窗口最小化到任务栏，程序继续在后台运行。\n正在执行的任务与游戏会话不会中断。\n\n"
    "也可以直接点「退出」关闭启动器。":
        "The window will be minimized to the taskbar and the launcher keeps running "
        "in the background.\nRunning tasks and the game session are not "
        "interrupted.\n\nYou can also click \"Quit\" to close the launcher.",
    "最小化": "Minimize",
    "隐藏": "Hide",
    "[!] 托盘图标注册失败（Shell_NotifyIcon 返回失败），系统托盘里不会出现图标":
        "[!] Tray icon registration failed (Shell_NotifyIcon returned an error), no "
        "icon will appear in the system tray",
    "[!] Wine/Proton 下托盘图标依赖 Wine 的系统托盘桥接，KDE Plasma 等桌面上常常看不到图标":
        "[!] Under Wine/Proton the tray icon relies on Wine's system tray bridge and "
        "often does not show up on desktops such as KDE Plasma",
    "[*] 关闭窗口时将最小化到任务栏而不是隐藏，避免窗口找不回来（config.json → gui.tray_hide_mode）":
        "[*] Closing the window will minimize it to the taskbar instead of hiding it, "
        "so it can't get lost (config.json → gui.tray_hide_mode)",
    "[*] 已最小化到任务栏 —— 程序仍在后台运行，游戏会话保持":
        "[*] Minimized to taskbar — still running in the background, game session kept",

    # ---------------- tray_flet.py ----------------
    "托盘窗口初始化超时": "Tray window initialization timed out",
    "显示窗口": "Show window",
    "退出": "Quit",

    # ---------------- captcha.py ----------------
    "<非 base64>": "<not base64>",
    "[captcha] keys 无 captcha_key: %s": "[captcha] keys response has no captcha_key: %s",
    "[captcha] 第 %d 轮未通过，重来": "[captcha] round %d not passed, retrying",
    "[captcha] 题型=%s  第 %d/%d 步": "[captcha] type=%s  step %d/%d",
    "[captcha] 作答异常: %r": "[captcha] error while answering: %r",
    "[captcha] 用户放弃": "[captcha] cancelled by user",
    "[captcha] 提交答案（解码后: %s）": "[captcha] submitting answer (decoded: %s)",
    "[captcha] 拿到 token（%d 字符）": "[captcha] got token (%d chars)",
    "[captcha] code=0 但无 token: %s": "[captcha] code=0 but no token: %s",
    "[captcha] 还有下一步，继续": "[captcha] another step follows, continuing",
    "[captcha] 答错了，重新出题": "[captcha] wrong answer, fetching a new challenge",
    "[captcha] 未预期返回: %s": "[captcha] unexpected response: %s",
    "[captcha] 无法加载内置窗口（%s），请自行提供 ui_ask":
        "[captcha] could not load the built-in window (%s), please provide ui_ask",
    "=== 答案编码自检 ===": "=== answer encoding self-test ===",
    "=== 解码验证 ===": "=== decode check ===",

    # ---------------- czn_lite.py：配置 ----------------
    "配置以 %s 编码解码": "config decoded as %s",
    "已自动修复：路径键里的单反斜杠按字面处理":
        "auto-fixed: single backslashes in path keys taken literally",
    "路径键规范化后仍失败：%s": "still failing after normalizing path keys: %s",
    "严格解析失败：%s": "strict parse failed: %s",
    "已自动修复：去掉多余的尾逗号": "auto-fixed: removed trailing commas",
    "去尾逗号后仍失败：%s": "still failing after removing trailing commas: %s",
    "已自动修复：单反斜杠 + 多余的尾逗号": "auto-fixed: single backslashes + trailing commas",
    "路径键规范化+去尾逗号后仍失败：%s":
        "still failing after normalizing path keys + removing trailing commas: %s",
    "已自动修复：非法转义序列": "auto-fixed: invalid escape sequences",
    "通用修复后仍失败：%s": "still failing after generic fixes: %s",
    "配置无法解析，已退化为内置默认值": "config could not be parsed, using built-in defaults",
    "配置顶层不是 JSON 对象，已忽略": "config top level is not a JSON object, ignored",
    "未找到 config.json：%s": "config.json not found: %s",
    "读取 config.json 异常：%r": "error reading config.json: %r",

    # ---------------- czn_lite.py：网络 ----------------
    "启动": "startup",
    "winhttp 不可用": "winhttp unavailable",
    "WinHttpOpen 失败": "WinHttpOpen failed",
    "无可用的自动代理配置": "no automatic proxy configuration available",
    "WinHttpGetProxyForUrl 失败(err=%d)": "WinHttpGetProxyForUrl failed (err=%d)",
    "按 URL 求值成功": "evaluated for URL",
    "PAC/WPAD 判定直连": "PAC/WPAD says direct",
    "求值异常 %s": "evaluation error %s",
    "系统代理": "system proxy",
    "系统(WinINET)": "system (WinINET)",
    "系统(PAC)": "system (PAC)",
    "系统(WPAD)": "system (WPAD)",
    "配置里关掉了系统代理读取 → 直连": "system proxy reading disabled in config → direct",
    "读不到系统代理配置 → 直连": "cannot read system proxy config → direct",
    "PAC 求值失败（%s）→ 直连": "PAC evaluation failed (%s) → direct",
    "PAC 判定直连": "PAC says direct",
    "WPAD 判定直连": "WPAD says direct",
    "系统未启用代理 → 直连": "system proxy not enabled → direct",
    "命中系统绕过表 → 直连": "matched system bypass list → direct",
    "按域名覆盖": "per-host override",
    "%s → 直连": "%s → direct",
    "手动代理": "manual proxy",
    "network.manual_url 为空 → 直连": "network.manual_url is empty → direct",
    "命中 manual_bypass → 直连": "matched manual_bypass → direct",
    "默认直连": "default direct",
    "系统代理判定变化: %s → %s": "system proxy decision changed: %s → %s",
    "预检通过（%s，%dms）": "preflight OK (%s, %dms)",
    "预检失败（%s）：%s": "preflight failed (%s): %s",
    "网络：解析失败（%s）": "Network: resolve failed (%s)",
    "网络：%s（%s）": "Network: %s (%s)",

    # ---------------- czn_lite.py：反馈日志 ----------------
    "CZN Launcher Lite 会话日志（已脱敏）\n": "CZN Launcher Lite session log (redacted)\n",
    "启动 %s | 版本 %s | 脱敏 %s\n": "started %s | version %s | redaction %s\n",
    "(未标注)": "(unspecified)",
    "关（明文）": "off (plain text)",
    "开": "on",
    "(未启用)": "(disabled)",
    "(无)": "(none)",
    "(读取失败)": "(read failed)",
    "(未设置)": "(not set)",
    "CZN Launcher Lite 反馈日志": "CZN Launcher Lite feedback log",
    "生成时间 : %s": "Generated : %s",
    "版本     : %s": "Version   : %s",
    "可执行   : %s": "Executable: %s",
    "冻结运行 : %s": "Frozen    : %s",
    "脱敏状态 : %s": "Redaction : %s",
    "★ 未脱敏（含明文凭据，切勿外发）":
        "★ NOT redacted (contains plain-text credentials, do not share)",
    "已脱敏，可直接发送": "redacted, safe to share",
    "说明     : 本文件按字段级规则脱敏：令牌/密码只保留长度，邮箱保留首字母与域名，"
    "member_no/guid 保留后几位，会话类 ID 保留前 8 位。":
        "Note      : redacted per field: tokens/passwords keep only their length, "
        "emails keep the first letter and domain, member_no/guid keep the last few "
        "digits, session IDs keep the first 8 chars.",
    "---- 环境快照 ----": "---- environment snapshot ----",
    "---- 事件流 ----": "---- events ----",

    # ---------------- czn_lite.py：安装路径 ----------------
    "去掉首尾空白/引号：%r -> %r": "stripped whitespace/quotes: %r -> %r",
    "正斜杠已转为反斜杠": "forward slashes converted to backslashes",
    "指向了 exe 文件，上跳两级取游戏根": "pointed at the exe, going up two levels to the game root",
    "指向了 bin 目录，上跳一级取游戏根": "pointed at bin, going up one level to the game root",
    "normpath：%r -> %r": "normpath: %r -> %r",
    "install_root 为空": "install_root is empty",
    "非 Windows 环境": "not running on Windows",
    "注册表 %s 读取失败：%s": "registry %s read failed: %s",
    "注册表 GamePath 为空": "registry GamePath is empty",
    "注册表 %s\\GamePath": "registry %s\\GamePath",
    "注册表 GamePath=%r 下未找到游戏主程序（%s）":
        "game executable not found under registry GamePath=%r (%s)",
    "全部失败 —— 需在 config.json 里设置 game.install_root":
        "all attempts failed — set game.install_root in config.json",
    "注册表: %s": "registry: %s",
    "可用盘符: %s": "drives: %s",
    "探测目标: %s": "probe target: %s",
    "异常 %s -> %r": "error %s -> %r",
    "命中 %s -> %s": "hit %s -> %s",
    "探测模式全部未命中（共 %d 条 × %d 盘符）":
        "no probe pattern matched (%d patterns × %d drives)",

    # ---------------- czn_lite.py：凭据 / 注册表 ----------------
    "[+] 已迁移旧凭据：%s -> %s": "[+] Migrated old credentials: %s -> %s",
    "[!] 旧凭据迁移失败（不影响启动）：%s":
        "[!] Old credential migration failed (launch not affected): %s",
    "[*] 全新环境：已生成并写入 CallerDetail 安装指纹":
        "[*] Fresh environment: generated and saved a CallerDetail install fingerprint",
    "[!] CallerDetail 写注册表失败（本次请求仍携带生成值）：%s":
        "[!] Failed to write CallerDetail to the registry (this request still uses "
        "the generated value): %s",
    "[*] CallerDetail 已轮换（自愈重试）": "[*] CallerDetail rotated (self-healing retry)",
    "[!] CallerDetail 轮换写注册表失败：%s":
        "[!] Failed to write rotated CallerDetail to the registry: %s",
    "[!] 读取 MachineGuid 失败：%s": "[!] Failed to read MachineGuid: %s",
    "[+] 已从官方启动器日志导入 guid：%s": "[+] Imported guid from the official launcher log: %s",
    "PINE key 必须是 16 字节（32 hex）": "PINE key must be 16 bytes (32 hex)",

    # ---------------- czn_lite.py：登录 / 令牌 ----------------
    "令牌续期": "token renewal",
    "兑换游戏级令牌": "game token exchange",
    "[%s] 非 JSON 响应 %d: %s": "[%s] non-JSON response %d: %s",
    "[!] 服务端要求图片验证码": "[!] Server requires an image captcha",
    "[signin] 验证码三次未通过": "[signin] captcha failed three times",
    "[captcha] 服务端未返回验证码图片地址，验证码流程不可用；请使用扫码登录":
        "[captcha] server returned no captcha image URL, captcha flow unavailable; "
        "please use QR login",
    "[+] 验证码图片已保存：%s（%d 字节）": "[+] Captcha image saved: %s (%d bytes)",
    "验证码图片已打开，输入图中字符：": "Captcha image opened, enter the characters shown: ",
    "[captcha] 校验响应中没有 token: %s": "[captcha] no token in verify response: %s",
    "[*] 临时验证码图片已清理：%s": "[*] Temporary captcha image removed: %s",
    "[!] 没有可用的 refresh_token，跳过续期": "[!] No refresh_token available, skipping renew",
    "[!] 续期失败 code=%s msg=%s": "[!] Renew failed code=%s msg=%s",
    "[!] 44010 表示该 refresh_token 已失效（官方启动器在别处登录过同一账号，或凭据放置过久），请重新扫码登录":
        "[!] 44010 means this refresh_token is no longer valid (the same account "
        "logged in elsewhere with the official launcher, or it was unused for too "
        "long); please log in again with QR",
    "[+] 续期成功：member_no=%s user_id=%s": "[+] Renew succeeded: member_no=%s user_id=%s",
    "[dbg][gc/check] Transaction-ID = device_key = %s（会话级同值）":
        "[dbg][gc/check] Transaction-ID = device_key = %s (same for the whole session)",
    "[+] 启动器级令牌长度 %d（仅此级别可通过 gc/check 鉴权）":
        "[+] Launcher-level token length %d (only this level passes gc/check auth)",
    "[+] 游戏级令牌兑换成功，长度 %d": "[+] Game-level token exchanged, length %d",
    "[!] gc/v1.4/check 未返回令牌（HTTP %s；401=鉴权失败，400000=令牌级别不符），回退启动器级令牌":
        "[!] gc/v1.4/check returned no token (HTTP %s; 401=auth failed, "
        "400000=wrong token level), falling back to the launcher-level token",
    "[!] gc/v1.4/check 异常，回退启动器级令牌：%s":
        "[!] gc/v1.4/check error, falling back to the launcher-level token: %s",
    "[!] 没有 refresh_token，无法兑换游戏级令牌":
        "[!] No refresh_token, cannot exchange a game-level token",
    "[!] 刷新失败 code=%s msg=%s": "[!] Refresh failed code=%s msg=%s",
    "[+] 兜底刷新成功：member_no=%s user_id=%s":
        "[+] Fallback refresh succeeded: member_no=%s user_id=%s",
    "[+] 游戏级令牌已应用：guid=%s member_no=%s":
        "[+] Game-level token applied: guid=%s member_no=%s",
    "[!] 未能确定 guid，游戏登录极可能报 41002；可在 state.json 中写入 \"guid\": \"...\" 显式指定":
        "[!] Could not determine guid, the game login will very likely fail with "
        "41002; you can set \"guid\": \"...\" in state.json explicitly",
    "[!] 官方日志中没有 REQUIRED_INFO 明文，reg_dt/birth_dt 可能缺失（41002 风险）":
        "[!] No plain REQUIRED_INFO in the official log, reg_dt/birth_dt may be "
        "missing (41002 risk)",
    "[+] 已从官方日志补齐账号字段：%s": "[+] Filled account fields from the official log: %s",
    "[!] 静默续期失败：%s": "[!] Silent renew failed: %s",

    # ---------------- czn_lite.py：管道 / 拉起 ----------------
    "[pipesrv] 监听 %s": "[pipesrv] listening on %s",
    "[pipesrv] 忽略未知包 %d": "[pipesrv] ignoring unknown packet %d",
    "[pipesrv] 会话异常：%s": "[pipesrv] session error: %s",
    "[pipesrv] 游戏进程 %s 已退出，取消挂起读取以结束会话":
        "[pipesrv] game process %s exited, cancelling pending read to end the session",
    "游戏进程退出，结束管道会话": "game process exited, ending pipe session",
    "[pipesrv] 收到 1000 握手（%d 字节）": "[pipesrv] received 1000 handshake (%d bytes)",
    "[dbg][pipesrv] 1000 内容：%s": "[dbg][pipesrv] 1000 content: %s",
    "[pipesrv] 1000 中没有 publicKey：%s": "[pipesrv] no publicKey in 1000: %s",
    "[pipesrv] 公钥已接收（%d 字符）": "[pipesrv] public key received (%d chars)",
    "[pipesrv] 握手完成（2000/2001 已推送）": "[pipesrv] handshake complete (2000/2001 sent)",
    "[x] 无法拉起：游戏目录未配置或 %s 不存在":
        "[x] Cannot launch: game folder not set or %s does not exist",
    "    期望 %s = %s": "    expected %s = %s",
    "    该目录存在   = %s": "    folder exists = %s",
    "    其下 bin     = %s": "    bin inside    = %s",
    "    提示：请在 config.json 里设置 game.install_root（填包含 bin 子目录的那一层）。":
        "    Hint: set game.install_root in config.json (the folder that contains bin).",
    "[launch] 游戏进程已创建（ShellExecuteExW，句柄 %s）":
        "[launch] game process created (ShellExecuteExW, handle %s)",
    "[!] ShellExecuteExW 失败（Win32 错误码 %d），回退 CreateProcessW 直启":
        "[!] ShellExecuteExW failed (Win32 error %d), falling back to CreateProcessW",
    "[!] ShellExecuteExW %d 秒未返回（可能被残留进程或隐藏对话框阻塞）":
        "[!] ShellExecuteExW did not return within %d s (maybe blocked by a leftover "
        "process or a hidden dialog)",
    "[+] 检测到 %s 已在运行，视为已拉起": "[+] %s is already running, treating as launched",
    "[launch] 游戏进程已创建（CreateProcessW，pid=%s）":
        "[launch] game process created (CreateProcessW, pid=%s)",
    "[x] 拉起失败：%s（file=%s dir=%s）": "[x] Launch failed: %s (file=%s dir=%s)",
    "[launch] 诊断模式：stdout/stderr → %s": "[launch] diagnostic mode: stdout/stderr → %s",
    "[launch] 主程序 pid=%s": "[launch] main executable pid=%s",
    "[!] 缺少游戏级令牌，回退启动器级（游戏后端将报 41002）":
        "[!] No game-level token, falling back to launcher level (the game backend "
        "will return 41002)",
    "[REQUIRED_INFO] 缺少必填字段 %s": "[REQUIRED_INFO] missing required field %s",
    "[REQUIRED_INFO] %s 必须是数字字符串，实际 %s":
        "[REQUIRED_INFO] %s must be a numeric string, got %s",
    "[!] REQUIRED_INFO 含未知字段 %s（协议表中不存在）":
        "[!] REQUIRED_INFO has unknown field %s (not in the protocol table)",

    # ---------------- czn_lite.py：自检 / 控制台 ----------------
    "=== DRY RUN：管道握手 + 环境变量组装验证 ===":
        "=== DRY RUN: pipe handshake + environment assembly check ===",
    "[+] 环境变量组装 OK（%d 个变量，令牌来自游戏级）":
        "[+] Environment assembled OK (%d variables, game-level token)",
    "读取 MachineGuid 失败": "failed to read MachineGuid",
    "<非 Windows>": "<not Windows>",
    "[+] REQUIRED_INFO 校验 OK（%d 字段，游戏级令牌）":
        "[+] REQUIRED_INFO check OK (%d fields, game-level token)",
    "aesKey 须不少于 32 字符": "aesKey must be at least 32 characters",
    "[+] 管道握手自测 OK（1000→2000→2001，1001 只收不应答）":
        "[+] Pipe handshake self-test OK (1000→2000→2001, 1001 receive-only)",
    "[+] ShellExecute 参数：file=%s dir=%s（主程序无参数）":
        "[+] ShellExecute params: file=%s dir=%s (no arguments)",
    "[+] %s 存在：%s": "[+] %s exists: %s",
    "czn-lite 控制台版（与 GUI 共用同一套核心逻辑）":
        "czn-lite console version (shares the core logic with the GUI)",
    "只运行管道保活服务（配合已运行的游戏）":
        "only run the pipe keep-alive service (for an already running game)",
    "自检：验证管道握手与环境变量组装，不登录不联网":
        "self-test: check pipe handshake and environment assembly, no login / network",
    "不联网：仅用 state.json 构建诊断数据，绝不轮换凭据":
        "offline: build diagnostics from state.json only, never rotates credentials",
    "完成登录与兑换后停止，不拉起游戏": "stop after login and token exchange, don't launch the game",
    "显式指定 REQUIRED_INFO 的 guid（默认自动导入）":
        "explicit guid for REQUIRED_INFO (imported automatically by default)",
    "诊断：重定向游戏进程 stdout 到文件": "diagnostics: redirect the game's stdout to a file",
    "[*] --offline：仅用 state.json 构建诊断数据，不联网":
        "[*] --offline: building diagnostics from state.json only, no network",
    "[*] 无有效凭据，进入二维码扫码登录（手机 STOVE App）":
        "[*] No valid credentials, starting QR login (STOVE mobile app)",
    "[+] 二维码已保存：%s（%d 字节）": "[+] QR code saved: %s (%d bytes)",
    "[+] 扫码地址：%s": "[+] QR URL: %s",
    "[-] 二维码已%s，重新生成": "[-] QR code %s, regenerating",
    "[*] 临时二维码已清理：%s": "[*] Temporary QR code removed: %s",
    "[+] 登录成功 member_no=%s guid=%s（启动器级）nickname=%s":
        "[+] Login succeeded member_no=%s guid=%s (launcher level) nickname=%s",
    "[*] 兑换游戏级令牌：signin(RT) → gc/v1.4/check…":
        "[*] Exchanging game-level token: signin(RT) → gc/v1.4/check…",
    "[!] 兑换失败，游戏后端极可能报 41002":
        "[!] Token exchange failed, the game backend will very likely return 41002",
    "[*] REQUIRED_INFO 自检通过（%d 字段）": "[*] REQUIRED_INFO self-check passed (%d fields)",
    "    guid=%s member_no=%s provider_cd=%s 令牌长度=%d":
        "    guid=%s member_no=%s provider_cd=%s token length=%d",
    "[*] 环境变量已组装（%d 个）": "[*] Environment assembled (%d variables)",
    "[!] --keepalive-only 需要真实令牌，不能与 --offline 同用":
        "[!] --keepalive-only needs real tokens and cannot be combined with --offline",
    "[*] --keepalive-only：只运行管道保活服务（不拉起游戏）":
        "[*] --keepalive-only: running the pipe keep-alive service only (no game launch)",
    "[*] 管道保活中，Ctrl+C 退出": "[*] Pipe keep-alive running, Ctrl+C to quit",
    "\n[*] 退出": "\n[*] Exit",
    "[*] --offline/--no-launch：停在启动前": "[*] --offline/--no-launch: stopping before launch",
    "[*] 3 秒后拉起游戏…": "[*] Launching the game in 3 seconds…",
    "[+] 游戏已拉起（直接启动主程序）": "[+] Game launched (main executable started directly)",
    "[-] 拉起失败": "[-] Launch failed",
    "[*] 主进程保活中，Ctrl+C 退出（游戏可继续运行）":
        "[*] Keeping the main process alive, Ctrl+C to quit (the game keeps running)",
}
