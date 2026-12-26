"""Read-only comparison of indexed sequence inventories."""

from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path
from threading import Event
from typing import Iterable, Optional

from file_security import atomic_export, local_path
from hidden_records import HiddenVisibility
from submission_model import DocumentNode, SectionNode, SubmissionModel, SubmissionNode, SubmissionSequence

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SequenceComparison:
    current: str
    previous: str
    added: tuple[str, ...]
    modified: tuple[str, ...]
    removed: tuple[str, ...]
    unchanged: tuple[str, ...]
    unverified: tuple[str, ...]
    warnings: tuple[str, ...]


def previous_sequence(application: SubmissionModel, current: SubmissionSequence) -> Optional[SubmissionSequence]:
    sequences = sorted(application.sequences, key=lambda sequence: int(sequence.number))
    for index, sequence in enumerate(sequences):
        if sequence is current:
            return sequences[index - 1] if index else None
    return None


def _inventory(application: SubmissionModel, sequence: SubmissionSequence,
               warnings: list[str], visibility: Optional[HiddenVisibility] = None,
               excluded: Optional[set[str]] = None) -> dict[str, tuple[str, Path]]:
    root = local_path(application.folder_path)
    folders = [local_path(item.folder_path) for item in application.sequences]
    inventory: dict[str, tuple[str, Path]] = {}

    def collect(nodes: list[SubmissionNode], context: list) -> None:
        for node in nodes:
            if isinstance(node, SectionNode):
                collect(node.children, context + [(node.label, node.metadata.attributes)])
                continue
            if not isinstance(node, DocumentNode):
                continue
            hidden = visibility is not None and visibility.document_hidden(node, sequence.number, context)
            if node.document_path is None or node.path_error:
                if hidden:
                    continue
                warnings.append("Sequence {}: {} has no usable document reference{}.".format(
                    sequence.number, node.title,
                    " ({})".format(node.path_error) if node.path_error else "",
                ))
                continue
            path = local_path(node.document_path)
            if not path.is_relative_to(root):
                raise ValueError("An indexed document resolves outside the application.")
            matching = [folder for folder in folders if path.is_relative_to(folder)]
            if len(matching) != 1 or path == matching[0]:
                warnings.append("Sequence {}: {} is not inside a loaded sequence folder.".format(
                    sequence.number, node.title))
                continue
            relative = path.relative_to(matching[0]).as_posix()
            key = relative.casefold()
            if hidden:
                if excluded is not None:
                    excluded.add(key)
                continue
            prior = inventory.get(key)
            if prior is not None and prior[1] != path:
                raise ValueError("Sequence {} has ambiguous indexed path: {}".format(sequence.number, relative))
            inventory[key] = (relative, path)

    collect(sequence.nodes, [])
    return inventory


def _signature(path: Path, cancelled: Event) -> tuple[int, int, str]:
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while True:
            if cancelled.is_set():
                raise InterruptedError("Sequence comparison cancelled.")
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("File changed while being compared.")
    return after.st_size, after.st_mtime_ns, digest.hexdigest()


