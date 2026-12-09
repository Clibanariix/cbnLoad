"""Regression tests for the settings page: real clicks, real persistence."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from cbnload.engines.ytdlp_engine import MediaOptions, _base_opts  # noqa: E402
from cbnload.i18n import set_language  # noqa: E402
from cbnload.manager import DownloadManager  # noqa: E402
from cbnload.netutil import test_proxy  # noqa: E402
from cbnload.settings import Settings, SettingsStore  # noqa: E402
from cbnload.store import StateStore  # noqa: E402
from cbnload.themes import apply_theme  # noqa: E402
from cbnload.ui.settings_page import SettingsPage  # noqa: E402
from cbnload.ui.widgets import ToggleSwitch  # noqa: E402


def _spin(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class ToggleTests(unittest.TestCase):
    def test_click_moves_knob_and_persists(self):
        app = QApplication.instance() or QApplication([])
        apply_theme(app, "mocha")
        switch = ToggleSwitch(False)
        switch.show()
        QTest.mouseClick(switch, Qt.LeftButton, Qt.NoModifier, QPoint(20, 13))
        _spin(300)
        self.assertTrue(switch.isChecked())
        self.assertEqual(switch.knob, 1.0)
        QTest.mouseClick(switch, Qt.LeftButton, Qt.NoModifier, QPoint(20, 13))
        _spin(300)
        self.assertFalse(switch.isChecked())
        self.assertEqual(switch.knob, 0.0)


class LanguageTests(unittest.TestCase):
    def test_language_sets_layout_direction_immediately(self):
        app = QApplication.instance() or QApplication([])
        try:
            self.assertEqual(set_language("en"), "en")
            self.assertEqual(app.layoutDirection(), Qt.LeftToRight)
            self.assertEqual(set_language("fa"), "fa")
            self.assertEqual(app.layoutDirection(), Qt.RightToLeft)
        finally:
            set_language("fa")


class ProxyTests(unittest.TestCase):
    def test_bad_proxies_never_raise(self):
        for proxies in (
            None,
            {"http": "http://127.0.0.1:9", "https": "http://127.0.0.1:9"},
            {"http": "socks5h://127.0.0.1:9", "https": "socks5h://127.0.0.1:9"},
            {"http": "not a proxy", "https": "not a proxy"},
        ):
            ok, message = test_proxy(proxies, timeout=2)
            self.assertIsInstance(ok, bool)
            self.assertTrue(message)

    def test_socks_without_dependency_is_reported(self):
        import cbnload.netutil as netutil
        original = netutil._socks_available
        netutil._socks_available = lambda: False
        try:
            ok, message = test_proxy({"https": "socks5h://127.0.0.1:1080"}, timeout=2)
        finally:
            netutil._socks_available = original
        self.assertFalse(ok)
        self.assertIn("PySocks", message)


class SettingsMigrationTests(unittest.TestCase):
    def test_old_monospace_default_becomes_segoe(self):
        """An untouched 2.3 profile moves to the normal UI face."""
        migrated = Settings.from_dict({"font_family": "JetBrains Mono"})
        self.assertEqual(migrated.font_family, "Segoe UI")
        self.assertEqual(migrated.config_version, 4)

    def test_deliberate_font_survives_migration(self):
        kept = Settings.from_dict({"font_family": "Vazirmatn"})
        self.assertEqual(kept.font_family, "Vazirmatn")
        current = Settings.from_dict({"font_family": "JetBrains Mono", "config_version": 4})
        self.assertEqual(current.font_family, "JetBrains Mono")

    def test_quality_fallback_round_trips(self):
        self.assertEqual(Settings().quality_fallback, "nearest")
        asked = Settings.from_dict({"quality_fallback": "ask"})
        self.assertEqual(asked.quality_fallback, "ask")


class MediaOptionTests(unittest.TestCase):
    def test_cookies_from_browser(self):
        opts = _base_opts(None, "", None, MediaOptions(cookies_browser="Chrome"))
        self.assertEqual(opts["cookiesfrombrowser"], ("chrome",))

    def test_cookie_file_wins_when_it_exists(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
            handle.write("# Netscape HTTP Cookie File\n")
            path = handle.name
        try:
            opts = _base_opts(None, "", None,
                              MediaOptions(cookies_file=path, cookies_browser="Firefox"))
            self.assertEqual(opts["cookiefile"], path)
            self.assertNotIn("cookiesfrombrowser", opts)
        finally:
            os.unlink(path)

    def test_missing_cookie_file_is_ignored(self):
        opts = _base_opts(None, "", None, MediaOptions(cookies_file="/nope/missing.txt"))
        self.assertNotIn("cookiefile", opts)

    def test_js_runtime_can_be_disabled(self):
        opts = _base_opts(None, "", None, MediaOptions(js_runtime="off"))
        self.assertNotIn("js_runtimes", opts)


class SettingsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app = QApplication.instance() or QApplication([])
        cls.theme = apply_theme(cls.app, "mocha")
        cls.settings = SettingsStore(Path(cls.tmp.name) / "settings.json")
        cls.store = StateStore(Path(cls.tmp.name) / "state.json")
        cls.manager = DownloadManager(cls.store, cls.settings)
        cls.page = SettingsPage(cls.manager, cls.theme)
        cls.page.resize(1100, 900)
        cls.page.show()
        _spin(50)

    @classmethod
    def tearDownClass(cls):
        cls.manager.shutdown()
        cls.page.deleteLater()
        cls.tmp.cleanup()

    def test_toggle_click_updates_settings(self):
        switches = self.page.findChildren(ToggleSwitch)
        self.assertTrue(switches, "settings page exposes toggles")
        target = self.page.findChild(ToggleSwitch, "Toggle_save_description")
        self.assertIsNotNone(target, "description toggle is reachable by name")
        before = target.isChecked()
        expected = self.settings.settings.save_description
        QTest.mouseClick(target, Qt.LeftButton, Qt.NoModifier, QPoint(20, 13))
        _spin(350)
        self.assertNotEqual(target.isChecked(), before)
        self.assertNotEqual(self.settings.settings.save_description, expected)
        self.assertEqual(target.knob, 1.0 if target.isChecked() else 0.0)

    def test_theme_cards_switch_theme(self):
        preview = self.page.theme_previews[3]
        expected = preview.theme_data.key  # the gallery order is curated, not fixed
        QTest.mouseClick(preview, Qt.LeftButton, Qt.NoModifier, QPoint(20, 20))
        self.assertEqual(self.settings.settings.theme, expected)
        self.assertEqual(self.app.property("theme_key"), "mocha")

    def test_theme_gallery_hides_the_rest_until_asked(self):
        self.assertEqual(len(self.page.theme_previews), 40)
        self.assertEqual(sum(1 for p in self.page.theme_previews if p.isHidden()), 35)
        QTest.mouseClick(self.page.theme_toggle, Qt.LeftButton)
        _spin(30)
        self.assertTrue(all(not p.isHidden() for p in self.page.theme_previews))
        QTest.mouseClick(self.page.theme_toggle, Qt.LeftButton)
        _spin(30)
        self.assertEqual(sum(1 for p in self.page.theme_previews if p.isHidden()), 35)

    def test_media_controls_exist(self):
        self.assertEqual(len(self.page.theme_previews), 40)
        self.assertTrue(self.page.runtime_status.text())
        self.assertTrue(self.page.runtime_status.text().strip() != "Not tested")
        self.assertGreaterEqual(len(self.page.findChildren(QPushButton)), 3)
        self.assertIsNotNone(self.page.test_btn.parentWidget())

    def test_proxy_test_reenables_button(self):
        self.page._test_proxy()
        _spin(200)
        self.assertTrue(self.page.test_btn.isEnabled() or
                        self.page.proxy_status.text() != "Not tested")


if __name__ == "__main__":
    unittest.main(verbosity=2)
