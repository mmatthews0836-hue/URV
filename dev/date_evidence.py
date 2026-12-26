"""Date provenance and conservative reviewer-facing assessment."""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional


class DateConfidence(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    USER_ENTERED = "USER_ENTERED"
    USER_CONFIRMED = "USER_CONFIRMED"
    UNKNOWN = "UNKNOWN"


class DateStatus(str, Enum):
    VERIFIED = "Verified"
    HIGH_CONFIDENCE = "High Confidence"
    NEEDS_VERIFICATION = "Needs Verification"
    USER_ENTERED = "User Entered"
    MISSING = "Missing"
    UNKNOWN = "Unknown"


DATE_VERIFICATION_MESSAGE = "This date should be manually verified."


@dataclass(frozen=True)
class DateEvidence:
    date_value: Optional[date]
    date_confidence: DateConfidence
    date_source: str
    date_location: str
    date_context: str
    date_status: DateStatus


_SOURCES = {
    "icsr_most_recent_information": ("ICSR", "Most Recent Information Date", DateConfidence.HIGH),
    "icsr_receipt_date": ("ICSR", "Receipt Date", DateConfidence.HIGH),
    "spl_effective_date": ("SPL", "Effective Date", DateConfidence.HIGH),
    "ectd_metadata": ("eCTD metadata", "Submission metadata", DateConfidence.HIGH),
    "ectd_backbone_metadata": ("eCTD backbone metadata", "Backbone metadata", DateConfidence.HIGH),
    "estar_structured": ("eSTAR", "Structured field", DateConfidence.HIGH),
    "fda_form_field": ("FDA form", "Form field", DateConfidence.HIGH),
    "email_date": ("Email", "Date header", DateConfidence.MEDIUM),
    "email_received_date": ("Email", "Received date", DateConfidence.MEDIUM),
    "content": ("Document text", "Document text", DateConfidence.LOW),
    "pdf_metadata": ("PDF metadata", "PDF metadata", DateConfidence.MEDIUM),
    "document_metadata": ("Office document metadata", "Office document metadata", DateConfidence.MEDIUM),
    "filename": ("Filename", "Filename", DateConfidence.LOW),
    "file_modified": ("File modification time", "Filesystem metadata", DateConfidence.LOW),
}

ECTD_FORM_TITLE_LOCATION = "FDA regional XML: submission-information/form/title"


def assess_date(
    value: Optional[date], source: str, *, location: str = "", context: str = "",
    user_entered: bool = False, user_confirmed: bool = False,
) -> DateEvidence:
    if value is None:
        return DateEvidence(None, DateConfidence.UNKNOWN, "", "", "", DateStatus.MISSING)
    if user_entered:
        return DateEvidence(value, DateConfidence.USER_ENTERED, "User Entered",
                            "Local user settings", "", DateStatus.USER_ENTERED)
    if user_confirmed:
        return DateEvidence(value, DateConfidence.USER_CONFIRMED, source, location, context, DateStatus.VERIFIED)
    label, default_location, confidence = _SOURCES.get(
        source, (source if source != "unavailable" else "", "", DateConfidence.UNKNOWN),
    )
    if source == "ectd_metadata" and location == ECTD_FORM_TITLE_LOCATION:
        confidence = DateConfidence.LOW
    status = {
        DateConfidence.HIGH: DateStatus.HIGH_CONFIDENCE,
        DateConfidence.MEDIUM: DateStatus.UNKNOWN,
        DateConfidence.LOW: DateStatus.NEEDS_VERIFICATION,
        DateConfidence.UNKNOWN: DateStatus.UNKNOWN,
    }[confidence]
    return DateEvidence(value, confidence, label, location or default_location, context, status)
