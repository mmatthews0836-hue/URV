"""Per-application Non-eCTD folder configuration and legacy migration."""

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings

from licensing import LicenseManager

from correspondence import CorrespondenceService, RegulatoryMetadataStore
from feature_flags import read_boolean_setting
from file_security import local_path
from user_config import UserConfigBridge, get_bridge
from workspace_applications import REGISTRY_KEY, parse_applications


class InvalidNonEctdConfiguration(ValueError):
    """The saved folder list cannot be interpreted."""


@dataclass(frozen=True)
class ContentFolder:
    path: Path
    enabled: bool = True
    role: str = "non_ectd"


def _parse_folders(value: object) -> list[ContentFolder]:
    try:
        raw = json.loads(str(value))
        if not isinstance(raw, list):
            raise ValueError("Folder list must be an array.")
        folders = []
        for entry in raw:
            if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                    or not entry["path"] or not isinstance(entry.get("enabled"), bool)):
                raise ValueError("Invalid folder entry.")
            role = entry.get("role", "non_ectd")
            if role not in ("non_ectd", "submissions_planning", "estar"):
                raise ValueError("Invalid folder role.")
            folders.append(ContentFolder(Path(entry["path"]), entry["enabled"], role))
        if sum(folder.role == "submissions_planning" for folder in folders) > 1:
            raise ValueError("Multiple planning folders.")
        return folders
    except (TypeError, ValueError) as error:
        raise InvalidNonEctdConfiguration(
            "Invalid saved Non-eCTD folder configuration."
        ) from error


def _parse_files(value: object) -> list[Path]:
    try:
        raw = json.loads(str(value))
        if (not isinstance(raw, list)
                or any(not isinstance(item, str) or not item or not Path(item).is_absolute()
                       for item in raw)):
            raise ValueError("Invalid file list.")
        paths = [local_path(Path(item)) for item in raw]
        if len({str(path).casefold() for path in paths}) != len(paths):
            raise ValueError("Duplicate linked file.")
        return paths
    except (TypeError, ValueError, OSError) as error:
        raise InvalidNonEctdConfiguration("Invalid saved linked-file configuration.") from error


class NonEctdExportRoots:
    """Recheck saved folder protections on each export boundary, including in workers."""

    def __init__(self, settings: QSettings, roots: tuple[Path, ...]) -> None:
        self.filename = settings.fileName()
        self.format = settings.format()
        self.roots = roots
        bridge = get_bridge(settings)
        self.manager = bridge.manager if bridge is not None else None

    def __iter__(self):
        settings = QSettings(self.filename, self.format)
        settings.sync()
        if settings.status() != QSettings.Status.NoError:
            raise OSError("Unable to read Non-eCTD folder settings; exports are blocked.")
        bridge = UserConfigBridge(settings, self.manager) if self.manager is not None else None
        if bridge is not None:
            if self.manager._read_settings() is None:
                raise OSError("Unable to read Non-eCTD folder settings; exports are blocked.")
            values = bridge.items("non_ectd_folders/")
        else:
            values = {key: settings.value(key) for key in settings.allKeys()
                      if key.startswith("non_ectd_folders/")}
        if any(key.endswith("/recovery") for key in values):
            raise ValueError(
                "Exports are blocked until the affected application's Non-eCTD folders "
                "are reconfigured and confirmed complete in its Navigator menu."
            )
        roots = list(self.roots)
        try:
            for key, value in values.items():
                if key.endswith("/folders"):
                    roots.extend(folder.path for folder in _parse_folders(value))
                if key.endswith("/files"):
                    roots.extend(_parse_files(value))
            if bridge is not None:
                registered = bridge.contains(REGISTRY_KEY)
                registry_value = bridge.value(REGISTRY_KEY) if registered else None
            else:
                registered = settings.contains(REGISTRY_KEY)
                registry_value = settings.value(REGISTRY_KEY) if registered else None
            if registered:
                for application in parse_applications(registry_value):
                    roots.append(application.folder_path)
                    roots.extend(application.ectd_sources)
        except ValueError as error:
            raise ValueError(
                "Exports are blocked because saved application or Non-eCTD source settings are invalid. "
                "Restore the affected settings before exporting."
            ) from error
        return iter(roots)


