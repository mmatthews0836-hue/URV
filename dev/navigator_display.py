"""Pure navigator and application display-name helpers.

These helpers format names and tooltips. They do not read window state,
settings, or models, and they do not import desktop_app.
"""

from datetime import date
from html import escape
import logging
import re
from typing import Dict, List, Optional, Tuple

from date_display import format_display_date

logger = logging.getLogger(__name__)


def _plain_tooltip(text: str) -> str:
    return "<qt>{}</qt>".format(escape(text).replace("\n", "<br>"))


def format_sequence_display_name(
    sequence_number: str,
    submission_date: Optional[str] = None,
    description: Optional[str] = None,
) -> str:
    sequence_label = sequence_number
    if submission_date:
        try:
            display_date = format_display_date(date.fromisoformat(submission_date))
        except ValueError:
            logger.warning("Invalid submission date %r", submission_date)
            display_date = ""
        if display_date:
            sequence_label = "{}  {}".format(display_date, sequence_label)

    if description and description.strip():
        sequence_label = "{} {}".format(
            sequence_label, description.strip()
        )
    return sequence_label


def format_application_display_name(folder_name: str) -> str:
    match = re.fullmatch(
        r"(IND|NDA|ANDA|BLA|DMF)(\d+)", folder_name, re.IGNORECASE
    )
    if match is None:
        return folder_name
    return "{} {}".format(match.group(1).upper(), match.group(2))


_MODULE_DISPLAY_NAMES = {
    "m1-regional": "Module 1: Administrative Information",
    "m1-administrative-information-and-prescribing-information":
        "Module 1: Administrative Information",
    "m2-common-technical-document-summaries": "Module 2: Summaries",
    "m3-quality": "Module 3: Quality",
    "m4-nonclinical-study-reports": "Module 4: Nonclinical",
    "m5-clinical-study-reports": "Module 5: Clinical",
}


def format_navigator_display_name(
    name: str,
    xml_title: Optional[str] = None,
    document_count: Optional[int] = None,
) -> str:
    if document_count is not None:
        sequence_number = re.sub(r"^Sequence\s+", "", name, flags=re.IGNORECASE)
        noun = "document" if document_count == 1 else "documents"
        return "{} ({} {})".format(sequence_number, document_count, noun)

    if name.casefold() == "fda-regional":
        return "United States FDA"

    if xml_title and xml_title.strip():
        return xml_title.strip()

    module_title = _MODULE_DISPLAY_NAMES.get(name.casefold())
    if module_title is not None:
        return module_title

    match = re.fullmatch(
        r"m?(?P<section>\d+(?:-\d+)*)(?:-(?P<description>.+))?",
        name,
        re.IGNORECASE,
    )
    if match is None:
        return name
    section_number = match.group("section").replace("-", ".")
    description = match.group("description")
    if not description:
        return section_number
    words = []
    for word in description.split("-"):
        words.append(
            word.upper()
            if len(word) == 1 and word.isalpha()
            else word.capitalize()
        )
    if len(words[0]) == 1 and words[0].isalpha():
        section_number = "{}.{}".format(section_number, words.pop(0))
    if not words:
        return section_number
    return "{} {}".format(section_number, " ".join(words))


_FDA_REGIONAL_WRAPPER_PATHS = {
    ("fda-regional", "admin"),
    ("fda-regional", "admin", "application-set"),
    ("fda-regional", "admin", "application-set", "application"),
    ("fda-regional", "admin", "application-set", "application", "submission-information"),
    ("fda-regional", "m1-regional"),
}


def _is_fda_regional_wrapper(context: List[Tuple[str, Dict[str, str]]]) -> bool:
    labels = tuple(name.casefold() for name, _ in context)
    return any(labels[-len(path):] == path for path in _FDA_REGIONAL_WRAPPER_PATHS)


def _application_summary_tooltip(overridden: bool, source: str) -> str:
    if overridden:
        return "User-entered value; retained when suggestions are refreshed."
    return "Suggested from: " + source if source else "No suggested value identified."
