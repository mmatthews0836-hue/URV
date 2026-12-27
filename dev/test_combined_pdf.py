"""Focused regression tests for restored combined-PDF generation."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    Fit,
    FloatObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from combined_pdf import PackageOptions, PackageRecord, create_combined_pdf
from pdf_test_fixtures import pdf_page_texts, text_pdf


ROOT = Path(__file__).resolve().parent


def _rectangle() -> ArrayObject:
    return ArrayObject([
        NumberObject(10), NumberObject(10), NumberObject(120), NumberObject(30),
    ])


def _make_pdf(
    path: Path,
    pages: list[str],
    *,
    bookmarks: list[tuple[str, int, object]] | None = None,
    nested_bookmarks: list[tuple[str, int, str, int]] | None = None,
    local_link: bool = False,
    nonlocal_link: bool = False,
    text_annotation: bool = False,
    form_field: bool = False,
    redaction: bool = False,
) -> None:
    writer = PdfWriter()
    for text in pages:
        single = PdfReader(io.BytesIO(text_pdf(text)))
        writer.add_page(single.pages[0])
    for title, page, fit in bookmarks or []:
        writer.add_outline_item(title=title, page_number=page, fit=fit)
    for parent_title, parent_page, child_title, child_page in nested_bookmarks or []:
        parent = writer.add_outline_item(title=parent_title, page_number=parent_page)
        writer.add_outline_item(title=child_title, page_number=child_page, parent=parent)
    if local_link:
        target = 1 if len(pages) > 1 else 0
        writer.add_annotation(0, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): _rectangle(),
            NameObject("/A"): DictionaryObject({
                NameObject("/S"): NameObject("/GoTo"),
                NameObject("/D"): ArrayObject([
                    writer.pages[target].indirect_reference, NameObject("/XYZ"),
                    NumberObject(17), NumberObject(700), FloatObject(1.5),
                ]),
            }),
        }))
    if nonlocal_link:
        writer.add_annotation(0, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): _rectangle(),
            NameObject("/A"): DictionaryObject({
                NameObject("/S"): NameObject("/URI"),
                NameObject("/URI"): TextStringObject("https://example.invalid/record"),
            }),
        }))
    if text_annotation:
        writer.add_annotation(0, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Rect"): _rectangle(),
            NameObject("/Contents"): TextStringObject("Reviewer note"),
        }))
    if form_field:
        writer.add_annotation(0, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("Field1"),
            NameObject("/Rect"): _rectangle(),
        }))
        writer._root_object[NameObject("/AcroForm")] = DictionaryObject({
            NameObject("/Fields"): ArrayObject([writer._add_object(DictionaryObject({
                NameObject("/FT"): NameObject("/Tx"),
                NameObject("/T"): TextStringObject("Field1"),
            }))]),
        })
    if redaction:
        writer.add_annotation(0, DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Redact"),
            NameObject("/Rect"): _rectangle(),
        }))
    with path.open("wb") as target:
        writer.write(target)


def _outline_tree(reader: PdfReader, items=None) -> list[dict]:
    result: list[dict] = []
    source = reader.outline if items is None else items
    for item in source:
        if isinstance(item, list):
            children = _outline_tree(reader, item)
            if result:
                result[-1]["children"].extend(children)
            else:
                result.extend(children)
            continue
        result.append({
            "title": item.title,
            "page": reader.get_destination_page_number(item),
            "item": item,
            "children": [],
        })
    return result


def _find_outline(entries: list[dict], title: str) -> dict | None:
    for entry in entries:
        if entry["title"] == title:
            return entry
        found = _find_outline(entry["children"], title)
        if found is not None:
            return found
    return None


def _link_targets(reader: PdfReader, page_index: int) -> list[dict]:
    page_map = {}
    for index, page in enumerate(reader.pages):
        reference = getattr(page, "indirect_reference", None)
        if reference is not None:
            page_map[(reference.idnum, reference.generation)] = index
    result = []
    annotations = reader.pages[page_index].get("/Annots")
    if annotations is None:
        return result
    for reference in annotations:
        annotation = reference.get_object()
        if str(annotation.get("/Subtype")) != "/Link":
            continue
        action = annotation.get("/A").get_object()
        destination = action.get("/D")
        page_reference = destination[0]
        result.append({
            "target": page_map.get((page_reference.idnum, page_reference.generation)),
            "kind": str(destination[1]) if len(destination) > 1 else "",
            "args": list(destination[2:]),
            "action": str(action.get("/S")),
        })
    return result


class CombinedPdfTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_combine_two_valid_pdfs_in_order(self):
        first = self.root / "first.pdf"
        second = self.root / "second.pdf"
        _make_pdf(first, ["Alpha page one", "Alpha page two"])
        _make_pdf(second, ["Beta page one"])
        original = {first: first.read_bytes(), second: second.read_bytes()}
        progress = []
        document, warnings, count = create_combined_pdf(
            [PackageRecord(first, "Alpha Record", ()),
             PackageRecord(second, "Beta Record", ())],
            PackageOptions((), (), ()),
            lambda done, total: progress.append((done, total)),
        )
        try:
            self.assertEqual(count, 2)
            self.assertEqual(warnings, [])
            self.assertEqual(document.page_count, 3)
            self.assertEqual(progress, [(1, 2), (2, 2)])
            data = document.tobytes()
        finally:
            document.close()
        texts = pdf_page_texts(data)
        self.assertEqual(len(texts), 3)
        self.assertIn("Alpha page one", texts[0])
        self.assertIn("Alpha page two", texts[1])
        self.assertIn("Beta page one", texts[2])
        reader = PdfReader(io.BytesIO(data))
        self.assertEqual(len(reader.pages), 3)
        entries = _outline_tree(reader)
        self.assertEqual([(entry["title"], entry["page"]) for entry in entries],
                         [("Alpha Record", 0), ("Beta Record", 2)])
        for source, content in original.items():
            self.assertEqual(source.read_bytes(), content)

    def test_multiple_pdfs_cover_toc_bookmarks_and_links(self):
        beta = self.root / "beta.pdf"
        alpha = self.root / "alpha.pdf"
        gamma = self.root / "gamma.pdf"
        _make_pdf(
            beta, ["Beta page one", "Beta page two"],
            bookmarks=[("Beta section", 1, Fit.xyz(left=12, top=700, zoom=1.5))],
            nested_bookmarks=[("Beta chapter", 0, "Beta detail", 1)],
        )
        _make_pdf(alpha, ["Alpha page one", "Alpha page two"], local_link=True)
        _make_pdf(gamma, ["Gamma page one"])
        original = {path: path.read_bytes() for path in (beta, alpha, gamma)}
        records = [
            PackageRecord(beta, "Beta Record", (("app", "Smoke Product"),)),
            PackageRecord(alpha, "Alpha Record", (("app", "Smoke Product"), ("sec", "Section A"))),
            PackageRecord(gamma, "Gamma Record", (("app", "Smoke Product"),)),
        ]
        options = PackageOptions(
            ("P-001",), ("Smoke Product",), ("NDA 123456",),
            include_cover=True, include_toc=True,
        )
        document, warnings, count = create_combined_pdf(records, options)
        try:
            self.assertEqual(count, 3)
            self.assertEqual(warnings, [])
            data = document.tobytes(garbage=3, deflate=True)
        finally:
            document.close()
        texts = pdf_page_texts(data)
        normalized = [" ".join(text.split()) for text in texts]
        self.assertIn("Combined Review Package", normalized[0])
        self.assertIn("Smoke Product", normalized[0])
        self.assertIn("P-001", normalized[0])
        self.assertIn("NDA 123456", normalized[0])
        self.assertIn("Table of Contents", normalized[1])
        content_markers = [
            "Beta page one", "Beta page two", "Alpha page one",
            "Alpha page two", "Gamma page one",
        ]
        positions = []
        for marker in content_markers:
            position = next(index for index, text in enumerate(normalized)
                            if marker in text)
            positions.append(position)
        self.assertEqual(positions, [2, 3, 4, 5, 6])
        self.assertEqual(len(texts), 7)
        reader = PdfReader(io.BytesIO(data))
        roots = _outline_tree(reader)
        self.assertEqual(len(roots), 1)
        root_entry = roots[0]
        self.assertEqual((root_entry["title"], root_entry["page"]), ("Smoke Product", 2))
        self.assertEqual(
            [(entry["title"], entry["page"]) for entry in root_entry["children"]],
            [("Beta Record", 2), ("Section A", 4), ("Gamma Record", 6)],
        )
        beta_entry = _find_outline(roots, "Beta Record")
        self.assertIsNotNone(beta_entry)
        beta_children = beta_entry["children"]
        self.assertIn(("Beta section", 3), [(item["title"], item["page"]) for item in beta_children])
        self.assertIn(("Beta chapter", 2), [(item["title"], item["page"]) for item in beta_children])
        section = next(item for item in beta_children if item["title"] == "Beta section")
        self.assertEqual((section["item"].left, section["item"].top, section["item"].zoom),
                         (12.0, 700.0, 1.5))
        alpha_entry = _find_outline(roots, "Alpha Record")
        self.assertIsNotNone(alpha_entry)
        self.assertEqual([(item["title"], item["page"]) for item in alpha_entry["children"]],
                         [])
        toc_targets = _link_targets(reader, 1)
        self.assertTrue(toc_targets)
        self.assertTrue(all(item["action"] == "/GoTo" for item in toc_targets))
        self.assertEqual({item["target"] for item in toc_targets}, {2, 4, 6})
        source_link_targets = _link_targets(reader, 4)
        self.assertEqual(len(source_link_targets), 1)
        self.assertEqual(source_link_targets[0]["target"], 5)
        self.assertEqual(source_link_targets[0]["action"], "/GoTo")
        self.assertEqual(source_link_targets[0]["kind"], "/XYZ")
        self.assertEqual([str(value) for value in source_link_targets[0]["args"]],
                         ["17", "700", "1.5"])
        for source, content in original.items():
            self.assertEqual(source.read_bytes(), content)

    def test_single_document_input_and_save(self):
        source = self.root / "only.pdf"
        _make_pdf(source, ["Only page"])
        original = source.read_bytes()
        document, warnings, count = create_combined_pdf(
            [PackageRecord(source, "Only Record", ())], PackageOptions((), (), ()),
        )
        output = self.root / "combined.pdf"
        try:
            self.assertEqual((count, warnings, document.page_count), (1, [], 1))
            document.save(output, garbage=3, deflate=True)
        finally:
            document.close()
        self.assertTrue(output.is_file())
        self.assertEqual(source.read_bytes(), original)
        reader = PdfReader(str(output))
        entries = _outline_tree(reader)
        self.assertEqual([(entry["title"], entry["page"]) for entry in entries],
                         [("Only Record", 0)])
        self.assertIn("Only page", pdf_page_texts(output)[0])

    def test_missing_and_unsupported_sources_are_reported(self):
        valid = self.root / "valid.pdf"
        _make_pdf(valid, ["Valid page"])
        missing = self.root / "missing.pdf"
        unsupported = self.root / "picture.png"
        unsupported.write_bytes(b"not an image preview")
        document, warnings, count = create_combined_pdf(
            [PackageRecord(missing, "Missing Record", ()),
             PackageRecord(unsupported, "Unsupported Record", ()),
             PackageRecord(valid, "Valid Record", ())],
            PackageOptions((), (), ()),
        )
        try:
            self.assertEqual(count, 1)
            self.assertEqual(len(warnings), 2)
            joined = "\n".join(warnings)
            self.assertIn("Missing Record", joined)
            self.assertIn("Unsupported Record", joined)
            self.assertIn("unsupported record type", joined)
            self.assertEqual(document.page_count, 1)
            data = document.tobytes()
        finally:
            document.close()
        self.assertIn("Valid page", pdf_page_texts(data)[0])

        empty_document, warnings, count = create_combined_pdf(
            [PackageRecord(missing, "Missing One", ()),
             PackageRecord(self.root / "also-missing.pdf", "Missing Two", ())],
            PackageOptions((), (), ()),
        )
        try:
            self.assertEqual(count, 0)
            self.assertEqual(len(warnings), 2)
            text_document = empty_document.tobytes()
            self.assertGreaterEqual(empty_document.page_count, 1)
        finally:
            empty_document.close()
        text = " ".join(" ".join(pdf_page_texts(text_document)).split())
        self.assertIn("Records Not Included", text)
        self.assertIn("Missing One", text)
        self.assertIn("Missing Two", text)

    def test_malformed_pdf_is_skipped_with_warning(self):
        valid = self.root / "valid.pdf"
        bad = self.root / "broken.pdf"
        _make_pdf(valid, ["Still visible"])
        bad.write_bytes(b"%PDF-1.4\nthis is not a valid PDF\n")
        document, warnings, count = create_combined_pdf(
            [PackageRecord(bad, "Broken Record", ()),
             PackageRecord(valid, "Visible Record", ())],
            PackageOptions((), (), ()),
        )
        try:
            self.assertEqual(count, 1)
            self.assertEqual(len(warnings), 1)
            self.assertIn("Broken Record", warnings[0])
            self.assertIn("skipped", warnings[0])
            data = document.tobytes()
        finally:
            document.close()
        texts = " ".join(pdf_page_texts(data))
        self.assertIn("Still visible", texts)

    def test_encrypted_pdfs_are_skipped(self):
        for password in ("", "secret"):
            with self.subTest(password=password):
                source = self.root / "encrypted-{}.pdf".format(bool(password))
                writer = PdfWriter()
                reader = PdfReader(io.BytesIO(text_pdf("Protected content")))
                writer.add_page(reader.pages[0])
                writer.encrypt(password, algorithm="AES-256")
                with source.open("wb") as target:
                    writer.write(target)
                document, warnings, count = create_combined_pdf(
                    [PackageRecord(source, "Encrypted Record", ())],
                    PackageOptions((), (), ()),
                )
                try:
                    self.assertEqual(count, 0)
                    self.assertEqual(len(warnings), 1)
                    self.assertIn("Encrypted Record", warnings[0])
                    self.assertIn("encrypted PDFs are not included", warnings[0])
                    data = document.tobytes()
                    self.assertGreaterEqual(document.page_count, 1)
                finally:
                    document.close()
                self.assertNotIn("Protected content", " ".join(pdf_page_texts(data)))

    def test_redaction_skips_pdf_and_security_notes_are_reported(self):
        redacted = self.root / "redacted.pdf"
        valid = self.root / "valid.pdf"
        _make_pdf(redacted, ["Underlying redacted text"], redaction=True)
        _make_pdf(valid, ["Visible page"])
        document, warnings, count = create_combined_pdf(
            [PackageRecord(redacted, "Redacted Record", ()),
             PackageRecord(valid, "Valid Record", ())],
            PackageOptions((), (), ()),
        )
        try:
            self.assertEqual(count, 1)
            self.assertEqual(len(warnings), 1)
            self.assertIn("Redacted Record", warnings[0])
            self.assertIn("redaction", warnings[0])
            data = document.tobytes()
        finally:
            document.close()
        self.assertNotIn("Underlying redacted text", " ".join(pdf_page_texts(data)))
        self.assertIn("Visible page", " ".join(pdf_page_texts(data)))

        risky = self.root / "risky.pdf"
        _make_pdf(
            risky, ["Risky page one", "Risky page two"],
            local_link=True, nonlocal_link=True, text_annotation=True, form_field=True,
        )
        original = risky.read_bytes()
        document, warnings, count = create_combined_pdf(
            [PackageRecord(risky, "Risky Record", ())], PackageOptions((), (), ()),
        )
        try:
            self.assertEqual(count, 1)
            joined = "\n".join(warnings)
            self.assertIn("PDF annotations were omitted for security", joined)
            self.assertIn("Non-local or unsupported PDF links were omitted", joined)
            self.assertIn("PDF form fields were omitted", joined)
            data = document.tobytes()
            self.assertEqual(document.page_count, 2)
        finally:
            document.close()
        self.assertEqual(risky.read_bytes(), original)
        reader = PdfReader(io.BytesIO(data))
        self.assertNotIn("/AcroForm", reader.root_object)
        annotations = reader.pages[0].get("/Annots")
        self.assertIsNotNone(annotations)
        self.assertEqual(len(annotations), 1)
        annotation = annotations[0].get_object()
        self.assertEqual(str(annotation.get("/Subtype")), "/Link")
        self.assertNotIn("URI", annotation.get("/A").get_object())
        targets = _link_targets(reader, 0)
        self.assertEqual([item["target"] for item in targets], [1])

    def test_non_pdf_previews_are_included(self):
        xml = self.root / "define.xml"
        xml.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3" '
            'xmlns:d="http://www.cdisc.org/ns/def/v2.0" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<Study OID="study"><GlobalVariables><StudyName>Smoke</StudyName></GlobalVariables>'
            '<MetaDataVersion OID="mdv" d:DefineVersion="2.1.0">'
            '<ItemGroupDef OID="one" Name="DM" d:ArchiveLocationID="LF.DM">'
            '<Description><TranslatedText>Demographics</TranslatedText></Description>'
            '<ItemRef ItemOID="var.USUBJID"/><ItemRef ItemOID="var.SEX"/>'
            '<d:leaf ID="LF.DM" xlink:href="dm.xpt"/></ItemGroupDef>'
            '<ItemDef OID="var.SEX" Name="SEX"/><ItemDef OID="var.USUBJID" Name="USUBJID"/>'
            '</MetaDataVersion></Study></ODM>',
            encoding="utf-8",
        )
        text = self.root / "note.txt"
        text.write_text("Plain preview needle", encoding="utf-8")
        workbook_path = self.root / "smoke.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "SmokeSheet"
        sheet.append(["Item", "Value"])
        sheet.append(["Cell needle", 42])
        workbook.save(workbook_path)
        workbook.close()
        word = self.root / "smoke.docx"
        with zipfile.ZipFile(word, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>Word preview needle</w:t></w:r></w:p></w:body></w:document>',
            )
        raw = self.root / "plain.xml"
        raw.write_text("<broken>Raw XML preview needle</broken>", encoding="utf-8")
        sources = [xml, text, workbook_path, word, raw]
        original = {path: path.read_bytes() for path in sources}
        records = [
            PackageRecord(xml, "Define Record", ()),
            PackageRecord(text, "Text Record", ()),
            PackageRecord(workbook_path, "Workbook Record", ()),
            PackageRecord(word, "Word Record", ()),
            PackageRecord(raw, "Raw XML Record", ()),
        ]
        document, warnings, count = create_combined_pdf(records, PackageOptions((), (), ()))
        try:
            self.assertEqual(count, 5)
            self.assertEqual(warnings, [])
            data = document.tobytes()
            self.assertGreaterEqual(document.page_count, 5)
        finally:
            document.close()
        combined = " ".join(" ".join(pdf_page_texts(data)).split())
        for expected in (
            "Dataset Inventory", "Demographics", "Plain preview needle",
            "SmokeSheet", "Cell needle", "42", "Word preview needle",
            "Raw XML preview needle", "Converted from URV's preview",
        ):
            self.assertIn(expected, combined)
        for source, content in original.items():
            self.assertEqual(source.read_bytes(), content)

    def test_output_path_errors_are_reported(self):
        source = self.root / "source.pdf"
        _make_pdf(source, ["Output page"])
        document, warnings, count = create_combined_pdf(
            [PackageRecord(source, "Output Record", ())], PackageOptions((), (), ()),
        )
        self.assertEqual((count, warnings), (1, []))
        try:
            with self.assertRaises(OSError):
                document.save(self.root / "missing-folder" / "combined.pdf")
            with self.assertRaises(OSError):
                document.save(self.root)
        finally:
            document.close()
        request = {
            "records": [{"path": str(source), "title": "Output Record", "parents": []}],
            "options": {
                "product_ids": [], "product_names": [], "application_numbers": [],
                "include_cover": False, "include_toc": False,
            },
            "output": str(self.root / "missing-folder" / "combined.pdf"),
        }
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--combined-pdf-worker"],
            input=json.dumps(request), capture_output=True, text=True,
            env=environment, timeout=60,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        messages = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        self.assertTrue(any(message.get("type") == "error" for message in messages))

    def test_ui_viewer_loads_generated_pdf_and_bookmarks(self):
        from PySide6.QtPdf import QPdfBookmarkModel, QPdfDocument
        from PySide6.QtWidgets import QApplication
        from combined_pdf_ui import CombinedPdfViewer

        app = QApplication.instance() or QApplication([])
        source = self.root / "viewer.pdf"
        _make_pdf(source, ["Viewer page"])
        document, warnings, count = create_combined_pdf(
            [PackageRecord(source, "Viewer Record", ())], PackageOptions((), (), ()),
        )
        try:
            self.assertEqual((count, warnings), (1, []))
            data = document.tobytes()
        finally:
            document.close()
        viewer = CombinedPdfViewer(data)
        try:
            self.assertEqual(viewer.document.error(), QPdfDocument.Error.None_)
            self.assertEqual(viewer.document.pageCount(), 1)
            self.assertEqual(viewer.bookmarks.rowCount(), 1)
            index = viewer.bookmarks.index(0, 0)
            self.assertEqual(viewer.bookmarks.data(index, QPdfBookmarkModel.Role.Page), 0)
        finally:
            viewer.close()
            viewer.deleteLater()
            app.processEvents()

    def test_ui_import_and_worker_round_trip(self):
        from desktop_app import COMBINED_PDF_ACTION_LABEL
        import combined_pdf_ui

        self.assertEqual(COMBINED_PDF_ACTION_LABEL, "Create Combined PDF")
        self.assertTrue(callable(combined_pdf_ui.combined_pdf_worker))
        self.assertIsNotNone(combined_pdf_ui.CombinedPdfDialog)
        self.assertIsNotNone(combined_pdf_ui.CombinedPdfViewer)
        first = self.root / "first.pdf"
        second = self.root / "second.pdf"
        _make_pdf(first, ["Worker alpha one", "Worker alpha two"], local_link=True)
        _make_pdf(second, ["Worker beta one"])
        original = {first: first.read_bytes(), second: second.read_bytes()}
        output = self.root / "worker-output.pdf"
        request = {
            "records": [
                {"path": str(first), "title": "Alpha Record",
                 "parents": [["app", "Smoke Product"]]},
                {"path": str(second), "title": "Beta Record",
                 "parents": [["app", "Smoke Product"]]},
            ],
            "options": {
                "product_ids": ["P-001"], "product_names": ["Smoke Product"],
                "application_numbers": ["NDA 123456"],
                "include_cover": True, "include_toc": True,
            },
            "output": str(output),
        }
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--combined-pdf-worker"],
            input=json.dumps(request), capture_output=True, text=True,
            env=environment, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        messages = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        progress = [(item["done"], item["total"]) for item in messages
                    if item.get("type") == "progress"]
        self.assertEqual(progress, [(1, 2), (2, 2)])
        complete = [item for item in messages if item.get("type") == "complete"]
        self.assertEqual(len(complete), 1)
        self.assertEqual(complete[0]["count"], 2)
        self.assertEqual(complete[0]["warnings"], [])
        self.assertTrue(output.is_file())
        reader = PdfReader(str(output))
        self.assertEqual(len(reader.pages), 5)
        self.assertIsNotNone(_find_outline(_outline_tree(reader), "Alpha Record"))
        texts = [" ".join(text.split()) for text in pdf_page_texts(output)]
        self.assertIn("Worker alpha one", texts[2])
        self.assertIn("Worker alpha two", texts[3])
        self.assertIn("Worker beta one", texts[4])
        for source, content in original.items():
            self.assertEqual(source.read_bytes(), content)

        memory_request = dict(request, output="")
        memory = subprocess.run(
            [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--combined-pdf-worker"],
            input=json.dumps(memory_request).encode("utf-8"), capture_output=True,
            env=environment, timeout=60,
        )
        self.assertEqual(memory.returncode, 0, memory.stderr.decode("utf-8", errors="replace"))
        self.assertTrue(memory.stdout.startswith(b"%PDF-"))
        memory_messages = [json.loads(line) for line in
                           memory.stderr.decode("utf-8").splitlines() if line.startswith("{")]
        self.assertEqual(
            [item["type"] for item in memory_messages if item.get("type") == "complete"],
            ["complete"],
        )
        self.assertEqual(len(PdfReader(io.BytesIO(memory.stdout)).pages), 5)


if __name__ == "__main__":
    unittest.main()
