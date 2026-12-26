"""Read a small overview from a CDISC Define-XML document."""

from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import io
import logging
from pathlib import Path
from threading import RLock
from typing import Optional, Tuple
from urllib.parse import unquote
import xml.etree.ElementTree as ET
from input_limits import checked_file, iterparse_xml, MAX_TEXT_BYTES

logger = logging.getLogger(__name__)
_cache_lock = RLock()

ODM = "{http://www.cdisc.org/ns/odm/v1.3}"
DEFINE_NAMESPACES = (
    "http://www.cdisc.org/ns/def/v1.0",
    "http://www.cdisc.org/ns/def/v2.0",
    "http://www.cdisc.org/ns/def/v2.1",
)


@dataclass(frozen=True)
class DefineDocument:
    title: str
    href: str
    page: str = ""


@dataclass(frozen=True)
class DefineVariable:
    name: str
    label: str = ""
    data_type: str = ""
    length: str = ""
    significant_digits: str = ""
    codelist: str = ""
    origin: str = ""
    method: str = ""
    comment: str = ""


@dataclass(frozen=True)
class DefineDataset:
    name: str
    label: str
    domain: str = ""
    dataset_class: str = ""
    structure: str = ""
    variables: Tuple[str, ...] = ()
    file_reference: str = ""
    purpose: str = ""
    keys: Tuple[str, ...] = ()
    variable_details: Tuple[DefineVariable, ...] = ()
    documents: Tuple[DefineDocument, ...] = ()
    standards: Tuple[str, ...] = ()


@dataclass(frozen=True)
class DefineMetadata:
    versions: Tuple[str, ...]
    study_names: Tuple[str, ...]
    dataset_count: Optional[int]
    datasets: Tuple[DefineDataset, ...]
    documents: Tuple[DefineDocument, ...] = ()


def read_define_metadata(path: Path | bytes) -> DefineMetadata:
    if isinstance(path, bytes):
        if len(path) > MAX_TEXT_BYTES:
            raise ValueError("Define-XML exceeds the safe processing size limit.")
        return _add_details(path, _read_overview(path))
    path = checked_file(path, MAX_TEXT_BYTES)
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    with _cache_lock:
        return _read_cached(path, stat.st_mtime_ns, stat.st_size, digest.digest())


@lru_cache(maxsize=16)
def _read_cached(path: Path, _mtime: int, _size: int, _digest: bytes) -> DefineMetadata:
    metadata = _read_overview(path)
    return _add_details(path, metadata)


