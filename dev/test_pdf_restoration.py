import hashlib
import importlib
import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, NameObject
from estar import EStarAttachment, inspect_estar, read_estar_attachment_pdf
from fda_form_data import extract_fda_1571_xfa_fields, fda_1571_submission_date_fields
from form_extractors import extract_xfa, is_xfa, read_attachment
from input_limits import InputLimitError
from mock_paths import REFERENCE_MATERIALS
from pdf_search import search_pdf
from pdf_structural_data import PdfStructuralData
from pdf_test_fixtures import text_pdf


DATASETS = (
    b'<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/">'
    b'<xfa:data><root><db_ind_id>12345</db_ind_id>'
    b'<db_sponsor_name>Example Sponsor</db_sponsor_name>'
    b'<db_sbmsn_date>20261224</db_sbmsn_date>'
    b'<rows><row>A</row><row>B</row></rows>'
    b'</root></xfa:data></xfa:datasets>'
)
ESTAR_DATASETS = (
    b'<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/">'
    b'<xfa:data><root><ApplicationType><ATRadioButton100>1</ATRadioButton100>'
    b'<USA><ATRadioButton110>1</ATRadioButton110></USA>'
    b'<ApplicationSubType><ATRadioButton130>1</ATRadioButton130>'
    b'<ATTextField135>K123456</ATTextField135></ApplicationSubType>'
    b'</ApplicationType><Version>7.01</Version><AttachmentManifest/>'
    b'<CompletionCheck>1</CompletionCheck><MarketingHistory/>'
    b'</root></xfa:data></xfa:datasets>'
)


