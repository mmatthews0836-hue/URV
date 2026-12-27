"""Qt-free eCTD section label formatting shared by TOC views and adapters."""

import re
from typing import Optional

_MODULE_DISPLAY_NAMES = {
    "m1-regional": "Module 1: Administrative Information",
    "m1-administrative-information-and-prescribing-information":
        "Module 1: Administrative Information",
    "m2-common-technical-document-summaries": "Module 2: Summaries",
    "m3-quality": "Module 3: Quality",
    "m4-nonclinical-study-reports": "Module 4: Nonclinical",
    "m5-clinical-study-reports": "Module 5: Clinical",
}


def format_section_label(name: str, title: Optional[str] = None) -> str:
    """Format an eCTD section tag as a readable heading."""
    if title and title.strip():
        return title.strip()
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
    words = [
        word.upper() if len(word) == 1 and word.isalpha() else word.capitalize()
        for word in description.split("-")
    ]
    if len(words[0]) == 1 and words[0].isalpha():
        section_number = "{}.{}".format(section_number, words.pop(0))
    if not words:
        return section_number
    return "{} {}".format(section_number, " ".join(words))