def _read_overview(path: Path | bytes) -> DefineMetadata:
    source_label = path if isinstance(path, Path) else "(contained record)"
    versions: list[str] = []
    study_names: list[str] = []
    datasets: list[DefineDataset] = []
    has_metadata = False
    stack: list[str] = []
    dataset_name = ""
    dataset_label = ""
    domain = ""
    dataset_class = ""
    structure = ""
    item_refs: list[str] = []
    item_names: dict[str, str] = {}
    leaves: dict[str, str] = {}
    archive_id = ""
    pending: list[tuple[str, str, str, str, str, tuple[str, ...], str]] = []
    label_priority = 0
    elements: list[ET.Element] = []
    group_path = [ODM + "ODM", ODM + "Study", ODM + "MetaDataVersion", ODM + "ItemGroupDef"]
    label_path = group_path + [ODM + "Description", ODM + "TranslatedText"]
    with (io.BytesIO(path) if isinstance(path, bytes) else path.open("rb")) as source:
        for event, element in iterparse_xml(source, events=("start", "end")):
            if event == "start":
                stack.append(element.tag)
                elements.append(element)
                if len(stack) == 1 and element.tag != ODM + "ODM":
                    raise ValueError("The document is not a CDISC ODM document.")
                if stack == [ODM + "ODM", ODM + "Study", ODM + "MetaDataVersion"]:
                    has_metadata = True
                    item_names = {}
                    leaves = {}
                    pending = []
                    for namespace in DEFINE_NAMESPACES:
                        version = element.get("{" + namespace + "}DefineVersion", "").strip()
                        if version and version not in versions:
                            versions.append(version)
                elif stack == group_path:
                    dataset_name = element.get("Name", "").strip()
                    if not dataset_name:
                        logger.warning("Dataset has no name in %s", source_label)
                    dataset_label = ""
                    domain = element.get("Domain", "").strip()
                    dataset_class = next((element.get("{" + ns + "}Class", "").strip()
                                          for ns in DEFINE_NAMESPACES
                                          if element.get("{" + ns + "}Class", "").strip()), "")
                    structure = next((element.get("{" + ns + "}Structure", "").strip()
                                      for ns in DEFINE_NAMESPACES
                                      if element.get("{" + ns + "}Structure", "").strip()), "")
                    item_refs = []
                    archive_id = next((element.get("{" + ns + "}ArchiveLocationID", "").strip()
                                       for ns in DEFINE_NAMESPACES
                                       if element.get("{" + ns + "}ArchiveLocationID", "").strip()), "")
                    label_priority = 0
                elif stack == group_path + [ODM + "ItemRef"]:
                    reference = element.get("ItemOID", "").strip()
                    if reference:
                        item_refs.append(reference)
                elif (len(stack) == len(group_path) + 1 and stack[:-1] == group_path
                      and element.tag in {"{" + ns + "}Class" for ns in DEFINE_NAMESPACES}):
                    dataset_class = element.get("Name", "").strip() or dataset_class
                elif (len(stack) >= 4
                      and stack[:3] == [ODM + "ODM", ODM + "Study", ODM + "MetaDataVersion"]
                      and element.tag in {"{" + ns + "}leaf" for ns in DEFINE_NAMESPACES}):
                    leaf_id = element.get("ID", "").strip()
                    href = element.get("{http://www.w3.org/1999/xlink}href", "").strip()
                    if leaf_id and href:
                        if leaf_id in leaves and leaves[leaf_id] != href:
                            logger.warning("Ambiguous dataset file reference %s in %s", leaf_id, source_label)
                            leaves[leaf_id] = ""
                        elif leaf_id not in leaves:
                            leaves[leaf_id] = href
                elif stack == [ODM + "ODM", ODM + "Study", ODM + "MetaDataVersion", ODM + "ItemDef"]:
                    oid = element.get("OID", "").strip()
                    name = element.get("Name", "").strip()
                    if oid and name:
                        if oid in item_names and item_names[oid] != name:
                            logger.warning("Ambiguous variable reference %s in %s", oid, source_label)
                            item_names[oid] = ""
                        elif oid not in item_names:
                            item_names[oid] = name
            else:
                if stack == [ODM + "ODM", ODM + "Study", ODM + "GlobalVariables", ODM + "StudyName"]:
                    name = (element.text or "").strip()
                    if name and name not in study_names:
                        study_names.append(name)
                elif stack == label_path:
                    text = "".join(element.itertext()).strip()
                    language = element.get("{http://www.w3.org/XML/1998/namespace}lang", "").casefold()
                    priority = 3 if language == "en" or language.startswith("en-") else (2 if not language else 1)
                    if text and priority > label_priority:
                        dataset_label = text
                        label_priority = priority
                elif stack == group_path:
                    pending.append((dataset_name, dataset_label, domain, dataset_class,
                                    structure, tuple(item_refs), archive_id))
                elif stack == [ODM + "ODM", ODM + "Study", ODM + "MetaDataVersion"]:
                    for name, label, dataset_domain, group_class, group_structure, refs, archive in pending:
                        variables = []
                        for ref in refs:
                            variable = item_names.get(ref, "")
                            if variable:
                                variables.append(variable)
                            else:
                                logger.warning("Unable to resolve variable %s in %s", ref, source_label)
                        datasets.append(DefineDataset(name, label, dataset_domain,
                                                      group_class, group_structure, tuple(variables),
                                                      leaves.get(archive, "")))
                stack.pop()
                element.clear()
                elements.pop()
                if elements:
                    elements[-1].remove(element)
    return DefineMetadata(tuple(versions), tuple(study_names),
                          len(datasets) if has_metadata else None, tuple(datasets))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _attribute(element: ET.Element, name: str) -> str:
    return next((value.strip() for key, value in element.attrib.items()
                 if _local(key) == name and value.strip()), "")


