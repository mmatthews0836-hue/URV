"""Region-agnostic adapters for regional eCTD XML tables of contents.

Each regional format supplies a registered adapter. Adapters are independent
of Qt widgets and may reuse URV's parser-independent Section/Leaf model.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from ectd_index import Leaf, Section, _parse_element, _parse_fda_metadata
from ectd_labels import format_section_label
from file_security import local_path
from regional_detection import (
    RecognitionStatus,
    RegionalAdapterRegistration,
    RegionalDetectionResult,
    RegionalFormatRegistry,
    US_FDA_FORMAT_ID,
    US_FDA_NAMESPACE,
    US_FDA_REGION,
    US_FDA_ROOT,
    default_regional_registry,
    detect_regional_xml,
)
from submission_model import DocumentNode, SectionNode


@dataclass(frozen=True)
class RegionalTocDocument:
    """Adapter result ready for the shared TocPreview renderer."""

    format_id: str
    region: str
    region_name: str
    version: Optional[str]
    nodes: Tuple[object, ...]
    metadata: Tuple[Tuple[str, str], ...] = ()
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RegionalXmlReference:
    """One recognized regional XML file linked to a submission sequence."""

    path: Path
    detection: RegionalDetectionResult
    adapter: "RegionalXmlAdapter"


class RegionalXmlAdapter:
    """Base interface for region-specific regional XML parsing rules."""

    adapter_id = ""
    format_id = ""
    region = ""
    region_name = ""
    root_local_name = ""
    namespace = ""
    wrapper_paths: Tuple[Tuple[str, ...], ...] = ()

    def is_wrapper_path(self, context: Tuple[str, ...]) -> bool:
        folded = tuple(part.casefold() for part in context)
        for path in self.wrapper_paths:
            candidate = tuple(part.casefold() for part in path)
            if len(folded) >= len(candidate) and folded[-len(candidate):] == candidate:
                return True
        return False

    def format_section_label(self, name: str, title: Optional[str] = None) -> str:
        return (title or "").strip() or name

    def metadata_summary(
        self, root: ET.Element, *, source_path: Path, boundary: Path,
    ) -> Tuple[Tuple[Tuple[str, str], ...], Tuple[str, ...]]:
        return (), ()

    def build_document(
        self,
        root: ET.Element,
        *,
        source_path: Path,
        boundary: Path,
        version: Optional[str] = None,
    ) -> RegionalTocDocument:
        nodes = parse_regional_toc_nodes(root, source_path=source_path, adapter=self)
        metadata, warnings = self.metadata_summary(
            root, source_path=source_path, boundary=boundary,
        )
        return RegionalTocDocument(
            format_id=self.format_id,
            region=self.region,
            region_name=self.region_name,
            version=version,
            nodes=tuple(nodes),
            metadata=tuple(metadata),
            warnings=tuple(warnings),
        )


def _set_source_paths(node: object, source_path: Path) -> None:
    node.source_path = source_path
    if isinstance(node, Section):
        for child in node.children:
            _set_source_paths(child, source_path)


def _flatten_wrappers(
    nodes: List[object], adapter: RegionalXmlAdapter, context: Tuple[str, ...] = (),
) -> List[object]:
    result: List[object] = []
    for node in nodes:
        if isinstance(node, Section):
            current_context = context + (node.name,)
            children = _flatten_wrappers(node.children, adapter, current_context)
            if adapter.is_wrapper_path(current_context):
                result.extend(children)
            else:
                node.children = children
                result.append(node)
        elif isinstance(node, Leaf):
            result.append(node)
    return result


def parse_regional_toc_nodes(
    root: ET.Element, *, source_path: Path, adapter: RegionalXmlAdapter,
) -> List[object]:
    """Parse a regional XML root into common Section/Leaf nodes."""
    section = _parse_element(root, prune_empty_sections=True)
    if section is None:
        return []
    _set_source_paths(section, source_path)
    return _flatten_wrappers([section], adapter)


class UsFdaRegionalAdapter(RegionalXmlAdapter):
    """Adapter for recognized US FDA regional XML.

    The parser reuses the existing ectd_index element tree and FDA metadata
    helper. Existing production regional expansion is not replaced.
    """

    adapter_id = "us-fda-regional-adapter"
    format_id = US_FDA_FORMAT_ID
    region = US_FDA_REGION
    region_name = "United States FDA"
    root_local_name = US_FDA_ROOT
    namespace = US_FDA_NAMESPACE
    wrapper_paths = (
        ("fda-regional", "admin"),
        ("fda-regional", "admin", "application-set"),
        ("fda-regional", "admin", "application-set", "application"),
        ("fda-regional", "admin", "application-set", "application", "submission-information"),
        ("fda-regional", "m1-regional"),
    )

    def format_section_label(self, name: str, title: Optional[str] = None) -> str:
        if (name or "").casefold() == US_FDA_ROOT:
            return "United States FDA"
        return format_section_label(name, title)

    def metadata_summary(
        self, root: ET.Element, *, source_path: Path, boundary: Path,
    ) -> Tuple[Tuple[Tuple[str, str], ...], Tuple[str, ...]]:
        try:
            metadata = _parse_fda_metadata(root, source_path, boundary)
        except (OSError, ValueError, RuntimeError, ET.ParseError,
                KeyError, TypeError, AttributeError):
            return (), ("Unable to read US regional metadata.",)
        rows: List[Tuple[str, str]] = []
        applicant = metadata.applicant_information
        if applicant is not None:
            if applicant.company_name:
                rows.append(("Applicant", applicant.company_name))
            if applicant.applicant_id:
                rows.append(("Applicant ID", applicant.applicant_id))
            if applicant.submission_description:
                rows.append(("Submission", applicant.submission_description))
        for record in metadata.applications:
            application = record.application_information
            submission = record.submission_information
            parts: List[str] = []
            if application is not None and application.application_number:
                value = application.application_number
                if application.application_type:
                    value = "{} {}".format(application.application_type.upper(), value)
                parts.append(value)
            if submission is not None:
                if submission.submission_id:
                    parts.append("Submission ID " + submission.submission_id)
                if submission.sequence_number:
                    parts.append("Sequence " + submission.sequence_number)
                if submission.submission_date:
                    parts.append("Date " + submission.submission_date)
            if parts:
                rows.append(("Application", "; ".join(parts)))
        return tuple(rows), ()


class RegionalAdapterRegistry:
    """Registry of regional adapters tied to a format detection registry."""

    def __init__(self, format_registry: Optional[RegionalFormatRegistry] = None) -> None:
        self.format_registry = (
            format_registry if format_registry is not None else default_regional_registry()
        )
        self._adapters: Dict[str, RegionalXmlAdapter] = {}

    def register(self, adapter: RegionalXmlAdapter, *, validated: bool = True) -> None:
        spec = self.format_registry.format_for_id(adapter.format_id)
        if spec is None:
            raise ValueError(
                "Adapter refers to an unregistered regional format: {}".format(adapter.format_id)
            )
        if (spec.region != adapter.region
                or spec.root_local_name != adapter.root_local_name
                or spec.namespace != adapter.namespace):
            raise ValueError(
                "Adapter does not match the registered regional format: {}".format(
                    adapter.format_id
                )
            )
        self._adapters[adapter.format_id] = adapter
        self.format_registry.register_adapter(RegionalAdapterRegistration(
            adapter_id=adapter.adapter_id,
            format_id=adapter.format_id,
            available=True,
            validated=validated,
        ))

    def adapter_for_format(self, format_id: str) -> Optional[RegionalXmlAdapter]:
        return self._adapters.get(format_id)

    def adapter_for_detection(
        self, detection: Optional[RegionalDetectionResult],
    ) -> Optional[RegionalXmlAdapter]:
        if detection is None or detection.status != RecognitionStatus.RECOGNIZED:
            return None
        if not detection.adapter_available:
            return None
        adapter = self._adapters.get(detection.format_id)
        if adapter is None:
            return None
        if detection.adapter_id is not None and detection.adapter_id != adapter.adapter_id:
            return None
        return adapter

    def detect(self, path) -> Tuple[RegionalDetectionResult, Optional[RegionalXmlAdapter]]:
        result = detect_regional_xml(path, registry=self.format_registry)
        return result, self.adapter_for_detection(result)


def _build_default_registry() -> RegionalAdapterRegistry:
    registry = RegionalAdapterRegistry(default_regional_registry())
    registry.register(UsFdaRegionalAdapter(), validated=True)
    return registry


_DEFAULT_REGISTRY = _build_default_registry()


def default_regional_adapter_registry() -> RegionalAdapterRegistry:
    return _DEFAULT_REGISTRY


def regional_toc_title(
    detection: Optional[RegionalDetectionResult], adapter: Optional[RegionalXmlAdapter],
) -> str:
    region = ""
    if detection is not None and detection.region:
        region = detection.region
    elif adapter is not None and adapter.region:
        region = adapter.region
    if region:
        return "Regional Table of Contents ({})".format(region)
    return "Regional Table of Contents"


def regional_filename_looks_regional(path) -> bool:
    name = Path(path).name.casefold()
    return name == "regional.xml" or name.endswith("-regional.xml")


def regional_reference_boundary(path) -> Path:
    """Return the explicit containment boundary for a regional XML file.

    The nearest ancestor that is a numeric eCTD sequence folder containing an
    index or submission-unit backbone is used. Otherwise the containing folder
    is the boundary. No cross-sequence references are permitted.
    """
    try:
        target = local_path(Path(path))
    except (OSError, ValueError):
        return Path(path).parent
    for ancestor in target.parents:
        try:
            if ancestor.name.isdecimal() and (
                (ancestor / "index.xml").is_file()
                or (ancestor / "submissionunit.xml").is_file()
            ):
                return ancestor
        except OSError:
            continue
    return target.parent


def find_sequence_regional_xmls(
    nodes: List[object], registry: Optional[RegionalAdapterRegistry] = None,
) -> Tuple[RegionalXmlReference, ...]:
    """Find recognized regional XML files referenced by loaded sequence nodes."""
    registry = registry or _DEFAULT_REGISTRY
    references: List[RegionalXmlReference] = []
    checked: set[str] = set()

    def consider(path) -> None:
        if path is None:
            return
        try:
            candidate = local_path(Path(path))
            if candidate.suffix.casefold() != ".xml" or not candidate.is_file():
                return
            key = str(candidate).casefold()
            if key in checked:
                return
            checked.add(key)
            detection = detect_regional_xml(candidate, registry=registry.format_registry)
            adapter = registry.adapter_for_detection(detection)
            if adapter is None:
                return
            references.append(RegionalXmlReference(candidate, detection, adapter))
        except (OSError, ValueError):
            return

    def visit(items: List[object]) -> None:
        for node in items:
            if isinstance(node, SectionNode):
                visit(node.children)
            elif isinstance(node, DocumentNode):
                consider(node.document_path)
                source = node.source_path
                if source is not None:
                    name = Path(source).name.casefold()
                    if name not in {"index.xml", "submissionunit.xml"}:
                        consider(source)

    visit(nodes)
    return tuple(references)
