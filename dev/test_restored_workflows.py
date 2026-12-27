"""Focused regression tests for restored missing implementations."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QSettings
from PySide6.QtWidgets import QApplication

from correspondence import CorrespondenceService
from desktop_app import DocumentViewerPane, inspect_indexed_pdf_entries
from pdf_comparison import compare_pdfs, extract_pdf
from pdf_test_fixtures import text_pdf
from published_output_check import inspect_signature_and_forms
from test_pdf_restoration import ESTAR_DATASETS, xfa_pdf


ROOT = Path(__file__).resolve().parent


def _two_page_pdf(path: Path, pages: list[str], *, outline: bool = False) -> None:
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    with tempfile.TemporaryDirectory() as directory:
        for index, text in enumerate(pages):
            single = Path(directory) / "page-{}.pdf".format(index)
            single.write_bytes(text_pdf(text))
            reader = PdfReader(str(single))
            writer.add_page(reader.pages[0])
    if outline:
        for index, title in enumerate(("Chapter One", "Chapter Two")):
            writer.add_outline_item(title=title, page_number=index)
    with path.open("wb") as target:
        writer.write(target)


def _signature_field_pdf(path: Path, *, populated: bool = False) -> None:
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    field = DictionaryObject({
        NameObject("/FT"): NameObject("/Sig"), NameObject("/T"): TextStringObject("Signature1"),
    })
    if populated:
        field[NameObject("/V")] = DictionaryObject({
            NameObject("/Type"): NameObject("/Sig"), NameObject("/Filter"): NameObject("/Adobe.PPKLite"),
        })
    writer._root_object[NameObject("/AcroForm")] = DictionaryObject({
        NameObject("/Fields"): ArrayObject([writer._add_object(field)]),
    })
    with path.open("wb") as target:
        writer.write(target)


class RestoredWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        self.service = CorrespondenceService(self.settings)

    def test_source_event_metadata_for_text_email_docx_icsr_and_estar(self):
        text = self.root / "2024-01-05_sponsor_response.txt"
        text.write_text(
            "Product Name: AeroFlow\nDate: January 5, 2024\nSequence Number: 0007\n"
            "NDA 123456\nSponsor response to FDA request", encoding="utf-8",
        )
        event = self.service._read_source_event(text)
        self.assertEqual(event.event_type, "Sponsor Response")
        self.assertEqual(event.source_type, "Correspondence")
        self.assertEqual(event.event_date.isoformat(), "2024-01-05")
        self.assertEqual(event.date_source, "content")
        self.assertEqual(event.associated_sequence, "0007")
        self.assertEqual(event.application_id, "NDA 123456")

        email_path = self.root / "message.eml"
        email_path.write_text(
            "From: Jane Doe <jane@example.com>\nTo: FDA <test@fda.gov>\n"
            "Date: Tue, 15 Jun 2022 10:00:00 +0000\nSubject: NDA 123456 Information Request\n\n"
            "Please respond to NDA 123456.\n", encoding="utf-8",
        )
        event = self.service._read_source_event(email_path)
        self.assertEqual(event.date_source, "email_date")
        self.assertEqual(event.event_date.isoformat(), "2022-06-15")
        self.assertEqual(event.author, "Jane Doe <jane@example.com>")
        self.assertEqual(event.event_title, "NDA 123456 Information Request")
        self.assertEqual(event.application_id, "NDA 123456")

        docx = self.root / "letter.docx"
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>Sponsor letter text</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>NDA 777777</w:t></w:r></w:p></w:body></w:document>',
            )
            archive.writestr(
                "docProps/core.xml",
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>Office Letter</dc:title>'
                '<dc:creator>Dr. Office</dc:creator>'
                '<dcterms:created xsi:type="dcterms:W3CDTF">2024-02-01T10:00:00Z</dcterms:created>'
                '</cp:coreProperties>',
            )
        event = self.service._read_source_event(docx)
        self.assertEqual(event.date_source, "document_metadata")
        self.assertEqual(event.event_date.isoformat(), "2024-02-01")
        self.assertEqual(event.author, "Dr. Office")
        self.assertEqual(event.event_title, "Office Letter")
        self.assertEqual(event.application_id, "NDA 777777")

        icsr = self.root / "safety.xml"
        icsr.write_text(
            '<MCCI_IN200100UV01 xmlns="urn:hl7-org:v3"><controlActProcess><subject><investigationEvent>'
            '<effectiveTime><low value="20220101"/></effectiveTime>'
            '<availabilityTime value="20220615"/><subjectOf1><controlActEvent><author><assignedEntity>'
            '<assignedPerson><name><given>Doctor</given><family>Roger Robertson</family></name>'
            '</assignedPerson></assignedEntity></author></controlActEvent></subjectOf1>'
            '</investigationEvent></subject></controlActProcess></MCCI_IN200100UV01>',
            encoding="utf-8",
        )
        event = self.service._read_source_event(icsr)
        self.assertEqual(event.source_type, "ICSR")
        self.assertEqual(event.event_date.isoformat(), "2022-06-15")
        self.assertEqual(event.date_source, "icsr_most_recent_information")
        self.assertEqual(event.author, "Doctor Roger Robertson")

        estar = self.root / "sample.pdf"
        estar.write_bytes(xfa_pdf(ESTAR_DATASETS, title="electronic submission template and resource"))
        event = self.service._read_source_event(estar, metadata_only=True)
        self.assertIsNotNone(event.estar)
        self.assertEqual(event.estar.template, "nIVD eSTAR")
        self.assertEqual(event.estar.title, "Initial 510(k)")
        self.assertEqual(event.source_type, "Other")
        self.assertEqual(event.event_type, "eSTAR Submission")

    def test_pdf_comparison_extracts_pages_headings_and_empty_pages(self):
        old = self.root / "old.pdf"
        new = self.root / "new.pdf"
        _two_page_pdf(old, ["Shared paragraph", "Old paragraph"], outline=True)
        _two_page_pdf(new, ["Shared paragraph", "New paragraph"], outline=True)
        extracted = extract_pdf(old)
        self.assertEqual(extracted.pages, 2)
        self.assertEqual([section.heading for section in extracted.sections],
                         ["Chapter One", "Chapter Two"])
        self.assertEqual(extracted.empty_pages, ())
        comparison = compare_pdfs(old, new)
        self.assertEqual(len(comparison.changes), 1)
        self.assertEqual(comparison.changes[0].kind, "modified")
        self.assertEqual(comparison.changes[0].old.heading, "Chapter Two")

        blank = self.root / "blank.pdf"
        blank.write_bytes(text_pdf(""))
        self.assertEqual(extract_pdf(blank).empty_pages, (1,))

    def test_published_output_forms_and_conservative_signatures(self):
        signed = self.root / "signed.pdf"
        signed.write_bytes(text_pdf("FDA Form 1571", "/s/ Jane Doe"))
        signature, forms = inspect_signature_and_forms(signed, Event())
        self.assertEqual(forms, {"1571"})
        self.assertEqual(signature.status, "Apparently Signed")
        self.assertTrue(any("electronic or typed signature indication" in item.casefold()
                            for item in signature.evidence))

        blank = self.root / "blank.pdf"
        blank.write_bytes(text_pdf("No signature indication"))
        signature, forms = inspect_signature_and_forms(blank, Event())
        self.assertEqual(signature.status, "Unable to Determine")
        self.assertEqual(forms, set())

        empty_field = self.root / "empty-field.pdf"
        _signature_field_pdf(empty_field)
        signature, _forms = inspect_signature_and_forms(empty_field, Event())
        self.assertEqual(signature.status, "Unsigned")
        self.assertIn("digital-signature field", signature.explanation.casefold())

        full_field = self.root / "full-field.pdf"
        _signature_field_pdf(full_field, populated=True)
        signature, _forms = inspect_signature_and_forms(full_field, Event())
        self.assertEqual(signature.status, "Apparently Signed")

    def test_indexed_pdf_inspection_worker_and_cache_results(self):
        plain = self.root / "plain.pdf"
        plain.write_bytes(text_pdf("Not an eSTAR"))
        estar = self.root / "estar.pdf"
        estar.write_bytes(xfa_pdf(ESTAR_DATASETS, title="electronic submission template and resource"))
        missing = self.root / "missing.pdf"
        stamp = [plain.stat().st_mtime_ns, plain.stat().st_size]
        request = [
            {"path": str(plain), "cached": None},
            {"path": str(estar), "cached": None},
            {"path": str(missing), "cached": None},
            {"path": str(plain), "cached": [stamp, True]},
        ]
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--indexed-pdf-inspection-worker"],
            cwd=self.root, input=json.dumps(request), capture_output=True, text=True,
            encoding="utf-8", env=environment, timeout=90,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        messages = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([message["processed"] for message in messages if "processed" in message],
                         [1, 2, 3, 4])
        results = next(message["results"] for message in messages if "results" in message)
        self.assertEqual(results[0]["status"], "checked")
        self.assertFalse(results[0]["detected"])
        self.assertEqual(results[1]["status"], "checked")
        self.assertTrue(results[1]["detected"])
        self.assertEqual(results[2], {"status": "missing"})
        self.assertTrue(results[3]["detected"])
        invalid_cache = inspect_indexed_pdf_entries([{"path": str(plain), "cached": "bad-cache"}])
        self.assertEqual(invalid_cache[0]["status"], "checked")
        self.assertFalse(invalid_cache[0]["detected"])

    def test_remote_goto_destination_page_from_clicked_annotation(self):
        from pypdf import PdfReader, PdfWriter
        from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject

        target = self.root / "target.pdf"
        _two_page_pdf(target, ["Target one", "Target two"])
        source = self.root / "source.pdf"
        source.write_bytes(text_pdf("Source page"))
        reader = PdfReader(str(source))
        writer = PdfWriter()
        writer.add_page(reader.pages[0])
        annotation = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([
                NumberObject(40), NumberObject(700), NumberObject(200), NumberObject(760),
            ]),
            NameObject("/A"): DictionaryObject({
                NameObject("/S"): NameObject("/GoToR"),
                NameObject("/F"): TextStringObject("target.pdf"),
                NameObject("/D"): ArrayObject([NumberObject(1), NameObject("/Fit")]),
            }),
        })
        writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(annotation)])
        with source.open("wb") as output:
            writer.write(output)
        self.assertEqual(
            DocumentViewerPane._remote_destination_page(source, target, 0, QPointF(100, 50)), 1,
        )
        no_link = self.root / "no-link.pdf"
        no_link.write_bytes(text_pdf("No link here"))
        with self.assertRaises(ValueError):
            DocumentViewerPane._remote_destination_page(no_link, target, 0, QPointF(100, 50))


if __name__ == "__main__":
    unittest.main()
