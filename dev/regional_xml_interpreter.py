"""Generic, structure-driven interpretation of regional XML documents.

The interpreter is Qt-independent and does not require a known region,
filename, namespace, DTD, schema or adapter. It preserves the parsed XML
hierarchy and adds neutral, best-effort classification, labels, references
and metadata. It reuses URV's bounded, entity-disabled XML parser and never
modifies source files or opens referenced documents.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
from typing import Dict, Iterator, List, Optional, Sequence, Tuple, Union
import xml.etree.ElementTree as ET
from urllib.parse import unquote

from ectd_index import Leaf, Section
from file_security import local_path, relative_reference
from input_limits import (
    InputLimitError,
    MAX_XML_DEPTH,
    MAX_XML_ELEMENTS,
    parse_xml,
)


class NodeInterpretation(str, Enum):
    """Best-effort structural role of one interpreted XML element."""

    CONTAINER = "container"
    DOCUMENT_REFERENCE = "document_reference"
    METADATA_VALUE = "metadata_value"
    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    UNKNOWN = "unknown"


class ReferenceKind(str, Enum):
    """Classification of an attribute value that may look like a reference."""

    LOCAL_DOCUMENT = "local_document"
    EXTERNAL_URL = "external_url"
    SCHEMA_REFERENCE = "schema_reference"
    STYLESHEET_REFERENCE = "stylesheet_reference"
    INTERNAL_IDENTIFIER = "internal_identifier"
    AMBIGUOUS = "ambiguous"


class Confidence(str, Enum):
    """Confidence attached to an interpretation or reference classification."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class InterpretedReference:
    """One original attribute value classified as a reference candidate."""

    attribute_name: str
    attribute_local_name: str
    value: str
    kind: ReferenceKind
    confidence: Confidence
    is_clickable: bool = False
    resolved_target: Optional[Path] = None
    reasons: Tuple[str, ...] = ()
    source_element: str = ""
    element_path: str = ""
    source_path: Optional[Path] = None


@dataclass(frozen=True)
class InterpretedNode:
    """Neutral representation of one XML element and its subtree."""

    element_name: str
    tag: str
    namespace: str
    attributes: Dict[str, str]
    text: str = ""
    tail: str = ""
    title: Optional[str] = None
    label: str = ""
    interpretation: NodeInterpretation = NodeInterpretation.UNKNOWN
    confidence: Confidence = Confidence.MEDIUM
    reasons: Tuple[str, ...] = ()
    children: Tuple["InterpretedNode", ...] = ()
    references: Tuple[InterpretedReference, ...] = ()
    source_path: Optional[Path] = None
    element_path: str = ""

    @property
    def document_reference(self) -> Optional[InterpretedReference]:
        """Return the primary clickable reference, or the first candidate."""
        return next(
            (reference for reference in self.references if reference.is_clickable),
            self.references[0] if self.references else None,
        )

    @property
    def xml_path(self) -> str:
        return self.element_path


@dataclass(frozen=True)
class MetadataEntry:
    """One metadata-like value or attribute with its original source name."""

    label: str
    value: str
    source_element: str
    element_path: str
    attribute_name: Optional[str] = None


@dataclass(frozen=True)
class InterpretedDocument:
    """Result of interpreting one XML tree or file."""

    source_path: Optional[Path]
    root: Optional[InterpretedNode]
    metadata: Tuple[MetadataEntry, ...] = ()
    references: Tuple[InterpretedReference, ...] = ()
    warnings: Tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.root is not None

    def metadata_rows(self) -> Tuple[Tuple[str, str], ...]:
        return tuple((entry.label, entry.value) for entry in self.metadata)


class _InterpretationLimitError(ValueError):
    """Internal signal that a tree exceeds interpreter resource limits."""


