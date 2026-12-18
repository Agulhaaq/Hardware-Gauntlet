"""Unit tests for Hardware Gauntlet i18n localization engine."""

import unittest
from hwscan.core.i18n import set_locale, get_locale, _t


class TestI18n(unittest.TestCase):
    def setUp(self):
        set_locale("en")

    def test_default_locale_en(self):
        self.assertEqual(get_locale(), "en")
        self.assertEqual(_t("btn.scan"), "▶ RUN SCAN")
        self.assertEqual(_t("status.stable"), "STABLE")

    def test_switch_locale_es(self):
        set_locale("es")
        self.assertEqual(get_locale(), "es")
        self.assertEqual(_t("btn.scan"), "▶ EJECUTAR ANÁLISIS")
        self.assertEqual(_t("status.stable"), "ESTABLE")

    def test_switch_locale_de(self):
        set_locale("de")
        self.assertEqual(get_locale(), "de")
        self.assertEqual(_t("btn.scan"), "▶ SCAN STARTEN")
        self.assertEqual(_t("status.stable"), "STABIL")

    def test_fallback_missing_key(self):
        set_locale("es")
        # Missing key returns default or key itself
        self.assertEqual(_t("non.existent.key", default="Fallback"), "Fallback")
        self.assertEqual(_t("non.existent.key"), "non.existent.key")

    def test_fallback_unsupported_language(self):
        set_locale("fr")
        # Should gracefully fall back to English dictionary
        self.assertEqual(_t("btn.scan"), "▶ RUN SCAN")

    def test_app_tag_interpolates_version_across_locales(self):
        from hwscan import __version__

        expected_prefix = f"v{__version__}"
        for lang in ("en", "de", "es"):
            set_locale(lang)
            tag = _t("app.tag")
            self.assertTrue(tag.startswith(expected_prefix), f"{lang}: {tag!r}")


if __name__ == "__main__":
    unittest.main()
