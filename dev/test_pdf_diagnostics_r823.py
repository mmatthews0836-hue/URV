"""Focused R8.2.3 PDF diagnostics and Record Details metadata regressions."""

import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel

import metadata_cache
from correspondence import CorrespondenceService
from dataset_summary import human_size
from desktop_app import (
    ApplicationLibraryPanel, DocumentViewerPane, EctdWindow, QPdfDocument,
    RecordMetadataTask,
)
from metadata_cache import MetadataCache
from pdf_search import PdfDocumentProcessingError
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_document_lifecycle import leaf, write_sequence
from test_pdf_compatibility_r82 import (
    LockHolder, dispose_pane, encrypted_pdf, wait_until,
)
import pdf_search as pdf_search_module

app = QApplication.instance() or QApplication([])


def snapshot_files(root):
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }


def property_widget(window, name):
    for row in range(window.properties.rowCount()):
        label = window.properties.itemAt(row, QFormLayout.ItemRole.LabelRole)
        field = window.properties.itemAt(row, QFormLayout.ItemRole.FieldRole)
        if label is not None and label.widget().text() == name + ":":
            return field.widget()
    return None


def property_text(window, name):
    widget = property_widget(window, name)
    if isinstance(widget, QLabel):
        return widget.text()
    label = widget.findChild(QLabel) if widget is not None else None
    return label.text() if label is not None else None


def property_label(window, name):
    for row in range(window.properties.rowCount()):
        label = window.properties.itemAt(row, QFormLayout.ItemRole.LabelRole)
        if label is not None and label.widget().text() == name + ":":
            return label.widget()
    return None