_DOCUMENT_EXTENSIONS = frozenset({
    "pdf", "doc", "docx", "docm", "dot", "dotx", "xls", "xlsx", "xlsm",
    "ppt", "pptx", "pps", "ppsx", "txt", "rtf", "odt", "ods", "odp",
    "csv", "tsv", "xml", "zip", "rar", "7z", "tar", "gz", "png", "jpg",
    "jpeg", "tif", "tiff", "bmp", "gif", "svg", "webp", "mp3", "mp4",
    "mov", "avi", "wmv", "wav", "m4a", "dcm", "msg", "eml", "html",
    "htm", "json", "dat", "bin", "sav", "xpt",
})
_SCHEMA_EXTENSIONS = frozenset({"xsd", "dtd"})
_STYLESHEET_EXTENSIONS = frozenset({"xsl", "xslt"})

_SCHEMA_ATTRIBUTE_NAMES = frozenset({
    "schemalocation", "nonamespaceschemalocation", "schema-location",
    "schema", "schema-file", "dtd", "dtd-location", "dtd-file", "doctype",
})
_STYLESHEET_ATTRIBUTE_NAMES = frozenset({
    "stylesheet", "style-sheet", "style-location", "xsl", "xslt",
    "xsl-location", "xsl-file",
})
_STRONG_REFERENCE_ATTRIBUTES = frozenset({
    "href", "src", "file", "filename", "document", "document-ref",
    "document-reference", "document-href", "file-href", "doc-href",
    "attachment", "resource",
})
_REFERENCE_LIKE_ATTRIBUTES = _STRONG_REFERENCE_ATTRIBUTES | frozenset({
    "url", "uri", "path", "location", "link", "source", "reference",
    "data-file", "file-path", "content",
})
_IDENTIFIER_ATTRIBUTES = frozenset({"id", "idref", "idrefs"})
_LABEL_ELEMENT_NAMES = frozenset({
    "title", "label", "name", "display-name", "caption", "link-text",
})
_LABEL_ATTRIBUTE_NAMES = frozenset({
    "title", "label", "name", "display-name", "caption",
})
_DISPLAY_ONLY_ATTRIBUTE_NAMES = _LABEL_ATTRIBUTE_NAMES | frozenset({
    "lang", "language",
})
_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def _split_tag(name: str) -> Tuple[str, str]:
    if name.startswith("{") and "}" in name:
        namespace, local_name = name[1:].split("}", 1)
        return namespace, local_name
    return "", name


def _local_name(name: str) -> str:
    return _split_tag(name)[1]


def _normalized_text(value: Optional[str]) -> str:
    return " ".join((value or "").split())


def _normalized_full_text(element: ET.Element) -> str:
    return _normalized_text("".join(element.itertext()))


def _humanize_name(name: str) -> str:
    """Convert a technical element name into a readable label."""
    text = (name or "").strip()
    if not text:
        return "(unnamed)"
    match = re.fullmatch(
        r"m?(?P<number>\d+(?:-\d+)*)(?:-(?P<description>.+))?",
        text,
        re.IGNORECASE,
    )
    if match:
        number = match.group("number").replace("-", ".")
        description = match.group("description") or ""
        words = _humanize_words(description)
        return "{} {}".format(number, words).strip() if words else number
    return _humanize_words(text)


def _humanize_words(text: str) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text or "")
    words = [word for word in re.split(r"[-_\s]+", text) if word]
    formatted = []
    for word in words:
        if word.isupper() and 1 < len(word) <= 5:
            formatted.append(word)
        else:
            formatted.append(word.capitalize())
    return " ".join(formatted)


def _extension(value: str) -> str:
    path_part = value.strip().strip("\"'").split("#", 1)[0].split("?", 1)[0]
    last = path_part.replace("\\", "/").rsplit("/", 1)[-1]
    if "." not in last:
        return ""
    return last.rsplit(".", 1)[-1].casefold()


def _has_document_extension(value: str) -> bool:
    return _extension(value) in _DOCUMENT_EXTENSIONS


