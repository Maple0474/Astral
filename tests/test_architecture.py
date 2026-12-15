# -*- coding: utf-8 -*-
"""Static architecture, layering, and cleanliness checks across the repository."""
from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _iter_py_files(subdir: str | None = None):
    base = ROOT / subdir if subdir else ROOT
    for p in sorted(base.rglob("*.py")):
        if any(part.startswith(".") or part in ("__pycache__", "build", "dist", "vendor") for part in p.parts):
            continue
        yield p


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


class TestArchitecture(unittest.TestCase):
    def test_expected_layout_and_legacy_cleanup(self):
        expected_dirs = [
            "core",
            "launcher",
            "modloader",
            "ui",
            "ui/views",
            "ui/components",
            "mods",
            "locales",
            "assets",
            "tests",
        ]
        for d in expected_dirs:
            self.assertTrue((ROOT / d).is_dir(), f"Missing directory: {d}")

        expected_files = [
            "main.py",
            "core/paths.py",
            "core/config.py",
            "core/i18n.py",
            "core/events.py",
            "core/platform_utils.py",
            "launcher/auth.py",
            "launcher/captcha.py",
            "launcher/game.py",
            "launcher/runner.py",
            "modloader/__init__.py",
            "ui/app.py",
            "ui/tray.py",
            "ui/views/home_view.py",
            "ui/views/mods_view.py",
            "ui/views/settings_view.py",
            "ui/components/mod_card.py",
            "ui/components/log_drawer.py",
        ]
        for f in expected_files:
            self.assertTrue((ROOT / f).is_file(), f"Missing file: {f}")

        legacy_files = [
            "czn_lite.py",
            "gui_flet.py",
            "tray_flet.py",
            "captcha.py",
            "i18n.py",
            "linux_desktop_icon.py",
        ]
        for lf in legacy_files:
            self.assertFalse((ROOT / lf).exists(), f"Legacy file still exists: {lf}")

    def test_all_python_files_parse(self):
        for py in _iter_py_files():
            ast.parse(py.read_text(encoding="utf-8"), filename=str(py))

    def test_layer_boundaries(self):
        forbidden_non_ui = {"flet", "flet_video", "ui", "tray_flet"}
        for pkg in ("core", "launcher", "modloader"):
            for py in _iter_py_files(pkg):
                imports = _imported_roots(py)
                bad = imports & forbidden_non_ui
                self.assertEqual(bad, set(), f"{py.relative_to(ROOT)} must not import {bad}")

        for py in _iter_py_files("modloader"):
            imports = _imported_roots(py)
            bad = imports & {"launcher", "ui"}
            self.assertEqual(bad, set(), f"{py.relative_to(ROOT)} must not import {bad}")

    def test_platform_utils_stdlib_only(self):
        path = ROOT / "core" / "platform_utils.py"
        imports = _imported_roots(path)
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        non_stdlib = imports - stdlib
        self.assertEqual(
            non_stdlib,
            set(),
            f"core/platform_utils.py must only use stdlib, found {non_stdlib}",
        )

    def test_no_leftover_proxy_or_minimize(self):
        banned = ("resolve_route", "NET_MODE", "tray_hide_mode", "minimize_to_taskbar")
        targets = [*_iter_py_files("core"), *_iter_py_files("launcher"), *_iter_py_files("ui"), ROOT / "main.py", ROOT / "config.json"]
        for file_path in targets:
            text = file_path.read_text(encoding="utf-8")
            for term in banned:
                self.assertNotIn(term, text, f"Leftover term {term!r} found in {file_path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
