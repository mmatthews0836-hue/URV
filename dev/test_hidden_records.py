import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from desktop_app import ApplicationLibraryPanel, EctdWindow, ManageHiddenRecordsDialog
from hidden_records import HiddenRecordStore, SETTINGS_KEY
from submission_model import SectionNode, SubmissionNodeSelection, SubmissionSequence, load_submission
from test_document_lifecycle import leaf, write_sequence


class HiddenRecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.application = self.root / "application"
        for number in ("0000", "0001"):
            write_sequence(self.application, number, leaf("doc" + number, "new", "document.txt"))
            (self.application / number / "document.txt").write_text("needle " + number, encoding="utf-8")
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.settings.setValue("license/tier", "professional")
        self.scan = patch.object(ApplicationLibraryPanel, "scan")
        self.scan.start()
        self.addCleanup(self.scan.stop)
        for name in ("_start_summary_refresh", "_schedule_document_index"):
            patcher = patch.object(EctdWindow, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = EctdWindow(settings=self.settings)
        self.window.show()
        self.addCleanup(self.close_window, self.window)
        self.model = load_submission(self.application)
        self.window._load_library_application(self.model)

    def close_window(self, window):
        window.close()
        while window.document_tabs.count():
            window._close_document_tab(0)
        window.deleteLater()
        QTest.qWait(50)

    def state(self):
        return self.window._loaded_applications[self.window._application_key(self.model)]

    def sequence_item(self, number):
        root = self.state().tree_item
        return next(root.child(i) for i in range(root.childCount())
                    if isinstance(root.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
                    and root.child(i).data(0, Qt.ItemDataRole.UserRole).number == number)

    def search(self, text):
        self.window.dock_search_scope.setCurrentText("Current Application")
        self.window.dock_search_field.setText(text)
        for _ in range(750):
            QTest.qWait(20)
            if (not self.window.search_progress.isVisible()
                    and self.window._pending_search is None
                    and self.window._search_render_iterator is None
                    and self.window._search_generation not in self.window._search_tasks):
                return {hit.document_path for hit in self.window._search_hits}
        self.fail("Search did not finish")

    def test_hide_submission_survives_refresh_restart_and_search(self):
        sequence = self.sequence_item("0000")
        menu = self.window._create_tree_context_menu(sequence)
        next(action for action in menu.actions() if action.text() == "Hide Record").trigger()
        self.assertTrue(sequence.isHidden())
        self.assertEqual(len(self.window.hidden_records.records), 1)
        visible = self.application / "0001" / "document.txt"
        hidden = self.application / "0000" / "document.txt"
        self.window._open_document_from_tree(visible, "Visible")
        self.window._open_document_from_tree(hidden, "Hidden")
        self.assertNotIn(self.window._document_key(hidden), self.window._document_panes)
        self.assertEqual(self.search("needle"), {visible})
        new = self.application / "0000" / "new.txt"
        new.write_text("new file", encoding="utf-8")
        self.window.refresh_action.trigger()
        self.assertTrue(self.sequence_item("0000").isHidden())
        self.assertTrue(self.window._hidden_path(self.state().model, new, "0000"))
        self.assertEqual(hidden.read_text(encoding="utf-8"), "needle 0000")
        self.assertEqual(new.read_text(encoding="utf-8"), "new file")

        reopened = EctdWindow(settings=QSettings(self.settings.fileName(), QSettings.Format.IniFormat))
        self.addCleanup(self.close_window, reopened)
        reopened._load_library_application(load_submission(self.application))
        root = next(iter(reopened._loaded_applications.values())).tree_item
        restored_sequence = next(root.child(i) for i in range(root.childCount())
                                 if isinstance(root.child(i).data(0, Qt.ItemDataRole.UserRole), SubmissionSequence)
                                 and root.child(i).data(0, Qt.ItemDataRole.UserRole).number == "0000")
        self.assertTrue(restored_sequence.isHidden())
        dialog = ManageHiddenRecordsDialog(reopened.hidden_records, reopened._hidden_records_changed, reopened)
        self.assertEqual(dialog.records.topLevelItemCount(), 1)
        self.assertEqual(dialog.records.topLevelItem(0).text(1), "eCTD submission")
        dialog._unhide_all()
        self.assertFalse(restored_sequence.isHidden())
        self.assertEqual(reopened.hidden_records.records, [])
        dialog.close()

    def test_hide_folder_and_child_restore_independently(self):
        folder = self.root / "linked"
        nested = folder / "nested"
        nested.mkdir(parents=True)
        target = nested / "record.txt"
        target.write_text("local source", encoding="utf-8")
        self.window.non_ectd_folders.add(self.application, folder)
        self.window._refresh_lifecycle_for_application(self.model)
        self.window.navigator_view_mode.setCurrentText("Current View")
        target_item = self.window._find_document_tree_item(target, self.model)
        self.window.tree.setCurrentItem(target_item)
        hide = next(button for button in self.window.regulatory_summary.findChildren(QPushButton)
                    if button.text() == "Hide Record")
        hide.click()
        folder_item = self.window._find_document_tree_item(nested, self.model)
        self.window._hide_tree_record(folder_item)
        self.assertTrue(folder_item.isHidden())
        dialog = ManageHiddenRecordsDialog(self.window.hidden_records, self.window._hidden_records_changed, self.window)
        self.assertEqual(dialog.records.topLevelItemCount(), 2)
        row = next(dialog.records.topLevelItem(i) for i in range(2)
                   if dialog.records.topLevelItem(i).text(2) == str(nested))
        row.setSelected(True)
        dialog._unhide_selected()
        self.assertFalse(folder_item.isHidden())
        self.assertTrue(target_item.isHidden())
        dialog._unhide_all()
        self.assertFalse(target_item.isHidden())
        self.window._hide_tree_record(target_item)
        self.window._hide_tree_record(folder_item)
        dialog._populate()
        for i in range(dialog.records.topLevelItemCount()):
            dialog.records.topLevelItem(i).setSelected(True)
        dialog._unhide_selected()
        self.assertEqual(self.window.hidden_records.records, [])
        self.assertEqual(target.read_text(encoding="utf-8"), "local source")
        dialog.close()

    def test_hide_section_filters_its_documents_without_removing_index(self):
        seq = self.sequence_item("0000")
        section = next(
            seq.child(index) for index in range(seq.childCount())
            if isinstance(
                seq.child(index).data(0, Qt.ItemDataRole.UserRole), SubmissionNodeSelection
            )
            and isinstance(
                seq.child(index).data(0, Qt.ItemDataRole.UserRole).node, SectionNode
            )
            and seq.child(index).data(0, Qt.ItemDataRole.UserRole).node.label.startswith("m2-")
        )
        self.assertIsInstance(section.data(0, Qt.ItemDataRole.UserRole).node, SectionNode)
        target = self.application / "0000" / "document.txt"
        visible = self.application / "0001" / "document.txt"
        self.window._hide_tree_record(section)
        self.assertTrue(section.isHidden())
        self.assertTrue(self.window._hidden_path(self.model, target, "0000"))
        self.assertEqual(len(self.model.sequences[0].nodes), 1)
        self.window._open_document_from_tree(visible, "Visible")
        self.assertEqual(self.search("needle"), {visible})
        self.window.navigator_view_mode.setCurrentText("Current View")
        self.assertTrue(self.window._hidden_path(self.model, target, "0000"))

    def test_reports_exclude_hidden_submissions_and_restore_them(self):
        key = self.window._application_key(self.model)
        self.window._hide_tree_record(self.sequence_item("0000"))
        records, warnings = self.window._collect_regulatory_report_records([key])
        self.assertEqual(len(records), 1)
        self.assertTrue(any("excluded" in warning for warning in warnings))
        self.window.hidden_records.unhide({record.identity for record in self.window.hidden_records.records})
        self.window._hidden_records_changed()
        records, _ = self.window._collect_regulatory_report_records([key])
        self.assertEqual(len(records), 2)

    def test_summary_suggestions_from_hidden_records_are_filtered_and_restored(self):
        path = self.application / "0000" / "document.txt"
        data = {"values": {"sponsor": "Hidden sponsor", "indication": "Hidden indication"},
                "sources": {"sponsor": "Sequence 0000",
                            "indication": "FDA form: " + str(path)},
                "errors": []}
        self.settings.setValue(self.window._summary_suggestions_key(self.model), json.dumps(data))
        self.window._hide_tree_record(self.sequence_item("0000"))
        summary = self.window._summary_data(self.model)
        self.assertNotIn("sponsor", summary["values"])
        self.assertNotIn("indication", summary["sources"])
        self.window.hidden_records.unhide({record.identity for record in self.window.hidden_records.records})
        self.window._hidden_records_changed()
        self.assertEqual(self.window._summary_data(self.model)["values"]["sponsor"], "Hidden sponsor")

    def test_cancel_hiding_with_unsaved_changes_leaves_record_visible(self):
        path = self.application / "0000" / "document.txt"
        self.window._open_document_from_tree(path, "Document")
        pane = self.window._document_panes[self.window._document_key(path)]
        with patch.object(pane, "has_unsaved_changes", return_value=True), \
             patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel):
            self.window._hide_tree_record(self.sequence_item("0000"))
        self.assertEqual(self.window.hidden_records.records, [])
        self.assertFalse(self.sequence_item("0000").isHidden())
        self.assertEqual(path.read_text(encoding="utf-8"), "needle 0000")

    def test_invalid_settings_and_failed_save_are_not_silently_discarded(self):
        self.settings.setValue(SETTINGS_KEY, "broken")
        with self.assertRaisesRegex(ValueError, "hidden record"):
            HiddenRecordStore(self.settings)
        self.assertEqual(self.settings.value(SETTINGS_KEY), "broken")
        self.settings.remove(SETTINGS_KEY)
        sequence = self.sequence_item("0000")
        with patch.object(self.settings, "status", return_value=QSettings.Status.AccessError), \
             patch("desktop_app.QMessageBox.warning") as warning:
            self.window._hide_tree_record(sequence)
        warning.assert_called_once()
        self.assertFalse(sequence.isHidden())
        self.assertEqual(self.window.hidden_records.records, [])


if __name__ == "__main__":
    unittest.main()
