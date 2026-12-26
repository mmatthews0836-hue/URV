import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import quoteattr
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from application_snapshot import application_from_snapshot, snapshot_application
from application_identifiers import structured_application_ids
from desktop_app import ApplicationLibraryPanel, EctdWindow, _submission_search_documents
from document_lifecycle import build_current_view
from ectd_v4 import FORWARD_COMPATIBILITY_OID, _context_labels
from sequence_comparison import previous_sequence
from study_tagging import build_study_catalog
from submission_model import SectionNode, SubmissionNodeSelection, SubmissionSequence, load_submission, refresh_submission
from test_document_lifecycle import leaf, write_sequence
from workspace_applications import WorkspaceApplications


ICH = "2.16.840.1.113883.3.989.2.2.1.1.6"


def context(identifier, document, code="ich_2.5", status="active", replacement=""):
    derived = (f'<derivedFrom><documentReference><id root={quoteattr(document[0])} '
               f'extension={quoteattr(document[1])}/></documentReference></derivedFrom>') if document else ""
    replace = (f'<replacementOf><relatedContextOfUse><id root={quoteattr(replacement)}/>'
               '</relatedContextOfUse></replacementOf>') if replacement else ""
    return (f'<component><priorityNumber value="1000"/><contextOfUse>'
            f'<id root={quoteattr(identifier)}/><code code={quoteattr(code)} codeSystem="{ICH}"/>'
            f'<statusCode code={quoteattr(status)}/>{replace}{derived}</contextOfUse></component>')


def definition(identifier, title, reference):
    text = (f'<text><reference value={quoteattr(reference)}/></text>') if reference is not None else ""
    return (f'<component><document><id root={quoteattr(identifier)}/>'
            f'<title value={quoteattr(title)}/>{text}</document></component>')


def write_v4(root, number, contexts, definitions="", sequence_value=None):
    folder = root / number
    folder.mkdir(parents=True, exist_ok=True)
    xml = (
        '<PORP_IN000001UV xmlns="urn:hl7-org:v3" ITSVersion="XML_1.0">'
        '<controlActProcess><subject><submissionUnit><id root="unit"/>'
        '<title value="Clinical amendment"/>' + contexts +
        '<componentOf1><sequenceNumber value=' + quoteattr(sequence_value or number) + '/>'
        '<submission><id><item root="activity"/></id><code code="type"/>'
        '<componentOf><application><id><item root="authority" extension="246810"/></id>'
        '<code code="us_application_type_4"/>'
        '<holder><applicant><sponsorOrganization><name><part value="Example Sponsor"/>'
        '</name></sponsorOrganization></applicant></holder>' + definitions +
        '</application></componentOf></submission></componentOf1>'
        '</submissionUnit></subject></controlActProcess></PORP_IN000001UV>'
    )
    (folder / "submissionunit.xml").write_text(xml, encoding="utf-8")
    return folder


def documents(sequence):
    def visit(nodes):
        for node in nodes:
            if isinstance(node, SectionNode):
                yield from visit(node.children)
            else:
                yield node
    return list(visit(sequence.nodes))


