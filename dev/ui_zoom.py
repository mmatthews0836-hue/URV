"""UI zoom preference and application-wide zoom controller.

This module does not import desktop_app. The window passes itself into
UiZoomController, which owns the active skin, scales application and window
fonts, and keeps the saved display/ui_zoom preference.
"""

import logging

from PySide6.QtCore import QEvent, QObject, QSettings, Qt
from PySide6.QtGui import QFont, QWheelEvent
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget

from skins import DEFAULT_SKIN_KEY, DISPLAY_SKIN_SETTING, Skin, get_skin
from user_preferences import PreferenceSettings, UI_ZOOM_LEVELS

logger = logging.getLogger(__name__)

UI_ZOOM_SETTING = "display/ui_zoom"


def _read_ui_zoom(settings: QSettings | PreferenceSettings) -> int:
    value = str(settings.value(UI_ZOOM_SETTING, 100)).strip()
    if value not in {str(level) for level in UI_ZOOM_LEVELS}:
        raise ValueError("Invalid saved UI zoom level.")
    return int(value)


def _read_display_skin(settings: QSettings | PreferenceSettings) -> Skin:
    return get_skin(settings.value(DISPLAY_SKIN_SETTING, DEFAULT_SKIN_KEY))


class UiZoomController(QObject):
    def __init__(
        self,
        window: QMainWindow,
        settings: QSettings,
        preferences: PreferenceSettings,
        skin: Skin | str | None = None,
    ) -> None:
        super().__init__(window)
        self.window = window
        self.settings = settings
        self.preferences = preferences
        self.level = _read_ui_zoom(preferences)
        self._wheel_delta = 0
        self._wheel_unit = None
        self.skin = self._resolve_skin(skin)
        self._app = QApplication.instance()
        baseline = self._app.property("urv_ui_base_font")
        if not isinstance(baseline, QFont):
            baseline = QFont(self._app.font())
            self._app.setProperty("urv_ui_base_font", baseline)
        self._base_app_font = QFont(baseline)
        self._app.setProperty("urv_ui_zoom_controller", self)
        self._apply()
        self._app.installEventFilter(self)

    @staticmethod
    def _resolve_skin(skin: Skin | str | None) -> Skin:
        if isinstance(skin, Skin):
            return get_skin(skin.key)
        return get_skin(skin)

    def set_skin(self, skin: Skin | str | None) -> None:
        """Switch the active skin and keep the current zoom level."""
        self.skin = self._resolve_skin(skin)
        self._apply()

    @staticmethod
    def _scaled_font(font: QFont, level: int) -> QFont:
        result = QFont(font)
        if font.pointSizeF() > 0:
            result.setPointSizeF(font.pointSizeF() * level / 100)
        elif font.pixelSize() > 0:
            result.setPixelSize(max(1, round(font.pixelSize() * level / 100)))
        return result

    def _apply(self) -> None:
        self._app.setFont(self._scaled_font(self._base_app_font, self.level))
        window_font = QFont(self.skin.window_font_family, self.skin.window_font_size)
        font = self._scaled_font(window_font, self.level)
        stylesheet = self.skin.render_stylesheet(self.skin.window_font_size * self.level / 100)
        self.window.setFont(font)
        self.window.setStyleSheet(stylesheet)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (self._app.property("urv_ui_zoom_controller") is not self
                or not isinstance(watched, QWidget) or not isinstance(event, QWheelEvent)
                or not event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            return False
        widget = watched
        belongs = False
        while widget is not None:
            if isinstance(widget, QPdfView):
                return False
            if widget is self.window:
                belongs = True
            widget = widget.parentWidget()
        if not belongs:
            return False
        delta = event.angleDelta().y()
        unit = 120
        if not delta:
            delta = event.pixelDelta().y()
            unit = 40
        if not delta:
            return False
        if self._wheel_unit != unit:
            self._wheel_delta = 0
            self._wheel_unit = unit
        self._wheel_delta += delta
        steps = abs(self._wheel_delta) // unit
        if steps:
            direction = 1 if self._wheel_delta > 0 else -1
            self._wheel_delta -= direction * steps * unit
            index = UI_ZOOM_LEVELS.index(self.level)
            level = UI_ZOOM_LEVELS[max(0, min(len(UI_ZOOM_LEVELS) - 1, index + direction * steps))]
            if level != self.level:
                if not self.preferences.set_values({UI_ZOOM_SETTING: level}, rollback_on_failure=True):
                    logger.error("Unable to save UI zoom preference.")
                    self.window.statusBar().showMessage(
                        "Unable to save UI zoom. Check permissions for your user settings.", 10000,
                    )
                else:
                    self.level = level
                    self._apply()
                    self.window.statusBar().showMessage("UI Zoom: {}%".format(level), 3000)
        event.accept()
        return True

    def stop(self) -> None:
        self._app.removeEventFilter(self)
        if self._app.property("urv_ui_zoom_controller") is self:
            self._app.setProperty("urv_ui_zoom_controller", None)
            self._app.setFont(self._base_app_font)
