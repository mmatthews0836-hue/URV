"""Read-only identification and metadata for FDA eSTAR PDFs."""

from dataclasses import dataclass
from pathlib import Path
import re
import xml.etree.ElementTree as ET


from input_limits import InputLimitError, MAX_FILE_BYTES, fromstring_xml
from pdf_processing import PdfDocument, PdfPasswordError
from pdf_structural_data import PdfStructuralData


@dataclass(frozen=True)
class EStarAttachment:
    key: str
    name: str
    description: str
    size: int | None


@dataclass(frozen=True)
class EStarInfo:
    version: str
    template: str
    completion: str
    title: str
    attachments: tuple[EStarAttachment, ...]
    application_id_texts: tuple[str, ...] = ()


def read_estar_attachment_pdf(path: Path, attachment: EStarAttachment) -> bytes:
    """Read an embedded PDF without modifying the source document."""
    if Path(attachment.name).suffix.casefold() != ".pdf":
        raise ValueError("Only embedded PDF attachments can currently be opened in URV.")
    with PdfStructuralData(path) as source:
        current = next((item for item in source.attachments() if item.key == attachment.key), None)
        if current is None or current.name != attachment.name:
            raise ValueError("The attachment has changed. Refresh the application and try again.")
        if attachment.size is not None and current.size != attachment.size:
            raise ValueError("The attachment has changed. Refresh the application and try again.")
        if current.size is not None and current.size > MAX_FILE_BYTES:
            raise InputLimitError("The attachment exceeds the supported viewing size limit.")
        data = source.read_attachment(current.key)
    if not data:
        raise ValueError("The attachment is empty.")
    try:
        with PdfDocument(data) as document:
            if document.page_count == 0:
                raise ValueError("The attachment PDF contains no pages.")
    except PdfPasswordError as error:
        raise ValueError("The attachment is password-protected.") from error
    except InputLimitError as error:
        raise InputLimitError("The attachment exceeds the supported page-count limit.") from error
    return data




def _child(parent: ET.Element, name: str) -> ET.Element | None:
    return next((element for element in parent if element.tag.rsplit("}", 1)[-1] == name), None)


def _value(parent: ET.Element | None, *names: str) -> str:
    for name in names:
        if parent is None:
            return ""
        parent = _child(parent, name)
    return (parent.text or "").strip() if parent is not None else ""


def inspect_estar(document: PdfStructuralData | Path | bytes) -> EStarInfo | None:
    if not isinstance(document, PdfStructuralData):
        with PdfStructuralData(document) as opened:
            return inspect_estar(opened)
    title = (document.title or "").casefold()
    if "electronic submission template and resource" not in " ".join(title.split()):
        return None
    stream = document.xfa_packet("datasets")
    if stream is None:
        if document.is_xfa:
            raise ValueError("eSTAR XFA datasets are unavailable.")
        return None
    data = fromstring_xml(stream)
    dataset = next((element for element in data.iter()
                    if element.tag.rsplit("}", 1)[-1] == "data"), None)
    root = _child(dataset, "root") if dataset is not None else None
    if root is None or any(_child(root, name) is None for name in (
        "ApplicationType", "Version", "AttachmentManifest", "CompletionCheck",
    )):
        return None
    version = _value(root, "Version")
    early = _child(root, "SubmissionCharacteristics") is not None
    performance = _child(root, "PerformanceTesting")
    ivd = performance is not None and _child(performance, "AnalyticalPerformance") is not None
    template = ("PreSTAR" if early else "IVD eSTAR" if ivd else
                "nIVD eSTAR" if _child(root, "MarketingHistory") is not None else "eSTAR")
    status = {"1": "Reported complete", "0": "Reported incomplete"}.get(
        _value(root, "CompletionCheck"), "Unknown"
    )
    application = _child(root, "ApplicationType")
    category = _value(application, "USA", "ATRadioButton105" if early else "ATRadioButton110")
    subtype = _value(application, "ApplicationSubType", "ATRadioButton130")
    event_title = "eSTAR submission"
    fda = _value(application, "ATRadioButton100") == "1"
    if version == "3.01" and early and fda:
        event_title = {
            "1": "513(g) Request", "2": "Pre-Sub Written Feedback",
            "10": "Pre-Sub Meeting Package", "11": "Informational Meeting",
            "12": "PMA Day 100 Meeting", "14": "Submission Issue Request",
            "15": "Initial IDE", "16": "IDE Change",
        }.get(category, "PreSTAR submission")
    elif version == "7.01" and not early and fda:
        event_title = {"1": "510(k)", "2": "De Novo", "3": "PMA"}.get(category, "eSTAR submission")
        if subtype == "1" and event_title != "eSTAR submission":
            event_title = "Initial " + event_title
    if fda and subtype == "3" and ((version == "3.01" and early) or (version == "7.01" and not early)):
        event_title = "Additional Information Response"
    application_id_texts = ()
    if fda and ((version == "3.01" and early) or (version == "7.01" and not early)):
        application_id_texts = tuple(value for value in (
            _value(application, "ApplicationSubType", "ATTextField135"),
            _value(root, "IndicationsForUse", "SubandDevice", "IUTextField120") if version == "7.01" else "",
        ) if value)
    attachments = tuple(
        EStarAttachment(item.key, item.name, item.description, item.size)
        for item in document.attachments()
    )
    return EStarInfo(version, template, status, event_title, attachments, application_id_texts)


