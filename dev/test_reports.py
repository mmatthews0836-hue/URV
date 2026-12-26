import csv
import os
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from pdf_test_fixtures import pdf_page_texts
from openpyxl import load_workbook

from correspondence import SOURCE_TYPES
from date_evidence import DateStatus
from date_display import format_display_date
from desktop_app import ApplicationLibraryPanel, EctdWindow, format_application_display_name
from mock_paths import REFERENCE_MATERIALS
from report_ui import RegulatorySubmissionsReportDialog, ReportTableModel
from reports import ReportRecord, build_regulatory_submissions_report
from submission_model import (
    SubmissionApplicationMetadata, SubmissionMetadata, SubmissionModel, SubmissionSequence,
)


class ReportModelTests(unittest.TestCase):
    def record(self, application, path, day, source="eCTD", author="", fmt="eCTD", description=""):
        return ReportRecord(application, application, path, day, author, source, fmt, description)

    def test_product_and_detected_application_number_are_exported(self):
        record = ReportRecord("key", "Product A", "record", None, "", "eCTD",
                              "PDF", "", application_number="123456")
        report = build_regulatory_submissions_report(
            ["Product A"], [record], ["eCTD"], date.today())
        self.assertEqual(report.columns[-1], "Application Number")
        self.assertEqual(report.rows[0].application_name, "Product A")
        self.assertEqual(report.rows[0].values[-1], "123456")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.csv"
            from report_export import export_report
            export_report(report, path, "csv")
            with path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual((rows[0][0], rows[0][-1]), ("Product ID", "Application Number"))
            self.assertEqual((rows[1][0], rows[1][-1]), ("Product A", "123456"))

    def test_mapping_sorting_deduplication_and_source_filter(self):
        records = [
            self.record("B", "b", None, "ICSR", "Reporter", "XML", "Safety"),
            self.record("A", "a", date(2026, 2, 1), "eCTD", "Sponsor", "eCTD", "Original"),
            self.record("A", "a", date(2026, 2, 1), "eCTD", "Sponsor", "eCTD", "Duplicate"),
            self.record("B", "a", date(2026, 1, 1), "Correspondence", "Agency", "PDF", "Letter"),
            self.record("A", "d", date(2026, 1, 1), "Other", "", "Unknown", ""),
        ]
        report = build_regulatory_submissions_report(
            ["A", "B"], records, ["eCTD", "ICSR", "Correspondence"], date(2026, 3, 5),
        )
        self.assertEqual(report.title, "Regulatory Submissions Report")
        self.assertEqual(report.applications, ("A", "B"))
        self.assertEqual(report.generated_date, date(2026, 3, 5))
        self.assertEqual(report.columns, ("Date", "Author", "Type", "Description", "Status", "User Notes"))
        self.assertEqual(
            [(row.application_name, row.values) for row in report.rows],
            [
                ("B", ("2026 JAN 01", "Agency", "PDF", "Letter", "Complete", "")),
                ("A", ("2026 FEB 01", "Sponsor", "eCTD", "Original", "Complete", "")),
                ("B", ("", "Reporter", "XML", "Safety", "Complete", "")),
            ],
        )
        self.assertEqual(build_regulatory_submissions_report(["A"], records, [], date.today()).rows, ())
        with self.assertRaises(ValueError):
            build_regulatory_submissions_report(["A"], records, ["invalid"], date.today())

    def test_large_record_set(self):
        records = [
            self.record("App", str(i), date(2026, 1, 1) if i % 2 else None)
            for i in range(50000)
        ]
        report = build_regulatory_submissions_report(["App"], records, SOURCE_TYPES, date.today())
        self.assertEqual(len(report.rows), 50000)
        self.assertEqual(report.rows[0].values[0], "2026 JAN 01")
        self.assertEqual(report.rows[-1].values[0], "")
        model = ReportTableModel(report)
        self.assertEqual(model.rowCount(), 50000)
        self.assertEqual(model.columnCount(), 6)

    def test_dates_are_sorted_chronologically_not_by_month_text(self):
        records = [
            self.record("App", "april", date(2026, 4, 1)),
            self.record("App", "february", date(2026, 2, 1)),
            self.record("App", "december", date(2025, 12, 31)),
            self.record("App", "missing", None),
        ]
        report = build_regulatory_submissions_report(
            ["App"], records, ["eCTD"], date(2026, 11, 10),
        )
        self.assertEqual([row.values[0] for row in report.rows],
                         ["2025 DEC 31", "2026 FEB 01", "2026 APR 01", ""])


class ReportDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.scan = patch.object(ApplicationLibraryPanel, "scan")
        self.scan.start()
        self.addCleanup(self.scan.stop)
        self.index = patch.object(EctdWindow, "_schedule_document_index")
        self.index.start()
        self.addCleanup(self.index.stop)
        self.window = EctdWindow(settings=self.settings)
        self.addCleanup(self.window.close)

    def application(self, name, sequence_date, sponsor):
        root = self.root / name
        root.mkdir()
        folder = self.root / (name + "-content")
        folder.mkdir()
        nested = folder / "Nested"
        nested.mkdir()
        letter = nested / "sponsor_response.txt"
        letter.write_text("Sponsor response", encoding="utf-8")
        plain = folder / "reference.txt"
        plain.write_text("Reference document", encoding="utf-8")
        metadata = SubmissionMetadata(
            sponsor=sponsor, submission_description=name + " submission",
            applications=[SubmissionApplicationMetadata(sequence_number="0000", submission_date=sequence_date)],
        )
        model = SubmissionModel(root, name, name, [
            SubmissionSequence("0000", root / "0000", [], metadata),
        ], product_id=format_application_display_name(name))
        service = self.window.correspondence_service
        service.set_folder(root, folder)
        event = next(e for e in service.correspondence_events(root, folder) if e.source_document == letter)
        service.save_overrides(root, event, {
            "date": "2026-01-01", "author": name + " author", "description": name + " response",
        })
        service.save_sequence_override(root, "0000", "author", name + " override")
        self.window._load_library_application(model)
        return model

    def wait_report(self, dialog):
        for _ in range(1500):
            QTest.qWait(10)
            if dialog._task is None:
                return
        self.fail("Report generation did not finish")

    def wait_export(self, dialog):
        for _ in range(1500):
            QTest.qWait(10)
            if dialog._export_task is None:
                return
        self.fail("Report export did not finish")

    def test_record_date_report_shows_evidence_and_exports(self):
        model = self.application("nda111111", "2026-02-01", "Sponsor")
        key = self.window._application_key(model)
        letter = self.root / "nda111111-content" / "Nested" / "sponsor_response.txt"
        letter.write_text("Date: March 2, 2026\nReview text.", encoding="utf-8")
        before = letter.read_bytes()
        service = self.window.correspondence_service
        records, _ = self.window._collect_regulatory_report_records([key], False)
        self.assertEqual(next(record for record in records if record.record_title == "response")
                         .date_evidence.date_status, DateStatus.USER_ENTERED)
        service.clear_override(model.folder_path, service._read_source_event(letter), "date")
        self.window._refresh_lifecycle_for_application(model)
        state = self.window._loaded_applications[key]
        pending = [state.tree_item]
        item = None
        while pending:
            candidate = pending.pop()
            payload = candidate.data(0, Qt.ItemDataRole.UserRole)
            if getattr(payload, "event", None) is not None and payload.event.source_document == letter:
                item = candidate
                break
            pending.extend(candidate.child(i) for i in range(candidate.childCount()))
        self.assertIsNotNone(item)
        self.assertIn("2026 MAR 02 \u26a0", item.text(0))
        self.assertIn("This date should be manually verified.", item.toolTip(0))
        hidden = self.window._hidden_record_for_item(item)
        self.window.hidden_records.hide(hidden)
        self.window._hidden_records_changed()
        visible, warnings = self.window._collect_regulatory_report_records(
            [key], False, include_sequence_content=True,
        )
        self.assertNotIn("response", [record.record_title for record in visible])
        self.assertTrue(any("Hidden records" in warning for warning in warnings))
        self.window.hidden_records.unhide({hidden.identity})
        self.window._hidden_records_changed()
        with patch("desktop_app.RegulatorySubmissionsReportDialog") as factory:
            self.window.record_date_report_action.trigger()
            self.assertTrue(factory.call_args.kwargs["record_date_report"])
            factory.return_value.exec.assert_called_once()
            self.window.navigator_view_mode.setCurrentText("Current View")
            _, warnings = factory.call_args.args[1]([key], False)
            self.assertTrue(any("Chronology View" in warning for warning in warnings))
            self.window.navigator_view_mode.setCurrentText("Chronology View")

        dialog = RegulatorySubmissionsReportDialog(
            [(key, model.product_id)],
            lambda keys, notes: self.window._collect_regulatory_report_records(
                keys, notes, include_sequence_content=True,
            ),
            self.window, protected_roots=(model.folder_path,), record_date_report=True,
        )
        self.addCleanup(dialog.close)
        dialog.show()
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(dialog.report.columns, (
            "Record", "Displayed Date", "Status", "Source", "Location", "Supporting Context",
        ))
        row = next(row for row in dialog.report.rows if row.values[0] == "response")
        self.assertEqual(row.values[1:5], (
            "2026 MAR 02", DateStatus.NEEDS_VERIFICATION.value, "Document text", "Document text",
        ))
        self.assertIn("Date: March 2, 2026", row.values[5])
        sequence_row = next(row for row in dialog.report.rows if row.values[0].startswith("0000"))
        self.assertEqual(sequence_row.values[2], DateStatus.HIGH_CONFIDENCE.value)
        for extension, action in (("csv", dialog.export_csv_action), ("xlsx", dialog.export_excel_action),
                                  ("pdf", dialog.export_pdf_action)):
            path = self.root / ("dates." + extension)
            with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
                action.trigger()
            self.wait_export(dialog)
            self.assertTrue(path.is_file())
            if extension == "csv":
                with path.open(encoding="utf-8", newline="") as stream:
                    rows = list(csv.reader(stream))
                self.assertIn("Supporting Context", rows[0])
                self.assertTrue(any("Date: March 2, 2026" in cell for row in rows for cell in row))
            elif extension == "xlsx":
                workbook = load_workbook(path)
                self.assertEqual(workbook.active.title, "Record Dates")
                self.assertTrue(any("Date: March 2, 2026" in str(cell.value)
                                    for row in workbook.active for cell in row))
                workbook.close()
            else:
                self.assertIn("Date: March 2, 2026", "\n".join(pdf_page_texts(path)))
        self.assertEqual(letter.read_bytes(), before)

    def test_user_notes_are_loaded_wrapped_and_can_be_excluded(self):
        model = self.application("nda111111", "2026-02-01", "Sponsor")
        key = self.window._application_key(model)
        folder = self.root / "nda111111-content" / "Nested"
        letter = folder / "sponsor_response.txt"
        sequence_note = "  Sequence note\nSecond line  "
        letter_note = "Reviewer observation " * 30 + "\nFinal line <checked>"
        self.window.metadata_store.save_user_notes(
            model.folder_path, model.folder_path / "0000" / "index.xml", sequence_note, "0000",
        )
        self.window.metadata_store.save_user_notes(model.folder_path, folder, "Folder note")
        self.window.metadata_store.save_user_notes(model.folder_path, letter, letter_note)
        dialog = RegulatorySubmissionsReportDialog(
            [(key, "NDA 111111")], self.window._collect_regulatory_report_records, self.window,
        )
        self.addCleanup(dialog.close)
        dialog.show()
        self.assertTrue(dialog.include_user_notes.isChecked())
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(dialog.report.columns[-1], "User Notes")
        self.assertEqual(
            {row.values[-1] for row in dialog.report.rows},
            {sequence_note, "Folder note", letter_note, ""},
        )
        note_row = next(i for i, row in enumerate(dialog.report.rows) if row.values[-1] == letter_note)
        self.assertEqual(dialog.table.model().data(dialog.table.model().index(note_row, 5)), letter_note)
        self.assertGreater(dialog.table.rowHeight(note_row), dialog.table.verticalHeader().defaultSectionSize())
        path = self.root / "notes.pdf"
        with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            dialog.export_pdf_action.trigger()
        self.wait_export(dialog)
        text = "\n".join(pdf_page_texts(path))
        self.assertIn("Sequence note", text)
        self.assertIn("Final line <checked>", text)
        dialog.include_user_notes.setChecked(False)
        self.assertIsNone(dialog.report)
        self.assertIsNone(dialog.table.model())
        self.assertFalse(dialog.export_button.isEnabled())
        self.assertIn("Generate the report again", dialog.validation.text())
        with patch.object(self.window.metadata_store, "get_user_notes_snapshot", wraps=self.window.metadata_store.get_user_notes_snapshot) as read_notes:
            dialog.generate_button.click()
            self.wait_report(dialog)
            read_notes.assert_not_called()
        self.assertNotIn("User Notes", dialog.report.columns)
        self.assertTrue(all(letter_note not in row.values and sequence_note not in row.values
                            for row in dialog.report.rows))

    def test_user_notes_are_isolated_by_application(self):
        first = self.application("nda111111", "2026-02-01", "Sponsor")
        second = self.application("nda222222", "2026-02-01", "Sponsor")
        for model, note in ((first, "First application"), (second, "Second application")):
            self.window.metadata_store.save_user_notes(
                model.folder_path, model.folder_path / "0000" / "index.xml", note, "0000",
            )
        keys = [self.window._application_key(model) for model in (first, second)]
        records, _ = self.window._collect_regulatory_report_records(keys)
        sequence_notes = {
            record.application_name: record.user_notes for record in records if record.record_format == "eCTD"
        }
        self.assertEqual(sequence_notes, {
            "NDA 111111": "First application", "NDA 222222": "Second application",
        })

    def test_long_notes_wrap_when_scrolling_and_resizing(self):
        long_note = "Long reviewer note " * 50 + "\nFinal line"
        records = [
            ReportRecord("app", "App", "{:03d}".format(i), None, "", "eCTD", "PDF", "",
                         long_note if i == 99 else "")
            for i in range(100)
        ]
        dialog = RegulatorySubmissionsReportDialog(
            [("app", "App")], lambda _keys, _include_notes: (records, []), self.window,
        )
        self.addCleanup(dialog.close)
        dialog.show()
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertNotIn(99, dialog._measured_note_rows)
        dialog.table.scrollTo(dialog.table.model().index(99, 5))
        QTest.qWait(200)
        self.assertGreater(dialog.table.rowHeight(99), dialog.table.verticalHeader().defaultSectionSize())
        initial_height = dialog.table.rowHeight(99)
        dialog.table.setColumnWidth(5, 120)
        QTest.qWait(200)
        self.assertGreater(dialog.table.rowHeight(99), initial_height)

    def test_export_actions_use_displayed_snapshot_and_report_errors(self):
        first = self.application("nda111111", "2026-02-01", "First sponsor")
        second = self.application("nda222222", "2026-03-01", "Second sponsor")
        applications = [(self.window._application_key(model), format_application_display_name(model.display_name))
                        for model in (first, second)]
        dialog = RegulatorySubmissionsReportDialog(
            applications, self.window._collect_regulatory_report_records, self.window,
        )
        self.addCleanup(dialog.close)
        dialog.show()
        self.assertFalse(dialog.export_button.isEnabled())
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertTrue(dialog.export_button.isEnabled())
        first_report = dialog.report
        dialog.applications.item(1).setCheckState(Qt.CheckState.Checked)
        for name, checkbox in dialog.source_types.items():
            checkbox.setChecked(name in {"Correspondence", "eCTD"})
        csv_path = self.root / "single.csv"
        with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(csv_path.with_suffix("")), "")):
            dialog.export_csv_action.trigger()
        self.assertFalse(dialog.export_button.isEnabled())
        self.assertFalse(dialog.generate_button.isEnabled())
        dialog.reject()
        self.assertTrue(dialog.isVisible())
        self.wait_export(dialog)
        self.assertIn("Report exported", dialog.export_status.text())
        with csv_path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows[0], ["Product ID", *first_report.columns])
        self.assertEqual(rows[1:], [[row.application_name, *row.values] for row in first_report.rows])
        self.assertTrue(all(row[0] == "NDA 111111" for row in rows[1:]))

        dialog.generate_button.click()
        self.wait_report(dialog)
        report = dialog.report
        self.assertEqual(len(report.rows), 4)
        xlsx_path = self.root / "multi.xlsx"
        with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(xlsx_path), "")):
            dialog.export_excel_action.trigger()
        self.wait_export(dialog)
        workbook = load_workbook(xlsx_path, read_only=True)
        self.addCleanup(workbook.close)
        rows = list(workbook.active.iter_rows(values_only=True))
        self.assertEqual(rows[0], ("Product ID", *report.columns))
        self.assertEqual([row[0] for row in rows[1:]], [row.application_name for row in report.rows])
        self.assertEqual([row[1].date() for row in rows[1:]], [row.record_date for row in report.rows])
        self.assertEqual(
            [tuple(value if value is not None else "" for value in row[2:]) for row in rows[1:]],
            [row.values[1:] for row in report.rows],
        )
        pdf_path = self.root / "multi.pdf"
        with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(pdf_path), "")):
            dialog.export_pdf_action.trigger()
        self.wait_export(dialog)
        self.assertIn("Report exported", dialog.export_status.text())
        self.assertTrue(pdf_path.is_file())

        with patch("report_ui.QFileDialog.getSaveFileName", return_value=(str(self.root / "missing" / "report.csv"), "")), \
                patch("report_ui.QMessageBox.warning") as warning, self.assertLogs("report_ui", level="ERROR"):
            dialog.export_csv_action.trigger()
            self.wait_export(dialog)
            warning.assert_called_once()
        self.assertEqual(dialog.export_status.text(), "Export failed.")
        self.assertTrue(dialog.export_button.isEnabled())

    def test_selection_filtering_headers_and_current_view(self):
        first = self.application("nda111111", "2026-02-01", "First sponsor")
        second = self.application("nda222222", "2026-03-01", "Second sponsor")
        applications = [(self.window._application_key(model), format_application_display_name(model.display_name))
                        for model in (first, second)]
        dialog = RegulatorySubmissionsReportDialog(
            applications, self.window._collect_regulatory_report_records, self.window,
        )
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.generate_button.isEnabled())
        self.assertIn("Select at least one", dialog.validation.text())
        self.assertTrue(all(box.isChecked() for box in dialog.source_types.values()))
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertTrue(dialog.generate_button.isEnabled())
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(dialog.report.applications, ("NDA 111111",))
        self.assertEqual(len(dialog.report.rows), 4)
        self.assertEqual(dialog.header.text(), "Applications: NDA 111111\nReport Date: {}\nTotal Records: 4".format(format_display_date(date.today())))
        sequence = next(row for row in dialog.report.rows if row.values[2] == "eCTD")
        self.assertEqual(sequence.values, (
            "2026 FEB 01", "nda111111 override", "eCTD", "nda111111 submission", "Complete", "",
        ))
        self.assertIsInstance(dialog.header, QLabel)
        self.assertEqual(dialog.table.model().headerData(0, Qt.Orientation.Vertical), "NDA 111111")

        dialog.applications.item(1).setCheckState(Qt.CheckState.Checked)
        for key, checkbox in dialog.source_types.items():
            checkbox.setChecked(key in {"Correspondence", "eCTD"})
        self.window.navigator_view_mode.setCurrentIndex(1)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(dialog.report.applications, ("NDA 111111", "NDA 222222"))
        self.assertEqual(len(dialog.report.rows), 4)
        self.assertEqual([row.values[0] for row in dialog.report.rows],
                         ["2026 JAN 01", "2026 JAN 01", "2026 FEB 01", "2026 MAR 01"])
        self.assertEqual({row.application_name for row in dialog.report.rows}, {"NDA 111111", "NDA 222222"})
        self.assertIn("nda222222 response", [row.values[3] for row in dialog.report.rows])

        for checkbox in dialog.source_types.values():
            checkbox.setChecked(False)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(len(dialog.report.rows), 0)
        self.assertIn("No records match", dialog.notice.text())
        dialog.applications.item(0).setCheckState(Qt.CheckState.Unchecked)
        dialog.applications.item(1).setCheckState(Qt.CheckState.Unchecked)
        self.assertFalse(dialog.generate_button.isEnabled())

    def test_disabled_content_and_scan_warnings(self):
        model = self.application("nda111111", "2026-02-01", "Sponsor")
        key = self.window._application_key(model)
        state = self.window._loaded_applications[key]
        state.content_scan_errors.append("Unreadable directory")
        records, warnings = self.window._collect_regulatory_report_records([key])
        self.assertEqual(len(records), 4)
        self.assertTrue(any("Unreadable directory" in warning for warning in warnings))
        dialog = RegulatorySubmissionsReportDialog(
            [(key, "NDA 111111")], self.window._collect_regulatory_report_records, self.window,
        )
        self.addCleanup(dialog.close)
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertIn("Report may be incomplete", dialog.notice.text())
        self.assertIn("Unreadable directory", dialog.notice.text())
        self.window._set_non_ectd_folder_enabled(model, self.root / "nda111111-content", False)
        records, warnings = self.window._collect_regulatory_report_records([key])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].source_type, "eCTD")
        self.assertEqual(warnings, [])

    def test_safety_and_unknown_source_types(self):
        model = self.application("nda111111", "2026-02-01", "Sponsor")
        folder = self.root / "nda111111-content"
        source = (REFERENCE_MATERIALS / "ICH E2B-R3 technical docs"
                  / "FDA test instances" / "FAERS2022Scenario3.xml")
        shutil.copyfile(source, folder / "safety.xml")
        (folder / "unknown.bin").write_bytes(b"unknown")
        unknown = next(
            event for event in self.window.correspondence_service.correspondence_events(model.folder_path, folder)
            if event.source_document.name == "unknown.bin"
        )
        self.window.correspondence_service.save_override(model.folder_path, unknown, "date", "")
        self.window._refresh_lifecycle_for_application(model)
        key = self.window._application_key(model)
        dialog = RegulatorySubmissionsReportDialog(
            [(key, "NDA 111111")], self.window._collect_regulatory_report_records, self.window,
        )
        self.addCleanup(dialog.close)
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        for name, checkbox in dialog.source_types.items():
            checkbox.setChecked(name in {"ICSR", "Other"})
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(len(dialog.report.rows), 2)
        self.assertEqual(dialog.report.rows[0].values[0:3], ("2022 JUN 15", "Doctor Roger Robertson", "XML"))
        self.assertEqual(dialog.report.rows[1].values[2], "Unknown (.bin)")

    def test_reports_menu_opens_dialog(self):
        reports = next(action.menu() for action in self.window.menuBar().actions()
                       if action.text() == "&Reports")
        self.assertIn(self.window.regulatory_report_action, reports.actions())
        self.assertIn(self.window.user_data_report_action, reports.actions())
        with patch("desktop_app.RegulatorySubmissionsReportDialog") as dialog:
            next(action for action in reports.actions() if action is self.window.regulatory_report_action).trigger()
            dialog.assert_called_once()
            dialog.return_value.exec.assert_called_once()

    def test_user_data_report_menu_generates_report(self):
        from user_data_manager import UserDataManager

        with patch("user_data_manager._default_user_data_path", return_value=self.root / "user-data"):
            manager = UserDataManager()
        with patch.object(self.window.review_data, "manager", manager), \
             patch("user_data_report_ui.UserDataReportDialog") as dialog, \
             patch("desktop_app.QMessageBox.warning") as warning:
            self.window.user_data_report_action.trigger()
            warning.assert_not_called()
            dialog.assert_called_once()
            report = dialog.call_args.args[0]
            self.assertEqual(dict(report["Summary"])["Link count"], "0")
            dialog.return_value.exec.assert_called_once()
        from user_data_report_ui import UserDataReportDialog
        screen = UserDataReportDialog(report)
        self.addCleanup(screen.close)
        self.assertEqual(screen.tabs.count(), 8)

    def test_user_data_report_rejects_missing_link_project(self):
        from user_data_manager import UserDataManager

        with patch("user_data_manager._default_user_data_path", return_value=self.root / "user-data"):
            manager = UserDataManager()
        missing = self.root / "missing-project"
        self.settings.setValue("record_links/project_folder", str(missing))
        with patch.object(self.window.review_data, "manager", manager), \
             patch("user_data_report_ui.UserDataReportDialog") as dialog, \
             patch("desktop_app.QMessageBox.warning") as warning:
            self.window.user_data_report_action.trigger()
            warning.assert_called_once()
            dialog.assert_not_called()
        self.assertFalse(missing.exists())

    def test_large_report_in_dialog_and_collection_failure(self):
        records = [
            ReportRecord("app", "App", str(i), None, "", "Other", "Text File", "")
            for i in range(10000)
        ]
        dialog = RegulatorySubmissionsReportDialog(
            [("app", "App")], lambda _keys, _include_notes: (records, []), self.window,
        )
        self.addCleanup(dialog.close)
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_report(dialog)
        self.assertEqual(len(dialog.report.rows), 10000)
        self.assertEqual(dialog.table.model().rowCount(), 10000)
        self.assertIn("Total Records: 10000", dialog.header.text())
        def fail_collection(_keys, _include_notes):
            raise OSError("Test read failure")
        dialog.collect_records = fail_collection
        with self.assertLogs("report_ui", level="ERROR"):
            dialog.generate_button.click()
        self.assertIn("Test read failure", dialog.validation.text())
        self.assertIsNone(dialog.report)
        self.assertIsNone(dialog.table.model())
        dialog.collect_records = lambda _keys, _include_notes: ([], [])
        with patch("report_ui.build_regulatory_submissions_report", side_effect=ValueError("Invalid report")), \
                self.assertLogs("report_ui", level="ERROR"):
            dialog.generate_button.click()
            self.wait_report(dialog)
        self.assertIn("Invalid report", dialog.validation.text())
        self.assertTrue(dialog.generate_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
