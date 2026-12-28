import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from identity_registry import IdentityRegistry, IdentityRegistryError
from user_data_manager import UserDataManager


class IdentityRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / "URV"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.registry = IdentityRegistry(self.manager)

    def test_create_lookup_and_reload_all_identity_types(self):
        self.assertEqual(self.manager.load_json("identity_registry.json"),
                         {"products": {}, "applications": {}, "records": {}})
        methods = (
            ("product", self.registry.get_or_create_product_id, self.registry.lookup_product_id),
            ("application", self.registry.get_or_create_application_id, self.registry.lookup_application_id),
            ("record", self.registry.get_or_create_record_id, self.registry.lookup_record_id),
        )
        ids = {}
        for kind, create, lookup in methods:
            self.assertIsNone(lookup("missing"))
            ids[kind] = create("source:" + kind)
            self.assertEqual(str(UUID(ids[kind])), ids[kind])
            self.assertEqual(create("source:" + kind), ids[kind])
            self.assertEqual(lookup("source:" + kind), ids[kind])
        self.assertEqual(len(set(ids.values())), 3)
        reopened = IdentityRegistry(UserDataManager())
        self.assertEqual(reopened.get_or_create_product_id("source:product"), ids["product"])
        self.assertEqual(reopened.get_or_create_application_id("source:application"), ids["application"])
        self.assertEqual(reopened.get_or_create_record_id("source:record"), ids["record"])
        diagnostics = self.manager.diagnostics()
        self.assertEqual((diagnostics["product_uuid_count"], diagnostics["application_uuid_count"],
                          diagnostics["record_uuid_count"]), (1, 1, 1))
        self.assertEqual(diagnostics["identity_status"], "ok")
        self.assertEqual(diagnostics["duplicate_identity_checks"],
                         {"duplicate_uuids": 0, "duplicate_source_keys": 0})

    def test_aliases_are_explicit_idempotent_and_cannot_steal_another_identity(self):
        first = self.registry.get_or_create_record_id("old-path")
        second = self.registry.get_or_create_record_id("other-path")
        self.registry.register_alias("records", first, "new-path")
        self.registry.register_alias("records", first, "new-path")
        self.assertEqual(self.registry.lookup_record_id("new-path"), first)
        self.assertEqual(IdentityRegistry(UserDataManager()).get_or_create_record_id("new-path"), first)
        with self.assertRaises(IdentityRegistryError):
            self.registry.register_alias("records", first, "other-path")
        self.assertEqual(self.registry.lookup_record_id("other-path"), second)
        with self.assertRaises(ValueError):
            self.registry.register_alias("records", str(uuid4()), "unknown")

    def test_corruption_and_duplicates_are_preserved_and_reported(self):
        identifier = self.registry.get_or_create_product_id("product")
        path = self.path / "identity_registry.json"
        before = path.read_bytes()
        path.write_bytes(b"{broken")
        with self.assertRaises(IdentityRegistryError):
            self.registry.get_or_create_product_id("product")
        self.assertEqual(path.read_bytes(), b"{broken")
        self.assertEqual(self.manager.diagnostics()["identity_status"], "invalid")
        path.write_bytes(before)
        data = self.manager.load_json("identity_registry.json")
        data["applications"]["duplicate"] = {
            "uuid": identifier, "created_utc": datetime.now(timezone.utc).isoformat(),
            "source_keys": ["application"],
        }
        self.assertTrue(self.manager.save_json("identity_registry.json", data))
        duplicate = path.read_bytes()
        diagnostics = self.manager.diagnostics()
        self.assertEqual(diagnostics["identity_status"], "duplicate")
        self.assertEqual(diagnostics["duplicate_identity_checks"]["duplicate_uuids"], 1)
        with self.assertRaises(IdentityRegistryError):
            self.registry.get_or_create_record_id("new")
        self.assertEqual(path.read_bytes(), duplicate)

    def test_duplicate_aliases_are_reported_and_not_overwritten(self):
        self.registry.get_or_create_product_id("shared")
        data = self.manager.load_json("identity_registry.json")
        data["products"]["other"] = {
            "uuid": str(uuid4()), "created_utc": datetime.now(timezone.utc).isoformat(),
            "source_keys": ["shared"],
        }
        self.manager.save_json("identity_registry.json", data)
        before = (self.path / "identity_registry.json").read_bytes()
        diagnostics = self.manager.diagnostics()
        self.assertEqual(diagnostics["identity_status"], "duplicate")
        self.assertEqual(diagnostics["duplicate_identity_checks"]["duplicate_source_keys"], 1)
        with self.assertRaises(IdentityRegistryError):
            self.registry.lookup_product_id("shared")
        self.assertEqual((self.path / "identity_registry.json").read_bytes(), before)

    def test_duplicate_json_members_are_not_silently_discarded(self):
        path = self.path / "identity_registry.json"
        damaged = b'{"products": {}, "products": {}, "applications": {}, "records": {}}'
        path.write_bytes(damaged)
        self.assertEqual(self.manager.diagnostics()["identity_status"], "invalid")
        with self.assertRaises(IdentityRegistryError):
            self.registry.get_or_create_product_id("product")
        self.assertEqual(path.read_bytes(), damaged)

    def test_failed_write_does_not_assign_a_transient_uuid(self):
        before = (self.path / "identity_registry.json").read_bytes()
        with patch.object(self.manager, "save_json", return_value=False):
            with self.assertRaises(IdentityRegistryError):
                self.registry.get_or_create_product_id("product")
        self.assertEqual((self.path / "identity_registry.json").read_bytes(), before)
        self.assertIsNone(self.registry.lookup_product_id("product"))

    def test_uuid_generation_retries_existing_uuid(self):
        first = self.registry.get_or_create_product_id("product")
        fresh = uuid4()
        with patch("identity_registry.uuid4", side_effect=[UUID(first), fresh]):
            second = self.registry.get_or_create_application_id("application")
        self.assertEqual(second, str(fresh))
        self.assertNotEqual(first, second)

    def test_concurrent_creation_does_not_duplicate_or_lose_entries(self):
        def create(index):
            registry = IdentityRegistry(self.manager)
            shared = registry.get_or_create_record_id("shared")
            return shared, registry.get_or_create_record_id("record:" + str(index))

        with ThreadPoolExecutor(max_workers=6) as pool:
            values = list(pool.map(create, range(12)))
        self.assertEqual(len({shared for shared, _ in values}), 1)
        self.assertEqual(len({unique for _, unique in values}), 12)
        self.assertEqual(self.manager.diagnostics()["record_uuid_count"], 13)

    def test_concurrent_processes_assign_one_uuid(self):
        script = (
            "import sys; from pathlib import Path; import user_data_manager as m; "
            "from identity_registry import IdentityRegistry; "
            "m._default_user_data_path = lambda: Path(sys.argv[1]); "
            "print(IdentityRegistry(m.UserDataManager()).get_or_create_record_id('shared'))"
        )
        processes = [subprocess.Popen([sys.executable, "-c", script, str(self.path)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                     for _ in range(3)]
        results = [process.communicate(timeout=30) for process in processes]
        for process, (_, stderr) in zip(processes, results):
            self.assertEqual(process.returncode, 0, stderr)
        self.assertEqual(len({stdout.strip() for stdout, _ in results}), 1)
        self.assertEqual(self.manager.diagnostics()["record_uuid_count"], 1)

    def test_unsupported_manifest_and_bad_keys_are_rejected(self):
        manifest = self.manager.load_json("manifest.json")
        manifest["schema_version"] = 2
        self.manager.save_json("manifest.json", manifest)
        with self.assertRaises(IdentityRegistryError):
            IdentityRegistry(self.manager)
        with self.assertRaises(ValueError):
            self.registry.get_or_create_product_id("")

    def test_window_discovery_persists_ids_without_changing_review_data_or_sources(self):
        from desktop_app import (
            ApplicationLibraryPanel, EctdWindow, _identity_path_key, _identity_record_path_key,
        )
        from submission_model import load_submission
        from test_document_lifecycle import leaf, write_sequence

        app = QApplication.instance() or QApplication([])
        application = self.root / "source"
        write_sequence(application, "0000", leaf("doc", "new", "document.txt"))
        document = application / "0000" / "document.txt"
        document.write_bytes(b"source content")
        source_before = {path: path.read_bytes() for path in application.rglob("*") if path.is_file()}
        review_before = {name: (self.path / name).read_bytes() for name in ("notes.json", "records.json")}
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        model = load_submission(application)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings, user_data_manager=self.manager)
            try:
                window._load_library_application(model)
                product_id = self.registry.lookup_product_id(_identity_path_key(application))
                application_id = self.registry.lookup_application_id(_identity_path_key(application))
                record_id = self.registry.lookup_record_id(_identity_record_path_key(application, document))
                self.assertIsNotNone(product_id)
                self.assertIsNotNone(application_id)
                self.assertIsNotNone(record_id)
                state = window._loaded_applications[window._application_key(model)]
                rescanned = load_submission(application)
                window._refresh_lifecycle_tree(rescanned, state.tree_item)
                self.assertEqual(self.registry.lookup_product_id(_identity_path_key(application)), product_id)
                self.assertEqual(self.registry.lookup_application_id(_identity_path_key(application)), application_id)
                self.assertEqual(self.registry.lookup_record_id(_identity_record_path_key(application, document)),
                                 record_id)
                self.assertEqual({name: (self.path / name).read_bytes() for name in review_before}, review_before)
                self.assertEqual({path: path.read_bytes() for path in source_before}, source_before)
            finally:
                window.close()
                window.deleteLater()
                QTest.qWait(20)
                self.assertIsNotNone(app)

    def test_library_scan_registers_and_reuses_discovered_identities(self):
        from desktop_app import ApplicationLibraryPanel, _identity_path_key, _identity_record_path_key
        from test_document_lifecycle import leaf, write_sequence

        app = QApplication.instance() or QApplication([])
        application = self.root / "library" / "app"
        write_sequence(application, "0000", leaf("doc", "new", "document.txt"))
        document = application / "0000" / "document.txt"
        document.write_bytes(b"source")
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[application.parent]):
            panel = ApplicationLibraryPanel(settings, identity_registry=self.registry)
            try:
                product = self.registry.lookup_product_id(_identity_path_key(application))
                application_id = self.registry.lookup_application_id(_identity_path_key(application))
                record = self.registry.lookup_record_id(_identity_record_path_key(application, document))
                self.assertIsNotNone(product)
                self.assertIsNotNone(application_id)
                self.assertIsNotNone(record)
                panel.scan()
                reopened = IdentityRegistry(UserDataManager())
                self.assertEqual(reopened.lookup_product_id(_identity_path_key(application)), product)
                self.assertEqual(reopened.lookup_application_id(_identity_path_key(application)), application_id)
                self.assertEqual(reopened.lookup_record_id(_identity_record_path_key(application, document)), record)
            finally:
                panel.close()
                panel.deleteLater()
                QTest.qWait(20)
                self.assertIsNotNone(app)

    def test_corrupt_registry_does_not_prevent_window_loading(self):
        from desktop_app import ApplicationLibraryPanel, EctdWindow
        from submission_model import load_submission
        from test_document_lifecycle import leaf, write_sequence

        app = QApplication.instance() or QApplication([])
        application = self.root / "source"
        write_sequence(application, "0000", leaf("doc", "new", "document.txt"))
        (application / "0000" / "document.txt").write_bytes(b"source")
        path = self.path / "identity_registry.json"
        path.write_bytes(b"{broken")
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch("desktop_app.QMessageBox.warning") as warning, \
             self.assertLogs("identity_keys", level="ERROR"):
            window = EctdWindow(settings=settings, user_data_manager=self.manager)
            try:
                window._load_library_application(load_submission(application))
                self.assertIsNotNone(window.application)
                self.assertGreaterEqual(warning.call_count, 1)
                self.assertEqual(path.read_bytes(), b"{broken")
            finally:
                window.close()
                window.deleteLater()
                QTest.qWait(20)
                self.assertIsNotNone(app)

    def test_qsettings_changes_do_not_change_registered_ids(self):
        from user_review_data import ReviewDataBridge

        identifier = self.registry.get_or_create_product_id("existing")
        settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        settings.setValue("correspondence/products/" + "a" * 64 + "/user_notes", "legacy")
        ReviewDataBridge(settings, self.manager)
        settings.clear()
        settings.sync()
        reopened = IdentityRegistry(UserDataManager())
        self.assertEqual(reopened.get_or_create_product_id("existing"), identifier)
