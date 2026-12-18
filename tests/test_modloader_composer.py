# -*- coding: utf-8 -*-
"""Tests for modloader manifest discovery, dependency checks, and JS composition."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from unittest import mock

from modloader.composer import (
    check_js_syntax,
    compose_speedmod_js,
    validate_js_source,
    write_loader_js,
    write_speedmod_js,
)
from modloader.registry import ModDependencyError, discover_mods, resolve_enabled_mods

RUNTIME_JS = Path(__file__).resolve().parent.parent / "modloader" / "runtime.js"


class TestModloaderComposer(unittest.TestCase):
    def test_discover_order_and_single_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m_b = root / "beta"
            m_b.mkdir()
            (m_b / "entry.js").write_text("var beta = 2;", encoding="utf-8")
            (m_b / "mod.json").write_text(
                json.dumps({"id": "beta", "name": "Beta", "order": 50, "entry": "entry.js"}),
                encoding="utf-8",
            )

            m_a = root / "alpha"
            m_a.mkdir()
            (m_a / "a.js").write_text("var alpha = 1;", encoding="utf-8")
            (m_a / "mod.json").write_text(
                json.dumps({"id": "alpha", "name": "Alpha", "order": 10, "entry": "a.js"}),
                encoding="utf-8",
            )

            (root / "extra_dropin.js").write_text("var dropin = 3;", encoding="utf-8")

            mods = discover_mods(root)
            self.assertEqual([m.id for m in mods], ["alpha", "beta", "extra_dropin"])
            self.assertFalse(mods[0].is_single_file)
            self.assertTrue(mods[2].is_single_file)

    def test_dependency_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mod_id, order, req in (("base", 10, []), ("addon", 20, ["base"])):
                d = root / mod_id
                d.mkdir()
                (d / "entry.js").write_text(f"// {mod_id}", encoding="utf-8")
                (d / "mod.json").write_text(
                    json.dumps({"id": mod_id, "order": order, "entry": "entry.js", "requires": req}),
                    encoding="utf-8",
                )
            mods = discover_mods(root)
            with self.assertRaises(ModDependencyError):
                resolve_enabled_mods(mods, {"base": {"enabled": False}, "addon": {"enabled": True}})
            ok = resolve_enabled_mods(mods, {"base": {"enabled": True}, "addon": {"enabled": True}})
            self.assertEqual([m.id for m in ok], ["base", "addon"])

    def test_template_expansion_conditional_and_minify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root / "demo"
            d.mkdir()
            (d / "dict.js").write_text("function convertT2S(s){ return s; }", encoding="utf-8")
            (d / "table.json").write_text('{\n  "a": 1,\n  "b": "中文"\n}\n', encoding="utf-8")
            (d / "entry.js").write_text(
                "var VER = '@V@';\n/* __DICT__ */\nvar T = __TABLE__;\n",
                encoding="utf-8",
            )
            (d / "mod.json").write_text(
                json.dumps({
                    "id": "demo",
                    "order": 10,
                    "entry": "entry.js",
                    "templates": {
                        "@V@": "v2",
                        "/* __DICT__ */": {"file": "dict.js", "format": "raw", "when_option": "t2s"},
                        "__TABLE__": {"file": "table.json", "format": "json_minify"},
                    },
                    "options": [{"key": "t2s", "type": "bool", "default": True}],
                }),
                encoding="utf-8",
            )
            mods = discover_mods(root)

            js_on, ids = compose_speedmod_js(
                mods, {"demo": {"enabled": True, "options": {"t2s": True}}}, RUNTIME_JS
            )
            self.assertEqual(ids, ["demo"])
            self.assertIn("var VER = 'v2';", js_on)
            self.assertIn("function convertT2S(s){ return s; }", js_on)
            self.assertIn('var T = {"a":1,"b":"中文"};', js_on)
            self.assertIn("CznModLoader", js_on)
            if shutil.which("node"):
                ok, err = check_js_syntax(js_on)
                self.assertTrue(ok, err)

            js_off, _ = compose_speedmod_js(
                mods, {"demo": {"enabled": True, "options": {"t2s": False}}}, RUNTIME_JS
            )
            self.assertNotIn("function convertT2S", js_off)

    def test_empty_mods_and_atomic_write(self):
        js_empty, ids = compose_speedmod_js([], {}, RUNTIME_JS)
        self.assertEqual(ids, [])
        self.assertIn("no active mods", js_empty)
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            out = write_speedmod_js(bin_dir, js_empty, check_syntax=True)
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_text(encoding="utf-8"), js_empty)
            legacy_out = write_loader_js(
                bin_dir, "var legacy = 1;\n", check_syntax=True, script_name="speedmod.js"
            )
            self.assertEqual(legacy_out.name, "speedmod.js")
            self.assertEqual(legacy_out.read_text(encoding="utf-8"), "var legacy = 1;\n")
            self.assertTrue((bin_dir / "modloader.js").is_file())
            with self.assertRaises(ValueError):
                write_loader_js(bin_dir, "var x = 1;\n", script_name="../evil.js")

    def test_real_public_mods_compose_and_syntax_check(self):
        repo_mods = Path(__file__).resolve().parent.parent / "mods"
        manifests = discover_mods(repo_mods)
        ids_found = [m.id for m in manifests]
        self.assertIn("speedmod", ids_found)
        self.assertIn("skinrender", ids_found)
        self.assertLess(ids_found.index("speedmod"), ids_found.index("skinrender"))

        speedmod_manifest = next(m for m in manifests if m.id == "speedmod")
        skinrender_manifest = next(m for m in manifests if m.id == "skinrender")
        self.assertEqual(speedmod_manifest.options, ())
        self.assertEqual(speedmod_manifest.author, "9S")
        self.assertEqual(skinrender_manifest.author, "夜瞳 / 如果那时")

        states = {
            "speedmod": {"enabled": True},
            "skinrender": {"enabled": True},
        }
        enabled = resolve_enabled_mods(manifests, states)
        composed, loaded = compose_speedmod_js(enabled, states, RUNTIME_JS)
        self.assertEqual(loaded, ["speedmod", "skinrender"])
        self.assertNotIn("__SKIN_TABLE__", composed)
        self.assertNotIn("/* __INJECT_T2S_DICT__ */", composed)
        self.assertNotIn("@V@", composed)
        self.assertIn("convertT2S", composed)
        self.assertIn("applyClientOverrides", composed)
        self.assertLess(composed.index("MOD-BEGIN speedmod"), composed.index("MOD-BEGIN skinrender"))
        ok_py, err_py = validate_js_source(composed)
        self.assertTrue(ok_py, err_py)
        if shutil.which("node"):
            ok, err = check_js_syntax(composed)
            self.assertTrue(ok, err)

    def test_skinunlocker_mod_discover_options_and_compose(self):
        repo_mods = Path(__file__).resolve().parent.parent / "mods"
        manifests = discover_mods(repo_mods)
        manifest = next((m for m in manifests if m.id == "skinunlocker"), None)
        self.assertIsNotNone(manifest)
        assert manifest is not None
        self.assertFalse(manifest.default_enabled)
        self.assertEqual(manifest.order, 60)
        self.assertEqual(
            tuple(opt.key for opt in manifest.options),
            ("probe_mode", "active_unlock", "log_all_netquery"),
        )
        defaults = {opt.key: opt.default for opt in manifest.options}
        self.assertEqual(
            defaults,
            {"probe_mode": False, "active_unlock": True, "log_all_netquery": False},
        )

        speedmod_manifest = next(m for m in manifests if m.id == "speedmod")
        for opts in (
            {},
            {"probe_mode": True, "active_unlock": False, "log_all_netquery": True},
            {"probe_mode": False, "active_unlock": True, "log_all_netquery": False},
        ):
            states = {
                "speedmod": {"enabled": True},
                "skinunlocker": {"enabled": True, "options": opts},
            }
            enabled = resolve_enabled_mods([speedmod_manifest, manifest], states)
            composed, loaded = compose_speedmod_js(enabled, states, RUNTIME_JS)
            self.assertEqual(loaded, ["speedmod", "skinunlocker"])
            self.assertIn("MOD-BEGIN skinunlocker", composed)
            self.assertIn("skin_unlocker_config.json", composed)
            self.assertIn("bindActiveUser", composed)
            self.assertIn("equip_info", composed)
            self.assertIn("matchBlockedAssetCommand", composed)
            self.assertIn("matchBlockedMultiplaySkinPayload", composed)
            self.assertIn("findUnownedSkinRefDeep", composed)
            self.assertIn("BLOCKED-MULTIPLAY-SKIN", composed)
            self.assertIn("isForeignCharObject", composed)
            self.assertIn("inForeignSkinResolveDepth", composed)
            self.assertIn("MultiplaySkinUtil.", composed)
            self.assertIn("peer_lobby", composed)
            self.assertIn("MP-PARTNER", composed)
            self.assertIn("foreignSkippedChars", composed)
            self.assertIn("foreignSkinBypassCount", composed)
            self.assertIn("isForeignOnlyCharId", composed)
            self.assertIn("resolveLocalCardSkin", composed)
            self.assertIn("CARD-SKIN", composed)
            self.assertNotIn("extractCharIdFromCardId", composed)
            self.assertIn("_rsp\\d+", composed)
            self.assertIn("toggleLbkCardId", composed)
            self.assertNotIn("CARD-API", composed)
            self.assertIn("set_profile_portrait", composed)
            self.assertIn("savedata_bookmark_style", composed)
            self.assertIn("style_bookmark_save", composed)
            self.assertIn("update_profile_style", composed)
            self.assertIn("c === 'friend'", composed)
            self.assertNotIn("__SKIN_TABLE__", composed)
            self.assertNotIn("/* __INJECT_T2S_DICT__ */", composed)
            self.assertNotIn("@V@", composed)
            ok_py, err_py = validate_js_source(composed)
            self.assertTrue(ok_py, err_py)
            if shutil.which("node"):
                ok, err = check_js_syntax(composed)
                self.assertTrue(ok, err)

    def test_pure_python_js_validator_and_no_node_subprocess(self):
        self.assertTrue(validate_js_source("var r = /['\"({]/g; const s = `hi ${1 + (2)}`;")[0])
        self.assertFalse(validate_js_source("   ")[0])
        self.assertFalse(validate_js_source("var x = __SKIN_TABLE__;")[0])
        self.assertFalse(validate_js_source("/* unclosed")[0])
        self.assertFalse(validate_js_source("function f() { return (1; }")[0])

        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            with mock.patch("modloader.composer.subprocess.run") as m_run:
                out = write_loader_js(bin_dir, "var ok = 1;\n", check_syntax=True)
                self.assertTrue(out.is_file())
                m_run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
