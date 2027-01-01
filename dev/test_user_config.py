import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings

from backup_snapshot import materialize_snapshot
from correspondence import RegulatoryMetadataStore
from display_preferences import DisplayPreferences
from dms_connection_management import DmsConnectionStore
from dms_sources import DmsSourceStore
from feature_flags import FeatureFlags, read_boolean_setting
from licensing import LicenseManager, LicenseTier
from non_ectd_folders import NonEctdFolders
from product_relevance import RelevanceSettings
from record_link_ui import _get_project_setting, _save_project_setting
from user_config import USER_DATA_MANAGER_PROPERTY, attach_user_data_manager, get_bridge
from user_data_manager import USER_SETTINGS_SECTION, UserDataManager
from user_preferences import PreferenceSettings
from workspace_applications import WorkspaceApplications, read_session, save_session


class UserConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch_path = patch("user_data_manager._default_user_data_path", return_value=self.root / "URV")
        patch_path.start()
        self.addCleanup(patch_path.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        attach_user_data_manager(self.settings, self.manager)

    def test_legacy_configuration_migrates_into_store_and_dual_writes(self):
        app = self.root / "application"
        app.mkdir()
        folder = self.root / "planning"
        folder.mkdir()
        app_hash = RegulatoryMetadataStore._identity(app)
        summary_hash = "a" * 64
        valid_session = {"paths": [str(app)], "expanded": [], "selected": "", "local_applications": []}
        valid_apps = [{"path": str(app), "name": "Application", "description": ""}]
        valid_folders = [{"path": str(folder), "enabled": True, "role": "non_ectd"}]
        legacy = {
            "workspace/applications": json.dumps(valid_apps),
            "workspace/session": json.dumps(valid_session),
            "library/root_folders": [str(app)],
            "license/tier": "free",
            "features/enable_leafy": True,
            "display/ectd": False,
            "record_links/project_folder": str(self.root / "links"),
            "dms_connections/profiles": "[]",
            f"non_ectd_folders/{app_hash}/folders": json.dumps(valid_folders),
            f"application_summary/{summary_hash}/product_relevance": json.dumps(
                {"aliases": ["alias"], "dismissed": ["finding"]}),
            f"dms_sources/{app_hash}/sources": "[]",
        }
        for key, value in legacy.items():
            self.settings.setValue(key, value)
        self.settings.sync()

        self.assertEqual(WorkspaceApplications(self.settings).get()[0].folder_path, app)
        self.assertEqual(read_session(self.settings)["paths"], [str(app)])
        self.assertEqual(get_bridge(self.settings).value("library/root_folders"), [str(app)])
        self.assertEqual(LicenseManager(self.settings).get_license_tier(), LicenseTier.FREE)
        self.assertTrue(FeatureFlags.from_settings(self.settings).enable_leafy)
        self.assertFalse(read_boolean_setting(self.settings, "display/ectd", True))
        self.assertEqual(_get_project_setting(self.settings), str(self.root / "links"))
        self.assertEqual(DmsConnectionStore(self.settings, set()).get(), [])
        self.assertEqual(DmsSourceStore(self.settings).get(app), [])
        self.assertEqual(NonEctdFolders(self.settings).get(app)[0].path, folder)
        self.assertEqual(RelevanceSettings(
            self.settings, "application_summary/" + summary_hash).load()["dismissed"], ["finding"])
        self.assertEqual(DmsConnectionStore(self.settings, set()).get(), [])

        stored = self.manager.load_settings()[USER_SETTINGS_SECTION]
        for key, value in legacy.items():
            with self.subTest(key=key):
                self.assertIn(key, stored)
                self.assertEqual(self.settings.value(key), value)

        # The store is primary even when QSettings holds a different value.
        self.settings.setValue("license/tier", "professional")
        self.settings.setValue("record_links/project_folder", str(self.root / "other"))
        self.assertEqual(LicenseManager(self.settings).get_license_tier(), LicenseTier.FREE)
        self.assertEqual(_get_project_setting(self.settings), str(self.root / "links"))

        # New writes go to both stores.
        new_session = {"paths": [str(app), str(folder)], "expanded": [str(app)], "selected": str(folder),
                       "local_applications": []}
        save_session(self.settings, new_session)
        LicenseManager(self.settings).set_license_tier(LicenseTier.PROFESSIONAL)
        _save_project_setting(self.settings, str(self.root / "links2"))
        DisplayPreferences(self.settings, FeatureFlags.from_settings(self.settings)).save("ectd", True)
        stored = self.manager.load_settings()[USER_SETTINGS_SECTION]
        self.assertEqual(json.loads(stored["workspace/session"]), new_session)
        self.assertEqual(stored["license/tier"], "professional")
        self.assertEqual(stored["record_links/project_folder"], str(self.root / "links2"))
        self.assertEqual(stored["display/ectd"], True)
        self.assertEqual(read_session(self.settings), new_session)
        self.assertEqual(self.settings.value("license/tier"), "professional")

    def test_store_round_trip_and_invalid_stored_value_handling(self):
        save_session(self.settings, {"paths": [str(self.root)], "expanded": [], "selected": "",
                                     "local_applications": []})
        reopened = UserDataManager()
        fresh = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        attach_user_data_manager(fresh, reopened)
        self.assertEqual(read_session(fresh)["paths"], [str(self.root)])

        settings_data = reopened.load_settings()
        settings_data[USER_SETTINGS_SECTION]["features/enable_leafy"] = "not-a-boolean"
        self.assertTrue(reopened.save_json("settings.json", settings_data))
        fresh.setValue("features/enable_leafy", False)
        self.assertFalse(FeatureFlags.from_settings(fresh).enable_leafy)
        reopened.restore_authority.enable_restore_authority(["settings"])
        with self.assertRaises(ValueError):
            FeatureFlags.from_settings(fresh)

    def test_authoritative_settings_do_not_use_legacy_fallback(self):
        self.settings.setValue("license/tier", "free")
        self.manager.restore_authority.enable_restore_authority(["settings"])
        self.assertEqual(LicenseManager(self.settings).get_license_tier(), LicenseTier.PROFESSIONAL)
        self.assertNotIn(USER_SETTINGS_SECTION, self.manager.load_settings())

    def test_temporary_settings_and_legacy_only_profiles_do_not_use_store(self):
        temporary = QSettings(str(self.root / "temp.ini"), QSettings.Format.IniFormat)
        temporary.setProperty("urv_temporary_defaults", True)
        temporary.setProperty(USER_DATA_MANAGER_PROPERTY, self.manager)
        self.assertIsNone(get_bridge(temporary))
        temporary.setValue("license/tier", "free")
        self.assertEqual(LicenseManager(temporary).get_license_tier(), LicenseTier.FREE)
        self.assertNotIn(USER_SETTINGS_SECTION, self.manager.load_settings())
        legacy = QSettings(str(self.root / "plain.ini"), QSettings.Format.IniFormat)
        legacy.setValue("license/tier", "free")
        self.assertEqual(LicenseManager(legacy).get_license_tier(), LicenseTier.FREE)
        self.assertNotIn(USER_SETTINGS_SECTION, self.manager.load_settings())

    def test_reset_clears_user_configuration_but_keeps_review_data(self):
        save_session(self.settings, {"paths": [str(self.root)], "expanded": [], "selected": "",
                                     "local_applications": []})
        self.manager.save_json("notes.json", {"products": {"p": "keep"}, "records": {}, "sequences": {}})
        self.assertTrue(PreferenceSettings(self.settings, self.manager).reset())
        data = self.manager.load_settings()
        self.assertNotIn(USER_SETTINGS_SECTION, data)
        self.assertEqual(self.manager.load_json("notes.json")["products"], {"p": "keep"})

    def test_backup_snapshot_includes_legacy_configuration_overlays(self):
        self.settings.setValue("license/tier", "free")
        self.settings.setValue("library/root_folders", [str(self.root)])
        self.settings.setValue("leafy/position", QPoint(1, 2))
        snapshot = materialize_snapshot(self.manager, self.settings)
        settings = json.loads(snapshot["settings.json"])
        self.assertEqual(settings[USER_SETTINGS_SECTION]["license/tier"], "free")
        self.assertEqual(settings[USER_SETTINGS_SECTION]["library/root_folders"], [str(self.root)])
        self.assertNotIn("leafy/position", settings[USER_SETTINGS_SECTION])
        self.assertNotIn(USER_SETTINGS_SECTION, self.manager.load_settings())


if __name__ == "__main__":
    unittest.main()
