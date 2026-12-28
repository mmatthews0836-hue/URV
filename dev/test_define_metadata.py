import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt, QThreadPool, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pdf_test_fixtures import text_pdf

import define_metadata
from define_metadata import DefineDataset, read_define_metadata
from desktop_app import ApplicationLibraryPanel, DocumentViewerPane, EctdWindow, LifecycleTreeItem, SearchHit
from submission_model import DocumentNode, NodeMetadata, SubmissionModel, SubmissionNodeSelection, SubmissionSequence


VALID = """<?xml version="1.0" encoding="UTF-8"?>
<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3"
     xmlns:d="http://www.cdisc.org/ns/def/v2.0"
     xmlns:xlink="http://www.w3.org/1999/xlink">
  <Study OID="study">
    <GlobalVariables><StudyName>Example Study</StudyName></GlobalVariables>
    <MetaDataVersion OID="mdv" d:DefineVersion="2.1.0">
      <ItemGroupDef OID="one" Name="DM" Domain="DM" d:Class="Special Purpose"
                    d:Structure="One record per subject" d:ArchiveLocationID="LF.DM">
        <Description><TranslatedText xml:lang="en">Demographics</TranslatedText></Description>
        <ItemRef ItemOID="var.USUBJID"/><ItemRef ItemOID="var.SEX"/>
        <d:leaf ID="LF.DM" xlink:href="dm.xpt"/>
      </ItemGroupDef>
      <ItemGroupDef OID="two" Name="AE">
        <Description><TranslatedText xml:lang="en">Adverse Events</TranslatedText></Description>
      </ItemGroupDef>
      <d:ValueListDef OID="ignored"><ItemRef ItemOID="ignored"/></d:ValueListDef>
      <ItemDef OID="var.SEX" Name="SEX"/>
      <ItemDef OID="var.USUBJID" Name="USUBJID"/>
    </MetaDataVersion>
  </Study>
</ODM>"""

DETAILS = """<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3"
 xmlns:def="http://www.cdisc.org/ns/def/v{version}" xmlns:xlink="http://www.w3.org/1999/xlink">
 <Study><GlobalVariables><StudyName>Study</StudyName></GlobalVariables>
 <MetaDataVersion def:DefineVersion="{version}">
 <def:AnnotatedCRF><def:DocumentRef leafID="CRF"><def:PDFPageRef PageRefs="2"/></def:DocumentRef></def:AnnotatedCRF>
 <ItemGroupDef Name="DM" Domain="DM" Purpose="Tabulation" def:Structure="One per subject">
   <def:Class Name="Special Purpose"/>
   <Description><TranslatedText>Demographics</TranslatedText></Description>
   <ItemRef ItemOID="I.AGE" KeySequence="2" MethodOID="M"/>
   <ItemRef ItemOID="I.ID" KeySequence="1"/>
   <def:DocumentRef leafID="GUIDE"/>
 </ItemGroupDef>
 <ItemDef OID="I.AGE" Name="AGE" DataType="integer" Length="8" SignificantDigits="2" def:CommentOID="C">
   <Description><TranslatedText>Age in years</TranslatedText></Description>
   <CodeListRef CodeListOID="CL"/>
   <def:Origin Type="CRF"><Description><TranslatedText>Collected</TranslatedText></Description>
     <def:DocumentRef leafID="CRF"><def:PDFPageRef PageRefs="2"/></def:DocumentRef>
   </def:Origin>
 </ItemDef>
 <ItemDef OID="I.ID" Name="USUBJID" DataType="text" Length="20"/>
 <CodeList OID="CL" Name="Age categories"/>
 <MethodDef OID="M" Name="Age method"><Description><TranslatedText>Calculate age</TranslatedText></Description></MethodDef>
 <def:CommentDef OID="C"><Description><TranslatedText>At screening</TranslatedText></Description></def:CommentDef>
 <def:leaf ID="CRF" xlink:href="annotated%20crf.pdf"><def:title>Annotated CRF</def:title></def:leaf>
 <def:leaf ID="GUIDE" xlink:href="guide.txt"><def:title>Reviewer Guide</def:title></def:leaf>
 </MetaDataVersion></Study></ODM>"""


class DefineMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.wait_workers)
        self.root = Path(self.tmp.name)
        self.path = self.root / "define.xml"
        self.path.write_text(VALID, encoding="utf-8")

    def wait_workers(self):
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()

    def close_window(self, window):
        window.close()
        while window.document_tabs.count():
            window._close_document_tab(0)
        QTest.qWait(20)

    def close_pane(self, pane):
        self.wait_workers()
        pane.set_document(None)
        pane.close()
        pane.deleteLater()
        QTest.qWait(20)

    def wait_for(self, condition):
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for Define-XML loading")

    def test_extract_overview_with_namespaces_and_optional_fields(self):
        result = read_define_metadata(self.path)
        self.assertEqual(result.versions, ("2.1.0",))
        self.assertEqual(result.study_names, ("Example Study",))
        self.assertEqual(result.dataset_count, 2)
        dm, ae = result.datasets
        self.assertEqual((dm.name, dm.label, dm.domain, dm.dataset_class, dm.structure, dm.variables, dm.file_reference),
                         ("DM", "Demographics", "DM", "Special Purpose", "One record per subject",
                          ("USUBJID", "SEX"), "dm.xpt"))
        self.assertEqual((ae.name, ae.label), ("AE", "Adverse Events"))
        self.path.write_text('<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3"><Study/></ODM>',
                             encoding="utf-8")
        result = read_define_metadata(self.path)
        self.assertEqual(result.versions, ())
        self.assertEqual(result.study_names, ())
        self.assertIsNone(result.dataset_count)
        self.assertEqual(result.datasets, ())
        self.path.write_text('<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3">'
                             '<Study><MetaDataVersion/></Study></ODM>', encoding="utf-8")
        self.assertEqual(read_define_metadata(self.path).dataset_count, 0)

    def test_dataset_standard_metadata_legacy_and_referenced_implementation_guides(self):
        from dataset_summary import DatasetContext
        for standard, expected in (("SDTM-IG", "SDTM"), ("ADaM", "ADaM"), ("SEND-IG", "SEND")):
            self.path.write_text(VALID.replace('d:DefineVersion="2.1.0"',
                                              'd:DefineVersion="2.0.0" d:StandardName="' + standard + '"'),
                                 encoding="utf-8")
            group = read_define_metadata(self.path).datasets[0]
            self.assertEqual(group.standards, (standard,))
            self.assertEqual(DatasetContext(group).dataset_type, expected)
        declarations = (
            '<d:Standards><d:Standard OID="S" Name="SENDIG" Type="IG"/>'
            '<d:Standard OID="A" Name="ADaMIG" Type="IG"/>'
            '<d:Standard OID="CT" Name="CDISC/NCI" Type="CT" PublishingSet="SDTM"/></d:Standards>')
        source = VALID.replace('def/v2.0', 'def/v2.1').replace(
            '<ItemGroupDef OID="one"', declarations + '<ItemGroupDef d:StandardOID="S" OID="one"')
        self.path.write_text(source, encoding="utf-8")
        groups = read_define_metadata(self.path).datasets
        self.assertEqual(groups[0].standards, ("SENDIG",))
        self.assertEqual(DatasetContext(groups[0]).dataset_type, "SEND")
        self.assertEqual(DatasetContext(groups[1]).dataset_type, "Unknown")
        self.path.write_text(source.replace('d:StandardOID="S"', 'd:StandardOID="missing"'), encoding="utf-8")
        group = read_define_metadata(self.path).datasets[0]
        self.assertEqual(group.standards, ())
        self.assertEqual(DatasetContext(group).dataset_type, "Unknown")
        self.path.write_text(source.replace('d:StandardOID="S"', 'd:StandardOID="CT"'), encoding="utf-8")
        self.assertEqual(DatasetContext(read_define_metadata(self.path).datasets[0]).dataset_type, "Unknown")
        self.path.write_text(source.replace('</d:Standards>', '<d:Standard OID="S" Name="SDTMIG" Type="IG"/></d:Standards>'),
                             encoding="utf-8")
        self.assertEqual(DatasetContext(read_define_metadata(self.path).datasets[0]).dataset_type, "Unknown")

    def test_inventory_preserves_missing_fields_translations_and_metadata_versions(self):
        self.path.write_text(
            '<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3">'
            '<Study><MetaDataVersion><ItemGroupDef Name="ADSL">'
            '<Description><TranslatedText xml:lang="fr">Francais</TranslatedText>'
            '<TranslatedText xml:lang="en-US">Subject Level</TranslatedText>'
            '<TranslatedText>Other</TranslatedText></Description></ItemGroupDef>'
            '<ItemGroupDef Name="AE"/><ItemGroupDef><Description>'
            '<TranslatedText>Unnamed</TranslatedText></Description></ItemGroupDef>'
            '</MetaDataVersion><MetaDataVersion><ItemGroupDef Name="AE">'
            '<Description><TranslatedText>Second version</TranslatedText></Description>'
            '</ItemGroupDef></MetaDataVersion></Study></ODM>', encoding="utf-8")
        result = read_define_metadata(self.path)
        self.assertEqual(result.dataset_count, 4)
        self.assertEqual(result.datasets, (
            DefineDataset("ADSL", "Subject Level"), DefineDataset("AE", ""),
            DefineDataset("", "Unnamed"), DefineDataset("AE", "Second version"),
        ))

    def test_invalid_xml_is_rejected(self):
        self.path.write_text(VALID + "<broken>", encoding="utf-8")
        with self.assertRaises(ET.ParseError):
            read_define_metadata(self.path)

    def test_details_for_define_20_and_21_and_cache(self):
        for version in ("2.0", "2.1"):
            with self.subTest(version=version):
                self.path.write_text(DETAILS.format(version=version), encoding="utf-8")
                with patch.object(define_metadata, "_read_overview", wraps=define_metadata._read_overview) as parse:
                    result = read_define_metadata(self.path)
                    self.assertIs(result, read_define_metadata(self.path))
                    self.assertEqual(parse.call_count, 1)
                    dataset = result.datasets[0]
                    self.assertEqual((dataset.name, dataset.label, dataset.dataset_class, dataset.structure,
                                      dataset.purpose, dataset.keys),
                                     ("DM", "Demographics", "Special Purpose", "One per subject",
                                      "Tabulation", ("USUBJID", "AGE")))
                    age = dataset.variable_details[0]
                    self.assertEqual((age.name, age.label, age.data_type, age.length,
                                      age.significant_digits, age.codelist, age.origin, age.method, age.comment),
                                     ("AGE", "Age in years", "integer", "8", "2", "Age categories",
                                      "CRF Collected", "Calculate age", "At screening"))
                    self.assertIn(("Annotated CRF", "2"), [(d.title, d.page) for d in dataset.documents])
                    self.assertIn("Reviewer Guide", [d.title for d in result.documents])
                    original_stat = self.path.stat()
                    self.path.write_text(DETAILS.format(version=version).replace("Demographics", "Participants"),
                                         encoding="utf-8")
                    os.utime(self.path, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
                    self.assertEqual(read_define_metadata(self.path).datasets[0].label, "Participants")
                    self.assertEqual(parse.call_count, 2)

    def test_grid_bookmarks_sorting_and_document_links(self):
        self.path.write_text(DETAILS.format(version="2.1"), encoding="utf-8")
        (self.root / "guide.txt").write_text("guide", encoding="utf-8")
        (self.root / "annotated crf.pdf").write_bytes(b"test")
        pane = DocumentViewerPane()
        pane.resize(1000, 700)
        pane.show()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane._active_define_task is None)
        self.assertEqual(pane.define_grid.rowCount(), 1)
        self.assertEqual(pane.define_grid.item(0, 5).text(), "USUBJID, AGE")
        self.assertEqual(pane.define_bookmarks.item(0).text(), "DM")
        link_cell = pane.define_grid.cellWidget(0, 6)
        self.assertIsNotNone(link_cell)
        opened = []
        pane.define_document_requested.connect(lambda path, page: opened.append((path, page)))
        link_cell.anchorClicked.emit(QUrl("document:0"))
        self.assertEqual(opened[-1], (self.root / "annotated crf.pdf", 1))
        pane._define_bookmark_clicked(pane.define_bookmarks.item(0))
        self.assertIs(pane.viewer_stack.currentWidget(), pane.define_dataset_page)
        self.assertEqual(pane.define_variable_table.rowCount(), 2)
        pane.define_variable_table.sortItems(0, Qt.SortOrder.AscendingOrder)
        self.assertEqual([pane.define_variable_table.item(i, 0).text() for i in range(2)], ["AGE", "USUBJID"])
        pane.define_variable_table.sortItems(3, Qt.SortOrder.AscendingOrder)
        self.assertEqual([pane.define_variable_table.item(i, 3).text() for i in range(2)], ["8", "20"])
        guide_index = next(i for i, doc in enumerate(pane._define_documents) if doc.title == "Reviewer Guide")
        pane.define_detail_documents.anchorClicked.emit(QUrl("document:{}".format(guide_index)))
        self.assertEqual(opened[-1], (self.root / "guide.txt", None))
        pane.show_define_inventory()
        pane._define_grid_clicked(0, 0)
        self.assertIn("DM", pane.define_dataset_text.toPlainText())
        pane.set_document(self.root / "guide.txt")
        self.assertFalse(pane.bookmarks.isHidden())
        self.assertTrue(pane.define_bookmarks.isHidden())

    def test_invalid_document_links_do_not_open(self):
        from define_metadata import DefineDocument
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.document_path = self.path
        opened = []
        pane.define_document_requested.connect(lambda *args: opened.append(args))
        (self.root / "dataset.xpt").write_bytes(b"dataset")
        with patch("desktop_app.QMessageBox.warning") as warning:
            for document in (DefineDocument("missing", "missing.pdf"),
                             DefineDocument("web", "https://example.invalid/a.pdf"),
                             DefineDocument("invalid", "http://[bad"),
                             DefineDocument("dataset", "dataset.xpt"),
                             DefineDocument("bad page", "dataset.xpt", "x")):
                pane._open_define_document(document)
            self.assertEqual(warning.call_count, 5)
        self.assertEqual(opened, [])

    def test_associated_document_links_open_in_application_viewer(self):
        self.path.write_text(DETAILS.format(version="2.0"), encoding="utf-8")
        (self.root / "guide.txt").write_text("Reviewer guide", encoding="utf-8")
        pdf_path = self.root / "annotated crf.pdf"
        pdf_path.write_bytes(text_pdf("", ""))
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(self.close_window, window)
            pane = window._add_document_tab(self.path)
            self.wait_for(lambda: pane._active_define_task is None)
            pane.define_inventory.anchorClicked.emit(QUrl("document:0"))
            pdf_pane = window._document_panes[window._document_key(pdf_path)]
            self.wait_for(lambda: pdf_pane.pdf_document.pageCount() == 2)
            self.assertEqual(pdf_pane.pdf_view.pageNavigator().currentPage(), 1)
            guide_index = next(i for i, doc in enumerate(pane._define_documents) if doc.title == "Reviewer Guide")
            pane.define_inventory.anchorClicked.emit(QUrl("document:{}".format(guide_index)))
            guide = window._document_panes[window._document_key(self.root / "guide.txt")]
            self.assertEqual(guide.text_preview.toPlainText(), "Reviewer guide")

    def test_variables_are_scoped_to_metadata_version(self):
        self.path.write_text(
            '<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3" '
            'xmlns:def="http://www.cdisc.org/ns/def/v2.1"><Study>'
            '<MetaDataVersion><ItemGroupDef Name="ADSL"><def:Class Name="ADAM"/>'
            '<ItemRef ItemOID="shared"/><ItemRef ItemOID="missing"/></ItemGroupDef>'
            '<ItemDef OID="shared" Name="AGE"/></MetaDataVersion>'
            '<MetaDataVersion><ItemDef OID="shared" Name="SEX"/>'
            '<ItemGroupDef Name="DM"><ItemRef ItemOID="shared"/></ItemGroupDef>'
            '</MetaDataVersion></Study></ODM>', encoding="utf-8")
        with self.assertLogs("define_metadata", level="WARNING") as logs:
            result = read_define_metadata(self.path)
        self.assertIn("missing", "\n".join(logs.output))
        self.assertEqual(result.datasets[0].dataset_class, "ADAM")
        self.assertEqual(result.datasets[0].variables, ("AGE",))
        self.assertEqual(result.datasets[1].variables, ("SEX",))

    def test_dataset_link_uses_mouse_and_preserves_source(self):
        source = self.path.read_bytes()
        pane = DocumentViewerPane()
        pane.resize(800, 600)
        pane.show()
        self.addCleanup(self.close_pane, pane)
        with patch("desktop_app.QDesktopServices.openUrl") as external:
            pane.set_document(self.path)
            self.wait_for(lambda: pane._active_define_task is None)
            pane.define_inventory.find("DM")
            cursor = pane.define_inventory.textCursor()
            cursor.setPosition(cursor.selectionStart())
            position = pane.define_inventory.cursorRect(cursor).center()
            self.assertEqual(pane.define_inventory.anchorAt(position), "dataset:0")
            QTest.mouseClick(pane.define_inventory.viewport(), Qt.MouseButton.LeftButton, pos=position)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_dataset_page)
            self.assertIn("Dataset file reference: dm.xpt", pane.define_dataset_text.toPlainText())
            pane.show_define_inventory()
            pane.define_inventory.anchorClicked.emit(QUrl("dataset:1"))
            self.assertIn("Dataset file reference: Not specified in define.xml",
                          pane.define_dataset_text.toPlainText())
            with patch("desktop_app.QMessageBox.warning") as warning:
                pane.define_inventory.anchorClicked.emit(QUrl("https://example.invalid"))
                warning.assert_called_once()
            external.assert_not_called()
        self.assertEqual(self.path.read_bytes(), source)

    def test_reference_resolution_is_scoped_and_ambiguous_is_not_guessed(self):
        self.path.write_text(
            '<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3" '
            'xmlns:d="http://www.cdisc.org/ns/def/v2.0" '
            'xmlns:xlink="http://www.w3.org/1999/xlink"><Study>'
            '<MetaDataVersion><ItemGroupDef Name="DM" d:ArchiveLocationID="ref"/>'
            '<d:leaf ID="ref" xlink:href="one.xpt"/>'
            '<d:leaf ID="ref" xlink:href="two.xpt"/></MetaDataVersion>'
            '<MetaDataVersion><ItemGroupDef Name="AE" d:ArchiveLocationID="ref"/>'
            '<d:leaf ID="ref" xlink:href="other.xpt"/></MetaDataVersion>'
            '</Study></ODM>', encoding="utf-8")
        with self.assertLogs("define_metadata", level="WARNING"):
            result = read_define_metadata(self.path)
        self.assertEqual([dataset.file_reference for dataset in result.datasets],
                         ["", "other.xpt"])

    def test_inventory_links_in_both_views_and_non_ectd(self):
        app_dir = self.root / "nda123456"
        sequence_dir = app_dir / "0000"
        sequence_dir.mkdir(parents=True)
        define = sequence_dir / "define.xml"
        define.write_text(VALID, encoding="utf-8")
        folder = self.root / "content"
        folder.mkdir()
        other = folder / "define.xml"
        other.write_text(VALID, encoding="utf-8")
        node = DocumentNode("define.xml", define, True, None, NodeMetadata(operation="new"))
        model = SubmissionModel(app_dir, "nda123456", "123456", [
            SubmissionSequence("0000", sequence_dir, [node])
        ])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(self.close_window, window)
            window.correspondence_service.set_folder(app_dir, folder)
            window._load_library_application(model)
            self.wait_for(lambda: not window._define_tree_tasks)
            state = window._loaded_applications[window._application_key(model)]
            def find(parent, path):
                for i in range(parent.childCount()):
                    child = parent.child(i)
                    candidate = window._define_tree_path(child)
                    if candidate == path:
                        return child
                    found = find(child, path)
                    if found is not None:
                        return found
                return None
            for mode in ("Chronology View", "Current View"):
                window.navigator_view_mode.setCurrentText(mode)
                self.wait_for(lambda: not window._define_tree_tasks)
                for path in (define, other):
                    parent = find(state.tree_item, path)
                    self.assertIsNotNone(parent)
                    self.assertEqual(parent.childCount(), 0)
                    window.tree.setCurrentItem(parent)
                    window._on_tree_item_clicked(parent, 0)
                    pane = window._document_panes[window._document_key(path)]
                    self.wait_for(lambda: pane._active_define_task is None)
                    self.assertIn('href="dataset:0"', pane.define_inventory.toHtml())
                    pane.define_inventory.anchorClicked.emit(QUrl("dataset:0"))
                    self.assertIs(pane.viewer_stack.currentWidget(), pane.define_dataset_page)
                    self.assertTrue(pane.define_dataset_text.isReadOnly())
                    text = pane.define_dataset_text.toPlainText()
                    for expected in ("Dataset Name: DM", "Dataset Label: Demographics", "Domain: DM",
                                     "Dataset Class: Special Purpose", "Structure: One record per subject",
                                     "Description: Demographics", "Dataset file reference: dm.xpt",
                                     "Variables:\nUSUBJID\nSEX"):
                        self.assertIn(expected, text)
                    pane.show_define_inventory()
                    self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)

    def test_metadata_loading_does_not_block_ui(self):
        app_dir = self.root / "nda123456"
        app_dir.mkdir()
        sequence_dir = app_dir / "0000"
        sequence_dir.mkdir()
        define = sequence_dir / "define.xml"
        define.write_text(VALID, encoding="utf-8")
        node = DocumentNode("define.xml", define, True, None, NodeMetadata(operation="new"))
        model = SubmissionModel(app_dir, "nda123456", "123456", [
            SubmissionSequence("0000", sequence_dir, [node])
        ])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        started = threading.Event()
        release = threading.Event()
        original = read_define_metadata
        def delayed(path):
            started.set()
            if not release.wait(5):
                raise ValueError("Timed out waiting for test release")
            return original(path)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch("document_viewer.read_define_metadata", side_effect=delayed):
            window = EctdWindow(settings=settings)
            self.addCleanup(self.close_window, window)
            try:
                window._load_library_application(model)
                item = window._loaded_applications[window._application_key(model)].tree_item.child(0).child(0)
                window.tree.setCurrentItem(item)
                self.wait_for(started.is_set)
                self.assertEqual(item.childCount(), 0)
                ticks = []
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, lambda: ticks.append(True))
                self.wait_for(lambda: bool(ticks))
                window.navigator_view_mode.setCurrentText("Current View")
            finally:
                release.set()
            self.wait_for(lambda: not window._define_tree_tasks)
            parent = window._loaded_applications[window._application_key(model)].tree_item.child(0)
            self.assertEqual(parent.childCount(), 0)

    def test_search_during_loading_finds_the_xml_source(self):
        started = threading.Event()
        release = threading.Event()
        original = read_define_metadata
        def delayed(path):
            started.set()
            if not release.wait(5):
                raise ValueError("Timed out waiting for test release")
            return original(path)
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        with patch("document_viewer.read_define_metadata", side_effect=delayed):
            try:
                pane.set_document(self.path)
                self.wait_for(started.is_set)
                pane.find_define_source("Demographics")
                self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
            finally:
                release.set()
            self.wait_for(lambda: pane._active_define_task is None)
            self.assertEqual(pane.text_preview.textCursor().selectedText(), "Demographics")

    def test_viewer_reset_and_empty_inventory(self):
        self.path.write_text('<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3">'
                             '<Study><MetaDataVersion/></Study></ODM>', encoding="utf-8")
        pane = DocumentViewerPane()
        self.addCleanup(self.close_pane, pane)
        pane.set_document(self.path)
        self.wait_for(lambda: pane._active_define_task is None)
        self.assertIn("No datasets found.", pane.define_inventory.toPlainText())
        text = self.root / "other.txt"
        text.write_text("Regular text", encoding="utf-8")
        pane.set_document(text)
        self.assertFalse(hasattr(pane, "define_view_button"))
        self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertEqual(pane.text_preview.toPlainText(), "Regular text")

    def test_inventory_in_new_tab_separate_window_and_search(self):
        app_dir = self.root / "nda123456"
        app_dir.mkdir()
        node = DocumentNode("Dataset definitions", self.path, True, None, NodeMetadata())
        model = SubmissionModel(app_dir, "nda123456", "123456", [
            SubmissionSequence("0000", app_dir / "0000", [node])
        ])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(self.close_window, window)
            window._load_library_application(model)
            state = window._loaded_applications[window._application_key(model)]
            item = state.tree_item.child(0).child(0)
            window._open_document_in_new_tab(item)
            pane = window.document_tabs.currentWidget()
            self.wait_for(lambda: pane._active_define_task is None)
            self.assertIn("AE - Adverse Events", pane.define_inventory.toPlainText())
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)
            window._toggle_separate_document_window(pane)
            self.assertIn(pane, window._separate_document_windows)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)
            window._toggle_separate_document_window(pane)
            window._active_search_query = "Demographics"
            window._active_search_mode = "Current Application"
            hit = SearchHit("0000", "Sequence 0000", "Dataset definitions",
                            self.path, 1, "Demographics", 0,
                            application_path=app_dir)
            window._open_search_hit(hit)
            pane = window._document_panes[window._document_key(self.path)]
            self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
            self.assertEqual(pane.text_preview.textCursor().selectedText(), "Demographics")
            pane.show_define_inventory()
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)

    def test_ectd_and_non_ectd_selection_and_error(self):
        app_dir = self.root / "nda123456"
        app_dir.mkdir()
        content = self.root / "other"
        content.mkdir()
        other = content / "DEFINE.XML"
        other.write_text(VALID, encoding="utf-8")
        node = DocumentNode("Dataset definitions", self.path, True, None, NodeMetadata())
        model = SubmissionModel(app_dir, "nda123456", "123456", [
            SubmissionSequence("0000", app_dir / "0000", [node])
        ])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(self.close_window, window)
            window.correspondence_service.set_folder(app_dir, content)
            window._load_library_application(model)
            self.wait_for(lambda: not window._define_tree_tasks)
            state = window._loaded_applications[window._application_key(model)]

            def find(parent, predicate):
                for index in range(parent.childCount()):
                    child = parent.child(index)
                    if predicate(child.data(0, Qt.ItemDataRole.UserRole)):
                        return child
                    found = find(child, predicate)
                    if found is not None:
                        return found
                return None

            def summary():
                result = {}
                for index in range(window.advanced_properties.rowCount()):
                    label = window.advanced_properties.itemAt(index, window.advanced_properties.ItemRole.LabelRole)
                    value = window.advanced_properties.itemAt(index, window.advanced_properties.ItemRole.FieldRole)
                    if label and value:
                        result[label.widget().text()] = value.widget().text()
                return result

            ectd_item = find(state.tree_item, lambda p: isinstance(p, SubmissionNodeSelection)
                             and isinstance(p.node, DocumentNode))
            window.tree.setCurrentItem(ectd_item)
            self.wait_for(lambda: "Define Version:" in summary())
            self.wait_for(lambda: window.document_tabs.currentWidget()._active_define_task is None)
            values = summary()
            self.assertEqual(values["Define Version:"], "2.1.0")
            self.assertEqual(values["Study Name:"], "Example Study")
            self.assertEqual(values["Number of Datasets:"], "2")
            self.assertNotIn("Dataset Inventory:", values)
            pane = window.document_tabs.currentWidget()
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)
            self.assertTrue(pane.define_inventory.isReadOnly())
            self.assertIn("DM - Demographics\nAE - Adverse Events",
                          pane.define_inventory.toPlainText())
            pane._show_define_source()
            self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
            self.assertIn("<ODM", pane.text_preview.toPlainText())
            pane.show_define_inventory()
            self.assertIs(pane.viewer_stack.currentWidget(), pane.define_inventory_page)
            other_item = find(state.tree_item, lambda p: isinstance(p, LifecycleTreeItem)
                              and p.event.source_document == other)
            window.tree.setCurrentItem(other_item)
            window._on_tree_item_clicked(other_item, 0)
            self.wait_for(lambda: window.document_tabs.currentWidget()._active_define_task is None)
            self.assertEqual(summary()["Number of Datasets:"], "2")
            self.assertNotIn("Dataset Inventory:", summary())
            other_pane = window.document_tabs.currentWidget()
            self.assertIs(other_pane.viewer_stack.currentWidget(), other_pane.define_inventory_page)
            self.assertIn("DM - Demographics", other_pane.define_inventory.toPlainText())

            self.path.write_text(VALID + "<broken>", encoding="utf-8")
            window.tree.setCurrentItem(ectd_item)
            self.wait_for(lambda: summary().get("Define-XML:") == "Unable to parse define.xml")
            self.assertEqual(summary()["Define-XML:"], "Unable to parse define.xml")
            self.assertNotIn("Number of Datasets:", summary())
            self.assertNotIn("Dataset Inventory:", summary())
            window.document_tabs.currentWidget().set_document(self.path)
            self.wait_for(lambda: window.document_tabs.currentWidget()._active_define_task is None)
            self.assertEqual(window.document_tabs.currentWidget().define_inventory.toPlainText(),
                             "Unable to parse define.xml")
            other.write_text(VALID + "<broken>", encoding="utf-8")
            window.tree.setCurrentItem(other_item)
            self.wait_for(lambda: summary().get("Define-XML:") == "Unable to parse define.xml")
            self.assertEqual(summary()["Define-XML:"], "Unable to parse define.xml")
            other_pane.set_document(other)
            self.wait_for(lambda: other_pane._active_define_task is None)
            self.assertEqual(other_pane.define_inventory.toPlainText(), "Unable to parse define.xml")
            other_pane._show_define_source()
            self.assertIn("<broken>", other_pane.text_preview.toPlainText())


if __name__ == "__main__":
    unittest.main()
