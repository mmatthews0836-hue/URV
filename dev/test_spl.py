import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from spl_reader import is_spl, parse_spl


SPL = """<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="urn:hl7-org:v3">
  <code code="34391-3" displayName="Human Prescription Drug Label"/>
  <title>Example labeling</title><effectiveTime value="20240125"/>
  <setId root="set-123"/><versionNumber value="4"/>
  <author><assignedEntity><representedOrganization><name>Example Labeler</name></representedOrganization></assignedEntity></author>
  <component><structuredBody>
    <component><section><title>Product Information</title>
      <subject><manufacturedProduct><manufacturedProduct>
        <code code="12345-001" codeSystem="2.16.840.1.113883.6.69"/>
        <name>Example Brand</name><formCode displayName="Tablet"/>
        <asEntityWithGeneric><genericMedicine><name>Example ingredient</name></genericMedicine></asEntityWithGeneric>
        <ingredient><ingredientSubstance><code code="ABC123" codeSystem="2.16.840.1.113883.4.9"/></ingredientSubstance></ingredient>
        <asContent><quantity value="30" unit="tablet"/><containerPackagedProduct>
          <code code="12345-001-30" codeSystem="2.16.840.1.113883.6.69"/>
          <formCode displayName="Bottle"/></containerPackagedProduct></asContent>
      </manufacturedProduct></manufacturedProduct></subject>
      <subjectOf><marketingAct><code displayName="NDA"/></marketingAct></subjectOf>
      <routeCode displayName="Oral"/>
      <text><paragraph>Use <content styleCode="Bold">carefully</content>.</paragraph>
        <table><tbody><tr><th>Strength</th><td colspan="2">10 mg</td></tr></tbody></table>
        <linkHtml href="#target">See warning</linkHtml>
        <renderMultiMedia referencedObject="picture"/>
      </text>
      <component><section><title>Warnings</title><text><paragraph ID="target">Important warning</paragraph></text></section></component>
    </section></component>
    <component><section><title>Clinical Studies</title><text><paragraph>Study details</paragraph></text></section></component>
  </structuredBody></component>
  <component><observationMedia ID="picture"><value mediaType="image/png" representation="B64">{image}</value></observationMedia></component>
</document>"""


class SplReaderTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / "label.xml"
        image = base64.b64encode(b"example image bytes").decode()
        self.path.write_text(SPL.format(image=image), encoding="utf-8")

    def test_detects_spl_without_classifying_other_hl7_or_xml(self):
        self.assertTrue(is_spl(self.path))
        for text in ('<root/>', '<ClinicalDocument xmlns="urn:hl7-org:v3"><component><structuredBody/></component></ClinicalDocument>',
                     '<document xmlns="urn:hl7-org:v3"><title>Not labeling</title></document>'):
            self.path.write_text(text, encoding="utf-8")
            self.assertFalse(is_spl(self.path))

    def test_extracts_summary_sections_tables_and_images_without_writing(self):
        before = self.path.read_bytes()
        document = parse_spl(self.path)
        fields = dict(document.fields)
        self.assertEqual(fields["Product Name"], "Example Brand")
        self.assertEqual(fields["Established Name"], "Example ingredient")
        self.assertEqual(fields["Labeler"], "Example Labeler")
        self.assertEqual(fields["Effective Date"], "2024-01-25")
        self.assertEqual(fields["NDC(s)"], "12345-001; 12345-001-30")
        self.assertEqual(fields["UNII(s)"], "ABC123")
        self.assertEqual(fields["Marketing Category"], "NDA")
        self.assertEqual(fields["Route of Administration"], "Oral")
        self.assertEqual([section.title for section in document.all_sections()],
                         ["Product Information", "Warnings", "Clinical Studies"])
        self.assertIn("<b>carefully</b>", document.sections[0].html)
        self.assertIn("<table", document.sections[0].html)
        self.assertIn('colspan="2"', document.sections[0].html)
        self.assertIn('href="#target"', document.sections[0].html)
        self.assertIn('src="urv-image:0"', document.sections[0].html)
        self.assertEqual((document.table_count, document.image_count, document.ndc_count, document.package_count),
                         (1, 1, 2, 1))
        self.assertEqual(document.images[0][1], b"example image bytes")
        self.assertEqual(self.path.read_bytes(), before)

    def test_missing_values_and_unsafe_markup(self):
        self.path.write_text(
            '<document xmlns="urn:hl7-org:v3"><component><structuredBody><component><section>'
            '<title>Section</title><text><paragraph>&lt;script&gt;bad&lt;/script&gt;</paragraph>'
            '<linkHtml href="https://example.invalid/">external</linkHtml></text>'
            '</section></component></structuredBody></component></document>', encoding="utf-8")
        document = parse_spl(self.path)
        self.assertEqual(dict(document.fields)["Product Name"], "Not Available")
        self.assertIn("&lt;script&gt;", document.sections[0].html)
        self.assertNotIn("https://", document.sections[0].html)
        self.path.write_text('<!DOCTYPE a [<!ENTITY x "x">]><document xmlns="urn:hl7-org:v3">&x;</document>', encoding="utf-8")
        with self.assertRaises(ET.ParseError):
            parse_spl(self.path)

    def test_external_image_paths_are_rejected_without_reading(self):
        text = SPL.format(image="").replace(
            '<value mediaType="image/png" representation="B64"></value>',
            '<value mediaType="image/png"><reference value="../outside.png"/></value>')
        self.path.write_text(text, encoding="utf-8")
        with patch("spl_reader.read_bytes", side_effect=AssertionError("outside image was read")):
            document = parse_spl(self.path)
        self.assertEqual(document.images, ())
        self.assertEqual(len(document.warnings), 1)
        self.assertIn("[Image unavailable]", document.sections[0].html)

    def test_embedded_image_limit_is_reported(self):
        from input_limits import InputLimitError
        with patch("spl_reader.MAX_IMAGE_BYTES", 2):
            with self.assertRaises(InputLimitError):
                parse_spl(self.path)


class SplIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.path = self.source / "label.xml"
        gif = "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
        self.path.write_text(SPL.format(image=gif).replace("image/png", "image/gif"), encoding="utf-8")

    def wait(self, condition):
        from PySide6.QtTest import QTest
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for SPL preview")

    def test_viewer_shows_summary_hierarchy_source_and_safe_image(self):
        from PySide6.QtCore import QThreadPool
        from PySide6.QtWidgets import QFormLayout
        from desktop_app import DocumentViewerPane
        pane = DocumentViewerPane()
        try:
            pane.set_document(self.path)
            self.wait(lambda: pane.spl_preview._active_task is None)
            viewer = pane.spl_preview
            self.assertIs(pane.viewer_stack.currentWidget(), viewer)
            self.assertEqual(viewer.sections.topLevelItemCount(), 2)
            self.assertEqual(viewer.sections.topLevelItem(0).child(0).text(0), "Warnings")
            self.assertEqual(viewer.summary_form.itemAt(0, QFormLayout.ItemRole.FieldRole).widget().text(),
                             "Example Brand")
            self.assertIn("Important warning", viewer.report.toPlainText())
            self.assertEqual(viewer.source.toPlainText(), self.path.read_text(encoding="utf-8"))
            self.assertTrue(viewer.source.isReadOnly())
            self.assertTrue(viewer.report.isReadOnly())
            self.assertIn("urv-image:0", viewer.report.images)
            self.assertTrue(viewer.find_section(1, "warning"))
            self.assertEqual(viewer.report.textCursor().selectedText().casefold(), "warning")
            self.assertTrue(viewer.select_heading("0.0"))
            self.assertEqual(viewer.report.textCursor().selectedText(), "Warnings")
            from PySide6.QtCore import QUrl
            viewer._open_anchor(QUrl("#target"))
            self.assertIn("target", viewer._positions)
        finally:
            QThreadPool.globalInstance().waitForDone(10000)
            pane.set_document(None)
            pane.close()
            pane.deleteLater()
            self.app.processEvents()

    def test_malformed_spl_keeps_original_source_and_reports_error(self):
        from PySide6.QtCore import QThreadPool
        from desktop_app import DocumentViewerPane
        text = '<document xmlns="urn:hl7-org:v3"><component><structuredBody><broken>'
        self.path.write_text(text, encoding="utf-8")
        pane = DocumentViewerPane()
        try:
            pane.set_document(self.path)
            self.wait(lambda: pane.spl_preview._active_task is None)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.spl_preview)
            self.assertIn("Unable to read SPL document", pane.spl_preview.report.toPlainText())
            self.assertEqual(pane.spl_preview.source.toPlainText(), text)
        finally:
            QThreadPool.globalInstance().waitForDone(10000)
            pane.set_document(None)
            pane.close()
            pane.deleteLater()
            self.app.processEvents()

    def test_stale_spl_load_does_not_replace_another_document(self):
        from PySide6.QtCore import QThreadPool
        from desktop_app import DocumentViewerPane
        other = self.source / "plain.xml"
        other.write_text("<root>Ordinary XML</root>", encoding="utf-8")
        pane = DocumentViewerPane()
        try:
            pane.set_document(self.path)
            pane.set_document(other)
            QThreadPool.globalInstance().waitForDone(10000)
            self.app.processEvents()
            self.assertIs(pane.viewer_stack.currentWidget(), pane.text_preview)
            self.assertIn("Ordinary XML", pane.text_preview.toPlainText())
        finally:
            pane.set_document(None)
            pane.close()
            pane.deleteLater()
            self.app.processEvents()

    def test_spl_changed_during_load_is_reported(self):
        from spl_viewer import SplTask
        results = []
        task = SplTask(self.path)
        task.signals.completed.connect(lambda *args: results.append(args))

        def changed(path):
            document = parse_spl(path)
            path.write_text("<changed/>", encoding="utf-8")
            return document

        with patch("spl_viewer.parse_spl", side_effect=changed):
            task.run()
        self.assertIsNone(results[0][1])
        self.assertIsNone(results[0][2])
        self.assertIn("changed while it was being read", results[0][3])

    def test_search_indexes_sections_and_summary_not_xml_markup(self):
        from desktop_app import SearchCandidate, SearchTask
        candidate = SearchCandidate("App", self.source, "0000", "Sequence 0000", "Label", self.path)
        results = []
        task = SearchTask(1, "application", "Important", [candidate], {})
        task.signals.completed.connect(lambda *args: results.append(args))
        task.run()
        hits = results[0][2]
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0].record_type, hits[0].match_source, hits[0].page_number),
                         ("Structured Product Labeling", "spl_section", 2))
        self.assertEqual(hits[0].location_label, "Warnings")
        for query in ("Example Labeler", "Example Brand", "12345-001-30"):
            results.clear()
            task = SearchTask(2, "application", query, [candidate], {})
            task.signals.completed.connect(lambda *args: results.append(args))
            task.run()
            self.assertEqual(results[0][2][0].match_source, "spl_metadata")
            self.assertEqual(results[0][4], [])

    def test_navigator_and_section_links_remain_external(self):
        from PySide6.QtCore import QPoint, QSettings, QThreadPool, Qt
        from PySide6.QtTest import QTest
        from desktop_app import ApplicationLibraryPanel, EctdWindow, SearchCandidate, SearchTask
        from node_classification import NavigatorNode
        from node_icons import getNodeIcon
        from record_link_ui import LinkDetailsDialog, PROJECT_SETTING
        from record_links import LinkManager, TextLocation
        from workspace_applications import WorkspaceApplications
        project = self.root / "project"
        project.mkdir()
        LinkManager(project, lambda: [self.source])
        request = self.source / "request.txt"
        request.write_text("FDA request", encoding="utf-8")
        before = {p: p.read_bytes() for p in (request, self.path)}
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue(PROJECT_SETTING, str(project))
        settings.setValue("license/tier", "professional")
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            try:
                model = WorkspaceApplications(settings).add("Example", "", self.source)
                window.non_ectd_folders.add_files(self.source, [self.path, request])
                window._load_library_application(model)
                item = window._find_document_tree_item(self.path, model)
                self.assertEqual(item.icon(0).cacheKey(),
                                 getNodeIcon(NavigatorNode(str(self.path), file_format="SPL Document")).cacheKey())
                payload = item.data(0, Qt.ItemDataRole.UserRole)
                self.assertEqual(payload.event.event_type, "Structured Product Labeling")
                self.assertEqual(payload.event.record_format, "SPL Document")
                self.assertEqual(payload.event.event_date.isoformat(), "2024-01-25")
                window.metadata_store.save_user_notes(self.source, self.path, "Local label notes")
                window.refresh_action.trigger()
                item = window._find_document_tree_item(self.path, window.application)
                self.assertIsNotNone(item)
                self.assertEqual(window.metadata_store.get_user_notes(self.source, self.path), "Local label notes")
                results = []
                task = SearchTask(1, "application", "Important", [
                    SearchCandidate("Example", self.source, "0000", "Sequence 0000", "Label", self.path)
                ], {})
                task.signals.completed.connect(lambda *args: results.append(args))
                task.run()
                window._active_search_query = "Important"
                window._active_search_mode = "Current Application"
                window._open_search_hit(results[0][2][0])
                pane = window._document_panes[window._document_key(self.path)]
                self.wait(lambda: pane.spl_preview._active_task is None)
                self.assertEqual(pane.spl_preview.report.textCursor().selectedText(), "Important")
                self.assertEqual(pane.spl_preview.sections.currentItem().text(0), "Warnings")
                window._open_document_from_tree(request, "Request")
                request_pane = window._document_panes[window._document_key(request)]
                request_adapter = next(a for a in window.link_controller.adapters if a.pane is request_pane)
                request_pane.text_preview.selectAll()
                window.link_controller.begin(request_adapter.capture("text", QPoint()))
                window._open_document_from_tree(self.path, "Label")
                pane = window._document_panes[window._document_key(self.path)]
                self.wait(lambda: pane.spl_preview._active_task is None)
                adapter = next(a for a in window.link_controller.adapters if a.pane is pane)
                self.assertTrue(pane.spl_preview.select_heading("0.0"))
                target = adapter.capture("spl_report", QPoint())
                self.assertIsInstance(target.location, TextLocation)
                self.assertEqual(target.text, "Warnings")
                def save(dialog):
                    dialog._save()
                    return dialog.result()
                with patch.object(LinkDetailsDialog, "exec", save):
                    window.link_controller.complete(target)
                reopened = LinkManager(project, lambda: [self.source])
                self.assertEqual(reopened.links()[0].target, target)
                pane.spl_preview.report.moveCursor(pane.spl_preview.report.textCursor().MoveOperation.Start)
                window.link_controller.navigate(target)
                self.wait(lambda: adapter.pending_destination is None)
                self.assertEqual(pane.spl_preview.report.textCursor().selectedText(), "Warnings")
                self.assertEqual(pane.spl_preview.sections.currentItem().text(0), "Warnings")
                self.assertEqual({p: p.read_bytes() for p in before}, before)
            finally:
                QThreadPool.globalInstance().waitForDone(10000)
                window.close()
                while window.document_tabs.count():
                    window.document_tabs.widget(0).set_document(None)
                    window._close_document_tab(0)
                window.deleteLater()
                QTest.qWait(250)

    def test_indexed_ectd_spl_uses_the_dedicated_icon(self):
        from PySide6.QtCore import QSettings, Qt
        from PySide6.QtTest import QTest
        from desktop_app import ApplicationLibraryPanel, EctdWindow
        from node_classification import NavigatorNode
        from node_icons import getNodeIcon
        from submission_model import load_submission
        from test_document_lifecycle import leaf, write_sequence
        write_sequence(self.source, "0000", leaf("label", "new", "label.xml"))
        sequence_path = self.source / "0000" / "label.xml"
        sequence_path.write_bytes(self.path.read_bytes())
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            try:
                model = load_submission(self.source)
                window._load_library_application(model)
                item = window._find_document_tree_item(sequence_path, model)
                self.assertIsNotNone(item)
                self.assertEqual(item.icon(0).cacheKey(),
                                 getNodeIcon(NavigatorNode(str(sequence_path), file_format="SPL Document")).cacheKey())
                sequence_item = item.parent()
                while sequence_item is not None and not hasattr(sequence_item.data(0, Qt.ItemDataRole.UserRole), "number"):
                    sequence_item = sequence_item.parent()
                self.assertIsNotNone(sequence_item)
            finally:
                window.close()
                while window.document_tabs.count():
                    window.document_tabs.widget(0).set_document(None)
                    window._close_document_tab(0)
                window.deleteLater()
                QTest.qWait(250)

    def test_application_search_worker_opens_the_matching_section(self):
        from PySide6.QtCore import QSettings, QThreadPool
        from PySide6.QtTest import QTest
        from desktop_app import ApplicationLibraryPanel, EctdWindow
        from workspace_applications import WorkspaceApplications
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("license/tier", "professional")
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            try:
                model = WorkspaceApplications(settings).add("Example", "", self.source)
                window.non_ectd_folders.add_files(self.source, [self.path])
                window._load_library_application(model)
                window.show()
                window.dock_search_scope.setCurrentText("Current Application")
                window.dock_search_field.setText("Important")
                self.wait(lambda: bool(window._search_hits) and window._pending_search is None
                          and window._search_generation not in window._search_tasks)
                hit = next(hit for hit in window._search_hits if hit.document_path == self.path)
                self.assertEqual((hit.record_type, hit.match_source, hit.location_label),
                                 ("Structured Product Labeling", "spl_section", "Warnings"))
                window._open_search_hit(hit)
                pane = window._document_panes[window._document_key(self.path)]
                self.wait(lambda: pane.spl_preview._active_task is None)
                self.assertEqual(pane.spl_preview.report.textCursor().selectedText(), "Important")
            finally:
                QThreadPool.globalInstance().waitForDone(10000)
                window.close()
                while window.document_tabs.count():
                    window.document_tabs.widget(0).set_document(None)
                    window._close_document_tab(0)
                window.deleteLater()
                QTest.qWait(250)
