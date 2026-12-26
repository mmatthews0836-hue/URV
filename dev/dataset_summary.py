"""Source-derived dataset context, independent of the viewer and user notes."""

from dataclasses import dataclass
import logging
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from define_metadata import DefineDataset, DefineMetadata, read_define_metadata
from file_security import local_path, relative_reference
from xport_reader import XportFile

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RelatedDatasetDocument:
    title: str
    path: Path
    page: int | None = None


@dataclass(frozen=True)
class DatasetContext:
    metadata: DefineDataset | None = None
    define_path: Path | None = None
    documents: tuple[RelatedDatasetDocument, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def variable_labels(self) -> dict[str, str]:
        return {variable.name.casefold(): variable.label
                for variable in self.metadata.variable_details} if self.metadata else {}

    @property
    def dataset_type(self) -> str:
        families = set()
        for name in self.metadata.standards if self.metadata else ():
            match = re.fullmatch(r"(SDTM|SEND|ADAM)(?:-?IG(?:-[A-Z0-9]+)*)?",
                                 name.upper().replace(" ", ""))
            families.add(match.group(1) if match else "Unknown")
        return {"SDTM": "SDTM", "SEND": "SEND", "ADAM": "ADaM"}.get(
            next(iter(families)) if len(families) == 1 else "", "Unknown")

    @property
    def status(self) -> str:
        if self.metadata is not None:
            return "Linked to define.xml"
        return "Metadata unavailable (see details)" if self.warnings else "Metadata not found"


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("bytes", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return "{} {}".format(str(size) if unit == "bytes" else "{:.1f}".format(value), unit)
        value /= 1024
    raise AssertionError("Unreachable size unit.")


def read_dataset_contexts(source: XportFile, root: Path) -> tuple[DatasetContext, ...]:
    boundary = local_path(root)
    path = local_path(source.path)
    if not path.is_relative_to(boundary):
        raise ValueError("The dataset is outside its permitted content root.")
    folders = []
    current = path.parent
    while True:
        folders.append(current)
        if current == boundary:
            break
        current = current.parent
    definitions: list[tuple[Path, DefineMetadata]] = []
    warnings = []
    guides = []
    for folder in folders:
        candidate = folder / "define.xml"
        try:
            candidate = relative_reference(folder, "define.xml", boundary)
            if candidate.is_file():
                definitions.append((candidate, read_define_metadata(candidate)))
        except (OSError, ValueError, ET.ParseError) as error:
            logger.warning("Unable to read dataset metadata: %s", error)
            warnings.append("Unable to read define.xml: " + str(error))
        # Reviewer guides are discovered locally, never by recursive library scans.
        try:
            for index, entry in enumerate(folder.iterdir()):
                if index >= 10_000:
                    raise ValueError("Reviewer-guide discovery exceeds the folder entry limit.")
                if (re.fullmatch(r"(adrg|sdrg)(?:[-_ ].*)?", entry.stem, re.IGNORECASE)
                        and entry.suffix.casefold() in (".pdf", ".txt", ".docx", ".xml")):
                    resolved = relative_reference(folder, entry.name, boundary)
                    if resolved.is_file():
                        guides.append(RelatedDatasetDocument(entry.name, resolved))
        except (OSError, ValueError) as error:
            logger.warning("Unable to discover dataset reviewer guides: %s", error)
            warnings.append("Reviewer-guide discovery: " + str(error))
    contexts = []
    for dataset in source.datasets:
        exact = []
        named = []
        member_warnings = list(warnings)
        for define_path, metadata in definitions:
            for group in metadata.datasets:
                if group.name.casefold() != dataset.name.casefold():
                    continue
                if group.file_reference:
                    try:
                        referenced = relative_reference(define_path.parent, group.file_reference, boundary)
                    except (OSError, ValueError) as error:
                        logger.warning("Invalid dataset archive reference: %s", error)
                        member_warnings.append("Invalid dataset archive reference: " + str(error))
                        continue
                    if referenced == path:
                        exact.append((define_path, metadata, group))
                else:
                    named.append((define_path, metadata, group))
        matches = exact or named
        definition = matches[0] if len(matches) == 1 else None
        if len(matches) > 1:
            member_warnings.append("Multiple matching Define-XML datasets; metadata was not guessed.")
        elif not matches and definitions:
            member_warnings.append("Define-XML was found, but has no matching dataset metadata.")
        documents = list(guides)
        if definition is not None:
            define_path, metadata, group = definition
            documents.insert(0, RelatedDatasetDocument("define.xml", define_path))
            for document in (*group.documents, *metadata.documents):
                try:
                    target = relative_reference(define_path.parent, document.href, boundary)
                    if not target.is_file():
                        raise ValueError("Referenced document was not found: " + document.title)
                    page = None
                    if document.page:
                        first = document.page.split()[0].split("-")[0]
                        if not first.isdigit() or int(first) < 1 or target.suffix.casefold() != ".pdf":
                            raise ValueError("Invalid PDF page reference: " + document.page)
                        page = int(first) - 1
                    documents.append(RelatedDatasetDocument(document.title, target, page))
                except (OSError, ValueError) as error:
                    logger.warning("Unable to resolve related dataset document: %s", error)
                    member_warnings.append("Related document: " + str(error))
        unique = tuple({(document.path, document.page): document for document in documents}.values())
        contexts.append(DatasetContext(definition[2] if definition else None,
                                       definition[0] if definition else None,
                                       unique, tuple(member_warnings)))
    return tuple(contexts)
