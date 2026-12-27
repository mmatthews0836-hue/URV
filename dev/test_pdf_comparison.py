"""Focused R6.1 validation for read-only PDF comparison."""

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QAbstractItemView, QMessageBox

from desktop_app import ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem
from pdf_comparison import (
    MAX_EXTRACTED_BYTES, MAX_SECTIONS, NO_TEXT, PdfComparison, PdfText,
    compare_pdfs, export_pdf_comparison, extract_pdf, format_pdf_comparison,
)
from pdf_comparison_ui import PdfComparisonPane
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_correspondence_scanning import set_mtime
from test_document_lifecycle import leaf, write_sequence
from test_indexed_pdf_inspection import encrypted_pdf


def with_metadata(data: bytes, **metadata: str) -> bytes:
    reader = PdfReader(io.BytesIO(data))
    writer = PdfWriter(clone_from=reader)
    writer.add_metadata({"/" + key: value for key, value in metadata.items()})
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def snapshot(paths):
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in paths
    }


class PdfExtractionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.plain = self.root / "plain.pdf"
        self.plain.write_bytes(text_pdf("Page one line one\nPage one line two",
                                        "", "Page three text"))
        self.blank = self.root / "blank.pdf"
        self.blank.write_bytes(text_pdf(""))
        self.corrupt = self.root / "corrupt.pdf"
        self.corrupt.write_bytes(b"not a pdf")
        self.encrypted = self.root / "encrypted.pdf"
        self.encrypted.write_bytes(encrypted_pdf(text_pdf("Secret"), "password"))
        self.unicode_pdf = self.root / "unicode.pdf"
        self.unicode_pdf.write_bytes(text_pdf(
            "Caf\u00e9 \u2014 \u201cquoted\u201d \u00a9 2026"))
        self.sources = [self.plain, self.blank, self.corrupt,
                        self.encrypted, self.unicode_pdf]

    def test_extraction_page_order_boundaries_blank_pages_and_lines(self):
        before = snapshot(self.sources)
        extracted = extract_pdf(self.plain)
        self.assertEqual(extracted.pages, 3)
        self.assertEqual([section.page for section in extracted.sections], [1, 3])
        self.assertEqual(extracted.empty_pages, (2,))
        self.assertIn("Page one line one", extracted.sections[0].text)
        self.assertIn("Page three text", extracted.sections[1].text)
        self.assertEqual(extracted.sections[0].lines,
                         ("Page one line one", "Page one line two"))
        self.assertEqual(extracted.sections[0].heading, None)
        self.assertEqual(snapshot(self.sources), before)

    def test_image_only_and_blank_pdf_have_no_extractable_text(self):
        extracted = extract_pdf(self.blank)
        self.assertEqual(extracted.pages, 1)
        self.assertEqual(extracted.sections, [])
        self.assertEqual(extracted.empty_pages, (1,))

    def test_missing_corrupt_and_encrypted_pdfs_fail_cleanly(self):
        missing = self.root / "missing.pdf"
        with self.assertRaises(OSError):
            extract_pdf(missing)
        with self.assertRaises((ValueError, RuntimeError)):
            extract_pdf(self.corrupt)
        with self.assertRaises((ValueError, RuntimeError)):
            extract_pdf(self.encrypted)

    def test_unusual_characters_are_extracted_and_compared(self):
        extracted = extract_pdf(self.unicode_pdf)
        self.assertEqual(extracted.sections[0].text,
                         "Caf\u00e9 \u2014 \u201cquoted\u201d \u00a9 2026")
        changed = self.root / "unicode_changed.pdf"
        changed.write_bytes(text_pdf(
            "Caf\u00e9 \u2014 \u201cother\u201d \u00a9 2026"))
        report = compare_pdfs(self.unicode_pdf, changed)
        self.assertEqual([change.kind for change in report.changes], ["modified"])
        self.assertIn("\u201cquoted\u201d", report.changes[0].old.text)
        self.assertIn("\u201cother\u201d", report.changes[0].new.text)

    def test_extraction_and_comparison_limits_are_enforced(self):
        two_pages = self.root / "two.pdf"
        two_pages.write_bytes(text_pdf("First", "Second"))
        with patch("pdf_comparison.MAX_PDF_PAGES", 1):
            with self.assertRaisesRegex(ValueError, "page-count limit"):
                extract_pdf(two_pages)
        with patch("pdf_comparison.MAX_SECTIONS", 1):
            with self.assertRaisesRegex(ValueError, "too many text sections"):
                extract_pdf(two_pages)
        with patch("pdf_comparison.MAX_EXTRACTED_BYTES", 3):
            with self.assertRaisesRegex(ValueError, "comparison size limit"):
                extract_pdf(two_pages)


class PdfComparisonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.older = self.root / "older.pdf"
        self.newer = self.root / "newer.pdf"

    def test_identical_content_and_different_metadata_are_not_changes(self):
        self.older.write_bytes(text_pdf("Same text", "Second page"))
        self.newer.write_bytes(with_metadata(
            text_pdf("Same text", "Second page"), Title="New title",
            Author="Other author"))
        before = snapshot([self.older, self.newer])
        report = compare_pdfs(self.older, self.newer)
        self.assertEqual(report.changes, ())
        self.assertEqual(report.unchanged, 2)
        self.assertEqual(report.warnings, ())
        self.assertEqual((report.old_pages, report.new_pages), (2, 2))
        text = format_pdf_comparison(report)
        self.assertIn("No text changes detected.", text)
        self.assertIn("Added Sections: 0", text)
        self.assertIn("Formatting, images and scanned text are not compared.", text)
        self.assertEqual(snapshot([self.older, self.newer]), before)

    def test_modified_added_and_removed_text_with_page_locations(self):
        self.older.write_bytes(text_pdf("Alpha beta\nGamma delta", "Second page old"))
        self.newer.write_bytes(text_pdf(
            "Alpha gamma\nGamma delta", "Second page old", "Third page new"))
        report = compare_pdfs(self.older, self.newer)
        kinds = [change.kind for change in report.changes]
        self.assertEqual(kinds.count("modified"), 1)
        self.assertEqual(kinds.count("added"), 1)
        modified = next(change for change in report.changes if change.kind == "modified")
        self.assertEqual((modified.old.page, modified.new.page), (1, 1))
        added = next(change for change in report.changes if change.kind == "added")
        self.assertIsNone(added.old)
        self.assertEqual(added.new.page, 3)
        self.assertIn("Third page new", added.new.text)
        text = format_pdf_comparison(report)
        self.assertIn("- Alpha beta", text)
        self.assertIn("+ Alpha gamma", text)
        self.assertIn("Old Page: 1", text)
        self.assertIn("New Page: 3", text)

        reverse_older = self.root / "reverse_older.pdf"
        reverse_newer = self.root / "reverse_newer.pdf"
        reverse_older.write_bytes(text_pdf("Keep", "Removed page"))
        reverse_newer.write_bytes(text_pdf("Keep"))
        removed = compare_pdfs(reverse_older, reverse_newer)
        self.assertEqual([change.kind for change in removed.changes], ["removed"])
        self.assertEqual(removed.changes[0].old.page, 2)
        self.assertIn("Removed Sections: 1", format_pdf_comparison(removed))

    def test_reordered_pages_are_reported_as_changes(self):
        self.older.write_bytes(text_pdf("First page", "Second page"))
        self.newer.write_bytes(text_pdf("Second page", "First page"))
        report = compare_pdfs(self.older, self.newer)
        # Comparison is text-sequence based. Matching one moved section as
        # unchanged still reports the other moved section as added and removed.
        self.assertEqual(report.unchanged, 1)
        self.assertEqual(sorted(change.kind for change in report.changes),
                         ["added", "removed"])
        added = next(change for change in report.changes if change.kind == "added")
        removed = next(change for change in report.changes if change.kind == "removed")
        self.assertEqual((removed.old.text, removed.old.page), ("Second page", 2))
        self.assertEqual((added.new.text, added.new.page), ("Second page", 1))

    def test_no_text_and_blank_page_warnings(self):
        blank = self.root / "blank.pdf"
        blank.write_bytes(text_pdf(""))
        text = self.root / "text.pdf"
        text.write_bytes(text_pdf("Text page"))
        with self.assertRaisesRegex(ValueError, NO_TEXT):
            compare_pdfs(blank, text)
        with self.assertRaisesRegex(ValueError, NO_TEXT):
            compare_pdfs(blank, blank)

        older = self.root / "blank_middle_old.pdf"
        older.write_bytes(text_pdf("Page one", "", "Page three"))
        newer = self.root / "blank_middle_new.pdf"
        newer.write_bytes(text_pdf("Page one", "Inserted page", "Page three"))
        report = compare_pdfs(older, newer)
        self.assertTrue(any(
            "Older document: no extractable text on page(s) 2" in warning
            for warning in report.warnings))
        self.assertEqual([change.kind for change in report.changes], ["added"])
        self.assertEqual(report.changes[0].new.page, 2)
        self.assertIn("WARNINGS", format_pdf_comparison(report))

    def test_missing_corrupt_and_encrypted_pdfs_report_errors_and_preserve_sources(self):
        good = self.root / "good.pdf"
        good.write_bytes(text_pdf("Reference text"))
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Secret"), "password"))
        missing = self.root / "missing.pdf"
        sources = [good, corrupt, encrypted]
        before = snapshot(sources)
        with self.assertRaises(OSError):
            compare_pdfs(good, missing)
        with self.assertRaises((ValueError, RuntimeError)):
            compare_pdfs(good, corrupt)
        with self.assertRaises((ValueError, RuntimeError)):
            compare_pdfs(good, encrypted)
        self.assertEqual(snapshot(sources), before)


class PdfComparisonWorkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.older = self.root / "older.pdf"
        self.older.write_bytes(text_pdf("Alpha beta\nShared line"))
        self.newer = self.root / "newer.pdf"
        self.newer.write_bytes(text_pdf("Alpha gamma\nShared line"))

    def worker(self, payload: object, timeout: int = 60):
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")),
             "--pdf-comparison-worker"],
            input=json.dumps(payload), capture_output=True, text=True,
            timeout=timeout,
        )

    def test_worker_serialization_progress_free_report_and_unchanged_sources(self):
        before = snapshot([self.older, self.newer])
        result = self.worker({"older": str(self.older), "newer": str(self.newer)})
        self.assertEqual(result.returncode, 0, result.stderr)
        message = json.loads(result.stdout)
        self.assertEqual(set(message), {"report"})
        self.assertIn("Document Comparison", message["report"])
        self.assertIn("Alpha beta", message["report"])
        self.assertIn("Alpha gamma", message["report"])
        self.assertIn("Modified Sections: 1", message["report"])
        self.assertEqual(snapshot([self.older, self.newer]), before)

    def test_worker_returns_structured_errors_for_invalid_inputs(self):
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Secret"), "password"))
        missing = self.root / "missing.pdf"
        cases = [
            {},
            {"older": str(self.older)},
            {"older": str(self.older), "newer": str(missing)},
            {"older": str(self.older), "newer": str(corrupt)},
            {"older": str(self.older), "newer": str(encrypted)},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                result = self.worker(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                message = json.loads(result.stdout)
                self.assertIn("error", message)
                self.assertIsInstance(message["error"], str)
                self.assertTrue(message["error"])
                self.assertNotIn("Traceback", result.stderr)

    def test_exports_escape_html_and_protect_source_roots(self):
        report = format_pdf_comparison(compare_pdfs(self.older, self.newer))
        text_report = report + "\n<unsafe> & text\n"
        destination = self.root / "report.html"
        export_pdf_comparison(text_report, destination, "html", [self.older])
        content = destination.read_text(encoding="utf-8")
        self.assertIn("&lt;unsafe&gt; &amp; text", content)
        self.assertNotIn("<unsafe>", content)
        txt = self.root / "report.txt"
        export_pdf_comparison(text_report, txt, "txt", [self.older])
        self.assertEqual(txt.read_text(encoding="utf-8"), text_report)
        with self.assertRaises(ValueError):
            export_pdf_comparison(report, self.root / "bad.pdf", "pdf", [])
        blocked = self.root / "protected.txt"
        with self.assertRaises(ValueError):
            export_pdf_comparison(report, blocked, "txt", [self.root])
        self.assertFalse(blocked.exists())


class PdfComparisonUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = QSettings(str(self.root / "settings.ini"),
                                  QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            while window.document_tabs.count():
                window._close_document_tab(0)
            window.close()
            window.deleteLater()
        QTest.qWait(50)

    def window(self):
        window = EctdWindow(settings=self.settings)
        self.windows.append(window)
        return window

    def wait(self, condition, message="Timed out", timeout=15000):
        waited = 0
        while waited < timeout:
            if condition():
                return
            QTest.qWait(20)
            waited += 20
        self.fail(message)

    def make_pane(self, older, newer):
        pane = PdfComparisonPane(older, newer, lambda: [])

        def dispose():
            pane.cancel()
            pane.close()
            pane.deleteLater()
            QApplication.processEvents()

        self.addCleanup(dispose)
        return pane

    def test_comparison_pane_worker_display_search_export_and_cancel(self):
        older = self.root / "older.pdf"
        older.write_bytes(text_pdf("Alpha beta\nShared line"))
        newer = self.root / "newer.pdf"
        newer.write_bytes(text_pdf("Alpha gamma\nShared line"))
        before = snapshot([older, newer])
        protected = [self.root / "protected"]
        protected[0].mkdir()
        pane = PdfComparisonPane(older, newer, lambda: protected)

        def dispose():
            pane.cancel()
            pane.close()
            pane.deleteLater()
            QApplication.processEvents()

        self.addCleanup(dispose)
        self.wait(lambda: pane.report is not None or pane.status.text() !=
                  "Comparing PDF text...", "Comparison did not finish")
        self.assertIsNotNone(pane.report, pane.status.text())
        self.assertEqual(pane.status.text(),
                         "Comparison complete. Review any warnings in the report.")
        self.assertTrue(pane.preview.isReadOnly())
        self.assertIn("Document Comparison", pane.preview.toPlainText())
        self.assertIn("- Alpha beta", pane.preview.toPlainText())
        self.assertTrue(pane.txt_button.isEnabled())
        self.assertTrue(pane.html_button.isEnabled())
        pane.search_field.setText("SUMMARY")
        pane._find_next()
        self.assertIn(pane.search_status.text(), {"Match found.", "Search wrapped."})
        pane._find_previous()
        self.assertIn(pane.search_status.text(), {"Match found.", "Search wrapped."})
        pane.search_field.setText("does-not-exist")
        pane._find_next()
        self.assertIn(pane.search_status.text(), {"No matches found.", "Search wrapped."})
        pane.search_field.setText("")
        pane._find_next()
        self.assertEqual(pane.search_status.text(), "Enter text to search.")

        for file_format, button in (("txt", pane.txt_button), ("html", pane.html_button)):
            destination = self.root / ("report." + file_format)
            with patch("pdf_comparison_ui.QFileDialog.getSaveFileName",
                       return_value=(str(destination), "")):
                button.click()
            self.assertIn("Alpha beta",
                          destination.read_text(encoding="utf-8"))
        with patch("pdf_comparison_ui.QFileDialog.getSaveFileName",
                   return_value=(str(protected[0] / "blocked.txt"), "")), \
             patch("pdf_comparison_ui.QMessageBox.warning") as warning:
            pane.txt_button.click()
        warning.assert_called_once()
        self.assertFalse((protected[0] / "blocked.txt").exists())
        self.assertEqual(snapshot([older, newer]), before)
        pane.cancel()
        self.assertTrue(pane._finished)

    def test_comparison_pane_reports_worker_errors_and_disables_export(self):
        older = self.root / "older.pdf"
        older.write_bytes(text_pdf("Alpha beta"))
        corrupt = self.root / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = self.root / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Secret"), "password"))
        missing = self.root / "missing.pdf"
        for newer in (corrupt, encrypted, missing):
            with self.subTest(newer=newer.name):
                pane = self.make_pane(older, newer)
                self.wait(lambda: pane._finished, "Error was not reported")
                self.assertIsNone(pane.report)
                self.assertTrue(pane.status.text())
                self.assertNotEqual(pane.status.text(), "Comparing PDF text...")
                self.assertFalse(pane.txt_button.isEnabled())
                self.assertFalse(pane.html_button.isEnabled())
                pane.cancel()

    def test_window_pdf_comparison_action_and_order_selection(self):
        older = self.root / "older.pdf"
        older.write_bytes(text_pdf("Alpha beta"))
        newer = self.root / "newer.pdf"
        newer.write_bytes(text_pdf("Alpha beta", "Added page"))
        before = snapshot([older, newer])
        window = self.window()
        with patch("desktop_app.QInputDialog.getItem",
                   return_value=(str(older), True)):
            window._choose_pdf_order(older, newer)
        pane = window.document_tabs.widget(window.document_tabs.count() - 1)
        self.assertIsInstance(pane, PdfComparisonPane)
        self.wait(lambda: pane.report is not None, pane.status.text())
        self.assertIn("Added Sections: 1", pane.report)
        self.assertIn("New Page: 2", pane.report)
        self.assertEqual(snapshot([older, newer]), before)

        count = window.document_tabs.count()
        with patch("desktop_app.QInputDialog.getItem", return_value=("not-a-pdf", True)), \
             patch.object(QMessageBox, "warning") as warning:
            window._choose_pdf_order(older, newer)
        warning.assert_called_once()
        self.assertEqual(window.document_tabs.count(), count)

    def test_context_menu_lists_pdf_comparison_actions_and_uses_selection(self):
        application = self.root / "nda123456"
        write_sequence(application, "0000", leaf("doc", "new", "doc.txt"))
        (application / "0000" / "doc.txt").write_text("Indexed", encoding="utf-8")
        content = self.root / "documents"
        content.mkdir()
        first = content / "first.pdf"
        first.write_bytes(text_pdf("Document one"))
        second = content / "second.pdf"
        second.write_bytes(text_pdf("Document two"))
        model = load_submission(application)
        window = self.window()
        window.non_ectd_folders.add(model.folder_path, content)
        window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        items = {}
        pending = [state.tree_item]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem):
                source = payload.event.source_document.resolve()
                if source in (first.resolve(), second.resolve()):
                    items[source] = item
        self.assertEqual(set(items), {first.resolve(), second.resolve()})
        first_item = items[first.resolve()]
        second_item = items[second.resolve()]
        window.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        window.tree.clearSelection()
        window.tree.setCurrentItem(first_item)
        first_item.setSelected(True)
        second_item.setSelected(True)
        self.assertEqual(len(window.tree.selectedItems()), 2)
        menu = window._create_tree_context_menu(first_item)
        labels = [action.text() for action in menu.actions()]
        self.assertIn("Compare PDF Versions...", labels)
        self.assertIn("Compare PDFs", labels)
        compare_action = next(action for action in menu.actions()
                              if action.text() == "Compare PDFs")
        self.assertTrue(compare_action.isEnabled())
        with patch("desktop_app.QInputDialog.getItem",
                   return_value=(str(first.resolve()), True)):
            compare_action.trigger()
        pane = window.document_tabs.widget(window.document_tabs.count() - 1)
        self.assertIsInstance(pane, PdfComparisonPane)
        self.wait(lambda: pane.report is not None, pane.status.text())
        self.assertIn("Document Comparison", pane.report)

        window.tree.clearSelection()
        window.tree.setCurrentItem(first_item)
        menu = window._create_tree_context_menu(first_item)
        labels = [action.text() for action in menu.actions()]
        self.assertIn("Compare PDF Versions...", labels)
        self.assertNotIn("Compare PDFs", labels)
        open_file_action = next(action for action in menu.actions()
                                if action.text() == "Compare PDF Versions...")
        with patch("desktop_app.QFileDialog.getOpenFileName",
                   return_value=(str(second.resolve()), "")), \
             patch("desktop_app.QInputDialog.getItem",
                   return_value=(str(first.resolve()), True)):
            open_file_action.trigger()
        pane = window.document_tabs.widget(window.document_tabs.count() - 1)
        self.assertIsInstance(pane, PdfComparisonPane)
        self.wait(lambda: pane.report is not None, pane.status.text())


if __name__ == "__main__":
    unittest.main()
