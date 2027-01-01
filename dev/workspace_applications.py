"""Local registrations for applications created in URV."""

import json
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QSettings, QStandardPaths

from correspondence import RegulatoryMetadataStore
from file_security import local_path
from licensing import LicenseManager
from submission_model import SubmissionModel, is_ectd_folder
from user_config import get_bridge
from user_entity_data import EntityDataBridge


REGISTRY_KEY = "workspace/applications"
SESSION_KEY = "workspace/session"


def _serialize_applications(applications: list[SubmissionModel]) -> str:
    entries = []
    for item in applications:
        entry = {"path": str(item.folder_path), "name": item.display_name,
                 "description": item.workspace_description}
        if item.workspace_product:
            entry.update(workspace_product=True, product_name=item.product_name,
                         product_type=item.product_type, product_id=item.product_id,
                         ectd_sources=[str(path) for path in item.ectd_sources])
        entries.append(entry)
    return json.dumps(entries)


def _save_settings(settings: QSettings, values: dict[str, str]) -> None:
    bridge = get_bridge(settings)
    if bridge is not None:
        try:
            bridge.set_values(values)
        except OSError as error:
            raise OSError("Unable to save workspace settings.") from error
        return
    previous = {key: (settings.contains(key), settings.value(key)) for key in values}
    for key, value in values.items():
        settings.setValue(key, value)
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        for key, (existed, value) in previous.items():
            if existed:
                settings.setValue(key, value)
            else:
                settings.remove(key)
        settings.sync()
        raise OSError("Unable to save workspace settings.")


def read_session(settings: QSettings) -> dict | None:
    bridge = get_bridge(settings)
    if bridge is not None:
        if not bridge.contains(SESSION_KEY):
            return None
        raw_session = bridge.value(SESSION_KEY)
    else:
        if not settings.contains(SESSION_KEY):
            return None
        raw_session = settings.value(SESSION_KEY)
    try:
        value = json.loads(str(raw_session))
        if not isinstance(value, dict):
            raise ValueError("Workspace must be an object.")
        paths = value.get("paths")
        expanded = value.get("expanded")
        selected = value.get("selected")
        local_applications = value.get("local_applications", [])
        if (not isinstance(paths, list) or not isinstance(expanded, list)
                or any(not isinstance(path, str) or not path or not Path(path).is_absolute()
                       for path in paths + expanded)
                or not isinstance(selected, str)
                or (selected and not Path(selected).is_absolute())
                or not isinstance(local_applications, list)
                or any(not isinstance(entry, dict)
                       or any(not isinstance(entry.get(key), str) for key in ("path", "name", "description", "product_id"))
                       or not entry["path"] or not Path(entry["path"]).is_absolute()
                       or not entry["name"].strip() for entry in local_applications)):
            raise ValueError("Invalid workspace paths.")
        normalized = [str(local_path(Path(path))) for path in paths]
        if len({path.casefold() for path in normalized}) != len(normalized):
            raise ValueError("Duplicate workspace path.")
        local_keys = [str(local_path(Path(entry["path"]))).casefold() for entry in local_applications]
        if (len(set(local_keys)) != len(local_keys)
                or not set(local_keys).issubset({path.casefold() for path in normalized})):
            raise ValueError("Invalid local application identities.")
        return {"paths": normalized, "expanded": expanded, "selected": selected,
                "local_applications": local_applications}
    except (TypeError, ValueError, OSError) as error:
        raise ValueError("Invalid saved workspace: {}".format(error)) from error


def save_session(settings: QSettings, session: dict) -> None:
    _save_settings(settings, {SESSION_KEY: json.dumps(session)})