def xfa_pdf(datasets=DATASETS, *, mode="array", attachment=None, title="",
            attachment_size="actual", compress_attachment=False):
    xfa = {
        "array": b"[(datasets) 5 0 R]",
        "single": b"5 0 R",
        "indirect": b"10 0 R",
    }[mode]
    catalog = b"<< /Type /Catalog /Pages 2 0 R /AcroForm 4 0 R"
    if attachment is not None:
        catalog += b" /Names << /EmbeddedFiles << /Names [(original-key) 7 0 R] >> >>"
    catalog += b" >>"
    objects = [
        catalog,
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>",
        b"<< /XFA " + xfa + b" >>",
        b"<< /Length %d >>\nstream\n" % len(datasets) + datasets + b"\nendstream",
        b"<< >>",
    ]
    if attachment is None:
        objects.extend((b"<< >>", b"<< >>"))
    else:
        encoded = zlib.compress(attachment) if compress_attachment else attachment
        size = len(attachment) if attachment_size == "actual" else attachment_size
        params = b"" if size is None else b" /Params << /Size %d >>" % size
        filter_entry = b" /Filter /FlateDecode" if compress_attachment else b""
        objects.extend((
            b"<< /Type /Filespec /F (report.pdf) /UF (report.pdf) "
            b"/Desc (fixture attachment) /EF << /F 8 0 R >> >>",
            b"<< /Type /EmbeddedFile /Length %d" % len(encoded) + params
            + filter_entry + b" >>\nstream\n" + encoded + b"\nendstream",
        ))
    objects.extend((
        b"<< /Title (" + title.encode("ascii") + b") >>",
        b"[(datasets) 5 0 R]",
    ))
    data = bytearray(b"%PDF-1.7\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 9 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(data)


class PdfRestorationTests(unittest.TestCase):
    def test_restored_modules_import(self):
        for module in ("pdf_search", "fda_form_data", "form_extractors", "estar", "application_summary"):
            with self.subTest(module=module):
                self.assertIsNotNone(importlib.import_module(module))

    def test_desktop_import_chain(self):
        self.assertIsNotNone(importlib.import_module("desktop_app"))

    def test_xfa_forms_and_fda_fields_for_all_packet_layouts(self):
        for mode in ("array", "single", "indirect"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "form.pdf"
                original = xfa_pdf(mode=mode)
                path.write_bytes(original)
                self.assertTrue(is_xfa(path))
                fields = extract_fda_1571_xfa_fields(path)
                self.assertEqual(fields["db_ind_id"], "12345")
                self.assertEqual(fields["db_sbmsn_date"], "20261224")
                form = extract_xfa(path)
                self.assertEqual(form.title, "FDA Form 1571 (Extracted Data)")
                self.assertEqual(
                    [field.value for field in form.fields if field.name == "row"],
                    ["A", "B"],
                )
                self.assertEqual(extract_xfa(original), form)
                self.assertEqual(path.read_bytes(), original)
                path.rename(path.with_name("released.pdf"))

    def test_attachment_compression_size_limits_and_missing_size(self):
        content = text_pdf("Embedded evidence")
        for size in ("actual", None):
            with self.subTest(size=size):
                source = xfa_pdf(ESTAR_DATASETS, attachment=content,
                                 attachment_size=size, compress_attachment=True)
                item = extract_xfa(source).attachments[0]
                if size is None:
                    with self.assertRaisesRegex(ValueError, "size is unavailable"):
                        read_attachment(source, item)
                else:
                    self.assertEqual(read_attachment(source, item), content)
        source = xfa_pdf(ESTAR_DATASETS, attachment=content, compress_attachment=True)
        with PdfStructuralData(source) as document:
            with patch("pdf_structural_data.MAX_FILE_BYTES", len(content) - 1):
                with self.assertRaises(InputLimitError):
                    document.read_attachment("original-key")
        for size in (1, len(content) + 1):
            with self.subTest(misdeclared_size=size):
                source = xfa_pdf(ESTAR_DATASETS, attachment=content,
                                 attachment_size=size, compress_attachment=True)
                with PdfStructuralData(source) as document:
                    with self.assertRaises(ValueError):
                        document.read_attachment("original-key")

    def test_encrypted_estars_and_password_protection(self):
        content = text_pdf("Encrypted attachment")
        source = xfa_pdf(ESTAR_DATASETS, attachment=content,
                         title="electronic Submission Template And Resource")
        for password in ("", "secret"):
            writer = PdfWriter(clone_from=PdfReader(io.BytesIO(source)))
            writer.encrypt(password, algorithm="AES-256")
            output = io.BytesIO()
            writer.write(output)
            encrypted = output.getvalue()
            if password:
                with self.assertRaisesRegex(ValueError, "password"):
                    extract_xfa(encrypted)
            else:
                info = inspect_estar(encrypted)
                self.assertEqual(info.attachments[0].key, "original-key")
                self.assertEqual(read_estar_attachment_pdf(encrypted, info.attachments[0]), content)

    def test_non_xfa_malformed_and_oversized_packets_are_explicit(self):
        self.assertFalse(is_xfa(text_pdf("plain document")))
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf("dynamic"))))
        writer.root_object[NameObject("/NeedsRendering")] = BooleanObject(True)
        output = io.BytesIO()
        writer.write(output)
        self.assertTrue(is_xfa(output.getvalue()))
        with self.assertRaisesRegex(ValueError, "datasets packet is not available"):
            extract_xfa(output.getvalue())
        with self.assertRaisesRegex(ValueError, "does not contain an XFA"):
            extract_xfa(text_pdf("plain document"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain.pdf"
            path.write_bytes(text_pdf("plain document"))
            self.assertIsNone(extract_fda_1571_xfa_fields(path))
        with self.assertRaises(ET.ParseError):
            extract_xfa(xfa_pdf(b'<!DOCTYPE x [<!ENTITY x "x">]><x>&x;</x>'))
        with patch("pdf_structural_data.MAX_TEXT_BYTES", 16):
            with self.assertRaises(InputLimitError):
                extract_xfa(xfa_pdf())
        with patch("pdf_structural_data.MAX_PDF_PAGES", 0):
            with self.assertRaises(InputLimitError):
                extract_xfa(xfa_pdf())

    def test_reference_estars_are_identified_without_source_changes(self):
        root = REFERENCE_MATERIALS / "med devices"
        for filename, template in (
            ("PreSTAR_3-1.pdf", "PreSTAR"),
            ("IVD_eSTAR_7-1.pdf", "IVD eSTAR"),
            ("nIVD_eSTAR_7-1.pdf", "nIVD eSTAR"),
        ):
            with self.subTest(filename=filename):
                path = root / filename
                if not path.exists():
                    self.skipTest("FDA reference eSTAR files are unavailable")
                digest = hashlib.sha256(path.read_bytes()).digest()
                info = inspect_estar(path)
                self.assertEqual(info.template, template)
                self.assertEqual(extract_xfa(path).title, "eSTAR (Extracted Data)")
                self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)

    def test_reference_fda_1571_standard_form_remains_readable(self):
        path = REFERENCE_MATERIALS / "FDA-1571_AcroForm_Sec_05-21-2026.pdf"
        if not path.exists():
            self.skipTest("FDA 1571 reference form is unavailable")
        digest = hashlib.sha256(path.read_bytes()).digest()
        self.assertFalse(is_xfa(path))
        self.assertIsNone(extract_fda_1571_xfa_fields(path))
        self.assertEqual(fda_1571_submission_date_fields(path), [])
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)

    def test_pdf_attachment_read_and_stale_reference(self):
        attachment = text_pdf("Embedded evidence")
        original = xfa_pdf(
            ESTAR_DATASETS,
            attachment=attachment,
            title="electronic Submission Template And Resource",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.pdf"
            path.write_bytes(original)
            form = extract_xfa(path)
            self.assertEqual(len(form.attachments), 1)
            item = form.attachments[0]
            self.assertEqual((item.key, item.name, item.size),
                             ("original-key", "report.pdf", len(attachment)))
            self.assertEqual(read_attachment(path, item), attachment)
            info = inspect_estar(path)
            self.assertEqual((info.template, info.title, info.completion),
                             ("nIVD eSTAR", "Initial 510(k)", "Reported complete"))
            self.assertEqual(info.application_id_texts, ("K123456",))
            selected = info.attachments[0]
            self.assertEqual((selected.key, selected.name, selected.size),
                             (item.key, item.name, item.size))
            for _ in range(3):
                self.assertEqual(read_estar_attachment_pdf(path, selected), attachment)
            with self.assertRaisesRegex(ValueError, "changed"):
                read_estar_attachment_pdf(
                    path, EStarAttachment(item.key, "other.pdf", item.description, item.size)
                )
            with self.assertRaisesRegex(ValueError, "Only embedded PDF"):
                read_estar_attachment_pdf(
                    path, EStarAttachment(item.key, "report.txt", item.description, item.size)
                )
            self.assertEqual(path.read_bytes(), original)
            path.rename(path.with_name("released.pdf"))

    def test_fda_xfa_values_contribute_to_application_suggestions(self):
        from application_summary import extract_suggestions

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "form-1571.pdf"
            path.write_bytes(xfa_pdf(DATASETS.replace(
                b"</root>", b"<db_indication>Example indication</db_indication></root>"
            )))
            request = {
                "application_id": "", "correspondence": "",
                "sequences": [{
                    "number": "0000", "application_numbers": [], "sponsor": "",
                    "documents": [{"title": "FDA Form 1571", "path": str(path)}],
                }],
            }
            result = extract_suggestions(request, extract_fda_1571_xfa_fields)
            self.assertEqual(result["values"]["indication"], "Example indication")
            self.assertEqual(result["errors"], [])

    def test_search_plain_pdf_and_xfa_values(self):
        result = search_pdf(text_pdf("alpha needle omega"), "needle")
        self.assertEqual(len(result.pages[0].match_locations), 1)
        self.assertIn("alpha needle omega", result.pages[0].text)
        result = search_pdf(xfa_pdf(), "Example Sponsor")
        self.assertTrue(result.extracted_form)
        self.assertIn("Example Sponsor", result.pages[0].text)


if __name__ == "__main__":
    unittest.main()
