"""Focused tests for the interactive eCTD index.xml table of contents."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from desktop_app import ApplicationLibraryPanel, EctdWindow
from ectd_toc import ECTD_INDEX_DOCUMENT_LABEL, EctdTocPreview
from pdf_test_fixtures import text_pdf
from submission_model import DocumentNode, SubmissionNodeSelection, SubmissionSequence, load_submission


def leaf(ident, href, title, operation="new"):
    attributes = 'ID="{}" operation="{}"'.format(ident, operation)
    if href is not None:
        attributes += ' xlink:href="{}"'.format(href)
    return "<leaf {}><title>{}</title></leaf>".format(attributes, title)


def index_xml(sequence_dir):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ectd:ectd xmlns:ectd="http://ich.org/ectd" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2">'
        '<m1-administrative-information-and-prescribing-information>'
        '<m1-2-cover-letters>'
        + leaf("cover", "m1/cover.pdf", "Cover Letter")
        + '</m1-2-cover-letters>'
        '</m1-administrative-information-and-prescribing-information>'
        '<m2-common-technical-document-summaries>'
        '<m2-2-introduction>'
        + leaf("summary", "m2/summary.pdf", "2.2.1 Introduction Summary")
        + '<m2-2-1-detailed-nonclinical>'
        + leaf("nested", "m2/nested.txt", "Nested Section Document")
        + '</m2-2-1-detailed-nonclinical>'
        '</m2-2-introduction>'
        '</m2-common-technical-document-summaries>'
        '<m3-quality>'
        '<m3-2-body-of-data>'
        + leaf("quality", "m3/quality.pdf", "3.2 Quality Document")
        + '</m3-2-body-of-data>'
        '</m3-quality>'
        '<m4-nonclinical-study-reports>'
        '<m4-2-study-reports>'
        + leaf("nonclinical", "m4/nonclinical.pdf", "4.2 Nonclinical Report")
        + '</m4-2-study-reports>'
        '</m4-nonclinical-study-reports>'
        '<m5-clinical-study-reports>'
        '<m5-3-clinical-study-reports>'
        + leaf("clinical", "m5/clinical.pdf", "5.3 Clinical Study Report")
        + leaf("missing", "m5/missing.pdf", "Missing Clinical Document")
        + leaf("outside", "../../outside.txt", "Unsafe Outside Document")
        + '</m5-3-clinical-study-reports>'
        '</m5-clinical-study-reports>'
        '</ectd:ectd>'
    )


def write_sequence(root, number):
    sequence = root / number
    for folder in ("m1", "m2", "m3", "m4", "m5"):
        (sequence / folder).mkdir(parents=True, exist_ok=True)
    (sequence / "index.xml").write_text(index_xml(sequence), encoding="utf-8")
    (sequence / "m1" / "cover.pdf").write_bytes(text_pdf("Cover"))
    (sequence / "m2" / "summary.pdf").write_bytes(text_pdf("Summary"))
    (sequence / "m2" / "nested.txt").write_text("Nested text", encoding="utf-8")
    (sequence / "m3" / "quality.pdf").write_bytes(text_pdf("Quality"))
    (sequence / "m4" / "nonclinical.pdf").write_bytes(text_pdf("Nonclinical"))
    (sequence / "m5" / "clinical.pdf").write_bytes(text_pdf("Clinical"))
    (sequence / "extra-unindexed.txt").write_text("Unindexed", encoding="utf-8")
    return sequence


class EctdIndexTocTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.root = self.temp / "nda123456"
        self.root.mkdir()
        self.sequence_zero = write_sequence(self.root, "0000")
        self.sequence_one = write_sequence(self.root, "0001")
        self.settings = QSettings(str(self.temp / "settings.ini"), QSettings.Format.IniFormat)

    def make_window(self):
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=self.settings)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        while window.document_tabs.count():
            window._close_document_tab(0)
        window.close()
        window.deleteLater()
        QTest.qWait(50)

    @staticmethod
    def walk(item):
        yield item
        for index in range(item.childCount()):
            yield from EctdIndexTocTests.walk(item.child(index))

    def load_window(self):
        window = self.make_window()
        window.show_ectd_technical_files = True
        model = load_submission(self.root)
        with patch.object(EctdWindow, "_start_summary_refresh"):
            window._load_library_application(model)
        state = window._loaded_applications[window._application_key(model)]
        return window, model, state

    def test_index_item_placement_each_sequence_and_no_unindexed_duplicate(self):
        originals = {
            path.relative_to(self.root): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        }
        window, model, state = self.load_window()
        sequence_items = {
            item.data(0, Qt.ItemDataRole.UserRole).number: item
            for item in (state.tree_item.child(i) for i in range(state.tree_item.childCount()))
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
        }
        self.assertEqual(sorted(sequence_items), ["0000", "0001"])
        for number, sequence_item in sequence_items.items():
            labels = [sequence_item.child(i).text(0) for i in range(sequence_item.childCount())]
            toc_index = labels.index(ECTD_INDEX_DOCUMENT_LABEL)
            module_one = next(i for i, text in enumerate(labels) if text.startswith("Module 1:"))
            module_two = next(i for i, text in enumerate(labels) if text.startswith("Module 2:"))
            self.assertEqual(toc_index, module_one + 1)
            self.assertLess(toc_index, module_two)
            item = sequence_item.child(toc_index)
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            self.assertIsInstance(payload, SubmissionNodeSelection)
            self.assertIsInstance(payload.node, DocumentNode)
            self.assertEqual(payload.sequence_number, number)
            expected = self.root / number / "index.xml"
            self.assertEqual(Path(payload.node.document_path).resolve(), expected.resolve())
            self.assertEqual(expected.read_bytes(), originals[Path(number) / "index.xml"])

        unindexed_groups = [
            item for item in self.walk(state.tree_item)
            if item.text(0).startswith("Unindexed Files and Folders")
        ]
        self.assertTrue(unindexed_groups)
        for group in unindexed_groups:
            texts = [item.text(0) for item in self.walk(group)]
            tooltips = [item.toolTip(0) for item in self.walk(group)]
            self.assertNotIn("index.xml", "\n".join(texts + tooltips))
        self.assertEqual(originals, {
            path.relative_to(self.root): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        })

    def test_toc_hierarchy_links_raw_source_and_warnings(self):
        toc = EctdTocPreview()
        self.addCleanup(toc.deleteLater)
        toc.set_file(self.sequence_zero / "index.xml")
        self.assertTrue(toc.loaded_index)
        self.assertEqual(toc.tabText(1), "View Source")
        html = toc.overview.toHtml()
        for heading in (
            "Module 2: Summaries", "2.2 Introduction", "2.2.1 Detailed Nonclinical",
            "Module 3: Quality", "Module 4: Nonclinical", "Module 5: Clinical",
            "2.2.1 Introduction Summary", "Nested Section Document",
            "5.3 Clinical Study Report",
        ):
            self.assertIn(heading, html)
        titles = [title for title, _path, _error in toc._links]
        self.assertIn("2.2.1 Introduction Summary", titles)
        self.assertIn("5.3 Clinical Study Report", titles)
        self.assertEqual(
            toc.source.toPlainText().strip(),
            (self.sequence_zero / "index.xml").read_text(encoding="utf-8").strip(),
        )

        opened = []
        toc.document_requested.connect(lambda path, page: opened.append((path, page)))
        summary_index = titles.index("2.2.1 Introduction Summary")
        toc._open_link(QUrl("toc-doc:{}".format(summary_index)))
        self.assertEqual(opened, [
            ((self.sequence_zero / "m2" / "summary.pdf").resolve(), None)
        ])
        self.assertEqual(opened[0][0].read_bytes(), (self.sequence_zero / "m2" / "summary.pdf").read_bytes())

        missing_index = titles.index("Missing Clinical Document")
        with patch.object(QMessageBox, "warning") as warning:
            toc._open_link(QUrl("toc-doc:{}".format(missing_index)))
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Document Not Found")
        self.assertIn("missing.pdf", warning.call_args.args[2])
        outside_index = titles.index("Unsafe Outside Document")
        with patch.object(QMessageBox, "warning") as warning:
            toc._open_link(QUrl("toc-doc:{}".format(outside_index)))
        warning.assert_called_once()
        self.assertEqual(warning.call_args.args[1], "Unable to Open Document")
        self.assertEqual(len(opened), 1)

        malformed = self.temp / "malformed" / "index.xml"
        malformed.parent.mkdir()
        malformed.write_text("<ectd><broken>", encoding="utf-8")
        broken = EctdTocPreview()
        self.addCleanup(broken.deleteLater)
        broken.set_file(malformed)
        self.assertFalse(broken.loaded_index)
        self.assertIn("Unable to display the table of contents", broken.overview.toPlainText())

        unsafe = self.temp / "unsafe" / "index.xml"
        unsafe.parent.mkdir()
        (self.temp / "secret.txt").write_text("secret", encoding="utf-8")
        unsafe.write_text(
            '<!DOCTYPE ectd [<!ENTITY xxe SYSTEM "file:///{}">]>'
            '<ectd:ectd xmlns:ectd="http://ich.org/ectd">'
            '<m2-common-technical-document-summaries><m2-2-introduction>'
            '<leaf ID="a" operation="new" xlink:href="a.pdf" '
            'xmlns:xlink="http://www.w3.org/1999/xlink"><title>&xxe;</title></leaf>'
            '</m2-2-introduction></m2-common-technical-document-summaries>'
            '</ectd:ectd>'.format((self.temp / "secret.txt").as_posix()),
            encoding="utf-8",
        )
        rejected = EctdTocPreview()
        self.addCleanup(rejected.deleteLater)
        rejected.set_file(unsafe)
        self.assertFalse(rejected.loaded_index)
        self.assertNotIn("secret", rejected.overview.toPlainText())

    def test_viewer_opens_toc_and_documents_through_existing_viewer(self):
        window, model, state = self.load_window()
        index_path = (self.sequence_zero / "index.xml").resolve()
        window._open_document_from_tree(index_path, ECTD_INDEX_DOCUMENT_LABEL)
        pane = window.document_tabs.currentWidget()
        self.assertTrue(hasattr(pane, "ectd_toc"))
        self.assertIs(pane.viewer_stack.currentWidget(), pane.ectd_toc)
        self.assertTrue(pane.ectd_toc.loaded_index)
        self.assertEqual(pane.document_path, index_path)

        titles = [title for title, _path, _error in pane.ectd_toc._links]
        summary = titles.index("2.2.1 Introduction Summary")
        pane.ectd_toc._open_link(QUrl("toc-doc:{}".format(summary)))
        expected_pdf = (self.sequence_zero / "m2" / "summary.pdf").resolve()
        self.assertIn(window._document_key(expected_pdf), window._document_panes)
        pdf_pane = window._document_panes[window._document_key(expected_pdf)]
        self.assertEqual(pdf_pane.document_path, expected_pdf)

        nested = titles.index("Nested Section Document")
        pane.ectd_toc._open_link(QUrl("toc-doc:{}".format(nested)))
        expected_txt = (self.sequence_zero / "m2" / "nested.txt").resolve()
        self.assertIn(window._document_key(expected_txt), window._document_panes)
        txt_pane = window._document_panes[window._document_key(expected_txt)]
        self.assertEqual(txt_pane.document_path, expected_txt)
        self.assertIs(txt_pane.viewer_stack.currentWidget(), txt_pane.text_preview)

        window._open_document_from_tree(index_path, ECTD_INDEX_DOCUMENT_LABEL)
        self.assertIs(window.document_tabs.currentWidget(), pane)
        self.assertTrue(pane.ectd_toc.loaded_index)


if __name__ == "__main__":
    unittest.main()
