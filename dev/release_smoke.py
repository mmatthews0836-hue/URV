"""Isolated synthetic release checks, runnable inside the packaged executable."""

from datetime import date
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import zipfile


CHECKS = (
    "application_launch", "pdf_viewing", "docx_viewing", "excel_viewing", "xml_viewing",
    "spl_viewing", "xpt_viewing", "search", "reports", "combined_pdf",
    "record_links", "refresh", "product_relevance", "leafy", "ectd_v4",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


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


def _worker(flag: str, request: dict) -> subprocess.CompletedProcess:
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.extend(["-B", str(Path(__file__).with_name("desktop_app.py"))])
    command.append(flag)
    try:
        result = subprocess.run(
            command, input=json.dumps(request).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("Unable to start or complete {}: {}".format(flag, error)) from error
    if result.returncode:
        raise RuntimeError("{} exited with code {}: {}".format(
            flag, result.returncode, result.stderr.decode("utf-8", errors="replace").strip()))
    return result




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
