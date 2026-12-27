import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QSettings
from PySide6.QtWidgets import QApplication

from correspondence import RegulatoryMetadataStore
from desktop_app import EctdWindow
from hidden_records import HiddenRecordStore, new_hidden_record
from identity_registry import IdentityRegistry
from product_identity import ProductIdentityStore
from product_relevance import RelevanceSettings
from snapshot_startup import _settings_fingerprint
from submission_model import SubmissionModel
from user_data_manager import UserDataManager
from user_entity_data import EntityDataBridge
from user_preferences import PreferenceSettings
from user_review_data import ReviewDataBridge
from workspace_applications import REGISTRY_KEY, WorkspaceApplications


class RestoreAuthorityTests(unittest.TestCase):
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
        self.settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.settings.setValue("license/tier", "professional")
        self.source = self.root / "source"
        self.source.mkdir()
        self.document = self.source / "document.txt"
        self.document.write_bytes(b"source remains unchanged")
        self.legacy = RegulatoryMetadataStore(self.settings)
        self.registry = IdentityRegistry(self.manager)
        self.entity = EntityDataBridge(self.registry)

    def enable(self, *categories):
        self.manager.restore_authority.enable_restore_authority(categories)

    def test_policy_persists_and_reports_diagnostics(self):
        policy = self.manager.restore_authority
        self.assertFalse(policy.is_restore_authoritative())
        self.assertEqual(policy.get_restore_state(), {
            "restore_authority": False, "restored_categories": [],
            "restore_timestamp": None, "restore_version": None,
        })
        self.enable("notes", "applications")
        reopened = UserDataManager()
        self.assertTrue(reopened.restore_authority.is_category_authoritative("notes"))
        self.assertFalse(reopened.restore_authority.is_category_authoritative("records"))
        diagnostics = reopened.diagnostics()
        self.assertEqual(diagnostics["restore_state_status"], "ok")
        self.assertEqual(diagnostics["restored_categories"], ["notes", "applications"])
        self.assertIsNotNone(diagnostics["restore_timestamp"])
        self.assertEqual(diagnostics["restore_version"], 1)
        self.assertIn("categories: notes, applications", reopened.restore_authority.diagnostic_summary())
        reopened.restore_authority.disable_restore_authority()
        self.assertFalse(policy.is_restore_authoritative())
        with self.assertRaises(ValueError):
            policy.enable_restore_authority(["notes", "unknown"])

    def test_preferences_suppress_fallback_and_still_dual_write(self):
        self.settings.setValue("search/scope", "Current Sequence")
        self.settings.setValue("window/state", QByteArray(b"legacy"))
        self.settings.setValue("window/state_version", 5)
        self.enable("settings")
        preferences = PreferenceSettings(self.settings, self.manager)
        self.assertEqual(preferences.value("search/scope", "Current Document"), "Current Document")
        self.assertEqual(preferences.window_state(), (None, 0, "store"))
        self.assertEqual(self.manager.diagnostics()["migrated_settings"], 0)
        self.assertTrue(preferences.set_values({"search/scope": "Current Application"}))
        self.assertEqual(self.settings.value("search/scope"), "Current Application")
        self.assertEqual(self.manager.load_settings()["search"]["scope"], "Current Application")
        self.settings.setValue("search/scope", "Current Sequence")
        self.assertEqual(PreferenceSettings(self.settings, UserDataManager()).value("search/scope"),
                         "Current Application")

    def test_notes_and_records_are_independent_and_suppress_eager_migration(self):
        self.legacy.save_user_notes(self.source, self.document, "legacy note")
        self.legacy.save_user_notes(self.source, self.document, "legacy sequence", "0001")
        self.legacy.save_status(self.source, "Review", self.document)
        self.legacy.save_status(self.source, "Planned", sequence_number="0001")
        hidden = new_hidden_record(self.source, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        self.enable("notes")
        bridge = ReviewDataBridge(self.settings, self.manager)
        store = RegulatoryMetadataStore(self.settings, bridge)
        self.assertEqual(store.get_user_notes(self.source, self.document), "")
        self.assertEqual(store.get_user_notes(self.source, self.document, "0001"), "")
        self.assertEqual(store.get_user_notes_snapshot(self.source), ({}, {}))
        self.assertEqual(store.get_status(self.source, self.document), "Review")
        self.assertEqual(HiddenRecordStore(self.settings, bridge).records, [hidden])
        self.assertEqual(self.manager.load_json("notes.json")["records"], {})
        self.assertEqual(self.manager.diagnostics()["migrated_notes"], 0)
        store.save_user_notes(self.source, self.document, "new\n日本")
        self.assertEqual(self.legacy.get_user_notes(self.source, self.document), "new\n日本")
        self.assertEqual(RegulatoryMetadataStore(self.settings, ReviewDataBridge(self.settings, UserDataManager()))
                         .get_user_notes(self.source, self.document), "new\n日本")
        self.assertEqual(self.document.read_bytes(), b"source remains unchanged")

    def test_records_authority_hides_legacy_status_and_hidden_records(self):
        self.legacy.save_user_notes(self.source, self.document, "legacy")
        self.legacy.save_status(self.source, "Review", self.document)
        self.legacy.save_status(self.source, "Planned", sequence_number="0001")
        hidden = new_hidden_record(self.source, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        self.enable("records")
        bridge = ReviewDataBridge(self.settings, self.manager)
        store = RegulatoryMetadataStore(self.settings, bridge)
        self.assertEqual(store.get_user_notes(self.source, self.document), "legacy")
        self.assertEqual(store.get_status(self.source, self.document), "Completed")
        self.assertEqual(store.get_status(self.source, sequence_number="0001"), "Completed")
        self.assertEqual(HiddenRecordStore(self.settings, bridge).records, [])
        self.assertEqual(self.manager.diagnostics()["migrated_records"], 0)
        self.assertEqual(self.manager.diagnostics()["migrated_hidden_records"], 0)
        store.save_status(self.source, "New", self.document)
        self.assertEqual(self.legacy.get_status(self.source, self.document), "New")
        self.assertEqual(store.get_status(self.source, self.document), "New")
        HiddenRecordStore(self.settings, bridge).hide(hidden)
        self.assertEqual(HiddenRecordStore(self.settings).records, [hidden])
        self.assertEqual(HiddenRecordStore(self.settings, bridge).records, [hidden])

    def test_product_notes_and_aliases_do_not_resurrect_legacy_data(self):
        self.legacy.save_product_notes(self.source, "legacy note")
        model = SubmissionModel(self.source, "Source", "", [])
        identity = ProductIdentityStore(self.settings)
        identity.rename(model, "legacy name")
        relevance = RelevanceSettings(self.settings, identity.prefix(model))
        relevance.save({"aliases": ["legacy alias"], "dismissed": ["keep"]})
        self.enable("products")
        review = ReviewDataBridge(self.settings, self.manager)
        store = RegulatoryMetadataStore(self.settings, review, self.entity)
        self.assertEqual(store.get_product_notes(self.source), "")
        self.assertEqual(self.manager.load_json("notes.json")["products"], {})
        self.assertEqual(ProductIdentityStore(self.settings, self.entity).display_name(model), "Source")
        self.assertEqual(RelevanceSettings(self.settings, identity.prefix(model), self.entity, self.source).load(),
                         {"aliases": [], "dismissed": ["keep"]})
        notes = self.manager.load_json("notes.json")
        notes["products"][RegulatoryMetadataStore._identity(self.source)] = "restored note"
        self.assertTrue(self.manager.save_json("notes.json", notes))
        self.assertEqual(store.get_product_notes(self.source), "restored note")
        store.save_product_notes(self.source, "new note")
        self.assertEqual(self.legacy.get_product_notes(self.source), "new note")
        self.assertEqual(store.get_product_notes(self.source), "new note")

    def test_entity_authority_suppresses_summary_overrides_and_uses_store(self):
        model = SubmissionModel(self.source, "Source", "", [])
        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source)
        self.settings.setValue(prefix + "/overrides/product_id", "legacy product")
        self.settings.setValue(prefix + "/overrides/sponsor", "legacy sponsor")
        self.settings.setValue(prefix + "/overrides/country", "legacy country")
        self.enable("products", "applications")
        window = SimpleNamespace(settings=self.settings, entity_data=self.entity,
                                 _summary_key=lambda application: prefix)
        self.assertEqual(EctdWindow._summary_overrides(window, model), {})
        self.assertEqual(self.manager.load_json("products.json")["products"], {})
        self.assertEqual(self.manager.load_json("applications.json")["applications"], {})
        with self.entity.write("applications", self.source, {"sponsor": "restored"}):
            pass
        self.assertEqual(EctdWindow._summary_overrides(window, model), {"sponsor": "restored"})
        ProductIdentityStore(self.settings, self.entity).initialize(model)
        self.assertNotEqual(model.product_id, "legacy product")

    def test_product_and_application_authority_are_independent(self):
        model = SubmissionModel(self.source, "Source", "", [])
        prefix = "application_summary/" + RegulatoryMetadataStore._identity(self.source)
        self.settings.setValue(prefix + "/overrides/product_name", "legacy product")
        self.settings.setValue(prefix + "/overrides/sponsor", "legacy sponsor")
        self.enable("products")
        window = SimpleNamespace(settings=self.settings, entity_data=self.entity,
                                 _summary_key=lambda application: prefix)
        self.assertEqual(EctdWindow._summary_overrides(window, model), {"sponsor": "legacy sponsor"})
        self.assertEqual(self.manager.load_json("products.json")["products"], {})
        self.settings.setValue(prefix + "/overrides/country", "legacy country")
        self.enable("applications")
        values = EctdWindow._summary_overrides(window, model)
        self.assertEqual(values["product_name"], "legacy product")
        self.assertEqual(values["sponsor"], "legacy sponsor")
        self.assertNotIn("country", values)

    def test_workspace_mutations_preserve_legacy_registration_and_new_entities_dual_write(self):
        workspace = WorkspaceApplications(self.settings)
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            old_product = workspace.add_product("Legacy product", "Old ID", "Device")
        workspace.add("Legacy application", "", self.source)
        self.enable("products", "applications")
        workspace = WorkspaceApplications(self.settings, self.entity)
        items = workspace.get()
        self.assertEqual(items[0].display_name, "Unknown Product")
        self.assertEqual(items[0].product_id, "")
        self.assertEqual(items[1].display_name, "source")
        other = self.root / "other"
        other.mkdir()
        with patch("workspace_applications.QStandardPaths.writableLocation", return_value=str(self.root)):
            new_product = workspace.add_product("New product", "New ID", "Drug")
        workspace.add("New application", "", other)
        entries = json.loads(str(self.settings.value(REGISTRY_KEY)))
        self.assertEqual(entries[0]["name"], "Legacy product")
        self.assertEqual(entries[0]["product_id"], "Old ID")
        self.assertEqual(entries[1]["name"], "Legacy application")
        by_path = {item.folder_path: item for item in workspace.get()}
        self.assertEqual(by_path[new_product.folder_path].display_name, "New product")
        self.assertEqual(by_path[new_product.folder_path].product_id, "New ID")
        self.assertEqual(by_path[other].display_name, "New application")
        self.assertEqual(by_path[other].product_id, "New application")
        self.assertEqual(by_path[old_product.folder_path].display_name, "Unknown Product")

    def test_corrupt_policy_is_preserved_and_fails_closed(self):
        self.settings.setValue("search/scope", "Current Sequence")
        path = self.data_path / "restore_state.json"
        path.write_bytes(b"{broken")
        with self.assertLogs("restore_authority", level="WARNING"):
            preferences = PreferenceSettings(self.settings, self.manager)
            self.assertEqual(preferences.value("search/scope", "Current Document"), "Current Document")
        self.assertEqual(self.manager.diagnostics()["restore_state_status"], "invalid")
        self.assertTrue(self.manager.restore_authority.is_category_authoritative("products"))
        with self.assertRaises(OSError):
            self.manager.restore_authority.disable_restore_authority()
        self.assertEqual(path.read_bytes(), b"{broken")

    def test_duplicate_or_unknown_policy_values_fail_closed(self):
        path = self.data_path / "restore_state.json"
        for contents in (
            '{"restore_authority": false, "restore_authority": true, "restored_categories": []}',
            '{"restore_authority": false, "restored_categories": ["unknown"]}',
            '{"restore_authority": false, "restored_categories": [], "restore_version": 2}',
        ):
            path.write_text(contents, encoding="utf-8")
            self.assertEqual(self.manager.restore_authority.status(), "invalid")
            self.assertTrue(self.manager.restore_authority.is_category_authoritative("settings"))
            self.assertEqual(path.read_text(encoding="utf-8"), contents)

    def test_invalid_hidden_payload_does_not_fall_back_to_legacy(self):
        hidden = new_hidden_record(self.source, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        self.enable("records")
        data = self.manager.load_json("records.json")
        entry = dict(hidden.__dict__)
        entry["kind"] = "invalid"
        data["hidden_records"]["items"] = [entry]
        self.assertTrue(self.manager.save_json("records.json", data))
        store = HiddenRecordStore(self.settings, ReviewDataBridge(self.settings, self.manager))
        self.assertEqual(store.records, [])
        with self.assertRaises(OSError):
            store.hide(hidden)
        self.assertEqual(HiddenRecordStore(self.settings).records, [hidden])

    def test_corrupt_managed_files_and_manifest_do_not_reenable_legacy_reads(self):
        self.legacy.save_user_notes(self.source, self.document, "legacy")
        self.settings.setValue("search/scope", "Current Sequence")
        self.enable("settings", "notes", "products", "applications")
        self.registry.get_or_create_product_id("path-sha256:" + RegulatoryMetadataStore._identity(self.source))
        for filename in ("settings.json", "notes.json", "products.json"):
            (self.data_path / filename).write_bytes(b"{broken")
        preferences = PreferenceSettings(self.settings, self.manager)
        self.assertEqual(preferences.value("search/scope", "Current Document"), "Current Document")
        self.assertFalse(preferences.set_values({"search/scope": "Current Application"}))
        store = RegulatoryMetadataStore(self.settings, ReviewDataBridge(self.settings, self.manager), self.entity)
        self.assertEqual(store.get_user_notes(self.source, self.document), "")
        self.assertEqual(self.entity.read("products", self.source, {"name": "legacy"}), {})
        self.assertEqual((self.data_path / "notes.json").read_bytes(), b"{broken")
        manifest = self.manager.load_json("manifest.json")
        manifest["schema_version"] = 2
        self.manager.save_json("manifest.json", manifest)
        self.assertEqual(PreferenceSettings(self.settings, self.manager).value("search/scope", "default"), "default")
        review = ReviewDataBridge(self.settings, self.manager)
        self.assertEqual(RegulatoryMetadataStore(self.settings, review).get_user_notes(self.source, self.document), "")
        self.assertEqual(EntityDataBridge(None, self.manager).read("products", self.source, {"name": "legacy"}), {})

    def test_corrupt_identity_registry_does_not_restore_legacy_entities(self):
        self.enable("applications")
        (self.data_path / "identity_registry.json").write_bytes(b"{broken")
        self.assertEqual(self.entity.read("applications", self.source, {"display_name": "legacy"}), {})
        with self.assertRaises(OSError):
            with self.entity.write("applications", self.source, {"display_name": "new"}):
                pass
        self.assertEqual((self.data_path / "identity_registry.json").read_bytes(), b"{broken")

    def test_authoritative_new_application_rolls_back_on_legacy_write_failure(self):
        self.enable("applications")
        workspace = WorkspaceApplications(self.settings, self.entity)
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError):
            with self.assertRaises(OSError):
                workspace.add("New application", "", self.source)
        self.assertEqual(self.manager.load_json("applications.json")["applications"], {})
        self.assertFalse(self.settings.contains(REGISTRY_KEY))

    def test_policy_invalidates_startup_snapshot(self):
        before = _settings_fingerprint(self.settings, self.manager)
        self.enable("notes")
        self.assertNotEqual(before, _settings_fingerprint(self.settings, self.manager))
