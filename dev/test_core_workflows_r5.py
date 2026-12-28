"""Focused R5 core workflow regression tests.

Covers startup/shutdown, product and eCTD navigation, document viewing,
document indexing and search, non-eCTD error reporting and recovery from a
corrupt identity registry. Uses isolated settings and synthetic files only.
"""

import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QModelIndex, QPointF, QSettings, Qt
from PySide6.QtPdf import QPdfDocument, QPdfSearchModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem,
    SearchCandidate, SearchTask, _prepare_startup_settings,
)
from pdf_test_fixtures import text_pdf
from submission_model import load_submission
from test_correspondence_scanning import docx_bytes
from test_document_lifecycle import leaf, write_sequence
from test_indexed_pdf_inspection import encrypted_pdf
from test_pdf_restoration import ESTAR_DATASETS, xfa_pdf
from user_data_manager import UserDataManager
from workspace_applications import WorkspaceApplications


def snapshot(paths):
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in paths
    }


class CoreWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.application_root = self.root / "nda123456"
        self.window_count = 0
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        QTest.qWait(50)

    def make_settings(self, name=None, *, raw=None):
        self.window_count += 1
        path = self.root / (name or "settings_{}.ini".format(self.window_count))
        if raw is not None:
            path.write_bytes(raw)
        settings = QSettings(str(path), QSettings.Format.IniFormat)
        settings.setFallbacksEnabled(False)
        if raw is None:
            settings.setValue("license/tier", "professional")
        return settings

    def window(self, settings=None, *, index=True):
        if settings is None:
            settings = self.make_settings()
        window = EctdWindow(settings=settings, user_data_manager=self.manager)
        self.windows.append(window)
        return window

    def write_application(self):
        write_sequence(
            self.application_root, "0000",
            regional=leaf("cover", "new", "cover.txt"),
            m2=leaf("doc", "new", "doc.txt"),
        )
        sequence = self.application_root / "0000"
        regional = sequence / "m1" / "us" / "us-regional.xml"
        regional.write_text(
            '<fda-regional:fda-regional '
            'xmlns:fda-regional="http://www.ich.org/fda" '
            'xmlns:xlink="http://www.w3c.org/1999/xlink">'
            '<admin><application-set><application><application-information>'
            '<application-number application-type="nda">123456</application-number>'
            '</application-information><submission-information>'
            '<submission-id submission-type="original">1</submission-id>'
            '<sequence-number>0000</sequence-number>'
            '<submission-date>2024-01-05</submission-date>'
            '</submission-information></application></application-set></admin>'
            '<m1-regional><m1-2-cover-letters>'
            '<leaf ID="cover" operation="new" xlink:href="cover.txt">'
            '<title>Cover Letter</title></leaf>'
            '</m1-2-cover-letters></m1-regional>'
            '</fda-regional:fda-regional>',
            encoding="utf-8",
        )
        (sequence / "m1" / "us" / "cover.txt").write_text(
            "Product Name: Example Product\nCover letter needle",
            encoding="utf-8",
        )
        (sequence / "doc.txt").write_text("Indexed doc needle", encoding="utf-8")
        return sequence

    def wait(self, condition, message="Timed out", timeout=15000):
        waited = 0
        while waited < timeout:
            if condition():
                return
            QTest.qWait(20)
            waited += 20
        self.fail(message)

    def test_startup_shutdown_reopen_and_malformed_settings(self):
        settings = self.make_settings("startup.ini")
        window = self.window(settings)
        self.assertIsNotNone(window.new_product_action)
        self.assertIsNotNone(window.new_application_action)
        self.assertIsNotNone(window.refresh_action)
        self.assertIsNotNone(window.tree)
        window.show()
        QTest.qWait(50)
        self.assertFalse(window.isVisible() is None)
        window.close()
        self.assertFalse(window.isVisible())

        reopened = self.window(settings)
        self.assertIsNotNone(reopened.tree)
        reopened.close()

        malformed = self.make_settings("malformed.ini", raw=b"[broken\n!!!not-an-ini\nvalue")
        with ExitStack() as temporary, patch(
            "desktop_app._startup_recovery_choice", return_value="defaults"
        ):
            recovered_settings = _prepare_startup_settings(
                malformed, temporary, user_data_manager=self.manager)
            self.assertTrue(recovered_settings.property("urv_temporary_defaults"))
            recovered = self.window(recovered_settings)
            self.assertIsNotNone(recovered.tree)
            self.assertIsNotNone(recovered.new_product_action)
            recovered.close()
        QTest.qWait(20)
        self.assertIsNotNone(self.app)

    def test_product_creation_reopen_and_application_metadata(self):
        product_folder = self.root / "product"
        product_folder.mkdir()
        (product_folder / "note.txt").write_text(
            "Product Name: Example Product\nGeneral note", encoding="utf-8")
        settings = self.make_settings("product.ini")
        settings.setValue("product/name", "Saved Product")
        settings.setValue("product/id", "NDA 123456")
        library = WorkspaceApplications(settings)
        model = library.add("Example Product", "NDA 123456", product_folder)
        self.assertEqual(model.product_id, "Example Product")
        self.assertEqual(model.workspace_description, "NDA 123456")
        window = self.window(settings)
        window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertIsNotNone(state.tree_item)
        self.assertEqual(window._product_display_name(model), "Example Product")
        self.assertEqual(window.application, model)

        reopened = self.window(settings)
        entries = WorkspaceApplications(settings).get()
        self.assertTrue(any(str(entry.folder_path) == str(product_folder)
                            and entry.display_name == "Example Product"
                            for entry in entries))
        reopened._load_library_application(model)
        self.assertEqual(reopened._product_display_name(model), "Example Product")

    def test_ectd_sequences_estar_chronology_and_source_preservation(self):
        sequence = self.write_application()
        write_sequence(self.application_root, "0001",
                       m2=leaf("b", "new", "b.txt"))
        (self.application_root / "0001" / "b.txt").write_text(
            "Second sequence", encoding="utf-8")
        estar = self.application_root / "0001" / "estar.pdf"
        estar.write_bytes(xfa_pdf(
            ESTAR_DATASETS, title="electronic Submission Template And Resource"))
        (self.application_root / "0001" / "index.xml").write_text(
            (self.application_root / "0001" / "index.xml").read_text(
                encoding="utf-8").replace(
                    "</m2-2-introduction>",
                    '<leaf ID="estar" operation="new" xlink:href="estar.pdf">'
                    "<title>eSTAR</title></leaf></m2-2-introduction>"),
            encoding="utf-8",
        )
        pdf = self.application_root / "0000" / "cover.pdf"
        pdf.write_bytes(text_pdf("Plain PDF needle"))

        sources = [path for path in self.application_root.rglob("*") if path.is_file()]
        before = snapshot(sources)
        window = self.window()
        model = load_submission(self.application_root)
        self.assertEqual([seq.number for seq in model.sequences], ["0000", "0001"])
        with patch.object(window, "_schedule_document_index"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        self.assertIsNotNone(state.tree_item)
        sequence_items = [
            state.tree_item.child(index) for index in range(state.tree_item.childCount())
            if getattr(state.tree_item.child(index).data(
                0, Qt.ItemDataRole.UserRole), "number", None) in {"0000", "0001"}
        ]
        self.assertEqual(sorted(item.data(0, Qt.ItemDataRole.UserRole).number
                                for item in sequence_items), ["0000", "0001"])

        events = []
        pending = [state.tree_item]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem):
                events.append(payload.event)
        estar_events = [event for event in events if event.estar is not None]
        self.assertEqual(len(estar_events), 1)
        self.assertEqual(estar_events[0].associated_sequence, "0001")
        self.assertEqual(estar_events[0].source_document.resolve(), estar.resolve())
        self.assertEqual(snapshot(sources), before)

    def test_document_viewing_formats_missing_corrupt_encrypted_and_navigation(self):
        folder = self.root / "documents"
        folder.mkdir()
        pdf = folder / "two_pages.pdf"
        pdf.write_bytes(text_pdf("Page one needle", "Page two needle"))
        txt = folder / "note.txt"
        txt.write_text("Plain text needle", encoding="utf-8")
        xml = folder / "record.xml"
        xml.write_text("<root><item>XML needle</item></root>", encoding="utf-8")
        html = folder / "page.html"
        html.write_text("<html><body><p>HTML needle</p></body></html>", encoding="utf-8")
        docx = folder / "letter.docx"
        docx.write_bytes(docx_bytes("Word needle", title="Letter", author="Author",
                                    created="2024-01-01T00:00:00Z"))
        corrupt = folder / "corrupt.pdf"
        corrupt.write_bytes(b"not a pdf")
        encrypted = folder / "encrypted.pdf"
        encrypted.write_bytes(encrypted_pdf(text_pdf("Secret"), "secret"))
        missing = folder / "missing.pdf"
        sources = [pdf, txt, xml, html, docx, corrupt, encrypted]
        before = snapshot(sources)

        window = self.window()
        pane = window._add_document_tab()
        for path, expected in ((txt, "Plain text needle"),
                               (xml, "XML needle"),
                               (html, "HTML needle")):
            pane.set_document(path)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview, path.name)
            self.assertIn(expected, pane.text_preview.toPlainText())

        pane.set_document(pdf)
        self.wait(lambda: pane.pdf_document.status() == QPdfDocument.Status.Ready,
                  "PDF did not load")
        self.assertEqual(pane.pdf_document.pageCount(), 2)
        pane.pdf_view.pageNavigator().jump(1, QPointF(), 0)
        QTest.qWait(20)
        self.assertEqual(pane.pdf_view.pageNavigator().currentPage(), 1)

        pane.set_document(docx)
        self.wait(lambda: pane.viewer_stack.currentWidget() is not pane.message_page,
                  "DOCX preview did not finish")
        self.assertIn(pane.viewer_stack.currentWidget(),
                      {pane.text_preview, pane.pdf_view})

        pane.set_document(corrupt)
        self.wait(lambda: pane.pdf_document.status() != QPdfDocument.Status.Loading)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.message_page)
        self.assertTrue(pane.message_label.text())

        pane.set_document(encrypted)
        self.wait(lambda: pane.pdf_document.status() != QPdfDocument.Status.Loading)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.message_page)
        self.assertTrue(pane.message_label.text())

        pane.set_document(missing)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.message_page)
        self.assertIn("source PDF could not be found", pane.message_label.text())

        self.assertEqual(snapshot(sources), before)

    def test_document_open_indexes_text_and_pdf_and_search_finds_matches(self):
        sequence = self.write_application()
        pdf = sequence / "cover.pdf"
        pdf.write_bytes(text_pdf("PDF page one needle", "PDF page two needle"))
        window = self.window()
        model = load_submission(self.application_root)
        window._load_library_application(model)

        window._open_document_from_tree(sequence / "doc.txt", "doc")
        text_key = window._document_key(sequence / "doc.txt")
        self.wait(lambda: text_key in window._text_cache, "Text indexing did not finish")
        self.assertIn("needle", " ".join(window._text_cache[text_key]).casefold())
        self.assertNotIn(text_key, window._document_indexing)
        pane = window._active_document_pane
        self.assertIsNotNone(pane)
        window._start_search(pane, "Current Document", "needle")
        self.wait(lambda: len(window._search_hits) == 1, "Text search returned no hit")
        self.assertIn("needle", window._search_hits[0].snippet.casefold())

        window._open_document_from_tree(pdf, "cover")
        pdf_key = window._document_key(pdf)
        self.wait(lambda: pdf_key in window._text_cache, "PDF indexing did not finish")
        self.assertTrue(any("needle" in page.casefold()
                            for page in window._text_cache[pdf_key]))
        pdf_pane = window._document_panes[pdf_key]
        self.wait(lambda: pdf_pane.pdf_document.status() == QPdfDocument.Status.Ready)
        pdf_pane.set_search_query("needle", notify=True)
        self.wait(lambda: pdf_pane.search_model.status() == QPdfSearchModel.Status.Finished
                  and pdf_pane.search_model.rowCount(QModelIndex()) >= 1,
                  "PDF search returned no hit")

    def test_search_task_distinguishes_metadata_and_pdf_content(self):
        folder = self.root / "search"
        folder.mkdir()
        pdf = folder / "document.pdf"
        pdf.write_bytes(text_pdf("First page needle", "Second page other"))
        pdf_hits = []
        errors = []
        task = SearchTask(1, "Current Document", "needle", [SearchCandidate(
            "Example Product", folder, "0000", "Sequence 0000",
            "PDF record", pdf)], {}, pdf_backend="pdfium")
        task.signals.completed.connect(
            lambda generation, mode, result_hits, cache, found_errors:
            (pdf_hits.extend(result_hits), errors.extend(found_errors)))
        task.run()
        self.assertEqual(errors, [])
        self.assertEqual([(hit.page_number, hit.match_source) for hit in pdf_hits],
                         [(1, "content")])

        text = folder / "other.txt"
        text.write_text("Unrelated body text", encoding="utf-8")
        metadata_hits = []
        meta_task = SearchTask(2, "Current Document", "needle", [SearchCandidate(
            "Example Product", folder, "0000", "Sequence 0000",
            "Named needle record", text,
            metadata_text="Named needle record")], {}, pdf_backend="pdfium")
        meta_task.signals.completed.connect(
            lambda generation, mode, result_hits, cache, found_errors:
            metadata_hits.extend(result_hits))
        meta_task.run()
        self.assertEqual([(hit.page_number, hit.match_source)
                          for hit in metadata_hits], [(0, "metadata")])

    def test_content_folder_unreadable_file_is_reported_in_user_visible_surfaces(self):
        sequence = self.write_application()
        content = self.root / "correspondence"
        content.mkdir()
        good = content / "good.txt"
        good.write_text("FDA Approval Letter\nNDA 123456\nDate: 2024-02-01",
                        encoding="utf-8")
        bad = content / "bad.pdf"
        bad.write_bytes(b"not a pdf")
        window = self.window()
        model = load_submission(self.application_root)
        window.non_ectd_folders.add(model.folder_path, content)
        with patch.object(window, "_schedule_document_index"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        items = {}
        pending = [state.tree_item]
        while pending:
            item = pending.pop()
            pending.extend(item.child(index) for index in range(item.childCount()))
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem):
                items[payload.event.source_document] = (item, payload.event)
        self.assertIn(good.absolute(), items)
        bad_item, bad_event = items[bad.absolute()]
        self.assertTrue(bad_event.extraction_error)
        self.assertIn("Metadata extraction failed:", bad_item.toolTip(0))
        self.assertIn(bad_event.extraction_error, bad_item.toolTip(0))
        records, warnings = window._collect_regulatory_report_records(
            [window._application_key(model)])
        self.assertTrue(any(record.record_title == "good" for record in records))
        self.assertFalse(state.content_scan_errors)
        self.assertTrue(any(str(bad.absolute()) in warning
                            and bad_event.extraction_error in warning
                            for warning in warnings))

    def test_corrupt_identity_registry_recovers_when_warning_is_suppressed(self):
        self.write_application()
        store = self.root / "store"
        store.mkdir(exist_ok=True)
        corrupt = store / "identity_registry.json"
        corrupt.write_bytes(b"{broken")
        before = corrupt.read_bytes()
        window = self.window()
        model = load_submission(self.application_root)
        with patch.object(QMessageBox, "warning") as warning:
            with self.assertLogs("identity_keys", level="ERROR"):
                window._load_library_application(model)
        self.assertIsNotNone(window.application)
        self.assertEqual(corrupt.read_bytes(), before)
        self.assertTrue(warning.called)


if __name__ == "__main__":
    unittest.main()