def parse_applications(value: object) -> list[SubmissionModel]:
    try:
        entries = json.loads(str(value))
        if not isinstance(entries, list):
            raise ValueError("Application list must be an array.")
        applications = []
        seen = set()
        for entry in entries:
            if (not isinstance(entry, dict)
                    or not isinstance(entry.get("path"), str)
                    or not entry["path"]
                    or not Path(entry["path"]).is_absolute()
                    or not isinstance(entry.get("name"), str)
                    or not entry["name"].strip()
                    or not isinstance(entry.get("description"), str)):
                raise ValueError("Invalid application entry.")
            path = local_path(Path(entry["path"]))
            key = str(path).casefold()
            if key in seen:
                raise ValueError("Duplicate application location.")
            seen.add(key)
            product = entry.get("workspace_product", False)
            product_name = entry.get("product_name", "")
            product_type = entry.get("product_type", "")
            initial_id = entry.get("product_id", entry["name"])
            source_values = entry.get("ectd_sources", [])
            if (not isinstance(product, bool) or not isinstance(product_name, str)
                    or not isinstance(product_type, str) or not isinstance(initial_id, str)
                    or not isinstance(source_values, list)
                    or any(not isinstance(value, str) or not value or not Path(value).is_absolute()
                           for value in source_values)
                    or (product and not product_name.strip())
                    or (not product and source_values)):
                raise ValueError("Invalid product entry.")
            sources = tuple(local_path(Path(value)) for value in source_values)
            seen_sources = set()
            for source in sources:
                source_key = str(source).casefold()
                if source_key in seen_sources:
                    raise ValueError("An application is linked more than once to the same product.")
                seen_sources.add(source_key)
            applications.append(SubmissionModel(
                path, entry["name"], "Not provided", [],
                workspace_description=entry["description"],
                product_id=initial_id, workspace_product=product,
                product_name=product_name, product_type=product_type, ectd_sources=sources,
            ))
        return applications
    except (TypeError, ValueError, OSError) as error:
        raise ValueError("Invalid saved application registrations: {}".format(error)) from error


