"""User content selections, constrained by internal deployment availability."""

from dataclasses import dataclass

from PySide6.QtCore import QSettings

from feature_flags import FeatureFlags, read_boolean_setting
from user_config import get_bridge


@dataclass(frozen=True)
class ContentArea:
    key: str
    label: str
    default: bool = True
    feature_flag: str = ""


CONTENT_AREAS = (
    ContentArea("ectd", "eCTD Submissions"),
    ContentArea("estar", "eSTAR Submissions", feature_flag="enable_non_ectd"),
    ContentArea("non_ectd", "Folders", feature_flag="enable_non_ectd"),
    ContentArea("submissions_planning", "Legacy folders", True, "enable_submissions_planning"),
)

FOLDER_AREAS = ("estar", "non_ectd", "submissions_planning")


class DisplayPreferences:
    def __init__(self, settings: QSettings, flags: FeatureFlags) -> None:
        self.settings = settings
        bridge = get_bridge(settings)
        if not (bridge.contains("display/estar") if bridge is not None else settings.contains("display/estar")):
            initial = read_boolean_setting(settings, "display/non_ectd", True)
            if bridge is not None:
                bridge.set_values({"display/estar": initial})
            else:
                settings.setValue("display/estar", initial)
                settings.sync()
                if settings.status() != QSettings.Status.NoError:
                    settings.remove("display/estar")
                    settings.sync()
                    raise OSError("Unable to migrate eSTAR display preferences.")
        self.available: dict[str, bool] = {
            area.key: not area.feature_flag or getattr(flags, area.feature_flag)
            for area in CONTENT_AREAS
        }
        self.selected: dict[str, bool] = {}
        for area in CONTENT_AREAS:
            self.selected[area.key] = read_boolean_setting(settings, "display/" + area.key, area.default)
        self.available["folders"] = any(self.available[key] for key in FOLDER_AREAS)
        initial = any(self.available[key] and self.selected[key] for key in FOLDER_AREAS)
        self.selected["folders"] = read_boolean_setting(settings, "display/folders", initial)
        for key in FOLDER_AREAS:
            self.selected[key] = self.selected["folders"]

    def enabled(self, key: str) -> bool:
        return self.available[key] and self.selected[key]

    def save(self, key: str, selected: bool) -> None:
        if not self.available[key]:
            raise ValueError("Content area is unavailable: " + key)
        bridge = get_bridge(self.settings)
        if bridge is not None:
            bridge.set_values({"display/" + key: selected})
        else:
            self.settings.setValue("display/" + key, selected)
            self.settings.sync()
            if self.settings.status() != QSettings.Status.NoError:
                raise OSError("Unable to save Display preferences.")
        self.selected[key] = selected
        if key == "folders":
            for area in FOLDER_AREAS:
                self.selected[area] = selected
