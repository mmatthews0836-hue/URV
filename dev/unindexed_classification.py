"""Region-agnostic classification of indexed and unindexed eCTD content."""

from pathlib import Path
from typing import Iterable, Optional, Set
import xml.etree.ElementTree as ET

from ectd_index import Leaf, Section
from file_security import local_path, relative_reference
from input_limits import InputLimitError, parse_xml
from regional_adapters import (
    RegionalAdapterRegistry, default_regional_adapter_registry,
    find_sequence_regional_xmls, parse_regional_toc_nodes,
)
from submission_model import DocumentNode, SectionNode


def _walk_submission_nodes(nodes):
    for node in nodes:
        if isinstance(node, SectionNode):
            yield from _walk_submission_nodes(node.children)
        elif isinstance(node, DocumentNode):
            yield node


def _walk_toc_nodes(nodes):
    for node in nodes:
        if isinstance(node, Section):
            yield from _walk_toc_nodes(node.children)
        elif isinstance(node, Leaf):
            yield node


def regional_document_paths(
    sequence_root: Path,
    nodes,
    registry: Optional[RegionalAdapterRegistry] = None,
) -> Set[Path]:
    """Return document paths referenced by recognized regional TOC leaves.

    Only regional XML files referenced by loaded sequence nodes and recognized
    with an available registered adapter are parsed. Unsupported or
    unrecognized regional formats are not treated as indexed.
    """
    registry = registry or default_regional_adapter_registry()
    root = local_path(Path(sequence_root))
    indexed: Set[Path] = set()
    try:
        references = find_sequence_regional_xmls(nodes, registry)
    except (OSError, ValueError, RuntimeError):
        return indexed
    for reference in references:
        try:
            if not reference.path.is_relative_to(root):
                continue
            xml_root = parse_xml(reference.path).getroot()
            toc_nodes = parse_regional_toc_nodes(
                xml_root, source_path=reference.path, adapter=reference.adapter,
            )
        except (OSError, ValueError, RuntimeError, ET.ParseError, InputLimitError):
            continue
        for leaf in _walk_toc_nodes(toc_nodes):
            href = (leaf.href or "").strip()
            if not href:
                continue
            try:
                target = relative_reference(reference.path.parent, href, root)
            except (OSError, ValueError):
                continue
            if target.is_file():
                indexed.add(target)
    return indexed


def indexed_document_paths(
    sequences, registry: Optional[RegionalAdapterRegistry] = None,
) -> Set[Path]:
    """Collect physical document paths indexed by submission or regional XML."""
    indexed: Set[Path] = set()
    for sequence in sequences:
        for node in _walk_submission_nodes(sequence.nodes):
            if node.document_path is None:
                continue
            try:
                indexed.add(local_path(node.document_path))
            except (OSError, ValueError):
                continue
        indexed.update(regional_document_paths(
            sequence.folder_path, sequence.nodes, registry,
        ))
    return indexed


def prune_unindexed_paths(paths: Iterable[Path], *, is_folder) -> Set[Path]:
    """Keep unindexed items, and folders only when they contain retained files.

    Empty folders, indexed-only folders and indexed-only subfolder chains are
    removed. Parent folders of retained files are kept so the original folder
    hierarchy stays navigable.
    """
    folders: Set[Path] = set()
    retained: Set[Path] = set()
    for path in paths:
        if is_folder(path):
            folders.add(path)
        else:
            retained.add(path)
    for path in tuple(retained):
        parent = path.parent
        while parent in folders:
            retained.add(parent)
            parent = parent.parent
    return retained
