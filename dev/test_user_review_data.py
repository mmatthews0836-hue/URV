import json
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings

from correspondence import CorrespondenceError, CorrespondenceService, LifecycleEvent, RegulatoryMetadataStore
from hidden_records import HiddenRecordStore, SETTINGS_KEY, new_hidden_record
from user_data_manager import UserDataManager
from user_review_data import ReviewDataBridge


class UserReviewDataTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data_path = self.root / "user-data"
        path_patch = patch("user_data_manager._default_user_data_path", return_value=self.data_path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.manager = UserDataManager()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.product = self.root / "product"
        self.application = self.product / "application"
        self.document = self.application / "record.txt"
        self.document.parent.mkdir(parents=True)
        self.document.write_bytes(b"immutable source bytes")
        self.legacy = RegulatoryMetadataStore(self.settings)

    def bridge(self):
        return ReviewDataBridge(self.settings, self.manager)

    def test_existing_notes_statuses_and_hidden_records_migrate(self):
        self.legacy.save_product_notes(self.product, "Product\né")
        self.legacy.save_user_notes(self.application, self.document, "Record\n研究")
        self.legacy.save_user_notes(self.application, self.document, "Sequence\nα", "0001")
        self.legacy.save_status(self.application, "In Review", self.document)
        self.legacy.save_status(self.application, "Planned", sequence_number="0001")
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)

        bridge = self.bridge()
        store = RegulatoryMetadataStore(self.settings, bridge)
        self.assertEqual(store.get_product_notes(self.product), "Product\né")
        self.assertEqual(store.get_user_notes(self.application, self.document), "Record\n研究")
        self.assertEqual(store.get_user_notes(self.application, self.document, "0001"), "Sequence\nα")
        self.assertEqual(store.get_status(self.application, self.document), "In Review")
        self.assertEqual(store.get_status(self.application, sequence_number="0001"), "Planned")
        self.assertEqual(HiddenRecordStore(self.settings, bridge).records, [hidden])
        diagnostics = self.manager.diagnostics()
        self.assertEqual((diagnostics["migrated_notes"], diagnostics["migrated_records"],
                          diagnostics["migrated_hidden_records"]), (3, 2, 1))
        self.assertEqual(self.document.read_bytes(), b"immutable source bytes")
        self.assertTrue(self.settings.contains(SETTINGS_KEY))

    def test_dual_write_primary_restart_empty_and_clear(self):
        bridge = self.bridge()
        store = RegulatoryMetadataStore(self.settings, bridge)
        store.save_product_notes(self.product, "Product Ω\nline")
        store.save_user_notes(self.application, self.document, " Record\n行 ")
        store.save_user_notes(self.application, self.document, "Sequence", "0001")
        store.save_status(self.application, "Review", self.document)
        store.save_status(self.application, "Planned", sequence_number="0001")
        event_key = store._event_key(self.application, self.document)
        self.assertEqual(self.settings.value(event_key + "/user_notes"), " Record\n行 ")
        self.settings.setValue(event_key + "/user_notes", "stale legacy")
        self.settings.setValue(event_key + "/status", "stale legacy")
        reopened = RegulatoryMetadataStore(self.settings, self.bridge())
        self.assertEqual(reopened.get_user_notes(self.application, self.document), " Record\n行 ")
        self.assertEqual(reopened.get_status(self.application, self.document), "Review")
        self.assertEqual(reopened.get_product_notes(self.product), "Product Ω\nline")
        self.assertEqual(reopened.get_user_notes(self.application, self.document, "0001"), "Sequence")
        reopened.save_user_notes(self.application, self.document, "")
        self.settings.setValue(event_key + "/user_notes", "stale legacy")
        self.assertEqual(reopened.get_user_notes(self.application, self.document), "")
        reopened.save_status(self.application, "", self.document)
        self.settings.setValue(event_key + "/status", "stale legacy")
        self.assertEqual(reopened.get_status(self.application, self.document), "Completed")
        self.assertEqual(self.document.read_bytes(), b"immutable source bytes")

    def test_override_edits_and_report_snapshot_respect_empty_and_tombstones(self):
        service = CorrespondenceService(self.settings, review_data=self.bridge())
        event = LifecycleEvent(event_date=None, event_type="Letter", event_title="Title",
                               source_document=self.document, source_type="Non-eCTD")
        service.save_override(self.application, event, "user_notes", "")
        service.save_sequence_override(self.application, "0001", "user_notes", "")
        self.assertEqual(service.get_sequence_overrides(self.application, "0001")["user_notes"], "")
        service._apply_overrides(self.application, event)
        self.assertEqual(event.user_override_values["user_notes"], "")
        events, sequences = service.get_user_notes_snapshot(self.application)
        self.assertEqual(events[service._identity(self.document)], "")
        self.assertEqual(sequences["0001"], "")
        service.clear_override(self.application, event, "user_notes")
        service.clear_sequence_override(self.application, "0001", "user_notes")
        self.settings.setValue(service._event_key(self.application, self.document) + "/user_notes", "stale")
        self.settings.setValue(service._sequence_key(self.application, "0001") + "/user_notes", "stale")
        events, sequences = service.get_user_notes_snapshot(self.application)
        self.assertNotIn(service._identity(self.document), events)
        self.assertNotIn("0001", sequences)
        self.assertNotIn("user_notes", service.get_sequence_overrides(self.application, "0001"))

    def test_corrupt_files_are_preserved_and_fall_back_to_legacy(self):
        self.legacy.save_user_notes(self.application, self.document, "Legacy\n日本")
        self.legacy.save_status(self.application, "Legacy status", self.document)
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        for name in ("notes.json", "records.json"):
            (self.data_path / name).write_bytes(b"{broken")
        bridge = self.bridge()
        store = RegulatoryMetadataStore(self.settings, bridge)
        self.assertEqual(store.get_user_notes(self.application, self.document), "Legacy\n日本")
        self.assertEqual(store.get_status(self.application, self.document), "Legacy status")
        self.assertEqual(HiddenRecordStore(self.settings, bridge).records, [hidden])
        store.save_user_notes(self.application, self.document, "Preserved legacy")
        store.save_status(self.application, "New status", self.document)
        self.assertEqual(self.legacy.get_user_notes(self.application, self.document), "Preserved legacy")
        self.assertEqual(self.legacy.get_status(self.application, self.document), "New status")
        self.assertEqual((self.data_path / "notes.json").read_bytes(), b"{broken")
        self.assertEqual((self.data_path / "records.json").read_bytes(), b"{broken")
        diagnostics = self.manager.diagnostics()
        self.assertEqual((diagnostics["notes_status"], diagnostics["records_status"]), ("invalid", "invalid"))

    def test_hidden_empty_primary_and_conflicting_sessions(self):
        bridge = self.bridge()
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        first = HiddenRecordStore(self.settings, bridge)
        second = HiddenRecordStore(self.settings, self.bridge())
        first.hide(hidden)
        with self.assertRaises(OSError):
            second.hide(hidden)
        first.unhide({hidden.identity})
        self.settings.setValue(SETTINGS_KEY, json.dumps([hidden.__dict__]))
        self.assertEqual(HiddenRecordStore(self.settings, self.bridge()).records, [])

    def test_failed_writes_do_not_lose_previous_values(self):
        store = RegulatoryMetadataStore(self.settings, self.bridge())
        store.save_user_notes(self.application, self.document, "Original")
        with patch.object(self.manager, "save_json", return_value=False):
            with self.assertRaises(CorrespondenceError):
                store.save_user_notes(self.application, self.document, "Not saved")
        self.assertEqual(self.legacy.get_user_notes(self.application, self.document), "Original")
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError):
            with self.assertRaises(CorrespondenceError):
                store.save_user_notes(self.application, self.document, "Not saved")
        self.assertEqual(store.get_user_notes(self.application, self.document), "Original")
        self.assertEqual(self.legacy.get_user_notes(self.application, self.document), "Original")

    def test_hidden_write_failure_restores_both_copies(self):
        bridge = self.bridge()
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        store = HiddenRecordStore(self.settings, bridge)
        store.hide(hidden)
        before = (self.data_path / "records.json").read_bytes()
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError):
            with self.assertRaises(OSError):
                store.unhide({hidden.identity})
        self.assertEqual(store.records, [hidden])
        self.assertEqual((self.data_path / "records.json").read_bytes(), before)
        self.assertEqual(HiddenRecordStore(self.settings).records, [hidden])

    def test_independent_sessions_preserve_different_note_updates(self):
        first = RegulatoryMetadataStore(self.settings, self.bridge())
        second = RegulatoryMetadataStore(self.settings, self.bridge())
        first.save_product_notes(self.product, "First")
        second.save_user_notes(self.application, self.document, "Second")
        first.save_user_notes(self.application, self.document, "Third", "0001")
        reopened = RegulatoryMetadataStore(self.settings, self.bridge())
        self.assertEqual(reopened.get_product_notes(self.product), "First")
        self.assertEqual(reopened.get_user_notes(self.application, self.document), "Second")
        self.assertEqual(reopened.get_user_notes(self.application, self.document, "0001"), "Third")
    def test_missing_source_does_not_remove_review_data(self):
        store = RegulatoryMetadataStore(self.settings, self.bridge())
        store.save_user_notes(self.application, self.document, "Keep")
        self.document.unlink()
        reopened = RegulatoryMetadataStore(self.settings, self.bridge())
        self.assertEqual(reopened.get_user_notes(self.application, self.document), "Keep")

    def test_snapshot_fingerprint_changes_with_review_data(self):
        from snapshot_startup import _settings_fingerprint

        before = _settings_fingerprint(self.settings, self.manager)
        store = RegulatoryMetadataStore(self.settings, self.bridge())
        store.save_user_notes(self.application, self.document, "Snapshot update")
        after = _settings_fingerprint(self.settings, self.manager)
        self.assertNotEqual(before, after)
        settings_only = _settings_fingerprint(self.settings)
        notes = self.manager.load_json("notes.json")
        notes["products"]["other"] = "Store only"
        self.assertTrue(self.manager.save_json("notes.json", notes))
        self.assertEqual(settings_only, _settings_fingerprint(self.settings))
        self.assertNotEqual(after, _settings_fingerprint(self.settings, self.manager))

    def test_invalid_hidden_payload_is_preserved_and_uses_legacy(self):
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        data = self.manager.load_json("records.json")
        data["hidden_records"]["items"] = [{"invalid": "entry"}]
        self.assertTrue(self.manager.save_json("records.json", data))
        before = (self.data_path / "records.json").read_bytes()
        store = HiddenRecordStore(self.settings, self.bridge())
        self.assertEqual(store.records, [hidden])
        store.unhide({hidden.identity})
        self.assertEqual((self.data_path / "records.json").read_bytes(), before)
        self.assertEqual(HiddenRecordStore(self.settings).records, [])

    def test_temporary_settings_do_not_read_persistent_review_data(self):
        store = RegulatoryMetadataStore(self.settings, self.bridge())
        store.save_user_notes(self.application, self.document, "Persistent")
        temporary = QSettings(str(self.root / "temporary.ini"), QSettings.Format.IniFormat)
        temporary.setProperty("urv_temporary_defaults", True)
        disabled = RegulatoryMetadataStore(temporary, ReviewDataBridge(temporary, None))
        self.assertEqual(disabled.get_user_notes(self.application, self.document), "")
        disabled.save_user_notes(self.application, self.document, "Temporary")
        self.assertEqual(store.get_user_notes(self.application, self.document), "Persistent")

    def test_window_services_use_primary_review_store_after_restart(self):
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from desktop_app import ApplicationLibraryPanel, EctdWindow

        app = QApplication.instance() or QApplication([])
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            window.metadata_store.save_user_notes(self.application, self.document, "Notes\n研究")
            key = window.metadata_store._event_key(self.application, self.document) + "/user_notes"
            self.settings.setValue(key, "Stale legacy")
            window.close()
            window.deleteLater()
            reopened = EctdWindow(settings=self.settings, user_data_manager=self.manager)
            try:
                self.assertEqual(reopened.metadata_store.get_user_notes(self.application, self.document),
                                 "Notes\n研究")
                events = reopened.correspondence_service.correspondence_events(
                    self.application, self.document.parent
                )
                event = next(item for item in events if item.source_document == self.document)
                self.assertEqual(event.user_notes, "Notes\n研究")
                self.assertEqual(self.document.read_bytes(), b"immutable source bytes")
            finally:
                reopened.close()
                reopened.deleteLater()
                QTest.qWait(20)
                self.assertIsNotNone(app)

    def test_reset_preserves_legacy_review_data(self):
        from desktop_app import _prepare_startup_settings

        self.legacy.save_user_notes(self.application, self.document, "Preserve")
        self.legacy.save_status(self.application, "Review", self.document)
        hidden = new_hidden_record(self.application, "file", str(self.document), "Record", "File", self.document)
        HiddenRecordStore(self.settings).hide(hidden)
        self.settings.setValue("features/enable_non_ectd", "invalid")
        with ExitStack() as temporary, patch("desktop_app._startup_recovery_choice", return_value="reset"):
            result = _prepare_startup_settings(self.settings, temporary, user_data_manager=self.manager)
        self.assertIs(result, self.settings)
        store = RegulatoryMetadataStore(self.settings, self.bridge())
        self.assertEqual(store.get_user_notes(self.application, self.document), "Preserve")
        self.assertEqual(store.get_status(self.application, self.document), "Review")
        self.assertEqual(HiddenRecordStore(self.settings, self.bridge()).records, [hidden])

    def test_reset_does_not_clear_legacy_when_review_store_is_corrupt(self):
        from desktop_app import _prepare_startup_settings

        self.legacy.save_user_notes(self.application, self.document, "Keep")
        (self.data_path / "notes.json").write_text("{invalid", encoding="utf-8")
        self.settings.setValue("features/enable_non_ectd", "invalid")
        with ExitStack() as temporary, patch("desktop_app._startup_recovery_choice",
                                             side_effect=["reset", "exit"]):
            result = _prepare_startup_settings(self.settings, temporary, user_data_manager=self.manager)
        self.assertIsNone(result)
        self.assertEqual(self.legacy.get_user_notes(self.application, self.document), "Keep")
        self.assertEqual((self.data_path / "notes.json").read_text(encoding="utf-8"), "{invalid")

    def test_reset_does_not_discard_legacy_when_store_unavailable(self):
        from desktop_app import _prepare_startup_settings

        self.legacy.save_product_notes(self.product, "Keep")
        self.settings.setValue("features/enable_non_ectd", "invalid")
        with ExitStack() as temporary, patch("desktop_app._startup_recovery_choice",
                                             side_effect=["reset", "exit"]):
            result = _prepare_startup_settings(self.settings, temporary, user_data_manager=None)
        self.assertIsNone(result)
        self.assertEqual(self.legacy.get_product_notes(self.product), "Keep")