def _looks_path_like(value: str) -> bool:
    trimmed = value.strip()
    if not trimmed or any(ord(character) < 32 for character in trimmed):
        return False
    path_part = trimmed.split("#", 1)[0].split("?", 1)[0]
    if not path_part:
        return False
    normalized = path_part.replace("\\", "/")
    if "/" in normalized:
        return True
    last = normalized.rsplit("/", 1)[-1]
    if "." in last:
        extension = last.rsplit(".", 1)[-1].casefold()
        return extension in _DOCUMENT_EXTENSIONS | _SCHEMA_EXTENSIONS | _STYLESHEET_EXTENSIONS
    return False


def _looks_external_url(value: str) -> bool:
    if value.startswith(("//", "\\\\")):
        return True
    if _WINDOWS_DRIVE.match(value):
        return False
    return bool(_URI_SCHEME.match(value))


def _looks_absolute_local_path(value: str) -> bool:
    return (
        value.startswith(("/", "\\"))
        or bool(_WINDOWS_DRIVE.match(value))
        or bool(PureWindowsPath(value).drive)
    )


def _attribute_is_reference_like(attribute_local: str) -> bool:
    folded = (attribute_local or "").casefold()
    normalized = folded.replace("_", "-")
    return (
        normalized in _REFERENCE_LIKE_ATTRIBUTES
        or folded.endswith("href")
        or normalized.endswith("-href")
    )


def _attribute_is_strong_reference(attribute_local: str) -> bool:
    folded = (attribute_local or "").casefold()
    normalized = folded.replace("_", "-")
    return (
        normalized in _STRONG_REFERENCE_ATTRIBUTES
        or folded.endswith("href")
        or normalized.endswith("-href")
    )


