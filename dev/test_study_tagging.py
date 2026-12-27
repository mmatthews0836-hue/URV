import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date
from unittest.mock import patch
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import pdf_page_texts
from openpyxl import load_workbook
from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFormLayout, QTreeWidgetItem

from application_snapshot import snapshot_application
from desktop_app import ApplicationLibraryPanel, EctdWindow, SearchHit, StudySelection, _submission_search_documents
from hidden_records import new_hidden_record
from report_export import export_report
from study_tagging import build_study_catalog, build_study_inventory_report, is_stf, read_stf
from study_ui import StfPreview, StudyInventoryDialog, StudyTask, _InventoryTask
from submission_model import SubmissionModel, SubmissionNodeSelection, load_submission
from test_document_lifecycle import leaf


def stf(references, study_id="STUDY-A", title="Fictional Study"):
    contents = "".join(
        '<doc-content xlink:href="{}"><file-tag name="{}" info-type="ich"/></doc-content>'.format(
            escape(href, {'"': "&quot;"}), escape(tag, {'"': "&quot;"}))
        for href, tag in references
    )
    return (
        '<?xml version="1.0"?><!DOCTYPE ectd:study SYSTEM "ich-stf-v2-2.dtd">'
        '<ectd:study xmlns:ectd="http://www.ich.org/ectd" xmlns:xlink="http://www.w3.org/1999/xlink" dtd-version="2.2">'
        '<study-identifier><title>' + escape(title) + '</title><study-id>' + escape(study_id) +
        '</study-id><category name="study type" info-type="ich">phase 1</category></study-identifier>'
        '<study-document>' + contents + '</study-document></ectd:study>'
    )


class StudyTaggingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "nda123456"
        self.write_sequence("0000",
            leaf("s0", "new", "m5/stf-a.xml") +
            leaf("p0", "new", "protocol.txt", title="Protocol v1") +
            leaf("c0", "new", "report.txt", title="Study report"))
        self.write_sequence("0001",
            leaf("s1", "append", "m5/stf-a.xml", "../0000/index.xml#s0") +
            leaf("p1", "replace", "protocol.txt", "../0000/index.xml#p0", "Protocol v2") +
            leaf("d1", "new", "dataset.txt", title="Dataset"))
        self.write_sequence("0002",
            leaf("c2", "delete", modified="../0000/index.xml#c0", title="Report deletion") +
            leaf("d2", "append", "appendix.txt", "../0001/index.xml#d1", "Dataset supplement"))
        self.write("0000/m5/stf-a.xml", stf((("../index.xml#p0", "protocol"), ("#c0", "study-report"))))
        self.write("0001/m5/stf-a.xml", stf((("../index.xml#p1", "protocol"), ("../index.xml#d1", "data-tabulation-dataset"))))
        for path in ("0000/protocol.txt", "0000/report.txt", "0001/protocol.txt", "0001/dataset.txt", "0002/appendix.txt"):
            self.write(path, "Fictional document content")
        self.model = load_submission(self.root)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_sequence(self, number, leaves):
        self.write(number + "/index.xml",
            '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<m5-clinical-study-reports><m5-3-clinical-study-reports>' + leaves +
            '</m5-3-clinical-study-reports></m5-clinical-study-reports></ectd:ectd>')

    def wait_for(self, predicate):
        for _ in range(250):
            if predicate():
                return
            self.app.processEvents()
            time.sleep(0.01)
        self.fail("Timed out waiting for study task.")

    def window(self):
        for target in ("scan",):
            mock = patch.object(ApplicationLibraryPanel, target)
            mock.start()
            self.addCleanup(mock.stop)
        for target in ("_schedule_document_index", "_start_summary_refresh"):
            mock = patch.object(EctdWindow, target)
            mock.start()
            self.addCleanup(mock.stop)
        settings = QSettings(str(self.base / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("license/tier", "professional")
        window = EctdWindow(settings=settings)
        window._load_library_application(self.model)
        def cleanup():
            self.wait_for(lambda: not window._study_tasks)
            for pane in window._document_panes.values():
                self.wait_for(lambda: not pane.stf_preview._tasks)
            window.close()
            window.deleteLater()
            QTest.qWait(20)
        self.addCleanup(cleanup)
        return window

    def test_parse_categories_tags_and_dtd_without_fetching_external_resources(self):
        path = self.root / "0000" / "m5" / "stf-a.xml"
        self.assertTrue(is_stf(path))
        metadata = read_stf(path)
        self.assertEqual(metadata.study_id, "STUDY-A")
        self.assertEqual(metadata.version, "2.2")
        self.assertEqual(metadata.categories[0].display, "study type: phase 1 [ich]")
        self.assertEqual(metadata.references[0].tags[0].name, "protocol")
        self.assertEqual(metadata.references[0].href, "../index.xml#p0")
        self.assertFalse(is_stf(self.root / "0000" / "index.xml"))

    def test_lifecycle_links_drive_current_documents_and_cross_sequence_history(self):
        catalog = build_study_catalog(self.model)
        self.assertEqual(len(catalog.studies), 1)
        study = catalog.studies[0]
        self.assertEqual([revision.record.sequence.number for revision in study.revisions], ["0000", "0001"])
        self.assertEqual({doc.record.leaf_id for doc in study.current_documents}, {"p1", "d1", "d2"})
        status = {doc.record.leaf_id: doc.record.status for doc in study.documents}
        self.assertEqual(status, {"p0": "replaced", "c0": "deleted", "p1": "active", "d1": "active", "c2": "delete", "d2": "active"})
        supplement = next(doc for doc in study.documents if doc.record.leaf_id == "d2")
        self.assertEqual(supplement.reference.tags[0].name, "data-tabulation-dataset")
        self.assertTrue(any("Fragment-only" in warning for warning in catalog.warnings))
        self.assertIn("STUDY-A", catalog.document_metadata()[("0001", self.root / "0001" / "protocol.txt")])

    def test_independent_ids_branches_and_applications_do_not_merge_by_title(self):
        self.write_sequence("0002",
            leaf("other", "new", "m5/stf-b.xml") + leaf("independent", "new", "m5/stf-c.xml"))
        self.write("0002/m5/stf-b.xml", stf((), "STUDY-B"))
        self.write("0002/m5/stf-c.xml", stf((), "STUDY-A"))
        catalog = build_study_catalog(load_submission(self.root))
        self.assertEqual([study.study_id for study in catalog.studies], ["STUDY-A", "STUDY-A", "STUDY-B"])
        self.assertTrue(any("independent STF branches" in warning for warning in catalog.warnings))
        report = build_study_inventory_report((("Application one", catalog), ("Application two", catalog)), date.today())
        self.assertEqual({row.application_name for row in report.rows}, {"Application one", "Application two"})

    def test_invalid_ambiguous_future_and_missing_references_remain_explicit(self):
        self.write_sequence("0000",
            leaf("s0", "new", "m5/stf-a.xml") + leaf("dup", "new", "protocol.txt") +
            leaf("dup", "new", "report.txt") + leaf("missing", "new", "absent.txt"))
        self.write("0000/m5/stf-a.xml", stf((
            ("../index.xml#dup", "protocol"),
            ("../../../outside.xml#leaf", "study-report"),
            ("https://example.invalid/index.xml#leaf", "study-report"),
            ("../index.xml#absent", "study-report"),
            ("../../0001/index.xml#d1", "dataset"),
            ("../index.xml#missing", "study-report"),
        )))
        catalog = build_study_catalog(load_submission(self.root))
        documents = catalog.studies[0].revisions[0].documents
        self.assertTrue(all(doc.findings for doc in documents))
        self.assertEqual(sum(doc.record is None for doc in documents), 5)
        text = "\n".join(catalog.warnings)
        for expected in ("ambiguous", "outside", "relative XML path", "future sequence", "missing"):
            self.assertIn(expected, text)

    def test_replace_and_delete_stf_project_membership_without_losing_history(self):
        self.write_sequence("0001",
            leaf("s1", "replace", "m5/stf-a.xml", "../0000/index.xml#s0") +
            leaf("p1", "replace", "protocol.txt", "../0000/index.xml#p0") +
            leaf("d1", "new", "dataset.txt"))
        self.write_sequence("0002", leaf("d2", "append", "appendix.txt", "../0001/index.xml#d1"))
        study = build_study_catalog(load_submission(self.root)).studies[0]
        self.assertNotIn("c0", {doc.record.leaf_id for doc in study.current_documents})
        self.assertIn("c0", {doc.record.leaf_id for doc in study.documents})
        self.write_sequence("0003", leaf("s3", "delete", modified="../0001/index.xml#s1"))
        study = build_study_catalog(load_submission(self.root)).studies[0]
        self.assertEqual(study.current_documents, ())
        self.assertEqual(study.lifecycle_events[-1].operation, "delete")
        self.assertGreater(len(study.documents), 0)

    def test_sequence_scoped_history_excludes_future_changes(self):
        study = build_study_catalog(self.model, as_of_sequence="0000").studies[0]
        self.assertEqual({doc.record.leaf_id for doc in study.current_documents}, {"p0", "c0"})
        self.assertEqual({doc.record.status for doc in study.documents}, {"active"})
        self.assertEqual(len(study.revisions), 1)
        with self.assertRaisesRegex(ValueError, "not loaded"):
            build_study_catalog(self.model, as_of_sequence="9999")

    def test_history_follows_already_tagged_replacements_and_reports_missing_successors(self):
        self.write_sequence("0002",
            leaf("s2", "replace", "m5/stf-a.xml", "../0001/index.xml#s1") +
            leaf("d2", "append", "absent.txt", "../0001/index.xml#d1"))
        self.write("0002/m5/stf-a.xml", stf((("../../0000/index.xml#p0", "protocol"),
                                            ("../../0001/index.xml#d1", "data-tabulation-dataset"))))
        study = build_study_catalog(load_submission(self.root)).studies[0]
        self.assertIn("p1", {doc.record.leaf_id for doc in study.current_documents})
        successor = next(doc for doc in study.documents if doc.record.leaf_id == "d2")
        self.assertEqual(successor.findings, ("Referenced document is missing.",))
        self.assertTrue(any("superseded" in finding for finding in study.findings))

    def test_malformed_entity_and_structure_limit_failures_are_visible(self):
        path = self.root / "0000" / "m5" / "stf-a.xml"
        self.write("0000/m5/stf-a.xml", "<ectd:study")
        catalog = build_study_catalog(self.model)
        self.assertTrue(any("STF" in warning and "stf-a.xml" in warning for warning in catalog.warnings))
        self.write("0000/m5/stf-a.xml",
            '<!DOCTYPE study [<!ENTITY xxe SYSTEM "file:///private">]>'
            '<ectd:study xmlns:ectd="http://www.ich.org/ectd">&xxe;</ectd:study>')
        with self.assertRaises(ET.ParseError):
            read_stf(path)
        self.write("0000/m5/stf-a.xml", stf((("../index.xml#p0", "protocol"),)))
        with patch("input_limits.MAX_XML_DEPTH", 3), self.assertRaises(ET.ParseError):
            read_stf(path)

    def test_structured_preview_source_links_and_missing_file_error(self):
        preview = StfPreview()
        self.addCleanup(preview.deleteLater)
        preview.set_file(self.root / "0000" / "m5" / "stf-a.xml", self.model)
        self.wait_for(lambda: preview._active_task is None)
        self.assertIn("STUDY-A", preview.overview.toPlainText())
        self.assertIn("protocol", preview.overview.toPlainText())
        self.assertIn("<ectd:study", preview.source.toPlainText())
        opened = []
        preview.document_requested.connect(lambda path, page: opened.append((path, page)))
        preview._open_link(QUrl("study-document:0"))
        self.assertEqual(opened, [(self.root / "0000" / "protocol.txt", None)])
        (self.root / "0000" / "protocol.txt").unlink()
        with patch("study_ui.QMessageBox.warning") as warning:
            preview._open_link(QUrl("study-document:0"))
        warning.assert_called_once()
        self.assertEqual(len(opened), 1)
        preview.find_match("STUDY-A", in_source=True)
        self.assertEqual(preview.currentIndex(), 1)
        self.assertEqual(preview.source.textCursor().selectedText(), "STUDY-A")

    def test_study_view_reuses_existing_document_navigation_and_preserves_other_views(self):
        window = self.window()
        state = window._loaded_applications[window._application_key(self.model)]
        actual_sequences = state.tree_item.childCount()
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        window.navigator_view_mode.setCurrentText("Study View")
        self.wait_for(lambda: state.study_catalog is not None)
        root = state.tree_item.child(0)
        self.assertIsInstance(root.data(0, Qt.ItemDataRole.UserRole), StudySelection)
        self.assertEqual(root.parent(), state.tree_item)
        window.tree.setCurrentItem(root)
        pane = window._active_document_pane
        self.wait_for(lambda: pane.stf_preview._active_task is None)
        self.wait_for(lambda: not window._record_metadata_tasks)
        notes = window.properties.itemAt(10, QFormLayout.ItemRole.FieldRole).widget()
        self.assertTrue(notes.edit_button.isEnabled())
        notes.edit_button.click()
        notes.editor.setPlainText("Study note")
        notes.buttons.button(QDialogButtonBox.StandardButton.Save).click()
        self.assertEqual(window.metadata_store.get_user_notes(
            self.root, self.root / "0001" / "m5" / "stf-a.xml"), "Study note")
        self.assertIs(pane.viewer_stack.currentWidget(), pane.stf_preview)
        self.assertIn("Current Study Documents", pane.stf_preview.overview.toPlainText())
        self.assertIn("Document History", pane.stf_preview.overview.toPlainText())
        protocol_group = next(root.child(index) for index in range(root.childCount())
                              if root.child(index).text(0) == "protocol")
        protocol = protocol_group.child(0)
        self.assertIsInstance(protocol.data(0, Qt.ItemDataRole.UserRole), SubmissionNodeSelection)
        window.tree.setCurrentItem(protocol)
        self.assertEqual(window._active_document_pane.document_path, self.root / "0001" / "protocol.txt")
        window.navigator_view_mode.setCurrentText("Chronology View")
        self.assertEqual(state.tree_item.childCount(), actual_sequences)
        window.navigator_view_mode.setCurrentText("Current View")
        self.assertIsNotNone(state.lifecycle_result)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_hidden_study_keeps_independent_documents_and_removes_study_search_metadata(self):
        window = self.window()
        state = window._loaded_applications[window._application_key(self.model)]
        window.navigator_view_mode.setCurrentText("Study View")
        self.wait_for(lambda: state.study_catalog is not None)
        study_item = state.tree_item.child(0)
        study = study_item.data(0, Qt.ItemDataRole.UserRole).study
        window._hide_tree_record(study_item)
        self.assertTrue(study_item.isHidden())
        window.navigator_view_mode.setCurrentText("Chronology View")
        path = self.root / "0001" / "protocol.txt"
        independent = window._find_document_tree_item(path, self.model)
        self.assertIsNotNone(independent)
        self.assertFalse(independent.isHidden())
        window.navigator_view_mode.setCurrentText("Study View")
        self.wait_for(lambda: state.study_task is None and state.study_catalog is not None)
        self.assertTrue(state.tree_item.child(0).isHidden())
        candidates = _submission_search_documents(self.model)
        snapshot = snapshot_application(self.model)
        snapshot["hidden_studies"] = [study.key]
        request = {
            "generation": 1, "mode": "All Loaded Applications", "query": "STUDY-A",
            "candidates": [dict(
                application_title=item.application_title, application_path=str(item.application_path),
                sequence_number=item.sequence_number, sequence_title=item.sequence_title,
                document_title=item.document_title, document_path=str(item.document_path),
                metadata_text=item.metadata_text,
            ) for item in candidates],
            "correspondence": [], "study_applications": [snapshot],
        }
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")), "--search-worker"],
            input=json.dumps(request), text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        hits = [hit for line in result.stdout.splitlines()
                for message in [json.loads(line)] if message["type"] == "hits"
                for hit in message["hits"]]
        self.assertFalse(any(hit["document_title"] == "Dataset supplement" for hit in hits))

    def test_inventory_excludes_hidden_study_and_hidden_document(self):
        study = build_study_catalog(self.model).studies[0]
        path = self.root / "0001" / "protocol.txt"
        def generate(record):
            task = _InventoryTask((("Product", self.model),),
                                  {str(self.root.resolve()).casefold(): (record,)})
            results = []
            task.signals.completed.connect(lambda report, error: results.append((report, error)))
            task.run()
            self.assertEqual(results[0][1], "")
            return results[0][0]
        hidden_file = new_hidden_record(self.root, "file", str(path.resolve()).casefold(),
                                        "Protocol v2", "File", path)
        report = generate(hidden_file)
        self.assertNotIn(str(path), str(report.rows))
        self.assertIn("Protocol v1", str(report.rows))
        self.assertTrue(any("excluded" in warning for warning in report.warnings))
        hidden_study = new_hidden_record(self.root, "study", study.key, study.study_id,
                                         "Study", self.root)
        self.assertEqual(generate(hidden_study).rows, ())

    def test_study_overview_updates_when_document_is_hidden_and_restored(self):
        window = self.window()
        state = window._loaded_applications[window._application_key(self.model)]
        window.navigator_view_mode.setCurrentText("Study View")
        self.wait_for(lambda: state.study_catalog is not None)
        window.tree.setCurrentItem(state.tree_item.child(0))
        pane = window._active_document_pane
        self.wait_for(lambda: pane.stf_preview._active_task is None)
        self.assertIn("Protocol v2", pane.stf_preview.overview.toPlainText())
        path = self.root / "0001" / "protocol.txt"
        hidden = new_hidden_record(self.root, "file", str(path.resolve()).casefold(),
                                   "Protocol v2", "File", path)
        window.hidden_records.hide(hidden)
        window._hidden_records_changed()
        self.assertNotIn("Protocol v2", pane.stf_preview.overview.toPlainText())
        self.assertIn("Protocol v1", pane.stf_preview.overview.toPlainText())
        window.hidden_records.unhide({hidden.identity})
        window._hidden_records_changed()
        self.assertIn("Protocol v2", pane.stf_preview.overview.toPlainText())

    def test_standalone_preview_and_stale_tasks_never_open_guessed_documents(self):
        preview = StfPreview()
        self.addCleanup(preview.deleteLater)
        preview.set_file(self.root / "0000" / "m5" / "stf-a.xml", None)
        self.wait_for(lambda: preview._active_task is None)
        self.assertIn("Load the containing application", preview.overview.toPlainText())
        with patch("study_ui.QMessageBox.warning") as warning:
            preview._open_link(QUrl("study-document:0"))
        warning.assert_called_once()
        preview.set_file(self.root / "0000" / "m5" / "stf-a.xml", self.model)
        preview.clear_preview()
        self.wait_for(lambda: not preview._tasks)
        self.assertEqual(preview.overview.toPlainText(), "")

    def test_late_catalog_completion_preserves_planning_file_selection_and_notes_draft(self):
        window = self.window()
        state = window._loaded_applications[window._application_key(self.model)]
        window.navigator_view_mode.setCurrentText("Study View")
        self.wait_for(lambda: state.study_catalog is not None)
        catalog = state.study_catalog
        for index in reversed(range(state.tree_item.childCount())):
            if isinstance(state.tree_item.child(index).data(0, Qt.ItemDataRole.UserRole), StudySelection):
                state.tree_item.takeChild(index)
        folder = self.root / "planning"
        folder.mkdir()
        source = folder / "draft.txt"
        source.write_text("draft", encoding="utf-8")
        window.non_ectd_folders.set_planning_folder(self.root, folder)
        window._refresh_lifecycle_tree(self.model, state.tree_item)
        item = window._find_document_tree_item(source, self.model)
        window.tree.setCurrentItem(item)
        editor = window.properties.itemAt(10, QFormLayout.ItemRole.FieldRole).widget()
        editor.edit_button.click()
        editor.editor.setPlainText("Unsaved draft")
        state.study_catalog = None
        state.study_task = StudyTask(self.model)
        window._study_tasks.add(state.study_task)
        state.study_loading_item = QTreeWidgetItem(["Loading study metadata..."])
        state.tree_item.insertChild(0, state.study_loading_item)
        window._study_catalog_loaded(state.study_task, catalog, None, "", "")
        self.assertIs(window.tree.currentItem(), item)
        self.assertIs(window.properties.itemAt(10, QFormLayout.ItemRole.FieldRole).widget(), editor)
        self.assertEqual(editor.editor.toPlainText(), "Unsaved draft")
        self.assertEqual(editor.pages.currentIndex(), 1)

    def test_search_hit_opens_structured_stf_with_correct_application_and_source_match(self):
        window = self.window()
        path = self.root / "0000" / "m5" / "stf-a.xml"
        window._active_search_query = "STUDY-A"
        window._active_search_mode = "Current Application"
        hit = SearchHit("0000", "Sequence 0000", "STF", path, 1, "STUDY-A", 0,
                        application_path=self.root)
        window._open_search_hit(hit)
        pane = window._active_document_pane
        self.assertIs(pane.study_application, self.model)
        self.wait_for(lambda: pane.stf_preview._active_task is None)
        self.assertIs(pane.viewer_stack.currentWidget(), pane.stf_preview)
        self.assertEqual(pane.stf_preview.currentIndex(), 1)
        self.assertEqual(pane.stf_preview.source.textCursor().selectedText(), "STUDY-A")

    def test_stf_search_context_uses_selected_application_not_nested_physical_root(self):
        window = self.window()
        nested = SubmissionModel(self.root / "0000", "Nested application", "nested", [])
        window._load_library_application(nested)
        path = self.root / "0000" / "m5" / "stf-a.xml"
        self.assertIs(window._application_for_path(path), nested)
        hit = SearchHit("0000", "Sequence 0000", "STF", path, 1, "STUDY-A", 0,
                        application_path=self.root)
        window._active_search_query = "STUDY-A"
        window._active_search_mode = "Current Application"
        window._open_search_hit(hit)
        pane = window._active_document_pane
        self.wait_for(lambda: pane.stf_preview._active_task is None)
        self.assertIs(pane.study_application, self.model)
        self.assertTrue(all(document.record is not None for document in pane.stf_preview._documents))
        pane.set_study_application(nested)
        window._open_search_hit(hit)
        self.wait_for(lambda: pane.stf_preview._active_task is None)
        self.assertIs(pane.study_application, self.model)
        self.assertTrue(all(document.record is not None for document in pane.stf_preview._documents))

    def test_real_search_worker_matches_study_identifiers_titles_and_tags_on_linked_documents(self):
        candidates = _submission_search_documents(self.model)
        for query in ("STUDY-A", "Fictional Study", "data-tabulation-dataset"):
            request = {
                "generation": 1, "mode": "All Loaded Applications", "query": query,
                "candidates": [dict(
                    application_title=item.application_title, application_path=str(item.application_path),
                    sequence_number=item.sequence_number, sequence_title=item.sequence_title,
                    document_title=item.document_title, document_path=str(item.document_path),
                    metadata_text=item.metadata_text,
                ) for item in candidates],
                "correspondence": [], "study_applications": [snapshot_application(self.model)],
            }
            result = subprocess.run(
                [sys.executable, "-B", str(Path(__file__).with_name("desktop_app.py")), "--search-worker"],
                input=json.dumps(request), text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            messages = [json.loads(line) for line in result.stdout.splitlines()]
            hits = [hit for message in messages if message["type"] == "hits" for hit in message["hits"]]
            linked = [hit for hit in hits if hit["document_title"] == "Dataset supplement"]
            self.assertEqual(len(linked), 1)
            self.assertEqual(linked[0]["match_source"], "metadata")
            self.assertEqual(linked[0]["sequence_number"], "0002")
            self.assertEqual(linked[0]["application_path"], str(self.root))

    def test_inventory_dialog_and_all_exports_have_study_columns_and_no_regulatory_status_placeholder(self):
        report = build_study_inventory_report((("Application", build_study_catalog(self.model)),), date(2026, 11, 24))
        self.assertEqual(len(report.rows), 6)
        self.assertNotIn("Complete", report.notice)
        self.assertEqual(report.columns[0], "Study ID")
        dialog = StudyInventoryDialog([("Application", self.model)], current_application=self.model)
        self.addCleanup(dialog.deleteLater)
        dialog._generate()
        self.wait_for(lambda: dialog.report is not None)
        self.assertEqual(dialog.table.model().columnCount(), 12)
        for extension in ("csv", "xlsx", "pdf"):
            path = self.base / ("inventory." + extension)
            export_report(report, path, extension, protected_roots=(self.root,))
            self.assertGreater(path.stat().st_size, 0)
            with self.assertRaises(ValueError):
                export_report(report, self.root / ("blocked." + extension), extension, protected_roots=(self.root,))
        with (self.base / "inventory.csv").open(encoding="utf-8", newline="") as source:
            rows = list(csv.reader(source))
        self.assertEqual(rows[0], ["Product ID", *report.columns])
        self.assertTrue(all(len(row) == 13 for row in rows))
        workbook = load_workbook(self.base / "inventory.xlsx")
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, ["Study Inventory"])
        self.assertEqual(workbook.active["B2"].value, "STUDY-A")
        self.assertEqual(len(workbook.active.conditional_formatting), 0)
        text = "".join(pdf_page_texts(self.base / "inventory.pdf"))
        self.assertIn("Study Inventory Report", text)
        self.assertIn("STUDY-A", text)
        self.assertNotIn("Complete is a placeholder", text)


if __name__ == "__main__":
    unittest.main()