class V4ParserTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "ind246810"
        self.root.mkdir()

    def test_context_labels_are_not_shared_between_threads(self):
        labels = _context_labels()
        with ThreadPoolExecutor(max_workers=1) as pool:
            worker_labels = pool.submit(_context_labels).result()
        self.assertEqual(worker_labels, labels)
        self.assertIsNot(worker_labels, labels)

    def test_v4_only_reuse_metadata_labels_and_refresh(self):
        folder = write_v4(self.root, "1", context("c1", ("doc-a", "")),
                          definition("doc-a", "Overview", "m2/overview.txt"))
        path = folder / "m2" / "overview.txt"
        path.parent.mkdir()
        path.write_text("test text", encoding="utf-8")
        model = load_submission(self.root)
        self.assertEqual((model.identifier, model.metadata.sponsor), ("246810", "Example Sponsor"))
        self.assertEqual(model.sequences[0].format_version, "4.0")
        self.assertEqual(model.sequences[0].backbone_path, folder / "submissionunit.xml")
        self.assertEqual(documents(model.sequences[0])[0].document_path, path)
        section = model.sequences[0].nodes[0].children[0]
        self.assertIn("clinical overview", section.xml_title)
        self.assertEqual(model.sequences[0].metadata.submission_description, "Clinical amendment")
        metadata = model.sequences[0].metadata.applications[0]
        self.assertEqual(metadata.application_type, "us_application_type_4")
        self.assertEqual(metadata.application_type_display, "IND")
        self.assertEqual(structured_application_ids([(metadata.application_type, metadata.application_number)]).identifier,
                         "IND 246810")
        write_v4(self.root, "2", context("c2", ("doc-a", ""), replacement="c1"))
        refreshed = refresh_submission(model)
        self.assertEqual([s.number for s in refreshed.sequences], ["1", "2"])
        reused = documents(refreshed.sequences[1])[0]
        self.assertEqual(reused.document_path, path)
        self.assertEqual(reused.source_path, self.root / "2" / "submissionunit.xml")
        self.assertEqual(reused.metadata.attributes["replaces-context"], "c1")
        self.assertIs(previous_sequence(refreshed, refreshed.sequences[1]), refreshed.sequences[0])
        self.assertEqual((folder / "submissionunit.xml").read_text(encoding="utf-8").count("doc-a"), 2)

    def test_mixed_history_and_forward_compatible_leaf_reference(self):
        write_sequence(self.root, "0000", leaf("old", "new", "m2/old.txt", title="Legacy overview"))
        path = self.root / "0000" / "m2" / "old.txt"
        path.parent.mkdir()
        path.write_text("legacy", encoding="utf-8")
        write_v4(self.root, "1", context("legacy-cou", (FORWARD_COMPATIBILITY_OID, "0000.ich#old")))
        model = load_submission(self.root)
        self.assertEqual([s.format_version for s in model.sequences], ["3.2.2", "4.0"])
        self.assertEqual(documents(model.sequences[1])[0].document_path, path)
        self.assertEqual(documents(model.sequences[1])[0].title, "Legacy overview")

    def test_missing_unsafe_external_and_suspended_references_are_explicit(self):
        contexts = (
            context("unsafe", ("bad", "")) +
            context("missing", ("unknown", "")) +
            context("foreign", (FORWARD_COMPATIBILITY_OID, "NDA123456.0000.ich#old")) +
            context("suspended", None, status="suspended")
        )
        write_v4(self.root, "1", contexts, definition("bad", "Unsafe", "../../outside.txt"))
        nodes = documents(load_submission(self.root).sequences[0])
        self.assertEqual(len(nodes), 4)
        self.assertIn("outside", nodes[0].path_error)
        self.assertIn("could not be resolved", nodes[1].path_error)
        self.assertIn("could not be resolved", nodes[2].path_error)
        self.assertIsNone(nodes[3].document_path)
        self.assertFalse(nodes[3].has_reference)
        self.assertEqual(nodes[3].metadata.attributes["context-status"], "suspended")
        self.assertEqual(load_submission(self.root).sequences[0].document_count, 3)

    def test_future_and_ambiguous_references_are_not_guessed(self):
        write_v4(self.root, "1", context("early", ("future", "")))
        write_v4(self.root, "2", context("later", ("future", "")),
                 definition("future", "Later", "m2/later.txt"))
        model = load_submission(self.root)
        self.assertIn("could not be resolved", documents(model.sequences[0])[0].path_error)
        self.assertEqual(documents(model.sequences[1])[0].document_path, self.root / "2" / "m2" / "later.txt")
        write_sequence(self.root, "0002", leaf("v3", "new", "x.pdf"))
        with self.assertRaisesRegex(ValueError, "Ambiguous eCTD sequence"):
            load_submission(self.root)

    def test_invalid_messages_and_duplicate_definitions_fail(self):
        write_v4(self.root, "1", context("c", ("doc", "")),
                 definition("doc", "One", "one.txt") + definition("doc", "Two", "two.txt"))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_submission(self.root)
        write_v4(self.root, "1", "", sequence_value="9")
        with self.assertRaisesRegex(ValueError, "Sequence number"):
            load_submission(self.root)
        (self.root / "1" / "submissionunit.xml").write_text("<not-ectd/>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            load_submission(self.root)

    def test_title_update_retains_original_document_path(self):
        write_v4(self.root, "1", context("c1", ("doc", "")), definition("doc", "Old title", "m2/doc.pdf"))
        write_v4(self.root, "2", context("c2", ("doc", "")), definition("doc", "New title", None))
        first, second = load_submission(self.root).sequences
        self.assertEqual(documents(first)[0].title, "Old title")
        self.assertEqual(documents(second)[0].title, "New title")
        self.assertEqual(documents(second)[0].document_path, self.root / "1" / "m2" / "doc.pdf")

    def test_metadata_contacts_cover_letter_and_failed_refresh(self):
        folder = write_v4(self.root, "1", context("c", ("doc", ""), code="us_1.2"),
                          definition("doc", "Cover", "m1/cover.pdf"))
        message = folder / "submissionunit.xml"
        xml = message.read_text(encoding="utf-8").replace(
            '<code code="type"/>',
            '<code code="type"/><callBackContact><contactParty><contactPerson>'
            '<name><part value="Example"/><part value="Reviewer"/></name>'
            '<telecom><item value="tel:+15550000"/><item value="mailto:reviewer@example.invalid"/>'
            '</telecom></contactPerson></contactParty></callBackContact>',
        )
        message.write_text(xml, encoding="utf-8")
        model = load_submission(self.root)
        metadata = model.sequences[0].metadata
        self.assertEqual(metadata.contacts[0].name, "Example Reviewer")
        self.assertEqual(metadata.contacts[0].email_addresses, ["reviewer@example.invalid"])
        self.assertEqual(metadata.raw_attributes["submission[1]/id[1]"], "activity")
        self.assertEqual(EctdWindow._cover_letter_in_sequence(model.sequences[0]),
                         (folder / "m1" / "cover.pdf", "Cover"))
        invalid = self.root / "2"
        invalid.mkdir()
        (invalid / "submissionunit.xml").write_text("<invalid/>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            refresh_submission(model)
        self.assertEqual([sequence.number for sequence in model.sequences], ["1"])

    def test_uuid_reference_case_and_unsafe_xml(self):
        identifier = "A67EF0A9-5A28-4D47-9A2A-F8B82D9FA4C1"
        write_v4(self.root, "1", context("c", (identifier.lower(), "")),
                 definition(identifier, "Document", "doc.pdf"))
        self.assertEqual(documents(load_submission(self.root).sequences[0])[0].document_path,
                         self.root / "1" / "doc.pdf")
        (self.root / "1" / "submissionunit.xml").write_text(
            '<!DOCTYPE x [<!ENTITY x "unsafe">]><x>&x;</x>', encoding="utf-8"
        )
        with self.assertRaisesRegex(ET.ParseError, "Unsafe XML"):
            load_submission(self.root)

    def test_v4_derived_views_are_not_fabricated(self):
        write_v4(self.root, "1", context("c", ("d", "")), definition("d", "Doc", "doc.txt"))
        model = load_submission(self.root)
        current = build_current_view(model)
        self.assertFalse(current.records)
        self.assertIn("unavailable", current.warnings[0])
        self.assertIn("unavailable", build_study_catalog(model).warnings[0])
        restored = application_from_snapshot(snapshot_application(model))
        self.assertEqual(restored.sequences[0].format_version, "4.0")
        settings = QSettings(str(Path(self.temporary.name) / "settings.ini"), QSettings.Format.IniFormat)
        with self.assertRaisesRegex(ValueError, "eCTD"):
            WorkspaceApplications(settings).add("Already eCTD", "", self.root)


class V4UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_v4_only_library_discovery(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "ind246810"
            root.mkdir()
            write_v4(root, "1", context("c", ("d", "")), definition("d", "Document", "doc.pdf"))
            settings = QSettings(str(Path(temporary) / "settings.ini"), QSettings.Format.IniFormat)
            with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[root]):
                panel = ApplicationLibraryPanel(settings)
                try:
                    panel.scan()
                    model = next(iter(panel._applications.values()))
                    self.assertEqual(model.sequences[0].format_version, "4.0")
                finally:
                    panel.close()
                    panel.deleteLater()

    def test_discovery_sequence_navigation_search_and_warnings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "ind246810"
            root.mkdir()
            write_sequence(root, "0000", leaf("old", "new", "old.txt"))
            (root / "0000" / "old.txt").write_text("old", encoding="utf-8")
            folder = write_v4(root, "2", context("c", ("d", "")) + context("bad", ("missing", "")),
                              definition("d", "Clinical overview", "m2/overview.pdf"))
            (folder / "m2").mkdir()
            document = folder / "m2" / "overview.pdf"
            document.write_bytes(text_pdf("searchable version four"))
            write_v4(root, "10", context("c10", ("d", "")))
            (folder / "sha256.txt").write_text("technical", encoding="utf-8")
            original = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
            settings = QSettings(str(Path(temporary) / "settings.ini"), QSettings.Format.IniFormat)
            with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[]), \
                 patch.object(EctdWindow, "_start_summary_refresh"), \
                 patch.object(EctdWindow, "_schedule_document_index"):
                window = EctdWindow(settings=settings)
                window.show()
                try:
                    with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[root]):
                        window.library_panel.scan()
                    model = next(iter(window.library_panel._applications.values()))
                    self.assertEqual([s.number for s in model.sequences], ["0000", "2", "10"])
                    window._load_library_application(model)
                    state = window._loaded_applications[window._application_key(model)]
                    numbers = [state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole).number
                               for i in range(state.tree_item.childCount())
                               if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole),
                                             SubmissionSequence)]
                    self.assertEqual(numbers, ["0000", "2", "10"])
                    document_item = window._find_document_tree_item(document, model)
                    self.assertIsNotNone(document_item)
                    self.assertEqual([c.document_path for c in _submission_search_documents(model, {"2"})], [document])
                    self.assertEqual(window._sequence_lifecycle_event(root, model.sequences[1]).source_document,
                                     folder / "submissionunit.xml")
                    window._refresh_lifecycle_for_application(model)
                    self.assertIsNone(window._find_document_tree_item(folder / "sha256.txt", state.model))
                    document_item = window._find_document_tree_item(document, state.model)
                    window.tree.setCurrentItem(document_item)
                    self.assertEqual(window.document_tabs.currentWidget().document_path, document)
                    window.dock_search_scope.setCurrentText("Current Sequence")
                    window.dock_search_field.setText("searchable")
                    for _ in range(500):
                        QTest.qWait(20)
                        if window._search_hits and window._pending_search is None:
                            break
                    self.assertTrue(any(hit.document_path == document for hit in window._search_hits))
                    sequence_ten = next(
                        state.tree_item.child(i) for i in range(state.tree_item.childCount())
                        if isinstance(state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
                        and state.tree_item.child(i).data(0, Qt.ItemDataRole.UserRole).number == "10"
                    )
                    window.tree.setCurrentItem(sequence_ten)
                    window.dock_search_field.setText("version")
                    for _ in range(500):
                        QTest.qWait(20)
                        if any(hit.sequence_number == "10" for hit in window._search_hits):
                            break
                    hit = next(hit for hit in window._search_hits if hit.sequence_number == "10")
                    self.assertTrue(window._reveal_search_hit(hit))
                    selected = window.tree.currentItem().data(0, Qt.ItemDataRole.UserRole)
                    self.assertIsInstance(selected, SubmissionNodeSelection)
                    self.assertEqual(selected.sequence_number, "10")
                    pending = [state.tree_item]
                    unresolved = None
                    while pending:
                        item = pending.pop()
                        payload = item.data(0, Qt.ItemDataRole.UserRole)
                        if isinstance(payload, SubmissionNodeSelection) and getattr(payload.node, "path_error", None):
                            unresolved = item
                            break
                        pending.extend(item.child(i) for i in range(item.childCount()))
                    self.assertIsNotNone(unresolved)
                    self.assertIn("could not be resolved", unresolved.toolTip(0))
                    window.tree.setCurrentItem(unresolved)
                    self.assertTrue(any("could not be resolved" in label.text()
                                        for label in window.metadata_dock.findChildren(QLabel)))
                    window.navigator_view_mode.setCurrentText("Current View")
                    self.assertTrue(state.lifecycle_result.warnings)
                    self.assertEqual(original, {path: path.read_bytes() for path in root.rglob("*") if path.is_file()})
                finally:
                    window.close()
                    while window.document_tabs.count():
                        window._close_document_tab(0)
                    window.deleteLater()
                    QTest.qWait(250)


if __name__ == "__main__":
    unittest.main()