def _classify_reference(
    attribute_name: str,
    value: str,
    *,
    source_path: Optional[Path],
    boundary: Optional[Path],
    source_element: str,
    element_path: str,
) -> Optional[InterpretedReference]:
    raw_value = value
    trimmed = value.strip()
    if not trimmed:
        return None
    local_name = _local_name(attribute_name)
    folded = local_name.casefold()
    normalized = folded.replace("_", "-")

    def make(
        kind: ReferenceKind,
        confidence: Confidence,
        *,
        clickable: bool = False,
        target: Optional[Path] = None,
        reasons: Sequence[str] = (),
    ) -> InterpretedReference:
        return InterpretedReference(
            attribute_name=attribute_name,
            attribute_local_name=local_name,
            value=raw_value,
            kind=kind,
            confidence=confidence,
            is_clickable=clickable,
            resolved_target=target,
            reasons=tuple(reasons),
            source_element=source_element,
            element_path=element_path,
            source_path=source_path,
        )

    if normalized in _DISPLAY_ONLY_ATTRIBUTE_NAMES:
        return None

    schema_name = (
        normalized in _SCHEMA_ATTRIBUTE_NAMES
        or ("schema" in normalized and any(
            token in normalized for token in ("location", "file", "href", "ref")
        ))
        or normalized == "doctype"
        or (normalized.startswith("dtd-") and normalized != "dtd-version")
    )
    stylesheet_name = (
        normalized in _STYLESHEET_ATTRIBUTE_NAMES
        or "stylesheet" in normalized
        or normalized.endswith(("-xsl", "-xslt"))
    )
    if schema_name:
        return make(
            ReferenceKind.SCHEMA_REFERENCE,
            Confidence.HIGH,
            reasons=("Attribute describes a DTD or schema resource.",),
        )
    if stylesheet_name:
        return make(
            ReferenceKind.STYLESHEET_REFERENCE,
            Confidence.HIGH,
            reasons=("Attribute describes a stylesheet resource.",),
        )

    extension = _extension(trimmed)
    if extension in _SCHEMA_EXTENSIONS:
        return make(
            ReferenceKind.SCHEMA_REFERENCE,
            Confidence.HIGH,
            reasons=("Path ends with a DTD or schema extension.",),
        )
    if extension in _STYLESHEET_EXTENSIONS:
        return make(
            ReferenceKind.STYLESHEET_REFERENCE,
            Confidence.HIGH,
            reasons=("Path ends with a stylesheet extension.",),
        )

    if trimmed.startswith("#"):
        return make(
            ReferenceKind.INTERNAL_IDENTIFIER,
            Confidence.HIGH,
            reasons=("Fragment-only reference identifies content in this XML document.",),
        )
    if normalized == "xml-id" or folded in _IDENTIFIER_ATTRIBUTES:
        return make(
            ReferenceKind.INTERNAL_IDENTIFIER,
            Confidence.HIGH,
            reasons=("XML identifier attribute; not a document reference.",),
        )
    if normalized in {"ref", "target", "identifier"}:
        if _looks_path_like(trimmed):
            return make(
                ReferenceKind.AMBIGUOUS,
                Confidence.MEDIUM,
                reasons=("Identifier-like attribute contains a path-like value.",),
            )
        return make(
            ReferenceKind.INTERNAL_IDENTIFIER,
            Confidence.HIGH,
            reasons=("Identifier-like attribute without a path value.",),
        )

    is_reference_like = _attribute_is_reference_like(folded)
    if _looks_external_url(trimmed):
        return make(
            ReferenceKind.EXTERNAL_URL,
            Confidence.HIGH,
            reasons=("Value has a URI scheme or network location; it is not opened.",),
        )

    path_like = _looks_path_like(trimmed)
    if _looks_absolute_local_path(trimmed):
        if is_reference_like and path_like:
            return make(
                ReferenceKind.LOCAL_DOCUMENT,
                Confidence.HIGH,
                reasons=("Absolute local paths are not clickable document references.",),
            )
        if path_like:
            return make(
                ReferenceKind.AMBIGUOUS,
                Confidence.MEDIUM,
                reasons=("Unrecognized attribute contains an absolute path-like value.",),
            )
        if is_reference_like:
            return make(
                ReferenceKind.AMBIGUOUS,
                Confidence.LOW,
                reasons=("Reference-like attribute is not a recognizable relative file path.",),
            )
        return None

    if is_reference_like:
        if not path_like:
            return make(
                ReferenceKind.AMBIGUOUS,
                Confidence.LOW,
                reasons=("Reference-like attribute does not look like a local file path.",),
            )
        if not _has_document_extension(trimmed):
            return make(
                ReferenceKind.AMBIGUOUS,
                Confidence.MEDIUM,
                reasons=("Path-like value has no recognizable document extension.",),
            )
        if "?" in trimmed or "#" in trimmed:
            return make(
                ReferenceKind.LOCAL_DOCUMENT,
                Confidence.HIGH,
                reasons=("Query or fragment is not supported for local document opening.",),
            )
        target, safe, reasons = _resolve_local_target(trimmed, source_path, boundary)
        return make(
            ReferenceKind.LOCAL_DOCUMENT,
            Confidence.HIGH,
            clickable=safe,
            target=target,
            reasons=reasons,
        )

    if path_like:
        return make(
            ReferenceKind.AMBIGUOUS,
            Confidence.MEDIUM,
            reasons=("Unrecognized attribute contains a path-like value.",),
        )
    return None


def _resolve_local_target(
    value: str,
    source_path: Optional[Path],
    boundary: Optional[Path],
) -> Tuple[Optional[Path], bool, Tuple[str, ...]]:
    normalized = value.replace("\\", "/")
    if (
        normalized.startswith("/")
        or _WINDOWS_DRIVE.match(value)
        or PureWindowsPath(value).is_absolute()
        or PurePosixPath(normalized).is_absolute()
    ):
        return None, False, ("Absolute local paths are not clickable document references.",)
    parts = PurePosixPath(normalized).parts
    if ".." in parts and source_path is None:
        return None, False, (
            "Parent path references require a source path and containment boundary.",
        )
    if source_path is None:
        return None, True, ()
    effective_boundary = Path(boundary) if boundary is not None else source_path.parent
    try:
        target = relative_reference(source_path.parent, value, effective_boundary)
    except (OSError, RuntimeError, ValueError) as error:
        return None, False, (
            "Reference does not resolve safely within the boundary: {}".format(error),
        )
    return target, True, ()


