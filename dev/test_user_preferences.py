import base64
import json
import os
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, _prepare_startup_settings, _validate_startup_settings,
)
from skins import DISPLAY_SKIN_SETTING
from user_data_manager import UserDataManager
from user_preferences import PreferenceSettings


class PreferenceCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.root / "URV")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)

    def test_legacy_values_migrate_and_preserve_qsettings(self):
        columns = {"order": ["date", "title"], "hidden": ["date"], "widths": {"date": 90, "title": 240}}
        legacy = {
            "navigator/columns": json.dumps(columns),
            "display/panel_expanded": False,
            "search/scope": "Current Sequence",
            "display/ui_zoom": 125,
            "window/geometry": QByteArray(b"\x00geometry\xff"),
            "window/state": QByteArray(b"\x01state\xfe"),
            "window/state_version": 5,
            "window/document_viewer_state": QByteArray(b"\x02viewer\xfd"),
            "viewer/bookmarks_width": 250,
        }
        for key, value in legacy.items():
            self.settings.setValue(key, value)
        self.settings.setValue("notes/example", "keep only in QSettings")
        self.settings.sync()
        preferences = PreferenceSettings(self.settings, self.manager)
        for key, value in legacy.items():
            with self.subTest(key=key):
                result = preferences.value(key)
                self.assertEqual(bytes(result) if isinstance(result, QByteArray) else result,
                                 bytes(value) if isinstance(value, QByteArray) else value)
                self.assertTrue(self.settings.contains(key))

        data = self.manager.load_settings()
        self.assertEqual(data["navigator"]["columns"], columns)
        self.assertFalse(data["display"]["panel_expanded"])
        self.assertEqual(data["search"]["scope"], "Current Sequence")
        self.assertEqual(data["view"]["ui_zoom"], 125)
        self.assertEqual(base64.b64decode(data["window"]["geometry"]), b"\x00geometry\xff")
        self.assertEqual(base64.b64decode(data["window"]["state"]), b"\x01state\xfe")
        self.assertEqual(base64.b64decode(data["window"]["document_viewer_state"]), b"\x02viewer\xfd")
        self.assertEqual(data["window"]["state_version"], 5)
        self.assertEqual(data["window"]["bookmarks_width"], 250)
        self.assertNotIn("notes", data)
        self.assertEqual(self.settings.value("notes/example"), "keep only in QSettings")
        self.assertEqual(self.manager.diagnostics()["migrated_settings"], len(legacy))
        preferences.value("search/scope")
        self.assertEqual(UserDataManager().diagnostics()["migrated_settings"], len(legacy))

    def test_store_is_primary_and_missing_values_use_defaults_without_migration(self):
        self.settings.setValue("display/ui_zoom", 100)
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 150}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        self.assertEqual(preferences.value("display/ui_zoom", 100), 150)
        self.assertEqual(preferences.value("search/scope", "Current Document"), "Current Document")
        self.assertEqual(self.manager.diagnostics()["migrated_settings"], 0)
        self.assertFalse(self.settings.contains("search/scope"))
        self.assertNotIn("scope", self.manager.load_settings()["search"])

    def test_writes_update_store_and_qsettings(self):
        preferences = PreferenceSettings(self.settings, self.manager)
        state = QByteArray(b"state")
        self.assertTrue(preferences.set_values({
            "display/ui_zoom": 110,
            "window/state": state,
            "window/state_version": 5,
        }))
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 110)
        self.assertEqual(bytes(self.settings.value("window/state")), b"state")
        self.assertEqual(int(self.settings.value("window/state_version")), 5)
        data = self.manager.load_settings()
        self.assertEqual(data["view"]["ui_zoom"], 110)
        self.assertEqual(base64.b64decode(data["window"]["state"]), b"state")
        self.assertEqual(data["window"]["state_version"], 5)
        self.assertEqual(self.manager.diagnostics()["migrated_settings"], 0)

    def test_qsettings_failure_rolls_back_both_stores_for_transactional_controls(self):
        self.settings.setValue("display/ui_zoom", 100)
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 125}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError):
            self.assertFalse(preferences.set_values({"display/ui_zoom": 150}, rollback_on_failure=True))
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 100)
        self.assertEqual(self.manager.load_settings()["view"]["ui_zoom"], 125)

    def test_user_store_write_failure_still_writes_qsettings(self):
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 100}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        with patch("user_data_manager.os.replace", side_effect=PermissionError), \
             self.assertLogs("user_data_manager", level="WARNING"):
            self.assertTrue(preferences.set_values({"display/ui_zoom": 125}))
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 125)
        self.assertEqual(self.manager.load_settings()["view"]["ui_zoom"], 100)

    def test_corrupt_json_falls_back_and_never_overwrites_legacy_or_corrupt_file(self):
        self.settings.setValue("search/scope", "Current Application")
        path = self.manager.get_user_data_path() / "settings.json"
        damaged = b"{broken"
        path.write_bytes(damaged)
        with self.assertLogs("user_data_manager", level="WARNING"):
            preferences = PreferenceSettings(self.settings, self.manager)
            self.assertEqual(preferences.value("search/scope", "Current Document"), "Current Application")
            self.assertTrue(preferences.set_values({"search/scope": "Current Sequence"}))
        self.assertEqual(self.settings.value("search/scope"), "Current Sequence")
        self.assertEqual(preferences.value("search/scope"), "Current Sequence")
        self.assertEqual(path.read_bytes(), damaged)
        with self.assertLogs("user_data_manager", level="WARNING"):
            self.assertEqual(self.manager.diagnostics()["settings_status"], "invalid")

    def test_bad_preference_falls_back_without_replacing_bad_value(self):
        self.settings.setValue("display/ui_zoom", 110)
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": "bad"}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        with self.assertLogs("user_preferences", level="WARNING"):
            self.assertEqual(preferences.value("display/ui_zoom"), 110)
        self.assertEqual(self.manager.load_settings()["view"]["ui_zoom"], "bad")

    def test_bad_window_state_uses_matching_legacy_state_and_version(self):
        self.settings.setValue("window/state", QByteArray(b"legacy"))
        self.settings.setValue("window/state_version", 3)
        self.assertTrue(self.manager.update_preferences({"window": {"state": "not-base64!", "state_version": 5}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        with self.assertLogs("user_preferences", level="WARNING"):
            state, version, source = preferences.window_state()
        self.assertEqual(bytes(state), b"legacy")
        self.assertEqual(int(version), 3)
        self.assertEqual(source, "fallback")
        self.assertEqual(self.manager.load_settings()["window"]["state"], "not-base64!")

    def test_legacy_window_state_and_default_version_migrate_together(self):
        self.settings.setValue("window/state", QByteArray(b"legacy"))
        preferences = PreferenceSettings(self.settings, self.manager)
        state, version, source = preferences.window_state()
        self.assertEqual((bytes(state), version, source), (b"legacy", 0, "legacy"))
        data = self.manager.load_settings()["window"]
        self.assertEqual(base64.b64decode(data["state"]), b"legacy")
        self.assertEqual(data["state_version"], 0)
        self.assertEqual(self.manager.diagnostics()["migrated_settings"], 1)

    def test_diagnostics_reports_manifest_and_settings_health(self):
        PreferenceSettings(self.settings, self.manager)
        self.assertEqual(self.manager.diagnostics(), {
            "schema_version": 1,
            "manifest_status": "ok",
            "settings_status": "ok",
            "migrated_settings": 0,
            "notes_status": "ok",
            "records_status": "ok",
            "migrated_notes": 0,
            "migrated_records": 0,
            "migrated_hidden_records": 0,
            "products_status": "ok",
            "applications_status": "ok",
            "migrated_products": 0,
            "migrated_applications": 0,
            "restore_state_status": "ok",
            "restore_authority": False,
            "restored_categories": [],
            "restore_timestamp": None,
            "restore_version": None,
            "identity_status": "ok",
            "product_uuid_count": 0,
            "application_uuid_count": 0,
            "record_uuid_count": 0,
            "duplicate_identity_checks": {"duplicate_uuids": 0, "duplicate_source_keys": 0},
            "session_manager": {
                "status": "missing", "active_session_count": 0, "stale_session_count": 0,
                "current_session_id": None, "maintenance_status": "unlocked",
                "lock_owner": None, "last_error": None,
            },
            "restore_transaction": {
                "active_transaction": False, "transaction_state": None,
                "rollback_count": 0, "last_rollback_time": None, "recovery_status": "not_needed",
            },
        })
        manifest_path = self.manager.get_user_data_path() / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["schema_version"] = 2
        self.assertTrue(self.manager.save_json("manifest.json", manifest))
        self.assertEqual(self.manager.diagnostics()["manifest_status"], "unsupported")
        manifest_path.write_text("{invalid", encoding="utf-8")
        with self.assertLogs("user_data_manager", level="WARNING"):
            result = self.manager.diagnostics()
        self.assertEqual(result["manifest_status"], "invalid")
        self.assertIsNone(result["schema_version"])

    def test_unsupported_manifest_leaves_store_unchanged_and_uses_qsettings(self):
        self.settings.setValue("display/ui_zoom", 110)
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 150}}))
        manifest_path = self.manager.get_user_data_path() / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["schema_version"] = 2
        self.assertTrue(self.manager.save_json("manifest.json", manifest))
        original = (self.manager.get_user_data_path() / "settings.json").read_bytes()
        with self.assertLogs("user_preferences", level="WARNING"):
            preferences = PreferenceSettings(self.settings, self.manager)
        self.assertEqual(preferences.value("display/ui_zoom"), 110)
        self.assertTrue(preferences.set_values({"display/ui_zoom": 125}))
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 125)
        self.assertEqual((self.manager.get_user_data_path() / "settings.json").read_bytes(), original)

    def test_temporary_recovery_does_not_read_or_write_persistent_store(self):
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 150}}))
        self.settings.setValue("features/enable_non_ectd", "invalid")
        original = (self.manager.get_user_data_path() / "settings.json").read_bytes()
        with ExitStack() as temporary, patch("desktop_app._startup_recovery_choice", return_value="defaults"):
            recovered = _prepare_startup_settings(self.settings, temporary, user_data_manager=self.manager)
            self.assertTrue(recovered.property("urv_temporary_defaults"))
            self.assertEqual(PreferenceSettings(recovered, None).value("display/ui_zoom", 100), 100)
            self.assertEqual((self.manager.get_user_data_path() / "settings.json").read_bytes(), original)
        self.assertEqual(self.settings.value("features/enable_non_ectd"), "invalid")

    def test_unknown_stored_skin_stays_readable_for_classic_fallback(self):
        self.assertTrue(self.manager.update_preferences({"display": {"skin": "sepia"}}))
        preferences = PreferenceSettings(self.settings, self.manager)
        self.assertEqual(preferences.value(DISPLAY_SKIN_SETTING), "sepia")
        self.assertTrue(preferences.set_values({DISPLAY_SKIN_SETTING: "dark"}))
        self.assertEqual(self.settings.value(DISPLAY_SKIN_SETTING), "dark")
        self.assertEqual(self.manager.load_settings()["display"]["skin"], "dark")

    def test_explicit_reset_removes_only_phase_two_store_preferences(self):
        self.assertTrue(self.manager.set_setting("future_data", {"keep": True}))
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 125}}))
        self.settings.setValue("features/enable_non_ectd", "invalid")
        with ExitStack() as temporary, patch("desktop_app._startup_recovery_choice", return_value="reset"):
            self.assertIs(_prepare_startup_settings(self.settings, temporary, user_data_manager=self.manager),
                          self.settings)
        self.assertEqual(self.manager.load_settings()["future_data"], {"keep": True})
        self.assertNotIn("ui_zoom", self.manager.load_settings()["view"])


class PreferenceWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.root / "URV")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        self.windows = []
        self.addCleanup(self.close_windows)

    def close_windows(self):
        for window in self.windows:
            window.close()
            while window.document_tabs.count():
                window._close_document_tab(0)
            window.deleteLater()
        QTest.qWait(30)

    def make_window(self, manager=None):
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=self.settings, user_data_manager=manager)
        self.windows.append(window)
        window.show()
        self.app.processEvents()
        self.app.processEvents()
        return window

    def test_skin_selector_lists_skins_and_saves_choice(self):
        window = self.make_window(self.manager)
        self.assertFalse(hasattr(window, "skin_combo"))
        self.assertEqual(
            [action.text() for action in window.skin_group.actions()],
            ["Classic", "Light", "Dark"],
        )
        self.assertEqual(window.skin_menu.title(), "Skin")
        self.assertIs(window.skin_group.checkedAction(), window.skin_actions["classic"])
        self.assertEqual(len([action for action in window.skin_actions.values() if action.isChecked()]), 1)
        self.assertEqual(window._ui_zoom.skin.key, "classic")
        self.assertIn("#d4d0c8", window.styleSheet())
        window.skin_actions["dark"].trigger()
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.skin.key, "dark")
        self.assertIs(window.skin_group.checkedAction(), window.skin_actions["dark"])
        self.assertIn("#1f2328", window.styleSheet())
        self.assertEqual(window.font().family(), "Segoe UI")
        self.assertEqual(self.settings.value(DISPLAY_SKIN_SETTING), "dark")
        self.assertEqual(self.manager.load_settings()["display"]["skin"], "dark")
        window.close()
        self.settings.setValue(DISPLAY_SKIN_SETTING, "classic")
        reopened = self.make_window(self.manager)
        self.assertEqual(reopened._ui_zoom.skin.key, "dark")
        self.assertIs(reopened.skin_group.checkedAction(), reopened.skin_actions["dark"])
        self.assertIn("#1f2328", reopened.styleSheet())

    def test_missing_or_unknown_saved_skin_uses_classic(self):
        for saved in (None, "sepia", 7):
            with self.subTest(saved=saved):
                self.settings.remove(DISPLAY_SKIN_SETTING)
                if saved is not None:
                    self.settings.setValue(DISPLAY_SKIN_SETTING, saved)
                window = self.make_window()
                self.assertEqual(window._ui_zoom.skin.key, "classic")
                self.assertIs(window.skin_group.checkedAction(), window.skin_actions["classic"])
                self.assertIn("#d4d0c8", window.styleSheet())
                window.close()
        self.settings.setValue(DISPLAY_SKIN_SETTING, "sepia")
        _validate_startup_settings(self.settings)
        self.manager.update_preferences({"display": {"skin": "sepia"}})
        window = self.make_window(self.manager)
        self.assertEqual(window._ui_zoom.skin.key, "classic")
        self.assertIs(window.skin_group.checkedAction(), window.skin_actions["classic"])

    def test_skin_switch_preserves_zoom_and_reopen_restores_both(self):
        window = self.make_window(self.manager)
        for _ in range(2):
            event = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, 120),
                                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                                Qt.ScrollPhase.NoScrollPhase, False)
            QApplication.sendEvent(window.tree.viewport(), event)
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.level, 125)
        window.skin_actions["light"].trigger()
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.level, 125)
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 125)
        self.assertIn("font-size: 11.25pt;", window.styleSheet())
        self.assertAlmostEqual(window.font().pointSizeF(), 11.25, delta=0.05)
        window.skin_actions["dark"].trigger()
        self.app.processEvents()
        self.assertEqual(window._ui_zoom.level, 125)
        self.assertIn("#1f2328", window.styleSheet())
        self.assertIn("font-size: 11.25pt;", window.styleSheet())
        window.close()
        reopened = self.make_window(self.manager)
        self.assertEqual(reopened._ui_zoom.level, 125)
        self.assertEqual(reopened._ui_zoom.skin.key, "dark")
        self.assertIs(reopened.skin_group.checkedAction(), reopened.skin_actions["dark"])
        self.assertIn("font-size: 11.25pt;", reopened.styleSheet())

    def test_dark_skin_styles_popup_lists_and_disabled_text(self):
        window = self.make_window(self.manager)
        window.skin_actions["dark"].trigger()
        self.app.processEvents()
        stylesheet = window.styleSheet()
        self.assertRegex(
            stylesheet,
            r"QComboBox QAbstractItemView\s*\{[^}]*color:\s*#e6edf3",
        )
        self.assertRegex(
            stylesheet,
            r"QMenu::item:disabled,\s*QMenu::item:disabled:selected\s*\{[^}]*color:\s*#8b949e",
        )
        self.assertRegex(
            stylesheet,
            r"QToolButton:disabled,\s*QPushButton:disabled\s*\{[^}]*color:\s*#8b949e",
        )

    def test_skin_rolls_back_when_settings_cannot_save(self):
        self.assertTrue(self.manager.update_preferences({"display": {"skin": "dark"}}))
        self.settings.setValue(DISPLAY_SKIN_SETTING, "dark")
        window = self.make_window(self.manager)
        self.assertEqual(window._ui_zoom.skin.key, "dark")
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError), \
             patch.object(QMessageBox, "warning") as warning:
            window.skin_actions["light"].trigger()
            self.app.processEvents()
        self.assertIs(window.skin_group.checkedAction(), window.skin_actions["dark"])
        self.assertFalse(window.skin_actions["light"].isChecked())
        self.assertEqual(window._ui_zoom.skin.key, "dark")
        self.assertIn("#1f2328", window.styleSheet())
        self.assertEqual(self.settings.value(DISPLAY_SKIN_SETTING), "dark")
        self.assertEqual(self.manager.load_settings()["display"]["skin"], "dark")
        warning.assert_called_once()

    def test_actual_ui_changes_survive_restart_and_update_both_stores(self):
        self.settings.setValue("display/panel_expanded", False)
        self.settings.setValue("display/ui_zoom", 110)
        self.settings.setValue("search/scope", "Current Application")
        window = self.make_window(self.manager)
        self.assertFalse(window.display_toggle.isChecked())
        self.assertEqual(window._ui_zoom.level, 110)
        self.assertEqual(window._saved_search_scope, "Current Application")
        window.display_toggle.click()
        window.dock_search_scope.setCurrentText("Current Sequence")
        event = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(window.tree.viewport(), event)
        window._navigator_column_order = ["title", "date", "sn", "region", "application_id"]
        window._navigator_hidden_columns = {"region"}
        window._navigator_column_widths["title"] = 333
        window._save_navigator_columns()
        window._save_window_state()
        window.close()
        data = self.manager.load_settings()
        self.assertTrue(data["display"]["panel_expanded"])
        self.assertEqual(data["view"]["ui_zoom"], 125)
        self.assertEqual(data["search"]["scope"], "Current Sequence")
        self.assertEqual(data["navigator"]["columns"]["widths"]["title"], 333)
        self.assertIn("geometry", data["window"])
        self.assertIn("document_viewer_state", data["window"])
        self.assertEqual(int(self.settings.value("display/ui_zoom")), 125)
        self.assertEqual(self.settings.value("search/scope"), "Current Sequence")
        self.settings.setValue("display/ui_zoom", 90)
        self.settings.setValue("display/panel_expanded", False)
        self.settings.setValue("search/scope", "Current Document")
        reopened = self.make_window(self.manager)
        self.assertEqual(reopened._ui_zoom.level, 125)
        self.assertTrue(reopened.display_toggle.isChecked())
        self.assertEqual(reopened._saved_search_scope, "Current Sequence")
        self.assertEqual(reopened._navigator_column_order[0], "title")
        self.assertIn("region", reopened._navigator_hidden_columns)
        self.assertEqual(reopened._navigator_column_widths["title"], 333)

    def test_ui_rolls_back_user_store_when_qsettings_cannot_save(self):
        self.assertTrue(self.manager.update_preferences({"display": {"panel_expanded": True}}))
        window = self.make_window(self.manager)
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError), \
             patch.object(QMessageBox, "warning"):
            window.display_toggle.click()
        self.assertTrue(window.display_toggle.isChecked())
        self.assertTrue(self.manager.load_settings()["display"]["panel_expanded"])

    def test_existing_navigator_and_window_layout_migrate_and_restore(self):
        old = self.make_window()
        old.document_viewer_dock.setFloating(True)
        self.app.processEvents()
        old.close()
        columns = {
            "order": ["title", "date", "sn", "region", "application_id"],
            "hidden": ["region"],
            "widths": {"title": 333, "date": 90, "sn": 100, "region": 80, "application_id": 120},
        }
        self.settings.setValue("navigator/columns", json.dumps(columns))
        migrated = self.make_window(self.manager)
        self.assertTrue(migrated.document_viewer_dock.isFloating())
        self.assertEqual(migrated._navigator_column_order, columns["order"])
        self.assertEqual(migrated._navigator_hidden_columns, {"region"})
        self.assertEqual(migrated._navigator_column_widths["title"], 333)
        stored = self.manager.load_settings()
        self.assertEqual(stored["navigator"]["columns"], columns)
        self.assertIn("geometry", stored["window"])
        self.assertIn("state", stored["window"])
        self.assertIn("document_viewer_state", stored["window"])
        migrated.close()
        self.settings.setValue("window/state", "invalid legacy state")
        self.settings.setValue("window/geometry", "invalid legacy geometry")
        _validate_startup_settings(self.settings, self.manager)
        restored = self.make_window(self.manager)
        self.assertTrue(restored.document_viewer_dock.isFloating())
        self.assertEqual(self.settings.value("window/state"), "invalid legacy state")

    def test_invalid_store_columns_fall_back_to_legacy_layout(self):
        columns = {
            "order": ["title", "date", "sn", "region", "application_id"],
            "hidden": ["region"],
            "widths": {"title": 333, "date": 90, "sn": 100, "region": 80, "application_id": 120},
        }
        self.settings.setValue("navigator/columns", json.dumps(columns))
        self.assertTrue(self.manager.update_preferences({"navigator": {"columns": {"invalid": True}}}))
        with self.assertLogs("user_preferences", level="WARNING"):
            window = self.make_window(self.manager)
        self.assertEqual(window._navigator_column_order, columns["order"])
        self.assertEqual(self.manager.load_settings()["navigator"]["columns"], {"invalid": True})

    def test_unrestorable_store_layout_uses_legacy_window_state(self):
        old = self.make_window()
        old.document_viewer_dock.setFloating(True)
        old.navigator_dock.setFloating(True)
        self.app.processEvents()
        old.close()
        self.assertTrue(self.manager.update_preferences({
            "window": {"state": base64.b64encode(b"invalid qt state").decode("ascii"),
                       "state_version": 5},
        }))
        restored = self.make_window(self.manager)
        self.assertTrue(restored.document_viewer_dock.isFloating())
        self.assertTrue(restored.navigator_dock.isFloating())

    def test_authoritative_unrestorable_layout_never_reads_legacy_window_values(self):
        self.settings.setValue("window/geometry", QByteArray(b"legacy geometry"))
        self.settings.setValue("window/state", QByteArray(b"legacy state"))
        self.settings.setValue("window/state_version", 5)
        self.settings.setValue("window/document_viewer_state", QByteArray(b"legacy viewer"))
        self.assertTrue(self.manager.update_preferences({
            "window": {
                "geometry": base64.b64encode(b"invalid geometry").decode("ascii"),
                "state": base64.b64encode(b"invalid state").decode("ascii"),
                "state_version": 5,
                "document_viewer_state": base64.b64encode(b"invalid viewer").decode("ascii"),
            },
        }))
        self.manager.restore_authority.enable_restore_authority(["settings"])
        window = self.make_window(self.manager)
        window._window_state_restored = False
        with patch.object(self.settings, "value", wraps=self.settings.value) as value, \
             patch.object(window, "restoreGeometry", return_value=False), \
             patch.object(window, "restoreState", return_value=False), \
             patch.object(window.viewer_dock_host, "restoreState", return_value=False):
            window._restore_window_state()
        queried = {call.args[0] for call in value.call_args_list if call.args}
        self.assertTrue(queried.isdisjoint({
            "window/geometry", "window/state", "window/state_version", "window/document_viewer_state",
        }))

    def test_corrupt_store_does_not_prevent_gui_or_legacy_writes(self):
        path = self.manager.get_user_data_path() / "settings.json"
        path.write_bytes(b"{broken")
        self.settings.setValue("display/panel_expanded", False)
        with self.assertLogs("user_data_manager", level="WARNING"):
            window = self.make_window(self.manager)
            self.assertFalse(window.display_toggle.isChecked())
            window.display_toggle.click()
            window.close()
        self.assertTrue(self.settings.value("display/panel_expanded", type=bool))
        self.assertEqual(path.read_bytes(), b"{broken")

    def test_temporary_window_ignores_persistent_store(self):
        self.assertTrue(self.manager.update_preferences({"view": {"ui_zoom": 150}}))
        self.settings.setProperty("urv_temporary_defaults", True)
        self.settings.setValue("display/ui_zoom", 100)
        original = (self.manager.get_user_data_path() / "settings.json").read_bytes()
        window = self.make_window(self.manager)
        self.assertEqual(window._ui_zoom.level, 100)
        event = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(window.tree.viewport(), event)
        self.assertEqual(window._ui_zoom.level, 110)
        window.close()
        self.assertEqual((self.manager.get_user_data_path() / "settings.json").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