class PdfDiagnosticsR823Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("license/tier", "professional")
        self.pane = DocumentViewerPane(settings=settings)
        self.addCleanup(dispose_pane, self.pane)

    def assert_message(self, expected):
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.message_page)
        self.assertEqual(self.pane.message_label.text(), expected)

    def test_valid_pdf_loads_and_source_is_unchanged(self):
        pdf = self.root / "valid.pdf"
        pdf.write_bytes(text_pdf("Page one", "Page two"))
        before = pdf.read_bytes(), pdf.stat().st_mtime_ns
        self.pane.set_document(pdf)
        self.assertTrue(wait_until(
            lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
            timeout=4.0,
        ))
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.pdf_view)
        self.assertEqual(self.pane.pdf_document.pageCount(), 2)
        self.assertEqual((pdf.read_bytes(), pdf.stat().st_mtime_ns), before)

    def test_missing_pdf_reports_missing_source(self):
        self.pane.set_document(self.root / "missing.pdf")
        self.assert_message(DocumentViewerPane.PDF_MISSING_MESSAGE)
        self.assertNotIn(str(self.root), self.pane.message_label.text())

    def test_inaccessible_pdf_reports_access_error_without_path_leak(self):
        pdf = self.root / "private-name.pdf"
        pdf.write_bytes(text_pdf("Protected access"))
        with patch("document_viewer.checked_file", side_effect=PermissionError("denied")):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_ACCESS_MESSAGE)
        self.assertNotIn("private-name", self.pane.message_label.text())
        self.assertNotIn("denied", self.pane.message_label.text())

    def test_oversized_pdf_reports_file_size_limit(self):
        pdf = self.root / "oversized.pdf"
        pdf.write_bytes(text_pdf("Oversized fixture"))
        before = snapshot_files(self.root)
        with patch("document_viewer.checked_file",
                   side_effect=pdf_search_module.InputLimitError(
                       "File exceeds the safe processing size limit.")):
            self.pane.set_document(pdf)
        self.assertEqual(self.pane.message_label.text(),
                         "This PDF exceeds URV's maximum supported file size of 512 MiB.")
        self.assertEqual(snapshot_files(self.root), before)

    def test_excessive_page_count_reports_page_limit(self):
        pdf = self.root / "many-pages.pdf"
        pdf.write_bytes(text_pdf("One", "Two"))
        with patch.object(pdf_search_module, "MAX_PDF_PAGES", 1):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_PAGE_COUNT_LIMIT_MESSAGE)
        self.assertNotIn("damaged", self.pane.message_label.text())

    def test_password_protected_pdf_reports_password(self):
        pdf = self.root / "encrypted.pdf"
        pdf.write_bytes(encrypted_pdf(text_pdf("Secret page"), "secret"))
        before = pdf.read_bytes(), pdf.stat().st_mtime_ns
        self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_PASSWORD_REQUIRED_MESSAGE)
        self.assertNotIn("damaged", self.pane.message_label.text())
        self.assertNotIn("secret", self.pane.message_label.text())
        self.assertEqual((pdf.read_bytes(), pdf.stat().st_mtime_ns), before)

    def test_corrupted_pdf_reports_invalid_structure(self):
        pdf = self.root / "corrupt.pdf"
        pdf.write_bytes(b"not a valid pdf")
        before = pdf.read_bytes(), pdf.stat().st_mtime_ns
        self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_INVALID_MESSAGE)
        self.assertNotIn("unsupported", self.pane.message_label.text().casefold())
        self.assertEqual((pdf.read_bytes(), pdf.stat().st_mtime_ns), before)

    def test_temporary_pdfium_busy_is_not_corruption(self):
        pdf = self.root / "busy.pdf"
        pdf.write_bytes(text_pdf("Busy fixture"))
        holder = LockHolder()
        self.addCleanup(holder.finish)
        holder.start()
        with patch.object(DocumentViewerPane, "PDF_PREVIEW_BUSY_TIMEOUT_SECONDS", 0.15), \
                patch.object(DocumentViewerPane, "PDF_PREVIEW_BUSY_RETRY_MS", 20):
            self.pane.set_document(pdf)
            self.assertTrue(wait_until(
                lambda: self.pane.message_label.text()
                == DocumentViewerPane.PDF_BUSY_MESSAGE,
                timeout=1.5,
            ), self.pane.message_label.text())
        self.assert_message(DocumentViewerPane.PDF_BUSY_MESSAGE)
        self.assertNotIn("damaged", self.pane.message_label.text())
        holder.finish()

    def test_unsupported_pdf_feature_reports_unsupported(self):
        pdf = self.root / "security.pdf"
        pdf.write_bytes(text_pdf("Unsupported security"))
        with patch("document_viewer.inspect_pdf_structure",
                   side_effect=PdfDocumentProcessingError(
                       "PDF structure could not be read.",
                       reason="pdfium_unsupported_security", backend="pdfium")):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_UNSUPPORTED_MESSAGE)

    def test_unknown_inspection_failure_reports_unknown_without_leaking(self):
        pdf = self.root / "unknown.pdf"
        pdf.write_bytes(text_pdf("Unknown failure"))
        with patch("document_viewer.inspect_pdf_structure",
                   side_effect=RuntimeError("confidential detail")):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_UNKNOWN_MESSAGE)
        self.assertNotIn("confidential", self.pane.message_label.text())
        self.assertNotIn(str(self.root), self.pane.message_label.text())

    def test_qt_pdf_loading_failure_reports_invalid_and_unknown(self):
        pdf = self.root / "qt-load.pdf"
        pdf.write_bytes(text_pdf("Qt load fixture"))
        with patch.object(self.pane.pdf_document, "load",
                          return_value=QPdfDocument.Error.InvalidFileFormat):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_INVALID_MESSAGE)
        with patch.object(self.pane.pdf_document, "load",
                          side_effect=RuntimeError("qt internal detail")):
            self.pane.set_document(pdf)
        self.assert_message(DocumentViewerPane.PDF_UNKNOWN_MESSAGE)
        self.assertNotIn("internal detail", self.pane.message_label.text())

    def test_recovery_after_failed_preview(self):
        missing = self.root / "missing.pdf"
        valid = self.root / "recover.pdf"
        valid.write_bytes(text_pdf("Recovered one", "Recovered two"))
        corrupt = self.root / "corrupt-recover.pdf"
        corrupt.write_bytes(b"bad pdf")
        self.pane.set_document(missing)
        self.assert_message(DocumentViewerPane.PDF_MISSING_MESSAGE)
        self.pane.set_document(corrupt)
        self.assert_message(DocumentViewerPane.PDF_INVALID_MESSAGE)
        self.pane.set_document(valid)
        self.assertTrue(wait_until(
            lambda: self.pane.pdf_document.status() == QPdfDocument.Status.Ready,
            timeout=4.0,
        ))
        self.assertIs(self.pane.viewer_stack.currentWidget(), self.pane.pdf_view)
        self.assertEqual(self.pane.pdf_document.pageCount(), 2)


