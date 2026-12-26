import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QThreadPool, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop_app import ApplicationLibraryPanel, DocumentViewerPane, EctdWindow, SearchHit
from icsr_reader import H, SafetyCase, is_icsr, parse_icsr, read_xml_source
from mock_paths import REFERENCE_MATERIALS
from submission_model import DocumentNode, NodeMetadata, SubmissionModel, SubmissionSequence


FIXTURES = REFERENCE_MATERIALS / "ICH E2B-R3 technical docs" / "FDA test instances"
SCENARIO = FIXTURES / "FAERS2022Scenario3.xml"


class IcsrViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def wait_for(self, condition):
        for _ in range(500):
            if condition():
                return
            QTest.qWait(10)
        self.fail("Timed out waiting for safety report")

    def pane(self):
        pane = DocumentViewerPane()
        def cleanup():
            QThreadPool.globalInstance().waitForDone(10000)
            self.app.processEvents()
            pane.set_document(None)
            pane.close()
            pane.deleteLater()
            self.app.processEvents()
        self.addCleanup(cleanup)
        return pane

    def test_fda_case_fields_and_references(self):
        self.assertTrue(is_icsr(SCENARIO))
        cases = parse_icsr(SCENARIO)
        self.assertEqual(len(cases), 1)
        sections = cases[0].sections
        info = dict(next(rows for title, rows in sections if title == "Case Information"))
        patient = dict(next(rows for title, rows in sections if title == "Patient"))
        self.assertEqual(info["Case ID"], "US-APHARMA-8744554B")
        self.assertEqual(info["Expedited Reporting Status"], "Yes")
        self.assertNotIn("Initial/Follow-up Status", info)
        self.assertEqual(patient["Age"], "48 years")
        self.assertEqual(patient["Medical History / Conditions Text"], "None")
        products = [dict(rows) for title, rows in sections if title == "Products"]
        self.assertEqual([(p["Product Name"], p["Role"]) for p in products],
                         [("MK-001", "Suspect"), ("Drug B", "Suspect"), ("Drug C", "Concomitant")])
        self.assertEqual(products[0]["Indication"], "Embolism venous")
        assessments = [dict(rows) for title, rows in sections if title == "Causality Assessments"]
        self.assertEqual(len(assessments), 4)
        self.assertEqual(assessments[-1]["Product"], "Drug B")
        self.assertEqual(assessments[-1]["Assessment"], "Not Suspected")
        reactions = [dict(rows) for title, rows in sections if title == "Reactions / Events"]
        self.assertEqual(len(reactions), 2)
        self.assertIn("MedDRA code", reactions[0]["Reported Event / MedDRA Code"])
        self.assertNotIn("Preferred Term", reactions[0])

    def test_multiple_cases_missing_fields_and_invalid_xml(self):
        root = ET.parse(SCENARIO).getroot()
        subject = root.find(".//" + H + "controlActProcess/" + H + "subject")
        event = subject.find(H + "investigationEvent")
        second = ET.fromstring(ET.tostring(event))
        second.find(H + "id").set("extension", "SECOND")
        control = root.find(".//" + H + "controlActProcess")
        subject2 = ET.SubElement(control, H + "subject")
        subject2.append(second)
        path = self.root / "batch.xml"
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
        cases = parse_icsr(path)
        self.assertEqual(len(cases), 2)
        self.assertEqual(dict(cases[1].sections[0][1])["Case ID"], "SECOND")
        path.write_text('<PORR_IN049016UV xmlns="urn:hl7-org:v3"><controlActProcess><subject><investigationEvent/></subject></controlActProcess></PORR_IN049016UV>', encoding="utf-8")
        self.assertEqual(parse_icsr(path)[0].sections, ())
        path.write_text('<PORR_IN049016UV xmlns="urn:hl7-org:v3"><broken>', encoding="utf-8")
        self.assertTrue(is_icsr(path))
        with self.assertRaises(ET.ParseError):
            parse_icsr(path)

    def test_source_encoding_and_non_icsr(self):
        path = self.root / "other.xml"
        text = '<?xml version="1.0" encoding="UTF-16"?><root>café</root>'
        path.write_bytes(text.encode("utf-16"))
        self.assertEqual(read_xml_source(path), text)
        self.assertFalse(is_icsr(path))

    def test_references_distinguish_extensions_on_same_root(self):
        root = ET.parse(SCENARIO).getroot()
        references = root.findall(".//" + H + "productUseReference/" + H + "id")
        references += root.findall(".//" + H + "adverseEffectReference/" + H + "id")
        roots = {item.get("root") for item in references}
        for item in root.iter(H + "id"):
            old_root = item.get("root")
            if old_root in roots:
                item.set("root", "1.2.3")
                item.set("extension", old_root)
        path = self.root / "shared-root.xml"
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
        sections = parse_icsr(path)[0].sections
        products = [dict(rows) for title, rows in sections if title == "Products"]
        self.assertEqual([p["Role"] for p in products], ["Suspect", "Suspect", "Concomitant"])
        assessments = [dict(rows) for title, rows in sections if title == "Causality Assessments"]
        self.assertEqual([a["Product"] for a in assessments], ["MK-001", "MK-001", "Drug B", "Drug B"])
        self.assertNotEqual(assessments[0]["Event"], assessments[1]["Event"])

    def test_report_raw_search_copy_and_stale_result(self):
        pane = self.pane()
        pane.set_document(SCENARIO)
        pane.find_icsr_source("MK-001")
        self.wait_for(lambda: pane._active_icsr_task is None)
        self.assertEqual(pane.icsr_tabs.currentWidget(), pane.icsr_raw_page)
        self.assertEqual(pane.icsr_source.textCursor().selectedText(), "MK-001")
        pane.icsr_copy_selection()
        self.assertEqual(self.app.clipboard().text(), "MK-001")
        self.assertTrue(pane.icsr_source.isReadOnly())
        pane.icsr_tabs.setCurrentIndex(0)
        self.assertIn("US-APHARMA-8744554B", pane.icsr_report.toPlainText())
        self.assertIn("Drug B", pane.icsr_report.toPlainText())
        pane.set_document(SCENARIO)
        other = self.root / "plain.xml"
        other.write_text("<root>ordinary XML</root>", encoding="utf-8")
        pane.set_document(other)
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.assertEqual(pane.viewer_stack.currentWidget(), pane.text_preview)
        self.assertIn("ordinary XML", pane.text_preview.toPlainText())

    def test_invalid_icsr_keeps_raw_source(self):
        path = self.root / "broken.xml"
        path.write_text('<PORR_IN049016UV xmlns="urn:hl7-org:v3"><broken>', encoding="utf-8")
        pane = self.pane()
        pane.set_document(path)
        self.wait_for(lambda: pane._active_icsr_task is None)
        self.assertIn("Unable to parse", pane.icsr_report.toPlainText())
        pane.icsr_tabs.setCurrentWidget(pane.icsr_raw_page)
        self.assertIn("<broken>", pane.icsr_source.toPlainText())
        self.assertEqual(pane.icsr_bookmarks.topLevelItemCount(), 0)

    def test_safety_report_formats_dates_without_changing_case_data(self):
        pane = self.pane()
        case = SafetyCase(sections=(
            ("Case Information", (("Receipt Date", "2024-09-07"),
                                  ("Most Recent Information Date", "2026-01-03"))),
            ("Reactions / Events", (("Event Start Date", "2025-12-31"),)),
        ))
        pane._render_icsr_cases((case,))
        report = pane.icsr_report.toPlainText()
        for expected in ("2024 SEP 07", "2026 JAN 03", "2025 DEC 31"):
            self.assertIn(expected, report)
        self.assertEqual(case.sections[0][1][0][1], "2024-09-07")

    def test_bookmarks_navigate_highlight_and_reset(self):
        pane = self.pane()
        pane.resize(850, 500)
        pane.show()
        pane.set_document(SCENARIO)
        self.wait_for(lambda: pane._active_icsr_task is None)
        tree = pane.icsr_bookmarks
        headings = [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
        self.assertEqual(headings, ["Case Summary", "Case Information", "Patient", "Reactions / Events",
                                    "Products", "Causality Assessments", "Narrative", "Reporter Information"])
        products = tree.topLevelItem(headings.index("Products"))
        self.assertEqual([products.child(i).text(0) for i in range(products.childCount())],
                         ["MK-001 (Suspect)", "Drug B (Suspect)", "Drug C (Concomitant)"])
        reactions = tree.topLevelItem(headings.index("Reactions / Events"))
        self.assertEqual(reactions.childCount(), 2)
        self.assertIn("MedDRA code", reactions.child(0).text(0))
        assessments = tree.topLevelItem(headings.index("Causality Assessments"))
        self.assertEqual(assessments.childCount(), 4)
        self.assertIn("Drug B", assessments.child(2).text(0))
        for index in range(tree.topLevelItemCount()):
            section = tree.topLevelItem(index)
            for item in [section] + [section.child(i) for i in range(section.childCount())]:
                pane._icsr_bookmark_clicked(item, 0)
                selections = pane.icsr_report.extraSelections()
                self.assertEqual(len(selections), 1, item.text(0))
                self.assertIn(item.text(0), selections[0].cursor.selectedText())
        pane.icsr_tabs.setCurrentWidget(pane.icsr_raw_page)
        child = products.child(1)
        tree.scrollToItem(child)
        QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualItemRect(child).center())
        self.assertIs(pane.icsr_tabs.currentWidget(), pane.icsr_report)
        selections = pane.icsr_report.extraSelections()
        self.assertEqual(len(selections), 1)
        self.assertIn("Drug B", selections[0].cursor.selectedText())
        self.assertNotIn("Drug C", selections[0].cursor.selectedText())
        self.assertGreater(pane.icsr_report.verticalScrollBar().value(), 0)
        QTest.qWait(1900)
        self.assertEqual(pane.icsr_report.extraSelections(), [])
        other = self.root / "other.xml"
        other.write_text("<root/>", encoding="utf-8")
        pane.set_document(other)
        self.assertTrue(tree.isHidden())
        self.assertEqual(tree.topLevelItemCount(), 0)

    def test_bookmarks_omit_empty_sections_and_separate_cases(self):
        pane = self.pane()
        first = SafetyCase((("Patient", (("Age", "20 years"),)),))
        second = SafetyCase((("Products", (("Role", "Suspect"),)),))
        pane._render_icsr_cases((first, second, SafetyCase(())))
        tree = pane.icsr_bookmarks
        self.assertEqual(tree.topLevelItemCount(), 2)
        case1, case2 = tree.topLevelItem(0), tree.topLevelItem(1)
        self.assertEqual([case1.child(i).text(0) for i in range(case1.childCount())],
                         ["Case Summary", "Patient"])
        self.assertEqual([case2.child(i).text(0) for i in range(case2.childCount())],
                         ["Case Summary", "Products"])
        pane._icsr_bookmark_clicked(case1.child(1), 0)
        selections = pane.icsr_report.extraSelections()
        self.assertIn("20 years", selections[0].cursor.selectedText())
        self.assertNotIn("Suspect", selections[0].cursor.selectedText())

    def test_application_search_and_separate_window(self):
        app_dir = self.root / "nda123456"
        app_dir.mkdir()
        node = DocumentNode("Safety report", SCENARIO, True, None, NodeMetadata())
        model = SubmissionModel(app_dir, "nda123456", "123456", [
            SubmissionSequence("0000", app_dir / "0000", [node])
        ])
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            def cleanup():
                QThreadPool.globalInstance().waitForDone(10000)
                self.app.processEvents()
                window.close()
                while window.document_tabs.count():
                    window._close_document_tab(0)
                QTest.qWait(20)
            self.addCleanup(cleanup)
            window._load_library_application(model)
            window._active_search_query = "MK-001"
            window._active_search_mode = "Current Application"
            hit = SearchHit("0000", "Sequence 0000", "Safety report", SCENARIO, 1, "MK-001", 0,
                            application_path=app_dir)
            window._open_search_hit(hit)
            pane = window._document_panes[window._document_key(SCENARIO)]
            self.wait_for(lambda: pane._active_icsr_task is None)
            self.assertIs(pane.icsr_tabs.currentWidget(), pane.icsr_report)
            self.assertEqual(pane.icsr_report.textCursor().selectedText(), "MK-001")
            self.assertTrue(pane.reveal_action.isEnabled())
            pane.reveal_action.trigger()
            self.assertEqual(
                window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole)
                .node.document_path, SCENARIO,
            )
            self.assertEqual(pane.icsr_report.textCursor().selectedText(), "MK-001")
            pane.separate_window_action.trigger()
            self.assertIn(pane, window._separate_document_windows)
            self.assertIs(pane.viewer_stack.currentWidget(), pane.icsr_tabs)
            window._toggle_separate_document_window(pane)

    def test_large_fda_fixture_loads_without_attachment_in_report(self):
        pane = self.pane()
        pane.set_document(FIXTURES / "FAERS2022Scenario6.xml")
        self.wait_for(lambda: pane._active_icsr_task is None)
        self.assertNotIn("Unable to parse", pane.icsr_report.toPlainText())
        self.assertLess(len(pane.icsr_report.toPlainText()), 100000)
        self.assertIsNotNone(pane._icsr_source_text)
        patient = dict(next(rows for title, rows in parse_icsr(
            FIXTURES / "FAERS2022Scenario6.xml")[0].sections if title == "Patient"))
        self.assertIn("10061122", patient["Concurrent Conditions"])


if __name__ == "__main__":
    unittest.main()
