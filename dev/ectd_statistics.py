"""Statistics and sequence comparisons for parsed eCTD applications."""

from collections import Counter
from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Dict, List, Set, Tuple

from ectd_index import Application, IndexNode, Leaf, Section, Sequence


@dataclass
class SequenceStatistics:
    """Document and section counts for one sequence."""

    sequence_number: str
    document_count: int
    documents_by_module: Dict[str, int]
    documents_by_file_type: Dict[str, int]
    section_count: int


@dataclass
class SequenceComparison:
    """Documents present in only one of a pair of sequences."""

    first_sequence_number: str
    second_sequence_number: str
    unique_to_first: List[Leaf]
    unique_to_second: List[Leaf]


def _collect_counts(
    nodes: List[IndexNode],
    modules: Counter,
    file_types: Counter,
    inherited_module: str = "other",
) -> Tuple[int, int]:
    documents = 0
    sections = 0
    for node in nodes:
        if isinstance(node, Leaf):
            documents += 1
            href_path = PurePosixPath((node.href or "").replace("\\", "/"))
            parts = href_path.parts
            href_module = parts[0].casefold() if parts else ""
            module = (
                href_module
                if href_module in {"m1", "m2", "m3", "m4", "m5"}
                else inherited_module
            )
            file_type = href_path.suffix.casefold() or "(no extension)"
            modules[module] += 1
            file_types[file_type] += 1
        else:
            sections += 1
            section_module = re.match(r"^(m[1-5])(?:-|$)", node.name.casefold())
            current_module = (
                section_module.group(1) if section_module else inherited_module
            )
            child_documents, child_sections = _collect_counts(
                node.children, modules, file_types, current_module
            )
            documents += child_documents
            sections += child_sections
    return documents, sections


def calculate_sequence_statistics(sequence: Sequence) -> SequenceStatistics:
    """Calculate total documents, per-module and file-type counts, and sections."""
    modules: Counter = Counter()
    file_types: Counter = Counter()
    document_count, section_count = _collect_counts(
        sequence.sections, modules, file_types
    )
    return SequenceStatistics(
        sequence_number=sequence.sequence_number,
        document_count=document_count,
        documents_by_module=dict(sorted(modules.items())),
        documents_by_file_type=dict(sorted(file_types.items())),
        section_count=section_count,
    )


def _collect_leaves(nodes: List[IndexNode]) -> List[Leaf]:
    leaves: List[Leaf] = []
    for node in nodes:
        if isinstance(node, Leaf):
            leaves.append(node)
        else:
            leaves.extend(_collect_leaves(node.children))
    return leaves


def _identity(leaf: Leaf) -> Tuple[str, str]:
    return leaf.href or "", leaf.title


def compare_sequences(first: Sequence, second: Sequence) -> SequenceComparison:
    """Find documents unique to each sequence by the combined href and title."""
    first_leaves = _collect_leaves(first.sections)
    second_leaves = _collect_leaves(second.sections)
    second_identities: Set[Tuple[str, str]] = {
        _identity(leaf) for leaf in second_leaves
    }
    first_identities: Set[Tuple[str, str]] = {
        _identity(leaf) for leaf in first_leaves
    }

    return SequenceComparison(
        first_sequence_number=first.sequence_number,
        second_sequence_number=second.sequence_number,
        unique_to_first=[
            leaf for leaf in first_leaves if _identity(leaf) not in second_identities
        ],
        unique_to_second=[
            leaf for leaf in second_leaves if _identity(leaf) not in first_identities
        ],
    )


def create_application_summary_report(application: Application) -> str:
    """Create a readable report with per-sequence eCTD statistics."""
    lines = ["Application: {}".format(application.root)]
    for sequence in application.sequences:
        stats = calculate_sequence_statistics(sequence)
        lines.extend(
            [
                "",
                "Sequence {}:".format(stats.sequence_number),
                "  Total documents: {}".format(stats.document_count),
                "  Total sections: {}".format(stats.section_count),
                "  Documents by module:",
            ]
        )
        if stats.documents_by_module:
            lines.extend(
                "    {}: {}".format(module, count)
                for module, count in stats.documents_by_module.items()
            )
        else:
            lines.append("    (none)")
        lines.append("  Documents by file type:")
        if stats.documents_by_file_type:
            lines.extend(
                "    {}: {}".format(file_type, count)
                for file_type, count in stats.documents_by_file_type.items()
            )
        else:
            lines.append("    (none)")
    return "\n".join(lines)
