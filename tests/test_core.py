# -*- coding: utf-8 -*-
"""Tests for core package: paths, config, events, platform_utils."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core import config, events, paths, platform_utils


class TestCorePaths(unittest.TestCase):
    def test_paths_structure(self):
        root = paths.project_root()
        self.assertTrue((root / "config.json").exists())
        self.assertEqual(paths.app_dir(), root)
        self.assertEqual(paths.mods_dir(), root / "mods")
        self.assertEqual(paths.user_mods_dir(), root / "mods")
        self.assertEqual(paths.builtin_mods_dir(), root / "mods")
        self.assertEqual(paths.cache_dir(), root / "cache")
        self.assertEqual(paths.backups_dir(), root / "backups")
        self.assertEqual(paths.qr_file(), root / "qr.png")
        self.assertEqual(paths.videos_dir(), paths.assets_dir() / "videos")
        self.assertEqual(paths.fonts_dir(), paths.assets_dir() / "fonts")

    def test_state_file_override(self):
        custom = paths.state_file("~/custom-czn-state.json")
        self.assertEqual(custom.name, "custom-czn-state.json")

    def test_discover_launch_videos(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (
                "launch10.mp4",
                "launch2.MP4",
                "launch_intro.webm",
                "launch3.mkv",
                "launchx.mov",
                "launch4.txt",
                "launch5",
                "other.mp4",
            ):
                (root / name).write_bytes(b"")
            (root / "launch_dir.mp4").mkdir()
            found = [p.name for p in paths.discover_launch_videos(root)]
            self.assertEqual(
                found,
                [
                    "launch2.MP4",
                    "launch3.mkv",
                    "launch10.mp4",
                    "launch_intro.webm",
                    "launchx.mov",
                ],
            )
            self.assertEqual(paths.discover_launch_videos(root / "missing"), [])
            self.assertEqual(paths.discover_launch_videos(Path(tmp) / "empty"), [])


class TestCoreConfig(unittest.TestCase):
    def test_partitioned_read_and_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(
                json.dumps({
                    "app": {"version": "0.2.0"},
                    "launcher": {"game": {"game_id": "STOVE_CHAOSZERO"}},
                    "modloader": {"enabled": True, "mods": {}},
                    "ui": {"language": "en"},
                }),
                encoding="utf-8",
            )
            store = config.ConfigStore(cfg_path)
            store.load()
            self.assertEqual(store.get("app", "version"), "0.2.0")
            self.assertEqual(store.get("launcher", "game", "game_id"), "STOVE_CHAOSZERO")
            self.assertTrue(store.get_bool("modloader", "enabled"))
            self.assertFalse(store.get_bool("modloader", "use_ucldr", default=True))
            self.assertEqual(store.get_int("modloader", "safecut_tier"), 4)
            self.assertEqual(store.get("ui", "language"), "en")

            store.set_value("ui", "tray_enabled", value=True)
            reloaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertTrue(reloaded["ui"]["tray_enabled"])
            self.assertIn("modloader", reloaded)

    def test_legacy_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(
                json.dumps({
                    "game": {"install_root": "D:\\Games\\CZN"},
                    "gui": {"language": "zh", "tray_enabled": False},
                    "state_file": "~/legacy_state.json",
                }),
                encoding="utf-8",
            )
            store = config.ConfigStore(cfg_path)
            store.load()
            self.assertEqual(store.get("launcher", "game", "install_root"), "D:\\Games\\CZN")
            self.assertEqual(store.get("ui", "language"), "zh")
            self.assertEqual(store.get("launcher", "state_file"), "~/legacy_state.json")
            self.assertFalse(store.get_bool("ui", "tray_enabled"))

    def test_fault_tolerant_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            raw = '{\n "game": {\n  "install_root": "D:\\bin\\czn",\n },\n "ui": {"language": "en",},\n}'
            cfg_path.write_bytes(raw.encode("utf-8-sig"))
            store = config.ConfigStore(cfg_path)
            store.load()
            self.assertEqual(store.get("launcher", "game", "install_root"), "D:\\bin\\czn")
            self.assertEqual(store.get("ui", "language"), "en")

    def test_launch_video_settings_and_clamp(self):
        self.assertEqual(config.clamp_launch_video_volume(0), 0)
        self.assertEqual(config.clamp_launch_video_volume(30), 30)
        self.assertEqual(config.clamp_launch_video_volume(100), 100)
        self.assertEqual(config.clamp_launch_video_volume(29.6), 30)
        self.assertEqual(config.clamp_launch_video_volume("45"), 45)
        self.assertEqual(config.clamp_launch_video_volume(-10), 0)
        self.assertEqual(config.clamp_launch_video_volume(150), 100)
        self.assertEqual(config.clamp_launch_video_volume(None), 30)
        self.assertEqual(config.clamp_launch_video_volume("bad"), 30)
        self.assertEqual(config.clamp_launch_video_volume(True), 30)
        self.assertEqual(config.clamp_launch_video_volume(False), 30)

        repo_store = config.ConfigStore(paths.project_root() / "config.json")
        repo_store.load()
        self.assertTrue(repo_store.get_bool("ui", "launch_video_enabled"))
        self.assertEqual(repo_store.get_int("ui", "launch_video_volume"), 30)

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            store = config.ConfigStore(cfg_path)
            store.load()
            store.set_value("ui", "launch_video_enabled", value=False)
            store.set_value("ui", "launch_video_volume", value=18)
            reloaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertFalse(reloaded["ui"]["launch_video_enabled"])
            self.assertEqual(reloaded["ui"]["launch_video_volume"], 18)


class TestCoreEvents(unittest.TestCase):
    def test_masking_and_report_export(self):
        events.clear_events()
        sink_items = []
        events.set_event_sink(sink_items.append)
        try:
            events.set_stage("stage.qr_login")
            events.record(
                "api",
                stage=events.stage(),
                access_token="SECRET_TOKEN_XYZ",
                member_no="123456789",
                email="alice@example.com",
            )
            self.assertEqual(len(sink_items), 1)
            ui_lines = "\n".join(events.render_ui(sink_items[0]))
            self.assertIn("SECRET_TOKEN_XYZ", ui_lines)

            rep_lines = "\n".join(events.render_report(sink_items[0], reveal=False))
            self.assertNotIn("SECRET_TOKEN_XYZ", rep_lines)
            self.assertIn("<len=16>", rep_lines)
            self.assertIn("a***@example.com", rep_lines)
            self.assertIn("*****6789", rep_lines)

            with tempfile.TemporaryDirectory() as tmp:
                out = events.export_report(tmp)
                self.assertTrue(out.exists())
                self.assertTrue(out.name.startswith("astral-report-"))
                txt = out.read_text(encoding="utf-8")
                self.assertNotIn("SECRET_TOKEN_XYZ", txt)
        finally:
            events.set_event_sink(None)
            events.clear_events()


class TestPlatformUtils(unittest.TestCase):
    def test_is_wine_and_font_rank(self):
        self.assertIsInstance(platform_utils.is_wine(), bool)
        self.assertIsInstance(platform_utils.is_admin(), bool)
        self.assertIsNotNone(platform_utils._font_rank("msyh.ttc"))
        self.assertIsNone(platform_utils._font_rank("readme.txt"))

    def test_lutris_yaml_helpers(self):
        lines = ["game:\n", "  exe: /tmp/app/czn.exe\n"]
        self.assertEqual(platform_utils.yaml_get(lines, "game", "exe"), "/tmp/app/czn.exe")
        updated = platform_utils.yaml_set_env(lines, "GAMEID", "umu-cznlite")
        self.assertEqual(platform_utils.yaml_get(updated, "system", "env", "GAMEID"), "umu-cznlite")


if __name__ == "__main__":
    unittest.main()
