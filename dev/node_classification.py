"""UI-independent classification of Navigator records."""

from dataclasses import dataclass
from enum import Enum, auto
from pathlib import PureWindowsPath
import re


class NodeType(Enum):
    ECTD_FOLDER = auto()
    FOLDER = auto()
    PLANNED_FOLDER = auto()
    ESTAR_FOLDER = auto()
    PDF = auto()
    XML = auto()
    SPL = auto()
    EMAIL = auto()
    WORD = auto()
    EXCEL = auto()
    POWERPOINT = auto()
    IMAGE = auto()
    ZIP = auto()
    UNKNOWN = auto()


@dataclass(frozen=True)
class NavigatorNode:
    name: str = ""
    is_folder: bool = False
    sequence_number: str | None = None
    ectd_sections: tuple[str, ...] = ()
    file_format: str = ""
    is_planned: bool = False
    is_ectd_sequence: bool = False


_EXTENSION_TYPES = {
    extension: node_type
    for node_type, extensions in (
        (NodeType.PDF, (".pdf",)),
        (NodeType.XML, (".xml",)),
        (NodeType.EMAIL, (".msg", ".eml")),
        (NodeType.WORD, (".doc", ".docx")),
        (NodeType.EXCEL, (".xls", ".xlsx")),
        (NodeType.POWERPOINT, (".ppt", ".pptx")),
        (NodeType.IMAGE, (".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff")),
        (NodeType.ZIP, (".zip",)),
    )
    for extension in extensions
}

_FORMAT_TYPES = {
    "pdf": NodeType.PDF, "xml": NodeType.XML, "email": NodeType.EMAIL,
    "microsoft word": NodeType.WORD, "microsoft excel": NodeType.EXCEL,
    "powerpoint": NodeType.POWERPOINT, "zip archive": NodeType.ZIP,
    "image": NodeType.IMAGE, "folder": NodeType.FOLDER,
}


def classifyNode(node: NavigatorNode) -> NodeType:
    if node.is_folder:
        if node.file_format.strip().casefold() == "estar":
            return NodeType.ESTAR_FOLDER
        if node.is_planned:
            return NodeType.PLANNED_FOLDER
        # Only parsed sequence/module context identifies eCTD folders. XML
        # sections below a module inherit its origin, including regional and
        # study-specific names. Arbitrary disk folders named m1/0000 do not.
        if node.is_ectd_sequence or (node.sequence_number is not None and re.fullmatch(
            r"[0-9]{4}", node.sequence_number
        )):
            return NodeType.ECTD_FOLDER
        if node.ectd_sections and re.fullmatch(
            r"m[1-5](?:-.*)?", node.ectd_sections[0], re.IGNORECASE
        ):
            return NodeType.ECTD_FOLDER
        return NodeType.FOLDER
    if node.file_format.strip().casefold() == "spl document":
        return NodeType.SPL
    extension = PureWindowsPath(node.name).suffix.casefold()
    if extension:
        return _EXTENSION_TYPES.get(extension, NodeType.UNKNOWN)
    file_format = node.file_format.strip().casefold()
    return _FORMAT_TYPES.get(
        file_format, _EXTENSION_TYPES.get("." + file_format.lstrip("."), NodeType.UNKNOWN)
    )
