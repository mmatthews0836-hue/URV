"""UI skin registry.

Each skin supplies one main-window stylesheet, one startup-splash stylesheet,
and a base window font. To add a skin, add one Skin entry to SKINS. The
selector reads available_skins() in order. This module does not import
desktop_app or Qt.
"""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

DISPLAY_SKIN_SETTING = "display/skin"
DEFAULT_SKIN_KEY = "classic"
FONT_SIZE_TOKEN = "__FONT_SIZE__"


@dataclass(frozen=True)
class Skin:
    key: str
    label: str
    window_font_family: str
    window_font_size: int
    stylesheet: str
    splash_stylesheet: str

    def render_stylesheet(self, font_size: float) -> str:
        """Return the main stylesheet with the UI font size filled in."""
        return self.stylesheet.replace(FONT_SIZE_TOKEN, "{:g}".format(float(font_size)))

    def render_splash_stylesheet(self, font_size: float) -> str:
        """Return the splash stylesheet with the UI font size filled in."""
        return self.splash_stylesheet.replace(FONT_SIZE_TOKEN, "{:g}".format(float(font_size)))


CLASSIC_STYLESHEET = """
            QMainWindow, QMenuBar, QMenu, QToolBar, QStatusBar {
                background-color: #d4d0c8;
                color: #000000;
                font-family: Tahoma, "Segoe UI";
                font-size: __FONT_SIZE__pt;
            }
            QMenuBar {
                border-bottom: 1px solid #808080;
            }
            QMenuBar::item {
                padding: 3px 7px;
                background: transparent;
            }
            QMenuBar::item:selected, QMenu::item:selected {
                background-color: #0a246a;
                color: #ffffff;
            }
            QMenu {
                border: 1px solid #808080;
            }
            QToolBar {
                border: none;
                border-bottom: 1px solid #808080;
                spacing: 2px;
                padding: 2px;
            }
            QToolButton, QPushButton {
                background-color: #d4d0c8;
                border-top: 1px solid #ffffff;
                border-left: 1px solid #ffffff;
                border-right: 1px solid #808080;
                border-bottom: 1px solid #808080;
                border-radius: 0;
                padding: 3px 7px;
            }
            QToolButton:hover, QPushButton:hover {
                background-color: #e4e0d8;
            }
            QTreeWidget, QTreeView, QLineEdit, QPlainTextEdit {
                background-color: #ffffff;
                color: #000000;
                border: 1px solid #808080;
                selection-background-color: #0a246a;
                selection-color: #ffffff;
            }
            QTabWidget::pane {
                border: 1px solid #808080;
                top: -1px;
            }
            QSplitter::handle {
                background-color: #c0c0c0;
            }
            QSplitter::handle:horizontal {
                width: 4px;
            }
            QSplitter::handle:vertical {
                height: 4px;
            }
            QStatusBar {
                border-top: 1px solid #ffffff;
            }
            QStatusBar::item {
                border: 1px inset #a0a0a0;
            }
            """

LIGHT_STYLESHEET = """
            QMainWindow, QMenuBar, QMenu, QToolBar, QStatusBar {
                background-color: #f3f5f7;
                color: #1f2933;
                font-family: "Segoe UI", Tahoma, sans-serif;
                font-size: __FONT_SIZE__pt;
            }
            QMenuBar {
                border-bottom: 1px solid #d0d7de;
            }
            QMenuBar::item {
                padding: 3px 7px;
                background: transparent;
            }
            QMenuBar::item:selected, QMenu::item:selected {
                background-color: #2563eb;
                color: #ffffff;
            }
            QMenu {
                border: 1px solid #cbd5e1;
            }
            QToolBar {
                border: none;
                border-bottom: 1px solid #d0d7de;
                spacing: 2px;
                padding: 2px;
            }
            QToolButton, QPushButton {
                background-color: #e8edf2;
                color: #1f2933;
                border: 1px solid #b8c2cc;
                border-radius: 4px;
                padding: 4px 9px;
            }
            QToolButton:hover, QPushButton:hover {
                background-color: #dbe5ee;
            }
            QToolButton:pressed, QPushButton:pressed {
                background-color: #cbd5e1;
            }
            QTreeWidget, QTreeView, QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser,
            QTableWidget, QComboBox {
                background-color: #ffffff;
                color: #1f2933;
                border: 1px solid #b8c2cc;
                selection-background-color: #2563eb;
                selection-color: #ffffff;
            }
            QHeaderView::section {
                background-color: #e8edf2;
                color: #1f2933;
                border: 1px solid #b8c2cc;
                padding: 3px;
            }
            QGroupBox {
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 6px;
            }
            QTabWidget::pane {
                border: 1px solid #cbd5e1;
                top: -1px;
            }
            QSplitter::handle {
                background-color: #d5dce3;
            }
            QSplitter::handle:horizontal {
                width: 4px;
            }
            QSplitter::handle:vertical {
                height: 4px;
            }
            QStatusBar {
                border-top: 1px solid #cbd5e1;
            }
            QStatusBar::item {
                border: 1px inset #cbd5e1;
            }
            """

