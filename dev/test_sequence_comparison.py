import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_app import ApplicationLibraryPanel, EctdWindow
from hidden_records import HiddenVisibility, new_hidden_record
from sequence_comparison import (
    compare_file_inventories, compare_sequences, export_sequence_comparison,
    format_sequence_comparison, previous_sequence,
)
from sequence_comparison_ui import SequenceComparisonPane
from submission_model import DocumentNode, NodeMetadata, SectionNode, SubmissionModel, SubmissionSequence, load_submission
from test_document_lifecycle import leaf, write_sequence


class SequenceComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "application"
        self.root.mkdir()
        for number in ("0000", "0002"):
            (self.root / number / "m1" / "us").mkdir(parents=True)

    def write(self, sequence, name, content):
        path = self.root / sequence / "m1" / "us" / name
        path.write_bytes(content)
        return path

    def document(self, path, title="Document"):
        return DocumentNode(title, path, True, None, NodeMetadata())

    def model(self, old, new):
        previous = SubmissionSequence("0000", self.root / "0000", old)
        current = SubmissionSequence("0002", self.root / "0002", new)
        return SubmissionModel(self.root, "Application", "app", [current, previous]), previous, current

    def test_inventory_categories_hashes_and_cross_sequence_references(self):
        old_same = self.write("0000", "same.pdf", b"same")
        new_same = self.write("0002", "same.pdf", b"same")
        old_changed = self.write("0000", "changed.pdf", b"old!")
        new_changed = self.write("0002", "changed.pdf", b"new!")
        removed = self.write("0000", "removed.pdf", b"removed")
        added = self.write("0002", "added.pdf", b"added")
        cross = self.write("0000", "cross.pdf", b"cross")
        model, old, new = self.model(
            [SectionNode("Module", NodeMetadata(), [self.document(path) for path in
                         (old_same, old_changed, removed, cross)])],
            [self.document(path) for path in (new_same, new_changed, added, cross)],
        )
        report = compare_sequences(model, old, new)
        self.assertEqual(report.added, ("m1/us/added.pdf",))
        self.assertEqual(report.removed, ("m1/us/removed.pdf",))
        self.assertEqual(report.modified, ("m1/us/changed.pdf",))
        self.assertEqual(report.unchanged, ("m1/us/cross.pdf", "m1/us/same.pdf"))
        self.assertEqual(report.warnings, ())
        self.assertIs(previous_sequence(model, new), old)
        self.assertIsNone(previous_sequence(model, old))
        text = format_sequence_comparison(report)
        self.assertIn("Current Sequence: 0002", text)
        self.assertIn("Previous Sequence: 0000", text)
        self.assertIn("Unchanged Documents: 2", text)
        self.assertIn("~ m1/us/changed.pdf", text)

    def test_missing_unreferenced_ambiguous_and_hash_fallback(self):
        old_path = self.write("0000", "same.pdf", b"same")
        new_path = self.write("0002", "same.pdf", b"same")
        old_stat = old_path.stat()
        os.utime(new_path, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
        model, old, new = self.model(
            [self.document(old_path), self.document(self.root / "0000" / "missing.pdf")],
            [self.document(new_path), self.document(self.root / "0002" / "missing.pdf"),
             DocumentNode("delete", None, False, None, NodeMetadata(operation="delete"))],
        )
        with patch("sequence_comparison._signature", side_effect=PermissionError("blocked")):
            report = compare_sequences(model, old, new)
        self.assertEqual(report.unchanged, ())
        self.assertEqual(set(report.unverified), {"m1/us/same.pdf", "missing.pdf"})
        self.assertTrue(any("size and modification time" in item for item in report.warnings))
        self.assertTrue(any("delete" in item for item in report.warnings))
        model.sequences[0].nodes.append(self.document(old_path))
        with self.assertRaisesRegex(ValueError, "ambiguous indexed path"):
            compare_sequences(model, old, new)

    def test_fallback_different_mtime_and_size_difference(self):
        old = self.write("0000", "same.pdf", b"same")
        new = self.write("0002", "same.pdf", b"same")
        os.utime(new, ns=(new.stat().st_atime_ns, old.stat().st_mtime_ns + 5_000_000_000))
        with patch("sequence_comparison._signature", side_effect=PermissionError):
            result = compare_file_inventories({"a": ("a", old)}, {"a": ("a", new)})
        self.assertEqual(result[1], ["a"])
        self.assertIn("size and modification time", result[-1][0])
        new.write_bytes(b"longer")
        with patch("sequence_comparison._signature") as signature:
            result = compare_file_inventories({"a": ("a", old)}, {"a": ("a", new)})
        self.assertEqual(result[1], ["a"])
        signature.assert_not_called()

    def test_hidden_record_excludes_both_sides_without_false_changes(self):
        old_path = self.write("0000", "same.pdf", b"old")
        new_path = self.write("0002", "same.pdf", b"new")
        added = self.write("0002", "visible.pdf", b"visible")
        model, old, new = self.model([self.document(old_path)],
                                     [self.document(new_path), self.document(added)])
        hidden = new_hidden_record(self.root, "file", str(old_path.resolve()).casefold(),
                                   "same", "File", old_path)
        report = compare_sequences(model, old, new, visibility=HiddenVisibility(model, [hidden]))
        self.assertEqual(report.added, ("m1/us/visible.pdf",))
        self.assertEqual(report.removed, ())
        self.assertEqual(report.modified, ())
        self.assertTrue(any("excluded" in warning for warning in report.warnings))
        self.assertEqual(old_path.read_bytes(), b"old")

    def test_exports_are_escaped_and_source_roots_protected(self):
        added = self.write("0002", "<new>.pdf", b"hello") if os.name != "nt" else self.write("0002", "new.pdf", b"hello")
        model, old, new = self.model([], [
            self.document(added, "<title>"),
            DocumentNode("<unsafe>", None, False, None, NodeMetadata()),
        ])
        report = compare_sequences(model, old, new)
        destination = Path(self.temporary.name) / "report.html"
        export_sequence_comparison(report, destination, "html", [self.root])
        html = destination.read_text(encoding="utf-8")
        self.assertIn("Sequence Comparison", html)
        self.assertIn("&lt;unsafe&gt;", html)
        self.assertNotIn("<unsafe>", html)
        destination = Path(self.temporary.name) / "report.txt"
        export_sequence_comparison(report, destination, "txt", [self.root])
        self.assertEqual(destination.read_text(encoding="utf-8"), format_sequence_comparison(report))
        with self.assertRaises(ValueError):
            export_sequence_comparison(report, self.root / "report.txt", "txt", [self.root])
        self.assertFalse((self.root / "report.txt").exists())


class SequenceComparisonUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "application"
        self.root.mkdir()
        self.settings = QSettings(str(Path(self.temporary.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            self.window = EctdWindow(settings=self.settings)
        self.addCleanup(self.close_window)

    def close_window(self):
        while self.window.document_tabs.count():
            self.window._close_document_tab(0)
        self.window.close()
        self.window.deleteLater()
        QTest.qWait(100)

    def test_menu_opens_comparison_tab_and_close_menu_works(self):
        write_sequence(self.root, "0000", leaf("old", "new", "old.txt"))
        write_sequence(self.root, "0002", leaf("new", "new", "new.txt"))
        (self.root / "0000" / "old.txt").write_text("old", encoding="utf-8")
        (self.root / "0002" / "new.txt").write_text("new", encoding="utf-8")
        (self.root / "0002" / "unindexed.txt").write_text("not indexed", encoding="utf-8")
        source_snapshot = {path.relative_to(self.root): path.read_bytes()
                           for path in self.root.rglob("*") if path.is_file()}
        model = load_submission(self.root)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(model)
        state = self.window._loaded_applications[self.window._application_key(model)]
        items = [state.tree_item.child(i) for i in range(state.tree_item.childCount())]
        sequences = {item.data(0, Qt.ItemDataRole.UserRole).number: item for item in items
                     if isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)}
        first_menu = self.window._create_tree_context_menu(sequences["0000"])
        first_action = next(action for action in first_menu.actions()
                            if action.text() == "Compare to Previous Sequence")
        self.assertFalse(first_action.isEnabled())
        menu = self.window._create_tree_context_menu(sequences["0002"])
        action = next(action for action in menu.actions() if action.text() == "Compare to Previous Sequence")
        self.assertTrue(action.isEnabled())
        action.trigger()
        pane = self.window.document_tabs.currentWidget()
        self.assertIsInstance(pane, SequenceComparisonPane)
        deadline = time.monotonic() + 10
        while pane.report is None and not pane.status.text().startswith("Unable") and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertIsNotNone(pane.report, pane.status.text())
        self.assertTrue(pane.preview.isReadOnly())
        self.assertIn("+ new.txt", pane.preview.toPlainText())
        self.assertIn("- old.txt", pane.preview.toPlainText())
        self.assertNotIn("unindexed.txt", pane.preview.toPlainText())
        self.assertTrue(pane.txt_button.isEnabled())
        self.assertTrue(pane.html_button.isEnabled())
        for file_format, button in (("txt", pane.txt_button), ("html", pane.html_button)):
            destination = Path(self.temporary.name) / ("report." + file_format)
            with patch("sequence_comparison_ui.QFileDialog.getSaveFileName",
                       return_value=(str(destination), "")):
                button.click()
            self.assertIn("Sequence Comparison", destination.read_text(encoding="utf-8"))
        with patch("sequence_comparison_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "forbidden.txt"), "")), \
             patch("sequence_comparison_ui.QMessageBox.warning") as warning:
            pane.txt_button.click()
        warning.assert_called_once()
        self.assertFalse((self.root / "forbidden.txt").exists())
        self.assertEqual(source_snapshot, {
            path.relative_to(self.root): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        })
        index = self.window.document_tabs.indexOf(pane)
        tab_menu = self.window._create_document_tab_menu(index)
        close = next(action for action in tab_menu.actions() if action.text() == "Close")
        self.assertTrue(close.isEnabled())
        close.trigger()
        self.assertEqual(self.window.document_tabs.indexOf(pane), -1)


if __name__ == "__main__":
    unittest.main()