def classify_reference_attribute(
    attribute_name: str,
    value: str,
    *,
    source_path: Optional[Path] = None,
    boundary: Optional[Path] = None,
    source_element: str = "",
    element_path: str = "",
) -> Optional[InterpretedReference]:
    """Classify one attribute value without opening any referenced target."""
    return _classify_reference(
        attribute_name,
        value,
        source_path=source_path,
        boundary=boundary,
        source_element=source_element,
        element_path=element_path,
    )


def _first_child_text(element: ET.Element, names: frozenset) -> str:
    for child in element:
        if (isinstance(child.tag, str)
                and _split_tag(child.tag)[1].casefold() in names):
            value = _normalized_full_text(child)
            if value:
                return value
    return ""


def _first_attribute_value(element: ET.Element, names: frozenset) -> str:
    for raw_key, raw_value in element.attrib.items():
        if _local_name(raw_key).casefold() in names:
            value = raw_value.strip()
            if value:
                return value
    return ""


def _extract_title_and_label_parts(
    element: ET.Element,
) -> Tuple[Optional[str], str]:
    title = (
        _first_child_text(element, frozenset({"title"}))
        or _first_attribute_value(element, frozenset({"title"}))
    )
    label_name = (
        _first_child_text(element, _LABEL_ELEMENT_NAMES - {"title"})
        or _first_attribute_value(element, _LABEL_ATTRIBUTE_NAMES - {"title"})
    )
    return (title or None), label_name


