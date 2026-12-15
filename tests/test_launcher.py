# -*- coding: utf-8 -*-
"""Tests for launcher package (captcha, game, auth, runner) and modloader stub."""
from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# Stub external third-party packages when running in stdlib-only test env
for _mod_name in (
    "curl_cffi",
    "Crypto",
    "Crypto.Cipher",
    "Crypto.PublicKey",
):
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = types.ModuleType(_mod_name)

if not hasattr(sys.modules["curl_cffi"], "CurlHttpVersion"):
    sys.modules["curl_cffi"].CurlHttpVersion = types.SimpleNamespace(V1_1="1.1")
    sys.modules["curl_cffi"].requests = types.SimpleNamespace(Session=mock.MagicMock())
if not hasattr(sys.modules["Crypto.Cipher"], "AES"):
    sys.modules["Crypto.Cipher"].AES = types.SimpleNamespace(MODE_ECB=1, MODE_CBC=2, new=mock.MagicMock())
    sys.modules["Crypto.Cipher"].PKCS1_v1_5 = types.SimpleNamespace(new=mock.MagicMock())
if not hasattr(sys.modules["Crypto.PublicKey"], "RSA"):
    sys.modules["Crypto.PublicKey"].RSA = types.SimpleNamespace(import_key=mock.MagicMock(), generate=mock.MagicMock())

import modloader
from core import config
from launcher import auth, captcha, game, runner


class TestLauncherCaptcha(unittest.TestCase):
    def test_encode_decode(self):
        c = captcha.encode_click([(206, 28), (40, 141)])
        self.assertEqual(c, "MjA2LDI4LDQwLDE0MQ==")
        self.assertEqual(captcha.decode_value(c), "206,28,40,141")
        self.assertEqual(captcha.encode_rotate(53), "NTM=")
        self.assertEqual(captcha.encode_rotate(300), "MzAw")

    def test_captcha_flow_multi_step(self):
        step1 = captcha.CaptchaStep("k1", "click", "m1", "p1", 1, 2)
        step2 = captcha.CaptchaStep("k2", "rotate", "m2", "p2", 2, 2)
        fake_bc = mock.MagicMock()
        fake_bc.fetch.side_effect = [step1, step2]
        fake_bc.download.side_effect = lambda st: st
        fake_bc.submit.side_effect = [
            {"code": captcha.CODE_CAPTCHA_MORE},
            {"code": captcha.CODE_OK, "value": {"token": "TOK_123"}},
        ]
        fake_bc.extract_token.return_value = "TOK_123"
        flow = captcha.CaptchaFlow(fake_bc, answer=lambda st: "ans")
        self.assertEqual(flow.run(), "TOK_123")


class TestLauncherGame(unittest.TestCase):
    def test_normalize_install_root(self):
        root, _notes = game.normalize_install_root(' "D:/Games/CZN/bin/ssr-stove-shield.exe" ')
        self.assertEqual(Path(root).as_posix().rstrip("/"), "D:/Games/CZN")
        root2, _ = game.normalize_install_root("D:\\Games\\CZN\\bin\\")
        self.assertEqual(Path(root2).as_posix().rstrip("/"), "D:/Games/CZN")

    def test_game_exe_probe_and_config_set_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = tmp_path / "config.json"
            cfg_path.write_text("{}", encoding="utf-8")
            game_dir = tmp_path / "CZN"
            exe = game_dir / "bin" / "ssr-stove-shield.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")

            orig_store = config._DEFAULT_STORE
            test_store = config.ConfigStore(cfg_path)
            test_store.load()
            config._DEFAULT_STORE = test_store
            try:
                ok, _ = game.game_exe_probe(str(game_dir))
                self.assertTrue(ok)
                game.set_install_root(str(exe))
                self.assertEqual(game.get_install_root(), str(game_dir))
                game.clear_device_config()
                self.assertEqual(game.get_install_root(), "")
            finally:
                config._DEFAULT_STORE = orig_store


