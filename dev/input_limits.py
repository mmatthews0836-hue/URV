"""Bounded input helpers for untrusted regulatory documents."""

import io
import os
from pathlib import Path
import xml.etree.ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from file_security import local_path
from privacy_logging import profile_step


MAX_TEXT_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_XML_DEPTH = 128
MAX_XML_ELEMENTS = 500_000
MAX_PDF_PAGES = 10_000


class InputLimitError(ValueError):
    """An input exceeds a configured processing limit."""


def checked_file(path: Path, limit: int = MAX_FILE_BYTES) -> Path:
    target = local_path(path)
    if target.stat().st_size > limit:
        raise InputLimitError("File exceeds the safe processing size limit.")
    return target


def read_bytes(path: Path, limit: int = MAX_TEXT_BYTES) -> bytes:
    with checked_file(path, limit).open("rb") as source:
        with profile_step("scan bounded file reads"):
            size = min(os.fstat(source.fileno()).st_size + 1, limit + 1)
            chunks = []
            total = 0
            while True:
                data = source.read(size)
                total += len(data)
                if total > limit:
                    raise InputLimitError("File exceeds the safe processing size limit.")
                chunks.append(data)
                if len(data) < size:
                    return b"".join(chunks)
                # The file may have grown since the size check.
                size = min(64 * 1024, limit + 1 - total)


class _LimitedReader:
    def __init__(self, source):
        self.source = source
        self.total = 0

    def read(self, size=-1):
        data = self.source.read(min(size if size >= 0 else MAX_TEXT_BYTES + 1,
                                    MAX_TEXT_BYTES + 1 - self.total))
        self.total += len(data)
        if self.total > MAX_TEXT_BYTES:
            raise ET.ParseError("XML exceeds the safe processing size limit.")
        return data


def iterparse_xml(source, events=("end",)):
    owned = None
    try:
        if isinstance(source, (str, Path)):
            owned = checked_file(Path(source), MAX_TEXT_BYTES).open("rb")
            source = owned
        depth = count = 0
        for event, element in SafeET.iterparse(
            _LimitedReader(source), events=("start", "end"),
            forbid_entities=True, forbid_external=True,
        ):
            if event == "start":
                depth += 1
                count += 1
                if depth > MAX_XML_DEPTH or count > MAX_XML_ELEMENTS:
                    raise ET.ParseError("XML exceeds safe structure limits.")
            else:
                depth -= 1
            if event in events:
                yield event, element
    except DefusedXmlException as error:
        raise ET.ParseError("Unsafe XML entity or external reference rejected.") from error
    finally:
        if owned is not None:
            owned.close()


def parse_xml(source):
    root = None
    for event, element in iterparse_xml(source, events=("start", "end")):
        if root is None and event == "start":
            root = element
    if root is None:
        raise ET.ParseError("XML is empty.")
    return ET.ElementTree(root)


def fromstring_xml(data):
    if isinstance(data, str):
        if len(data.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ET.ParseError("XML exceeds the safe processing size limit.")
        return parse_xml(io.StringIO(data)).getroot()
    return parse_xml(io.BytesIO(data)).getroot()