def compare_file_inventories(
    previous: dict[str, tuple[str, Path]], current: dict[str, tuple[str, Path]],
    cancelled: Optional[Event] = None,
) -> tuple[list[str], list[str], list[str], list[str], list[str], list[str]]:
    """Compare path-keyed inventories; unavailable comparisons are never called unchanged."""
    cancelled = cancelled or Event()
    added: list[str] = []
    modified: list[str] = []
    removed: list[str] = []
    unchanged: list[str] = []
    unverified: list[str] = []
    warnings: list[str] = []
    for key in sorted(previous.keys() | current.keys()):
        if cancelled.is_set():
            raise InterruptedError("Sequence comparison cancelled.")
        if key not in previous or key not in current:
            entry = current[key] if key in current else previous[key]
            (added if key in current else removed).append(entry[0])
            if not entry[1].is_file():
                warnings.append("{}: indexed file is unavailable.".format(entry[0]))
            continue
        name, current_path = current[key]
        previous_path = previous[key][1]
        try:
            old_stat = previous_path.stat()
            new_stat = current_path.stat()
            if not previous_path.is_file() or not current_path.is_file():
                raise OSError("Indexed path is not a regular file.")
            if old_stat.st_size != new_stat.st_size:
                modified.append(name)
                continue
            try:
                old = _signature(previous_path, cancelled)
                new = _signature(current_path, cancelled)
            except OSError as error:
                if isinstance(error, InterruptedError):
                    raise
                old_stat = previous_path.stat()
                new_stat = current_path.stat()
                warnings.append("{}: SHA-256 unavailable; size and modification time used.".format(name))
                logger.warning("Unable to hash an indexed comparison document: %s", type(error).__name__)
                if (old_stat.st_size, old_stat.st_mtime_ns) != (new_stat.st_size, new_stat.st_mtime_ns):
                    modified.append(name)
                else:
                    unverified.append(name)
                continue
            (unchanged if old[0] == new[0] and old[2] == new[2] else modified).append(name)
        except (OSError, ValueError) as error:
            if isinstance(error, InterruptedError):
                raise
            unverified.append(name)
            warnings.append("{}: could not compare ({})".format(name, error))
    return added, modified, removed, unchanged, unverified, warnings


def compare_sequences(application: SubmissionModel, previous: SubmissionSequence,
                      current: SubmissionSequence, cancelled: Optional[Event] = None,
                      visibility: Optional[HiddenVisibility] = None) -> SequenceComparison:
    warnings: list[str] = []
    excluded: set[str] = set()
    if visibility and visibility.records:
        warnings.append("Hidden records and their corresponding comparison paths are excluded.")
        if previous.number in visibility.sequences or current.number in visibility.sequences:
            warnings.append("A selected sequence is hidden; comparison is unavailable.")
            return SequenceComparison(current.number, previous.number, (), (), (), (), (), tuple(warnings))
    old = _inventory(application, previous, warnings, visibility, excluded)
    new = _inventory(application, current, warnings, visibility, excluded)
    for key in excluded:
        old.pop(key, None)
        new.pop(key, None)
    added, modified, removed, unchanged, unverified, file_warnings = compare_file_inventories(
        old, new, cancelled)
    return SequenceComparison(current.number, previous.number, tuple(added), tuple(modified),
                              tuple(removed), tuple(unchanged), tuple(unverified),
                              tuple(warnings + file_warnings))


def format_sequence_comparison(report: SequenceComparison) -> str:
    lines = [
        "Sequence Comparison", "Current Sequence: " + report.current,
        "Previous Sequence: " + report.previous, "",
        "Indexed documents in each sequence are compared by relative path; "
        "this is not a lifecycle or cumulative current-view comparison.", "",
        "Summary", "Added Documents: {}".format(len(report.added)),
        "Modified Documents: {}".format(len(report.modified)),
        "Removed Documents: {}".format(len(report.removed)),
        "Unchanged Documents: {}".format(len(report.unchanged)),
        "Unverified Documents: {}".format(len(report.unverified)),
    ]
    for title, prefix, paths in (
        ("Added Documents", "+", report.added),
        ("Modified Documents", "~", report.modified),
        ("Removed Documents", "-", report.removed),
        ("Unverified Documents", "?", report.unverified),
    ):
        lines.extend(("", title))
        lines.extend("{} {}".format(prefix, path) for path in paths)
        if not paths:
            lines.append("None")
    if report.warnings:
        lines.extend(("", "Warnings"))
        lines.extend("- " + warning for warning in report.warnings)
    return "\n".join(lines) + "\n"


def export_sequence_comparison(report: SequenceComparison, path: Path, file_format: str,
                               protected_roots: Iterable[Path] = ()) -> None:
    from html import escape
    text = format_sequence_comparison(report)
    if file_format == "html":
        text = '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Sequence Comparison</title></head><body><pre>' + escape(text) + "</pre></body></html>\n"
    elif file_format != "txt":
        raise ValueError("Unsupported sequence comparison export format.")
    with atomic_export(path, protected_roots) as temporary:
        temporary.write_text(text, encoding="utf-8")