class TestLauncherAuthAndRunner(unittest.TestCase):
    def test_saved_account_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "state.json"
            sf.write_text(
                json.dumps({
                    "launcher_refresh": "RT_123",
                    "member_no": "1001",
                    "guid": "2002",
                    "nickname": "PlayerOne",
                }),
                encoding="utf-8",
            )
            with mock.patch("launcher.auth.get_state_file", return_value=sf):
                summary = auth.get_saved_account_summary()
                self.assertEqual(
                    summary,
                    {
                        "has_refresh": True,
                        "member_no": "1001",
                        "guid": "2002",
                        "nickname": "PlayerOne",
                    },
                )

    def test_build_env_and_required_info(self):
        fake_auth = types.SimpleNamespace(
            launcher_access="LA",
            launcher_refresh="LR",
            member_no="1001",
            guid="2002",
            nickname="PlayerOne",
            expire_in="21599",
            country_cd="JP",
            game_access_token="GA_TOKEN",
            game_refresh_token="GR_TOKEN",
            game_member_no="1001",
            game_guid="2002",
            game_nickname="PlayerOne",
            game_expire_in="21599",
            game_member={
                "reg_dt": "1700000000000",
                "birth_dt": "946684800000",
                "person_verify_yn": "n",
                "parent_verify_yn": "n",
                "email_verify_yn": "y",
            },
        )
        env = runner.build_env(fake_auth, {})
        self.assertGreaterEqual(len(env), 29)
        self.assertEqual(env["access_token"], "GA_TOKEN")
        ri = runner.build_required_info(fake_auth)
        runner.validate_required_info(ri)
        self.assertEqual(ri["guid"], "2002")

    def test_launch_with_pipeline_calls_pre_launch_first(self):
        order = []
        with mock.patch.object(
            modloader, "pre_launch", side_effect=lambda *a, **kw: order.append("pre") or True
        ), mock.patch.object(
            runner, "launch_game", side_effect=lambda *a, **kw: order.append("launch") or True
        ):
            ok = runner.launch_with_pipeline({"A": "1"})
            self.assertTrue(ok)
            self.assertEqual(order, ["pre", "launch"])

        with mock.patch.object(
            modloader, "pre_launch", return_value=False
        ), mock.patch.object(runner, "launch_game") as m_launch:
            ok = runner.launch_with_pipeline({"A": "1"})
            self.assertFalse(ok)
            m_launch.assert_not_called()

    def test_launch_with_ucldr_toggle(self):
        with tempfile.TemporaryDirectory() as tmp:
            game_root = Path(tmp) / "CZN"
            bin_dir = game_root / "bin"
            bin_dir.mkdir(parents=True)
            exe = bin_dir / "ssr-stove-shield.exe"
            exe.write_bytes(b"MZ")
            ucldr = bin_dir / "ucldr_ChaosZeroNightmare_GL_loader_x64.exe"
            ucldr.write_bytes(b"MZ")

            with mock.patch.object(game, "get_install_root", return_value=str(game_root)), \
                 mock.patch.object(game, "get_game_exe_path", return_value=str(exe)), \
                 mock.patch.object(modloader, "pre_launch", return_value=True) as m_pre, \
                 mock.patch("launcher.runner.subprocess.Popen") as m_popen:
                m_popen.return_value = types.SimpleNamespace(pid=4321)
                ok = runner.launch_with_pipeline({"TEST_VAR": "1"}, use_ucldr=True)
                self.assertTrue(ok)
                self.assertEqual(m_pre.call_args.kwargs.get("use_ucldr"), True)
                m_popen.assert_called_once()
                cmd = m_popen.call_args.args[0]
                self.assertEqual(cmd, [str(ucldr), r"bin\ssr-stove-shield.exe"])
                self.assertEqual(m_popen.call_args.kwargs.get("cwd"), str(game_root))

            ucldr.unlink()
            with mock.patch.object(game, "get_install_root", return_value=str(game_root)), \
                 mock.patch.object(game, "get_game_exe_path", return_value=str(exe)), \
                 mock.patch.object(modloader, "pre_launch", return_value=True):
                self.assertFalse(runner.launch_with_pipeline({}, use_ucldr=True))

    def test_launch_ucldr_winerror_740_uac_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            game_root = Path(tmp) / "CZN"
            bin_dir = game_root / "bin"
            bin_dir.mkdir(parents=True)
            exe = bin_dir / "ssr-stove-shield.exe"
            exe.write_bytes(b"MZ")
            ucldr = bin_dir / "ucldr_ChaosZeroNightmare_GL_loader_x64.exe"
            ucldr.write_bytes(b"MZ")

            err_740 = OSError(740, "Elevation required")
            err_740.winerror = 740
            with mock.patch.object(game, "get_install_root", return_value=str(game_root)), \
                 mock.patch.object(game, "get_game_exe_path", return_value=str(exe)), \
                 mock.patch.object(modloader, "pre_launch", return_value=True), \
                 mock.patch("launcher.runner.subprocess.Popen", side_effect=err_740), \
                 mock.patch("launcher.runner._launch_via_shellexec", return_value=(True, 0, 999)) as m_sh:
                ok = runner.launch_with_pipeline({}, use_ucldr=True)
                self.assertTrue(ok)
                m_sh.assert_called_once()
                self.assertEqual(m_sh.call_args.kwargs.get("verb"), "runas")

    def test_signin_google_oauth_flow(self):
        st = auth.StoveAuth()
        fake_resps = [
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "code": 0,
                    "value": {
                        "popup_url": "https://accounts.google.com/o/oauth2/auth?state=ST123",
                        "state": "ST123",
                    },
                },
            ),
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {"code": 91032, "message": "not signed yet"},
            ),
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {"code": 0, "value": {"sns_access_token": "GOOGLE_SNS_TOK"}},
            ),
            types.SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "code": 0,
                    "value": {
                        "access_token": "LA_GP_TOKEN",
                        "refresh_token": "LR_GP_TOKEN",
                        "expire_in": 21600,
                        "member": {
                            "member_no": 888001,
                            "guid": 999002,
                            "nickname": "GoogleUser",
                            "country_cd": "HK",
                        },
                    },
                },
            ),
        ]
        idx = {"i": 0}

        def fake_req(method, url, **kw):
            r = fake_resps[idx["i"]]
            idx["i"] += 1
            return r

        with mock.patch.object(st.s, "post", side_effect=lambda u, **kw: fake_req("POST", u, **kw)), \
             mock.patch.object(st.s, "get", side_effect=lambda u, **kw: fake_req("GET", u, **kw)), \
             mock.patch("launcher.auth.webbrowser.open") as m_open, \
             mock.patch("launcher.auth.time.sleep", return_value=None):
            res = st.signin_google(timeout_sec=30)
            self.assertIsNotNone(res)
            m_open.assert_called_once()
            self.assertEqual(st.signin_provider_cd, "GP")
            self.assertEqual(st.launcher_access, "LA_GP_TOKEN")
            self.assertEqual(st.launcher_refresh, "LR_GP_TOKEN")
            self.assertEqual(str(st.member_no), "888001")


if __name__ == "__main__":
    unittest.main()
