# -*- coding: utf-8 -*-
"""Flet main application window, navigation, worker task orchestration, and tray lifecycle."""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import queue
import threading
import time
from pathlib import Path

import flet as ft

import modloader
from core import config, events, i18n, paths, platform_utils
from core.i18n import lazy, t
from launcher import auth as auth_mod
from launcher import captcha as cap
from launcher import game, runner
from ui.components import dialogs
from ui.components.log_drawer import LogDrawer
from ui.components.theme import (
    C_ACCENT,
    C_BG,
    C_BORDER,
    C_DIM,
    C_FG,
    C_PANEL,
    C_PANEL_2,
    TAG_COLOR,
    pick_tag,
    status_color_for_key,
)
from ui.views.home_view import HomeView
from ui.views.mods_view import ModsView
from ui.views.settings_view import SettingsView


_WINDOW_DEFAULT_WIDTH = 1120
_WINDOW_DEFAULT_HEIGHT = 680
_WINDOW_MIN_WIDTH = 920
_WINDOW_MIN_HEIGHT = 600
_WINDOW_SAVE_DELAY = 0.6


def _virtual_screen_size() -> tuple[int, int]:
    """Return the virtual desktop size in logical pixels, or (0, 0) if unknown."""
    if os.name != "nt":
        return (0, 0)
    try:
        import ctypes

        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(78)), int(user32.GetSystemMetrics(79))
    except Exception:
        return (0, 0)


def _primary_work_area_size() -> tuple[int, int]:
    """Return the primary monitor work area (excluding taskbar), or (0, 0)."""
    if os.name != "nt":
        return (0, 0)
    try:
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        ok = ctypes.windll.user32.SystemParametersInfoW(
            48, 0, ctypes.byref(rect), 0  # SPI_GETWORKAREA
        )
        if ok:
            return int(rect.right - rect.left), int(rect.bottom - rect.top)
    except Exception:
        pass
    return (0, 0)