class _Interpreter:
    def __init__(
        self,
        *,
        source_path: Optional[Path],
        boundary: Optional[Path],
        max_depth: int,
        max_elements: int,
    ) -> None:
        self.source_path = source_path
        self.boundary = boundary
        self.max_depth = max_depth
        self.max_elements = max_elements
        self.element_count = 0

    def build(self, root: ET.Element) -> InterpretedNode:
        if not isinstance(getattr(root, "tag", None), str):
            raise _InterpretationLimitError("XML root is not an element.")
        local_name = _split_tag(root.tag)[1] or "(unnamed)"
        return self._build_node(root, 1, "/{}[1]".format(local_name))

    def _build_node(
        self, element: ET.Element, depth: int, element_path: str,
    ) -> InterpretedNode:
        if depth > self.max_depth:
            raise _InterpretationLimitError(
                "XML depth exceeds the safe limit of {}.".format(self.max_depth)
            )
        self.element_count += 1
        if self.element_count > self.max_elements:
            raise _InterpretationLimitError(
                "XML element count exceeds the safe limit of {}.".format(
                    self.max_elements
                )
            )
        if not isinstance(element.tag, str):
            namespace, local_name = "", "(non-element)"
            tag = local_name
        else:
            tag = element.tag
            namespace, local_name = _split_tag(tag)
            local_name = local_name or "(unnamed)"
        attributes = dict(element.attrib)
        text = _normalized_text(element.text)
        tail = _normalized_text(element.tail)

        counts: Dict[str, int] = {}
        children: List[InterpretedNode] = []
        for child in element:
            if not isinstance(child.tag, str):
                continue
            child_local = _split_tag(child.tag)[1] or "(unnamed)"
            counts[child_local] = counts.get(child_local, 0) + 1
            child_path = "{}/{}[{}]".format(
                element_path, child_local, counts[child_local]
            )
            children.append(self._build_node(child, depth + 1, child_path))

        references: List[InterpretedReference] = []
        for raw_key, raw_value in attributes.items():
            reference = _classify_reference(
                raw_key,
                raw_value,
                source_path=self.source_path,
                boundary=self.boundary,
                source_element=local_name,
                element_path=element_path,
            )
            if reference is not None:
                references.append(reference)
        references_tuple = tuple(references)

        clickable = next(
            (reference for reference in references_tuple if reference.is_clickable),
            None,
        )
        ambiguous = [
            reference for reference in references_tuple
            if reference.kind == ReferenceKind.AMBIGUOUS
            or (reference.kind == ReferenceKind.LOCAL_DOCUMENT
                and not reference.is_clickable)
        ]
        structural_children = [
            child for child in children
            if child.element_name.casefold() not in _LABEL_ELEMENT_NAMES
        ]
        if clickable is not None:
            interpretation = NodeInterpretation.DOCUMENT_REFERENCE
            confidence = Confidence.HIGH
            reasons: Tuple[str, ...] = (
                "Contains a high-confidence local document reference.",
            )
        elif ambiguous and not structural_children:
            interpretation = NodeInterpretation.AMBIGUOUS_REFERENCE
            confidence = Confidence.LOW
            reasons = tuple(
                reason for reference in ambiguous
                for reason in (reference.reasons or (
                    "Reference candidate is ambiguous.",
                ))
            )[:3]
        elif not children:
            if text:
                interpretation = NodeInterpretation.METADATA_VALUE
                confidence = Confidence.MEDIUM
                reasons = ("Simple text element with no child elements.",)
            else:
                interpretation = NodeInterpretation.UNKNOWN
                confidence = Confidence.LOW
                reasons = ("Empty element or no recognizable content.",)
        else:
            interpretation = NodeInterpretation.CONTAINER
            confidence = Confidence.HIGH
            reasons = ("Contains child XML elements.",)

        title, label_name = _extract_title_and_label_parts(element)
        if title:
            label = title
        elif label_name:
            label = label_name
        elif text:
            label = text
        else:
            base = _humanize_name(local_name)
            primary = clickable or (ambiguous[0] if ambiguous else None)
            useful: List[Tuple[str, str]] = []
            if primary is not None:
                useful.append((primary.attribute_local_name, primary.value))
            else:
                reference_raw_names = {
                    reference.attribute_name for reference in references_tuple
                }
                for raw_key, raw_value in attributes.items():
                    if raw_key in reference_raw_names:
                        continue
                    value = raw_value.strip()
                    if not value or len(value) > 120:
                        continue
                    attribute_local = _local_name(raw_key)
                    if attribute_local.casefold() in {
                        "schemalocation", "nonamespaceschemalocation", "style",
                        "xmlns",
                    }:
                        continue
                    useful.append((attribute_local, value))
                    if len(useful) >= 2:
                        break
            if useful:
                label = "{} ({})".format(
                    base, ", ".join(
                        "{}: {}".format(key, value) for key, value in useful
                    )
                )
            else:
                label = base

        return InterpretedNode(
            element_name=local_name,
            tag=tag,
            namespace=namespace,
            attributes=attributes,
            text=text,
            tail=tail,
            title=title,
            label=label or _humanize_name(local_name),
            interpretation=interpretation,
            confidence=confidence,
            reasons=reasons,
            children=tuple(children),
            references=references_tuple,
            source_path=self.source_path,
            element_path=element_path,
        )


def _contains_document_reference(node: InterpretedNode) -> bool:
    if node.interpretation == NodeInterpretation.DOCUMENT_REFERENCE:
        return True
    return any(_contains_document_reference(child) for child in node.children)


