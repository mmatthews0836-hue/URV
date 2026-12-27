"""Internal deployment configuration, read once at application startup."""

from dataclasses import dataclass, fields

from PySide6.QtCore import QSettings


def read_boolean_setting(settings: QSettings, key: str, default: bool) -> bool:
    return parse_boolean_setting(settings.value(key, default), key)


def parse_boolean_setting(value: object, key: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (str, int)) and str(value).casefold() in {"true", "false", "1", "0"}:
        return str(value).casefold() in {"true", "1"}
    raise ValueError("Invalid boolean setting {}: {!r}".format(key, value))


@dataclass(frozen=True)
class FeatureFlags:
    enable_non_ectd: bool = True
    enable_submissions_planning: bool = True
    enable_leafy: bool = False
    enable_snapshot_startup: bool = False
    enable_progressive_startup: bool = True

    @classmethod
    def from_settings(cls, settings: QSettings) -> "FeatureFlags":
        defaults = cls()
        values = {}
        for field in fields(cls):
            key = "features/" + field.name
            values[field.name] = read_boolean_setting(settings, key, getattr(defaults, field.name))
        return cls(**values)
