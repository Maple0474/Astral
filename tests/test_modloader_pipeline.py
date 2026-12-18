# -*- coding: utf-8 -*-
"""Tests for stdlib Safecut patcher, PE state pipeline, and modloader.pre_launch."""
from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import modloader
from core import config, paths
from modloader import pe_pipeline, safecut_patch


class TestModloaderPipeline(unittest.TestCase):
    def test_safecut_blob_stdlib_scan(self):
        # Build a synthetic PE32+ with .text containing an arithmetic pointer table
        ib = 0x140000000
        text_va = 0x1000
        text_off = 0x400
        text_sz = 0x200
        rdata_va = 0x2000
        rdata_off = 0x600
        rdata_sz = 0x200

        # 14 pointers decreasing by 0x20000? Keep values inside .text for valid check
        # Let's place .text large enough or test Deriver.blob directly with large .text
        text_sz = 0x200000
        rdata_va = 0x201000
        rdata_off = text_off + text_sz
        buf = bytearray(rdata_off + rdata_sz)
        buf[0:2] = b"MZ"
        struct.pack_into("<I", buf, 0x3C, 0x80)
        buf[0x80:0x84] = b"PE\x00\x00"
        coff = 0x84
        struct.pack_into("<HH", buf, coff, 0x8664, 2)
        struct.pack_into("<H", buf, coff + 16, 0xF0)
        opt = coff + 20
        struct.pack_into("<H", buf, opt, 0x20B)
        struct.pack_into("<Q", buf, opt + 24, ib)
        struct.pack_into("<I", buf, opt + 56, rdata_va + rdata_sz)
        struct.pack_into("<I", buf, opt + 60, 0x400)
        sec0 = opt + 0xF0
        buf[sec0 : sec0 + 5] = b".text"
        struct.pack_into("<IIII", buf, sec0 + 8, text_sz, text_va, text_sz, text_off)
        sec1 = sec0 + 40
        buf[sec1 : sec1 + 6] = b".rdata"
        struct.pack_into("<IIII", buf, sec1 + 8, rdata_sz, rdata_va, rdata_sz, rdata_off)

        # Fill high-entropy bytes in .text[0x10000..0x1F0000]
        for i in range(0x10000, 0x1F0000):
            buf[text_off + i] = (i * 73 + (i >> 3) * 19) & 0xFF
        # Write 14 pointers at rdata_off + 0x10 spaced by +0x10000
        for idx in range(14):
            ptr = ib + (text_va + 0x10000 + idx * 0x10000)
            struct.pack_into("<Q", buf, rdata_off + 0x10 + idx * 8, ptr)

        dv = safecut_patch.Deriver(bytes(buf))
        lo, hi = dv.blob()
        self.assertEqual(lo, text_va + 0x10000)
        self.assertEqual(hi, text_va + 0x10000 + 13 * 0x10000)

    def test_pe_pipeline_four_combinations_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game_root = root / "Game"
            bin_dir = game_root / "bin"
            bin_dir.mkdir(parents=True)
            exe_path = bin_dir / "ssr-stove-shield.exe"
            vanilla_bytes = b"MZ" + b"VANILLA_BASE" * 20
            exe_path.write_bytes(vanilla_bytes)

            backups = root / "backups"
            cache = root / "cache"
            calls: list[str] = []

            def fake_tk(b: bytes, script_name: str = "modloader.js") -> bytes:
                calls.append(
                    "toolkit" if script_name == "modloader.js" else f"toolkit:{script_name}"
                )
                return b[:10] + b"TK" + b[12:]

            def fake_sc(b: bytes, tier: int = 4) -> tuple[bytes, dict]:
                calls.append(f"safecut_v{tier}")
                tag = f"SC{tier}".encode()
                return b[:30] + tag + b[30 + len(tag):], {
                    "tier": tier,
                    "writes": 3,
                    "ck_write": False,
                    "blob_bytes": 100,
                }

            with mock.patch.object(paths, "backups_dir", return_value=backups), \
                 mock.patch.object(paths, "cache_dir", return_value=cache), \
                 mock.patch.object(pe_pipeline, "_is_clean_vanilla", side_effect=lambda b: b == vanilla_bytes), \
                 mock.patch.object(pe_pipeline.toolkit_patch, "patch_exe_bytes", side_effect=fake_tk), \
                 mock.patch.object(pe_pipeline.safecut_patch, "patch_exe_bytes", side_effect=fake_sc):
                # 1) use_ucldr=False, need_js_hook=True => Toolkit FIRST, then Safecut
                calls.clear()
                v1 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=False, need_js_hook=True, safecut_tier=4)
                self.assertEqual(v1, "modloader_safecut_v4")
                self.assertEqual(calls, ["toolkit", "safecut_v4"])
                expected_tk_sc = fake_sc(fake_tk(vanilla_bytes), 4)[0]
                self.assertEqual(exe_path.read_bytes(), expected_tk_sc)

                # 2) use_ucldr=True, need_js_hook=True => Toolkit ONLY (NEVER safecut!)
                calls.clear()
                v2 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=True, need_js_hook=True, safecut_tier=4)
                self.assertEqual(v2, "modloader")
                self.assertEqual(calls, ["toolkit"])
                self.assertEqual(exe_path.read_bytes(), fake_tk(vanilla_bytes))

                # 3) use_ucldr=False, need_js_hook=False => Safecut ONLY
                calls.clear()
                v3 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=False, need_js_hook=False, safecut_tier=4)
                self.assertEqual(v3, "safecut_v4")
                self.assertEqual(calls, ["safecut_v4"])
                self.assertEqual(exe_path.read_bytes(), fake_sc(vanilla_bytes, 4)[0])

                # 4) Cache hit on repeat switch back to modloader_safecut_v4
                calls.clear()
                v4 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=False, need_js_hook=True, safecut_tier=4)
                self.assertEqual(v4, "modloader_safecut_v4")
                self.assertEqual(calls, [])
                self.assertEqual(exe_path.read_bytes(), expected_tk_sc)

                # 5) use_ucldr=True, need_js_hook=False => Pure vanilla
                v5 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=True, need_js_hook=False, safecut_tier=4)
                self.assertEqual(v5, "vanilla")
                self.assertEqual(exe_path.read_bytes(), vanilla_bytes)

                # 5b) Legacy script name gets its own cached variant and hook target
                calls.clear()
                v_legacy = pe_pipeline.ensure_exe_state(
                    str(game_root),
                    str(exe_path),
                    use_ucldr=True,
                    need_js_hook=True,
                    safecut_tier=4,
                    loader_script_name="speedmod.js",
                )
                self.assertEqual(v_legacy, "modloader_legacy")
                self.assertEqual(calls, ["toolkit:speedmod.js"])
                self.assertEqual(exe_path.read_bytes(), fake_tk(vanilla_bytes))
                self.assertNotEqual(v_legacy, v2)

                # 5c) Switching back reuses the original modern variant cache
                calls.clear()
                v6 = pe_pipeline.ensure_exe_state(str(game_root), str(exe_path), use_ucldr=True, need_js_hook=True, safecut_tier=4)
                self.assertEqual(v6, "modloader")
                self.assertEqual(calls, [])

                # 6) Restore vanilla also removes modloader.js and legacy speedmod.js
                (bin_dir / "modloader.js").write_text("// mod", encoding="utf-8")
                (bin_dir / "speedmod.js").write_text("// legacy", encoding="utf-8")
                self.assertTrue(pe_pipeline.restore_vanilla(str(game_root), str(exe_path)))
                self.assertEqual(exe_path.read_bytes(), vanilla_bytes)
                self.assertFalse((bin_dir / "modloader.js").exists())
                self.assertFalse((bin_dir / "speedmod.js").exists())

    def test_pre_launch_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mods_dir = root / "mods"
            m1 = mods_dir / "demo"
            m1.mkdir(parents=True)
            (m1 / "entry.js").write_text("var x = 42;", encoding="utf-8")
            (m1 / "mod.json").write_text(
                json.dumps({"id": "demo", "order": 10, "entry": "entry.js"}),
                encoding="utf-8",
            )
            game_root = root / "Game"
            bin_dir = game_root / "bin"
            bin_dir.mkdir(parents=True)
            exe_path = bin_dir / "ssr-stove-shield.exe"
            exe_path.write_bytes(b"MZ_TEST")

            cfg_path = root / "config.json"
            cfg_path.write_text("{}", encoding="utf-8")
            orig_store = config._DEFAULT_STORE
            test_store = config.ConfigStore(cfg_path)
            test_store.load()
            config._DEFAULT_STORE = test_store
            logs: list[str] = []
            try:
                with mock.patch.object(paths, "mods_dir", return_value=mods_dir), \
                     mock.patch.object(pe_pipeline, "ensure_exe_state", return_value="modloader_safecut_v4") as m_pe:
                    ok = modloader.pre_launch(str(game_root), str(exe_path), log=logs.append, use_ucldr=False)
                    self.assertTrue(ok)
                    m_pe.assert_called_once()
                    self.assertEqual(
                        m_pe.call_args.kwargs.get("loader_script_name"), "modloader.js"
                    )
                    self.assertTrue((bin_dir / "modloader.js").is_file())
                    self.assertIn("var x = 42;", (bin_dir / "modloader.js").read_text(encoding="utf-8"))

                    # Legacy name option: hook target and generated file both use speedmod.js
                    modloader.set_use_legacy_script_name(True)
                    m_pe.reset_mock()
                    ok = modloader.pre_launch(str(game_root), str(exe_path), log=logs.append, use_ucldr=True)
                    self.assertTrue(ok)
                    self.assertEqual(
                        m_pe.call_args.kwargs.get("loader_script_name"), "speedmod.js"
                    )
                    self.assertTrue((bin_dir / "speedmod.js").is_file())
                    self.assertIn(
                        "var x = 42;", (bin_dir / "speedmod.js").read_text(encoding="utf-8")
                    )
                    self.assertEqual(modloader.get_loader_script_name(), "speedmod.js")
            finally:
                config._DEFAULT_STORE = orig_store

    def test_detect_status_and_patch_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game_root = root / "Game"
            bin_dir = game_root / "bin"
            bin_dir.mkdir(parents=True)
            exe_path = bin_dir / "ssr-stove-shield.exe"
            orig_bytes = b"MZ" + b"VANILLA_BODY" * 20
            cur_bytes = orig_bytes[:20] + b"MODIFIED" + orig_bytes[28:]
            exe_path.write_bytes(cur_bytes)

            backups = root / "backups"
            backups.mkdir()
            (backups / "ssr-stove-shield.exe.orig").write_bytes(orig_bytes)
            (bin_dir / "modloader.js").write_text("// ok", encoding="utf-8")

            mods_dir = root / "mods"
            m = mods_dir / "demo"
            m.mkdir(parents=True)
            (m / "entry.js").write_text("var a = 1;", encoding="utf-8")
            (m / "mod.json").write_text(
                json.dumps({"id": "demo", "order": 10, "entry": "entry.js"}),
                encoding="utf-8",
            )

            cfg_path = root / "config.json"
            cfg_path.write_text(json.dumps({"modloader": {"enabled": True, "use_ucldr": False, "safecut_tier": 4}}), encoding="utf-8")
            orig_store = config._DEFAULT_STORE
            test_store = config.ConfigStore(cfg_path)
            test_store.load()
            config._DEFAULT_STORE = test_store
            try:
                pe_pipeline.invalidate_status_cache()
                with mock.patch.object(paths, "backups_dir", return_value=backups), \
                     mock.patch.object(paths, "mods_dir", return_value=mods_dir), \
                     mock.patch.object(pe_pipeline.toolkit_patch, "detect_js_hook", return_value="modloader.js") as m_hook, \
                     mock.patch.object(pe_pipeline.safecut_patch, "is_safecut_applied", return_value=True) as m_sc:
                    detail = modloader.get_patch_detail(str(game_root), str(exe_path))
                    self.assertEqual(detail["status"], "modloader+safecut")
                    self.assertEqual(detail["js_hook"], "modloader.js")
                    self.assertTrue(detail["has_safecut"])
                    self.assertTrue(detail["has_backup"])
                    self.assertEqual(detail["diff_bytes"], 8)
                    self.assertTrue(detail["loader_script_exists"])
                    self.assertEqual(detail["loader_script_size"], 5)
                    self.assertEqual(detail["next_launch_plan"], "modloader+safecut")
                    self.assertEqual(detail["enabled_mod_count"], 1)
                    self.assertEqual(m_hook.call_count, 1)
                    self.assertEqual(m_sc.call_count, 1)

                    # Second call hits _STATUS_CACHE (zero re-detection)
                    detail2 = modloader.get_patch_detail(str(game_root), str(exe_path))
                    self.assertEqual(detail2["status"], "modloader+safecut")
                    self.assertEqual(m_hook.call_count, 1)
                    self.assertEqual(m_sc.call_count, 1)

                    # Modifying the exe invalidates cache key via stat size/mtime
                    exe_path.write_bytes(cur_bytes + b"EXTRA")
                    detail3 = modloader.get_patch_detail(str(game_root), str(exe_path))
                    self.assertEqual(m_hook.call_count, 2)

                    # Legacy name selected: speedmod.js hook counts as active ModLoader hook
                    modloader.set_use_legacy_script_name(True)
                    (bin_dir / "speedmod.js").write_text("// legacy-ok", encoding="utf-8")
                    m_hook.return_value = "speedmod.js"
                    legacy_detail = modloader.get_patch_detail(str(game_root), str(exe_path))
                    self.assertEqual(legacy_detail["loader_script_name"], "speedmod.js")
                    self.assertEqual(legacy_detail["status"], "modloader+safecut")
                    self.assertEqual(legacy_detail["js_hook"], "speedmod.js")
                    self.assertTrue(legacy_detail["has_toolkit"])
                    self.assertTrue(legacy_detail["loader_script_exists"])
                    self.assertEqual(
                        legacy_detail["loader_script_size"], len(b"// legacy-ok")
                    )
                    self.assertTrue(legacy_detail["use_legacy_script_name"])
            finally:
                pe_pipeline.invalidate_status_cache()
                config._DEFAULT_STORE = orig_store


if __name__ == "__main__":
    unittest.main()
