import json
import os
from datetime import date
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from metadata_export import ExportRecord, FIELDS, export_metadata
from metadata_export_ui import MetadataExportDialog
from correspondence import LifecycleEvent
from desktop_app import ApplicationLibraryPanel, EctdWindow
from submission_model import load_submission
from test_document_lifecycle import leaf, write_sequence


class MetadataExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def export(self, records, fields):
        path = self.root / "metadata.json"
        export_metadata(path, iter(records), len(records), fields)
        return json.loads(path.read_text(encoding="utf-8"))

    def test_single_record_selected_fields_and_valid_output(self):
        data = self.export([ExportRecord(title="Annual Report", record_date=date(2025, 6, 1),
                                         description="Annual product report", author="Excluded")],
                           ("title", "record_date", "description"))
        self.assertEqual(data["record_count"], 1)
        self.assertEqual(data["selected_fields"], ["title", "record_date", "description"])
        self.assertEqual(data["records"], [{"title": "Annual Report", "record_date": "2025-06-01",
                                            "description": "Annual product report"}])
        self.assertRegex(data["export_date"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_multiple_records_all_fields_missing_and_cached_text(self):
        fields = tuple(field.internal_name for field in FIELDS)
        first = ExportRecord("Safety Update", "PDF", "Completed", date(2025, 8, 12),
                             "Author", "Description", "source.pdf", "Note", ["Page 1", "Page 2"])
        data = self.export([first, ExportRecord(title="Missing")], fields)
        self.assertEqual(data["record_count"], 2)
        self.assertEqual(data["records"][0], {
            "title": "Safety Update", "file_format": "PDF", "status": "Completed",
            "record_date": "2025-08-12", "author": "Author", "description": "Description",
            "file_path": "source.pdf", "user_notes": "Note", "parsed_text": "Page 1\nPage 2",
        })
        self.assertEqual(data["records"][1], {name: "Missing" if name == "title" else None for name in fields})

    def test_empty_selection_and_atomic_failure(self):
        self.assertEqual(self.export([ExportRecord(title="one")], ())["records"], [{}])
        path = self.root / "metadata.json"
        path.write_text("unchanged", encoding="utf-8")
        with self.assertRaises(ValueError):
            export_metadata(path, [ExportRecord()], 2, ("title",))
        self.assertEqual(path.read_text(encoding="utf-8"), "unchanged")
        with self.assertRaises(ValueError):
            export_metadata(path, [], 0, ("invalid",))
        self.assertEqual(path.read_text(encoding="utf-8"), "unchanged")
        with self.assertRaises(ValueError):
            export_metadata(path, [], 0, (), (self.root,))
        self.assertEqual(path.read_text(encoding="utf-8"), "unchanged")


class MetadataExportUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.application = self.root / "application"
        write_sequence(self.application, "0000",
                       leaf("one", "new", "one.pdf", title="First") +
                       leaf("two", "new", "two.pdf", title="Second"))
        for name in ("one.pdf", "two.pdf"):
            (self.application / "0000" / name).write_bytes(b"source")
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            self.window = EctdWindow(settings=settings)
            self.model = load_submission(self.application)
            self.window._load_library_application(self.model)
            self.window.navigator_view_mode.setCurrentIndex(1)
            self.window._refresh_navigator_projection()
        self.addCleanup(self.close_window)

    def close_window(self):
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(20)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(predicate(), "Timed out waiting for metadata export")

    def test_navigator_selection_order_and_cached_text_without_parsing(self):
        window = self.window
        first = window._find_document_tree_item(self.application / "0000" / "one.pdf", self.model)
        second = window._find_document_tree_item(self.application / "0000" / "two.pdf", self.model)
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        selection = window.navigator_tree.selectionModel()
        first_index = window.navigator_model.mapFromSource(window.tree.indexFromItem(first))
        second_index = window.navigator_model.mapFromSource(window.tree.indexFromItem(second))
        for index in (second_index, first_index):
            selection.select(index, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        selected = window._metadata_export_selection()
        self.assertEqual([window.tree.itemFromIndex(index).text(0) for index in selected], ["First", "Second"])
        self.assertIn("Export Metadata to JSON",
                      [action.text() for action in window._create_tree_context_menu(first).actions()])
        first_path = self.application / "0000" / "one.pdf"
        window._text_cache[window._document_key(first_path)] = ["cached", "text"]
        window.metadata_store.save_user_notes(self.application, first_path, "Review note")
        path = self.root / "selection.json"
        dialog = MetadataExportDialog(len(selected),
                                      lambda i, fields: window._metadata_export_record(selected[i], fields),
                                      (self.application,), window)
        self.addCleanup(dialog.deleteLater)
        for name, checkbox in dialog.checkboxes.items():
            checkbox.setChecked(name in {"title", "parsed_text", "user_notes"})
        dialog.path.setText(str(path))
        with patch.object(window, "_record_file_metadata", side_effect=AssertionError("must not parse")), \
             patch.object(QMessageBox, "information") as success:
            dialog._start()
            self.wait_for(lambda: dialog.task is None)
            success.assert_called_once()
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["records"], [
            {"title": "First", "parsed_text": "cached\ntext", "user_notes": "Review note"},
            {"title": "Second", "parsed_text": None, "user_notes": None},
        ])
        self.assertEqual(first_path.read_bytes(), b"source")

    def test_producer_error_is_reported_without_replacing_output(self):
        path = self.root / "failure.json"
        path.write_text("before", encoding="utf-8")
        def fail(_index, _fields):
            raise ValueError("Selected record disappeared.")
        dialog = MetadataExportDialog(1, fail, (self.application,), self.window)
        self.addCleanup(dialog.deleteLater)
        dialog.path.setText(str(path))
        with patch.object(QMessageBox, "warning") as warning:
            dialog._start()
            self.wait_for(lambda: dialog.task is None)
            self.assertIn("Selected record disappeared.", warning.call_args.args[2])
        self.assertEqual(path.read_text(encoding="utf-8"), "before")

    def test_document_uses_saved_overrides_and_review_data(self):
        item = self.window._find_document_tree_item(self.application / "0000" / "one.pdf", self.model)
        path = self.application / "0000" / "one.pdf"
        store = self.window.metadata_store
        event = LifecycleEvent(None, "Other", "First", path, "Other")
        store.save_overrides(self.application, event, {
            "title": "Revised title", "author": "Reviewer", "date": "2025-02-03",
            "description": "Revised description",
        })
        store.save_status(self.application, "Reviewed", path)
        store.save_user_notes(self.application, path, "Checked")
        from PySide6.QtCore import QPersistentModelIndex
        result = self.window._metadata_export_record(
            QPersistentModelIndex(self.window.tree.indexFromItem(item)),
            tuple(field.internal_name for field in FIELDS),
        )
        self.assertEqual((result.title, result.author, result.record_date, result.description),
                         ("Revised title", "Reviewer", date(2025, 2, 3), "Revised description"))
        self.assertEqual((result.status, result.user_notes), ("Reviewed", "Checked"))

    def test_long_export_shows_progress_and_large_batch_stays_responsive(self):
        release = Event()
        path = self.root / "large.json"
        count = 1000
        dialog = MetadataExportDialog(count, lambda i, fields: ExportRecord(title=str(i)),
                                      (self.application,), self.window)
        self.addCleanup(dialog.deleteLater)
        dialog.path.setText(str(path))
        def delayed(*args, **kwargs):
            if not release.wait(5):
                raise TimeoutError("Test did not release export.")
            export_metadata(*args, **kwargs)
        with patch("metadata_export_ui.export_metadata", side_effect=delayed), \
             patch.object(QMessageBox, "information"):
            dialog.show()
            dialog._start()
            self.wait_for(lambda: not dialog.progress.isHidden())
            self.assertIsNotNone(dialog.task)
            release.set()
            self.wait_for(lambda: dialog.task is None)
        records = json.loads(path.read_text(encoding="utf-8"))["records"]
        self.assertEqual(len(records), count)
        self.assertEqual((records[0]["title"], records[-1]["title"]), ("0", "999"))


if __name__ == "__main__":
    unittest.main()
