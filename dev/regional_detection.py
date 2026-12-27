"""Region-agnostic detection of regional eCTD XML formats.

Detection is separate from rendering and regulatory metadata extraction.
It uses URV's bounded, entity-disabled XML parser and never changes source
files. Existing production regional parsing paths are not replaced here.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from file_security import local_path
from input_limits import InputLimitError, parse_xml


class RecognitionStatus(str, Enum):
    """Outcome of regional XML format detection."""

    RECOGNIZED = "RECOGNIZED"
    UNKNOWN = "UNKNOWN"
    CONFLICTING = "CONFLICTING"
    INVALID = "INVALID"


@dataclass(frozen=True)
class RegionalFormatSpec:
    """Content definition for one regional XML format known to the detector."""

    format_id: str
    region: str
    root_local_name: str
    namespace: str
    display_name: str = ""
    filename_hints: Tuple[str, ...] = ()
    directory_hints: Tuple[Tuple[str, ...], ...] = ()
    unsupported_versions: Tuple[str, ...] = ()
    known_versions: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RegionalAdapterRegistration:
    """Adapter availability is tracked separately from format recognition."""

    adapter_id: str
    format_id: str
    available: bool = False
    validated: bool = False


@dataclass(frozen=True)
class RegionalDetectionResult:
    """Structured result of regional XML detection."""

    status: RecognitionStatus
    region: Optional[str] = None
    format_id: Optional[str] = None
    version: Optional[str] = None
    evidence: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    adapter_id: Optional[str] = None
    adapter_available: bool = False
    adapter_validated: bool = False
    root_local_name: Optional[str] = None
    namespace: Optional[str] = None
    dtd_version: Optional[str] = None


class RegionalFormatRegistry:
    """Lightweight registry of recognized formats and optional adapters."""

    def __init__(self) -> None:
        self._formats: Dict[str, RegionalFormatSpec] = {}
        self._by_signature: Dict[Tuple[str, str], str] = {}
        self._adapters: Dict[str, RegionalAdapterRegistration] = {}

    def register_format(self, spec: RegionalFormatSpec) -> None:
        signature = (spec.root_local_name, spec.namespace)
        if spec.format_id in self._formats:
            raise ValueError("Regional format is already registered: {}".format(spec.format_id))
        if signature in self._by_signature:
            raise ValueError(
                "Regional format signature is already registered: {} + {}".format(*signature)
            )
        self._formats[spec.format_id] = spec
        self._by_signature[signature] = spec.format_id

    def register_adapter(self, adapter: RegionalAdapterRegistration) -> None:
        if adapter.format_id not in self._formats:
            raise ValueError(
                "Adapter refers to an unregistered regional format: {}".format(adapter.format_id)
            )
        if adapter.adapter_id in self._adapters:
            raise ValueError("Regional adapter is already registered: {}".format(adapter.adapter_id))
        self._adapters[adapter.adapter_id] = adapter

    def format_for_signature(
        self, root_local_name: str, namespace: str
    ) -> Optional[RegionalFormatSpec]:
        format_id = self._by_signature.get((root_local_name, namespace))
        return self._formats.get(format_id) if format_id is not None else None

    def format_for_id(self, format_id: str) -> Optional[RegionalFormatSpec]:
        return self._formats.get(format_id)

    def adapter_for_format(self, format_id: str) -> Optional[RegionalAdapterRegistration]:
        return next(
            (adapter for adapter in self._adapters.values() if adapter.format_id == format_id),
            None,
        )

    def adapter_by_id(self, adapter_id: str) -> Optional[RegionalAdapterRegistration]:
        return self._adapters.get(adapter_id)

    def formats(self) -> Tuple[RegionalFormatSpec, ...]:
        return tuple(self._formats.values())

    def adapters(self) -> Tuple[RegionalAdapterRegistration, ...]:
        return tuple(self._adapters.values())


US_FDA_FORMAT_ID = "us-fda-regional"
US_FDA_REGION = "US"
US_FDA_ROOT = "fda-regional"
US_FDA_NAMESPACE = "http://www.ich.org/fda"
US_FDA_UNSUPPORTED_VERSIONS = ("4", "4.0")
US_FDA_KNOWN_VERSIONS = ("3.2", "3.2.2")

# These name conventions mirror the existing Published Output Check and are
# used only as supporting evidence, never as sole region identification.
_FILENAME_REGION_HINTS = {
    "us-regional.xml": "US",
    "eu-regional.xml": "EU",
    "jp-regional.xml": "JP",
    "ca-regional.xml": "CA",
}
_DIRECTORY_REGION_HINTS = {
    "us": "US",
    "eu": "EU",
    "jp": "JP",
    "ca": "CA",
}


def _build_default_registry() -> RegionalFormatRegistry:
    registry = RegionalFormatRegistry()
    registry.register_format(RegionalFormatSpec(
        format_id=US_FDA_FORMAT_ID,
        region=US_FDA_REGION,
        display_name="US FDA Regional XML",
        root_local_name=US_FDA_ROOT,
        namespace=US_FDA_NAMESPACE,
        filename_hints=("us-regional.xml",),
        directory_hints=(("m1", "us"),),
        unsupported_versions=US_FDA_UNSUPPORTED_VERSIONS,
        known_versions=US_FDA_KNOWN_VERSIONS,
    ))
    return registry


_DEFAULT_REGISTRY = _build_default_registry()


def default_regional_registry() -> RegionalFormatRegistry:
    return _DEFAULT_REGISTRY


def _split_tag(tag: str) -> Tuple[str, str]:
    if tag.startswith("{") and "}" in tag:
        namespace, local_name = tag[1:].split("}", 1)
        return namespace, local_name
    return "", tag


def _filename_region_hint(source_path: Optional[Path]) -> Optional[str]:
    if source_path is None:
        return None
    return _FILENAME_REGION_HINTS.get(source_path.name.casefold())


def _directory_region_hint(source_path: Optional[Path]) -> Optional[str]:
    if source_path is None:
        return None
    parts = [part.casefold() for part in Path(source_path).parts]
    for index, part in enumerate(parts):
        if part == "m1" and index + 1 < len(parts):
            region = _DIRECTORY_REGION_HINTS.get(parts[index + 1])
            if region is not None:
                return region
    return None


def detect_regional_root(
    root: ET.Element,
    *,
    source_path: Optional[Path] = None,
    registry: Optional[RegionalFormatRegistry] = None,
) -> RegionalDetectionResult:
    """Detect a regional format from an already parsed XML root element."""
    registry = registry or _DEFAULT_REGISTRY
    namespace, local_name = _split_tag(root.tag)
    dtd_version = (root.get("dtd-version") or "").strip() or None
    evidence: List[str] = ["root element: {}".format(local_name or "(empty)")]
    evidence.append("namespace: {}".format(namespace or "(missing)"))
    if dtd_version is not None:
        evidence.append("dtd-version: {}".format(dtd_version))
    else:
        evidence.append("dtd-version: not present")

    filename_region = _filename_region_hint(source_path)
    directory_region = _directory_region_hint(source_path)
    if source_path is not None:
        evidence.append("filename: {}".format(source_path.name))
    if filename_region is not None:
        evidence.append("filename hints region: {}".format(filename_region))
    if directory_region is not None:
        evidence.append("directory context hints region: {}".format(directory_region))
    warnings: List[str] = []

    spec = registry.format_for_signature(local_name, namespace)
    if spec is not None:
        if filename_region is not None and filename_region != spec.region:
            warnings.append(
                "Filename '{}' suggests region {}, but XML content matches {} ({}).".format(
                    source_path.name, filename_region, spec.format_id, spec.region,
                )
            )
            return RegionalDetectionResult(
                status=RecognitionStatus.CONFLICTING,
                evidence=tuple(evidence),
                warnings=tuple(warnings),
                root_local_name=local_name,
                namespace=namespace,
                dtd_version=dtd_version,
            )
        if directory_region is not None and directory_region != spec.region:
            warnings.append(
                "Directory context suggests region {}; content-based detection used {}.".format(
                    directory_region, spec.region,
                )
            )
        if dtd_version in spec.unsupported_versions:
            warnings.append(
                "dtd-version '{}' is not a supported {} regional version.".format(
                    dtd_version, spec.region,
                )
            )
            return RegionalDetectionResult(
                status=RecognitionStatus.UNKNOWN,
                version=dtd_version,
                evidence=tuple(evidence),
                warnings=tuple(warnings),
                root_local_name=local_name,
                namespace=namespace,
                dtd_version=dtd_version,
            )
        if dtd_version is not None and spec.known_versions and dtd_version not in spec.known_versions:
            warnings.append(
                "dtd-version '{}' is not a known {} regional version; "
                "it is reported without validation.".format(dtd_version, spec.region)
            )
        adapter = registry.adapter_for_format(spec.format_id)
        return RegionalDetectionResult(
            status=RecognitionStatus.RECOGNIZED,
            region=spec.region,
            format_id=spec.format_id,
            version=dtd_version,
            evidence=tuple(evidence),
            warnings=tuple(warnings),
            adapter_id=adapter.adapter_id if adapter is not None else None,
            adapter_available=bool(adapter and adapter.available),
            adapter_validated=bool(adapter and adapter.validated),
            root_local_name=local_name,
            namespace=namespace,
            dtd_version=dtd_version,
        )

    if local_name == US_FDA_ROOT and not namespace:
        warnings.append(
            "Root element '{}' matches US FDA regional XML, but the required namespace "
            "'{}' is missing.".format(US_FDA_ROOT, US_FDA_NAMESPACE)
        )
        return RegionalDetectionResult(
            status=RecognitionStatus.UNKNOWN,
            evidence=tuple(evidence),
            warnings=tuple(warnings),
            root_local_name=local_name,
            namespace=None,
            dtd_version=dtd_version,
        )
    if filename_region is not None:
        warnings.append(
            "Filename '{}' suggests region {}, but the XML content does not match a "
            "recognized regional format.".format(source_path.name, filename_region)
        )
        return RegionalDetectionResult(
            status=RecognitionStatus.CONFLICTING,
            evidence=tuple(evidence),
            warnings=tuple(warnings),
            root_local_name=local_name,
            namespace=namespace,
            dtd_version=dtd_version,
        )
    if local_name == US_FDA_ROOT or namespace == US_FDA_NAMESPACE:
        warnings.append(
            "Root element and namespace do not match a recognized regional XML format."
        )
    if directory_region is not None:
        warnings.append(
            "Directory context suggests region {}, but the XML content did not match "
            "a recognized regional format.".format(directory_region)
        )
    return RegionalDetectionResult(
        status=RecognitionStatus.UNKNOWN,
        evidence=tuple(evidence),
        warnings=tuple(warnings),
        root_local_name=local_name,
        namespace=namespace,
        dtd_version=dtd_version,
    )


def detect_regional_xml(
    path,
    *,
    registry: Optional[RegionalFormatRegistry] = None,
) -> RegionalDetectionResult:
    """Safely parse one local XML file and detect its regional format."""
    try:
        source_path = local_path(Path(path))
    except (OSError, ValueError) as error:
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("Unable to resolve XML path: {}".format(error),),
        )
    if not source_path.is_file():
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("XML file is missing or is not a file: {}".format(source_path),),
        )
    try:
        root = parse_xml(source_path).getroot()
    except InputLimitError as error:
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("XML exceeds safe limits: {}".format(error),),
        )
    except ET.ParseError as error:
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("XML cannot be parsed safely: {}".format(error),),
        )
    except OSError as error:
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("XML file cannot be read: {}".format(error),),
        )
    except ValueError as error:
        return RegionalDetectionResult(
            status=RecognitionStatus.INVALID,
            warnings=("XML path or content was rejected: {}".format(error),),
        )
    return detect_regional_root(root, source_path=source_path, registry=registry)
