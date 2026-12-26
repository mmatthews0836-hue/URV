"""Conservative record-level application identifier evidence."""

from dataclasses import dataclass
from enum import Enum
import logging
import re
from typing import Iterable


logger = logging.getLogger(__name__)

# FDA eCTD v3 Module 1 attribute list and v4 USFDA CL1 application-type vocabulary.
_APPLICATION_TYPES = {
    "fdaat1": "NDA", "fdaat2": "ANDA", "fdaat3": "BLA",
    "fdaat4": "IND", "fdaat5": "DMF",
    "us_application_type_1": "NDA", "us_application_type_2": "ANDA",
    "us_application_type_3": "BLA", "us_application_type_4": "IND",
    "us_application_type_5": "DMF", "us_application_type_6": "EUA",
    "us_application_type_7": "G", "us_application_type_9": "P",
    "us_application_type_10": "K",
    "mf": "DMF", "ide": "G", "pma": "P", "510k": "K", "510(k)": "K",
}
_DISPLAY_TYPES = {"NDA", "ANDA", "BLA", "IND", "DMF", "EUA", "IDE", "PMA",
                  "510(K)", "DEN", "K", "P", "G", "Q"}


def normalize_application_type(value: str, *, xml_type: bool = False) -> str:
    raw = value.strip()
    if not raw:
        return ""
    normalized = _APPLICATION_TYPES.get(raw.casefold())
    if normalized:
        return normalized
    if raw.upper() in _DISPLAY_TYPES:
        return raw.upper()
    if xml_type or re.match(r"^(?:fdaat|us_application_type_)", raw, re.IGNORECASE):
        logger.warning("Unknown eCTD application type code %r; displaying the raw type", raw)
        return raw
    return raw.upper()


class ApplicationIdConfidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    USER_OVERRIDE = "user_override"


@dataclass(frozen=True)
class ApplicationIdCandidate:
    identifier: str
    confidence: ApplicationIdConfidence
    sources: tuple[str, ...]


@dataclass(frozen=True)
class ApplicationIdEvidence:
    candidates: tuple[ApplicationIdCandidate, ...] = ()
    complete: bool = True
    allow_multiple: bool = False

    @property
    def identifier(self) -> str:
        if self.complete and (len(self.candidates) == 1 or (self.allow_multiple and self.candidates)):
            return "; ".join(candidate.identifier for candidate in self.candidates)
        return ""

    @property
    def needs_review(self) -> bool:
        return (len(self.candidates) > 1 and not self.allow_multiple) or (not self.complete and bool(self.candidates))


_NUMBER = re.compile(
    r"(?<![A-Za-z0-9])(?P<kind>ANDA|IND|NDA|BLA|DMF|MF|EUA|IDE|PMA|510\(?K\)?)"
    r"[ \t]*(?:(?:number|no\.?)[ \t]*)?[:#-]?[ \t]*"
    r"(?P<number>\d{4,9})(?![A-Za-z0-9-])"
    r"|(?<![A-Za-z0-9])(?P<device>DEN|K|P|G|Q)[ \t-]?"
    r"(?P<device_number>\d{6})(?![A-Za-z0-9-])",
    re.IGNORECASE,
)
_RANK = {
    ApplicationIdConfidence.LOW: 0,
    ApplicationIdConfidence.MEDIUM: 1,
    ApplicationIdConfidence.HIGH: 2,
}
_TYPE = r"(?=[A-Za-z0-9_()/-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9_()/-]*"


def normalize_application_id(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    match = _NUMBER.fullmatch(value)
    if match:
        return "{} {}".format(
            normalize_application_type(match.group("kind") or match.group("device")),
            match.group("number") or match.group("device_number"),
        )
    match = re.fullmatch(r"(" + _TYPE + r")\s+([A-Za-z0-9][A-Za-z0-9./-]*)", value)
    if match and any(char.isdigit() for char in match.group(2)):
        kind = normalize_application_type(match.group(1))
        number = match.group(2)
        if kind in {"K", "P", "G"} and re.fullmatch(kind + r"\d{6}", number, re.IGNORECASE):
            number = number[1:]
        return "{} {}".format(kind, number)
    raise ValueError("Enter an application type and number, for example IND 731415.")


def normalize_application_ids(value: str) -> str:
    if not value.strip():
        return ""
    parts = value.split(";")
    if any(not part.strip() for part in parts):
        raise ValueError("Separate application IDs with semicolons.")
    return "; ".join(normalize_application_id(part) for part in parts)


def structured_application_ids(values: Iterable[tuple[str, str]]) -> ApplicationIdEvidence:
    candidates: list[ApplicationIdCandidate] = []
    seen: set[str] = set()
    conflicting_type = False
    for application_type, number in values:
        if not number.strip():
            continue
        stated_type = normalize_application_type(application_type, xml_type=True)
        try:
            identifier = normalize_application_id(number)
            kind, remainder = identifier.split(" ", 1)
            if stated_type and stated_type.casefold() != kind.casefold():
                alternative = stated_type + " " + remainder
                if alternative.casefold() not in seen:
                    seen.add(alternative.casefold())
                    candidates.append(ApplicationIdCandidate(
                        alternative, ApplicationIdConfidence.HIGH, ("eCTD metadata",)
                    ))
                conflicting_type = True
        except ValueError:
            number = number.strip()
            if not stated_type or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./-]*", number) or not any(
                char.isdigit() for char in number
            ):
                continue
            identifier = stated_type + " " + number
        key = identifier.casefold()
        if key not in seen:
            seen.add(key)
            candidates.append(ApplicationIdCandidate(identifier, ApplicationIdConfidence.HIGH, ("eCTD metadata",)))
    return ApplicationIdEvidence(tuple(candidates), allow_multiple=not conflicting_type)


def identify_application_ids(
    sources: Iterable[tuple[str, str, ApplicationIdConfidence]], *, complete: bool = True,
) -> ApplicationIdEvidence:
    candidates: dict[tuple[str, int], ApplicationIdCandidate] = {}
    for source, text, confidence in sources:
        for match in _NUMBER.finditer(text):
            kind = normalize_application_type(match.group("kind") or match.group("device"))
            number = match.group("number") or match.group("device_number")
            key = kind, int(number)
            identifier = kind + " " + number
            previous = candidates.get(key)
            if previous is None:
                candidates[key] = ApplicationIdCandidate(identifier, confidence, (source,))
            else:
                preferred = confidence if _RANK[confidence] > _RANK[previous.confidence] else previous.confidence
                candidates[key] = ApplicationIdCandidate(
                    identifier if preferred != previous.confidence else previous.identifier,
                    preferred, tuple(dict.fromkeys((*previous.sources, source))),
                )
    return ApplicationIdEvidence(tuple(candidates.values()), complete)
