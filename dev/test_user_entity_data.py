import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from correspondence import CorrespondenceError, RegulatoryMetadataStore
from desktop_app import ApplicationLibraryPanel, EctdWindow
from identity_registry import IdentityRegistry
from product_identity import ProductIdentityStore, application_display_id
from product_relevance import RelevanceSettings
from snapshot_startup import _settings_fingerprint
from submission_model import SubmissionApplicationMetadata, SubmissionMetadata, SubmissionModel
from user_data_manager import UserDataManager
from user_entity_data import EntityDataBridge
from user_review_data import ReviewDataBridge
from workspace_applications import WorkspaceApplications


class UserEntityDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data_path = self.root / "user-data"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.data_path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        self.settings.setFallbacksEnabled(False)
        self.registry = IdentityRegistry(self.manager)
        self.bridge = EntityDataBridge(self.registry)
        self.source = self.root / "source"
        self.source.mkdir()
        self.document = self.source / "document.txt"
        self.document.write_bytes(b"unchanged source")

    def test_registered_product_and_aliases_migrate_and_survive_restart(self):
        legacy = WorkspaceApplications(self.settings)
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            product = legacy.add_product("Drug", "P-42", "Device")
        identity = ProductIdentityStore(self.settings)
        identity.rename(product, "Custom name")
        prefix = identity.prefix(product)
        self.settings.setValue(prefix + "/overrides/product_id", "Custom ID")
        relevance = RelevanceSettings(self.settings, prefix)
        relevance.save({"aliases": ["é", "other"], "dismissed": ["keep"]})
        legacy_notes = RegulatoryMetadataStore(self.settings)
        legacy_notes.save_product_notes(product.folder_path, "Line one\n研究")
        review = ReviewDataBridge(self.settings, self.manager)
        store = RegulatoryMetadataStore(self.settings, review, self.bridge)
        item = WorkspaceApplications(self.settings, self.bridge).get()[0]
        identity = ProductIdentityStore(self.settings, self.bridge)
        identity.initialize(item)
        self.assertEqual(identity.display_name(item), "Custom name")
        self.assertEqual(item.product_id, "Custom ID")
        self.assertEqual(item.product_type, "Device")
        self.assertEqual(store.get_product_notes(item.folder_path), "Line one\n研究")
        relevance = RelevanceSettings(self.settings, prefix, self.bridge, item.folder_path)
        self.assertEqual(relevance.load(), {"aliases": ["é", "other"], "dismissed": ["keep"]})
        source_key = "path-sha256:" + RegulatoryMetadataStore._identity(item.folder_path)
        identifier = self.registry.lookup_product_id(source_key)
        entry = self.manager.load_json("products.json")["products"][identifier]
        self.assertEqual(entry, {"product_id": "Custom ID", "product_name": "Drug", "type": "Device",
                                 "name": "Custom name", "notes": "Line one\n研究",
                                 "aliases": ["é", "other"]})
        identity.rename(item, "Renamed")
        store.save_product_notes(item.folder_path, "Changed\nΩ")
        relevance.save({"aliases": ["new"], "dismissed": ["keep"]})
        self.assertEqual(self.settings.value(prefix + "/display_name"), "Renamed")
        self.assertEqual(json.loads(str(self.settings.value(prefix + "/product_relevance")))["dismissed"], ["keep"])
        reopened = EntityDataBridge(IdentityRegistry(UserDataManager()))
        self.settings.setValue(prefix + "/display_name", "stale")
        self.assertEqual(ProductIdentityStore(self.settings, reopened).display_name(item), "Renamed")
        self.assertEqual(RegulatoryMetadataStore(self.settings, review, reopened).get_product_notes(item.folder_path),
                         "Changed\nΩ")
        self.assertEqual(self.registry.lookup_product_id(source_key), identifier)
        self.assertEqual(self.manager.diagnostics()["migrated_products"], 1)
        self.assertEqual(self.document.read_bytes(), b"unchanged source")

    def test_application_summary_migrates_overrides_and_dual_writes_without_touching_source(self):
        model = SubmissionModel(self.source, "source", "", [], metadata=SubmissionMetadata(
            applications=[SubmissionApplicationMetadata(application_type="bla", application_number="125678")]))
        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source) + "/overrides/"
        for key, value in {"application_id": "NDA 123456", "sponsor": "Sponsor",
                           "country": "France", "indication": "Indication",
                           "current_status": "Review"}.items():
            self.settings.setValue(prefix + key, value)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            self.addCleanup(window.close)
            values = window._summary_values(model)
            self.assertEqual(values["application_id"], "NDA 123456")
            self.assertEqual(values["sponsor"], "Sponsor")
            self.assertEqual(values["country"], "France")
            self.assertEqual(values["indication"], "Indication")
            self.assertEqual(values["current_status"], "Review")
            key = "path-sha256:" + RegulatoryMetadataStore._identity(self.source)
            identifier = self.registry.lookup_application_id(key)
            self.assertEqual(self.manager.load_json("applications.json")["applications"][identifier],
                             {"display_application_id": "NDA 123456", "sponsor": "Sponsor",
                              "country": "France", "indication": "Indication", "status": "Review"})
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "User Ω", "country": ""}))
            self.assertEqual(self.settings.value(prefix + "sponsor"), "User Ω")
            self.settings.setValue(prefix + "sponsor", "stale")
            self.assertEqual(window._summary_values(model)["sponsor"], "User Ω")
            self.assertEqual(window._summary_values(model)["country"], "")
            self.assertEqual(self.settings.value(prefix + "country"), "")
            self.assertEqual(application_display_id(model), "BLA 125678")
            self.assertEqual(self.document.read_bytes(), b"unchanged source")
            window.close()
        self.assertEqual(IdentityRegistry(UserDataManager()).lookup_application_id(key), identifier)
        self.assertEqual(self.manager.diagnostics()["migrated_applications"], 1)

    def test_application_corruption_falls_back_and_preserves_bytes(self):
        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source) + "/overrides/"
        self.settings.setValue(prefix + "sponsor", "Legacy sponsor")
        filename = self.data_path / "applications.json"
        filename.write_bytes(b"{broken")
        model = SubmissionModel(self.source, "source", "", [])
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            self.addCleanup(window.close)
            self.assertEqual(window._summary_values(model)["sponsor"], "Legacy sponsor")
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "Updated"}))
            self.assertEqual(self.settings.value(prefix + "sponsor"), "Updated")
            self.assertEqual(filename.read_bytes(), b"{broken")
            self.assertEqual(self.manager.diagnostics()["applications_status"], "invalid")
            window.close()

    def test_registration_display_name_falls_back_then_uses_uuid_store(self):
        WorkspaceApplications(self.settings).add("Original", "", self.source)
        applications = WorkspaceApplications(self.settings, self.bridge)
        self.assertEqual(applications.get()[0].display_name, "Original")
        with self.bridge.write("applications", self.source, {"display_name": "Custom"}):
            pass
        self.assertEqual(applications.get()[0].display_name, "Custom")
        self.assertEqual(WorkspaceApplications(self.settings).get()[0].display_name, "Original")

    def test_scanned_cached_product_id_is_not_promoted_to_user_override(self):
        model = SubmissionModel(self.source, "source", "", [])
        store = ProductIdentityStore(self.settings, self.bridge)
        self.settings.setValue(store.prefix(model) + "/product_id", "Derived")
        store.initialize(model)
        self.assertEqual(model.product_id, "Derived")
        key = "path-sha256:" + RegulatoryMetadataStore._identity(self.source)
        identifier = self.registry.lookup_product_id(key)
        self.assertNotIn(identifier, self.manager.load_json("products.json")["products"])

    def test_snapshot_fingerprint_changes_with_entity_overlays(self):
        before = _settings_fingerprint(self.settings, self.manager)
        with self.bridge.write("products", self.source, {"name": "Changed"}):
            pass
        after_product = _settings_fingerprint(self.settings, self.manager)
        self.assertNotEqual(before, after_product)
        with self.bridge.write("applications", self.source, {"sponsor": "Changed"}):
            pass
        self.assertNotEqual(after_product, _settings_fingerprint(self.settings, self.manager))

    def test_application_override_survives_library_rescan_and_restart(self):
        WorkspaceApplications(self.settings).add("Original", "", self.source)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            self.addCleanup(window.close)
            model = window.library_panel.workspace_applications.get()[0]
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "Custom sponsor"}))
            window.library_panel.scan()
            rescanned = window.library_panel.workspace_applications.get()[0]
            self.assertEqual(window._summary_values(rescanned)["sponsor"], "Custom sponsor")
            window.close()
            reopened = EctdWindow(settings=self.settings, user_data_manager=UserDataManager())
            self.addCleanup(reopened.close)
            restored = reopened.library_panel.workspace_applications.get()[0]
            self.assertEqual(reopened._summary_values(restored)["sponsor"], "Custom sponsor")
            reopened.close()
        self.assertEqual(self.document.read_bytes(), b"unchanged source")

    def test_corruption_fallback_and_note_rollback(self):
        store = RegulatoryMetadataStore(self.settings, ReviewDataBridge(self.settings, self.manager), self.bridge)
        store.save_product_notes(self.source, "Old")
        before = (self.data_path / "products.json").read_bytes()
        with patch.object(store, "_save_notes", side_effect=CorrespondenceError("failed")):
            with self.assertRaises(CorrespondenceError):
                store.save_product_notes(self.source, "New")
        self.assertEqual((self.data_path / "products.json").read_bytes(), before)
        store.save_product_notes(self.source, "")
        self.settings.setValue("correspondence/products/" + RegulatoryMetadataStore._identity(self.source)
                               + "/user_notes", "stale")
        self.assertEqual(store.get_product_notes(self.source), "")
        (self.data_path / "products.json").write_bytes(b"{broken")
        self.assertEqual(store.get_product_notes(self.source), "")
        self.assertEqual((self.data_path / "products.json").read_bytes(), b"{broken")
        self.assertEqual(self.manager.diagnostics()["products_status"], "invalid")

    def test_product_only_application_overrides_and_record_notes_stay_legacy(self):
        model = SubmissionModel(self.source, "Product", "", [], workspace_product=True,
                                product_name="Product", product_id="Product")
        root_notes = RegulatoryMetadataStore(self.settings, ReviewDataBridge(self.settings, self.manager), self.bridge)
        root_notes.save_user_notes(self.source, self.source, "Record note")
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            self.addCleanup(window.close)
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "Legacy sponsor"}))
            self.assertEqual(window._summary_values(model)["sponsor"], "Legacy sponsor")
            self.assertEqual(self.manager.load_json("applications.json")["applications"], {})
            self.assertEqual(root_notes.get_user_notes(self.source, self.source), "Record note")
            window.close()

    def test_product_only_overrides_are_restored_and_remain_dual_written(self):
        from backup_snapshot import materialize_snapshot

        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source) + "/overrides/"
        self.settings.setValue(prefix + "sponsor", "Original sponsor")
        self.settings.sync()
        snapshot = materialize_snapshot(self.manager, self.settings)
        for name, content in snapshot.items():
            (self.data_path / name).write_bytes(content)
        restored = UserDataManager()
        restored.restore_authority.enable_restore_authority(["applications"])
        self.settings.setValue(prefix + "sponsor", "Stale sponsor")
        model = SubmissionModel(self.source, "Product", "", [], workspace_product=True,
                                product_name="Product", product_id="Product")
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=restored)
            self.addCleanup(window.close)
            self.assertEqual(window._summary_overrides(model)["sponsor"], "Original sponsor")
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "Updated"}))
            self.assertEqual(self.settings.value(prefix + "sponsor"), "Updated")
            self.settings.setValue(prefix + "sponsor", "Stale again")
            self.assertEqual(window._summary_overrides(model)["sponsor"], "Updated")
            window.close()

    def test_old_application_authority_preserves_product_only_legacy_behavior(self):
        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source) + "/overrides/"
        self.settings.setValue(prefix + "sponsor", "Legacy sponsor")
        self.manager.restore_authority.enable_restore_authority(["applications"])
        model = SubmissionModel(self.source, "Product", "", [], workspace_product=True,
                                product_name="Product", product_id="Product")
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            self.addCleanup(window.close)
            self.assertEqual(window._summary_overrides(model)["sponsor"], "Legacy sponsor")
            self.assertTrue(window._save_summary_changes(model, {"sponsor": "Updated"}))
            self.assertEqual(self.settings.value(prefix + "sponsor"), "Updated")
            self.assertEqual(self.manager.load_json("applications.json")["applications"], {})
            window.close()
