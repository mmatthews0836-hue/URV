import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdf_test_fixtures import text_pdf
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QMessageBox

from application_summary import FIELDS, build_request, extract_suggestions
from desktop_app import ApplicationLibraryPanel, ApplicationRegulatoryEditor, EctdWindow, _summary_worker, extract_fda_1571_xfa_fields
from product_identity import ProductIdentityStore, application_number, submission_type
from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionApplicationMetadata,
    SubmissionContact, SubmissionMetadata, SubmissionModel, SubmissionSequence, load_submission,
    refresh_submission,
)
from test_document_lifecycle import leaf, write_sequence


class ApplicationSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "nda123456"
        self.root.mkdir()
        self.folder = self.root / "0000"
        self.folder.mkdir()
        self.letters = Path(self.tmp.name) / "letters"
        self.letters.mkdir()

    def pdf(self, path, text):
        path.write_bytes(text_pdf(text, fontsize=9, x=40, y=50))

    def model(self):
        metadata = SubmissionMetadata(
            sponsor="Latest Sponsor", contacts=[SubmissionContact(name="Latest Contact")],
            applications=[SubmissionApplicationMetadata(
                application_number="123456", sequence_number="0000", submission_date="2024-01-05"
            )],
        )
        return SubmissionModel(self.root, "nda123456", "123456", [
            SubmissionSequence("0000", self.folder, [], metadata)
        ])

    def wait_refresh(self, window):
        for _ in range(1500):
            QTest.qWait(10)
            if window._summary_process is None:
                return
        self.fail("Application summary refresh did not finish")

    def test_editor_and_legacy_summary_only_expose_supported_application_fields(self):
        model = self.model()
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=settings)
            self.addCleanup(window.close)
            prefix = window._summary_key(model) + "/overrides/"
            settings.setValue(prefix + "sponsor", "Saved Sponsor")
            settings.setValue(prefix + "fda_division", "Obsolete Division")
            settings.setValue(window._summary_suggestions_key(model), json.dumps({
                "values": {"country": "United States", "fda_division": "Obsolete Division",
                           "product_name": "Used Product"},
                "sources": {"country": "Saved source", "fda_division": "Old source"},
                "errors": [],
            }))
            data = window._summary_data(model)
            self.assertNotIn("fda_division", data["values"])
            self.assertNotIn("fda_division", data["sources"])
            values = window._summary_values(model)
            self.assertEqual(values["sponsor"], "Saved Sponsor")
            self.assertEqual(values["country"], "United States")
            self.assertEqual(values["product_name"], "Used Product")
            dialog = ApplicationRegulatoryEditor(model.product_id, values, data["sources"], set(), window)
            self.addCleanup(dialog.deleteLater)
            self.assertEqual(set(dialog.fields), {
                "application_id", "sponsor", "indication", "country", "current_status",
            })
            self.assertTrue(window._save_summary_changes(model, {"country": "Canada"}))
            with patch("desktop_app.QMessageBox.warning") as warning:
                self.assertFalse(window._save_summary_changes(model, {"fda_division": "New"}))
                warning.assert_called_once()
            self.assertEqual(settings.value(prefix + "fda_division"), "Obsolete Division")
            window.close()
            reopened_settings = QSettings(settings.fileName(), QSettings.Format.IniFormat)
            reopened = EctdWindow(settings=reopened_settings)
            self.addCleanup(reopened.close)
            self.assertEqual(reopened._summary_values(model)["sponsor"], "Saved Sponsor")
            self.assertEqual(reopened._summary_values(model)["country"], "Canada")
            self.assertNotIn("fda_division", reopened._summary_data(model)["values"])

    def test_product_id_from_first_cover_and_persistence(self):
        admin = ('<admin><application-set><application><application-information>'
                 '<application-number application-type="nda">123456</application-number>'
                 '</application-information><submission-information>'
                 '<submission-id submission-type="original">1</submission-id>'
                 '</submission-information></application></application-set></admin>')
        write_sequence(self.root, "0000", regional=admin + leaf("cover", "new", "cover.pdf"))
        write_sequence(self.root, "0001", regional=leaf("cover2", "new", "cover.txt"))
        first = self.root / "0000" / "m1" / "us" / "cover.pdf"
        self.pdf(first, "Product Name: First Product")
        (self.root / "0001" / "m1" / "us" / "cover.txt").write_text(
            "Product Name: Later Product", encoding="utf-8")
        original = first.read_bytes()
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        store = ProductIdentityStore(settings)
        model = load_submission(self.root)
        store.initialize(model)
        self.assertEqual(model.product_id, "First Product")
        self.assertEqual(application_number(model), "123456")
        self.assertEqual(submission_type(model), "original")

        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[self.root]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(window.close)
            item = window.library_panel.applications_list.topLevelItem(0)
            self.assertEqual([item.text(i) for i in range(3)],
                             ["First Product", "NDA 123456", "original"])
            window._load_library_application(window.library_panel._applications[str(self.root).casefold()])
            loaded = window.application
            def edit(dialog):
                self.assertNotIn("product_id", dialog.fields)
                dialog.accept()
                return dialog.result()
            with patch.object(ApplicationRegulatoryEditor, "exec", new=edit):
                window._edit_application_information(loaded)
            self.assertEqual(item.text(0), "First Product")
            self.assertEqual(window._loaded_applications[window._application_key(loaded)].tree_item.text(0),
                             "First Product")
            self.assertIn("First Product", window.windowTitle())
            output = Path(self.tmp.name) / "summary.txt"
            with patch("desktop_app.QFileDialog.getSaveFileName", return_value=(str(output), "")):
                window._export_application_summary(loaded)
            report = output.read_text(encoding="utf-8")
            self.assertIn("First Product", report)
            self.assertIn("Application ID: NDA 123456", report)
            records, _ = window._collect_regulatory_report_records([window._application_key(loaded)])
            self.assertTrue(records)
            self.assertEqual((records[0].application_name, records[0].application_number),
                             ("First Product", "NDA 123456"))
        reopened = load_submission(self.root)
        ProductIdentityStore(QSettings(settings.fileName(), QSettings.Format.IniFormat)).initialize(reopened)
        self.assertEqual(reopened.product_id, "First Product")
        self.assertEqual(first.read_bytes(), original)

    def test_product_id_fallbacks_and_legacy_product_name(self):
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        store = ProductIdentityStore(settings)
        model = self.model()
        store.initialize(model)
        self.assertEqual(model.product_id, "123456")
        self.assertEqual(application_number(model), "123456")

        other = self.root / "other"
        other.mkdir()
        unknown = SubmissionModel(other, "folder", "Not provided", [])
        store.initialize(unknown)
        self.assertEqual(unknown.product_id, "Unknown Product")

        legacy_path = self.root / "legacy"
        legacy_path.mkdir()
        legacy = SubmissionModel(legacy_path, "legacy", "Not provided", [])
        settings.setValue(store.prefix(legacy) + "/overrides/product_name", "Existing Product")
        store.initialize(legacy)
        self.assertEqual(legacy.product_id, "Existing Product")

        suggested_path = self.root / "suggested"
        suggested_path.mkdir()
        suggested = SubmissionModel(suggested_path, "suggested", "Not provided", [])
        settings.setValue(store.prefix(suggested) + "/non_ectd_v2/display_11/suggestions",
                          json.dumps({"values": {"product_name": "Suggested Product"}, "sources": {}}))
        store.initialize(suggested)
        self.assertEqual(suggested.product_id, "Suggested Product")

    def test_cover_letter_failure_is_reported_and_uses_application_number(self):
        write_sequence(self.root, "0000", regional=leaf("cover", "new", "missing.pdf"))
        model = load_submission(self.root)
        model.metadata = SubmissionMetadata(applications=[
            SubmissionApplicationMetadata(application_number="123456")])
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        ProductIdentityStore(settings).initialize(model)
        self.assertEqual(model.product_id, "123456")
        self.assertIn("Unable to read first cover letter", model.product_identity_error)

    def test_product_id_does_not_initialize_while_records_are_disabled(self):
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        store = ProductIdentityStore(settings)
        model = SubmissionModel(self.root, "folder", "Not provided", [], records_loaded=False)
        store.initialize(model)
        self.assertEqual(model.product_id, "Unknown Product")
        store.initialize(model)
        self.assertFalse(settings.contains(store.prefix(model) + "/product_id"))
        write_sequence(self.root, "0000", regional=leaf("cover", "new", "cover.txt"))
        (self.root / "0000" / "m1" / "us" / "cover.txt").write_text(
            "Product Name: Refreshed Product", encoding="utf-8")
        refreshed = refresh_submission(model)
        store.initialize(refreshed)
        self.assertEqual(refreshed.product_id, "Refreshed Product")

    def test_enabling_ectd_initializes_product_and_updates_navigator(self):
        write_sequence(self.root, "0000", regional=leaf("cover", "new", "cover.txt"))
        (self.root / "0000" / "m1" / "us" / "cover.txt").write_text(
            "Product Name: Enabled Product", encoding="utf-8")
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("display/ectd", False)
        with patch.object(ApplicationLibraryPanel, "_scan_roots", return_value=[self.root]), \
             patch.object(EctdWindow, "_start_summary_refresh"), \
             patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            self.addCleanup(window.close)
            model = next(iter(window.library_panel._applications.values()))
            window._load_library_application(model)
            state = window._loaded_applications[window._application_key(model)]
            self.assertEqual(state.tree_item.text(0), "Unknown Product")
            window.display_checkboxes["ectd"].setChecked(True)
            self.assertEqual(state.model.product_id, "Enabled Product")
            self.assertEqual(state.tree_item.text(0), "Enabled Product")
            self.assertEqual(window.library_panel.applications_list.topLevelItem(0).text(0),
                             "Enabled Product")

    def test_suggestions_latest_form_and_correspondence(self):
        model = self.model()
        form = self.folder / "fda-356h.pdf"
        self.pdf(form, "FDA form")
        model.sequences[0].nodes = [
            DocumentNode("FDA Form 356h", form, True, None, NodeMetadata(operation="new")),
            SectionNode("m3-2-s-drug-substance", NodeMetadata(), [
                SectionNode("m3-2-s-2-1-manufacturer", NodeMetadata(), [], "Maker S"),
            ]),
            SectionNode("m3-2-p-drug-product", NodeMetadata(), [
                SectionNode("m3-2-p-3-1-manufacturer", NodeMetadata(), [], "Maker P"),
            ]),
        ]
        letter = self.letters / "2024-02-01_FDA_Approval.pdf"
        self.pdf(letter, "U.S. FOOD AND DRUG ADMINISTRATION\nDate: 2024-02-01\n"
                 "Center for Drug Evaluation and Research\nDivision of Testing\n"
                 "The agency approves the application.\nMorgan Smith\nRegulatory Project Manager")
        def fake_form(_):
            return {"db_prdct_name": "Example Product", "db_indication": "Example indication"}
        result = extract_suggestions(build_request(model, self.letters), fake_form)
        values = result["values"]
        self.assertEqual(values["sponsor"], "Latest Sponsor")
        self.assertEqual(values["product_name"], "Example Product")
        self.assertEqual(values["indication"], "Example indication")
        self.assertEqual(values["current_status"], "Approved")
        self.assertEqual(set(values), set(FIELDS))
        self.assertNotIn("manufacturers", build_request(model, self.letters)["sequences"][0])
        self.assertEqual(result["errors"], [])

    def test_ui_overrides_refresh_restart_export_and_sequence_summary(self):
        model = self.model()
        model.sequences[0].metadata.applications[0].application_type = "NDA"
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            window.show()
            window._load_library_application(model)
            state = window._loaded_applications[window._application_key(model)]
            window.tree.setCurrentItem(state.tree_item)
            self.wait_refresh(window)
            prefix = window._summary_key(model) + "/overrides/"
            for key in ("application_id", "sponsor", "indication", "country", "current_status"):
                self.assertIsNotNone(window.regulatory_summary.findChild(QLabel, "applicationSummary_" + key))
                self.assertIsNone(window.regulatory_summary.findChild(QLineEdit, "applicationSummary_" + key))
            self.assertIsNone(window.regulatory_summary.findChild(QLabel, "applicationSummary_initial_submission_date"))

            def cancel_edits(dialog):
                dialog.fields["sponsor"].setText("Discarded")
                dialog.reject()
                return dialog.result()

            with patch.object(ApplicationRegulatoryEditor, "exec", new=cancel_edits):
                window._edit_application_information(model)
            self.assertFalse(settings.contains(prefix + "sponsor"))

            def save_edits(dialog):
                self.assertTrue(any("display only" in label.text() for label in dialog.findChildren(QLabel)))
                self.assertEqual(dialog.buttons.button(QDialogButtonBox.StandardButton.Save).text(), "Save Local Overrides")
                self.assertEqual(dialog.fields["sponsor"].text(), "Latest Sponsor")
                dialog.fields["sponsor"].setText("Custom Sponsor")
                with patch("desktop_app.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                    dialog.application_id_edit_button.click()
                dialog.fields["application_id"].clear()
                dialog.fields["country"].setText("United States")
                dialog.accept()
                return dialog.result()

            with patch.object(ApplicationRegulatoryEditor, "exec", new=save_edits):
                window._edit_application_information(model)
            self.assertEqual(settings.value(prefix + "sponsor"), "Custom Sponsor")
            self.assertEqual(settings.value(prefix + "country"), "United States")
            self.assertEqual(settings.value(prefix + "application_id"), "")
            self.assertFalse(settings.contains(prefix + "indication"))
            self.assertEqual(window.regulatory_summary.findChild(
                QLabel, "applicationSummary_sponsor").text(), "Custom Sponsor")
            model.sequences[0].metadata.sponsor = "Changed Sponsor"
            window._start_summary_refresh(model)
            self.wait_refresh(window)
            self.assertEqual(window._summary_values(model)["sponsor"], "Custom Sponsor")
            self.assertEqual(window._summary_values(model)["application_id"], "")
            self.assertEqual(window._summary_data(model)["values"]["sponsor"], "Changed Sponsor")
            output = Path(self.tmp.name) / "report.txt"
            with patch("desktop_app.QFileDialog.getSaveFileName", return_value=(str(output), "")):
                window._export_application_summary(model)
            self.assertIn("Sponsor/Applicant: Custom Sponsor", output.read_text(encoding="utf-8"))
            self.assertNotIn("Initial submission date:", output.read_text(encoding="utf-8"))
            sequence_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                                 if isinstance(state.tree_item.child(i).data(0, 256), SubmissionSequence))
            window.tree.setCurrentItem(sequence_item)
            self.assertEqual(
                window.properties.itemAt(5, window.properties.ItemRole.FieldRole).widget().text(),
                "Changed Sponsor",
            )
            window.close()
            with patch("desktop_app.QMessageBox.warning") as warning:
                second = EctdWindow(settings=settings)
            warning.assert_called_once()
            second._load_library_application(model)
            self.assertEqual(second._summary_values(model)["sponsor"], "Custom Sponsor")
            second.close()

    def test_editor_menu_targets_selected_application_with_non_ectd_disabled(self):
        model = self.model()
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        settings.setValue("display/non_ectd", False)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=settings)
            self.assertFalse(window.edit_application_information_action.isEnabled())
            window._load_library_application(model)
            state = window._loaded_applications[window._application_key(model)]
            self.assertTrue(window.edit_application_information_action.isEnabled())
            menu = window._create_tree_context_menu(state.tree_item)
            action = next(action for action in menu.actions()
                          if action.text() == "Edit Application Regulatory Information...")
            with patch.object(window, "_edit_application_information") as edit:
                action.trigger()
                edit.assert_called_once_with(model)
                edit.reset_mock()
                sequence_item = next(state.tree_item.child(i) for i in range(state.tree_item.childCount())
                                     if isinstance(state.tree_item.child(i).data(0, 256), SubmissionSequence))
                window.tree.setCurrentItem(sequence_item)
                window.edit_application_information_action.trigger()
                edit.assert_called_once_with(model)
            menu.deleteLater()
            window.close()

    def test_refresh_while_editor_open_preserves_unsaved_changes(self):
        model = self.model()
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            window._load_library_application(model)
            self.wait_refresh(window)

            def refresh_during_edit(dialog):
                dialog.fields["sponsor"].setText("Unsaved Sponsor")
                model.sequences[0].metadata.sponsor = "Refreshed Sponsor"
                model.sequences[0].metadata.applications[0].application_type = "NDA"
                window._start_summary_refresh(model)
                self.wait_refresh(window)
                self.assertEqual(dialog.fields["sponsor"].text(), "Unsaved Sponsor")
                self.assertEqual(dialog.fields["application_id"].text(), "NDA 123456")
                dialog.accept()
                return dialog.result()

            with patch.object(ApplicationRegulatoryEditor, "exec", new=refresh_during_edit):
                window._edit_application_information(model)
            self.assertEqual(window._summary_values(model)["sponsor"], "Unsaved Sponsor")
            self.assertEqual(window._summary_data(model)["values"]["sponsor"], "Refreshed Sponsor")
            self.assertFalse(settings.contains(window._summary_key(model) + "/overrides/application_id"))
            window.close()

    def test_modal_buttons_edit_only_selected_application(self):
        first = self.model()
        second_root = Path(self.tmp.name) / "nda654321"
        second_root.mkdir()
        second = SubmissionModel(second_root, "nda654321", "654321", [])
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), \
             patch.object(EctdWindow, "_schedule_document_index"), \
             patch.object(EctdWindow, "_start_summary_refresh"):
            window = EctdWindow(settings=settings)
            window._load_library_application(first)
            window._load_library_application(second)
            first_item = window._loaded_applications[window._application_key(first)].tree_item
            second_item = window._loaded_applications[window._application_key(second)].tree_item
            window.tree.setCurrentItem(first_item)

            def save():
                dialog = QApplication.activeModalWidget()
                dialog.fields["sponsor"].setText("First Sponsor")
                dialog.buttons.button(QDialogButtonBox.StandardButton.Save).click()

            QTimer.singleShot(0, save)
            window.edit_application_information_action.trigger()
            self.assertEqual(window._summary_values(first)["sponsor"], "First Sponsor")
            self.assertEqual(window._summary_values(second)["sponsor"], "")

            window.tree.setCurrentItem(second_item)
            menu = window._create_tree_context_menu(second_item)

            def cancel():
                dialog = QApplication.activeModalWidget()
                dialog.fields["sponsor"].setText("Discarded")
                dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()

            QTimer.singleShot(0, cancel)
            next(action for action in menu.actions()
                 if action.text() == "Edit Application Regulatory Information...").trigger()
            self.assertEqual(window._summary_values(second)["sponsor"], "")
            self.assertEqual(window._summary_values(first)["sponsor"], "First Sponsor")
            menu.deleteLater()
            window.close()

    def test_failed_settings_save_restores_previous_values(self):
        model = self.model()
        settings = QSettings(str(Path(self.tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        with patch.object(ApplicationLibraryPanel, "scan"), patch.object(EctdWindow, "_schedule_document_index"):
            window = EctdWindow(settings=settings)
            prefix = window._summary_key(model) + "/overrides/"
            settings.setValue(prefix + "sponsor", "Previous")
            with patch.object(settings, "status", return_value=QSettings.Status.AccessError), \
                 patch("desktop_app.QMessageBox.warning") as warning:
                self.assertFalse(window._save_summary_changes(model, {
                    "sponsor": "Changed", "application_id": "New",
                }))
                warning.assert_called_once()
            self.assertEqual(settings.value(prefix + "sponsor"), "Previous")
            self.assertFalse(settings.contains(prefix + "application_id"))
            window.close()

    def test_missing_correspondence_is_reported(self):
        result = extract_suggestions(build_request(self.model(), self.letters / "missing"),
                                     extract_fda_1571_xfa_fields)
        self.assertTrue(any("not found" in error for error in result["errors"]))

    def test_explicit_dsur_date_without_unused_designations(self):
        model = self.model()
        dsur = self.folder / "annual-dsur.pdf"
        self.pdf(dsur, "Development Safety Update Report\nNext DSUR due date: 2026-04-30")
        model.sequences[0].nodes = [
            DocumentNode("DSUR", dsur, True, None, NodeMetadata(operation="new"))
        ]
        letter = self.letters / "2024-02-01_FDA_Letter.pdf"
        self.pdf(letter, "FOOD AND DRUG ADMINISTRATION\nDate: 2024-02-01\n"
                 "Designation: Fast Track\nRPM email: rpm@example.test")
        report = extract_suggestions(build_request(model, self.letters), extract_fda_1571_xfa_fields)
        self.assertEqual(report["values"]["next_dsur_due_date"], "2026-04-30")
        self.assertNotIn("designations", report["values"])
        self.assertNotIn("rpm_email", report["values"])
        self.assertEqual(report["values"]["current_status"], "")

    def test_worker_reloads_changed_application_structure(self):
        write_sequence(self.root, "0000", leaf("old", "new", "old.txt"))
        index = self.folder / "index.xml"
        self.pdf(self.folder / "annual-dsur.pdf", "Next DSUR due date: 2026-04-30")
        model = load_submission(self.root)
        request = Path(self.tmp.name) / "request.json"
        output = Path(self.tmp.name) / "report.json"
        request.write_text(json.dumps(build_request(model, None)), encoding="utf-8")
        content = index.read_text(encoding="utf-8").replace("old.txt", "annual-dsur.pdf")
        index.write_text(content, encoding="utf-8")
        self.assertEqual(_summary_worker(str(request), str(output)), 0)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["values"]["next_dsur_due_date"], "2026-04-30")


if __name__ == "__main__":
    unittest.main()
