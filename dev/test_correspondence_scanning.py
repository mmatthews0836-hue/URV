"""Focused R4 validation for non-eCTD correspondence scanning."""

import io
import os
import sqlite3
import tempfile
import unittest
import zipfile
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader, PdfWriter
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from correspondence import CorrespondenceService
from desktop_app import (
    ApplicationLibraryPanel, EctdWindow, LifecycleTreeItem, NonEctdFolder,
)
from metadata_cache import _cache_path
from non_ectd_content import extract_non_pdf_text, record_format
from pdf_test_fixtures import text_pdf
from submission_model import SubmissionSequence, load_submission
from test_document_lifecycle import leaf, write_sequence
from test_email_records import _msg_fixture
from user_data_manager import UserDataManager


SPL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="urn:hl7-org:v3">
  <code code="34391-3" displayName="Human Prescription Drug Label"/>
  <title>Example labeling</title>
  <effectiveTime value="20240125"/>
  <author><assignedEntity><representedOrganization>
    <name>Example Labeler</name>
  </representedOrganization></assignedEntity></author>
  <component><structuredBody><component><section>
    <title>Product Information</title>
    <subject><manufacturedProduct><manufacturedProduct>
      <code code="12345-001" codeSystem="2.16.840.1.113883.6.69"/>
      <name>Example Brand</name>
    </manufacturedProduct></manufacturedProduct></subject>
    <subjectOf><marketingAct><code displayName="NDA"/></marketingAct></subjectOf>
  </section></component></structuredBody></component>
</document>"""

ICSR_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PORR_IN049016UV xmlns="urn:hl7-org:v3">
  <controlActProcess><subject><investigationEvent>
    <id root="2.16.840.1.113883.3.989.2.1.3.1" extension="US-CASE-1"/>
    <effectiveTime><low value="20240110"/></effectiveTime>
    <availabilityTime value="20240112"/>
    <outboundRelationship><relatedInvestigation>
      <code code="2" codeSystem="2.16.840.1.113883.3.989.2.1.1.22"/>
      <subjectOf2><controlActEvent><author><assignedEntity><assignedPerson>
        <name><given>Jane</given><family>Reporter</family></name>
      </assignedPerson></assignedEntity></author></controlActEvent></subjectOf2>
    </relatedInvestigation></outboundRelationship>
  </investigationEvent></subject></controlActProcess>
</PORR_IN049016UV>"""


def set_mtime(path: Path, value: date) -> None:
    stamp = datetime(value.year, value.month, value.day, 12).timestamp()
    os.utime(path, (stamp, stamp))