class RecordDetailsR823Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "nda123456"
        self.root.mkdir()
        names = [
            ("small", "small.txt", "Small TXT"),
            ("empty", "empty.txt", "Empty TXT"),
            ("large", "large.txt", "Large TXT"),
            ("one", "one.pdf", "One PDF"),
            ("three", "three.pdf", "Three PDF"),
            ("encrypted", "encrypted.pdf", "Encrypted PDF"),
            ("corrupt", "corrupt.pdf", "Corrupt PDF"),
            ("missing", "missing.pdf", "Missing PDF"),
        ]
        write_sequence(
            self.root, "0000",
            m2="".join(leaf(ident, "new", name, title=title) for ident, name, title in names),
        )
        sequence = self.root / "0000"
        files = {
            "small": sequence / "small.txt",
            "empty": sequence / "empty.txt",
            "large": sequence / "large.txt",
            "one": sequence / "one.pdf",
            "three": sequence / "three.pdf",
            "encrypted": sequence / "encrypted.pdf",
            "corrupt": sequence / "corrupt.pdf",
            "missing": sequence / "missing.pdf",
        }
        files["small"].write_bytes(b"abc")
        files["empty"].write_bytes(b"")
        files["large"].write_bytes(b"x" * (2 * 1024 * 1024 + 5))
        files["one"].write_bytes(text_pdf("One page"))
        files["three"].write_bytes(text_pdf("Page one", "Page two", "Page three"))
        files["encrypted"].write_bytes(encrypted_pdf(text_pdf("Encrypted"), "secret"))
        files["corrupt"].write_bytes(b"not a valid pdf")
        self.files = files
        self.model = load_submission(self.root)
        self.settings = QSettings(str(self.base / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        for target in ("scan",):
            patcher = patch.object(ApplicationLibraryPanel, target)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target in ("_schedule_document_index", "_start_summary_refresh"):
            patcher = patch.object(EctdWindow, target)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = EctdWindow(settings=self.settings)
        self.addCleanup(self.close_window)
        self.window._load_library_application(self.model)

    def close_window(self):
        if hasattr(self, "window") and self.window is not None:
            wait_until(lambda: not self.window._record_metadata_tasks, timeout=5.0)
            self.window.close()
            self.window.deleteLater()
            QTest.qWait(30)

    def select(self, key):
        path = self.files[key]
        item = self.window._find_document_tree_item(path, self.model)
        self.assertIsNotNone(item, path)
        self.window.tree.setCurrentItem(item)
        QApplication.processEvents()
        return item

    def wait_metadata(self, timeout=4.0):
        self.assertTrue(wait_until(
            lambda: not self.window._record_metadata_tasks, timeout=timeout
        ), "metadata task did not finish")
        QApplication.processEvents()

    def test_file_size_small_large_empty_and_tooltip(self):
        self.select("small")
        self.assertEqual(property_text(self.window, "File Size"), "3 bytes")
        self.assertEqual(property_widget(self.window, "File Size").toolTip(), "3 bytes")
        self.assertEqual(property_text(self.window, "Page Count"), "Not applicable")
        self.select("large")
        self.assertEqual(property_text(self.window, "File Size"), "2.0 MB")
        self.assertEqual(property_widget(self.window, "File Size").toolTip(),
                         str(2 * 1024 * 1024 + 5) + " bytes")
        self.select("empty")
        self.assertEqual(property_text(self.window, "File Size"), "0 bytes")
        self.assertEqual(property_text(self.window, "Page Count"), "Not applicable")
        self.assertEqual(property_widget(self.window, "File Size").toolTip(), "0 bytes")

    def test_file_size_formatting_units_and_inaccessible_files(self):
        size_text, size = EctdWindow._record_file_size_details(
            None, 0
        )
        self.assertEqual((size_text, size), ("0 bytes", 0))
        size_text, size = EctdWindow._record_file_size_details(
            None, 1024
        )
        self.assertEqual((size_text, size), ("1.0 KB", 1024))
        fake = SimpleNamespace(
            is_dir=lambda: False, is_file=lambda: True,
            stat=lambda: SimpleNamespace(st_size=3 * 1024 ** 3),
        )
        with patch("desktop_app.local_path", return_value=fake):
            self.assertEqual(
                EctdWindow._record_file_size_details(Path("large.bin"), None),
                ("3.0 GB", 3 * 1024 ** 3),
            )
        with patch("desktop_app.local_path", side_effect=PermissionError("denied")):
            self.assertEqual(
                EctdWindow._record_file_size_details(
                    self.files["small"], None
                ),
                ("Unable to determine", None),
            )
            self.assertEqual(
                EctdWindow._record_page_count_details(
                    self.files["one"], None, None
                ),
                "Unable to determine",
            )
        self.assertEqual(
            EctdWindow._record_page_count_details(
                self.files["small"], None, 7
            ),
            "Not applicable",
        )

    def test_record_details_field_order_and_notes_preserved(self):
        self.select("small")
        labels = [
            self.window.properties.itemAt(row, QFormLayout.ItemRole.LabelRole).widget().text()
            for row in range(self.window.properties.rowCount())
            if self.window.properties.itemAt(
                row, QFormLayout.ItemRole.LabelRole
            ) is not None
        ]
        self.assertEqual(labels[:5], [
            "Title:", "File Format:", "File Size:", "Page Count:", "Status:",
        ])
        self.assertIn("User Notes:", labels)
        before = self.window.metadata_store.get_user_notes(
            self.root, self.files["small"], None
        )
        self.assertEqual(before, "")

    def test_pdf_page_counts_and_preserved_source_files(self):
        before = snapshot_files(self.root)
        self.select("one")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "File Size"),
                         human_size(len(self.files["one"].read_bytes())))
        self.assertEqual(property_text(self.window, "Page Count"), "1")
        self.select("three")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "3")
        self.select("encrypted")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "Unable to determine")
        self.assertNotEqual(property_text(self.window, "Page Count"), "0")
        self.select("corrupt")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "Unable to determine")
        self.assertNotEqual(property_text(self.window, "Page Count"), "0")
        self.assertEqual(snapshot_files(self.root), before)

    def test_missing_file_and_non_pdf_record_details(self):
        self.select("missing")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "File Size"), "Unable to determine")
        self.assertEqual(property_text(self.window, "Page Count"), "Unable to determine")
        self.select("small")
        self.assertEqual(property_text(self.window, "Page Count"), "Not applicable")
        self.assertEqual(property_text(self.window, "File Size"), "3 bytes")

    def test_rapid_record_switching_ignores_late_older_result(self):
        original = CorrespondenceService._read_source_event

        def delayed_metadata(path, *, metadata_only=False):
            if Path(path) == self.files["one"]:
                time.sleep(0.25)
            return original(path, metadata_only=metadata_only)

        with patch.object(CorrespondenceService, "_read_source_event",
                          new=staticmethod(delayed_metadata)):
            self.select("one")
            self.select("three")
            self.wait_metadata()
            self.assertEqual(property_text(self.window, "Page Count"), "3")
            self.select("small")
            self.wait_metadata()
            self.assertEqual(property_text(self.window, "Page Count"), "Not applicable")
            self.select("three")
            self.wait_metadata()
            QTest.qWait(350)
            self.assertEqual(property_text(self.window, "Page Count"), "3")
            self.assertEqual(property_text(self.window, "File Format"), "PDF")

    def test_metadata_cache_reuse_and_invalidation(self):
        calls = []
        original = CorrespondenceService._read_source_event

        def counting_metadata(path, *, metadata_only=False):
            if Path(path) == self.files["three"]:
                calls.append(Path(path))
            return original(path, metadata_only=metadata_only)

        with patch.object(CorrespondenceService, "_read_source_event",
                          new=staticmethod(counting_metadata)):
            self.select("three")
            self.wait_metadata()
            self.assertEqual(property_text(self.window, "Page Count"), "3")
            self.assertEqual(len(calls), 1)
            self.select("small")
            self.wait_metadata()
            self.select("three")
            self.assertEqual(property_text(self.window, "Page Count"), "3")
            self.wait_metadata()
            self.assertEqual(len(calls), 1)
        self.select("one")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "1")
        old_size = property_text(self.window, "File Size")
        self.files["one"].write_bytes(text_pdf("Updated one", "Updated two"))
        stat = self.files["one"].stat()
        os.utime(self.files["one"], ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        self.select("small")
        self.wait_metadata()
        self.select("one")
        self.wait_metadata()
        self.assertNotEqual(property_text(self.window, "File Size"), old_size)
        self.assertEqual(property_text(self.window, "Page Count"), "2")

    def test_stale_async_result_does_not_overwrite_newer_selection(self):
        self.select("three")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "3")
        stamp = self.window._record_file_stamp(self.files["one"], self.root)
        stale_task = RecordMetadataTask(self.files["one"], self.root, stamp)
        stale_event = self.window._sequence_lifecycle_event(
            self.root, next(
                sequence for sequence in self.model.sequences if sequence.number == "0000"
            )
        )
        stale_event.pdf_page_count = 99
        self.window._record_metadata_loaded(stale_task, stale_event, "")
        QApplication.processEvents()
        self.assertEqual(property_text(self.window, "Page Count"), "3")
        self.assertNotEqual(property_text(self.window, "Page Count"), "99")

    def test_late_metadata_for_changed_file_refreshes_current_record(self):
        self.select("one")
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "1")
        old_stamp = self.window._record_file_stamp(self.files["one"], self.root)
        self.files["one"].write_bytes(text_pdf("Changed one", "Changed two"))
        stat = self.files["one"].stat()
        os.utime(self.files["one"], ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        current = self.window.tree.currentItem()
        old_event = self.window._record_metadata_cache.get(
            (self.root.absolute(), self.files["one"].absolute())
        )
        stale_event = old_event[1] if old_event is not None else None
        if stale_event is None:
            stale_event = self.window._sequence_lifecycle_event(self.root, self.model.sequences[0])
        stale_event.pdf_page_count = 1
        stale_task = RecordMetadataTask(self.files["one"], self.root.absolute(), old_stamp)
        self.window._record_metadata_loaded(stale_task, stale_event, "")
        QApplication.processEvents()
        self.assertIs(self.window.tree.currentItem(), current)
        self.wait_metadata()
        self.assertEqual(property_text(self.window, "Page Count"), "2")


class EstarDetectionCacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.settings = QSettings(str(self.base / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.source_root = self.base / "nda123456"
        self.source_root.mkdir()
        self.pdf = self.source_root / "document.pdf"
        self.pdf.write_bytes(b"%PDF-1.7 detection fixture one")

    def open_cache(self):
        return MetadataCache(self.settings, (self.source_root,))

    def test_detection_cache_reuse_touch_corruption_and_version_change(self):
        with self.open_cache() as cache:
            detected, fingerprint = cache.read_detection(self.pdf)
            self.assertIsNone(detected)
            self.assertIsInstance(fingerprint[0], str)
            cache.write_detection(self.pdf, True, fingerprint)
        with self.open_cache() as cache:
            detected, stored = cache.read_detection(self.pdf)
            self.assertIs(detected, True)
            self.assertEqual(stored, fingerprint)
        original = self.pdf.stat()
        touched_mtime = original.st_mtime_ns + 1_000_000_000
        os.utime(self.pdf, ns=(original.st_atime_ns, touched_mtime))
        with self.open_cache() as cache:
            detected, touched = cache.read_detection(self.pdf)
            self.assertIs(detected, True)
            self.assertEqual(touched[0], fingerprint[0])
            self.assertEqual(touched[2], touched_mtime)
            cache.connection.execute("UPDATE detections SET detected=7")
            cache.connection.commit()
        with self.open_cache() as cache:
            detected, corrupted = cache.read_detection(self.pdf)
            self.assertIsNone(detected)
            self.assertEqual(corrupted, touched)
            cache.write_detection(self.pdf, False, corrupted)
            self.assertIs(cache.read_detection(self.pdf)[0], False)
        with patch.object(metadata_cache, "_parser_version", return_value="other-parser-version"):
            with self.open_cache() as cache:
                detected, _current = cache.read_detection(self.pdf)
                self.assertIsNone(detected)

    def test_connection_closes_on_normal_and_error_exit(self):
        with self.open_cache() as cache:
            _detected, fingerprint = cache.read_detection(self.pdf)
            cache.write_detection(self.pdf, True, fingerprint)
        self.assertIsNone(cache.connection)
        with self.assertRaises(RuntimeError):
            with self.open_cache() as failing:
                failing.connection.execute("UPDATE detections SET detected=0")
                raise RuntimeError("stop")
        self.assertIsNone(failing.connection)
        with self.open_cache() as cache:
            detected, _fingerprint = cache.read_detection(self.pdf)
            self.assertIs(detected, True)
        self.assertIsNone(cache.connection)

    def test_detection_cache_rejects_same_size_same_timestamp_replacement(self):
        original = self.pdf.stat()
        with self.open_cache() as cache:
            _detected, fingerprint = cache.read_detection(self.pdf)
            cache.write_detection(self.pdf, True, fingerprint)
        replacement = b"%PDF-1.7 detection fixture two"
        self.assertEqual(len(replacement), len(self.pdf.read_bytes()))
        self.pdf.write_bytes(replacement)
        os.utime(self.pdf, ns=(original.st_atime_ns, original.st_mtime_ns))
        current = self.pdf.stat()
        self.assertEqual(current.st_size, original.st_size)
        self.assertEqual(current.st_mtime_ns, original.st_mtime_ns)
        with self.open_cache() as cache:
            detected, changed = cache.read_detection(self.pdf)
            self.assertIsNone(detected)
            self.assertNotEqual(changed[0], fingerprint[0])
            cache.write_detection(self.pdf, True, fingerprint)
            self.assertIsNone(cache.read_detection(self.pdf)[0])
            cache.write_detection(self.pdf, False, changed)
        with self.open_cache() as cache:
            self.assertIs(cache.read_detection(self.pdf)[0], False)
        missing = self.source_root / "missing.pdf"
        with self.open_cache() as cache:
            self.assertEqual(cache.read_detection(missing), (None, None))
            cache.write_detection(missing, True, changed)
            row = cache.connection.execute(
                "SELECT detected FROM detections WHERE key=?",
                (metadata_cache._detection_key(missing),),
            ).fetchone()
            self.assertIsNone(row)


if __name__ == "__main__":
    unittest.main()
