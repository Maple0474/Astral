# -*- coding: utf-8 -*-
"""Tests for i18n catalogs and runtime helpers."""
from __future__ import annotations

import string
import unittest

from core import i18n
from locales import en_US, zh_CN

_FMT = string.Formatter()


def _placeholders(template: str) -> set[str]:
    return {
        fname
        for _lit, fname, _spec, _conv in _FMT.parse(template)
        if fname is not None
    }


class TestI18nCatalogs(unittest.TestCase):
    def test_key_parity(self):
        zh_keys = set(zh_CN.MESSAGES.keys())
        en_keys = set(en_US.MESSAGES.keys())
        self.assertEqual(zh_keys - en_keys, set(), "Keys only in zh_CN")
        self.assertEqual(en_keys - zh_keys, set(), "Keys only in en_US")

    def test_placeholder_parity(self):
        for key in zh_CN.MESSAGES:
            zh_ph = _placeholders(zh_CN.MESSAGES[key])
            en_ph = _placeholders(en_US.MESSAGES[key])
            self.assertEqual(zh_ph, en_ph, f"Placeholder mismatch for {key}")

    def test_translation_and_lazy(self):
        orig = i18n.lang()
        try:
            i18n.set_language("zh")
            msg = i18n.lazy("panel.exe_found", exe="game.exe")
            self.assertIn("存在", str(msg))
            i18n.set_language("en")
            self.assertIn("found", str(msg))
            self.assertEqual(i18n.t("btn.launch"), "Launch game")
            self.assertEqual(i18n.t_for("zh", "btn.launch"), "启动游戏")
            self.assertEqual(i18n.t_for("en", "app.window_title"), "Astral")
            self.assertEqual(i18n.t_for("zh", "app.window_title"), "织梦 · Astral")
        finally:
            i18n.set_language(orig)

    def test_retranslate_line(self):
        en_line = i18n.retranslate_line("[+] 静默续期成功", "en")
        self.assertEqual(en_line, "[+] Silent renew succeeded")
        zh_line = i18n.retranslate_line(en_line, "zh")
        self.assertEqual(zh_line, "[+] 静默续期成功")


if __name__ == "__main__":
    unittest.main()
