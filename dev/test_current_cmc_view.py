"""Focused tests for the Current CMC View Navigator option."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape, quoteattr

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_app import ApplicationLibraryPanel, EctdWindow
from pdf_test_fixtures import text_pdf
from submission_model import DocumentNode, SectionNode, SubmissionNodeSelection, SubmissionModel, load_submission


def leaf(ident, operation, href=None, modified=None, title=None):
    attributes = f"ID={quoteattr(ident)} operation={quoteattr(operation)}"
    if href is not None:
        attributes += f" xlink:href={quoteattr(href)}"
    if modified is not None:
        attributes += f" modified-file={quoteattr(modified)}"
    return f"<leaf {attributes}><title>{escape(title or ident)}</title></leaf>"


def index_xml(
    *, m1="", m2_1="", m2_2="", m2_3="", m2_4="", m2_5="", m2_6="", m2_7="",
    m3="", m4="", m5="",
):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ectd:ectd xmlns:ectd="http://ich.org/ectd" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="3.2">'
        '<m1-administrative-information-and-prescribing-information>'
        '<m1-2-cover-letters>' + m1 + '</m1-2-cover-letters>'
        '</m1-administrative-information-and-prescribing-information>'
        '<m2-common-technical-document-summaries>'
        '<m2-1-table-of-contents>' + m2_1 + '</m2-1-table-of-contents>'
        '<m2-2-introduction>' + m2_2 + '</m2-2-introduction>'
        '<m2-3-quality-overall-summary>' + m2_3 + '</m2-3-quality-overall-summary>'
        '<m2-4-nonclinical-overview>' + m2_4 + '</m2-4-nonclinical-overview>'
        '<m2-5-clinical-overview>' + m2_5 + '</m2-5-clinical-overview>'
        '<m2-6-nonclinical-summaries>' + m2_6 + '</m2-6-nonclinical-summaries>'
        '<m2-7-clinical-summary>' + m2_7 + '</m2-7-clinical-summary>'
        '</m2-common-technical-document-summaries>'
        '<m3-quality><m3-2-body-of-data>' + m3 + '</m3-2-body-of-data></m3-quality>'
        '<m4-nonclinical-study-reports><m4-2-study-reports>' + m4 +
        '</m4-2-study-reports></m4-nonclinical-study-reports>'
        '<m5-clinical-study-reports><m5-3-clinical-study-reports>' + m5 +
        '</m5-3-clinical-study-reports></m5-clinical-study-reports>'
        '</ectd:ectd>'
    )


def write_sequence(root, number, body, files):
    sequence = root / number
    sequence.mkdir(parents=True, exist_ok=True)
    (sequence / "index.xml").write_text(body, encoding="utf-8")
    for relative, content in files:
        path = sequence / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return sequence


def cmc_sequence_body():
    return index_xml(
        m1=leaf("cover", "new", "m1/cover.pdf", title="Cover Letter")
        + leaf("fake-quality", "new", "m1/fake.pdf", title="3.2 Quality Overall Summary"),
        m2_1=leaf("toc", "new", "m2/toc.pdf", title="2.1 TOC"),
        m2_2=leaf("intro", "new", "m2/intro.pdf", title="2.2 Introduction"),
        m2_3=leaf("qos", "new", "m2/qos.pdf", title="2.3 Quality Overall Summary")
        + '<m2-3-s-drug-substance>'
        + leaf("qos-s", "new", "m2/qos-s.pdf", title="2.3.S Drug Substance")
        + '</m2-3-s-drug-substance>',
        m2_4=leaf("overview", "new", "m2/overview.pdf", title="2.4 Nonclinical Overview"),
        m2_5=leaf("clinical", "new", "m2/clinical.pdf", title="2.5 Clinical Overview"),
        m2_6=leaf("nonclinical-summary", "new", "m2/summary.pdf", title="2.6 Nonclinical Summary"),
        m2_7=leaf("clinical-summary", "new", "m2/csummary.pdf", title="2.7 Clinical Summary"),
        m3='<m3-2-s-drug-substance><m3-2-s-2-manufacture>'
        + leaf("m3-s", "new", "m3/s.pdf", title="3.2.S.2 Manufacture")
        + '</m3-2-s-2-manufacture></m3-2-s-drug-substance>'
        '<m3-2-p-drug-product><m3-2-p-8-stability>'
        + leaf("m3-p", "new", "m3/p.pdf", title="3.2.P.8 Stability")
        + '<m3-2-p-8-1-stability-data>'
        + leaf("m3-p-deep", "new", "m3/p-deep.pdf", title="3.2.P.8.1 Stability Data")
        + '</m3-2-p-8-1-stability-data>'
        '</m3-2-p-8-stability></m3-2-p-drug-product>'
        '<m3-2-a-appendices>'
        + leaf("m3-a", "new", "m3/a.pdf", title="3.2.A.1 Facilities")
        + '</m3-2-a-appendices>'
        '<m3-2-r-regional-information>'
        + leaf("m3-regxml", "new", "m3/eu-regional.xml", title="Regional Backbone")
        + leaf("m3-index", "new", "m3/index.xml", title="Main Index")
        + '</m3-2-r-regional-information>'
        + leaf("m3-weird-title", "new", "m3/weird.pdf", title="Cover Letter"),
        m4=leaf("nonclinical", "new", "m4/report.pdf", title="4.2 Nonclinical Report"),
        m5=leaf("clinical-study", "new", "m5/report.pdf", title="5.3 Clinical Report"),
    )


class CurrentCmcViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.temp_path = Path(self.temp.name)
        self.root = self.temp_path / "nda123456"
        self.root.mkdir()
        pdf = text_pdf("Quality document")
        write_sequence(self.root, "0000", cmc_sequence_body(), [
            ("m1/cover.pdf", pdf), ("m1/fake.pdf", pdf),
            ("m2/toc.pdf", pdf), ("m2/intro.pdf", pdf),
            ("m2/qos.pdf", pdf), ("m2/qos-s.pdf", pdf),
            ("m2/overview.pdf", pdf), ("m2/clinical.pdf", pdf),
            ("m2/summary.pdf", pdf), ("m2/csummary.pdf", pdf),
            ("m3/s.pdf", pdf), ("m3/p.pdf", pdf), ("m3/p-deep.pdf", pdf),
            ("m3/a.pdf", pdf), ("m3/weird.pdf", pdf),
            ("m3/unindexed.pdf", pdf), ("m3/eu-regional.xml", "<regional/>"),
            ("m3/index.xml", "<index/>"),
            ("m4/report.pdf", pdf), ("m5/report.pdf", pdf),
        ])
        write_sequence(self.root, "0001", index_xml(
            m2_3=leaf("qos2", "replace", "m2/qos-v2.pdf", "../0000/index.xml#qos",
                      "2.3 Quality Overall Summary v2"),
            m3='<m3-2-s-drug-substance>'
            + leaf("m3-s-delete", "delete", modified="../0000/index.xml#m3-s")
            + '</m3-2-s-drug-substance><m3-2-p-drug-product><m3-2-p-8-stability>'
            + leaf("m3-p2", "replace", "m3/p-v2.pdf", "../0000/index.xml#m3-p",
                   "3.2.P.8 Stability v2")
            + '</m3-2-p-8-stability></m3-2-p-drug-product><m3-2-a-appendices>'
            + leaf("m3-a2", "append", "m3/a-appendix.pdf", "../0000/index.xml#m3-a",
                   "3.2.A.1 Facilities Appendix")
            + leaf("m3-dup", "new", "../0000/m3/a.pdf", title="Duplicate Facilities")
            + '</m3-2-a-appendices><m3-2-r-regional-information>'
            + leaf("bad", "replace", "m3/bad.pdf", "../0000/index.xml#missing", "Unresolved")
            + '</m3-2-r-regional-information>',
        ), [
            ("m2/qos-v2.pdf", pdf), ("m3/p-v2.pdf", pdf),
            ("m3/a-appendix.pdf", pdf), ("m3/bad.pdf", pdf),
        ])
        self.model = load_submission(self.root)

        self.second = self.temp_path / "nda654321"
        self.second.mkdir()
        write_sequence(self.second, "0000", index_xml(
            m2_3=leaf("other-qos", "new", "m2/other-qos.pdf", title="Other App QOS"),
            m3='<m3-2-p-drug-product>'
            + leaf("other-quality", "new", "m3/other.pdf", title="Other App Quality")
            + '</m3-2-p-drug-product>',
        ), [("m2/other-qos.pdf", pdf), ("m3/other.pdf", pdf)])
        self.second_model = load_submission(self.second)

        self.folder = self.temp_path / "plain-folder"
        self.folder.mkdir()
        (self.folder / "note.txt").write_text("ordinary folder content", encoding="utf-8")
        self.folder_model = SubmissionModel(self.folder, "Plain Folder", "Not provided", [], records_loaded=True)

        self.settings = QSettings(str(self.temp_path / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            self.window = EctdWindow(settings=self.settings)
        self.addCleanup(self.close_window, self.window)
        self.window.show()
        with patch.object(EctdWindow, "_start_summary_refresh"):
            self.window._load_library_application(self.model)
            self.window._load_library_application(self.second_model)
            self.window._load_library_application(self.folder_model)

    def close_window(self, window):
        window.close()
        while window.document_tabs.count():
            window._close_document_tab(0)
        window.deleteLater()
        QTest.qWait(50)

    @staticmethod
    def walk(item):
        yield item
        for index in range(item.childCount()):
            yield from CurrentCmcViewTests.walk(item.child(index))

    def app_item(self, model):
        state = self.window._loaded_applications[self.window._application_key(model)]
        return state.tree_item

    def show_cmc(self):
        self.window.navigator_view_mode.setCurrentText("Current CMC View")
        for _ in range(5):
            QTest.qWait(10)
            if self.window.navigator_view_mode.currentText() == "Current CMC View":
                break
        self.window._navigator_refresh_timer.stop()
        self.window._refresh_navigator_projection()

    def document_items(self, model):
        root = self.app_item(model)
        return [
            item for item in self.walk(root)
            if item is not root
            and (payload := item.data(0, Qt.ItemDataRole.UserRole)) is not None
            and isinstance(payload, SubmissionNodeSelection)
            and isinstance(payload.node, DocumentNode)
        ]

    def document_titles(self, model):
        return [item.text(0) for item in self.document_items(model)]

    def test_view_selector_contains_cmc_and_preserves_existing_views(self):
        texts = [self.window.navigator_view_mode.itemText(i)
                 for i in range(self.window.navigator_view_mode.count())]
        self.assertEqual(texts, ["Chronology View", "Current View", "Study View", "Current CMC View"])

    def test_ectd_application_included_and_folder_only_collection_excluded(self):
        self.show_cmc()
        self.assertFalse(self.app_item(self.model).isHidden())
        self.assertTrue(self.document_items(self.model))
        folder_item = self.app_item(self.folder_model)
        self.assertTrue(folder_item.isHidden())
        self.assertEqual(self.document_items(self.folder_model), [])

    def test_module_2_3_and_all_module_3_included(self):
        self.show_cmc()
        titles = set(self.document_titles(self.model))
        self.assertIn("2.3.S Drug Substance", titles)
        self.assertIn("2.3 Quality Overall Summary v2", titles)
        for title in (
            "3.2.P.8 Stability v2", "3.2.P.8.1 Stability Data",
            "3.2.A.1 Facilities", "3.2.A.1 Facilities Appendix",
            "Cover Letter",
        ):
            self.assertIn(title, titles)
        self.assertNotIn("3.2.S.2 Manufacture", titles)  # deleted lifecycle target
        self.assertNotIn("2.3 Quality Overall Summary", titles)  # replaced lifecycle target

    def test_other_modules_and_backbones_excluded(self):
        self.show_cmc()
        title_list = self.document_titles(self.model)
        titles = set(title_list)
        for excluded in (
            "2.1 TOC", "2.2 Introduction", "2.4 Nonclinical Overview",
            "2.5 Clinical Overview", "2.6 Nonclinical Summary", "2.7 Clinical Summary",
            "4.2 Nonclinical Report", "5.3 Clinical Report",
            "Regional Backbone", "Main Index",
        ):
            self.assertNotIn(excluded, titles)
        self.assertEqual(title_list.count("Cover Letter"), 1)

    def test_module_membership_uses_section_hierarchy_not_titles(self):
        self.show_cmc()
        titles = self.document_titles(self.model)
        # Module 1 document titled like a Module 3 document is excluded.
        self.assertNotIn("3.2 Quality Overall Summary", titles)
        # Module 3 document with an unrelated title is included.
        self.assertIn("Cover Letter", titles)
        # Module 1 cover is excluded even though a Module 3 title uses the same words.
        items = self.document_items(self.model)
        cover = next(item for item in items if item.text(0) == "Cover Letter")
        payload = cover.data(0, Qt.ItemDataRole.UserRole)
        self.assertEqual(payload.node.document_path.name, "weird.pdf")
        self.assertTrue(any(label.startswith("m3-quality")
                            for label, _attrs in payload.section_context))

    def test_lifecycle_replace_delete_append_and_warnings(self):
        self.show_cmc()
        titles = self.document_titles(self.model)
        self.assertIn("2.3 Quality Overall Summary v2", titles)
        self.assertNotIn("2.3 Quality Overall Summary", titles)
        self.assertIn("3.2.P.8 Stability v2", titles)
        self.assertNotIn("3.2.P.8 Stability", titles)
        self.assertNotIn("3.2.S.2 Manufacture", titles)
        # Append keeps the target active and adds the appended document.
        self.assertIn("3.2.A.1 Facilities", titles)
        self.assertIn("3.2.A.1 Facilities Appendix", titles)
        # Existing lifecycle warning is preserved in the new view.
        self.assertFalse(self.window.lifecycle_warnings_button.isHidden())
        self.assertIn("Current CMC View incomplete", self.window.lifecycle_warnings_button.text())

    def test_multiple_independent_applications_keep_their_own_documents(self):
        self.show_cmc()
        first = set(self.document_titles(self.model))
        second = set(self.document_titles(self.second_model))
        self.assertIn("3.2.P.8 Stability v2", first)
        self.assertEqual(second, {"Other App QOS", "Other App Quality"})
        self.assertNotIn("Other App Quality", first)
        self.assertNotIn("3.2.P.8 Stability v2", second)

    def test_flat_presentation_without_folders_or_duplicates(self):
        self.show_cmc()
        root = self.app_item(self.model)
        children = [root.child(i) for i in range(root.childCount())]
        self.assertTrue(children)
        for child in children:
            payload = child.data(0, Qt.ItemDataRole.UserRole)
            self.assertIsInstance(payload, SubmissionNodeSelection)
            self.assertIsInstance(payload.node, DocumentNode)
        self.assertEqual(self.document_titles(self.model).count("3.2.A.1 Facilities"), 1)
        self.assertEqual(self.document_titles(self.model).count("Duplicate Facilities"), 0)
        # Unindexed files never appear in the CMC view.
        self.assertFalse(any("unindexed" in item.text(0).casefold()
                             for item in self.walk(root)))

    def test_document_opening_uses_existing_viewer(self):
        self.show_cmc()
        item = next(item for item in self.document_items(self.model)
                    if item.text(0) == "3.2.P.8.1 Stability Data")
        self.window.tree.setCurrentItem(item)
        pane = self.window.document_tabs.currentWidget()
        self.assertIsNotNone(pane)
        self.assertEqual(pane.document_path, (self.root / "0000" / "m3" / "p-deep.pdf").resolve())
        self.assertEqual(item.toolTip(0), "")

    def test_view_switching_preserves_current_and_chronology_views(self):
        self.show_cmc()
        cmc_children = self.app_item(self.model).childCount()
        self.show_chronology = lambda: self.window.navigator_view_mode.setCurrentText("Chronology View")
        self.show_chronology()
        QTest.qWait(20)
        root = self.app_item(self.model)
        chronology_text = [root.child(i).text(0) for i in range(root.childCount())]
        self.assertTrue(any("0000" in text for text in chronology_text))
        self.assertTrue(any("0001" in text for text in chronology_text))
        chronology_titles = {
            item.text(0) for item in self.walk(root)
            if isinstance((p := item.data(0, Qt.ItemDataRole.UserRole)), SubmissionNodeSelection)
            and isinstance(p.node, DocumentNode)
        }
        self.assertIn("Cover Letter", chronology_titles)
        self.assertIn("4.2 Nonclinical Report", chronology_titles)
        self.assertIn("5.3 Clinical Report", chronology_titles)

        self.window.navigator_view_mode.setCurrentText("Current View")
        QTest.qWait(20)
        current_titles = {
            item.text(0) for item in self.walk(root)
            if isinstance((p := item.data(0, Qt.ItemDataRole.UserRole)), SubmissionNodeSelection)
            and isinstance(p.node, DocumentNode)
        }
        self.assertIn("Cover Letter", current_titles)
        self.assertIn("5.3 Clinical Report", current_titles)
        self.assertIn("3.2.P.8 Stability v2", current_titles)
        self.assertTrue(any(
            isinstance(item.data(0, Qt.ItemDataRole.UserRole), SubmissionNodeSelection)
            and isinstance(item.data(0, Qt.ItemDataRole.UserRole).node, SectionNode)
            for item in self.walk(root)
        ))

        self.show_cmc()
        self.assertEqual(self.app_item(self.model).childCount(), cmc_children)
        self.assertEqual(self.app_item(self.second_model).childCount(), 2)
        self.assertTrue(self.app_item(self.folder_model).isHidden())

    def test_source_documents_and_lifecycle_state_are_unchanged(self):
        before = {
            path.relative_to(self.root): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        }
        sequence_state = [(sequence.number, len(sequence.nodes))
                          for sequence in self.model.sequences]
        self.show_cmc()
        self.show_cmc()
        self.window.navigator_view_mode.setCurrentText("Chronology View")
        QTest.qWait(20)
        self.window.navigator_view_mode.setCurrentText("Current View")
        QTest.qWait(20)
        self.show_cmc()
        after = {
            path.relative_to(self.root): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        }
        self.assertEqual(before, after)
        self.assertEqual(
            sequence_state,
            [(sequence.number, len(sequence.nodes)) for sequence in self.model.sequences],
        )


if __name__ == "__main__":
    unittest.main()
