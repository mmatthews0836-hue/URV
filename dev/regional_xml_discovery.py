"""Region-independent discovery of regional Module 1 XML candidates.

Discovery is conservative. It uses Module 1 index references and physical
Module 1 files as context, then requires generic structural evidence from the
RXML-6B interpreter. It never requires a region, adapter, filename, namespace,
root element or fixed regional folder name. It does not mark referenced
documents as indexed and does not modify source files.
"""

from dataclasses import dataclass
from enum import Enum
import os
from pathlib import Path
import re
from typing import Iterable, List, Optional, Sequence, Set, Tuple
import xml.etree.ElementTree as ET

from file_security import local_path
from input_limits import InputLimitError
from regional_adapters import regional_reference_boundary
from regional_xml_interpreter import (
    InterpretedDocument,
    NodeInterpretation,
    ReferenceKind,
    interpret_xml_file,
    walk_nodes,
)
from submission_model import DocumentNode, SectionNode


class CandidateConfidence(str, Enum):
    """Confidence of generic candidate selection, not regulatory validation."""

    HIGH = "high"
    MEDIUM = "medium"


@dataclass(frozen=True)
class GenericRegionalXmlCandidate:
    """One XML file selected for best-effort regional TOC presentation."""

    path: Path
    boundary: Path
    confidence: CandidateConfidence
    evidence: Tuple[str, ...]
    document_reference_count: int
    metadata_count: int
    container_count: int


_TECHNICAL_DIRECTORY_NAMES = frozenset({
    "util", "dtd", "schema", "schemas", "style", "styles", "xsl", "xslt",
})
_EXCLUDED_XML_FILENAMES = frozenset({
    "index.xml", "define.xml", "submissionunit.xml",
})
_NON_REGIONAL_XML_ROOTS = frozenset({
    "form", "xmlform", "xml-form", "formdata", "form-data",
    "html", "xhtml", "svg", "rss", "atom", "config", "configuration",
    "settings", "definitions", "schema", "stylesheet",
})
_MODULE_ONE_PATTERN = re.compile(r"^m1(?:-|$)", re.IGNORECASE)


def _is_technical_path(path: Path) -> bool:
    parts = {part.casefold() for part in path.parts}
    return bool(parts & _TECHNICAL_DIRECTORY_NAMES)


def _is_specialized_xml(path: Path) -> bool:
    """Keep existing specialized XML viewers out of generic discovery."""
    if path.suffix.casefold() != ".xml":
        return True
    if path.name.casefold() in _EXCLUDED_XML_FILENAMES:
        return True
    if _is_technical_path(path):
        return True
    try:
        from icsr_reader import is_icsr
        from spl_reader import is_spl
        from study_tagging import is_stf
    except ImportError:
        return False
    for detector in (is_stf, is_icsr, is_spl):
        try:
            if detector(path):
                return True
        except (OSError, ValueError, RuntimeError, ET.ParseError, InputLimitError):
            return True
    return False


def _is_in_module_one_path(path: Path) -> bool:
    return any(part.casefold() == "m1" for part in path.parent.parts)


def _is_explicit_v4_document(document: InterpretedDocument) -> bool:
    root = document.root
    if root is None:
        return False
    for raw_key, raw_value in root.attributes.items():
        if raw_key.rsplit("}", 1)[-1].casefold() == "dtd-version":
            if raw_value.strip() in {"4", "4.0"}:
                return True
    return root.element_name.casefold() == "submissionunit"


def _module_one_document_paths(nodes: Sequence[object]) -> Tuple[Path, ...]:
    paths: List[Path] = []

    def visit(items: Sequence[object], in_module_one: bool) -> None:
        for node in items:
            if isinstance(node, SectionNode):
                label = (node.label or "").strip()
                current = in_module_one or bool(_MODULE_ONE_PATTERN.match(label))
                visit(node.children, current)
            elif isinstance(node, DocumentNode) and in_module_one:
                if node.document_path is not None and not node.path_error:
                    paths.append(node.document_path)

    visit(nodes, False)
    return tuple(paths)


def _module_one_directories(sequence_root: Path) -> Tuple[Path, ...]:
    directories: List[Path] = []
    try:
        children = tuple(sequence_root.iterdir())
    except OSError:
        return ()
    for child in children:
        try:
            resolved = local_path(child)
        except (OSError, ValueError):
            continue
        if resolved.is_dir() and resolved.name.casefold() == "m1":
            if resolved.is_relative_to(sequence_root):
                directories.append(resolved)
    return tuple(sorted(directories, key=lambda path: str(path).casefold()))


def _physical_module_one_xml_paths(sequence_root: Path) -> Tuple[Path, ...]:
    paths: List[Path] = []
    for module_root in _module_one_directories(sequence_root):
        for directory, folder_names, file_names in os.walk(
            module_root, topdown=True, followlinks=False,
        ):
            folder_names[:] = sorted(
                (
                    name for name in folder_names
                    if name.casefold() not in _TECHNICAL_DIRECTORY_NAMES
                ),
                key=str.casefold,
            )
            current = Path(directory)
            for name in sorted(file_names, key=str.casefold):
                if not name.casefold().endswith(".xml"):
                    continue
                try:
                    resolved = local_path(current / name)
                except (OSError, ValueError):
                    continue
                if resolved.is_relative_to(sequence_root) and resolved.is_file():
                    paths.append(resolved)
    return tuple(paths)


