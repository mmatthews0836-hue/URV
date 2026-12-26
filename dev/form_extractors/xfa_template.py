"""Associate stored XFA dataset fields with unambiguous template labels."""

import math
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass

from .base_extractor import ExtractedField


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    return next((child for child in element if _name(child) == name), None)


def _text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _caption(element: ET.Element) -> str:
    caption = _child(element, "caption")
    if caption is not None and caption.get("presence") not in ("hidden", "invisible"):
        value = _child(caption, "value")
        if _text(value):
            return _text(value)
    assist = _child(element, "assist")
    return _text(_child(assist, "toolTip")) if assist is not None else ""


def _length(value: str | None) -> float | None:
    match = re.fullmatch(r"\s*(-?(?:\d+(?:\.\d*)?|\.\d+))(mm|cm|in|pt|pc)\s*", value or "")
    if match is None:
        return None
    factor = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6}
    return float(match.group(1)) * factor[match.group(2)]


def _nearby_label(element: ET.Element, siblings: list[ET.Element]) -> str:
    x, y = _length(element.get("x")), _length(element.get("y"))
    if x is None or y is None:
        return ""
    field_width, field_height = _length(element.get("w")) or 0, _length(element.get("h")) or 0
    candidates = []
    for sibling in siblings:
        if _name(sibling) != "draw" or sibling.get("presence") in ("hidden", "invisible"):
            continue
        sx, sy = _length(sibling.get("x")), _length(sibling.get("y"))
        if sx is None or sy is None:
            continue
        label = _text(_child(sibling, "value"))
        if not label or len(label) > 160:
            continue
        width, height = _length(sibling.get("w")) or 0, _length(sibling.get("h")) or 0
        dx = max(sx - (x + field_width), 0, x - (sx + width))
        dy = max(sy - (y + field_height), 0, y - (sy + height))
        distance = math.hypot(dx, dy)
        if distance <= 20:
            candidates.append((distance, label))
    candidates.sort()
    if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]
                          and candidates[0][1] != candidates[1][1]):
        return ""
    return candidates[0][1]


def _items(element: ET.Element) -> tuple[str, ...]:
    items = _child(element, "items")
    return tuple((child.text or "") for child in items) if items is not None else ()


@dataclass(frozen=True)
class _Candidate:
    path: tuple[str, ...]
    field_id: str
    label: str
    checked_value: str | None = None
    unchecked_value: str | None = None
    choices: tuple[tuple[str, str], ...] = ()
    choice_kind: str = ""
    absolute: bool = False


def template_fields(template: ET.Element, fields: list[ExtractedField]) -> dict[str, dict]:
    candidates: dict[str, list[_Candidate]] = defaultdict(list)

    def walk(parent: ET.Element, path: tuple[str, ...]) -> None:
        siblings = list(parent)
        for element in siblings:
            kind = _name(element)
            if kind not in ("subform", "subformSet", "area", "pageSet", "pageArea", "field", "exclGroup"):
                continue
            name = element.get("name", "")
            if kind not in ("field", "exclGroup"):
                walk(element, path + ((name,) if name else ()))
                continue
            if not name:
                continue
            bind = _child(element, "bind")
            if bind is not None and bind.get("match") == "none":
                continue
            ref = bind.get("ref", "") if bind is not None else ""
            absolute = False
            target = path + (name,)
            if ref:
                match = re.fullmatch(r"\$(?:record|data)((?:\.[A-Za-z_][\w-]*(?:\[0\])?)+)", ref)
                if match is None:
                    continue
                target = tuple(part.removesuffix("[0]") for part in match.group(1).lstrip(".").split("."))
                absolute = True
            label = _caption(element) or _nearby_label(element, siblings)
            checked = unchecked = None
            choices: tuple[tuple[str, str], ...] = ()
            choice_kind = ""
            if kind == "field":
                ui = _child(element, "ui")
                if ui is not None and _child(ui, "checkButton") is not None:
                    items = _items(element)
                    if len(items) >= 2 and items[0] != items[1]:
                        checked, unchecked = items[:2]
                    elif not items:
                        checked, unchecked = "1", "0"
                elif ui is not None and _child(ui, "choiceList") is not None:
                    item_nodes = [item for item in element if _name(item) == "items"]
                    visible = [item for item in item_nodes if item.get("save") != "1"]
                    saved = [item for item in item_nodes if item.get("save") == "1"]
                    if len(visible) == 1 and len(saved) <= 1:
                        labels = tuple((child.text or "") for child in visible[0])
                        values = (tuple((child.text or "") for child in saved[0]) if saved else labels)
                        if len(labels) == len(values) and len(set(values)) == len(values):
                            choices = tuple(zip(labels, values))
                            choice_kind = "list"
            else:
                options = []
                option_fields = [option for option in element if _name(option) == "field"]
                for option in option_fields:
                    values = _items(option)
                    option_label = _caption(option)
                    if values and option_label:
                        options.append((option_label, values[0]))
                if (len(options) >= 2 and len(options) == len(option_fields)
                        and len({value for _, value in options}) == len(options)):
                    choices = tuple(options)
                    choice_kind = "radio"
            candidates[target[-1]].append(_Candidate(
                target, name, label, checked, unchecked, choices, choice_kind, absolute
            ))

    walk(template, ())
    results: dict[str, dict] = {}
    for field in fields:
        if field.name.startswith("@") or "/text()[" in field.source:
            continue
        path = tuple(re.sub(r"\[\d+\]$", "", part) for part in field.source.split("/")[2:])
        matching = []
        for candidate in candidates.get(field.name, ()):
            if candidate.absolute and path[-len(candidate.path):] != candidate.path:
                continue
            score = 0
            for left, right in zip(reversed(path), reversed(candidate.path)):
                if left != right:
                    break
                score += 1
            matching.append((score, candidate))
        if not matching:
            continue
        best = max(score for score, _ in matching)
        selected = [candidate for score, candidate in matching if score == best]
        if len(selected) != 1:
            continue
        candidate = selected[0]
        results[field.source] = {
            "label": candidate.label, "field_id": candidate.field_id,
            "checked_value": candidate.checked_value, "unchecked_value": candidate.unchecked_value,
            "choices": candidate.choices, "choice_kind": candidate.choice_kind,
        }
    return results