def _collect_metadata(root: InterpretedNode) -> Tuple[MetadataEntry, ...]:
    entries: List[MetadataEntry] = []

    def add_non_clickable_references(node: InterpretedNode) -> None:
        for reference in node.references:
            if reference.is_clickable or reference.kind == ReferenceKind.INTERNAL_IDENTIFIER:
                continue
            entries.append(MetadataEntry(
                label=_humanize_name(reference.attribute_local_name),
                value=reference.value,
                source_element=node.element_name,
                element_path=node.element_path,
                attribute_name=reference.attribute_local_name,
            ))

    def visit(node: InterpretedNode, *, is_root: bool = False) -> None:
        if node.interpretation in {
            NodeInterpretation.DOCUMENT_REFERENCE,
            NodeInterpretation.AMBIGUOUS_REFERENCE,
        }:
            add_non_clickable_references(node)
            return
        add_non_clickable_references(node)
        if is_root or not _contains_document_reference(node):
            reference_raw_names = {
                reference.attribute_name for reference in node.references
            }
            for raw_key, raw_value in node.attributes.items():
                if raw_key in reference_raw_names:
                    continue
                if not raw_value.strip():
                    continue
                attribute_local = _local_name(raw_key)
                if attribute_local.casefold() == "xmlns":
                    continue
                entries.append(MetadataEntry(
                    label=_humanize_name(attribute_local),
                    value=raw_value,
                    source_element=node.element_name,
                    element_path=node.element_path,
                    attribute_name=attribute_local,
                ))
        if (
            not node.children
            and node.interpretation == NodeInterpretation.METADATA_VALUE
            and node.text
            and node.element_name.casefold() not in _LABEL_ELEMENT_NAMES
        ):
            entries.append(MetadataEntry(
                label=_humanize_name(node.element_name),
                value=node.text,
                source_element=node.element_name,
                element_path=node.element_path,
            ))
        for child in node.children:
            visit(child)

    visit(root, is_root=True)
    return tuple(entries)


def walk_nodes(source: Union[InterpretedDocument, InterpretedNode]) -> Iterator[InterpretedNode]:
    """Yield nodes in stable pre-order without recursion."""
    if isinstance(source, InterpretedDocument):
        root = source.root
    else:
        root = source
    if root is None:
        return
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def interpret_xml_root(
    root: ET.Element,
    *,
    source_path: Optional[Path] = None,
    boundary: Optional[Path] = None,
    max_depth: int = MAX_XML_DEPTH,
    max_elements: int = MAX_XML_ELEMENTS,
) -> InterpretedDocument:
    """Interpret an already parsed XML element tree."""
    resolved_source: Optional[Path] = None
    if source_path is not None:
        try:
            resolved_source = local_path(Path(source_path))
        except (OSError, ValueError) as error:
            return InterpretedDocument(
                source_path=None,
                root=None,
                warnings=("Unable to resolve XML source path: {}".format(error),),
            )
    effective_boundary = (
        Path(boundary)
        if boundary is not None
        else (resolved_source.parent if resolved_source is not None else None)
    )
    interpreter = _Interpreter(
        source_path=resolved_source,
        boundary=effective_boundary,
        max_depth=max_depth,
        max_elements=max_elements,
    )
    try:
        interpreted_root = interpreter.build(root)
    except _InterpretationLimitError as error:
        return InterpretedDocument(
            source_path=resolved_source,
            root=None,
            warnings=("XML cannot be interpreted within safe limits: {}".format(error),),
        )
    except (ValueError, TypeError, RecursionError) as error:
        return InterpretedDocument(
            source_path=resolved_source,
            root=None,
            warnings=("XML cannot be interpreted safely: {}".format(error),),
        )
    metadata = _collect_metadata(interpreted_root)
    references = tuple(
        reference
        for node in walk_nodes(interpreted_root)
        for reference in node.references
    )
    return InterpretedDocument(
        source_path=resolved_source,
        root=interpreted_root,
        metadata=metadata,
        references=references,
    )