def _assess_candidate(
    path: Path,
    *,
    boundary: Path,
    contextual_evidence: bool,
    extra_evidence: Sequence[str] = (),
) -> Optional[GenericRegionalXmlCandidate]:
    try:
        source_path = local_path(path)
        boundary_path = local_path(boundary)
    except (OSError, ValueError):
        return None
    if (
        not source_path.is_file()
        or source_path.suffix.casefold() != ".xml"
        or not source_path.is_relative_to(boundary_path)
    ):
        return None
    if ((boundary_path / "submissionunit.xml").is_file()
            and not (boundary_path / "index.xml").is_file()):
        return None
    if _is_specialized_xml(source_path):
        return None
    document = interpret_xml_file(source_path, boundary=boundary_path)
    if not document.ok or _is_explicit_v4_document(document):
        return None
    if document.root.element_name.casefold() in _NON_REGIONAL_XML_ROOTS:
        return None
    nodes = tuple(walk_nodes(document))
    references = [
        reference for reference in document.references
        if reference.is_clickable and reference.kind == ReferenceKind.LOCAL_DOCUMENT
    ]
    metadata_count = len(document.metadata)
    container_count = sum(
        1 for node in nodes if node.interpretation == NodeInterpretation.CONTAINER
    )
    if not references or container_count == 0 or len(nodes) < 2:
        return None
    structural_strong = (
        len(references) >= 2 or metadata_count >= 1 or container_count >= 2
    )
    if not contextual_evidence and not structural_strong:
        return None

    in_module_one = _is_in_module_one_path(source_path)
    evidence: List[str] = list(extra_evidence)
    if in_module_one:
        evidence.append("located under a Module 1 directory")
    if container_count >= 1 and len(nodes) >= 2:
        evidence.append("contains a navigable hierarchy")
    evidence.append("contains local document references")
    if metadata_count:
        evidence.append("contains metadata-like values")
    deduplicated = tuple(dict.fromkeys(evidence))
    index_referenced = any(
        "index.xml" in item for item in deduplicated
    )
    confidence = (
        CandidateConfidence.HIGH
        if index_referenced and in_module_one
        else CandidateConfidence.MEDIUM
    )
    return GenericRegionalXmlCandidate(
        path=source_path,
        boundary=boundary_path,
        confidence=confidence,
        evidence=deduplicated,
        document_reference_count=len(references),
        metadata_count=metadata_count,
        container_count=container_count,
    )


def generic_regional_xml_candidate(
    path: Path,
    *,
    boundary: Optional[Path] = None,
    context_reference: bool = False,
) -> Optional[GenericRegionalXmlCandidate]:
    """Return one candidate when a file has enough generic evidence.

    This function is intended for Viewer dispatch. It never infers a region
    from the path or filename. The boundary defaults to the sequence folder
    helper, preserving the existing sequence-root containment rule.
    """
    try:
        source_path = local_path(Path(path))
    except (OSError, ValueError):
        return None
    effective_boundary = (
        local_path(Path(boundary))
        if boundary is not None
        else regional_reference_boundary(source_path)
    )
    contextual = context_reference or _is_in_module_one_path(source_path)
    return _assess_candidate(
        source_path,
        boundary=effective_boundary,
        contextual_evidence=contextual,
    )


def find_generic_regional_xml_candidates(
    sequence_root: Path,
    sequence_nodes: Sequence[object],
    *,
    exclude_paths: Iterable[Path] = (),
) -> Tuple[GenericRegionalXmlCandidate, ...]:
    """Find generic regional XML candidates for one eCTD v3 sequence."""
    try:
        root = local_path(Path(sequence_root))
    except (OSError, ValueError):
        return ()
    if not root.is_dir():
        return ()
    if ((root / "submissionunit.xml").is_file()
            and not (root / "index.xml").is_file()):
        return ()
    excluded: Set[str] = set()
    for path in exclude_paths:
        try:
            excluded.add(str(local_path(Path(path))).casefold())
        except (OSError, ValueError):
            continue

    candidates: List[GenericRegionalXmlCandidate] = []
    seen: Set[str] = set()

    def consider(
        path: Path,
        *,
        contextual: bool,
        extra_evidence: Sequence[str],
    ) -> None:
        try:
            resolved = local_path(Path(path))
        except (OSError, ValueError):
            return
        if not resolved.is_relative_to(root):
            return
        key = str(resolved).casefold()
        if key in excluded or key in seen:
            return
        candidate = _assess_candidate(
            resolved,
            boundary=root,
            contextual_evidence=contextual,
            extra_evidence=extra_evidence,
        )
        if candidate is None:
            return
        seen.add(key)
        candidates.append(candidate)

    for document_path in _module_one_document_paths(sequence_nodes):
        consider(
            document_path,
            contextual=True,
            extra_evidence=("referenced from Module 1 in index.xml",),
        )
    for physical_path in _physical_module_one_xml_paths(root):
        consider(
            physical_path,
            contextual=True,
            extra_evidence=("located under a Module 1 directory",),
        )
    return tuple(candidates)

