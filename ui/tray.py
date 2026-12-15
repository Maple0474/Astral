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
r"""托盘图标（Flet 版专用，零新依赖）。"""
from __future__ import annotations

import ctypes
import queue
import threading
from ctypes import wintypes

from core.i18n import t

WM_CB = 0x8000 + 1
_ICON_ID = 1
_CLASS = "CznLiteTrayWndF"
_NIM_ADD, _NIM_MODIFY, _NIM_DELETE = 0, 1, 2
_NIF_MESSAGE, _NIF_ICON, _NIF_TIP, _NIF_INFO = 0x1, 0x2, 0x4, 0x10
_WM_LBUTTONUP, _WM_RBUTTONUP, _WM_LBUTTONDBLCLK = 0x0202, 0x0205, 0x0203
_TPM_RETURNCMD = 0x0100
_TPM_RIGHTBUTTON = 0x0002


class _NOTIFYICONDATA(ctypes.Structure):
    """Shell_NotifyIcon 入参结构（V3）。"""
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


class TrayIcon:
    """托盘图标：只负责显示与点击意图收集，不含任何业务逻辑。"""

    def __init__(self, pending: "queue.Queue[str]", tooltip="CZN Launcher Lite",
                 icon_path=None):
        self.pending = pending
        self._tooltip = tooltip
        self._icon_path = icon_path
        self._hwnd = None
        self._hicon = None
        self._visible = False
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    def start(self, info=None, title=None):
        self._hicon = self._load_icon()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="czn-tray")
        self._thread.start()
        if not self._ready.wait(5):
            raise RuntimeError(t("tray.init_timeout"))
        ok = self._show(_NIM_ADD, info=info, title=title)
        self._visible = ok
        return ok

    def _load_icon(self):
        import win32api
        import win32con
        import win32gui

        if self._icon_path:
            try:
                cx = win32api.GetSystemMetrics(win32con.SM_CXSMICON) or 16
                cy = win32api.GetSystemMetrics(win32con.SM_CYSMICON) or 16
                return win32gui.LoadImage(0, str(self._icon_path),
                                          win32con.IMAGE_ICON, cx, cy,
                                          win32con.LR_LOADFROMFILE)
            except Exception:
                pass
        return win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

    def _run(self):
        import win32api
        import win32gui

        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = _CLASS
        wc.lpfnWndProc = self._wndproc
        try:
            win32gui.RegisterClass(wc)
        except Exception:
            pass
        self._hwnd = win32gui.CreateWindow(_CLASS, "czn-lite-tray", 0,
                                           0, 0, 0, 0, 0, 0,
                                           wc.hInstance, None)
        self._ready.set()
        try:
            win32gui.PumpMessages()
        finally:
            try:
                if self._hwnd:
                    win32gui.DestroyWindow(self._hwnd)
            except Exception:
                pass
            self._hwnd = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        import win32gui

        if msg == WM_CB:
            if lparam in (_WM_LBUTTONUP, _WM_LBUTTONDBLCLK):
                self.pending.put("restore")
            elif lparam == _WM_RBUTTONUP:
                self._popup_menu(hwnd)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _popup_menu(self, hwnd):
        import win32gui

        menu = None
        try:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, 0, 1, t("tray.menu_show"))
            win32gui.AppendMenu(menu, 0, 2, t("tray.menu_quit"))
            win32gui.SetForegroundWindow(hwnd)
            x, y = win32gui.GetCursorPos()
            cmd = win32gui.TrackPopupMenu(
                menu, _TPM_RETURNCMD | _TPM_RIGHTBUTTON,
                x, y, 0, hwnd, None)
            win32gui.PostMessage(hwnd, 0x0000, 0, 0)
            if cmd == 1:
                self.pending.put("restore")
            elif cmd == 2:
                self.pending.put("quit")
        except Exception:
            pass
        finally:
            if menu:
                try:
                    win32gui.DestroyMenu(menu)
                except Exception:
                    pass

    def _data(self, op=None, tip=None, info=None, title=None):
        nid = _NOTIFYICONDATA()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = _ICON_ID
        nid.uFlags = _NIF_MESSAGE | _NIF_ICON | _NIF_TIP
        nid.uCallbackMessage = WM_CB
        nid.hIcon = self._hicon
        nid.szTip = (tip or self._tooltip)[:127]
        if info:
            nid.uFlags |= _NIF_INFO
            nid.szInfo = info[:255]
            nid.szInfoTitle = (title or self._tooltip)[:63]
            nid.dwInfoFlags = 0x1
        return nid

    def _show(self, op, info=None, title=None):
        if not self._hwnd:
            return False
        return bool(ctypes.windll.shell32.Shell_NotifyIconW(
            op, ctypes.byref(self._data(info=info, title=title))))

    def set_tip(self, tip: str):
        if self._visible and self._hwnd:
            try:
                self._show(_NIM_MODIFY, tip=tip)
            except Exception:
                pass

    def hide(self):
        if self._visible and self._hwnd:
            try:
                ctypes.windll.shell32.Shell_NotifyIconW(
                    _NIM_DELETE, ctypes.byref(self._data()))
            except Exception:
                pass
            self._visible = False

    def destroy(self):
        self.hide()
        if self._thread and self._thread.is_alive():
            import win32api

            try:
                win32api.PostThreadMessage(self._thread.ident, 0x0012, 0, 0)
            except Exception:
                pass
            self._thread.join(2)
        self._thread = None
