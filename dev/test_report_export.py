"""Focused R6.2 validation for PDF report export."""

import csv
import os
import stat
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pypdfium2 as pdfium
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from correspondence import SOURCE_TYPES
from date_display import format_display_date
from date_evidence import DateStatus, assess_date
from report_export import (
    _pdf_lines, _pdf_unicode_font_path, _wrap_pdf_line, export_report,
)
from report_ui import RegulatorySubmissionsReportDialog
from reports import (
    Report, ReportRow, ReportRecord, build_record_date_report,
    build_regulatory_submissions_report,
)
from study_tagging import build_study_catalog, build_study_inventory_report
from study_ui import StudyInventoryDialog
from submission_model import load_submission
from test_document_lifecycle import leaf
from test_study_tagging import stf


PAGE_WIDTH, PAGE_HEIGHT, MARGIN = 595.0, 842.0, 36.0


def pdf_details(path: Path):
    pages = []
    with pdfium.PdfDocument(str(path)) as document:
        for index in range(len(document)):
            page = document[index]
            size = page.get_size()
            textpage = page.get_textpage()
            text = textpage.get_text_range()
            boxes = []
            for position in range(textpage.count_chars()):
                box = textpage.get_charbox(position)
                if box[2] > box[0]:
                    boxes.append(box)
            textpage.close()
            page.close()
            pages.append((text, size, boxes))
    return pages


def pdf_text(path: Path) -> str:
    return "\n".join(text for text, _size, _boxes in pdf_details(path))


def normalized(text: str) -> str:
    return " ".join(text.split())


def compact(text: str) -> str:
    return "".join(text.split())


def snapshot(paths):
    return {path: path.read_bytes() for path in paths}


class PdfDetailAssertions(unittest.TestCase):
    def assert_inside_margins(self, pages):
        self.assertTrue(pages)
        for page_number, (text, size, boxes) in enumerate(pages, 1):
            self.assertEqual(size, (PAGE_WIDTH, PAGE_HEIGHT), page_number)
            self.assertTrue(text.strip(), "Unexpected blank page {}".format(page_number))
            if not boxes:
                continue
            self.assertGreaterEqual(min(box[0] for box in boxes), MARGIN - 0.75, page_number)
            self.assertLessEqual(max(box[2] for box in boxes),
                                 PAGE_WIDTH - MARGIN + 0.75, page_number)
            self.assertGreaterEqual(min(box[1] for box in boxes), MARGIN - 0.75, page_number)
            self.assertLessEqual(max(box[3] for box in boxes),
                                 PAGE_HEIGHT - MARGIN + 0.75, page_number)


