"""Read-only SPL summary and narrative viewer."""

from html import escape
from pathlib import Path
from typing import Callable
import xml.etree.ElementTree as ET

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QTextCursor
from PySide6.QtWidgets import (
    QFormLayout, QLabel, QScrollArea, QSplitter, QTabWidget, QTextBrowser,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from icsr_reader import read_xml_source
from spl_reader import SplDocument, SplSection, parse_spl
from xml_source_view import XmlSourceEdit


class SplSignals(QObject):
    completed = Signal(object, object, object, str, str)


class SplTask(QRunnable):
    def __init__(self, path: Path | bytes, read_reference: Callable[[str, int], bytes] | None = None) -> None:
        super().__init__()
        self.path = path
        self.read_reference = read_reference
        self.signals = SplSignals()

    def run(self) -> None:
        document = None
        source = None
        error = source_error = ""
        try:
            before = self.path.stat() if isinstance(self.path, Path) else None
            document = (parse_spl(self.path) if self.read_reference is None
                        else parse_spl(self.path, read_reference=self.read_reference))
        except (OSError, ValueError, ET.ParseError, UnicodeError, LookupError) as exc:
            before = None
            error = str(exc)
        try:
            source = read_xml_source(self.path)
        except (OSError, ValueError, UnicodeError, LookupError) as exc:
            source_error = str(exc)
        if before is not None:
            try:
                after = self.path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError("The SPL file changed while it was being read. Reopen it to try again.")
            except (OSError, ValueError) as exc:
                document = None
                source = None
                error = source_error = str(exc)
        self.signals.completed.emit(self, document, source, error, source_error)


class SplTextBrowser(QTextBrowser):
    """Only permit images already read from the bounded SPL media model."""

    def __init__(self) -> None:
        super().__init__()
        self.images: dict[str, QImage] = {}

    def loadResource(self, resource_type, name):
        return self.images.get(name.toString())


class SplViewer(QWidget):
    loaded = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._active_task: SplTask | None = None
        self._tasks: set[SplTask] = set()
        self.document: SplDocument | None = None
        self._pending_find: tuple[int, str, int] | None = None
        self._positions: dict[str, int] = {}
        self._section_items: dict[str, QTreeWidgetItem] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.labeling_page = QWidget()
        self.tabs.addTab(self.labeling_page, "Labeling")
        labeling_layout = QVBoxLayout(self.labeling_page)
        labeling_layout.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        labeling_layout.addWidget(splitter)
        self.sections = QTreeWidget()
        self.sections.setHeaderLabel("Labeling Sections")
        self.sections.itemClicked.connect(self._select_section)
        splitter.addWidget(self.sections)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.summary_tabs = QTabWidget()
        self.summary_tabs.setMaximumHeight(220)
        self.summary, self.summary_form = self._summary_page()
        self.regulatory_summary, self.regulatory_form = self._summary_page()
        self.summary_tabs.addTab(self.summary, "SPL Summary")
        self.summary_tabs.addTab(self.regulatory_summary, "Regulatory Summary")
        right_layout.addWidget(self.summary_tabs)
        self.warning = QLabel()
        self.warning.setTextFormat(Qt.TextFormat.PlainText)
        self.warning.setWordWrap(True)
        self.warning.hide()
        right_layout.addWidget(self.warning)
        self.report = SplTextBrowser()
        self.report.setOpenLinks(False)
        self.report.setOpenExternalLinks(False)
        self.report.anchorClicked.connect(self._open_anchor)
        right_layout.addWidget(self.report, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([200, 700])
        self.source = XmlSourceEdit()
        self.tabs.addTab(self.source, "Original XML")

    @staticmethod
    def _summary_page() -> tuple[QScrollArea, QFormLayout]:
        area = QScrollArea()
        area.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        area.setWidget(content)
        return area, form

    @staticmethod
    def _fill_form(form: QFormLayout, rows: tuple[tuple[str, str], ...]) -> None:
        while form.rowCount():
            form.removeRow(0)
        for label, value in rows:
            field = QLabel(value)
            field.setTextFormat(Qt.TextFormat.PlainText)
            field.setWordWrap(True)
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(label + ":", field)

    def clear_preview(self) -> None:
        self._active_task = None
        self._pending_find = None
        self.document = None
        self._positions.clear()
        self._section_items.clear()
        self.sections.clear()
        self.report.clear()
        self.report.images.clear()
        self.source.clear()
        self._fill_form(self.summary_form, ())
        self._fill_form(self.regulatory_form, ())
        self.warning.hide()

    def set_file(self, path: Path | bytes, read_reference: Callable[[str, int], bytes] | None = None) -> None:
        self.clear_preview()
        self.tabs.setCurrentWidget(self.labeling_page)
        self.report.setPlainText("Loading SPL document...")
        task = SplTask(path, read_reference)
        self._active_task = task
        self._tasks.add(task)
        task.signals.completed.connect(self._completed)
        QThreadPool.globalInstance().start(task)

    def _completed(self, task: SplTask, document: SplDocument | None, source: str | None,
                   error: str, source_error: str) -> None:
        self._tasks.discard(task)
        if task is not self._active_task:
            return
        self._active_task = None
        self.source.setPlainText(source if source is not None else "Unable to read XML source.\n\n" + source_error)
        if error or document is None:
            self.report.setPlainText("Unable to read SPL document.\n\n" + error)
            self.loaded.emit()
            return
        self.document = document
        self._fill_form(self.summary_form, document.fields)
        self._fill_form(self.regulatory_form, document.summary_rows())
        warnings = list(document.warnings)
        total_pixels = 0
        for uri, data in document.images:
            buffer = QBuffer()
            buffer.setData(QByteArray(data))
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            reader = QImageReader(buffer)
            size = reader.size()
            pixels = size.width() * size.height()
            if not size.isValid() or pixels > 20_000_000 or total_pixels + pixels > 40_000_000:
                warnings.append("An SPL image exceeds the supported dimensions or has an invalid format.")
                continue
            image = reader.read()
            if image.isNull():
                warnings.append("An SPL image has an unsupported or invalid format.")
            else:
                self.report.images[uri] = image
                total_pixels += pixels
        if warnings:
            self.warning.setText("\n".join(warnings))
            self.warning.show()
        blocks: list[str] = []

        def append(sections: tuple[SplSection, ...], parent: QTreeWidget | QTreeWidgetItem, depth: int) -> None:
            for section in sections:
                item = QTreeWidgetItem(parent, [section.title])
                item.setData(0, Qt.ItemDataRole.UserRole, section.key)
                self._section_items[section.key] = item
                level = min(6, depth + 2)
                blocks.append('<h{0}><a name="spl-section-{1}"></a>{2}</h{0}>{3}'.format(
                    level, escape(section.key, quote=True), escape(section.title), section.html))
                append(section.children, item, depth + 1)

        append(document.sections, self.sections, 0)
        self.report.setHtml("".join(blocks) or "<p>No labeling sections are available.</p>")
        block = self.report.document().begin()
        while block.isValid():
            fragments = block.begin()
            while not fragments.atEnd():
                fragment = fragments.fragment()
                for name in fragment.charFormat().anchorNames():
                    self._positions[name] = fragment.position()
                fragments += 1
            block = block.next()
        self.sections.expandToDepth(1)
        self.loaded.emit()
        if self._pending_find is not None:
            section, query, ordinal = self._pending_find
            self._pending_find = None
            self.find_section(section, query, ordinal)

    def _select_section(self, item: QTreeWidgetItem, _column: int) -> None:
        self.tabs.setCurrentWidget(self.labeling_page)
        self.report.scrollToAnchor("spl-section-" + str(item.data(0, Qt.ItemDataRole.UserRole)))

    def _open_anchor(self, url) -> None:
        if url.toString().startswith("#"):
            self.report.scrollToAnchor(url.fragment())

    def find_section(self, index: int, query: str, ordinal: int = 0) -> bool:
        if self._active_task is not None:
            self._pending_find = (index, query, ordinal)
            return True
        if self.document is None:
            return False
        sections = self.document.all_sections()
        if not 0 <= index < len(sections):
            return False
        self.tabs.setCurrentWidget(self.labeling_page)
        self.report.scrollToAnchor("spl-section-" + sections[index].key)
        start = self._positions.get("spl-section-" + sections[index].key)
        if start is None:
            return False
        end = (self._positions.get("spl-section-" + sections[index + 1].key,
                                   self.report.document().characterCount() - 1)
               if index + 1 < len(sections) else self.report.document().characterCount() - 1)
        cursor = QTextCursor(self.report.document())
        cursor.setPosition(start)
        for _ in range(ordinal + 1):
            cursor = self.report.document().find(query, cursor)
            if cursor.isNull() or cursor.selectionEnd() > end:
                return False
        self.report.setTextCursor(cursor)
        self.report.ensureCursorVisible()
        self._reveal_tree_item(sections[index].key)
        return True

    def _reveal_tree_item(self, key: str) -> None:
        item = self._section_items.get(key)
        if item is not None:
            parent = item.parent()
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()
            self.sections.setCurrentItem(item)
            self.sections.scrollToItem(item)

    def reveal_position(self, position: int) -> None:
        candidates = [(self._positions.get("spl-section-" + key, -1), key)
                      for key in self._section_items]
        candidates = [candidate for candidate in candidates if 0 <= candidate[0] <= position]
        if candidates:
            self._reveal_tree_item(max(candidates)[1])

    def select_heading(self, key: str) -> bool:
        if self.document is None:
            return False
        for index, section in enumerate(self.document.all_sections()):
            if section.key == key:
                return self.find_section(index, section.title)
        return False
