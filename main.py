#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# CZN Launcher Lite —— Chaos Zero Nightmare（STOVE 版）第三方精简启动器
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
"""Single entrypoint for CZN Launcher Lite: initializes config/i18n and starts Flet UI."""
from __future__ import annotations

import os
import sys

from core import config, i18n, paths, platform_utils


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> None:
    _configure_stdio()
    args = sys.argv[1:] if argv is None else list(argv)

    config.load()
    i18n.set_language(config.get("ui", "language", default="auto"))

    from launcher import auth

    auth.migrate_legacy_state()

    if any(flag in args for flag in ("--cli", "--dry-run", "--help", "-h")):
        from launcher import runner

        runner.cli_main(args)
        return

    if os.name == "nt" and "--no-elevate" not in args and not platform_utils.is_admin():
        if platform_utils.relaunch_as_admin([*args, "--no-elevate"]):
            return

    import flet as ft
    from ui.app import start_page

    ft.run(
        start_page,
        host="127.0.0.1",
        port=0,
        assets_dir=str(paths.assets_dir()),
    )


if __name__ == "__main__":
    main()