def _default_window_chrome() -> tuple[float, float]:
    """Estimate native frame size (width, height) for a standard resizable window."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        frame_w = int(user32.GetSystemMetrics(32))  # SM_CXSIZEFRAME
        frame_h = int(user32.GetSystemMetrics(33))  # SM_CYSIZEFRAME
        padded = int(user32.GetSystemMetrics(92))  # SM_CXPADDEDBORDER
        caption = int(user32.GetSystemMetrics(4))  # SM_CYCAPTION
        w = 2.0 * (frame_w + padded)
        h = float(caption + 2 * (frame_h + padded))
        if 8 <= w <= 200 and 16 <= h <= 200:
            return w, h
    except Exception:
        pass
    return 16.0, 39.0


class _LineWriter(io.TextIOBase):
    """Redirect stdout from worker threads line-by-line into the GUI queue."""

    def __init__(self, sink):
        self._sink = sink
        self._buf = ""

    def write(self, s):
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._sink(line.rstrip("\r"))
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


class App:
    """Main Flet GUI application controller."""

    def __init__(self, page: ft.Page):
        self.page = page
        self.q: queue.Queue = queue.Queue()
        self._busy = threading.Event()
        self._cancel = threading.Event()
        self.srv = None
        self._in_game = False
        self._tray = None
        self._tray_intents: "queue.Queue[str] | None" = None
        self._status_spec: tuple[str, dict] = ("status.ready", {})
        self._i18n_texts: list[tuple[ft.Text, str]] = []
        self._active_tab = "home"
        self._mods_check_busy = threading.Event()
        self._picker = ft.FilePicker()
        # Window geometry is persisted under Wine/Proton too: the native frame
        # offset is learned from resize events at runtime (not assumed from
        # Windows metrics) and sizes are clamped to the current desktop.
        self._win_persist = True
        self._win_outer_w = _WINDOW_DEFAULT_WIDTH
        self._win_outer_h = _WINDOW_DEFAULT_HEIGHT
        self._win_chrome_w: float | None = None
        self._win_chrome_h: float | None = None
        self._win_maximized = False
        self._win_save_timer: threading.Timer | None = None
        self._win_ready = False
        self._win_ready_timer: threading.Timer | None = None
        if self._win_persist:
            saved_w = config.get_int("ui", "window_width", default=0)
            saved_h = config.get_int("ui", "window_height", default=0)
            screen_w, screen_h = _virtual_screen_size()
            if screen_w > 0:
                saved_w = min(saved_w, screen_w)
            if screen_h > 0:
                saved_h = min(saved_h, screen_h)
            if saved_w >= _WINDOW_MIN_WIDTH and saved_h >= _WINDOW_MIN_HEIGHT:
                self._win_outer_w = saved_w
                self._win_outer_h = saved_h
        self._win_saved = (self._win_outer_w, self._win_outer_h)
        if self._win_persist:
            # Ignore transient geometry during the first layout pass so a startup
            # resize event can never persist an intermediate window size.
            ready_timer = threading.Timer(1.0, self._mark_window_ready)
            ready_timer.daemon = True
            ready_timer.start()
            self._win_ready_timer = ready_timer

        p = self.page
        p.title = t("app.window_title")
        p.bgcolor = C_BG
        p.padding = 0
        p.theme_mode = ft.ThemeMode.DARK

        custom_font = str(config.get("ui", "font_file", default="") or "").strip()
        family, font_path, font_note, missing_custom = platform_utils.resolve_ui_font(
            paths.app_dir(), custom_font=custom_font
        )
        if missing_custom:
            config.CONFIG_NOTES.append(lazy("gui.font_missing_cfg", path=missing_custom))
        self._font_family = family
        self._font_note = font_note
        if font_path:
            p.fonts = {family: font_path}
        p.theme = ft.Theme(
            font_family=family,
            color_scheme_seed=C_ACCENT,
            color_scheme=ft.ColorScheme(
                primary=C_ACCENT,
                on_primary="#ffffff",
                surface=C_PANEL,
                on_surface=C_FG,
                surface_container=C_PANEL_2,
                on_surface_variant=C_DIM,
                outline=C_BORDER,
            ),
            scaffold_bgcolor=C_BG,
            dialog_theme=ft.DialogTheme(bgcolor=C_PANEL),
        )

        p.window.width = self._win_outer_w
        p.window.height = self._win_outer_h
        p.window.min_width = _WINDOW_MIN_WIDTH
        p.window.min_height = _WINDOW_MIN_HEIGHT
        p.window.prevent_close = True
        icon_path = paths.icon_file()
        if icon_path:
            p.window.icon = str(icon_path)
        p.window.on_event = self._on_window_event
        p.on_resize = self._on_page_resize
        p.on_error = self._on_page_error

        events.set_event_sink(self._on_event)
        self._build_ui()
        p.run_task(self._pump)
        self._welcome()

    def _reg_text(self, key: str, **text_kw) -> ft.Text:
        ctrl = ft.Text(t(key), **text_kw)
        self._i18n_texts.append((ctrl, key))
        return ctrl

    def _build_ui(self, first: bool = True) -> None:
        p = self.page
        self._i18n_texts = []

        self.lbl_lang_btn = ft.Text(
            "中文" if i18n.is_en() else "English", size=13, no_wrap=True
        )
        self.btn_lang = ft.TextButton(
            content=ft.Row(
                [ft.Icon(ft.Icons.TRANSLATE, size=16), self.lbl_lang_btn],
                spacing=5,
                tight=True,
            ),
            height=34,
            on_click=self._switch_language,
            tooltip=t("nav.lang_tooltip"),
            style=ft.ButtonStyle(color=C_DIM),
        )
        self.tray_switch = ft.Switch(
            label=t("nav.tray"),
            value=False,
            scale=0.85,
            on_change=self._toggle_tray,
        )

        # Navigation buttons
        self._nav_buttons: dict[str, ft.TextButton] = {}
        for tab_id, key, icon in (
            ("home", "nav.home", ft.Icons.HOME_OUTLINED),
            ("mods", "nav.mods", ft.Icons.EXTENSION_OUTLINED),
            ("logs", "nav.logs", ft.Icons.TERMINAL),
            ("settings", "nav.settings", ft.Icons.SETTINGS_OUTLINED),
        ):
            btn = ft.TextButton(
                content=ft.Row(
                    [ft.Icon(icon, size=16), self._reg_text(key, size=13, no_wrap=True)],
                    spacing=5,
                    tight=True,
                ),
                height=34,
                on_click=lambda e, tid=tab_id: self._switch_tab(tid),
                style=ft.ButtonStyle(
                    color=C_FG if tab_id == self._active_tab else C_DIM,
                    bgcolor=C_PANEL_2 if tab_id == self._active_tab else None,
                    shape=ft.RoundedRectangleBorder(radius=8),
                ),
            )
            self._nav_buttons[tab_id] = btn

        head = ft.Container(
            padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            content=ft.Row(
                [
                    ft.Column(
                        [
                            self._reg_text(
                                "app.brand_name",
                                size=20,
                                weight=ft.FontWeight.BOLD,
                                color=C_FG,
                                no_wrap=True,
                            ),
                            self._reg_text(
                                "app.subtitle", size=11.5, color=C_DIM, no_wrap=True
                            ),
                        ],
                        spacing=0,
                    ),
                    ft.Container(width=16),
                    *self._nav_buttons.values(),
                    ft.Container(expand=True),
                    ft.TextButton(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.CODE, size=16),
                                ft.Text("GitHub", size=13, no_wrap=True),
                            ],
                            spacing=5,
                            tight=True,
                        ),
                        height=34,
                        on_click=self._open_github,
                        style=ft.ButtonStyle(color=C_DIM),
                    ),
                    ft.TextButton(
                        content=ft.Row(
                            [
                                ft.Icon(ft.Icons.HELP_OUTLINE, size=16),
                                self._reg_text("nav.help", size=13, no_wrap=True),
                            ],
                            spacing=5,
                            tight=True,
                        ),
                        height=34,
                        on_click=self._open_help,
                        style=ft.ButtonStyle(color=C_DIM),
                    ),
                    self.btn_lang,
                    ft.Container(width=4),
                    self.tray_switch,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        # Shared LogDrawer + Views
        self.log_drawer = LogDrawer(
            font_family=self._font_family,
            reg_text=self._reg_text,
            on_export_click=self._export_log,
            log_msg=self.log_msg,
            on_latest_line=self._update_latest_log,
        )
        self.home_view = HomeView(
            reg_text=self._reg_text,
            log_msg=self.log_msg,
            on_launch_click=self._on_launch_click,
            on_renew_click=lambda e: self._run_task(self._task_renew),
            on_stop_click=self._stop,
            on_collect_click=lambda e: self._run_task(self._task_collect),
            on_reset_click=self._confirm_reset,
            on_qrlogin_click=lambda e: self._run_task(self._task_qrlogin),
            on_googlelogin_click=lambda e: self._run_task(self._task_google_login),
            on_pwdlogin_click=lambda e: self._run_task(self._task_pwdlogin),
            on_choose_path_click=self.choose_game_path,
        )
        self.mods_view = ModsView(
            reg_text=self._reg_text,
            log_msg=self.log_msg,
            on_request_refresh=self._refresh_mods_status_async,
            on_config_changed=lambda: self.home_view.refresh_launch_badge(),
        )
        self.settings_view = SettingsView(
            reg_text=self._reg_text,
            log_msg=self.log_msg,
            on_choose_path=self.choose_game_path,
            on_collect_offline=lambda e: self._run_task(self._task_collect),
            on_clear_offline=self._confirm_reset,
            on_switch_language=self._switch_language,
            on_toggle_tray=self._toggle_tray_from_settings,
            on_toggle_tray_confirm=self._toggle_tray_confirm,
            on_toggle_launch_video=self._toggle_launch_video,
            on_change_launch_video_volume=self._change_launch_video_volume,
            on_exe_restored=lambda: self._refresh_mods_status_async(force=True),
        )

        self._tab_containers = {
            "home": ft.Container(
                content=self.home_view.control,
                expand=True,
                visible=True,
            ),
            "mods": ft.Container(
                content=self.mods_view.control,
                expand=True,
                visible=False,
            ),
            "logs": ft.Container(
                content=self.log_drawer.control,
                expand=True,
                visible=False,
            ),
            "settings": ft.Container(
                content=self.settings_view.control,
                expand=True,
                visible=False,
            ),
        }

        body_stack = ft.Stack(
            list(self._tab_containers.values()),
            expand=True,
            fit=ft.StackFit.EXPAND,
        )

        self.status_dot = ft.Container(
            width=8, height=8, border_radius=4, bgcolor=C_DIM
        )
        self.status_text = ft.Text(
            t("status.ready"),
            size=12,
            color=C_FG,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        self._latest_log_text = ft.Text(
            t("home.latest_log_empty"),
            size=11.5,
            font_family="Consolas",
            color=C_DIM,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        status_bar = ft.Container(
            margin=ft.Margin.only(left=16, right=16, bottom=12, top=8),
            padding=ft.Padding.only(left=12, right=8),
            height=38,
            bgcolor=C_PANEL,
            border_radius=10,
            border=ft.Border.all(1, C_BORDER),
            content=ft.Row(
                [
                    self.status_dot,
                    self.status_text,
                    ft.Container(width=1, height=16, bgcolor=C_BORDER),
                    ft.Icon(ft.Icons.TERMINAL, size=14, color=C_DIM),
                    self._latest_log_text,
                    ft.TextButton(
                        content=self._reg_text("home.open_logs", size=11.5, color="#8ab4ff", no_wrap=True),
                        height=26,
                        on_click=lambda e: self._switch_tab("logs"),
                        style=ft.ButtonStyle(
                            padding=ft.Padding.symmetric(horizontal=8, vertical=0),
                            shape=ft.RoundedRectangleBorder(radius=6),
                        ),
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        p.add(head, body_stack, status_bar)
        self._refresh_path_display(do_update=False)
        self.home_view.apply_qr_size(p.width or 1180, p.height or 720)
        if first and config.get_bool("ui", "tray_enabled", default=False):
            self._tray_on()

    def _switch_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_containers:
            return
        self._active_tab = tab_id
        for tid, cont in self._tab_containers.items():
            cont.visible = tid == tab_id
            cont.update()
        for tid, btn in self._nav_buttons.items():
            btn.style.color = C_FG if tid == tab_id else C_DIM
            btn.style.bgcolor = C_PANEL_2 if tid == tab_id else None
            btn.update()
        if tab_id != "home":
            self.page.run_task(self.home_view.stop_launch_video)
        if tab_id == "mods":
            self._refresh_mods_status_async(force=False)
        elif tab_id == "home":
            self.home_view.refresh_launch_badge()

    def _switch_language(self, e=None) -> None:
        new = "zh" if i18n.is_en() else "en"
        i18n.set_language(new)
        config_err = None
        try:
            config.save_ui_setting("language", new)
        except Exception as exc:
            config_err = exc

        p = self.page
        p.title = t("app.window_title")
        for ctrl, key in self._i18n_texts:
            ctrl.value = t(key)
        self.lbl_lang_btn.value = "中文" if i18n.is_en() else "English"
        self.btn_lang.tooltip = t("nav.lang_tooltip")
        self.tray_switch.label = t("nav.tray")
        self.home_view.refresh_i18n(
            in_game=self._in_game, busy=self._busy.is_set()
        )
        self.mods_view.refresh_i18n()
        self.settings_view.refresh_i18n()
        self._refresh_path_display(do_update=False)
        self.log_drawer.rerender_i18n()
        p.update()

        if config_err is not None:
            self.log_msg("gui.log.config_write_err", err=config_err)
        self.log_msg(
            "gui.log.lang_switched_en" if new == "en" else "gui.log.lang_switched_zh"
        )
        if self._in_game:
            self.set_status("status.game_running_pipe")
        elif self._busy.is_set():
            cur_key, cur_kw = self._status_spec
            self.set_status(cur_key, **cur_kw)
        else:
            self.set_status("status.lang_switched")

    async def _pump(self) -> None:
        while True:
            try:
                logs, status, btns = [], None, None
                path_dirty = False
                qr_dirty = False
                account_dirty = False
                mods_detail = None
                try:
                    while True:
                        kind, payload = self.q.get_nowait()
                        if kind == "log":
                            logs.append(payload)
                        elif kind == "status":
                            status = payload
                        elif kind == "btns":
                            btns = payload
                        elif kind == "path":
                            path_dirty = True
                        elif kind == "qr":
                            qr_dirty = True
                        elif kind == "account":
                            account_dirty = True
                        elif kind == "mods_detail":
                            mods_detail = payload
                except queue.Empty:
                    pass

                if logs:
                    self.log_drawer.append_entries(logs)
                if status is not None:
                    self._apply_status(status)
                if btns is not None:
                    self._set_buttons(btns)
                if path_dirty:
                    self._refresh_path_display()
                if qr_dirty:
                    self.home_view.refresh_qr()
                if account_dirty:
                    self.home_view.refresh_account()
                if mods_detail is not None:
                    self.mods_view.apply_patch_detail(mods_detail)

                in_game = bool(
                    self.srv is not None and self.srv.handshake_done.is_set()
                )
                if in_game != self._in_game:
                    self._in_game = in_game
                    if in_game:
                        self.log_msg("gui.log.pipe_session_start")
                        self.set_status("status.game_running_pipe")
                    else:
                        self.log_msg("gui.log.pipe_session_end")
                        if not self._busy.is_set():
                            self.set_status("status.ready")
                    self.home_view.update_launch_btn(
                        in_game=self._in_game, busy=self._busy.is_set()
                    )

                self._drain_tray()
                self.home_view.watch_qr()
            except Exception as e:
                try:
                    self.log_msg("gui.log.pump_error", err=e)
                except Exception:
                    pass
            await asyncio.sleep(0.1)

    def log_msg(self, key: str, /, **kwargs) -> None:
        self.q.put(("log", ("msg", key, kwargs)))

    def log_fmt(self, tpl: str, /, **kwargs) -> None:
        self.q.put(("log", ("fmt", tpl, kwargs)))

    def log_line(self, msg: str) -> None:
        self.q.put(("log", ("raw", str(msg), i18n.lang())))

    def set_status(self, key: str, /, **kwargs) -> None:
        self.q.put(("status", (key, kwargs)))

    def _update_latest_log(self, line: str) -> None:
        text = str(line or "").strip()
        if not text:
            return
        self._latest_log_text.value = text
        self._latest_log_text.color = TAG_COLOR.get(pick_tag(text), C_FG)
        if self._latest_log_text.page:
            self._latest_log_text.update()

    def _apply_status(self, spec: tuple[str, dict]) -> None:
        key, kwargs = spec
        self._status_spec = (key, kwargs)
        text = t(key, **kwargs)
        self.status_text.value = text
        self.status_dot.bgcolor = status_color_for_key(key)
        self.status_dot.update()
        self.status_text.update()
        if self._tray is not None and config.get_bool(
            "ui", "tray_tooltip_running", default=True
        ):
            self._tray.set_tip("%s — %s" % (t("app.brand_name"), text))

    def _on_page_error(self, e) -> None:
        self.log_msg("gui.log.ui_error", err=getattr(e, "data", e))

    def _set_buttons(self, running: bool) -> None:
        self.home_view.set_busy(running=running, in_game=self._in_game)
        self.settings_view.set_busy(running=running)

    def _welcome(self) -> None:
        self.log_msg("gui.log.ready")
        cfg_file = config.get_config_file()
        self.log_fmt(
            "[dbg] config      : {cfg}",
            cfg=(cfg_file if cfg_file.exists() else lazy("gui.log.cfg_builtin_only")),
        )
        for _n in config.CONFIG_NOTES:
            self.log_msg("gui.log.cfg_note", note=_n)
        if self._font_note:
            self.log_msg("gui.log.ui_font", font=self._font_note)
        elif platform_utils.is_wine():
            self.log_msg("gui.log.no_cjk_font")
        self.log_fmt(
            "[dbg]   install_root: {root}",
            root=(game.get_install_root() or lazy("gui.log.install_root_unset")),
        )
        self.log_msg("gui.log.state_hint", path=auth_mod.get_state_file())
        self.log_msg("gui.log.launch_tip")

    def _on_event(self, ev: dict) -> None:
        self.q.put(("log", ("ev", ev)))

    def _refresh_path_display(self, do_update: bool = True) -> None:
        install_root = game.get_install_root()
        root = install_root or t("panel.path_unset")
        ok, _detail = game.game_exe_probe(install_root)
        exe_name = game.game_exe_name()
        mark = (
            t("panel.exe_found", exe=exe_name)
            if ok
            else (t("panel.exe_missing", exe=exe_name) if install_root else "")
        )
        text = "%s\n%s" % (root, mark) if mark else root
        self.home_view.refresh_path_display(text, ok=ok, do_update=do_update)
        self.settings_view.refresh_path_display(text, ok=ok, do_update=do_update)
        self.mods_view.refresh_plan_only(do_update=do_update)
        if do_update and self._active_tab == "mods":
            self._refresh_mods_status_async(force=False)

    def _refresh_mods_status_async(self, force: bool = False) -> None:
        if self._mods_check_busy.is_set():
            return
        self._mods_check_busy.set()
        if force:
            modloader.invalidate_status_cache()
        self.mods_view.set_checking(do_update=True)

        def _work():
            try:
                detail = modloader.get_patch_detail(
                    game.get_install_root(), game.get_game_exe_path()
                )
                self.q.put(("mods_detail", detail))
            finally:
                self._mods_check_busy.clear()

        self.page.run_thread(_work)

    def _open_github(self, e=None) -> None:
        url = (config.get("ui", "github_url", default="") or "").strip()
        if not url:
            self.log_msg("gui.log.github_unconfigured")
            self.set_status("status.github_unconfigured")
            return
        self.log_msg("gui.log.github_open", url=url)
        import webbrowser

        webbrowser.open(url)
        self.set_status("status.github_opened")

    async def _open_help(self, e=None) -> None:
        dialogs.open_help_dialog(self.page, self.log_msg)

    def _run_task(self, fn) -> None:
        if self._busy.is_set():
            self.log_msg("gui.log.task_busy")
            return
        self._busy.set()
        self._cancel.clear()
        self._set_buttons(running=True)
        self.set_status("status.running")

        def wrap():
            try:
                with contextlib.redirect_stdout(_LineWriter(self.log_line)):
                    fn()
            except AssertionError as e:
                self.log_msg("gui.log.task_assert_err", err=e)
                self.set_status("status.task_failed")
            except Exception as e:
                self.log_msg("gui.log.task_error", err=e)
                self.set_status("status.task_error")
            finally:
                self._busy.clear()
                self.q.put(("btns", False))

        self.page.run_thread(wrap)

    def _stop(self, e=None) -> None:
        self._cancel.set()
        self.log_msg("gui.log.stop_requested")
        self.set_status("status.stop_requested")

    def _precondition_report(self) -> dict:
        sf = auth_mod.get_state_file()
        st_ok = sf.exists()
        has_rt = False
        if st_ok:
            try:
                _st = json.loads(sf.read_text(encoding="utf-8"))
                has_rt = bool(_st.get("launcher_refresh"))
            except Exception as e:
                self.log_msg("gui.log.state_read_err", err=e)
        install_root = game.get_install_root()
        exe_ok = game.game_exe_probe(install_root)[0]
        self.log_msg("gui.log.precond_header")
        self.log_fmt(
            "[dbg]   state.json    : {val}",
            val=lazy("word.found" if st_ok else "word.missing"),
        )
        self.log_fmt(
            "[dbg]   refresh_token : {val}",
            val=lazy("word.yes" if has_rt else "word.no"),
        )
        self.log_fmt(
            "[dbg]   install_root  : {val}",
            val=(install_root or lazy("gui.log.precond_root_unset")),
        )
        self.log_fmt(
            "[dbg]   {exe} : {val}",
            exe=game.game_exe_name(),
            val=lazy("word.found_mark" if exe_ok else "word.missing_mark"),
        )
        return {"state": st_ok, "refresh": has_rt, "game_exe": exe_ok}

    def _task_renew(self) -> None:
        events.set_stage("stage.silent_renew")
        pre = self._precondition_report()
        if not (pre["state"] and pre["refresh"]):
            self.log_msg("gui.log.renew_no_creds")
            self.set_status("status.no_creds")
            return
        self.set_status("status.renewing")
        auth = auth_mod.StoveAuth()
        if auth.load():
            self.q.put(("account", None))
            self.log_msg("gui.log.renew_ok_saved")
            self.set_status("status.renewed")
        else:
            self.log_msg("gui.log.renew_expired")
            self.set_status("status.renew_failed")

    def _task_qrlogin(self) -> None:
        events.set_stage("stage.qr_login")
        self.log_msg("gui.log.qr_intro")
        self.set_status("status.requesting_qr")
        auth = auth_mod.StoveAuth()
        qr = auth.qr_create()
        self.home_view.write_qr(qr)
        sess = qr["session"]
        self.log_msg("gui.log.qr_scan_prompt")
        while not self._cancel.is_set():
            time.sleep(2)
            st = auth.qr_status(sess)
            status = st.get("value", {}).get("status")
            if status == "success":
                auth.signin_qr(sess)
                break
            if status in ("expired", "close"):
                reason_key = (
                    "word.qr_expired" if status == "expired" else "word.qr_closed"
                )
                self.log_msg("gui.log.qr_regenerating", reason=lazy(reason_key))
                qr = auth.qr_create()
                self.home_view.write_qr(qr)
                sess = qr["session"]
        if self._cancel.is_set():
            self.home_view.unlink_qr()
            self.log_msg("gui.log.qr_cancelled")
            self.set_status("status.cancelled")
            return
        auth.save()
        self.home_view.unlink_qr()
        self.q.put(("account", None))
        self.log_msg(
            "gui.log.qr_ok",
            member_no=auth.member_no,
            guid=auth.guid,
            nickname=auth.nickname,
        )
        self.set_status("status.logged_in_qr")

    def _task_google_login(self) -> None:
        events.set_stage("stage.google_login")
        self.log_msg("gui.log.google_intro")
        self.set_status("status.waiting_google")
        auth = auth_mod.StoveAuth()
        res = auth.signin_google(cancel_event=self._cancel, log_cb=self.log_line)
        if self._cancel.is_set() or res is None:
            self.log_msg("gui.log.google_cancelled")
            self.set_status("status.cancelled")
            return
        auth.save()
        self.q.put(("account", None))
        self.log_msg(
            "gui.log.google_ok",
            member_no=auth.member_no,
            guid=auth.guid,
            nickname=auth.nickname,
        )
        self.set_status("status.logged_in_google")

    def _credentials_sync(self):
        return self.page.run_task(dialogs.ui_credentials, self.page, self.log_msg).result()

    def _show_captcha_1(self, step):
        return self.page.run_task(
            dialogs.ui_show_captcha, self.page, step, self.log_msg
        ).result()

    def _task_pwdlogin(self) -> None:
        events.set_stage("stage.pwd_login")
        self.log_msg("gui.log.pwd_intro")
        creds = self._credentials_sync()
        if not creds:
            self.log_msg("gui.log.cancelled")
            self.set_status("status.ready")
            return
        uid, pwd = creds

        auth = auth_mod.StoveAuth()
        self.set_status("status.logging_in_pwd")
        data = auth.signin_password(uid, pwd)
        code = data.get("code")

        if code in (0, None):
            self._pwdlogin_done(auth)
            return
        if code != 49700:
            self.log_msg("gui.log.login_failed", code=code, msg=data.get("message"))
            self.set_status("status.login_failed")
            return

        self.log_msg("gui.log.captcha_required")
        self.set_status("status.waiting_captcha")
        token = cap.solve_login_captcha(
            auth, ui_ask=self._show_captcha_1, on_event=self.log_line
        )
        if not token:
            self.log_msg("gui.log.captcha_not_passed")
            self.set_status("status.captcha_failed")
            return

        self.log_msg("gui.log.captcha_got_token", length=len(token))
        data2 = auth.signin_password(uid, pwd, captcha_token=token)
        code2 = data2.get("code")
        if code2 in (0, None):
            self._pwdlogin_done(auth)
            return
        self.log_msg(
            "gui.log.captcha_still_failed", code=code2, msg=data2.get("message")
        )
        if code2 == 49703:
            self.log_msg("gui.log.captcha_token_invalid")
            self.log_msg("gui.log.captcha_token_rejected")
        self.set_status("status.login_failed")

    def _pwdlogin_done(self, auth) -> None:
        auth.save()
        self.q.put(("account", None))
        self.log_msg(
            "gui.log.pwd_ok",
            member_no=auth.member_no,
            guid=auth.guid,
            nickname=auth.nickname,
        )
        self.log_msg("gui.log.creds_saved")
        self.set_status("status.logged_in_pwd")

    def _task_launch(self) -> None:
        events.set_stage("stage.launch_game")
        if self._in_game:
            self.log_msg("gui.log.game_session_active")
            self.set_status("status.game_already_running")
            return
        pre = self._precondition_report()
        if not pre["game_exe"]:
            exe = game.game_exe_name()
            self.log_msg("gui.log.game_exe_missing", exe=exe)
            self.set_status("status.exe_missing", exe=exe)
            return
        auth = auth_mod.StoveAuth()
        if auth.load():
            self.log_msg("gui.log.silent_renew_ok")
        else:
            self.set_status("status.waiting_qr")
            qr = auth.qr_create()
            self.home_view.write_qr(qr)
            sess = qr["session"]
            while not self._cancel.is_set():
                time.sleep(2)
                st = auth.qr_status(sess)
                status = st.get("value", {}).get("status")
                if status == "success":
                    auth.signin_qr(sess)
                    break
                if status in ("expired", "close"):
                    reason_key = (
                        "word.qr_expired" if status == "expired" else "word.qr_closed"
                    )
                    self.log_msg("gui.log.qr_regenerating", reason=lazy(reason_key))
                    qr = auth.qr_create()
                    self.home_view.write_qr(qr)
                    sess = qr["session"]
            if self._cancel.is_set():
                self.home_view.unlink_qr()
                self.log_msg("gui.log.cancelled")
                self.set_status("status.cancelled")
                return
            auth.save()
            self.home_view.unlink_qr()
            self.log_msg(
                "gui.log.login_ok",
                member_no=auth.member_no,
                guid=auth.guid,
                nickname=auth.nickname,
            )
        if self._cancel.is_set():
            return

        self.set_status("status.exchanging_token")
        gt = auth.game_token()
        if gt:
            auth.apply_game_token(gt)
        else:
            self.log_msg("gui.log.exchange_failed_warn")
        if self._cancel.is_set():
            return

        auth.resolve_guid()
        auth.import_member_fields_from_official_log()
        auth.save()
        self.q.put(("account", None))

        required = runner.build_required_info(auth)
        runner.validate_required_info(required)
        self.log_msg(
            "gui.log.ri_check_ok",
            count=len(required),
            length=len(str(required["access_token"])),
        )
        env = runner.build_env(auth, {})
        if self._cancel.is_set():
            return

        self.set_status("status.starting_pipe")
        if self.srv is None or not self.srv.is_alive():
            self.srv = runner.PipeServer(required)
            self.srv.start()
        else:
            self.srv.info = required
        for _tick in range(30):
            if self._cancel.is_set():
                self.log_msg("gui.log.cancelled_pipe_kept")
                self.set_status("status.cancelled")
                return
            time.sleep(0.1)

        self.set_status("status.launching_game")
        if runner.launch_with_pipeline(env, log=self.log_line):
            self.log_msg("gui.log.game_launched")
            self.log_msg("gui.log.launch_criterion")
            self.set_status("status.game_running_pipe")
            self.q.put(("path", None))
        else:
            self.log_msg("gui.log.launch_failed")
            self.set_status("status.launch_failed")

    def _task_collect(self) -> None:
        events.set_stage("stage.collect_offline")
        self.set_status("status.collecting_offline")
        info = game.collect_local_info(caller_detail_fn=auth_mod._caller_detail)
        sf = auth_mod.get_state_file()
        st = {}
        if sf.exists():
            try:
                st = json.loads(sf.read_text(encoding="utf-8"))
            except Exception:
                st = {}
        account_keys = (
            "guid", "reg_dt", "birth_dt", "member_no", "member_nickname",
            "country_cd", "account_type", "provider_cd",
            "person_verify_yn", "parent_verify_yn", "email_verify_yn",
        )
        for k, v in info.items():
            st[k if k in account_keys else "device_" + k] = v
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        self.log_msg("gui.log.offline_written", path=sf)
        for k, v in info.items():
            if isinstance(v, list):
                self.log_fmt("[dbg]   {k} =", k=k)
                for item in v:
                    self.log_line("        - %s" % item)
            else:
                self.log_fmt("[dbg]   {k} = {v}", k=k, v=v)
        if "install_root_detected" in info and not info.get("game_exe_found"):
            root = info["install_root_detected"]
            if not root:
                self.log_msg("gui.log.game_dir_locate_failed")
                self.set_status("status.game_dir_not_found")
                return
            self.log_msg("gui.log.install_root_detected", root=root)
            try:
                game.set_install_root(root)
                self.log_msg(
                    "gui.log.install_root_applied",
                    exe=game.game_exe_name(),
                    state=lazy(
                        "word.found"
                        if os.path.exists(game.get_game_exe_path())
                        else "word.still_missing"
                    ),
                )
            except Exception as e:
                self.log_msg("gui.log.config_write_err", err=e)
        self.q.put(("path", None))
        self.q.put(("account", None))
        self.set_status("status.offline_saved")

    async def _confirm_reset(self, e=None) -> None:
        ok = await dialogs.ui_confirm(
            self.page, t("btn.clear_offline"), t("dlg.reset.body"), self.log_msg
        )
        if ok:
            self._run_task(self._task_reset)

    def _task_reset(self) -> None:
        self.set_status("status.clearing_offline")
        removed = []
        sf = auth_mod.get_state_file()
        if sf.exists():
            sf.unlink()
            removed.append(str(sf))
        legacy = Path.home() / ".czn-lite" / "state.json"
        if legacy.exists():
            legacy.unlink()
            removed.append(str(legacy))
        game.clear_device_config()
        removed.append(
            lazy("gui.log.reset_root_cleared", path=config.get_config_file())
        )
        base_dir = paths.app_dir()
        for name in ("last_required_info.json", "last_env.json", "qr.png"):
            f = base_dir / name
            if f.exists():
                f.unlink()
                removed.append(str(f))
        self.log_msg("gui.log.reset_files_removed", count=len(removed))
        for r in removed:
            self.log_fmt("    - {item}", item=r)
        self.log_msg("gui.log.reset_next_hint")
        self.q.put(("path", None))
        self.q.put(("qr", None))
        self.q.put(("account", None))
        self.set_status("status.reset_done")

    def _export_log(self, e=None) -> None:
        def work():
            try:
                out = events.export_report(paths.app_dir())
            except Exception as exc:
                self.log_msg("gui.log.export_err", err=exc)
                self.set_status("status.export_failed")
                return
            self.log_msg("gui.log.export_ok", path=out)
            self.log_msg("gui.log.export_plain_note")
            self.set_status("status.log_exported")

        self.page.run_thread(work)

    async def _on_launch_click(self, e=None) -> None:
        if config.get_launch_video_enabled():
            self.page.run_task(self.home_view.play_launch_video)
        self._run_task(self._task_launch)

    def _on_page_resize(self, e) -> None:
        self.home_view.apply_qr_size(e.width, e.height)
        self._track_window_size(e.width, e.height)

    def _track_window_size(self, content_w, content_h) -> None:
        if not self._win_persist or self._win_maximized:
            return
        try:
            cw = float(content_w)
            ch = float(content_h)
        except (TypeError, ValueError):
            return
        if cw <= 0 or ch <= 0:
            return
        if self._win_chrome_w is None or self._win_chrome_h is None:
            # The resize event reports the client area; window.width/height include
            # the native frame. Learn that constant offset from the current window.
            dw = self._win_outer_w - cw
            dh = self._win_outer_h - ch
            if 0 <= dw <= 200 and 0 <= dh <= 200:
                self._win_chrome_w, self._win_chrome_h = dw, dh
            elif self._win_ready:
                self._win_chrome_w, self._win_chrome_h = _default_window_chrome()
            else:
                return
        outer_w = max(_WINDOW_MIN_WIDTH, int(round(cw + self._win_chrome_w)))
        outer_h = max(_WINDOW_MIN_HEIGHT, int(round(ch + self._win_chrome_h)))
        screen_w, screen_h = _virtual_screen_size()
        if screen_w > 0:
            outer_w = min(outer_w, screen_w)
        if screen_h > 0:
            outer_h = min(outer_h, screen_h)
        work_w, work_h = _primary_work_area_size()
        if work_w > 0 and outer_w >= work_w - 2 and outer_h >= work_h - 2:
            # Maximized without a MAXIMIZE event: keep the last normal size.
            return
        self._win_outer_w, self._win_outer_h = outer_w, outer_h
        if not self._win_ready or (outer_w, outer_h) == self._win_saved:
            return
        self._schedule_window_size_save()

    def _mark_window_ready(self) -> None:
        self._win_ready_timer = None
        self._win_ready = True
        if (self._win_outer_w, self._win_outer_h) != self._win_saved:
            self._schedule_window_size_save()

    def _schedule_window_size_save(self) -> None:
        if not self._win_persist:
            return
        if self._win_save_timer is not None:
            self._win_save_timer.cancel()
        timer = threading.Timer(_WINDOW_SAVE_DELAY, self._flush_window_size)
        timer.daemon = True
        self._win_save_timer = timer
        timer.start()

    def _cancel_window_size_save(self) -> None:
        timer = self._win_save_timer
        self._win_save_timer = None
        if timer is not None:
            timer.cancel()

    def _flush_window_size(self) -> None:
        self._win_save_timer = None
        if not self._win_persist or not self._win_ready or self._win_maximized:
            return
        w, h = int(self._win_outer_w), int(self._win_outer_h)
        if w < _WINDOW_MIN_WIDTH or h < _WINDOW_MIN_HEIGHT:
            return
        if (w, h) == self._win_saved:
            return
        try:
            config.set_value("ui", "window_width", value=w)
            config.set_value("ui", "window_height", value=h)
            self._win_saved = (w, h)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)

    async def choose_game_path(self, e=None) -> None:
        if self._busy.is_set():
            self.log_msg("gui.log.task_busy")
            return
        self.log_msg("gui.log.choose_path_prompt")
        try:
            path = await self._picker.get_directory_path(
                dialog_title=t("dlg.picker.game_dir"),
                initial_directory=game.get_install_root() or None,
            )
        except Exception as exc:
            self.log_msg("gui.log.picker_open_err", err=exc)
            return
        if not path:
            self.log_msg("gui.log.choose_path_cancelled")
            return
        root, notes = game.normalize_install_root(path)
        for n in notes:
            self.log_fmt("[dbg]   {note}", note=n)
        ok, detail = game.game_exe_probe(root)
        if not ok:
            self.log_msg(
                "gui.log.choose_path_exe_warn", exe=game.game_exe_name(), detail=detail
            )
        try:
            game.set_install_root(root)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)
            return
        self.log_msg(
            "gui.log.choose_path_ok",
            root=root,
            exe=game.game_exe_name(),
            state=lazy("word.found_mark" if ok else "word.missing_mark"),
        )
        self.set_status("status.path_set")
        self._refresh_path_display()

    async def _tray_enable_flow(self) -> None:
        if not await dialogs.ui_confirm(
            self.page,
            t("dlg.tray.enable_title"),
            t("dlg.tray.enable_body"),
            self.log_msg,
        ):
            self._sync_tray_switches(False)
            return
        self._tray_on()

    def _sync_tray_switches(self, value: bool) -> None:
        self.tray_switch.value = value
        if self.tray_switch.page:
            self.tray_switch.update()
        self.settings_view.tray_enable_switch.value = value
        if self.settings_view.tray_enable_switch.page:
            self.settings_view.tray_enable_switch.update()

    def _tray_on(self) -> None:
        try:
            from ui.tray import TrayIcon

            self._tray_intents = queue.Queue()
            self._tray = TrayIcon(
                self._tray_intents,
                tooltip=t("app.brand_name"),
                icon_path=paths.icon_file(),
            )
            ok = self._tray.start(
                info=t("dlg.tray.balloon_enabled"), title=t("app.brand_name")
            )
        except Exception as e:
            self._tray = None
            self._tray_intents = None
            self._sync_tray_switches(False)
            self.log_msg("gui.log.tray_enable_err", err=e)
            return
        self._sync_tray_switches(True)
        self.log_msg("gui.log.tray_enabled")
        if not ok:
            self.log_msg("gui.log.tray_icon_err")
        if platform_utils.is_wine():
            self.log_msg("gui.log.tray_wine_warn")
        self.set_status("status.tray_enabled")

    def _tray_off(self) -> None:
        if self._tray is not None:
            self._tray.destroy()
            self._tray = None
            self._tray_intents = None
            self._sync_tray_switches(False)
            self.log_msg("gui.log.tray_disabled")
            self.set_status("status.tray_disabled")

    async def _toggle_tray(self, e=None) -> None:
        if not self.tray_switch.value:
            self._tray_off()
        else:
            await self._tray_enable_flow()
        try:
            config.save_ui_setting("tray_enabled", self._tray is not None)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)

    async def _toggle_tray_from_settings(self, e=None) -> None:
        want = bool(self.settings_view.tray_enable_switch.value)
        if not want:
            self._tray_off()
        else:
            await self._tray_enable_flow()
        try:
            config.save_ui_setting("tray_enabled", self._tray is not None)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)

    def _toggle_tray_confirm(self, e=None) -> None:
        try:
            config.save_ui_setting("tray_confirm_on_hide", bool(e.control.value))
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)

    def _toggle_launch_video(self, e=None) -> None:
        enabled = bool(e.control.value)
        try:
            config.save_ui_setting("launch_video_enabled", enabled)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)
            return
        if not enabled:
            self.page.run_task(self.home_view.stop_launch_video)
        self.log_msg(
            "gui.log.launch_video_toggle",
            state=lazy("word.enabled" if enabled else "word.disabled"),
        )

    def _change_launch_video_volume(self, volume: int, persist: bool = True) -> None:
        vol = config.clamp_launch_video_volume(volume)
        try:
            config.set_value("ui", "launch_video_volume", value=vol, persist=persist)
        except Exception as exc:
            self.log_msg("gui.log.config_write_err", err=exc)
            return
        self.home_view.apply_video_volume(vol)
        if persist:
            self.log_msg("gui.log.launch_video_volume", volume=vol)

    def _drain_tray(self) -> None:
        if self._tray_intents is None:
            return
        while True:
            try:
                action = self._tray_intents.get_nowait()
            except queue.Empty:
                return
            if action == "restore":
                self._tray_restore()
            elif action == "quit":
                self.page.run_task(self._really_close)
                return

    def _tray_restore(self) -> None:
        self.page.window.visible = True
        self.page.window.focused = True
        self.page.update()
        self.set_status("status.tray_restored")

    async def _on_window_event(self, e: ft.WindowEvent) -> None:
        if e.type == ft.WindowEventType.MAXIMIZE:
            self._win_maximized = True
            self._cancel_window_size_save()
            # Drop any maximized geometry picked up before the event arrived.
            self._win_outer_w, self._win_outer_h = self._win_saved
            return
        if e.type == ft.WindowEventType.UNMAXIMIZE:
            self._win_maximized = False
            self._schedule_window_size_save()
            return
        if e.type != ft.WindowEventType.CLOSE:
            return
        if self._tray is None:
            await self._really_close()
            return
        if config.get_bool("ui", "tray_confirm_on_hide", default=True):
            choice = await dialogs.ui_choice(
                self.page,
                t("dlg.tray.hide_title"),
                t("dlg.tray.hide_body"),
                [
                    ("cancel", t("btn.cancel"), False),
                    ("quit", t("btn.quit"), False),
                    ("hide", t("btn.hide"), True),
                ],
                self.log_msg,
                cancel_value="cancel",
            )
            if choice == "quit":
                await self._really_close()
                return
            if choice != "hide":
                return
        self.page.window.visible = False
        self.page.update()
        self._tray.set_tip("%s — %s" % (t("app.brand_name"), self.status_text.value))
        self.log_msg("gui.log.hidden_to_tray")

    async def _really_close(self) -> None:
        if self._win_ready_timer is not None:
            self._win_ready_timer.cancel()
            self._win_ready_timer = None
        self._cancel_window_size_save()
        self._flush_window_size()
        self._win_persist = False
        self._cancel.set()
        events.set_event_sink(None)
        if self.srv is not None:
            self.srv.stop()
            self.srv = None
        if self._tray is not None:
            self._tray.destroy()
            self._tray = None
        try:
            await self.page.window.destroy()
        except Exception:
            pass


async def start_page(page: ft.Page) -> None:
    """Flet page entrypoint."""
    App(page)
    await page.window.center()