def interpret_xml_file(
    path: Union[str, Path],
    *,
    boundary: Optional[Path] = None,
    max_depth: int = MAX_XML_DEPTH,
    max_elements: int = MAX_XML_ELEMENTS,
) -> InterpretedDocument:
    """Safely parse and interpret one local XML file without modifying it."""
    try:
        source_path = local_path(Path(path))
    except (OSError, ValueError) as error:
        return InterpretedDocument(
            source_path=None,
            root=None,
            warnings=("Unable to resolve XML path: {}".format(error),),
        )
    if not source_path.is_file():
        return InterpretedDocument(
            source_path=source_path,
            root=None,
            warnings=("XML file is missing or is not a file: {}".format(source_path),),
        )
    effective_boundary = Path(boundary) if boundary is not None else source_path.parent
    try:
        root = parse_xml(source_path).getroot()
    except InputLimitError as error:
        return InterpretedDocument(
            source_path=source_path,
            root=None,
            warnings=("XML exceeds safe limits: {}".format(error),),
        )
    except ET.ParseError as error:
        return InterpretedDocument(
            source_path=source_path,
            root=None,
            warnings=("XML cannot be parsed safely: {}".format(error),),
        )
    except OSError as error:
        return InterpretedDocument(
            source_path=source_path,
            root=None,
            warnings=("XML file cannot be read: {}".format(error),),
        )
    except ValueError as error:
        return InterpretedDocument(
            source_path=source_path,
            root=None,
            warnings=("XML path or content was rejected: {}".format(error),),
        )
    return interpret_xml_root(
        root,
        source_path=source_path,
        boundary=effective_boundary,
        max_depth=max_depth,
        max_elements=max_elements,
    )


def _attribute_local_value(attributes: Dict[str, str], name: str) -> Optional[str]:
    for raw_key, raw_value in attributes.items():
        if _local_name(raw_key).casefold() == name.casefold():
            return raw_value
    return None


def _map_node(
    node: InterpretedNode, *, include_metadata: bool,
) -> Optional[Union[Section, Leaf]]:
    if node.interpretation == NodeInterpretation.DOCUMENT_REFERENCE:
        reference = next(
            (item for item in node.references if item.is_clickable), None
        )
        if reference is None:
            return Section(
                name=node.element_name,
                attributes=dict(node.attributes),
                children=[],
                source_path=node.source_path,
                title=node.label,
            )
        return Leaf(
            title=node.label or node.element_name,
            href=reference.value,
            operation=_attribute_local_value(node.attributes, "operation"),
            attributes=dict(node.attributes),
            source_path=node.source_path,
        )
    if node.interpretation == NodeInterpretation.METADATA_VALUE and not include_metadata:
        return None
    children: List[Union[Section, Leaf]] = []
    for child in node.children:
        mapped = _map_node(child, include_metadata=include_metadata)
        if mapped is not None:
            children.append(mapped)
    return Section(
        name=node.element_name,
        attributes=dict(node.attributes),
        children=children,
        source_path=node.source_path,
        title=node.label,
    )


def to_section_leaf_nodes(
    source: Union[InterpretedDocument, InterpretedNode],
    *,
    include_metadata: bool = False,
) -> List[Union[Section, Leaf]]:
    """Adapt the neutral model to URV's existing Section/Leaf representation."""
    if isinstance(source, InterpretedDocument):
        root = source.root
    else:
        root = source
    if root is None:
        return []
    mapped = _map_node(root, include_metadata=include_metadata)
    return [mapped] if mapped is not None else []


def to_toc_payload(
    document: InterpretedDocument, *, include_metadata: bool = False,
) -> Tuple[List[Union[Section, Leaf]], Tuple[Tuple[str, str], ...], Tuple[str, ...]]:
    """Return TOC nodes, metadata rows and warnings for the shared renderer."""
    return (
        to_section_leaf_nodes(document, include_metadata=include_metadata),
        document.metadata_rows(),
        document.warnings,
    )