def _description(element: ET.Element) -> str:
    for child in element:
        if _local(child.tag) == "Description":
            texts = [node for node in child.iter() if _local(node.tag) == "TranslatedText"]
            if texts:
                preferred = next((node for node in texts
                                  if node.get("{http://www.w3.org/XML/1998/namespace}lang", "")
                                  .casefold().startswith("en")), texts[0])
                return "".join(preferred.itertext()).strip()
    return ""


def _document_refs(element: ET.Element) -> list[tuple[str, str]]:
    refs = []
    for node in element.iter():
        if _local(node.tag) == "DocumentRef":
            leaf = _attribute(node, "leafID")
            page = next((_attribute(n, "PageRefs") for n in node.iter()
                         if _local(n.tag) == "PDFPageRef" and _attribute(n, "PageRefs")), "")
            if leaf:
                refs.append((leaf, page))
    return refs


def _add_details(path: Path | bytes, overview: DefineMetadata) -> DefineMetadata:
    source_label = path if isinstance(path, Path) else "(contained record)"
    all_datasets = []
    all_documents = []
    stack: list[ET.Element] = []
    groups: list[ET.Element] = []
    items: dict[str, Optional[ET.Element]] = {}
    codelists: dict[str, str] = {}
    methods: dict[str, Optional[ET.Element]] = {}
    comments: dict[str, Optional[ET.Element]] = {}
    leaves: dict[str, DefineDocument] = {}
    associated: list[tuple[str, str]] = []
    standards: dict[str, str] = {}
    dataset_offset = 0

    def resolve(refs: list[tuple[str, str]]) -> tuple[DefineDocument, ...]:
        result = []
        for oid, page in refs:
            doc = leaves.get(oid)
            if doc and doc.href:
                value = replace(doc, page=page)
                if value not in result:
                    result.append(value)
            else:
                logger.warning("Unresolved Define-XML document reference %s in %s", oid, source_label)
        return tuple(result)

    def add_unique(mapping: dict[str, Optional[ET.Element]], oid: str, elem: ET.Element) -> None:
        if oid in mapping:
            logger.warning("Ambiguous Define-XML reference %s in %s", oid, source_label)
            mapping[oid] = None
        else:
            mapping[oid] = elem

    with (io.BytesIO(path) if isinstance(path, bytes) else path.open("rb")) as source:
        for event, elem in iterparse_xml(source, events=("start", "end")):
            if event == "start":
                stack.append(elem)
                continue
            tag = _local(elem.tag)
            in_metadata = (len(stack) >= 3 and stack[0].tag == ODM + "ODM"
                           and stack[1].tag == ODM + "Study"
                           and stack[2].tag == ODM + "MetaDataVersion")
            direct_child = in_metadata and len(stack) == 4
            if direct_child:
                oid = _attribute(elem, "OID")
                if elem.tag == ODM + "ItemGroupDef":
                    groups.append(elem)
                elif elem.tag == ODM + "ItemDef" and oid:
                    add_unique(items, oid, elem)
                elif elem.tag == ODM + "CodeList" and oid:
                    if oid in codelists:
                        logger.warning("Ambiguous codelist reference %s in %s", oid, source_label)
                        codelists[oid] = ""
                    else:
                        codelists[oid] = _attribute(elem, "Name") or oid
                elif elem.tag == ODM + "MethodDef" and oid:
                    add_unique(methods, oid, elem)
                elif tag == "CommentDef" and oid:
                    add_unique(comments, oid, elem)
                elif tag in ("AnnotatedCRF", "SupplementalDoc"):
                    associated.extend(_document_refs(elem))
                elif tag == "Standards":
                    for standard in elem:
                        if _local(standard.tag) != "Standard":
                            continue
                        standard_oid = _attribute(standard, "OID")
                        if not standard_oid:
                            continue
                        if standard_oid in standards:
                            logger.warning("Ambiguous standard reference %s in %s", standard_oid, source_label)
                            standards[standard_oid] = "Unknown"
                        else:
                            standards[standard_oid] = (_attribute(standard, "Name")
                                                       if _attribute(standard, "Type") == "IG" else "")
            if tag == "leaf" and in_metadata:
                oid = _attribute(elem, "ID")
                href = _attribute(elem, "href")
                title = next(("".join(n.itertext()).strip() for n in elem
                              if _local(n.tag) == "title"), "") or href
                if oid and href:
                    if oid in leaves and leaves[oid].href != href:
                        logger.warning("Ambiguous document reference %s in %s", oid, source_label)
                        leaves[oid] = DefineDocument("", "")
                    elif oid not in leaves:
                        leaves[oid] = DefineDocument(title, href)
            if direct_child:
                stack[-2].remove(elem)
                if not (elem.tag in (ODM + "ItemGroupDef", ODM + "ItemDef", ODM + "MethodDef")
                        or tag == "CommentDef"):
                    elem.clear()
            if in_metadata and len(stack) == 3:
                for group in groups:
                    base = overview.datasets[dataset_offset]
                    dataset_offset += 1
                    details = []
                    keys = []
                    refs = _document_refs(group)
                    # Define 2.1 references IG declarations by StandardOID; 2.0
                    # declares StandardName on MetaDataVersion. CT alone does
                    # not identify a dataset's implementation standard.
                    standard_oid = _attribute(group, "StandardOID")
                    if standard_oid:
                        standard = standards.get(standard_oid, "")
                        if not standard:
                            logger.warning("Unresolved dataset standard %s in %s", standard_oid, source_label)
                        group_standards = (standard,) if standard else ()
                    else:
                        group_standards = tuple(dict.fromkeys(value for value in standards.values() if value))
                        legacy_standard = _attribute(elem, "StandardName")
                        if not group_standards and legacy_standard:
                            group_standards = (legacy_standard,)
                    for item_ref in group:
                        if _local(item_ref.tag) != "ItemRef":
                            continue
                        item = items.get(_attribute(item_ref, "ItemOID"))
                        if item is None:
                            continue
                        name = _attribute(item, "Name")
                        key = _attribute(item_ref, "KeySequence")
                        if key:
                            try:
                                keys.append((int(key), name))
                            except ValueError:
                                logger.warning("Invalid key sequence %r in %s", key, source_label)
                        cl_oid = next((_attribute(n, "CodeListOID") for n in item
                                       if _local(n.tag) == "CodeListRef"), "")
                        origin = next((n for n in item if _local(n.tag) == "Origin"), None)
                        method_oid = _attribute(item_ref, "MethodOID")
                        comment_oid = _attribute(item, "CommentOID") or _attribute(item_ref, "CommentOID")
                        method = methods.get(method_oid)
                        comment = comments.get(comment_oid)
                        if origin is not None:
                            refs.extend(_document_refs(origin))
                        if method is not None:
                            refs.extend(_document_refs(method))
                        if comment is not None:
                            refs.extend(_document_refs(comment))
                        details.append(DefineVariable(
                            name, _description(item), _attribute(item, "DataType"),
                            _attribute(item, "Length"), _attribute(item, "SignificantDigits"),
                            codelists.get(cl_oid, cl_oid),
                            ((_attribute(origin, "Type") + " " + _description(origin)).strip()
                             if origin is not None else ""),
                            (_description(method) or _attribute(method, "Name")
                             if method is not None else method_oid),
                            (_description(comment) if comment is not None else comment_oid),
                        ))
                    all_datasets.append(replace(
                        base, purpose=_attribute(group, "Purpose"),
                        keys=tuple(name for _, name in sorted(keys)),
                        variable_details=tuple(details), documents=resolve(refs),
                        standards=group_standards))
                all_documents.extend(resolve(associated))
                archive_ids = {_attribute(group, "ArchiveLocationID") for group in groups}
                for oid, doc in leaves.items():
                    suffix = Path(unquote(doc.href.split("#", 1)[0].split("?", 1)[0])).suffix.casefold()
                    if (doc.href and oid not in archive_ids and suffix != ".xpt"
                            and doc not in all_documents):
                        all_documents.append(doc)
                groups, items, codelists, methods, comments, leaves, associated = [], {}, {}, {}, {}, {}, []
                standards = {}
                elem.clear()
                stack[-2].remove(elem)
            stack.pop()
    return replace(overview, datasets=tuple(all_datasets), documents=tuple(all_documents))