class PdfGenerationTests(PdfDetailAssertions):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def export(self, report: Report, name: str = "report.pdf") -> Path:
        path = self.root / name
        export_report(report, path, "pdf")
        return path

    def test_simple_report_content_metadata_and_missing_values(self):
        report = Report(
            "Regulatory Submissions Report", ("NDA 123456", "NDA 654321"),
            date(2026, 12, 26), ("Date", "Author", "Type", "Description", "Status",
                                 "User Notes", "Application Number"),
            (
                ReportRow("NDA 123456", ("2026 DEC 26", "Sponsor", "eCTD",
                                         "Original <submission> & review", "Complete",
                                         "Line one\nLine two", "123456")),
                ReportRow("NDA 654321", ("", "", "", "", "", "", "")),
            ),
            warnings=("One record source could not be read.",),
            notice="Informational notice — placeholder only.",
        )
        path = self.export(report)
        pages = pdf_details(path)
        self.assertEqual(len(pages), 1)
        self.assert_inside_margins(pages)
        text = normalized(pages[0][0])
        for expected in (
            "Regulatory Submissions Report", "Applications: NDA 123456, NDA 654321",
            "Report Date: 2026 DEC 26", "Informational notice — placeholder only.",
            "Warning: One record source could not be read.",
            "Product ID | Date | Author | Type | Description | Status | User Notes | Application Number",
            "NDA 123456 | 2026 DEC 26 | Sponsor | eCTD | Original <submission> & review | Complete | Line one Line two | 123456",
            "NDA 654321 | | | | | | |",
        ):
            self.assertIn(expected, text)
        self.assertNotIn("None", text)
        self.assertNotIn("null", text)

    def test_multipage_report_keeps_all_rows_and_page_boundaries(self):
        rows = tuple(
            ReportRow("NDA 123456", ("2026 JAN 01", "Record {:04d}".format(index),
                                     "Description for record {:04d}".format(index)))
            for index in range(300)
        )
        report = Report("Multi Page Report", ("NDA 123456",), date(2026, 12, 26),
                        ("Date", "Record", "Description"), rows)
        path = self.export(report, "multi.pdf")
        pages = pdf_details(path)
        self.assertGreater(len(pages), 1)
        self.assert_inside_margins(pages)
        text = normalized("\n".join(page[0] for page in pages))
        for index in range(300):
            self.assertIn("Record {:04d}".format(index), text)
            self.assertIn("Description for record {:04d}".format(index), text)
        self.assertIn("Multi Page Report", normalized(pages[0][0]))
        self.assertIn("Record 0299", normalized(pages[-1][0]))
        self.assertNotIn("Record 0299", normalized(pages[0][0]))

    def test_long_paragraphs_wrap_inside_margins_without_losing_text(self):
        paragraph = "The quick brown fox jumps over the lazy dog. " * 80
        long_word = "X" * 700
        long_path = "C:\\" + "\\".join("folder_{:03d}".format(i) for i in range(60)) + "\\report.pdf"
        report = Report(
            "Long Content Report", ("App",), date(2026, 12, 26),
            ("Date", "Notes", "Reference"),
            (ReportRow("App", ("2026 DEC 26", paragraph + "\nSecond paragraph " + long_word,
                              long_path)),),
            warnings=("A warning with a very long value: " + "Y" * 500,),
        )
        path = self.export(report, "long.pdf")
        pages = pdf_details(path)
        self.assert_inside_margins(pages)
        text = normalized("\n".join(page[0] for page in pages))
        self.assertIn(normalized(paragraph), text)
        self.assertIn("Second paragraph", text)
        self.assertIn(long_word, compact(text))
        self.assertIn(long_path.replace(" ", ""), compact(text))
        self.assertIn("Y" * 500, compact(text))

    def test_long_table_wraps_all_columns_and_preserves_cells(self):
        columns = tuple("Column {}".format(index) for index in range(12))
        rows = tuple(
            ReportRow("App {:02d}".format(row), tuple(
                "Cell {}-{} {}".format(row, column, "value " * 8)
                for column in range(12)))
            for row in range(12)
        )
        report = Report("Long Table Report", ("App 00",), date(2026, 12, 26),
                        columns, rows, has_record_dates=False)
        path = self.export(report, "table.pdf")
        pages = pdf_details(path)
        self.assert_inside_margins(pages)
        text = normalized("\n".join(page[0] for page in pages))
        self.assertIn(" | ".join(("Product ID", *columns)), text)
        for row in range(12):
            self.assertIn("App {:02d}".format(row), text)
            for column in range(12):
                self.assertIn("Cell {}-{}".format(row, column), text)

    def test_empty_report_is_valid_and_contains_only_headers_and_notice(self):
        report = Report("Empty Report", ("App",), date(2026, 12, 26),
                        ("Date", "Author"), ())
        path = self.export(report, "empty.pdf")
        pages = pdf_details(path)
        self.assertEqual(len(pages), 1)
        self.assert_inside_margins(pages)
        text = normalized(pages[0][0])
        self.assertIn("Empty Report", text)
        self.assertIn("Applications: App", text)
        self.assertIn("Report Date: 2026 DEC 26", text)
        self.assertIn("Complete is a placeholder, not a validation result.", text)
        self.assertIn("Product ID | Date | Author", text)
        self.assertNotIn("None", text)

    def test_special_characters_and_control_characters(self):
        report = Report(
            'Special <tag> & "quoted" \'apostrophe\'',
            ("App & Co",), date(2026, 12, 26), ("Date", "Details"),
            (ReportRow("App & Co", ("2026 DEC 26",
                                    "<value> & \"quotes\" 'single'\tcolumn\x00\x07\x08\x0b\x0c\x1f"
                                    "line\nnext line")),),
            notice="Notice <tag> & value\x01",
            warnings=("Warning <tag> & value\x02",),
        )
        path = self.export(report, "special.pdf")
        pages = pdf_details(path)
        self.assert_inside_margins(pages)
        text = normalized(pages[0][0])
        self.assertIn('Special <tag> & "quoted" \'apostrophe\'', text)
        self.assertIn("<value> & \"quotes\" 'single' column line next line", text)
        self.assertIn("Notice <tag> & value", text)
        self.assertIn("Warning <tag> & value", text)
        for control in "\x00\x01\x02\x07\x08\x0b\x0c\x1f":
            self.assertNotIn(control, text)

    def test_unicode_text_is_preserved_and_not_replaced(self):
        unicode_value = ("Café — “quoted” © 2026 Ω αβγ Привет 中文 日本語")
        report = Report(
            "Unicode Café — Ω", ("App Ω",), date(2026, 12, 26),
            ("Date", "Unicode"),
            (ReportRow("App Ω", ("2026 DEC 26", unicode_value)),),
            warnings=("Warning with Ω and 中文",),
        )
        self.assertIsNotNone(_pdf_unicode_font_path([unicode_value]))
        path = self.export(report, "unicode.pdf")
        pages = pdf_details(path)
        self.assert_inside_margins(pages)
        text = normalized(pages[0][0])
        for expected in ("Unicode Café — Ω", "Applications: App Ω", "Café — “quoted” © 2026",
                         "Ω αβγ Привет 中文 日本語", "Warning with Ω and 中文"):
            self.assertIn(expected, text)
        self.assertNotIn("ÿ", text)
        greek = "Ω αβγ Привет"
        self.assertEqual(_pdf_unicode_font_path([greek]).name, "l_10646.ttf")
        self.assertEqual(_pdf_unicode_font_path(["中文 日本語"]).name, "simsun.ttc")
        self.assertIsNone(_pdf_unicode_font_path(["Plain ASCII"]))

    def test_wrapping_uses_measured_width_not_fixed_character_count(self):
        lines = _wrap_pdf_line("W" * 100, lambda character: 7.552, 523.0)
        self.assertEqual("".join(lines), "W" * 100)
        self.assertTrue(all(len(line) * 7.552 <= 523.0 + 1e-6 for line in lines))
        wide = _wrap_pdf_line("word " * 200, lambda character: 4.0, 523.0)
        self.assertTrue(all(len(line) * 4.0 <= 523.0 + 1e-6 for line in wide))
        self.assertEqual(sum(len(line.split()) for line in wide), 200)


