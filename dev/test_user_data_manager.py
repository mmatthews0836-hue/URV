import json
import logging
import os
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

from privacy_logging import PrivacyFormatter
from user_data_manager import UserDataManager, _darwin_user_data_path, _default_user_data_path


class UserDataManagerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "URV"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.path)
        path_patch.start()
        self.addCleanup(path_patch.stop)

    def test_first_run_creates_store_and_restart_preserves_existing_files(self):
        with self.assertLogs("user_data_manager", level="INFO") as logs:
            manager = UserDataManager()
        self.assertEqual(manager.get_user_data_path(), self.path)
        manifest_path = self.path / "manifest.json"
        settings_path = self.path / "settings.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(datetime.fromisoformat(manifest["created_utc"]).utcoffset().total_seconds(), 0)
        self.assertEqual(str(UUID(manifest["store_id"])), manifest["store_id"])
        self.assertEqual(settings_path.read_text(encoding="utf-8"), "{}\n")
        formatted = [PrivacyFormatter().format(record) for record in logs.records]
        self.assertTrue(any("user data location:" in message for message in formatted))
        self.assertTrue(any("created user data store" in message for message in formatted))
        self.assertTrue(all(str(self.path) not in message for message in formatted))

        self.assertTrue(manager.set_setting("language", "Français"))
        original_manifest = manifest_path.read_bytes()
        original_settings = settings_path.read_bytes()
        with self.assertLogs("user_data_manager", level="INFO") as restart_logs:
            restarted = UserDataManager()
        self.assertEqual(manifest_path.read_bytes(), original_manifest)
        self.assertEqual(settings_path.read_bytes(), original_settings)
        self.assertEqual(restarted.get_setting("language"), "Français")
        self.assertFalse(any(record.user_store_event == "created" for record in restart_logs.records))

    def test_missing_and_corrupt_json_are_safe_and_preserved(self):
        manager = UserDataManager()
        settings_path = self.path / "settings.json"
        for damaged in (b"{broken", b"\xff", b"[]", b"null"):
            with self.subTest(damaged=damaged):
                settings_path.write_bytes(damaged)
                with self.assertLogs("user_data_manager", level="WARNING"):
                    self.assertEqual(manager.load_settings(), {})
                    self.assertEqual(manager.get_setting("missing", 42), 42)
                    self.assertFalse(manager.set_setting("key", "value"))
                self.assertEqual(settings_path.read_bytes(), damaged)
                UserDataManager()
                self.assertEqual(settings_path.read_bytes(), damaged)

        settings_path.unlink()
        with self.assertLogs("user_data_manager", level="WARNING"):
            self.assertIsNone(manager.load_json("settings.json"))
            self.assertEqual(manager.load_settings(), {})
            self.assertTrue(manager.set_setting("key", "value"))
        self.assertEqual(manager.load_settings(), {"key": "value"})
        (self.path / "manifest.json").write_text("{broken", encoding="utf-8")
        UserDataManager()
        self.assertEqual((self.path / "manifest.json").read_text(encoding="utf-8"), "{broken")

    def test_restart_recreates_only_missing_required_files(self):
        manager = UserDataManager()
        self.assertTrue(manager.save_settings({"kept": True}))
        manifest_path = self.path / "manifest.json"
        settings_path = self.path / "settings.json"
        original_settings = settings_path.read_bytes()
        manifest_path.unlink()
        UserDataManager()
        self.assertTrue(manifest_path.is_file())
        self.assertEqual(settings_path.read_bytes(), original_settings)
        original_manifest = manifest_path.read_bytes()
        settings_path.unlink()
        UserDataManager()
        self.assertEqual(settings_path.read_text(encoding="utf-8"), "{}\n")
        self.assertEqual(manifest_path.read_bytes(), original_manifest)

    def test_atomic_save_and_failed_replace_preserve_prior_data(self):
        manager = UserDataManager()
        self.assertTrue(manager.save_json("example.json", {"text": "é"}))
        path = self.path / "example.json"
        original = path.read_bytes()
        self.assertIn('  "text": "é"', original.decode("utf-8"))
        with patch("user_data_manager.os.replace", side_effect=PermissionError), \
             self.assertLogs("user_data_manager", level="WARNING"):
            self.assertFalse(manager.save_json("example.json", {"text": "new"}))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.path.glob(".urv-data-*.tmp")), [])
        with patch("user_data_manager.os.replace", wraps=os.replace) as replace:
            self.assertTrue(manager.save_json("example.json", {"text": "new"}))
        temporary, destination = replace.call_args.args
        self.assertEqual(Path(temporary).parent, self.path)
        self.assertEqual(destination, path)
        self.assertEqual(manager.load_json("example.json"), {"text": "new"})

    def test_simultaneous_creation_does_not_replace_existing_manifest(self):
        operation = "rename" if os.name == "nt" else "link"
        real_create = getattr(os, operation)
        existing = '{"schema_version": 1, "store_id": "already-created"}\n'

        def create_race(source, destination):
            if Path(destination).name == "manifest.json":
                Path(destination).write_text(existing, encoding="utf-8")
                raise FileExistsError()
            return real_create(source, destination)

        with patch("user_data_manager.os." + operation, side_effect=create_race):
            UserDataManager()
        self.assertEqual((self.path / "manifest.json").read_text(encoding="utf-8"), existing)
        self.assertEqual(json.loads((self.path / "settings.json").read_text(encoding="utf-8")), {})
        self.assertEqual(list(self.path.glob(".urv-data-*.tmp")), [])

    def test_invalid_filenames_and_failed_serialization_do_not_modify_store(self):
        manager = UserDataManager()
        for filename in ("../outside.json", "..\\outside.json", "C:outside.json", "notes.txt"):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                manager.save_json(filename, {})
        original = (self.path / "settings.json").read_bytes()
        with self.assertLogs("user_data_manager", level="WARNING"):
            self.assertFalse(manager.save_settings({"invalid": float("nan")}))
        self.assertEqual((self.path / "settings.json").read_bytes(), original)

    def test_unavailable_directory_is_reported_without_crashing(self):
        with patch("pathlib.Path.mkdir", side_effect=PermissionError), \
             self.assertLogs("user_data_manager", level="WARNING"):
            manager = UserDataManager()
            self.assertEqual(manager.load_settings(), {})
            self.assertFalse(manager.save_settings({"key": "value"}))

    @unittest.skipUnless(os.name == "nt", "Windows user data location")
    def test_default_path_uses_local_appdata(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": self.temporary.name}):
            self.assertEqual(_default_user_data_path(), self.path)

    def test_macos_store_preserves_legacy_and_rejects_conflicts(self):
        home = Path(self.temporary.name)
        old = home / ".local" / "share" / "URV"
        new = home / "Library" / "Application Support" / "URV"
        self.assertEqual(_darwin_user_data_path(home), new)
        old.mkdir(parents=True)
        marker = old / "manifest.json"
        marker.write_text("existing", encoding="utf-8")
        self.assertEqual(_darwin_user_data_path(home), old)
        (new / "Temporary").mkdir(parents=True)
        self.assertEqual(_darwin_user_data_path(home), old)
        (new / "manifest.json").write_text("different", encoding="utf-8")
        with self.assertRaisesRegex(OSError, "Both legacy and macOS"):
            _darwin_user_data_path(home)
        self.assertEqual(marker.read_text(encoding="utf-8"), "existing")

    def test_macos_unexpected_temporary_entry_does_not_hide_conflict(self):
        home = Path(self.temporary.name)
        (home / ".local" / "share" / "URV").mkdir(parents=True)
        current = home / "Library" / "Application Support" / "URV"
        current.mkdir(parents=True)
        (current / "Temporary").write_text("unexpected", encoding="utf-8")
        with self.assertRaisesRegex(OSError, "Both legacy and macOS"):
            _darwin_user_data_path(home)


class UserDataStartupTests(unittest.TestCase):
    def test_startup_initializes_store_and_keeps_existing_settings(self):
        import desktop_app

        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "URV"
            with (
                patch("user_data_manager._default_user_data_path", return_value=path),
                patch.object(desktop_app, "QApplication"),
                patch.object(desktop_app, "QIcon"),
                patch.object(desktop_app, "StartupSplash"),
                patch.object(desktop_app, "_validate_runtime_resources"),
                patch.object(desktop_app, "QSettings") as settings_class,
                patch.object(desktop_app, "_prepare_startup_settings") as prepare,
                patch.object(desktop_app, "_run_gui", return_value=0) as run_gui,
            ):
                settings = prepare.return_value
                self.assertEqual(desktop_app.main([]), 0)
                self.assertTrue((path / "manifest.json").is_file())
                self.assertTrue((path / "settings.json").is_file())
                settings_class.assert_called_once_with("eCTD Viewer", "eCTD Viewer")
                self.assertIs(run_gui.call_args.args[1], settings)
                self.assertIsInstance(run_gui.call_args.args[6], UserDataManager)

    def test_startup_blocks_if_store_location_is_unavailable(self):
        import desktop_app

        with (
            patch("user_data_manager._default_user_data_path", side_effect=OSError("unavailable")),
            patch.object(desktop_app, "QApplication"),
            patch.object(desktop_app, "QIcon"),
            patch.object(desktop_app, "StartupSplash"),
            patch.object(desktop_app, "_validate_runtime_resources"),
            patch.object(desktop_app, "QSettings"),
            patch.object(desktop_app.QMessageBox, "critical") as critical,
            patch.object(desktop_app, "_prepare_startup_settings") as prepare,
            patch.object(desktop_app, "_run_gui", return_value=0) as run_gui,
            self.assertLogs("desktop_app", level="WARNING") as logs,
        ):
            self.assertEqual(desktop_app.main([]), 1)
            prepare.assert_not_called()
            run_gui.assert_not_called()
            critical.assert_called_once()
            self.assertIn("user data folder unavailable", PrivacyFormatter().format(logs.records[0]))


if __name__ == "__main__":
    unittest.main()