class NonEctdFolders:
    def __init__(self, settings: QSettings) -> None:
        self.settings = settings
        self.metadata = RegulatoryMetadataStore(settings)

    def _key(self, application: Path) -> str:
        return "non_ectd_folders/{}/folders".format(self.metadata._identity(application))

    def _recovery_key(self, application: Path) -> str:
        return "non_ectd_folders/{}/recovery".format(self.metadata._identity(application))

    def _files_key(self, application: Path) -> str:
        return "non_ectd_folders/{}/files".format(self.metadata._identity(application))

    def _contains(self, key: str) -> bool:
        bridge = get_bridge(self.settings)
        return bridge.contains(key) if bridge is not None else self.settings.contains(key)

    def _value(self, key: str, default=None):
        bridge = get_bridge(self.settings)
        return bridge.value(key, default) if bridge is not None else self.settings.value(key, default)

    def _save_values(self, values: dict[str, str], message: str) -> None:
        bridge = get_bridge(self.settings)
        if bridge is not None:
            try:
                bridge.set_values(values)
            except OSError as error:
                raise OSError(message) from error
            return
        previous = {key: (self.settings.contains(key), self.settings.value(key)) for key in values}
        for key, value in values.items():
            self.settings.setValue(key, value)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            for key, (existed, value) in previous.items():
                if existed:
                    self.settings.setValue(key, value)
                else:
                    self.settings.remove(key)
            self.settings.sync()
            raise OSError(message)

    def _remove_value(self, key: str, message: str) -> None:
        bridge = get_bridge(self.settings)
        if bridge is not None:
            try:
                bridge.remove(key)
            except OSError as error:
                raise OSError(message) from error
            return
        existed = self.settings.contains(key)
        previous = self.settings.value(key) if existed else None
        self.settings.remove(key)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            if existed:
                self.settings.setValue(key, previous)
            self.settings.sync()
            raise OSError(message)

    def files(self, application: Path) -> list[Path]:
        key = self._files_key(application)
        return _parse_files(self._value(key)) if self._contains(key) else []

    def _save_files(self, application: Path, paths: list[Path]) -> None:
        key = self._files_key(application)
        self._save_values({key: json.dumps([str(path) for path in paths])}, "Unable to save linked files.")

    def add_files(self, application: Path, paths: list[Path]) -> None:
        existing = self.files(application)
        seen = {str(path).casefold() for path in existing}
        for path in paths:
            path = local_path(path)
            if not path.is_file():
                raise ValueError("Linked file does not exist: {}".format(path))
            if str(path).casefold() in seen:
                raise ValueError("File is already linked: {}".format(path))
            seen.add(str(path).casefold())
            existing.append(path)
        self._save_files(application, existing)

    def remove_file(self, application: Path, path: Path) -> None:
        path = local_path(path)
        files = self.files(application)
        if path not in files:
            raise ValueError("File is no longer linked.")
        self._save_files(application, [item for item in files if item != path])

    def needs_recovery(self, application: Path) -> bool:
        return self._contains(self._recovery_key(application))

    def export_roots(self, roots: tuple[Path, ...]) -> NonEctdExportRoots:
        return NonEctdExportRoots(self.settings, roots)

    def _save(self, application: Path, folders: list[ContentFolder]) -> None:
        value = [
            {"path": str(folder.path), "enabled": folder.enabled, "role": folder.role}
            for folder in folders
        ]
        key = self._key(application)
        self._save_values({key: json.dumps(value)}, "Unable to save Non-eCTD folders.")

    def get(self, application: Path) -> list[ContentFolder]:
        key = self._key(application)
        if not self._contains(key):
            folders = []
            for namespace in ("correspondence", "correspondence_content"):
                old = CorrespondenceService(self.settings, namespace).get_application_settings(application)
                if old.folder is None:
                    continue
                enabled = old.enabled
                if namespace == "correspondence_content":
                    enabled = enabled and read_boolean_setting(
                        self.settings, "features/enable_correspondence", True
                    ) and read_boolean_setting(self.settings, "display/correspondence", True)
                folders.append(ContentFolder(old.folder, enabled))
            self._save(application, folders)
            return folders
        return _parse_folders(self._value(key))

    def reset(self, application: Path) -> None:
        key = self._key(application)
        had_value = self._contains(key)
        previous = self._value(key) if had_value else None
        recovery_key = self._recovery_key(application)
        if not self._contains(recovery_key):
            self._save_values({recovery_key: str(previous) if had_value else ""},
                              "Unable to save Non-eCTD recovery state.")
        try:
            self._save(application, [])
        except OSError:
            if had_value:
                self._save_values({key: previous}, "Unable to restore Non-eCTD folders.")
            else:
                self._remove_value(key, "Unable to restore Non-eCTD folders.")
            raise

    def confirm_recovery(self, application: Path) -> None:
        key = self._recovery_key(application)
        if not self._contains(key):
            raise ValueError("Non-eCTD folder recovery is not pending.")
        self.get(application)
        self._remove_value(key, "Unable to save Non-eCTD recovery confirmation.")

    def add(self, application: Path, path: Path, *, role: str = "non_ectd") -> None:
        LicenseManager(self.settings).require_folder(is_ectd=False)
        if role not in ("non_ectd", "estar"):
            raise ValueError("Invalid linked folder role.")
        path = local_path(path)
        if not path.is_dir():
            raise ValueError("Non-eCTD folder does not exist: {}".format(path))
        folders = self.get(application)
        for folder in folders:
            existing = local_path(folder.path)
            if path.is_relative_to(existing) or existing.is_relative_to(path):
                raise ValueError("Non-eCTD folders must be separate and must not contain each other.")
        self._save(application, folders + [ContentFolder(path, role=role)])

    def set_planning_folder(self, application: Path, path: Path) -> None:
        LicenseManager(self.settings).require_folder(is_ectd=False)
        path = local_path(path)
        if not path.is_dir():
            raise ValueError("Submission Planning folder does not exist: {}".format(path))
        folders = self.get(application)
        for folder in folders:
            existing = local_path(folder.path)
            if existing != path and (path.is_relative_to(existing) or existing.is_relative_to(path)):
                raise ValueError("Linked folders must be separate and must not contain each other.")
        updated = [
            ContentFolder(folder.path, True if local_path(folder.path) == path else folder.enabled,
                          "submissions_planning" if local_path(folder.path) == path
                          else "non_ectd" if folder.role == "submissions_planning" else folder.role)
            for folder in folders
        ]
        if not any(local_path(folder.path) == path for folder in folders):
            updated.append(ContentFolder(path, True, "submissions_planning"))
        self._save(application, updated)

    def remove(self, application: Path, path: Path) -> None:
        folders = self.get(application)
        if not any(folder.path == path for folder in folders):
            raise ValueError("Non-eCTD folder is no longer configured.")
        self._save(application, [folder for folder in folders if folder.path != path])

    def set_enabled(self, application: Path, path: Path, enabled: bool) -> None:
        folders = self.get(application)
        if not any(folder.path == path for folder in folders):
            raise ValueError("Non-eCTD folder is no longer configured.")
        self._save(application, [
            ContentFolder(folder.path, enabled if folder.path == path else folder.enabled, folder.role)
            for folder in folders
        ])
