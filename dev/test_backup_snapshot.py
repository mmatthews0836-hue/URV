import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QByteArray, QSettings

from backup_snapshot import SnapshotError, materialize_snapshot
from correspondence import RegulatoryMetadataStore
from identity_registry import IdentityRegistry
from restore_transaction import FILES
from user_data_manager import UserDataManager


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        patcher = patch("user_data_manager._default_user_data_path", return_value=self.root / "store")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = UserDataManager()
        self.settings = QSettings(str(self.root / "legacy.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.path = self.root / "missing-product"
        self.identity = RegulatoryMetadataStore._identity(self.path)

    def snapshot(self):
        self.settings.sync()
        return {name: json.loads(data) for name, data in materialize_snapshot(self.store, self.settings).items()}

    def test_materializes_legacy_values_without_mutating_sources(self):
        record = "b" * 64
        prefix = "application_summary/" + self.identity
        app_key = "correspondence/applications/{}/events/{}".format(self.identity, record)
        self.settings.setValue("search/scope", "All Loaded Applications")
        self.settings.setValue("window/state", QByteArray(b"state"))
        self.settings.setValue("window/state_version", 5)
        self.settings.setValue(prefix + "/display_name", "Product \u03b1")
        self.settings.setValue(prefix + "/overrides/product_id", "P1")
        self.settings.setValue(prefix + "/overrides/sponsor", "Sponsor")
        self.settings.setValue(prefix + "/overrides/application_id", "BLA 123456")
        self.settings.setValue(prefix + "/overrides/country", "France")
        self.settings.setValue(prefix + "/overrides/indication", "Treatment")
        self.settings.setValue(prefix + "/overrides/current_status", "Review")
        self.settings.setValue(prefix + "/product_relevance",
                               json.dumps({"aliases": ["\u03b1 alias"], "dismissed": ["unrelated"]}))
        self.settings.setValue(app_key + "/user_notes", "line 1\n\u03b1")
        self.settings.setValue(app_key + "/status", "Reviewed")
        self.settings.setValue("workspace/applications", json.dumps([{
            "path": str(self.path), "name": "App", "description": "",
        }]))
        self.settings.sync()
        before = {name: (self.store.get_user_data_path() / name).read_bytes() for name in FILES}
        legacy = Path(self.settings.fileName()).read_bytes()
        result = self.snapshot()
        self.assertEqual(set(result), set(FILES))
        self.assertEqual(result["settings.json"]["search"]["scope"], "All Loaded Applications")
        self.assertEqual(result["settings.json"]["window"]["state"], "c3RhdGU=")
        self.assertEqual(result["notes.json"]["records"][self.identity + "/" + record], "line 1\n\u03b1")
        self.assertEqual(result["records.json"]["statuses"]["records"][self.identity + "/" + record], "Reviewed")
        registry = result["identity_registry.json"]
        product = next(iter(registry["products"].values()))["uuid"]
        application = next(iter(registry["applications"].values()))["uuid"]
        self.assertEqual(result["products.json"]["products"][product]["name"], "Product \u03b1")
        self.assertEqual(result["products.json"]["products"][product]["product_id"], "P1")
        self.assertEqual(result["products.json"]["products"][product]["aliases"], ["\u03b1 alias"])
        self.assertEqual(result["applications.json"]["applications"][application]["display_name"], "App")
        self.assertEqual(result["applications.json"]["applications"][application]["sponsor"], "Sponsor")
        self.assertEqual(result["applications.json"]["applications"][application]["display_application_id"], "BLA 123456")
        self.assertEqual(result["applications.json"]["applications"][application]["country"], "France")
        self.assertEqual(result["applications.json"]["applications"][application]["indication"], "Treatment")
        self.assertEqual(result["applications.json"]["applications"][application]["status"], "Review")
        self.assertEqual(before, {name: (self.store.get_user_data_path() / name).read_bytes() for name in FILES})
        self.assertEqual(legacy, Path(self.settings.fileName()).read_bytes())

    def test_existing_application_uuid_and_overrides_are_preserved(self):
        registry = IdentityRegistry(self.store)
        identifier = registry.get_or_create_application_id("path-sha256:" + self.identity)
        self.assertTrue(self.store.save_json("applications.json", {
            "applications": {identifier: {"sponsor": "Stored"}},
        }))
        self.settings.setValue("workspace/applications", json.dumps([{
            "path": str(self.path), "name": "Application", "description": "",
        }]))
        self.settings.setValue("application_summary/" + self.identity + "/overrides/sponsor", "Legacy")
        data = self.snapshot()
        self.assertEqual(data["applications.json"]["applications"][identifier]["sponsor"], "Stored")
        self.assertEqual(data["identity_registry.json"]["applications"][identifier]["uuid"], identifier)

    def test_registered_product_only_uses_legacy_even_when_old_application_data_exists(self):
        identifier = IdentityRegistry(self.store).get_or_create_application_id("path-sha256:" + self.identity)
        self.store.save_json("applications.json", {
            "applications": {identifier: {"sponsor": "Legacy product"}},
        })
        self.settings.setValue("workspace/applications", json.dumps([{
            "path": str(self.path), "name": "Product", "description": "",
            "workspace_product": True, "product_name": "Product",
            "product_type": "Device", "product_id": "P", "ectd_sources": [],
        }]))
        self.settings.setValue("application_summary/" + self.identity + "/overrides/sponsor", "Legacy product")
        self.store.restore_authority.enable_restore_authority(["applications"])
        data = self.snapshot()
        self.assertEqual(data["applications.json"]["applications"][identifier], {"sponsor": "Legacy product"})
        self.assertTrue(data["applications.json"]["_product_only_overrides_authoritative"])

    def test_conflicting_product_only_stored_data_is_not_discarded(self):
        identifier = IdentityRegistry(self.store).get_or_create_application_id("path-sha256:" + self.identity)
        self.store.save_json("applications.json", {
            "applications": {identifier: {"sponsor": "Stored"}},
        })
        self.settings.setValue("workspace/applications", json.dumps([{
            "path": str(self.path), "name": "Product", "description": "",
            "workspace_product": True, "product_name": "Product",
            "product_type": "Device", "product_id": "P", "ectd_sources": [],
        }]))
        self.settings.setValue("application_summary/" + self.identity + "/overrides/sponsor", "Legacy")
        with self.assertRaisesRegex(SnapshotError, "conflicting stored data"):
            self.snapshot()
        self.assertEqual(self.store.load_json("applications.json")["applications"][identifier]["sponsor"], "Stored")

    def test_orphan_override_with_old_application_authority_is_rejected_if_ambiguous(self):
        self.settings.setValue("application_summary/" + self.identity + "/overrides/sponsor", "Legacy")
        self.store.restore_authority.enable_restore_authority(["applications"])
        with self.assertRaisesRegex(SnapshotError, "ambiguous restore authority"):
            self.snapshot()

    def test_store_values_and_authority_precede_legacy(self):
        registry = IdentityRegistry(self.store)
        identifier = registry.get_or_create_product_id("path-sha256:" + self.identity)
        self.assertTrue(self.store.save_json("products.json", {
            "products": {identifier: {"name": "Stored", "notes": None}},
        }))
        self.assertTrue(self.store.save_json("notes.json", {
            "products": {self.identity: None}, "records": {}, "sequences": {},
        }))
        self.settings.setValue("application_summary/" + self.identity + "/display_name", "Stale")
        self.settings.setValue("correspondence/products/" + self.identity + "/user_notes", "Stale note")
        self.settings.setValue("search/scope", "All Loaded Applications")
        self.store.restore_authority.enable_restore_authority(["settings", "notes", "products"])
        data = self.snapshot()
        self.assertNotIn("scope", data["settings.json"]["search"])
        self.assertIsNone(data["notes.json"]["products"][self.identity])
        self.assertEqual(data["products.json"]["products"][identifier], {"name": "Stored", "notes": None})

    def test_registered_product_and_missing_local_application(self):
        local = self.root / "missing-app"
        self.settings.setValue("workspace/applications", json.dumps([{
            "path": str(self.path), "name": "Original", "description": "",
            "workspace_product": True, "product_name": "Original",
            "product_type": "Biologic", "product_id": "P-100", "ectd_sources": [],
        }]))
        self.settings.setValue("workspace/session", json.dumps({
            "paths": [str(local)], "expanded": [], "selected": "",
            "local_applications": [{"path": str(local), "name": "Local", "description": "", "product_id": "L-1"}],
        }))
        self.settings.setValue("application_summary/" + self.identity + "/overrides/product_id", "P-200")
        data = self.snapshot()
        entries = data["products.json"]["products"].values()
        self.assertTrue(any(item.get("name") == "P-200" and item.get("type") == "Biologic" for item in entries))
        self.assertTrue(any(item.get("product_id") == "L-1" for item in entries))
        self.assertEqual(next(iter(data["applications.json"]["applications"].values()))["display_name"], "Local")

    def test_orphan_override_is_preserved_and_corrupt_files_are_rejected(self):
        self.settings.setValue("application_summary/" + self.identity + "/overrides/sponsor", "Sponsor")
        data = self.snapshot()
        values = data["applications.json"]["applications"]
        self.assertEqual(next(iter(values.values()))["sponsor"], "Sponsor")
        self.settings.clear()
        (self.store.get_user_data_path() / "notes.json").write_text("{broken", encoding="utf-8")
        with self.assertRaises(SnapshotError):
            self.snapshot()

    def test_invalid_store_columns_are_preserved_and_snapshot_is_rejected(self):
        columns = {"order": ["title", "date"], "hidden": ["date"],
                   "widths": {"title": 300, "date": 90}}
        self.store.update_preferences({"navigator": {"columns": {"invalid": True}}})
        self.settings.setValue("navigator/columns", json.dumps(columns))
        with self.assertRaisesRegex(SnapshotError, "Invalid stored preference"):
            self.snapshot()
        self.assertEqual(self.store.load_settings()["navigator"]["columns"], {"invalid": True})

    def test_conflicting_qt_layouts_fail_instead_of_guessing(self):
        import base64
        self.store.update_preferences({"window": {"geometry": base64.b64encode(b"stored").decode()}})
        self.settings.setValue("window/geometry", QByteArray(b"legacy"))
        with self.assertRaisesRegex(SnapshotError, "Conflicting window layouts"):
            self.snapshot()

    def test_invalid_stored_hidden_records_are_preserved_and_snapshot_is_rejected(self):
        bad = {"application": str(self.path), "kind": "not-a-kind", "key": "x", "name": "x",
               "record_type": "x", "location": str(self.path), "hidden_at": "2026-01-01"}
        valid = dict(bad, kind="file")
        self.assertTrue(self.store.save_json("records.json", {
            "statuses": {"records": {}, "sequences": {}}, "hidden_records": {"items": [bad]},
        }))
        self.settings.setValue("hidden_records/items", json.dumps([valid]))
        with self.assertRaisesRegex(SnapshotError, "Invalid stored hidden-record"):
            self.snapshot()
        self.assertEqual(self.store.load_json("records.json")["hidden_records"]["items"], [bad])

    def test_snapshot_restores_effective_legacy_data_with_authority(self):
        from correspondence import RegulatoryMetadataStore
        from user_entity_data import EntityDataBridge
        from user_preferences import PreferenceSettings
        from user_review_data import ReviewDataBridge

        self.path.mkdir()
        source = self.path / "source.txt"
        source.write_bytes(b"source must remain unchanged")
        record = RegulatoryMetadataStore._identity(source)
        prefix = "application_summary/" + self.identity
        self.settings.setValue("search/scope", "All Loaded Applications")
        self.settings.setValue(prefix + "/display_name", "Original product")
        self.settings.setValue(prefix + "/overrides/sponsor", "Original sponsor")
        self.settings.setValue(
            "correspondence/applications/{}/events/{}/user_notes".format(self.identity, record), "Original note")
        self.settings.sync()
        snapshot = materialize_snapshot(self.store, self.settings)
        snapshot["restore_state.json"] = json.dumps({
            "restore_authority": True,
            "restored_categories": ["settings", "notes", "records", "products", "applications"],
            "restore_timestamp": "2026-01-01T00:00:00+00:00",
            "restore_version": 1,
        }).encode()
        self.settings.setValue("search/scope", "Current Document")
        self.settings.setValue(prefix + "/display_name", "Newer stale product")
        self.settings.setValue(prefix + "/overrides/sponsor", "Newer stale sponsor")
        self.store.session_manager.create_session()
        self.store.restore_transaction.execute(snapshot)
        self.store.session_manager.release_session()
        restored = UserDataManager()
        bridge = EntityDataBridge(IdentityRegistry(restored))
        review = RegulatoryMetadataStore(self.settings, ReviewDataBridge(self.settings, restored), bridge)
        self.assertEqual(PreferenceSettings(self.settings, restored).value("search/scope"), "All Loaded Applications")
        self.assertEqual(bridge.read("products", self.path, {"name": "stale"})["name"], "Original product")
        self.assertEqual(bridge.read("applications", self.path, {"sponsor": "stale"})["sponsor"],
                         "Original sponsor")
        self.assertEqual(review.get_user_notes(self.path, source), "Original note")
        self.assertEqual(source.read_bytes(), b"source must remain unchanged")


if __name__ == "__main__":
    unittest.main()
