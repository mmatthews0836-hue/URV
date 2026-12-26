"""Serialize submission models for application-search workers."""

from dataclasses import asdict
from pathlib import Path

from submission_model import (
    DocumentNode, NodeMetadata, SectionNode, SubmissionModel, SubmissionNode,
    SubmissionSequence, SubmissionMetadata, SubmissionApplicationMetadata,
)


def snapshot_application(application: SubmissionModel) -> dict:
    """Capture the loaded structure for an isolated worker process."""
    def node_data(node: SubmissionNode) -> dict:
        if isinstance(node, SectionNode):
            return {
                "type": "section", "label": node.label,
                "title": node.xml_title, "attributes": node.metadata.attributes,
                "children": [node_data(child) for child in node.children],
            }
        return {
            "type": "document", "title": node.title,
            "path": str(node.document_path) if node.document_path else None,
            "has_reference": node.has_reference, "path_error": node.path_error,
            "attributes": node.metadata.attributes, "operation": node.metadata.operation,
            "source": str(node.source_path) if node.source_path else None,
            "source_context": node.source_context,
        }

    return {
        "root": str(application.folder_path), "name": application.display_name,
        "identifier": application.identifier,
        "workspace_description": application.workspace_description,
        "application_numbers": [
            asdict(item) for item in (application.metadata.applications if application.metadata else [])
        ],
        "sequences": [
            {"number": seq.number, "folder": str(seq.folder_path),
             "format_version": seq.format_version,
             "metadata": [asdict(item) for item in (seq.metadata.applications if seq.metadata else [])],
             "nodes": [node_data(node) for node in seq.nodes]}
            for seq in application.sequences
        ],
    }


def application_from_snapshot(snapshot: dict) -> SubmissionModel:
    def node_from_data(data: dict) -> SubmissionNode:
        metadata = NodeMetadata(data["attributes"], data.get("operation"))
        if data["type"] == "section":
            return SectionNode(data["label"], metadata,
                               [node_from_data(child) for child in data["children"]],
                               data["title"])
        if data["type"] != "document":
            raise ValueError("Unknown application item type")
        return DocumentNode(
            data["title"], Path(data["path"]) if data["path"] else None,
            data["has_reference"], data["path_error"], metadata,
            source_context=[(label, attributes) for label, attributes in data["source_context"]]
            if data.get("source_context") is not None else None,
            source_path=Path(data["source"]) if data["source"] else None,
        )

    return SubmissionModel(
        Path(snapshot["root"]), snapshot["name"], snapshot["identifier"],
        [SubmissionSequence(seq["number"], Path(seq["folder"]),
                            [node_from_data(node) for node in seq["nodes"]],
                            SubmissionMetadata(applications=[
                                SubmissionApplicationMetadata(**item)
                                for item in seq.get("metadata", [])
                            ]), format_version=seq.get("format_version", "3.2.2"))
         for seq in snapshot["sequences"]],
        SubmissionMetadata(applications=[
            SubmissionApplicationMetadata(**item)
            for item in snapshot.get("application_numbers", [])
        ]),
        workspace_description=snapshot.get("workspace_description", ""),
    )
