"""Startup settings validation, recovery choice, resource checks, and session release.

The entry point (main, _run_gui) and the settings recovery loop stay in
desktop_app.py. This module does not import desktop_app.
"""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QSettings, Qt
from PySide6.QtWidgets import QMessageBox

from display_preferences import CONTENT_AREAS
from feature_flags import FeatureFlags, parse_boolean_setting, read_boolean_setting
from hidden_records import HiddenRecordStore
from licensing import LicenseManager
from session_manager import SessionManager, SessionManagerError
from ui_zoom import _read_display_skin, _read_ui_zoom
from user_data_manager import UserDataManager
from user_preferences import PreferenceSettings
from user_review_data import ReviewDataBridge
from workspace_applications import WorkspaceApplications, read_session

AUTO_SEARCH_COMMON_FOLDERS_SETTING = "library/auto_search_common_folders"


def _validate_startup_settings(
    settings: QSettings, user_data_manager: Optional[UserDataManager] = None,
) -> None:
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise ValueError("The saved settings cannot be read or written.")
    if settings.property("urv_temporary_defaults"):
        user_data_manager = None
    preferences = PreferenceSettings(settings, user_data_manager)
    FeatureFlags.from_settings(settings)
    LicenseManager(settings).get_license_tier()
    for area in CONTENT_AREAS:
        read_boolean_setting(settings, "display/" + area.key, area.default)
    read_boolean_setting(settings, "display/folders", True)
    read_boolean_setting(settings, "display/show_ectd_technical_files", False)
    parse_boolean_setting(preferences.value("display/panel_expanded", True), "display/panel_expanded")
    read_boolean_setting(settings, AUTO_SEARCH_COMMON_FOLDERS_SETTING, False)
    _read_ui_zoom(preferences)
    _read_display_skin(preferences)
    window_state, state_version, _ = preferences.window_state()
    try:
        int(state_version)
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid saved window state version.") from error
    for key, value in (
        ("window/geometry", preferences.value("window/geometry")),
        ("window/state", window_state),
        ("window/document_viewer_state", preferences.value("window/document_viewer_state")),
    ):
        if value is not None and not isinstance(value, (QByteArray, bytes)):
            raise ValueError("Invalid saved window setting: " + key)
    HiddenRecordStore(settings, ReviewDataBridge(settings, user_data_manager, migrate=False))
    read_session(settings)
    WorkspaceApplications(settings).get()


def _startup_recovery_choice(error: Exception) -> str:
    dialog = QMessageBox(
        QMessageBox.Icon.Warning, "Unable to Load URV Settings",
        "URV could not load its saved settings:\n\n{}\n\n"
        "Reset Settings permanently removes saved products and other URV settings; "
        "review data already in the user store is retained. Source files are unchanged.\n\n"
        "Continue with Defaults leaves saved settings unchanged, but uses a temporary "
        "workspace: changes will be lost when URV closes and hidden records may be visible.".format(error),
    )
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    reset = dialog.addButton("Reset Settings", QMessageBox.ButtonRole.DestructiveRole)
    defaults = dialog.addButton("Continue with Defaults", QMessageBox.ButtonRole.ActionRole)
    exit_button = dialog.addButton("Exit", QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(exit_button)
    dialog.exec()
    if dialog.clickedButton() is reset:
        return "reset"
    if dialog.clickedButton() is defaults:
        return "defaults"
    return "exit"


def _validate_runtime_resources() -> None:
    from ectd_v4 import _context_labels

    icon = Path(__file__).with_name("assets") / "urv.ico"
    if not icon.is_file():
        raise OSError("The application icon is missing: {}".format(icon))
    labels = _context_labels()
    if not isinstance(labels, dict):
        raise ValueError("The eCTD v4 context configuration is invalid.")


def _release_user_data_session(manager: SessionManager) -> None:
    try:
        manager.release_session()
    except SessionManagerError:
        pass  # The session manager logs the failure and preserves the lease.