class ReportTypeTests(PdfDetailAssertions):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def export_pair(self, report: Report, name: str):
        pdf = self.root / (name + ".pdf")
        csv_path = self.root / (name + ".csv")
        export_report(report, pdf, "pdf")
        export_report(report, csv_path, "csv")
        with csv_path.open(encoding="utf-8", newline="") as stream:
            csv_rows = list(csv.reader(stream))
        pdf_text_value = normalized(pdf_text(pdf))
        return pdf, csv_rows, pdf_text_value

    def assert_cells_present(self, csv_rows, text):
        for row in csv_rows:
            for cell in row:
                if not cell:
                    continue
                self.assertTrue(
                    normalized(cell) in text or compact(cell) in compact(text),
                    "Missing cell content: " + cell[:80],
                )

    def test_regulatory_submissions_report_matches_csv_and_preserves_associations(self):
        records = [
            ReportRecord("app1", "NDA 123456", "r1", date(2026, 1, 15), "Sponsor",
                         "eCTD", "eCTD", "Original submission",
                         user_notes="Reviewer note\nSecond line", application_number="123456"),
            ReportRecord("app1", "NDA 123456", "r2", date(2025, 12, 31), "Agency",
                         "Correspondence", "PDF", "Agency letter", application_number="123456"),
            ReportRecord("app2", "NDA 654321", "r3", None, "Reporter",
                         "ICSR", "XML", "Safety report", application_number="654321"),
        ]
        report = build_regulatory_submissions_report(
            ["NDA 123456", "NDA 654321"], records, SOURCE_TYPES, date(2026, 12, 26),
            warnings=("Hidden records were excluded from this report.",),
            include_user_notes=True,
        )
        self.assertEqual([row.values[0] for row in report.rows],
                         ["2025 DEC 31", "2026 JAN 15", ""])
        pdf, csv_rows, text = self.export_pair(report, "regulatory")
        pages = pdf_details(pdf)
        self.assert_inside_margins(pages)
        self.assert_cells_present(csv_rows, text)
        self.assertIn("Hidden records were excluded from this report.", text)
        self.assertIn("Complete is a placeholder, not a validation result.", text)
        self.assertIn("Report Date: 2026 DEC 26", text)
        self.assertEqual(len(csv_rows), len(report.rows) + 1)
        self.assertEqual(csv_rows[0], ["Product ID", *report.columns])
        for marker in ("Original submission", "Agency letter", "Safety report", "123456", "654321"):
            self.assertIn(marker, text)

    def test_record_date_report_matches_csv_and_includes_evidence_and_warnings(self):
        with_evidence = ReportRecord(
            "app", "NDA 123456", "letter", date(2026, 3, 2), "", "Correspondence", "PDF",
            "Sponsor response", record_title="Sponsor response",
            date_evidence=assess_date(date(2026, 3, 2), "content",
                                      context="Date: March 2, 2026\nReview text."),
        )
        confirmed = ReportRecord(
            "app", "NDA 123456", "letter2", date(2026, 3, 5), "", "Correspondence", "PDF",
            "Follow-up", record_title="Follow-up",
            date_evidence=assess_date(date(2026, 3, 5), "content",
                                      context="Date: March 5, 2026."),
        )
        missing = ReportRecord(
            "app", "NDA 123456", "missing", None, "", "Other", "Unknown", "",
            record_title="Undated record",
        )
        report = build_record_date_report(
            ["NDA 123456"], [with_evidence, confirmed, missing], SOURCE_TYPES,
            date(2026, 12, 26), warnings=("Indexed eSTAR chronology records are available in Chronology View.",),
        )
        self.assertEqual(report.columns[0], "Record")
        self.assertTrue(any(row.values[2] == DateStatus.MISSING.value for row in report.rows))
        pdf, csv_rows, text = self.export_pair(report, "record-dates")
        pages = pdf_details(pdf)
        self.assert_inside_margins(pages)
        self.assert_cells_present(csv_rows, text)
        for expected in ("Record Date Report", "Date: March 2, 2026", "Review text.",
                         "Date evidence is informational and does not establish that a date is verified.",
                         "Indexed eSTAR chronology records are available in Chronology View.",
                         "Sponsor response", "Follow-up", "Undated record", "Missing"):
            self.assertIn(expected, text)

    def build_study_model(self):
        root = self.root / "nda123456"
        def write(relative, content):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        def sequence(number, leaves):
            write(number + "/index.xml",
                  '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" '
                  'xmlns:xlink="http://www.w3.org/1999/xlink">'
                  '<m5-clinical-study-reports><m5-3-clinical-study-reports>' + leaves +
                  '</m5-3-clinical-study-reports></m5-clinical-study-reports></ectd:ectd>')
        sequence("0000", leaf("s0", "new", "m5/stf-a.xml") +
                 leaf("p0", "new", "protocol.txt", title="Protocol v1") +
                 leaf("d0", "new", "dataset.txt", title="Dataset"))
        sequence("0001", leaf("s1", "append", "m5/stf-a.xml", "../0000/index.xml#s0") +
                 leaf("p1", "replace", "protocol.txt", "../0000/index.xml#p0", "Protocol v2") +
                 leaf("m1", "new", "missing.txt", title="Missing document"))
        write("0000/m5/stf-a.xml", stf((("../index.xml#p0", "protocol"),
                                        ("../index.xml#d0", "data-tabulation-dataset"))))
        write("0001/m5/stf-a.xml", stf((("../index.xml#p1", "protocol"),
                                        ("../index.xml#m1", "study-report"))))
        for relative in ("0000/protocol.txt", "0000/dataset.txt", "0001/protocol.txt"):
            write(relative, "Fictional study document content")
        return root

    def test_study_inventory_report_matches_csv_and_exports_through_dialog(self):
        root = self.build_study_model()
        sources = sorted(path for path in root.rglob("*") if path.is_file())
        before = snapshot(sources)
        model = load_submission(root)
        report = build_study_inventory_report(
            (("NDA 123456", build_study_catalog(model)),), date(2026, 12, 26),
        )
        self.assertEqual(report.title, "Study Inventory Report")
        self.assertGreaterEqual(len(report.rows), 4)
        pdf, csv_rows, text = self.export_pair(report, "inventory")
        pages = pdf_details(pdf)
        self.assert_inside_margins(pages)
        self.assert_cells_present(csv_rows, text)
        for expected in ("Study Inventory Report", "STUDY-A", "Fictional Study",
                         "Protocol v1", "Protocol v2", "Dataset", "Missing document",
                         "Referenced document is missing."):
            self.assertIn(expected, text)
        self.assertNotIn("Complete is a placeholder", text)
        self.assertEqual(snapshot(sources), before)

        dialog = StudyInventoryDialog([("NDA 123456", model)],
                                      current_application=model, protected_roots=(root,))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.export_button.isEnabled())
        labels = [action.text() for action in dialog.export_button.menu().actions()]
        self.assertIn("Export to PDF", labels)
        dialog._generate()
        self.wait_for(lambda: dialog.report is not None, "Study inventory did not finish")
        self.assertTrue(dialog.export_button.isEnabled())
        action = next(action for action in dialog.export_button.menu().actions()
                      if action.text() == "Export to PDF")
        destination = self.root / "inventory-ui.pdf"
        with patch("study_ui.QFileDialog.getSaveFileName",
                   return_value=(str(destination), "")):
            action.trigger()
            self.wait_for(lambda: dialog._export_task is None,
                          "Study inventory export did not finish")
        self.assertIn("Report exported to:", dialog.status.text())
        self.assertTrue(destination.is_file())
        self.assertIn("STUDY-A", pdf_text(destination))
        with patch("study_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "wrong.txt"), "")), \
             patch("study_ui.QMessageBox.warning") as warning:
            action.trigger()
        warning.assert_called_once()
        with patch("study_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "missing" / "report.pdf"), "")), \
             patch("study_ui.QMessageBox.warning") as warning:
            action.trigger()
            self.wait_for(lambda: dialog._export_task is None,
                          "Study inventory error did not finish")
        warning.assert_called_once()
        self.assertIn("Export failed:", dialog.status.text())
        self.assertTrue(dialog.export_button.isEnabled())
        self.assertEqual(snapshot(sources), before)

    def wait_for(self, predicate, message):
        for _ in range(2000):
            QTest.qWait(10)
            if predicate():
                return
        self.fail(message)


class ReportExportErrorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.report = Report(
            "Error Test Report", ("App",), date(2026, 12, 26), ("Date", "Value"),
            (ReportRow("App", ("2026 DEC 26", "Content")),),
        )

    def temporary_files(self):
        return [path for path in self.root.iterdir() if path.name.startswith(".urv-report-")]

    def test_valid_export_replaces_existing_file_atomically(self):
        destination = self.root / "existing.pdf"
        destination.write_bytes(b"old report")
        export_report(self.report, destination, "pdf")
        self.assertTrue(pdf_text(destination).startswith("Error Test Report"))
        self.assertEqual(self.temporary_files(), [])

    def test_missing_destination_directory_and_directory_destination(self):
        missing = self.root / "missing" / "report.pdf"
        with self.assertRaisesRegex(OSError, "Unable to create a temporary export"):
            export_report(self.report, missing, "pdf")
        self.assertFalse(missing.exists())
        self.assertEqual(list(self.root.iterdir()), [])
        directory = self.root / "already-a-directory.pdf"
        directory.mkdir()
        with self.assertRaisesRegex(OSError, "Unable to save"):
            export_report(self.report, directory, "pdf")
        self.assertTrue(directory.is_dir())
        self.assertEqual(self.temporary_files(), [])

    @unittest.skipUnless(os.name == "nt", "read-only replacement differs by platform")
    def test_read_only_destination_preserves_existing_file(self):
        destination = self.root / "readonly.pdf"
        destination.write_bytes(b"old report")
        os.chmod(destination, stat.S_IREAD)
        self.addCleanup(os.chmod, destination, stat.S_IREAD | stat.S_IWRITE)
        with self.assertRaisesRegex(OSError, "Unable to save"):
            export_report(self.report, destination, "pdf")
        self.assertEqual(destination.read_bytes(), b"old report")
        self.assertEqual(self.temporary_files(), [])

    def test_write_failure_preserves_existing_file_and_cleans_temporary_file(self):
        destination = self.root / "existing.pdf"
        destination.write_bytes(b"old report")
        with patch("report_export.os.replace", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(OSError, "Unable to save"):
                export_report(self.report, destination, "pdf")
        self.assertEqual(destination.read_bytes(), b"old report")
        self.assertEqual(self.temporary_files(), [])
        with patch("report_export._write_pdf", side_effect=ValueError("writer failed")):
            with self.assertRaisesRegex(ValueError, "writer failed"):
                export_report(self.report, destination, "pdf")
        self.assertEqual(destination.read_bytes(), b"old report")
        self.assertEqual(self.temporary_files(), [])

    def test_invalid_report_data_and_protected_root_do_not_create_output(self):
        destination = self.root / "existing.pdf"
        destination.write_bytes(b"old report")
        invalid_format = self.root / "bad.txt"
        with self.assertRaisesRegex(ValueError, "Unsupported report export format"):
            export_report(self.report, invalid_format, "txt")
        no_columns = Report("No Columns", ("App",), date(2026, 12, 26), (), ())
        with self.assertRaisesRegex(ValueError, "must contain columns"):
            export_report(no_columns, destination, "pdf")
        wrong_date = Report("Wrong Date", ("App",), date(2026, 12, 26), ("Value",), ())
        with self.assertRaisesRegex(ValueError, "must start with a Date column"):
            export_report(wrong_date, destination, "pdf")
        bad_row = Report("Bad Row", ("App",), date(2026, 12, 26), ("Date", "Value"),
                         (ReportRow("App", ("2026 DEC 26",)),))
        with self.assertRaisesRegex(ValueError, "does not match the report columns"):
            export_report(bad_row, destination, "pdf")
        protected_file = self.root / "protected.txt"
        protected_dir = self.root / "protected"
        protected_dir.mkdir()
        with self.assertRaisesRegex(ValueError, "outside loaded repository content"):
            export_report(self.report, protected_dir / "report.pdf", "pdf",
                          protected_roots=(protected_dir,))
        self.assertEqual(destination.read_bytes(), b"old report")
        self.assertFalse(invalid_format.exists())
        self.assertFalse(protected_file.exists())
        self.assertEqual(self.temporary_files(), [])


class ReportExportUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.protected = self.root / "protected"
        self.protected.mkdir()
        self.source = self.protected / "source.txt"
        self.source.write_text("Synthetic source record", encoding="utf-8")
        self.records = [
            ReportRecord("app", "NDA 123456", "r1", date(2026, 1, 15), "Sponsor",
                         "eCTD", "eCTD", "Original submission", user_notes="Reviewer note",
                         application_number="123456"),
            ReportRecord("app", "NDA 123456", "r2", date(2026, 2, 20), "Agency",
                         "Correspondence", "PDF", "Agency letter", application_number="123456"),
        ]

    def dialog(self):
        dialog = RegulatorySubmissionsReportDialog(
            [("app", "NDA 123456")],
            lambda keys, notes: (self.records, ["One warning for the report."]),
            protected_roots=(self.protected,),
        )
        self.addCleanup(dialog.close)
        dialog.show()
        self.assertFalse(dialog.export_button.isEnabled())
        labels = [action.text() for action in dialog.export_button.menu().actions()]
        self.assertEqual(labels, ["Export to Excel", "Export to CSV", "Export to PDF"])
        dialog.applications.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.generate_button.click()
        self.wait_for(lambda: dialog._task is None, "Report generation did not finish")
        self.assertTrue(dialog.export_button.isEnabled())
        self.assertIsNotNone(dialog.report)
        self.assertEqual(dialog.table.model().columnCount(), len(dialog.report.columns))
        self.assertEqual(len(dialog.report.columns), 7)
        return dialog

    def wait_for(self, predicate, message):
        for _ in range(2000):
            QTest.qWait(10)
            if predicate():
                return
        self.fail(message)

    def test_pdf_export_destination_success_error_and_source_preservation(self):
        dialog = self.dialog()
        before = self.source.read_bytes()

        with patch("report_ui.QFileDialog.getSaveFileName", return_value=("", "")):
            dialog.export_pdf_action.trigger()
        self.assertIsNone(dialog._export_task)

        with patch("report_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "wrong.txt"), "")), \
             patch("report_ui.QMessageBox.warning") as warning:
            dialog.export_pdf_action.trigger()
        warning.assert_called_once()
        self.assertIsNone(dialog._export_task)
        self.assertFalse((self.root / "wrong.txt").exists())

        destination = self.root / "exported-report"
        with patch("report_ui.QFileDialog.getSaveFileName",
                   return_value=(str(destination), "")):
            dialog.export_pdf_action.trigger()
            self.wait_for(lambda: dialog._export_task is None, "PDF export did not finish")
        pdf = destination.with_suffix(".pdf")
        self.assertTrue(pdf.is_file())
        self.assertEqual(dialog.export_status.text(), "Report exported to: {}".format(pdf))
        text = self.assert_pdf_matches_report(pdf, dialog.report)

        with patch("report_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.root / "missing" / "report.pdf"), "")), \
             patch("report_ui.QMessageBox.warning") as warning:
            dialog.export_pdf_action.trigger()
            self.wait_for(lambda: dialog._export_task is None, "PDF export error did not finish")
        warning.assert_called_once()
        self.assertEqual(dialog.export_status.text(), "Export failed.")
        self.assertTrue(dialog.export_button.isEnabled())
        self.assertTrue(dialog.generate_button.isEnabled())

        with patch("report_ui.QFileDialog.getSaveFileName",
                   return_value=(str(self.protected / "blocked.pdf"), "")), \
             patch("report_ui.QMessageBox.warning") as warning:
            dialog.export_pdf_action.trigger()
            self.wait_for(lambda: dialog._export_task is None, "Protected export did not finish")
        warning.assert_called_once()
        self.assertFalse((self.protected / "blocked.pdf").exists())
        self.assertEqual(self.source.read_bytes(), before)

    def assert_pdf_matches_report(self, path, report):
        text = normalized(pdf_text(path))
        self.assertIn(report.title, text)
        self.assertIn("Applications: " + ", ".join(report.applications), text)
        self.assertIn("Report Date: " + format_display_date(report.generated_date), text)
        for warning in report.warnings:
            self.assertIn("Warning: " + warning, text)
        for column in report.columns:
            self.assertIn(column, text)
        for row in report.rows:
            self.assertIn(row.application_name, text)
            for value in row.values:
                if value:
                    self.assertIn(normalized(value), text)
        return text

    def test_export_in_progress_blocks_close_and_shows_message(self):
        dialog = self.dialog()
        started = threading.Event()
        release = threading.Event()

        def slow_export(*args, **kwargs):
            started.set()
            release.wait(5)

        with patch("report_ui.export_report", side_effect=slow_export):
            with patch("report_ui.QFileDialog.getSaveFileName",
                       return_value=(str(self.root / "slow.pdf"), "")):
                dialog.export_pdf_action.trigger()
            self.assertTrue(started.wait(5))
            dialog.reject()
            self.assertTrue(dialog.isVisible())
            self.assertIn("Export in progress", dialog.export_status.text())
            dialog.close()
            self.assertTrue(dialog.isVisible())
            release.set()
            self.wait_for(lambda: dialog._export_task is None, "Slow export did not finish")
        self.assertTrue(dialog.export_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