DARK_STYLESHEET = """
            QMainWindow, QMenuBar, QMenu, QToolBar, QStatusBar {
                background-color: #1f2328;
                color: #e6edf3;
                font-family: "Segoe UI", Tahoma, sans-serif;
                font-size: __FONT_SIZE__pt;
            }
            QMenuBar {
                border-bottom: 1px solid #3d444d;
            }
            QMenuBar::item {
                padding: 3px 7px;
                background: transparent;
            }
            QMenuBar::item:selected, QMenu::item:selected {
                background-color: #2f81f7;
                color: #ffffff;
            }
            QMenu {
                border: 1px solid #3d444d;
            }
            QMenu::item {
                color: #e6edf3;
                background: transparent;
            }
            QMenu::item:disabled, QMenu::item:disabled:selected {
                color: #8b949e;
                background: transparent;
            }
            QToolBar {
                border: none;
                border-bottom: 1px solid #3d444d;
                spacing: 2px;
                padding: 2px;
            }
            QToolButton, QPushButton {
                background-color: #2d333b;
                color: #e6edf3;
                border: 1px solid #444c56;
                border-radius: 4px;
                padding: 4px 9px;
            }
            QToolButton:hover, QPushButton:hover {
                background-color: #373e47;
            }
            QToolButton:pressed, QPushButton:pressed {
                background-color: #444c56;
            }
            QToolButton:disabled, QPushButton:disabled {
                background-color: #262b31;
                color: #8b949e;
                border: 1px solid #333a42;
            }
            QTreeWidget, QTreeView, QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser,
            QTableWidget, QComboBox {
                background-color: #0d1117;
                color: #e6edf3;
                border: 1px solid #3d444d;
                selection-background-color: #1f6feb;
                selection-color: #ffffff;
            }
            QComboBox:disabled {
                color: #8b949e;
            }
            QComboBox QAbstractItemView {
                background-color: #0d1117;
                color: #e6edf3;
                border: 1px solid #3d444d;
                selection-background-color: #1f6feb;
                selection-color: #ffffff;
                outline: 0;
            }
            QCheckBox:disabled, QRadioButton:disabled, QLabel:disabled, QGroupBox:disabled {
                color: #8b949e;
            }
            QHeaderView::section {
                background-color: #2d333b;
                color: #e6edf3;
                border: 1px solid #444c56;
                padding: 3px;
            }
            QGroupBox {
                border: 1px solid #3d444d;
                border-radius: 4px;
                margin-top: 8px;
                padding-top: 6px;
            }
            QTabWidget::pane {
                border: 1px solid #3d444d;
                top: -1px;
            }
            QSplitter::handle {
                background-color: #3d444d;
            }
            QSplitter::handle:horizontal {
                width: 4px;
            }
            QSplitter::handle:vertical {
                height: 4px;
            }
            QStatusBar {
                border-top: 1px solid #3d444d;
            }
            QStatusBar::item {
                border: 1px inset #3d444d;
            }
            """

CLASSIC_SPLASH_STYLESHEET = (
    "QWidget { background-color: #d4d0c8; color: #000000; }"
    "QProgressBar { background-color: #ffffff; border: 1px solid #808080; "
    "text-align: center; }"
    "QProgressBar::chunk { background-color: #0a246a; }"
)

LIGHT_SPLASH_STYLESHEET = (
    "QWidget { background-color: #f3f5f7; color: #1f2933; }"
    "QProgressBar { background-color: #ffffff; border: 1px solid #b8c2cc; "
    "text-align: center; }"
    "QProgressBar::chunk { background-color: #2563eb; }"
)

DARK_SPLASH_STYLESHEET = (
    "QWidget { background-color: #1f2328; color: #e6edf3; }"
    "QProgressBar { background-color: #0d1117; border: 1px solid #3d444d; "
    "text-align: center; }"
    "QProgressBar::chunk { background-color: #2f81f7; }"
)

SKINS: Tuple[Skin, ...] = (
    Skin("classic", "Classic", "Tahoma", 8, CLASSIC_STYLESHEET, CLASSIC_SPLASH_STYLESHEET),
    Skin("light", "Light", "Segoe UI", 9, LIGHT_STYLESHEET, LIGHT_SPLASH_STYLESHEET),
    Skin("dark", "Dark", "Segoe UI", 9, DARK_STYLESHEET, DARK_SPLASH_STYLESHEET),
)

_SKINS_BY_KEY: Dict[str, Skin] = {skin.key: skin for skin in SKINS}


def available_skins() -> Tuple[Skin, ...]:
    """Return the skins in selector order."""
    return SKINS


def get_skin(key: Optional[object]) -> Skin:
    """Return the skin for key, or Classic when the key is missing or unknown."""
    if isinstance(key, str):
        skin = _SKINS_BY_KEY.get(key.strip().casefold())
        if skin is not None:
            return skin
    return _SKINS_BY_KEY[DEFAULT_SKIN_KEY]