class WorkspaceApplications:
    def __init__(self, settings: QSettings, entity_data: EntityDataBridge | None = None) -> None:
        self.settings = settings
        self.entity_data = entity_data

    def _raw(self) -> list[SubmissionModel]:
        bridge = get_bridge(self.settings)
        if bridge is not None:
            if not bridge.contains(REGISTRY_KEY):
                return []
            return parse_applications(bridge.value(REGISTRY_KEY))
        if not self.settings.contains(REGISTRY_KEY):
            return []
        return parse_applications(self.settings.value(REGISTRY_KEY))

    def get(self) -> list[SubmissionModel]:
        applications = self._raw()
        if self.entity_data is not None:
            for item in applications:
                prefix = "application_summary/" + RegulatoryMetadataStore._identity(item.folder_path)
                if item.workspace_product:
                    authoritative = self.entity_data.is_authoritative("products")
                    legacy = {}
                    if not authoritative:
                        product_id_key = prefix + "/overrides/product_id"
                        if not self.settings.contains(product_id_key):
                            product_id_key = prefix + "/product_id"
                        legacy = {
                            "product_id": str(self.settings.value(product_id_key))
                            if self.settings.contains(product_id_key) else item.product_id,
                            "product_name": str(self.settings.value(prefix + "/overrides/product_name"))
                            if self.settings.contains(prefix + "/overrides/product_name") else item.product_name,
                            "type": item.product_type,
                        }
                    values = self.entity_data.read("products", item.folder_path, legacy)
                    item.product_id = values.get("product_id", "")
                    item.product_type = values.get("type", "")
                    if authoritative:
                        item.display_name = values.get("name", "Unknown Product")
                        item.product_name = values.get("product_name", values.get("name", ""))
                else:
                    authoritative = self.entity_data.is_authoritative("applications")
                    legacy = {} if authoritative else {"display_name": item.display_name}
                    values = self.entity_data.read("applications", item.folder_path, legacy)
                    item.display_name = values.get("display_name", item.folder_path.name or "Application")
                    if self.entity_data.is_authoritative("products"):
                        product = self.entity_data.read("products", item.folder_path, {})
                        item.product_id = product.get("product_id", "")
        return applications

    def _for_update(self) -> list[SubmissionModel]:
        if self.entity_data is not None and (
                self.entity_data.is_authoritative("products")
                or self.entity_data.is_authoritative("applications")):
            return self._raw()
        return self.get()

    def _save(self, applications: list[SubmissionModel]) -> None:
        _save_settings(self.settings, {REGISTRY_KEY: _serialize_applications(applications)})

    def remove_from_workspace(
        self, application: SubmissionModel, parent: SubmissionModel | None, session: dict,
    ) -> None:
        applications = self._for_update()
        key = str(local_path(application.folder_path)).casefold()
        removed = []
        if parent is not None:
            parent_key = str(local_path(parent.folder_path)).casefold()
            registered = next((item for item in applications
                               if str(local_path(item.folder_path)).casefold() == parent_key
                               and item.workspace_product), None)
            if registered is None or all(str(path).casefold() != key for path in registered.ectd_sources):
                raise ValueError("The eCTD application is no longer linked to this product.")
            registered.ectd_sources = tuple(path for path in registered.ectd_sources
                                            if str(path).casefold() != key)
        else:
            removed.append(application.folder_path)
            registered = next((item for item in applications
                               if str(local_path(item.folder_path)).casefold() == key), None)
            if registered is not None:
                removed.extend(registered.ectd_sources)
                applications.remove(registered)
        referenced = {str(path).casefold() for item in applications for path in item.ectd_sources}
        referenced.update(str(item.folder_path).casefold() for item in applications if not item.workspace_product)
        removed = [path for path in removed if str(path).casefold() not in referenced]
        values = {REGISTRY_KEY: _serialize_applications(applications), SESSION_KEY: json.dumps(session)}
        for path in removed:
            identity = RegulatoryMetadataStore._identity(path)
            values["non_ectd_folders/{}/folders".format(identity)] = "[]"
            values["non_ectd_folders/{}/files".format(identity)] = "[]"
            for namespace in ("correspondence", "correspondence_content"):
                values["{}/applications/{}/folder".format(namespace, identity)] = ""
        _save_settings(self.settings, values)

    def add_product(self, name: str, product_id: str, product_type: str) -> SubmissionModel:
        name = name.strip()
        if not name:
            raise ValueError("Enter a product name.")
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        if not base:
            raise OSError("The local application data location is unavailable.")
        identity = local_path(Path(base) / "product-identities" / uuid4().hex)
        model = SubmissionModel(identity, name, "Not provided", [],
                                product_id=product_id.strip() or name,
                                workspace_product=True, product_name=name,
                                product_type=product_type.strip())
        applications = self._for_update()
        if self.entity_data is not None and self.entity_data.is_authoritative("products"):
            with self.entity_data.write("products", identity, {
                "name": name, "product_name": name, "product_id": model.product_id, "type": model.product_type,
            }):
                self._save(applications + [model])
        else:
            self._save(applications + [model])
        return model

    def add_ectd_source(self, product: SubmissionModel, source: Path) -> SubmissionModel:
        from submission_model import load_submission

        source = local_path(source)
        if not is_ectd_folder(source):
            LicenseManager(self.settings).require_folder(is_ectd=False)
            raise ValueError("The selected folder contains no eCTD submissions.")
        parsed = load_submission(source)
        if not parsed.sequences:
            raise ValueError("The selected folder contains no eCTD submissions.")
        applications = self._for_update()
        if any(source != existing and (source.is_relative_to(existing) or existing.is_relative_to(source))
               for item in applications for existing in item.ectd_sources):
            raise ValueError("eCTD application folders must be separate and cannot overlap.")
        return self.associate_application(product, parsed)

    def associate_application(self, product: SubmissionModel, application: SubmissionModel) -> SubmissionModel:
        if application.workspace_product:
            raise ValueError("Choose an application, not a product.")
        source = local_path(application.folder_path)
        applications = self._for_update()
        source_key = str(source).casefold()
        if any(str(existing).casefold() != source_key
               and (source.is_relative_to(existing) or existing.is_relative_to(source))
               for item in applications for existing in item.ectd_sources):
            raise ValueError("Application folders must be separate and cannot overlap.")
        updated = None
        for item in applications:
            if item.workspace_product and item.folder_path == product.folder_path:
                if any(str(path).casefold() == source_key for path in item.ectd_sources):
                    raise ValueError("This application is already associated with the product; "
                                     "application folders cannot overlap or be duplicated.")
                LicenseManager(self.settings).require_folder(
                    is_ectd=bool(application.sequences) or not application.records_loaded,
                    existing_submissions=len(item.ectd_sources))
                item.ectd_sources += (source,)
                updated = item
                break
        if updated is None:
            raise ValueError("The product is no longer registered.")
        if (not application.sequences and application.records_loaded
                and all(str(item.folder_path).casefold() != source_key for item in applications)):
            applications.append(application)
        self._save(applications)
        return updated

    def add(self, name: str, description: str, location: Path) -> SubmissionModel:
        name = name.strip()
        if not name:
            raise ValueError("Enter an application name.")
        location = local_path(location)
        if not location.is_dir():
            raise ValueError("Choose an existing local application folder.")
        applications = self._for_update()
        if any(str(item.folder_path).casefold() == str(location).casefold()
               for item in applications):
            raise ValueError("This application location is already registered.")
        if is_ectd_folder(location):
            raise ValueError("This folder contains an eCTD application. Open it from the library instead.")
        LicenseManager(self.settings).require_folder(is_ectd=False)
        model = SubmissionModel(
            location, name, "Not provided", [], workspace_description=description.strip(),
            product_id=name,
        )
        with ExitStack() as transactions:
            if self.entity_data is not None and self.entity_data.is_authoritative("products"):
                transactions.enter_context(self.entity_data.write("products", location, {"product_id": model.product_id}))
            if self.entity_data is not None and self.entity_data.is_authoritative("applications"):
                transactions.enter_context(self.entity_data.write("applications", location, {"display_name": name}))
            self._save(applications + [model])
        return model
