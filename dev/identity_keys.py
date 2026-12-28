"""Stable identity-key helpers for products, applications, and records.

These helpers do not read window state and do not import desktop_app.
"""

import logging
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from correspondence import RegulatoryMetadataStore
from file_security import local_path
from identity_registry import IdentityKind, IdentityRegistry, IdentityRegistryError
from submission_model import SectionNode, SubmissionModel, SubmissionNode

logger = logging.getLogger(__name__)


def _identity_path_key(path: Path) -> str:
    return "path-sha256:" + RegulatoryMetadataStore._identity(path)


def _identity_record_path_key(application_path: Path, record_path: Path) -> str:
    return _identity_record_key(RegulatoryMetadataStore._identity(application_path), record_path)


def _identity_record_key(application_hash: str, record_path: Path) -> str:
    return "record-path-sha256:{}:{}".format(application_hash, RegulatoryMetadataStore._identity(record_path))


def _identity_model_keys(
    models: Iterable[SubmissionModel], *, include_products: bool,
) -> Dict[IdentityKind, List[str]]:
    models = list(models)
    linked = {str(local_path(path)).casefold() for model in models for path in model.ectd_sources}
    keys: Dict[IdentityKind, List[str]] = {"products": [], "applications": [], "records": []}
    for model in models:
        if include_products and (model.workspace_product or str(local_path(model.folder_path)).casefold() not in linked):
            keys["products"].append(_identity_path_key(model.folder_path))
        if not model.workspace_product:
            keys["applications"].append(_identity_path_key(model.folder_path))
        keys["applications"].extend(_identity_path_key(path) for path in model.ectd_sources)
        application_hash = RegulatoryMetadataStore._identity(model.folder_path)

        def visit(nodes: List[SubmissionNode]) -> None:
            for node in nodes:
                if isinstance(node, SectionNode):
                    visit(node.children)
                elif node.has_reference and node.document_path is not None and not node.path_error:
                    keys["records"].append(_identity_record_key(application_hash, node.document_path))

        for sequence in model.sequences:
            keys["records"].append("sequence:{}:{}".format(application_hash, sequence.number))
            visit(sequence.nodes)
    return keys


def _register_identity_keys(
    registry: Optional[IdentityRegistry], keys: Dict[IdentityKind, List[str]],
) -> None:
    if registry is None:
        return
    try:
        registry.ensure_identities(keys)
    except IdentityRegistryError:
        logger.error("Unable to persist stable identities; existing application behavior is unchanged.",
                     extra={"identity_event": "unavailable"})
