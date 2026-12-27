"""Isolated synthetic release checks, runnable inside the packaged executable."""

from contextlib import contextmanager
from datetime import date
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from xml.sax.saxutils import quoteattr


CHECKS = (
    "application_launch", "pdf_viewing", "docx_viewing", "excel_viewing", "xml_viewing",
    "spl_viewing", "xpt_viewing", "search", "reports", "combined_pdf",
    "record_links", "refresh", "product_relevance", "leafy", "ectd_v4",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


@contextmanager
def _patched(owner, name: str, value):
    original = getattr(owner, name)
    setattr(owner, name, value)
    try:
        yield
    finally:
        setattr(owner, name, original)


def _xpt_fixture() -> bytes:
    def header(kind: str, payload: bytes = b"0" * 30) -> bytes:
        return b"HEADER RECORD*******" + kind.encode().ljust(8) + b"HEADER RECORD!!!!!!!" + payload.ljust(32, b" ")

    def pad(data: bytes) -> bytes:
        return data + b" " * (-len(data) % 80)

    member = bytearray(b" " * 80)
    member[:8], member[8:16], member[16:24] = b"SAS     ", b"SMOKE   ", b"SASDATA "
    descriptor = bytearray(140)
    struct.pack_into(">4H", descriptor, 0, 2, 0, 80, 1)
    descriptor[8:16] = b"SUBJECT "
    descriptor[16:56] = b"Subject".ljust(40)
    return (
        header("LIBRARY") + b"SAS     SAS     SASLIB  " + b" " * 136
        + header("MEMBER", b"0" * 26 + b"0140") + header("DSCRPTR")
        + bytes(member) + b" " * 80
        + header("NAMESTR", b"0000000001" + b"0" * 20) + pad(bytes(descriptor))
        + header("OBS") + b"SMOKE SUBJECT".ljust(80)
    )


def _pdf_fixture(text: str) -> bytes:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = ("BT /F1 12 Tf 72 770 Td (" + escaped + ") Tj ET").encode("ascii")
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    )
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(output))
        output += ("%d 0 obj\n" % number).encode("ascii") + body + b"\nendobj\n"
    xref = len(output)
    output += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    output += b"0000000000 65535 f \n"
    for offset in offsets:
        output += ("%010d 00000 n \n" % offset).encode("ascii")
    output += (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref)
    ).encode("ascii")
    return bytes(output)


def _text_pdf(*pages: str, bookmarks: tuple[tuple[str, int], ...] = ()) -> bytes:
    """Build a small text PDF with pypdf for source-side smoke fixtures."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
    })
    font_reference = writer._add_object(font)
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        fonts = DictionaryObject()
        fonts[NameObject("/F1")] = font_reference
        resources = DictionaryObject()
        resources[NameObject("/Font")] = fonts
        page[NameObject("/Resources")] = resources
        stream = DecodedStreamObject()
        lines = text.splitlines() or [""]
        operators = ["BT", "/F1 12 Tf", "72 720 Td"]
        for index, line in enumerate(lines):
            if index:
                operators.append("0 -16 Td")
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            operators.append("({}) Tj".format(escaped))
        operators.append("ET")
        stream.set_data("\n".join(operators).encode("latin-1", errors="replace"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    for title, page_index in bookmarks:
        writer.add_outline_item(title=title, page_number=page_index)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _json_lines(data: bytes | str) -> list[dict]:
    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="replace")
    messages = []
    for line in data.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            messages.append(value)
    return messages


def _outline_entries(reader) -> list[tuple[str, int | None]]:
    entries: list[tuple[str, int | None]] = []

    def visit(items):
        for item in items:
            if isinstance(item, list):
                visit(item)
                continue
            try:
                page = reader.get_destination_page_number(item)
            except (KeyError, TypeError, ValueError):
                page = None
            entries.append((str(getattr(item, "title", "")), page))

    visit(reader.outline)
    return entries


def _docx_fixture() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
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
            '<w:body><w:p><w:r><w:t>URV smoke Word</w:t></w:r></w:p>'
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/>'
            '</w:sectPr></w:body></w:document>',
        )
    return output.getvalue()


def _spl_fixture() -> str:
    return """<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="urn:hl7-org:v3">
  <code code="34391-3" displayName="Human Prescription Drug Label"/>
  <title>URV Smoke Label</title><effectiveTime value="20260102"/>
  <setId root="smoke-set"/><versionNumber value="1"/>
  <author><assignedEntity><representedOrganization><name>Smoke Labeler</name></representedOrganization></assignedEntity></author>
  <component><structuredBody>
    <component><section><title>Smoke Labeling Section</title>
      <subject><manufacturedProduct><manufacturedProduct>
        <code code="12345-001" codeSystem="2.16.840.1.113883.6.69"/>
        <name>Smoke Brand</name>
        <asEntityWithGeneric><genericMedicine><name>Smoke ingredient</name></genericMedicine></asEntityWithGeneric>
      </manufacturedProduct></manufacturedProduct></subject>
      <text><paragraph>URV smoke SPL content</paragraph></text>
    </section></component>
  </structuredBody></component>