def docx_bytes(text: str, *, title: str = "", author: str = "",
               created: str = "") -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/docProps/core.xml" '
            'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            '</Types>',
        )
        archive.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>',
        )
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>{}</w:t></w:r></w:p><w:sectPr/></w:body></w:document>'.format(
                escape(text)
            ),
        )
        if title or author or created:
            core = [
                '<cp:coreProperties '
                'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            ]
            if title:
                core.append("<dc:title>{}</dc:title>".format(escape(title)))
            if author:
                core.append("<dc:creator>{}</dc:creator>".format(escape(author)))
            if created:
                core.append(
                    '<dcterms:created xsi:type="dcterms:W3CDTF">{}</dcterms:created>'.format(
                        escape(created)
                    )
                )
            core.append("</cp:coreProperties>")
            archive.writestr("docProps/core.xml", "".join(core))
    return output.getvalue()


def encrypted_pdf(data: bytes, password: str) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(password, algorithm="AES-256")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


class CorrespondenceExtractionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        self.addCleanup(patch.stopall)
        self.settings = QSettings(str(self.root / "settings.ini"),
                                  QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.application = self.root / "app"
        self.application.mkdir()
        self.folder = self.root / "correspondence"
        self.folder.mkdir()
        self.service = CorrespondenceService(self.settings)

    def write(self, relative: str, data, mtime: date = None) -> Path:
        path = self.folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            path.write_bytes(data)
        else:
            path.write_text(data, encoding="utf-8")
        if mtime is not None:
            set_mtime(path, mtime)
        return path

    @staticmethod
    def snapshot(paths):
        return {
            path: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size)
            for path in paths
        }

    def test_pdf_text_and_metadata_extraction_preserves_source(self):
        path = self.write(
            "2024-01-10_letter.pdf",
            text_pdf("FDA Approval Letter\nNDA 123456\nDate: February 5, 2024"),
        )
        before = self.snapshot([path])
        event = self.service._read_source_event(path)
        self.assertEqual(event.event_title, "letter")
        self.assertEqual(event.event_type, "FDA Approval Letter")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 2, 5))
        self.assertEqual(event.date_source, "content")
        self.assertEqual(event.date_location, "Document text")
        self.assertEqual(event.record_format, record_format(path))
        self.assertEqual(event.extraction_error, "")
        self.assertIsNone(event.author)
        self.assertIsNone(event.associated_sequence)
        extracted = self.service._pdf_text_content(path)
        self.assertIn("FDA Approval Letter", extracted)
        self.assertIn("NDA 123456", extracted)
        self.assertEqual(self.snapshot([path]), before)

        data = text_pdf("FDA Information Request\nNDA 123456")
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
        writer.add_metadata({
            "/Title": "Metadata Letter",
            "/Author": "Regulatory Reviewer",
            "/CreationDate": "D:20240208120000",
            "/ModDate": "D:20240209120000",
        })
        output = io.BytesIO()
        writer.write(output)
        metadata_path = self.write("memo.pdf", output.getvalue())
        before = self.snapshot([metadata_path])
        event = self.service._read_source_event(metadata_path)
        self.assertEqual(event.event_title, "Metadata Letter")
        self.assertEqual(event.author, "Regulatory Reviewer")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 2, 8))
        self.assertEqual(event.date_source, "pdf_metadata")
        self.assertEqual(event.date_location, "PDF metadata")
        self.assertEqual(event.date_context, "D:20240208120000")
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([metadata_path]), before)

    def test_docx_core_metadata_text_and_fallback_date(self):
        path = self.write(
            "2024-02-01_response.docx",
            docx_bytes(
                "Sponsor Response\nNDA 123456\nDate: 2024-02-07",
                title="Sponsor Response", author="Regulatory Affairs",
                created="2024-02-06T08:00:00Z",
            ),
        )
        before = self.snapshot([path])
        event = self.service._read_source_event(path)
        self.assertEqual(event.event_title, "Sponsor Response")
        self.assertEqual(event.author, "Regulatory Affairs")
        self.assertEqual(event.event_type, "Sponsor Response")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 2, 7))
        self.assertEqual(event.date_source, "content")
        self.assertEqual(event.record_format, record_format(path))
        self.assertEqual(event.extraction_error, "")
        extracted = extract_non_pdf_text(path)
        self.assertIn("Sponsor Response", extracted)
        self.assertIn("NDA 123456", extracted)
        self.assertEqual(self.snapshot([path]), before)

        fallback = self.write(
            "memo.docx",
            docx_bytes(
                "FDA Information Request\nNDA 123456",
                title="Sponsor Memo", author="Jane Doe",
                created="2024-02-06T08:00:00Z",
            ),
        )
        event = self.service._read_source_event(fallback)
        self.assertEqual(event.event_title, "Sponsor Memo")
        self.assertEqual(event.author, "Jane Doe")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.event_date, date(2024, 2, 6))
        self.assertEqual(event.date_source, "document_metadata")
        self.assertEqual(event.date_location, "Office document metadata")
        self.assertEqual(event.date_context, "D:20240206")
        self.assertEqual(event.extraction_error, "")

    def test_supported_text_formats_and_filename_or_mtime_fallbacks(self):
        question = self.write(
            "2024-03-04_question.txt",
            "FDA Information Request\nNDA 123456",
        )
        event = self.service._read_source_event(question)
        self.assertEqual(event.event_title, "question")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 3, 4))
        self.assertEqual(event.date_source, "filename")
        self.assertEqual(event.date_location, "Filename")
        self.assertEqual(event.date_context, "2024-03-04_question.txt")
        self.assertIsNone(event.author)
        self.assertIsNone(event.description)
        self.assertIn("NDA 123456", extract_non_pdf_text(question))

        note = self.write(
            "note.md", "General note with no regulatory metadata",
            mtime=date(2024, 5, 1),
        )
        event = self.service._read_source_event(note)
        self.assertEqual(event.event_title, "note")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertFalse(event.application_id)
        self.assertEqual(event.application_id_evidence.candidates, ())
        self.assertEqual(event.event_date, date(2024, 5, 1))
        self.assertEqual(event.date_source, "file_modified")
        self.assertEqual(event.date_location, "Filesystem metadata")
        self.assertIsNone(event.author)
        self.assertIsNone(event.description)
        self.assertEqual(event.extraction_error, "")

        empty = self.write("empty.txt", b"", mtime=date(2024, 5, 2))
        event = self.service._read_source_event(empty)
        self.assertEqual(event.event_title, "empty")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.event_date, date(2024, 5, 2))
        self.assertEqual(event.date_source, "file_modified")
        self.assertEqual(event.extraction_error, "")

        generic_xml = self.write(
            "note.xml", "<notice><body>General note</body></notice>",
            mtime=date(2024, 5, 3),
        )
        event = self.service._read_source_event(generic_xml)
        self.assertEqual(event.event_title, "note")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.event_date, date(2024, 5, 3))
        self.assertEqual(event.date_source, "file_modified")
        self.assertEqual(event.extraction_error, "")
        self.assertIn("General note", extract_non_pdf_text(generic_xml))

        csv_path = self.write(
            "review.csv",
            "topic,detail\nFDA Information Request,NDA 222222\nDate: 2024-03-06",
        )
        event = self.service._read_source_event(csv_path)
        self.assertEqual(event.event_title, "review")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 222222")
        self.assertEqual(event.event_date, date(2024, 3, 6))
        self.assertEqual(event.date_source, "content")

        html_path = self.write(
            "letter.html",
            "<html><body><p>FDA Approval Letter</p><p>NDA 333333</p>"
            "<p>Date: 2024-03-07</p></body></html>",
        )
        event = self.service._read_source_event(html_path)
        self.assertEqual(event.event_title, "letter")
        self.assertEqual(event.event_type, "FDA Approval Letter")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 333333")
        self.assertEqual(event.event_date, date(2024, 3, 7))
        self.assertEqual(event.date_source, "content")

    def test_email_eml_and_msg_metadata_children_and_source_integrity(self):
        message = EmailMessage()
        message["From"] = "sender@example.test"
        message["To"] = "reviewer@example.test"
        message["Cc"] = "office@example.test"
        message["Subject"] = "Information Request"
        message["Date"] = "Tue, 02 Jan 2024 12:00:00 +0000"
        message["X-Application-Number"] = "NDA 765432"
        message.set_content("Please review the information request.")
        message.add_attachment(
            b"%PDF-1.4", maintype="application", subtype="pdf",
            filename="Questions.pdf",
        )
        eml = self.write("2024-01-01_question.eml", message.as_bytes())
        before = self.snapshot([eml])
        event = self.service._read_source_event(eml)
        self.assertEqual(event.event_title, "Information Request")
        self.assertEqual(event.description, "Information Request")
        self.assertEqual(event.author, "sender@example.test")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 765432")
        self.assertEqual(event.event_date, date(2024, 1, 2))
        self.assertEqual(event.date_source, "email_date")
        self.assertEqual(event.date_location, "Date header")
        self.assertEqual(event.date_context, "Tue, 02 Jan 2024 12:00:00 +0000")
        self.assertEqual([child.name for child in event.children], ["Questions.pdf"])
        self.assertEqual(event.record_format, record_format(eml))
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([eml]), before)

        msg = self.write("message.msg", _msg_fixture())
        before = self.snapshot([msg])
        event = self.service._read_source_event(msg)
        self.assertEqual(event.event_title, "Fixture subject")
        self.assertEqual(event.description, "Fixture subject")
        self.assertEqual(event.author, "Sender")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertFalse(event.application_id)
        self.assertEqual(event.event_date, date(2024, 1, 2))
        self.assertEqual(event.date_source, "email_date")
        self.assertEqual([child.name for child in event.children], ["document.pdf"])
        self.assertEqual(event.record_format, record_format(msg))
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([msg]), before)

    def test_spl_and_icsr_xml_special_extraction(self):
        spl_path = self.write("label.xml", SPL_XML)
        before = self.snapshot([spl_path])
        event = self.service._read_source_event(spl_path)
        self.assertEqual(event.event_title, "Example labeling")
        self.assertEqual(event.author, "Example Labeler")
        self.assertEqual(event.event_type, "Structured Product Labeling")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.format_override, "SPL Document")
        self.assertEqual(event.event_date, date(2024, 1, 25))
        self.assertEqual(event.date_source, "spl_effective_date")
        self.assertEqual(event.date_location, "SPL Effective Date")
        self.assertEqual(event.date_context, "2024-01-25")
        self.assertFalse(event.application_id)
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([spl_path]), before)

        icsr_path = self.write("case.xml", ICSR_XML)
        before = self.snapshot([icsr_path])
        event = self.service._read_source_event(icsr_path)
        self.assertEqual(event.event_title, "US-CASE-1")
        self.assertEqual(event.author, "Jane Reporter")
        self.assertEqual(event.event_type, "Safety Report")
        self.assertEqual(event.source_type, "ICSR")
        self.assertEqual(event.event_date, date(2024, 1, 12))
        self.assertEqual(event.date_source, "icsr_most_recent_information")
        self.assertEqual(event.date_location, "Most Recent Information Date")
        self.assertEqual(event.date_context, "2024-01-12")
        self.assertFalse(event.application_id)
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([icsr_path]), before)

    def test_empty_missing_corrupt_encrypted_and_unusual_files(self):
        empty_pdf = self.write("empty.pdf", b"", mtime=date(2024, 6, 1))
        event = self.service._read_source_event(empty_pdf)
        self.assertEqual(event.event_title, "empty")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.event_date, date(2024, 6, 1))
        self.assertEqual(event.date_source, "file_modified")
        self.assertIn("PDF", event.extraction_error)

        corrupt_pdf = self.write("bad.pdf", b"not a pdf", mtime=date(2024, 6, 2))
        before = self.snapshot([corrupt_pdf])
        event = self.service._read_source_event(corrupt_pdf)
        self.assertEqual(event.event_title, "bad")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.event_date, date(2024, 6, 2))
        self.assertEqual(event.date_source, "file_modified")
        self.assertTrue(event.extraction_error)
        self.assertEqual(self.snapshot([corrupt_pdf]), before)

        locked = self.write(
            "locked.pdf",
            encrypted_pdf(text_pdf("secret content"), "secret"),
            mtime=date(2024, 6, 3),
        )
        event = self.service._read_source_event(locked)
        self.assertEqual(event.event_title, "locked")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.event_date, date(2024, 6, 3))
        self.assertTrue(event.extraction_error)
        self.assertNotIn("secret content", event.event_title)

        corrupt_docx = self.write("bad.docx", b"not a zip", mtime=date(2024, 6, 4))
        event = self.service._read_source_event(corrupt_docx)
        self.assertEqual(event.event_title, "bad")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertEqual(event.date_source, "file_modified")
        self.assertIn("Unable to read Word document", event.extraction_error)

        corrupt_msg = self.write("bad.msg", b"not an ole file",
                                 mtime=date(2024, 6, 5))
        event = self.service._read_source_event(corrupt_msg)
        self.assertIn("OLE2", event.extraction_error)
        self.assertEqual(event.event_title, "bad")

        invalid_utf8 = self.write("bad.txt", b"\xff\xfe bad",
                                  mtime=date(2024, 6, 6))
        event = self.service._read_source_event(invalid_utf8)
        self.assertIn("utf-8", event.extraction_error)
        self.assertEqual(event.event_title, "bad")

        unsupported = self.write("data.bin", b"binary data",
                                 mtime=date(2024, 6, 7))
        event = self.service._read_source_event(unsupported)
        self.assertEqual(event.source_type, "Other")
        self.assertEqual(event.event_title, "data")
        self.assertFalse(event.application_id)
        self.assertEqual(event.extraction_error, "")
        self.assertTrue(event.record_format.startswith("Unknown"))

        unusual = self.write(
            "nested dir/\u00fc/2024-04-05_Sponsor\u2014Response (final) [v2].txt",
            "Sponsor Response\nDate: April 6, 2024\nNDA 123456",
        )
        before = self.snapshot([unusual])
        event = self.service._read_source_event(unusual)
        self.assertEqual(event.event_title,
                         "Sponsor\u2014Response (final) [v2]")
        self.assertEqual(event.event_type, "Sponsor Response")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 4, 6))
        self.assertEqual(event.date_source, "content")
        self.assertEqual(event.source_document, unusual.absolute())
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(self.snapshot([unusual]), before)

        missing = self.root / "missing.txt"
        with self.assertRaises(FileNotFoundError):
            self.service._read_source_event(missing)
        with self.assertRaises(FileNotFoundError):
            self.service._read_event(self.application, missing)

    def test_scan_isolation_repeated_scans_and_error_reporting(self):
        valid_text = self.write(
            "2024-06-01_valid.txt",
            "FDA Approval Letter\nNDA 123456\nDate: 2024-06-02",
        )
        valid_pdf = self.write(
            "2024-06-03_valid.pdf",
            text_pdf("FDA Information Request\nNDA 123456\nDate: 2024-06-04"),
        )
        corrupt_pdf = self.write("bad.pdf", b"not a pdf", mtime=date(2024, 6, 5))
        corrupt_docx = self.write("bad.docx", b"not a zip", mtime=date(2024, 6, 6))
        unsupported = self.write("data.bin", b"binary", mtime=date(2024, 6, 7))
        nested = self.write(
            "nested/good.txt", "Sponsor Response\nNDA 123456",
            mtime=date(2024, 6, 8),
        )
        nested_bad = self.write(
            "nested/deeper/bad.pdf", b"bad", mtime=date(2024, 6, 9),
        )
        paths = [valid_text, valid_pdf, corrupt_pdf, corrupt_docx,
                 unsupported, nested, nested_bad]
        before = self.snapshot(paths)

        errors = []
        events = self.service.correspondence_events(
            self.application, self.folder, errors,
        )
        self.assertEqual(errors, [])
        by_path = {event.source_document: event for event in events}
        self.assertEqual(set(by_path), {path.absolute() for path in paths})
        self.assertEqual(by_path[valid_text.absolute()].event_title, "valid")
        self.assertEqual(by_path[valid_text.absolute()].application_id, "NDA 123456")
        self.assertEqual(by_path[valid_pdf.absolute()].application_id, "NDA 123456")
        self.assertEqual(by_path[nested.absolute()].event_title, "good")
        self.assertEqual(by_path[unsupported.absolute()].source_type, "Other")
        self.assertTrue(by_path[corrupt_pdf.absolute()].extraction_error)
        self.assertIn("Word document",
                      by_path[corrupt_docx.absolute()].extraction_error)
        self.assertTrue(by_path[nested_bad.absolute()].extraction_error)
        self.assertEqual(self.snapshot(paths), before)

        again = CorrespondenceService(self.settings)
        repeated = again.correspondence_events(self.application, self.folder, [])
        self.assertEqual([event.source_document for event in repeated],
                         [event.source_document for event in events])
        self.assertEqual(self.snapshot(paths), before)

        inventory, directories = self.service.correspondence_inventory(
            self.application, self.folder, [],
        )
        self.assertEqual(len(inventory), len(events))
        listed = {path for directory, _ in directories for path in [directory]}
        self.assertIn(self.folder, {path.absolute() for path in listed})
        self.assertIn((self.folder / "nested").absolute(),
                      {path.absolute() for path in listed})
        self.assertIn((self.folder / "nested" / "deeper").absolute(),
                      {path.absolute() for path in listed})
        self.assertEqual(self.snapshot(paths), before)

        flaky = CorrespondenceService(self.settings)
        original = flaky._read_event

        def failing(application_path, source_path):
            if source_path.name == "good.txt":
                raise FileNotFoundError("simulated disappearance")
            return original(application_path, source_path)

        scan_errors = []
        with patch.object(flaky, "_read_event", side_effect=failing):
            partial = flaky.correspondence_events(
                self.application, self.folder, scan_errors,
            )
        partial_paths = {event.source_document for event in partial}
        self.assertNotIn(nested.absolute(), partial_paths)
        self.assertIn(valid_text.absolute(), partial_paths)
        self.assertIn(valid_pdf.absolute(), partial_paths)
        self.assertIn(corrupt_pdf.absolute(), partial_paths)
        self.assertEqual(len(scan_errors), 1)
        self.assertIn(str(nested.absolute()), scan_errors[0])
        self.assertIn("simulated disappearance", scan_errors[0])

    def test_cache_reuse_invalidation_invalid_entry_and_source_integrity(self):
        path = self.write(
            "2024-06-01_cache.txt",
            "FDA Approval Letter\nNDA 123456\nDate: 2024-06-02",
        )
        before = self.snapshot([path])
        first = CorrespondenceService(self.settings)
        event = first._read_event(self.application, path)
        self.assertEqual(event.event_type, "FDA Approval Letter")
        cache_path = _cache_path(self.settings)
        self.assertTrue(cache_path.is_file())
        self.assertEqual(cache_path.parent.name, ".urv-cache")
        connection = sqlite3.connect(str(cache_path))
        try:
            rows = connection.execute(
                "SELECT key, length(payload) FROM events"
            ).fetchall()
        finally:
            connection.close()
        self.assertGreaterEqual(len(rows), 1)
        self.assertEqual(self.snapshot([path]), before)

        second = CorrespondenceService(self.settings)
        with patch.object(CorrespondenceService, "_read_source_event",
                          side_effect=AssertionError("cache was not reused")):
            cached = second._read_event(self.application, path)
        self.assertEqual(cached.event_title, event.event_title)
        self.assertEqual(cached.event_type, event.event_type)
        self.assertEqual(cached.event_date, event.event_date)
        self.assertEqual(cached.application_id, event.application_id)
        self.assertEqual(self.snapshot([path]), before)

        path.write_text(
            "FDA Information Request\nNDA 654321\nDate: 2024-06-05",
            encoding="utf-8",
        )
        changed_before = self.snapshot([path])
        third = CorrespondenceService(self.settings)
        changed = third._read_event(self.application, path)
        self.assertEqual(changed.event_type, "FDA Information Request")
        self.assertEqual(changed.application_id, "NDA 654321")
        self.assertEqual(changed.event_date, date(2024, 6, 5))
        self.assertEqual(changed.date_source, "content")
        self.assertEqual(self.snapshot([path]), changed_before)

        connection = sqlite3.connect(str(cache_path))
        try:
            keys = [row[0] for row in connection.execute("SELECT key FROM events")]
            connection.execute("UPDATE events SET payload=?",
                               ('{"invalid":',))
            connection.commit()
        finally:
            connection.close()
        self.assertTrue(keys)
        fourth = CorrespondenceService(self.settings)
        with patch.object(CorrespondenceService, "_read_source_event",
                          wraps=CorrespondenceService._read_source_event) as extract:
            repaired = fourth._read_event(self.application, path)
        self.assertEqual(extract.call_count, 1)
        self.assertEqual(repaired.event_type, "FDA Information Request")
        self.assertEqual(repaired.application_id, "NDA 654321")
        self.assertEqual(self.snapshot([path]), changed_before)

        path.unlink()
        fifth = CorrespondenceService(self.settings)
        with self.assertRaises(FileNotFoundError):
            fifth._read_event(self.application, path)


class NonEctdFolderIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patch("user_data_manager._default_user_data_path",
              return_value=self.root / "store").start()
        patch.object(ApplicationLibraryPanel, "scan").start()
        patch.object(EctdWindow, "_schedule_document_index").start()
        patch.object(EctdWindow, "_start_summary_refresh").start()
        self.addCleanup(patch.stopall)
        self.manager = UserDataManager()
        self.application_root = self.root / "nda123456"
        self.window_count = 0

    def window(self):
        self.window_count += 1
        settings = QSettings(
            str(self.root / "settings_{}.ini".format(self.window_count)),
            QSettings.Format.IniFormat,
        )
        settings.setFallbacksEnabled(False)
        settings.setValue("license/tier", "professional")
        window = EctdWindow(settings=settings, user_data_manager=self.manager)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        window.close()
        window.deleteLater()
        QTest.qWait(20)

    def model(self):
        return load_submission(self.application_root)

    @staticmethod
    def tree_items(item):
        yield item
        for index in range(item.childCount()):
            yield from NonEctdFolderIntegrationTests.tree_items(
                item.child(index)
            )

    def state(self, window, model):
        return window._loaded_applications[window._application_key(model)]

    def event_items(self, window, model):
        found = []
        for item in self.tree_items(self.state(window, model).tree_item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem):
                found.append((item, payload.event))
        return found

    def folder_items(self, window, model):
        found = {}
        for item in self.tree_items(self.state(window, model).tree_item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, NonEctdFolder):
                found[payload.path] = item
        return found

    def write_application(self):
        write_sequence(
            self.application_root, "0000",
            regional=leaf("cover", "new", "cover.txt"),
            m2=leaf("doc", "new", "doc.txt"),
        )
        sequence = self.application_root / "0000"
        regional = sequence / "m1" / "us" / "us-regional.xml"
        regional.write_text(
            '<fda-regional:fda-regional '
            'xmlns:fda-regional="http://www.ich.org/fda" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<admin><application-set><application><application-information>'
            '<application-number application-type="nda">123456</application-number>'
            '</application-information><submission-information>'
            '<submission-id submission-type="original">1</submission-id>'
            '<sequence-number>0000</sequence-number>'
            '<submission-date>2024-01-05</submission-date>'
            '</submission-information></application></application-set></admin>'
            '<m1-regional><m1-2-cover-letters>'
            '<leaf ID="cover" operation="new" xlink:href="cover.txt">'
            '<title>Cover Letter</title></leaf>'
            '</m1-2-cover-letters></m1-regional>'
            '</fda-regional:fda-regional>',
            encoding="utf-8",
        )
        (sequence / "m1" / "us" / "cover.txt").write_text(
            "Product Name: Example Product\nCover letter", encoding="utf-8",
        )
        (sequence / "doc.txt").write_text("Indexed doc", encoding="utf-8")
        (sequence / "unindexed.txt").write_text(
            "FDA Approval Letter\nNDA 123456\nDate: 2024-02-01",
            encoding="utf-8",
        )
        return sequence

    @staticmethod
    def snapshot(paths):
        return {
            path: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size)
            for path in paths
        }

    def test_single_document_folder_metadata_chronology_and_navigation(self):
        self.write_application()
        content = self.root / "correspondence"
        content.mkdir()
        document = content / "2024-07-01_Approval_Letter.txt"
        document.write_text(
            "FDA Approval Letter\nNDA 123456\nDate: July 2, 2024",
            encoding="utf-8",
        )
        before = self.snapshot([document])
        window = self.window()
        model = self.model()
        window.non_ectd_folders.add(model.folder_path, content)
        window._load_library_application(model)
        state = self.state(window, model)
        events = [(item, event) for item, event in self.event_items(window, model)
                  if event.source_document.is_relative_to(content)]
        self.assertEqual(len(events), 1)
        item, event = events[0]
        self.assertEqual(event.source_document, document.absolute())
        self.assertEqual(event.event_title, "Approval Letter")
        self.assertEqual(event.event_type, "FDA Approval Letter")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 7, 2))
        self.assertEqual(event.date_source, "content")
        self.assertIsNone(event.associated_sequence)
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(model.product_id, "Example Product")
        self.assertIs(window._application_for_tree_item(item), model)
        self.assertIn(str(document), item.toolTip(0))
        self.assertEqual(self.snapshot([document]), before)

        with patch.object(window, "_open_document_from_tree") as opened:
            window._on_tree_item_clicked(item, 0)
        opened.assert_called_once_with(document.absolute(), "Approval Letter")

        records, warnings = window._collect_regulatory_report_records(
            [window._application_key(model)]
        )
        matching = [record for record in records
                    if record.record_title == "Approval Letter"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].source_type, "Correspondence")
        self.assertEqual(matching[0].application_number, "NDA 123456")
        self.assertEqual(matching[0].record_date, date(2024, 7, 2))
        self.assertFalse(any(str(document) in warning for warning in warnings))

        window._refresh_lifecycle_tree(model)
        refreshed = self.state(window, model)
        refreshed_events = [
            (item, event) for item, event in self.event_items(window, model)
            if event.source_document.is_relative_to(content)
        ]
        self.assertEqual(len(refreshed_events), 1)
        self.assertEqual(refreshed_events[0][1].source_document,
                         document.absolute())
        self.assertIsNotNone(refreshed.tree_item)
        self.assertEqual(self.snapshot([document]), before)

    def test_mixed_nested_folder_chronology_navigation_errors_and_duplicates(self):
        sequence = self.write_application()
        content = self.root / "correspondence"
        nested = content / "nested"
        deeper = nested / "deeper"
        deeper.mkdir(parents=True)
        txt = content / "2024-03-01_Information_Request.txt"
        txt.write_text(
            "FDA Information Request\nNDA 123456\nDate: 2024-03-02",
            encoding="utf-8",
        )
        pdf = content / "2024-02-01_Sponsor_Reply.pdf"
        pdf.write_bytes(text_pdf(
            "Sponsor Response\nNDA 123456\nDate: February 3, 2024"
        ))
        eml = content / "Question.eml"
        message = EmailMessage()
        message["From"] = "sender@example.test"
        message["To"] = "reviewer@example.test"
        message["Subject"] = "Information Request"
        message["Date"] = "Thu, 04 Apr 2024 12:00:00 +0000"
        message.set_content("Please review.\nNDA 123456")
        eml.write_bytes(message.as_bytes())
        docx = nested / "2024-04-01_Approval_Letter.docx"
        docx.write_bytes(docx_bytes(
            "FDA Approval Letter\nNDA 123456\nDate: April 2, 2024",
            title="Approval Letter", author="Sponsor RA",
            created="2024-04-01T08:00:00Z",
        ))
        note = nested / "note.txt"
        note.write_text("General note", encoding="utf-8")
        bad = nested / "bad.pdf"
        bad.write_bytes(b"not a pdf")
        deep_note = deeper / "2024-04-06_note.txt"
        deep_note.write_text("General note", encoding="utf-8")
        unsupported = content / "data.bin"
        unsupported.write_bytes(b"binary")
        from test_pdf_restoration import ESTAR_DATASETS, xfa_pdf
        estar = content / "2024-07-10_estar.pdf"
        estar.write_bytes(xfa_pdf(
            ESTAR_DATASETS,
            title="electronic Submission Template And Resource",
        ))

        set_mtime(txt, date(2024, 3, 10))
        set_mtime(pdf, date(2024, 2, 10))
        set_mtime(eml, date(2024, 4, 15))
        set_mtime(docx, date(2024, 4, 10))
        set_mtime(note, date(2024, 5, 1))
        set_mtime(bad, date(2024, 6, 1))
        set_mtime(deep_note, date(2024, 4, 12))
        set_mtime(unsupported, date(2024, 6, 2))
        set_mtime(estar, date(2024, 7, 10))
        set_mtime(deeper, date(2024, 4, 20))
        set_mtime(nested, date(2024, 6, 15))

        content_paths = [txt, pdf, eml, docx, note, bad, deep_note,
                         unsupported, estar]
        source_paths = content_paths + [
            sequence / "unindexed.txt",
            sequence / "m1" / "us" / "cover.txt",
            sequence / "doc.txt",
        ]
        before = self.snapshot(source_paths)

        window = self.window()
        model = self.model()
        window.non_ectd_folders.add(model.folder_path, content)
        window._load_library_application(model)
        state = self.state(window, model)
        all_events = self.event_items(window, model)
        by_path = {event.source_document: (item, event)
                   for item, event in all_events}
        for path in content_paths:
            self.assertIn(path.absolute(), by_path)
        self.assertIn((sequence / "unindexed.txt").absolute(), by_path)
        self.assertEqual(len(by_path), len(all_events))
        self.assertEqual(self.snapshot(source_paths), before)

        item, event = by_path[txt.absolute()]
        self.assertEqual(event.event_title, "Information Request")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 3, 2))
        self.assertEqual(event.date_source, "content")
        self.assertIsNone(event.associated_sequence)

        item, event = by_path[pdf.absolute()]
        self.assertEqual(event.event_title, "Reply")
        self.assertEqual(event.event_type, "Sponsor Response")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 2, 3))
        self.assertEqual(event.date_source, "content")

        item, event = by_path[eml.absolute()]
        self.assertEqual(event.event_title, "Information Request")
        self.assertEqual(event.author, "sender@example.test")
        self.assertEqual(event.event_type, "FDA Information Request")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 4, 4))
        self.assertEqual(event.date_source, "email_date")

        docx_item, event = by_path[docx.absolute()]
        self.assertEqual(event.event_title, "Approval Letter")
        self.assertEqual(event.author, "Sponsor RA")
        self.assertEqual(event.event_type, "FDA Approval Letter")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.application_id, "NDA 123456")
        self.assertEqual(event.event_date, date(2024, 4, 2))
        self.assertEqual(event.date_source, "content")
        self.assertIsNone(event.associated_sequence)

        item, event = by_path[note.absolute()]
        self.assertEqual(event.event_title, "note")
        self.assertEqual(event.event_type, "General Correspondence")
        self.assertEqual(event.source_type, "Non-eCTD")
        self.assertFalse(event.application_id)
        self.assertEqual(event.event_date, date(2024, 5, 1))
        self.assertEqual(event.date_source, "file_modified")
        self.assertIsNone(event.associated_sequence)

        item, event = by_path[deep_note.absolute()]
        self.assertEqual(event.event_title, "note")
        self.assertEqual(event.event_date, date(2024, 4, 6))
        self.assertEqual(event.date_source, "filename")
        self.assertIsNone(event.associated_sequence)

        bad_item, bad_event = by_path[bad.absolute()]
        self.assertEqual(bad_event.event_title, "bad")
        self.assertEqual(bad_event.source_type, "Non-eCTD")
        self.assertEqual(bad_event.event_date, date(2024, 6, 1))
        self.assertEqual(bad_event.date_source, "file_modified")
        self.assertTrue(bad_event.extraction_error)
        self.assertIn("Metadata extraction failed:", bad_item.toolTip(0))
        self.assertIn(bad_event.extraction_error, bad_item.toolTip(0))

        item, event = by_path[unsupported.absolute()]
        self.assertEqual(event.source_type, "Other")
        self.assertEqual(event.extraction_error, "")
        self.assertEqual(event.event_date, date(2024, 6, 2))

        estar_item, estar_event = by_path[estar.absolute()]
        self.assertIsNotNone(estar_event.estar)
        self.assertEqual(estar_event.event_type, "eSTAR Submission")
        self.assertEqual(estar_event.source_type, "Other")
        self.assertEqual(estar_event.extraction_error, "")
        self.assertGreater(estar_item.childCount(), 0)
        with patch.object(window, "_open_document_from_tree") as opened:
            window._on_tree_item_clicked(estar_item, 0)
        opened.assert_not_called()
        self.assertTrue(estar_item.isExpanded())

        unindexed_item, unindexed_event = by_path[
            (sequence / "unindexed.txt").absolute()
        ]
        self.assertEqual(unindexed_event.event_title, "unindexed")
        self.assertEqual(unindexed_event.event_type, "FDA Approval Letter")
        self.assertEqual(unindexed_event.application_id, "NDA 123456")
        self.assertEqual(unindexed_event.event_date, date(2024, 2, 1))
        self.assertEqual(unindexed_event.associated_sequence, "0000")
        self.assertIs(window._application_for_tree_item(unindexed_item), model)

        folders = self.folder_items(window, model)
        self.assertIn(nested.absolute(), folders)
        self.assertIn(deeper.absolute(), folders)
        nested_item = folders[nested.absolute()]
        deeper_item = folders[deeper.absolute()]
        self.assertIs(deeper_item.parent(), nested_item)
        self.assertIs(docx_item.parent(), nested_item)
        deep_item = by_path[deep_note.absolute()][0]
        self.assertIs(deep_item.parent(), deeper_item)

        def item_date(item):
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionSequence):
                return window._sequence_lifecycle_event(
                    model.folder_path, payload
                ).event_date
            if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                return payload.event.event_date
            return None

        for item in self.tree_items(state.tree_item):
            dated = [(item_date(item.child(index)), index)
                     for index in range(item.childCount())]
            values = [value for value, _ in dated if value is not None]
            self.assertEqual(values, sorted(values), item.text(0))
        top_dates = [item_date(state.tree_item.child(index))
                     for index in range(state.tree_item.childCount())]
        self.assertEqual([value for value in top_dates if value is not None],
                         sorted(value for value in top_dates if value is not None))

        with patch.object(window, "_open_document_from_tree") as opened:
            window._on_tree_item_clicked(docx_item, 0)
        opened.assert_called_once_with(docx.absolute(), "Approval Letter")

        records, warnings = window._collect_regulatory_report_records(
            [window._application_key(model)]
        )
        titles = {record.record_title for record in records}
        for title in ["Information Request", "Reply", "Approval Letter",
                      "note"]:
            self.assertIn(title, titles)
        self.assertTrue(any(
            str(bad.absolute()) in warning
            and bad_event.extraction_error in warning
            for warning in warnings
        ))
        self.assertFalse(any(str(unsupported.absolute()) in warning
                             for warning in warnings))

        window._refresh_lifecycle_tree(model)
        refreshed = self.event_items(window, model)
        refreshed_by_path = {event.source_document: event
                             for _, event in refreshed}
        self.assertEqual(len(refreshed), len(all_events))
        self.assertEqual(set(refreshed_by_path), set(by_path))
        self.assertEqual(refreshed_by_path[bad.absolute()].extraction_error,
                         bad_event.extraction_error)
        self.assertEqual(self.snapshot(source_paths), before)

    def test_chronology_preserves_folder_hierarchy_and_avoids_folder_mtime_dates(self):
        self.write_application()
        team = self.root / "Team 18 - United Biotherapeutics"
        casgevy = team / "Casgevy"
        encelto = team / "Encelto"
        deeper = casgevy / "Nested"
        deeper.mkdir(parents=True)
        encelto.mkdir()
        casgevy_doc = casgevy / "2023-03-31_casgevy review.txt"
        casgevy_doc.write_text("General review note", encoding="utf-8")
        deep_doc = deeper / "2023-04-01_deep review.txt"
        deep_doc.write_text("General review note", encoding="utf-8")
        encelto_doc = encelto / "2024-04-18_encelto review.txt"
        encelto_doc.write_text("General review note", encoding="utf-8")
        direct_files = {
            "2024-04-20_guidance list.txt": "General guidance note",
            "2024-10-15_HW#1.txt": "General meeting note",
            "2024-12-30_RegulatoryStrategy.txt": "General strategy note",
            "2025-01-05_regulatory questions.txt": "General question note",
            "2025-02-10_Wang-2020.txt": "General publication note",
        }
        for name, text in direct_files.items():
            (team / name).write_text(text, encoding="utf-8")
        set_mtime(team, date(2026, 12, 22))
        set_mtime(casgevy, date(2026, 12, 21))
        set_mtime(encelto, date(2026, 12, 20))
        set_mtime(deeper, date(2026, 12, 19))

        window = self.window()
        model = self.model()
        window.non_ectd_folders.add(model.folder_path, team)
        window._load_library_application(model)
        window._navigator_refresh_timer.stop()
        window._refresh_navigator_projection()
        state = self.state(window, model)
        folders = self.folder_items(window, model)
        casgevy_item = folders[casgevy.absolute()]
        encelto_item = folders[encelto.absolute()]
        deeper_item = folders[deeper.absolute()]
        tree_doc = next(
            item for item in self.tree_items(casgevy_item)
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), LifecycleTreeItem)
            and item.data(0, Qt.ItemDataRole.UserRole).event.source_document
            == casgevy_doc.absolute()
        )
        deep_tree_doc = next(
            item for item in self.tree_items(deeper_item)
            if isinstance(item.data(0, Qt.ItemDataRole.UserRole), LifecycleTreeItem)
            and item.data(0, Qt.ItemDataRole.UserRole).event.source_document
            == deep_doc.absolute()
        )
        self.assertIs(deep_tree_doc.parent(), deeper_item)
        self.assertIs(tree_doc.parent(), casgevy_item)
        self.assertIs(deeper_item.parent(), casgevy_item)

        for folder_item, folder_path in (
            (casgevy_item, casgevy), (encelto_item, encelto), (deeper_item, deeper),
        ):
            event = folder_item.data(0, Qt.ItemDataRole.UserRole).event
            self.assertIsNone(event.event_date, folder_path)
            self.assertEqual(event.date_source, "unavailable")
            self.assertIsNone(event.original_extracted_values["date"])
        nested_event = tree_doc.data(0, Qt.ItemDataRole.UserRole).event
        self.assertEqual(nested_event.event_date, date(2023, 3, 31))
        self.assertEqual(nested_event.date_source, "filename")

        proxy = window.navigator_model
        application_index = proxy.mapFromSource(window.tree.indexFromItem(state.tree_item))
        self.assertTrue(application_index.isValid())
        def proxy_children(index):
            return [proxy.index(row, 0, index) for row in range(proxy.rowCount(index))]
        def source_item(index):
            return window.tree.itemFromIndex(proxy.mapToSource(index))
        def proxy_path(index):
            payload = source_item(index).data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, LifecycleTreeItem):
                return payload.event.source_document
            if isinstance(payload, NonEctdFolder):
                return payload.path
            return None
        top_level = proxy_children(application_index)
        team_paths = {path.absolute() for path in (
            casgevy, encelto, deeper, casgevy_doc, deep_doc, encelto_doc,
            *(team / name for name in direct_files),
        )}
        top_team_paths = [proxy_path(index) for index in top_level
                          if proxy_path(index) in team_paths]
        immediate = ({casgevy.absolute(), encelto.absolute()}
                     | {(team / name).absolute() for name in direct_files})
        self.assertEqual(len(top_team_paths), 7)
        self.assertEqual(set(top_team_paths), immediate)
        self.assertNotIn(casgevy_doc.absolute(), top_team_paths)
        self.assertNotIn(deep_doc.absolute(), top_team_paths)
        self.assertNotIn(encelto_doc.absolute(), top_team_paths)
        casgevy_index = proxy.mapFromSource(window.tree.indexFromItem(casgevy_item))
        encelto_index = proxy.mapFromSource(window.tree.indexFromItem(encelto_item))
        self.assertTrue(proxy.hasChildren(casgevy_index))
        self.assertTrue(proxy.hasChildren(encelto_index))
        casgevy_children = proxy_children(casgevy_index)
        self.assertEqual({proxy_path(index) for index in casgevy_children},
                         {deeper.absolute(), casgevy_doc.absolute()})
        self.assertEqual({proxy_path(index) for index in proxy_children(encelto_index)},
                         {encelto_doc.absolute()})
        deeper_index = proxy.mapFromSource(window.tree.indexFromItem(deeper_item))
        self.assertEqual({proxy_path(index) for index in proxy_children(deeper_index)},
                         {deep_doc.absolute()})
        self.assertEqual(proxy.parent(proxy.mapFromSource(
            window.tree.indexFromItem(tree_doc))), casgevy_index)

        top_dates = []
        for index in top_level:
            payload = source_item(index).data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, SubmissionSequence):
                continue
            if isinstance(payload, (LifecycleTreeItem, NonEctdFolder)):
                top_dates.append(payload.event.event_date)
        dated = [value for value in top_dates if value is not None]
        self.assertEqual(dated, sorted(dated))
        self.assertEqual(top_dates, sorted(top_dates, key=lambda value: (value is None, value or date.max)))


if __name__ == "__main__":
    unittest.main()
