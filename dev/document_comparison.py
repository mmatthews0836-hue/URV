"""Reusable comparison of extracted document paragraphs."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal


@dataclass(frozen=True)
class TextSection:
    text: str
    page: int | None = None
    heading: str | None = None
    lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextChange:
    kind: Literal["added", "removed", "modified"]
    old: TextSection | None
    new: TextSection | None


@dataclass(frozen=True)
class TextComparison:
    changes: tuple[TextChange, ...]
    unchanged: int


def normalize_text(text: str) -> str:
    return " ".join(text.split())


def changed_lines(old: TextSection, new: TextSection) -> tuple[tuple[str, ...], tuple[str, ...]]:
    old_lines = old.lines or (old.text,)
    new_lines = new.lines or (new.text,)
    matcher = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    removed: list[str] = []
    added: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            removed.extend(old_lines[i1:i2])
            added.extend(new_lines[j1:j2])
    return tuple(removed), tuple(added)


def _align_replacements(old: list[TextSection], new: list[TextSection]) -> list[TextChange]:
    if len(old) * len(new) > 2500:
        raise ValueError("Too many adjacent changed sections to compare safely.")
    scores = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    similarities: dict[tuple[int, int], float] = {}
    for i in range(len(old) - 1, -1, -1):
        for j in range(len(new) - 1, -1, -1):
            ratio = SequenceMatcher(None, old[i].text.split(), new[j].text.split()).ratio()
            similarities[i, j] = ratio
            matched = ratio + scores[i + 1][j + 1] if ratio >= 0.4 else 0.0
            scores[i][j] = max(matched, scores[i + 1][j], scores[i][j + 1])
    changes: list[TextChange] = []
    i = j = 0
    while i < len(old) or j < len(new):
        if i < len(old) and j < len(new):
            ratio = similarities[i, j]
            if ratio >= 0.4 and scores[i][j] == ratio + scores[i + 1][j + 1]:
                changes.append(TextChange("modified", old[i], new[j]))
                i += 1
                j += 1
                continue
        if i < len(old) and (j == len(new) or scores[i + 1][j] >= scores[i][j + 1]):
            changes.append(TextChange("removed", old[i], None))
            i += 1
        else:
            changes.append(TextChange("added", None, new[j]))
            j += 1
    return changes


def compare_sections(old: list[TextSection], new: list[TextSection]) -> TextComparison:
    """Compare normalized paragraphs, retaining locations for changed sections."""
    matcher = SequenceMatcher(None, [section.text for section in old],
                              [section.text for section in new], autojunk=False)
    changes: list[TextChange] = []
    unchanged = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
        elif tag == "delete":
            changes.extend(TextChange("removed", section, None) for section in old[i1:i2])
        elif tag == "insert":
            changes.extend(TextChange("added", None, section) for section in new[j1:j2])
        else:
            changes.extend(_align_replacements(old[i1:i2], new[j1:j2]))
    return TextComparison(tuple(changes), unchanged)