</document>
"""


def _write_v4_sequence(
    root: Path, number: str, context_id: str, document_id: str, title: str,
    reference: str | None = None,
) -> None:
    ich = "2.16.840.1.113883.3.989.2.2.1.1.6"
    derived = (
        '<derivedFrom><documentReference><id root={} extension=""/></documentReference></derivedFrom>'.format(
            quoteattr(document_id)
        )
        if reference is not None else ""
    )
    context = (
        '<component><priorityNumber value="1000"/><contextOfUse>'
        '<id root={}/><code code="ich_2.5" codeSystem="{}"/><statusCode code="active"/>{}</contextOfUse>'
        '</component>'.format(quoteattr(context_id), ich, derived)
    )
    definition = ""
    if reference is not None:
        definition = (
            '<component><document><id root={}/><title value={}/>'
            '<text><reference value={}/></text></document></component>'.format(
                quoteattr(document_id), quoteattr(title), quoteattr(reference)
            )
        )
    xml = (
        '<PORP_IN000001UV xmlns="urn:hl7-org:v3" ITSVersion="XML_1.0">'
        '<controlActProcess><subject><submissionUnit><id root="unit"/>'
        '<title value="URV smoke sequence"/>' + context +
        '<componentOf1><sequenceNumber value=' + quoteattr(number) + '/>'
        '<submission><id><item root="activity"/></id><code code="type"/>'
        '<componentOf><application><id><item root="authority" extension="246810"/></id>'
        '<code code="us_application_type_4"/>'
        '<holder><applicant><sponsorOrganization><name><part value="Smoke Sponsor"/>'
        '</name></sponsorOrganization></applicant></holder>' + definition +
        '</application></componentOf></submission></componentOf1>'
        '</submissionUnit></subject></controlActProcess></PORP_IN000001UV>'
    )
    folder = root / number
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "submissionunit.xml").write_text(xml, encoding="utf-8")


def _worker_command(flag: str) -> list[str]:
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.extend(["-B", str(Path(__file__).with_name("desktop_app.py"))])
    command.append(flag)
    return command


def _worker(flag: str, request: dict) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            _worker_command(flag), input=json.dumps(request).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("Unable to start or complete {}: {}".format(flag, error)) from error
    if result.returncode:
        raise RuntimeError("{} exited with code {}: {}".format(
            flag, result.returncode, result.stderr.decode("utf-8", errors="replace").strip()))
    return result


def _wait_for(predicate, timeout: float = 30.0) -> None:
    from PySide6.QtWidgets import QApplication
    application = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if application is not None:
            application.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    raise RuntimeError("Timed out waiting for the synthetic viewer task.")


def _process_deferred_deletes() -> None:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    application = QApplication.instance()
    if application is not None:
        application.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        application.processEvents()


def _close_pane(pane) -> None:
    from PySide6.QtCore import QThreadPool
    try:
        pane.set_document(None)
        QThreadPool.globalInstance().waitForDone(15000)
        _process_deferred_deletes()
        pane.close()
        pane.deleteLater()
        _process_deferred_deletes()
    except Exception:
        pass


def run_smoke() -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from openpyxl import Workbook, load_workbook
    from PySide6.QtCore import QSettings, QThreadPool
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

    import user_data_manager

    with tempfile.TemporaryDirectory(prefix="urv-release-smoke-") as name:
        root = Path(name)
        original_user_data_path = user_data_manager._default_user_data_path
        user_data_manager._default_user_data_path = lambda: root / "user-data"
        application = QApplication.instance() or QApplication([])
        try:
            settings = QSettings(str(root / "settings.ini"), QSettings.Format.IniFormat)
            settings.setFallbacksEnabled(False)
            settings.setValue("license/tier", "professional")

            pdf_path = root / "smoke.pdf"
            pdf_path.write_bytes(_pdf_fixture("URV smoke searchable token"))
            docx_path = root / "smoke.docx"
            docx_path.write_bytes(_docx_fixture())
            xlsx_path = root / "smoke.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Smoke"
            sheet["A1"] = "Excel token"
            sheet["B2"] = 42
            workbook.save(xlsx_path)
            workbook.close()
            xml_path = root / "smoke.xml"
            xml_path.write_text("<root><item>URV smoke XML token</item></root>", encoding="utf-8")
            spl_path = root / "label.xml"
            spl_path.write_text(_spl_fixture(), encoding="utf-8")
            xpt_path = root / "smoke.xpt"
            xpt_path.write_bytes(_xpt_fixture())

            link_source = root / "link-source"
            link_source.mkdir()
            first = link_source / "request.xml"
            second = link_source / "response.pdf"
            first.write_bytes(b"URV smoke link source")
            second.write_bytes(b"URV smoke link target")
            link_originals = {first: first.read_bytes(), second: second.read_bytes()}
            link_project = root / "link-project"
            link_project.mkdir()

            refresh_root = root / "refresh" / "ind246810"
            refresh_root.mkdir(parents=True)
            _write_v4_sequence(refresh_root, "1", "c1", "doc-a", "Initial", "m2/a.txt")
            (refresh_root / "1" / "m2").mkdir(parents=True)
            (refresh_root / "1" / "m2" / "a.txt").write_text("first", encoding="utf-8")

            v4_root = root / "ectd-v4" / "ind246810"
            v4_root.mkdir(parents=True)
            _write_v4_sequence(v4_root, "1", "c1", "doc-a", "Initial", "m2/a.txt")
            (v4_root / "1" / "m2").mkdir(parents=True)
            (v4_root / "1" / "m2" / "a.txt").write_text("v4 text", encoding="utf-8")

            def unexpected_dialog(*_args, **_kwargs):
                raise RuntimeError("Unexpected dialog during release smoke check")

            def dialog_method(name):
                return staticmethod(unexpected_dialog)

            def viewer_pane():
                from desktop_app import DocumentViewerPane
                return DocumentViewerPane(settings=settings)

            def check_application_launch():
                from desktop_app import ApplicationLibraryPanel, EctdWindow, _validate_runtime_resources
                _validate_runtime_resources()
                with _patched(ApplicationLibraryPanel, "scan", lambda self, *a, **k: None), \
                     _patched(EctdWindow, "_schedule_document_index", lambda self, *a, **k: None):
                    window = EctdWindow(settings=settings)
                try:
                    labels = [action.text() for action in window.menuBar().actions()]
                    _require("&Reports" in labels and "&Tools" in labels,
                             "Main window menus were not constructed.")
                    _require(window.document_tabs.count() >= 1, "Viewer workspace was not constructed.")
                finally:
                    window.close()
                    window.deleteLater()
                    _process_deferred_deletes()
                return "Main window and isolated settings constructed."

            def check_pdf_viewing():
                from PySide6.QtPdf import QPdfDocument
                pane = viewer_pane()
                try:
                    pane.set_document(pdf_path)
                    _wait_for(lambda: pane.pdf_document.status() == QPdfDocument.Status.Ready)
                    _require(pane.viewer_stack.currentWidget() is pane.pdf_view,
                             "PDF did not open in the PDF viewer.")
                    _require(pane.pdf_document.pageCount() == 1, "Unexpected synthetic PDF page count.")
                    text = pane.pdf_document.getAllText(0).text()
                    _require("searchable" in text.casefold(), "Synthetic PDF text was not readable.")
                finally:
                    _close_pane(pane)

            def check_docx_viewing():
                from docx_renderer import render_docx
                try:
                    render_docx(docx_path.read_bytes())
                except (ValueError, RuntimeError) as error:
                    if getattr(sys, "frozen", False):
                        raise RuntimeError(
                            "DOCX-to-PDF rendering failed in the packaged application: {}".format(error)
                        ) from error
                    from non_ectd_content import extract_non_pdf_text
                    text = extract_non_pdf_text(docx_path)
                    _require("URV smoke Word" in text,
                             "DOCX text preview did not contain the expected text.")
                    return ("DOCX-to-PDF renderer unavailable in this source environment; "
                            "verified text preview: {}".format(error))
                pane = viewer_pane()
                try:
                    pane.set_document(docx_path)
                    _wait_for(lambda: pane._active_docx_task is None and pane._active_source_task is None)
                    _require(pane.viewer_stack.currentWidget() is pane.pdf_view,
                             "DOCX did not render through the PDF viewer.")
                    _require(pane.pdf_document.pageCount() >= 1, "Rendered DOCX PDF has no pages.")
                    _require("may differ" in pane.docx_notice.text(),
                             "DOCX converted-preview notice was not shown.")
                    text = pane.pdf_document.getAllText(0).text()
                    _require("URV smoke Word" in text, "Rendered DOCX text was not readable.")
                finally:
                    _close_pane(pane)

            def check_excel_viewing():
                pane = viewer_pane()
                try:
                    pane.set_document(xlsx_path)
                    _wait_for(lambda: pane.excel_preview._active_task is None
                              and pane.excel_preview.table.model() is not None)
                    _require(pane.viewer_stack.currentWidget() is pane.excel_preview,
                             "XLSX did not open in the Excel viewer.")
                    model = pane.excel_preview.table.model()
                    _require(model.data(model.index(0, 0)) == "Excel token",
                             "Synthetic XLSX cell was not displayed.")
                finally:
                    _close_pane(pane)

            def check_xml_viewing():
                pane = viewer_pane()
                try:
                    pane.set_document(xml_path)
                    _require(pane.viewer_stack.currentWidget() is pane.text_preview,
                             "XML did not open in the text viewer.")
                    _require("URV smoke XML token" in pane.text_preview.toPlainText(),
                             "Synthetic XML text was not displayed.")
                finally:
                    _close_pane(pane)

            def check_spl_viewing():
                pane = viewer_pane()
                try:
                    pane.set_document(spl_path)
                    _wait_for(lambda: pane.spl_preview._active_task is None
                              and pane.spl_preview.document is not None)
                    _require(pane.viewer_stack.currentWidget() is pane.spl_preview,
                             "SPL did not open in the SPL viewer.")
                    fields = dict(pane.spl_preview.document.fields)
                    _require(fields.get("Product Name") == "Smoke Brand",
                             "SPL product name was not parsed.")
                    _require("URV smoke SPL content" in pane.spl_preview.report.toPlainText(),
                             "SPL section content was not displayed.")
                finally:
                    _close_pane(pane)

            def check_xpt_viewing():
                pane = viewer_pane()
                try:
                    pane.set_document(xpt_path)
                    _wait_for(lambda: pane.dataset_preview._active_task is None
                              and pane.dataset_preview.source is not None)
                    _require(pane.viewer_stack.currentWidget() is pane.dataset_preview,
                             "XPT did not open in the dataset viewer.")
                    dataset = pane.dataset_preview.source.datasets[0]
                    _require((dataset.name, dataset.record_count) == ("SMOKE", 1),
                             "Synthetic XPT dataset was not parsed.")
                    _require(pane.dataset_preview.table_model is not None,
                             "XPT dataset table was not constructed.")
                finally:
                    _close_pane(pane)

            def check_search():
                request = {
                    "generation": 1, "mode": "Current Application", "query": "searchable",
                    "candidates": [{
                        "application_title": "Smoke Application",
                        "application_path": str(v4_root),
                        "sequence_number": "1", "sequence_title": "Sequence 1",
                        "document_title": "smoke.pdf", "document_path": str(pdf_path),
                        "record_type": "eCTD", "location_label": "m1/smoke.pdf",
                        "metadata_text": "", "metadata_only": False,
                    }],
                    "correspondence": [], "sequence_roots": [], "study_applications": [],
                }
                result = _worker("--search-worker", request)
                messages = [json.loads(line) for line in result.stdout.decode("utf-8").splitlines() if line.strip()]
                completed = [message for message in messages if message.get("type") == "completed"]
                _require(len(completed) == 1, "Search worker did not report completion.")
                _require(not completed[0].get("errors"), "Search worker reported errors.")
                hits = [hit for message in messages if message.get("type") == "hits"
                        for hit in message.get("hits", [])]
                _require(len(hits) >= 1 and any(
                    "searchable" in json.dumps(hit).casefold() for hit in hits
                ), "Search worker did not find the synthetic PDF text.")
                return "PDFium search worker returned the synthetic PDF hit."

            def check_reports():
                from report_export import export_report
                from reports import Report, ReportRow
                report = Report(
                    "URV Smoke Report", ("Smoke Application",), date(2026, 1, 2),
                    ("Date", "Value"),
                    (ReportRow("Smoke Application", ("2026 JAN 02", "Report token")),),
                )
                output = root / "report.xlsx"
                export_report(report, output, "xlsx")
                book = load_workbook(output, read_only=True, data_only=True)
                try:
                    values = [str(value) for worksheet in book.worksheets
                              for row in worksheet.iter_rows(values_only=True)
                              for value in row if value is not None]
                finally:
                    book.close()
                _require(any("Report token" in value for value in values),
                         "Report token was not present in the exported XLSX workbook.")
                return "XLSX report export completed and reopened."

            def check_combined_pdf():
                from combined_pdf import PackageOptions, PackageRecord

                source_a = root / "alpha.pdf"
                source_b = root / "beta.pdf"
                source_a.write_bytes(_text_pdf(
                    "URV smoke combined alpha page one",
                    "URV smoke combined alpha page two",
                    bookmarks=(("Alpha bookmark", 1),),
                ))
                source_b.write_bytes(_text_pdf("URV smoke combined beta page one"))
                before = {source_a: source_a.read_bytes(), source_b: source_b.read_bytes()}
                output = root / "combined-review-package.pdf"
                records = [
                    PackageRecord(source_a, "Alpha Record", (("application", "Smoke Product"),)),
                    PackageRecord(source_b, "Beta Record", (("application", "Smoke Product"),)),
                ]
                options = PackageOptions(
                    ("P-001",), ("Smoke Product",), ("NDA 123456",),
                    include_cover=True, include_toc=True,
                )
                request = {
                    "records": [
                        {"path": str(record.path), "title": record.title, "parents": record.parents}
                        for record in records
                    ],
                    "options": {
                        "product_ids": list(options.product_ids),
                        "product_names": list(options.product_names),
                        "application_numbers": list(options.application_numbers),
                        "include_cover": options.include_cover,
                        "include_toc": options.include_toc,
                    },
                    "output": str(output),
                }
                try:
                    result = _worker("--combined-pdf-worker", request)
                except RuntimeError as error:
                    raise RuntimeError("Combined PDF worker failed: {}".format(error)) from error
                messages = _json_lines(result.stderr)
                complete = [message for message in messages if message.get("type") == "complete"]
                _require(bool(complete), "Combined PDF worker did not report completion: {}".format(
                    result.stderr.decode("utf-8", errors="replace").strip()))
                _require(complete[-1].get("count") == 2,
                         "Combined PDF worker reported {} included records instead of 2.".format(complete[-1].get("count")))
                _require(output.is_file() and output.stat().st_size > 0,
                         "Combined PDF worker did not create a non-empty output file.")
                for source, content in before.items():
                    _require(source.read_bytes() == content, "Combined PDF generation modified a source file: {}".format(source.name))

                from pypdf import PdfReader
                reader = PdfReader(str(output))
                pypdf_pages = len(reader.pages)
                _require(pypdf_pages >= 5, "Combined PDF has an unexpected page count: {}.".format(pypdf_pages))

                import pypdfium2 as pdfium
                document = pdfium.PdfDocument(str(output))
                try:
                    page_count = len(document)
                    texts = []
                    for index in range(page_count):
                        page = document[index]
                        try:
                            text_page = page.get_textpage()
                            try:
                                texts.append(" ".join(text_page.get_text_range().split()))
                            finally:
                                text_page.close()
                        finally:
                            page.close()
                finally:
                    document.close()
                _require(page_count == pypdf_pages,
                         "Combined PDF page count differs between pypdf ({}) and PDFium ({}).".format(pypdf_pages, page_count))

                def page_for(marker: str) -> int | None:
                    for index, text in enumerate(texts):
                        if marker.casefold() in text.casefold():
                            return index
                    return None

                alpha_one = page_for("URV smoke combined alpha page one")
                alpha_two = page_for("URV smoke combined alpha page two")
                beta_one = page_for("URV smoke combined beta page one")
                _require(alpha_one is not None and alpha_two is not None and beta_one is not None,
                         "Combined PDF is missing one or more source pages.")
                _require(alpha_one < alpha_two < beta_one,
                         "Combined PDF pages are not in the selected document order: {}, {}, {}.".format(
                             alpha_one, alpha_two, beta_one))
                _require(alpha_two == alpha_one + 1 and beta_one == alpha_two + 1,
                         "Combined PDF has unexpected gaps between source pages: {}, {}, {}.".format(
                             alpha_one, alpha_two, beta_one))
                _require(alpha_one >= 2, "Combined PDF is missing the cover page and table of contents.")
                _require(page_count - beta_one == 1,
                         "Combined PDF page count does not match the combined source pages.")
                front = " ".join(texts[:alpha_one])
                _require("Smoke Product" in front or "NDA 123456" in front or "P-001" in front,
                         "Combined PDF cover page is missing product information.")
                _require("contents" in front.casefold(), "Combined PDF is missing a table of contents page.")

                entries = _outline_entries(reader)
                destinations = {}
                for title, page in entries:
                    destinations.setdefault(title, page)
                _require("Alpha Record" in destinations and "Beta Record" in destinations,
                         "Combined PDF bookmarks are missing record entries: {}".format(sorted(destinations)))
                _require(destinations["Alpha Record"] == alpha_one,
                         "Alpha Record bookmark points to page {}, expected {}.".format(
                             destinations["Alpha Record"], alpha_one))
                _require(destinations["Beta Record"] == beta_one,
                         "Beta Record bookmark points to page {}, expected {}.".format(
                             destinations["Beta Record"], beta_one))
                bookmark = next((page for title, page in entries if title == "Alpha bookmark"), None)
                _require(bookmark == alpha_two,
                         "Copied source PDF bookmark points to page {}, expected {}.".format(bookmark, alpha_two))
                return "Combined PDF worker created {} pages with record and source bookmarks.".format(page_count)

            def check_record_links():
                from record_links import LinkManager, RecordAnchor, RecordLocation, RecordReference
                manager = LinkManager(link_project, lambda: [link_source])
                source_anchor = RecordAnchor(
                    RecordReference.for_path(link_source, first, first.name), RecordLocation(),
                )
                target_anchor = RecordAnchor(
                    RecordReference.for_path(link_source, second, second.name), RecordLocation(),
                )
                created = manager.create(source_anchor, target_anchor, "References", "URV smoke link")
                reopened = LinkManager(link_project, lambda: [link_source])
                links = reopened.links()
                _require(len(links) == 1 and links[0].id == created.id,
                         "SQLite record link did not persist after reopening.")
                _require({path: path.read_bytes() for path in link_originals} == link_originals,
                         "Record link creation modified a source file.")
                return "SQLite link project persisted one link without source writes."

            def check_refresh():
                from submission_model import load_submission, refresh_submission
                model = load_submission(refresh_root)
                _write_v4_sequence(refresh_root, "2", "c2", "doc-b", "Update", "m2/b.txt")
                (refresh_root / "2" / "m2").mkdir(parents=True)
                (refresh_root / "2" / "m2" / "b.txt").write_text("second", encoding="utf-8")
                refreshed = refresh_submission(model)
                _require([sequence.number for sequence in refreshed.sequences] == ["1", "2"],
                         "Refreshed model did not include the new sequence.")
                return "Synthetic eCTD model refresh loaded sequence 2."

            def check_product_relevance():
                request = {"records": [], "names": ["Product"], "numbers": []}
                result = _worker("--product-relevance-worker", request)
                _require(json.loads(result.stdout.decode("utf-8")) == {"type": "complete"},
                         "Product Relevance worker did not complete.")
                return "Product Relevance worker completed."

            def check_leafy():
                from leafy_assistant import LeafyAssistant, LeafyContext, suggestions_for
                leafy_settings = QSettings(str(root / "leafy.ini"), QSettings.Format.IniFormat)
                parent = QWidget()
                parent.resize(800, 600)
                parent.show()
                assistant = LeafyAssistant(parent, leafy_settings)
                try:
                    assistant.load_settings()
                    _require(not assistant.active, "Leafy activated without being enabled.")
                    assistant.set_enabled(True)
                    application.processEvents()
                    _require(assistant.active, "Leafy did not activate when enabled.")
                    observations = suggestions_for(LeafyContext(kind="application", sequence_numbers=("0000",)))
                    _require(len(observations) >= 1, "Leafy produced no observations.")
                finally:
                    assistant.shutdown()
                    parent.close()
                    parent.deleteLater()
                    application.processEvents()
                return "Leafy enabled with isolated settings and produced observations."

            def check_ectd_v4():
                from ectd_v4 import _context_labels
                from submission_model import load_submission
                labels = _context_labels()
                _require(bool(labels), "eCTD v4 context labels were not loaded.")
                model = load_submission(v4_root)
                _require([sequence.format_version for sequence in model.sequences] == ["4.0"],
                         "Synthetic eCTD v4 sequence did not load as format 4.0.")
                metadata = model.sequences[0].metadata
                _require(metadata is not None and metadata.sponsor == "Smoke Sponsor",
                         "Synthetic eCTD v4 metadata was not parsed.")
                return "eCTD v4 context labels and synthetic sequence loaded."

            runners = {
                "application_launch": check_application_launch,
                "pdf_viewing": check_pdf_viewing,
                "docx_viewing": check_docx_viewing,
                "excel_viewing": check_excel_viewing,
                "xml_viewing": check_xml_viewing,
                "spl_viewing": check_spl_viewing,
                "xpt_viewing": check_xpt_viewing,
                "search": check_search,
                "reports": check_reports,
                "combined_pdf": check_combined_pdf,
                "record_links": check_record_links,
                "refresh": check_refresh,
                "product_relevance": check_product_relevance,
                "leafy": check_leafy,
                "ectd_v4": check_ectd_v4,
            }
            checks = {}
            with _patched(QMessageBox, "information", dialog_method("information")), \
                 _patched(QMessageBox, "warning", dialog_method("warning")), \
                 _patched(QMessageBox, "critical", dialog_method("critical")), \
                 _patched(QMessageBox, "question", dialog_method("question")):
                for name in CHECKS:
                    started = time.perf_counter()
                    try:
                        detail = runners[name]()
                        entry = {"status": "pass"}
                        if isinstance(detail, str) and detail:
                            entry["detail"] = detail
                    except Exception as error:
                        entry = {
                            "status": "fail",
                            "error": "{}: {}".format(type(error).__name__, error),
                        }
                    entry["duration_seconds"] = round(time.perf_counter() - started, 3)
                    checks[name] = entry
            QThreadPool.globalInstance().waitForDone(15000)
            _process_deferred_deletes()
            return {"checks": checks, "passed": all(entry["status"] == "pass" for entry in checks.values())}
        finally:
            user_data_manager._default_user_data_path = original_user_data_path


def main(output: str) -> int:
    path = Path(output)
    if not path.is_absolute():
        raise ValueError("The smoke-test report path must be absolute.")
    if path.exists():
        raise FileExistsError("The smoke-test report already exists: {}".format(path))
    try:
        result = run_smoke()
    except Exception as error:
        result = {"checks": {}, "passed": False, "error": "{}: {}".format(type(error).__name__, error)}
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    return 0 if result["passed"] else 1
