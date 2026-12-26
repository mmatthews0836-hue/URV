"""UI-independent report data and Regulatory Submissions Report generation."""

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional, Tuple

from correspondence import SOURCE_TYPES
from date_display import format_display_date
from date_evidence import DateEvidence, DateStatus


@dataclass(frozen=True)
class ReportRecord:
    application_key: str
    application_name: str
    record_key: str
    record_date: Optional[date]
    author: str
    source_type: str
    record_format: str
    description: str
    user_notes: str = ""
    status: str = "Complete"
    application_number: str = ""
    record_title: str = ""
    date_evidence: Optional[DateEvidence] = None


@dataclass(frozen=True)
class ReportRow:
    application_name: str
    values: Tuple[str, ...]
    record_date: Optional[date] = None


@dataclass(frozen=True)
class Report:
    title: str
    applications: Tuple[str, ...]
    generated_date: date
    columns: Tuple[str, ...]
    rows: Tuple[ReportRow, ...]
    warnings: Tuple[str, ...] = ()
    notice: str = "Complete is a placeholder, not a validation result."
    has_record_dates: bool = True


def build_regulatory_submissions_report(
    applications: Iterable[str],
    records: Iterable[ReportRecord],
    selected_source_types: Iterable[str],
    generated_date: date,
    warnings: Iterable[str] = (),
    *,
    include_user_notes: bool = True,
) -> Report:
    selected = set(selected_source_types)
    if not selected.issubset(SOURCE_TYPES):
        raise ValueError("Invalid report source type selection.")
    unique = {}
    for record in records:
        if record.source_type not in selected:
            continue
        key = (record.application_key, record.record_key)
        unique.setdefault(key, record)
    ordered = sorted(
        unique.values(),
        key=lambda record: (
            record.record_date is None, record.record_date or date.max,
            record.application_name.casefold(), record.record_key,
        ),
    )
    show_application_number = any(record.application_number for record in ordered)
    return Report(
        title="Regulatory Submissions Report",
        applications=tuple(applications),
        generated_date=generated_date,
        columns=("Date", "Author", "Type", "Description", "Status")
        + (("User Notes",) if include_user_notes else ())
        + (("Application Number",) if show_application_number else ()),
        rows=tuple(
            ReportRow(
                application_name=record.application_name,
                values=(
                    format_display_date(record.record_date) if record.record_date else "",
                    record.author, record.record_format,
                    record.description,
                    record.status,
                ) + ((record.user_notes,) if include_user_notes else ())
                + ((record.application_number,) if show_application_number else ()),
                record_date=record.record_date,
            )
            for record in ordered
        ),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def build_record_date_report(
    applications: Iterable[str], records: Iterable[ReportRecord],
    selected_source_types: Iterable[str], generated_date: date,
    warnings: Iterable[str] = (),
) -> Report:
    selected = set(selected_source_types)
    if not selected.issubset(SOURCE_TYPES):
        raise ValueError("Invalid report source type selection.")
    unique = {}
    for record in records:
        if record.source_type in selected:
            unique.setdefault((record.application_key, record.record_key), record)
    ordered = sorted(
        unique.values(),
        key=lambda record: (record.record_date is None, record.record_date or date.max,
                            record.application_name.casefold(), record.record_key),
    )
    rows = []
    for record in ordered:
        evidence = record.date_evidence
        rows.append(ReportRow(
            application_name=record.application_name,
            values=(
                record.record_title,
                format_display_date(record.record_date) if record.record_date else "",
                evidence.date_status.value if evidence else (
                    DateStatus.MISSING.value if record.record_date is None else DateStatus.UNKNOWN.value
                ),
                evidence.date_source if evidence else "",
                evidence.date_location if evidence else "",
                evidence.date_context if evidence else "",
            ),
            record_date=record.record_date,
        ))
    return Report(
        title="Record Date Report", applications=tuple(applications), generated_date=generated_date,
        columns=("Record", "Displayed Date", "Status", "Source", "Location", "Supporting Context"),
        rows=tuple(rows), warnings=tuple(dict.fromkeys(warnings)), has_record_dates=False,
        notice="Date evidence is informational and does not establish that a date is verified.",
    )
