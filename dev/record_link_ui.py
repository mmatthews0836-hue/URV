"""Qt-only anchor overlays and the two-step user-link workflow."""

from dataclasses import replace
from html import escape
import logging
from pathlib import Path
import sqlite3
from typing import TYPE_CHECKING, Callable, Iterable

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QTextBrowser,
    QTextEdit, QToolTip, QVBoxLayout, QWidget,
)

from file_security import export_destination
from licensing import LicenseFeature, LicenseRequiredError
from licensing_ui import show_license_required
from record_links import (
    LinkManager, LinkProjectUnavailable, PdfLocation, PdfRegion, RecordAnchor, RecordLink, RecordLocation,
    RecordReference, TableLocation, TextLocation, preview_digest,
)

if TYPE_CHECKING:
    from desktop_app import DocumentViewerPane, EctdWindow

logger = logging.getLogger(__name__)
OVERLAY_ROLE = int(QTextFormat.Property.UserProperty) + 174
FONT_ROLE = int(Qt.ItemDataRole.UserRole) + 174
PROJECT_SETTING = "record_links/project_folder"


def _get_project_setting(settings) -> str:
    from user_config import get_bridge
    bridge = get_bridge(settings)
    return str(bridge.value(PROJECT_SETTING, "")) if bridge is not None else str(settings.value(PROJECT_SETTING, ""))


def _save_project_setting(settings, folder: str) -> None:
    from user_config import get_bridge
    bridge = get_bridge(settings)
    if bridge is not None:
        try:
            bridge.set_values({PROJECT_SETTING: folder})
        except OSError as error:
            raise OSError("Unable to remember the link project folder.") from error
        return
    previous = settings.value(PROJECT_SETTING)
    existed = settings.contains(PROJECT_SETTING)
    settings.setValue(PROJECT_SETTING, folder)
    settings.sync()
    if settings.status() != settings.Status.NoError:
        if existed:
            settings.setValue(PROJECT_SETTING, previous)
        else:
            settings.remove(PROJECT_SETTING)
        settings.sync()
        raise OSError("Unable to remember the link project folder.")
TextWidget = QPlainTextEdit | QTextBrowser


def location_label(anchor: RecordAnchor) -> str:
    location = anchor.location
    if isinstance(location, PdfLocation):
        pages = ", ".join(str(region.page + 1) for region in location.regions)
        bounds = location.regions[0].rectangles[0]
        return "PDF page {} at ({:.1f}, {:.1f})".format(pages, bounds[0], bounds[1])
    if isinstance(location, TextLocation):
        return "{}: characters {}-{}".format(location.view, location.start, location.end)
    if isinstance(location, TableLocation):
        return "{}: {}".format(location.view, location.row_values[location.column])
    return "Whole record"


def link_caption(link: RecordLink, target: RecordAnchor) -> str:
    caption = "{} [{}; {}]".format(target.record.title, link.relationship, location_label(target))
    return link.label + " - " + caption if link.label else caption


def tooltip_text(links: list[tuple[RecordLink, RecordAnchor, RecordAnchor]]) -> str:
    return "<qt>" + "<br>".join(
        escape(link_caption(link, target))
        for link, _anchor, target in links
    ) + "</qt>"


class LinkDetailsDialog(QDialog):
    def __init__(self, parent: "EctdWindow", manager: LinkManager, source: RecordAnchor,
                 target: RecordAnchor, link: RecordLink | None = None) -> None:
        super().__init__(parent)
        self.license_manager = parent.license_manager
        self.manager, self.source, self.target, self.link = manager, source, target, link
        self.setWindowTitle("Edit User Link" if link else "Complete User Link")
        self.resize(550, 240)
        layout = QVBoxLayout(self)
        notice = QLabel("Links are stored in the URV project database. Source files are not changed.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        form = QFormLayout()
        for label, anchor in (("Source", source), ("Destination", target)):
            excerpt = " ".join(anchor.text.split())
            if len(excerpt) > 160:
                excerpt = excerpt[:160] + "..."
            value = QLabel(anchor.record.title + "\n" + location_label(anchor) + ("\n" + excerpt if excerpt else ""))
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            form.addRow(label + ":", value)
        self.relationship = QComboBox()
        self.relationship.addItems(manager.relationships())
        self.relationship.setCurrentText(link.relationship if link else "User Defined")
        self.label = QLineEdit(link.label if link else "")
        form.addRow("Relationship:", self.relationship)
        form.addRow("Label:", self.label)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Save Local Link")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        try:
            self.license_manager.require_feature(LicenseFeature.USER_LINKS)
            if self.link is None:
                self.manager.create(self.source, self.target, self.relationship.currentText(), self.label.text())
            else:
                self.manager.update(replace(self.link, relationship=self.relationship.currentText(),
                                            label=self.label.text()))
        except LicenseRequiredError as error:
            show_license_required(self, error)
            return
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.warning("Unable to save a user link: %s", error)
            QMessageBox.warning(self, "Unable to Save User Link", str(error))
            return
        self.accept()


class LinkedRecordsDialog(QDialog):
    def __init__(self, controller: "RecordLinkController", links: list[RecordLink]) -> None:
        super().__init__(controller.window)
        self.controller = controller
        self.links = links
        self.setWindowTitle("User-Linked Records")
        self.resize(900, 420)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(len(links), 6)
        self.table.setHorizontalHeaderLabels(
            ("Source", "Source Location", "Relationship", "Destination", "Destination Location", "Label"))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        for row, link in enumerate(links):
            for column, value in enumerate((
                link.source.record.title, location_label(link.source), link.relationship,
                link.target.record.title, location_label(link.target), link.label,
            )):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        if not links:
            layout.addWidget(QLabel("No links for this record."))
        actions = QHBoxLayout()
        for label, callback, editable in (
            ("Open Source", lambda link: controller.navigate(link.source), False),
            ("Open Destination", lambda link: controller.navigate(link.target), False),
            ("Edit Link", controller.edit, True),
            ("Re-anchor Source", lambda link: controller.reanchor(link, "source"), True),
            ("Re-anchor Destination", lambda link: controller.reanchor(link, "target"), True),
            ("Delete Link", controller.delete, True),
        ):
            locked = editable and not controller.window.license_manager.can_create_links()
            button = QPushButton(label + (" - Professional Feature" if locked else ""))
            button.setEnabled(bool(links) and not locked)
            if locked:
                button.setToolTip("Professional Edition feature")
            button.clicked.connect(lambda _checked=False, action=callback: self._activate(action))
            actions.addWidget(button)
        layout.addLayout(actions)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        if links:
            self.table.selectRow(0)

    def _activate(self, callback: Callable[[RecordLink], None]) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        self.accept()
        self.controller.run(lambda: callback(self.links[row]))


class RecordLinkController(QObject):
    changed = Signal()

    def __init__(self, window: "EctdWindow") -> None:
        super().__init__(window)
        self.window = window
        self.manager: LinkManager | None = None
        self.pending: RecordAnchor | None = None
        self.replacement: tuple[RecordLink, str] | None = None
        self.adapters: list[PaneLinkAdapter] = []

    def protected_roots(self) -> Iterable[Path]:
        return (*self.window._export_roots(), *self.window.library_panel._configured_roots(),
                *(self.manager.source_roots if self.manager is not None else ()),
                *(Path(adapter.pane.document_path).parent for adapter in self.adapters
                  if adapter.pane.document_path is not None
                  and self.window._application_for_pane(adapter.pane) is None))

    def run(self, operation: Callable[[], None]) -> None:
        try:
            operation()
        except LicenseRequiredError as error:
            show_license_required(self.window, error)
        except (OSError, ValueError, sqlite3.Error) as error:
            logger.warning("Unable to use the URV link project: %s", error)
            QMessageBox.warning(self.window, "Unable to Use User Link", str(error))

    def add_tools_actions(self, menu: QMenu) -> None:
        menu.addSeparator()
        menu.addAction("Choose URV Link Project Folder...").triggered.connect(
            lambda: self.run(self.choose_project))
        menu.addAction("Manage User Links...").triggered.connect(
            lambda: self.run(lambda: self.browse(None)))
        menu.addAction("Cancel Pending User Link").triggered.connect(self.cancel)
        QTimer.singleShot(0, lambda: self.run(lambda: self.ensure_project(prompt=False)))

    def choose_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self.window, "Choose URV Link Project Folder (outside source submissions)",
            _get_project_setting(self.window.settings))
        if folder:
            manager = LinkManager(Path(folder), self.protected_roots, identity_registry=self.window.identity_registry)
            manager.links()
            _save_project_setting(self.window.settings, str(manager.path.parent))
            self.manager = manager
            self.cancel()
            self.changed.emit()
            self.window.statusBar().showMessage("Link project: " + str(manager.path), 8000)

    def ensure_project(self, prompt: bool = True) -> LinkManager | None:
        if self.manager is None:
            saved = _get_project_setting(self.window.settings)
            if saved:
                while True:
                    try:
                        self.manager = LinkManager(Path(saved), self.protected_roots, require_existing=True,
                                                   identity_registry=self.window.identity_registry)
                        break
                    except LinkProjectUnavailable as error:
                        logger.warning("Unable to restore the URV link project: %s", error)
                        choice = self._missing_project_choice(saved, str(error))
                        if choice == "choose":
                            self.choose_project()
                            break
                        if choice != "retry":
                            break
            elif prompt:
                self.choose_project()
        return self.manager

    def _missing_project_choice(self, folder: str, reason: str) -> str:
        dialog = QMessageBox(
            QMessageBox.Icon.Warning, "URV Link Project Unavailable",
            "{}\n\nSaved project folder:\n{}\n\n"
            "Restore the original folder and database, then choose Retry. "
            "Choosing a folder without a link database creates a new, empty project; "
            "previous links will not be transferred.".format(reason, folder),
            parent=self.window,
        )
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        choose = dialog.addButton("Choose Another Folder", QMessageBox.ButtonRole.ActionRole)
        retry = dialog.addButton("Retry", QMessageBox.ButtonRole.ActionRole)
        cancel = dialog.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() is choose:
            return "choose"
        if dialog.clickedButton() is retry:
            return "retry"
        return "cancel"

    def attach(self, pane: "DocumentViewerPane") -> None:
        adapter = PaneLinkAdapter(self, pane)
        self.adapters.append(adapter)
        pane.destroyed.connect(lambda: self.adapters.remove(adapter))

    def cancel(self) -> None:
        self.pending = None
        self.replacement = None
        self.window.statusBar().showMessage("No pending user link.", 3000)

    def begin(self, anchor: RecordAnchor) -> None:
        self.window.license_manager.require_feature(LicenseFeature.USER_LINKS)
        if self.ensure_project() is None:
            return
        anchor.check_source()
        self.pending, self.replacement = anchor, None
        self.window.statusBar().showMessage(
            "Link source captured. Open the destination, then right-click > Complete Link Here.", 0)

    def complete(self, anchor: RecordAnchor) -> None:
        self.window.license_manager.require_feature(LicenseFeature.USER_LINKS)
        manager = self.ensure_project()
        if manager is None:
            return
        anchor.check_source()
        if self.replacement is not None:
            link, endpoint = self.replacement
            manager.update(replace(link, **{endpoint: anchor}))
        elif self.pending is not None:
            self.pending.check_source()
            dialog = LinkDetailsDialog(self.window, manager, self.pending, anchor)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
        else:
            raise ValueError("Create a source anchor before completing a link.")
        self.cancel()
        self.changed.emit()
        self.window.statusBar().showMessage("User link saved in the URV project. Source files unchanged.", 5000)

    def reanchor(self, link: RecordLink, endpoint: str) -> None:
        self.window.license_manager.require_feature(LicenseFeature.USER_LINKS)
        self.pending = None
        self.replacement = link, endpoint
        self.window.statusBar().showMessage(
            "Select a new {} location, then right-click > Complete Link Here.".format(endpoint), 0)

    def edit(self, link: RecordLink) -> None:
        self.window.license_manager.require_feature(LicenseFeature.USER_LINKS)
        manager = self.ensure_project()
        if manager is None:
            return
        dialog = LinkDetailsDialog(self.window, manager, link.source, link.target, link)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.changed.emit()

    def delete(self, link: RecordLink) -> None:
        self.window.license_manager.require_feature(LicenseFeature.USER_LINKS)
        manager = self.ensure_project()
        if manager is not None and QMessageBox.question(
            self.window, "Delete User Link", "Delete this link from the URV project? Source files will not change.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Yes:
            manager.delete(link.id)
            for adapter in self.adapters:
                if adapter.destination in (link.source, link.target):
                    adapter.destination = None
            self.changed.emit()

    def browse(self, record: RecordReference | None, links: list[RecordLink] | None = None) -> None:
        manager = self.ensure_project()
        if manager is not None:
            LinkedRecordsDialog(self, links if links is not None else manager.links(
                record.record_id if record else None)).exec()

    def navigate(self, anchor: RecordAnchor) -> None:
        anchor.check_source()
        manager = self.ensure_project()
        if manager is None:
            return
        export_destination(manager.path, (Path(anchor.record.application_path),))
        pane = self.window._open_user_link_record(anchor.record)
        if isinstance(anchor.location, RecordLocation):
            self.window.statusBar().showMessage("Linked destination: " + anchor.record.title, 5000)
        elif pane is not None:
            adapter = next(adapter for adapter in self.adapters if adapter.pane is pane)
            adapter.navigate(anchor)
        else:
            raise ValueError("This exact anchor has no supported document preview.")

    def add_menu(self, menu: QMenu, anchor: RecordAnchor,
                 hits: list[tuple[RecordLink, RecordAnchor, RecordAnchor]]) -> None:
        menu.addSeparator()
        menu.setToolTipsVisible(True)
        allowed = self.window.license_manager.can_create_links()
        create = menu.addAction("Create Link From Here" + ("" if allowed else " - Professional Feature"))
        create.setEnabled(allowed)
        if not allowed:
            create.setToolTip("Professional Edition feature")
        create.triggered.connect(
            lambda: self.run(lambda: self.begin(anchor)))
        complete = menu.addAction("Complete Link Here")
        complete.setEnabled(allowed and (self.pending is not None or self.replacement is not None))
        if not allowed:
            complete.setToolTip("Professional Edition feature")
        complete.triggered.connect(lambda: self.run(lambda: self.complete(anchor)))
        menu.addAction("View Linked Records").triggered.connect(
            lambda: self.run(lambda: self.browse(anchor.record, [value[0] for value in hits] if hits else None)))
        deletion = menu.addMenu("Delete Link")
        deletion.setEnabled(allowed and bool(hits))
        if not allowed:
            deletion.setTitle("Delete Link - Professional Feature")
            deletion.menuAction().setToolTip("Professional Edition feature")
        for link, _source, destination in hits:
            deletion.addAction(link_caption(link, destination)).triggered.connect(
                lambda _checked=False, value=link: self.run(lambda: self.delete(value)))

    def tree_menu(self, menu: QMenu, record: RecordReference | None) -> None:
        if record is not None:
            links = self.manager.links(record.record_id) if self.manager is not None else []
            anchor = RecordAnchor(record, RecordLocation())
            hits = [(link, link.source, link.target)
                    if self.manager is not None and self.manager.endpoint_matches(link, "source", record.record_id)
                    else (link, link.target, link.source) for link in links]
            self.add_menu(menu, anchor, hits)


class PaneLinkAdapter(QObject):
    def __init__(self, controller: RecordLinkController, pane: "DocumentViewerPane") -> None:
        super().__init__(pane)
        self.controller, self.pane = controller, pane
        self.pending_destination: RecordAnchor | None = None
        self.destination: RecordAnchor | None = None
        self.cached_links: list[RecordLink] = []
        self._refreshing = False
        self._press: QPoint | None = None
        self._preview_versions: dict[str, tuple[int, str]] = {}
        self.text_widgets: dict[str, TextWidget] = {
            "text": pane.text_preview, "icsr_source": pane.icsr_source,
            "icsr_report": pane.icsr_report, "stf_source": pane.stf_preview.source,
            "stf_overview": pane.stf_preview.overview, "define_inventory": pane.define_inventory,
            "define_dataset_text": pane.define_dataset_text, "define_detail_documents": pane.define_detail_documents,
            "spl_report": pane.spl_preview.report, "spl_source": pane.spl_preview.source,
        }
        self.tables = {"define_grid": pane.define_grid, "define_variable_table": pane.define_variable_table}
        self._views: dict[QObject, str] = {}
        for name, widget in {**self.text_widgets, **self.tables}.items():
            self._views[widget.viewport()] = name
            self._views[widget] = name
            widget.installEventFilter(self)
            widget.viewport().installEventFilter(self)
            widget.viewport().setMouseTracking(True)
            if isinstance(widget, (QPlainTextEdit, QTextBrowser)):
                widget.textChanged.connect(self.schedule)
            else:
                widget.itemChanged.connect(self.schedule)
        self._views[pane.pdf_view.viewport()] = "pdf"
        self._views[pane.pdf_view] = "pdf"
        self._views[pane.message_page] = "record"
        self._views[pane.empty_content_page] = "record"
        self._views[pane.dataset_preview.table.viewport()] = "record"
        self._views[pane.dataset_preview.summary] = "record"
        for widget in (pane.pdf_view, pane.pdf_view.viewport(), pane.message_page, pane.empty_content_page,
                       pane.dataset_preview.table.viewport(), pane.dataset_preview.summary):
            widget.installEventFilter(self)
        pane.viewer_stack.currentChanged.connect(self.schedule)
        pane.pdf_document.statusChanged.connect(self.schedule)
        pane.view_state_changed.connect(self.schedule)
        pane.document_availability_changed.connect(self.schedule)
        pane.stf_preview.currentChanged.connect(self.schedule)
        pane.dataset_preview.loaded.connect(self.schedule)
        pane.spl_preview.loaded.connect(self.schedule)
        pane.spl_preview.tabs.currentChanged.connect(self.schedule)
        pane.spl_preview.sections.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        pane.spl_preview.sections.customContextMenuRequested.connect(self._spl_section_menu)
        pane.dataset_preview.anchor_requested.connect(
            lambda anchor: controller.run(lambda: controller.navigate(anchor)))
        pane.icsr_tabs.currentChanged.connect(self.schedule)
        pane._icsr_highlight_timer.timeout.connect(self.schedule)
        controller.changed.connect(self.schedule)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.timeout.connect(lambda: controller.run(self.refresh))
        self.link_action = pane.user_links_action
        self.link_action.triggered.connect(
            lambda: controller.run(lambda: controller.browse(self.record())))
        self.schedule()

    def _spl_section_menu(self, position: QPoint) -> None:
        tree = self.pane.spl_preview.sections
        item = tree.itemAt(position)
        if item is None:
            return

        def show_menu() -> None:
            if not self.pane.spl_preview.select_heading(str(item.data(0, Qt.ItemDataRole.UserRole))):
                raise ValueError("The SPL section is unavailable.")
            anchor = self.capture("spl_report", QPoint())
            menu = QMenu(tree)
            self.controller.add_menu(menu, anchor, [])
            menu.exec(tree.viewport().mapToGlobal(position))

        self.controller.run(show_menu)

    def schedule(self, *_args: object) -> None:
        if not self._refreshing:
            self.refresh_timer.start(0)

    def record(self) -> RecordReference | None:
        path = self.pane.document_path
        if path is None:
            return None
        application = self.pane.study_application or self.controller.window._application_for_pane(self.pane)
        reference = RecordReference.for_path(application.folder_path if application else path.parent, path, path.name)
        selected = self.controller.window._link_record_for_item(self.controller.window.tree.currentItem())
        if selected is not None and selected.record_id == reference.record_id:
            reference = selected
        if application is None and reference.document_id is not None:
            reference = replace(reference, record_id="standalone:" + reference.document_id)
        return reference

    def _digest(self, view: str) -> str:
        widget = self.text_widgets[view]
        revision = widget.document().revision()
        previous = self._preview_versions.get(view)
        if previous is None or previous[0] != revision:
            previous = revision, preview_digest(widget.toPlainText())
            self._preview_versions[view] = previous
        return previous[1]

    def _dataset(self, view: str) -> str | None:
        if view in ("define_variable_table", "define_dataset_text", "define_detail_documents"):
            dataset = self.pane._selected_define_dataset
            return dataset.name if dataset is not None else None
        return None

    def _loading(self) -> bool:
        return any(task is not None for task in (
            self.pane._active_define_task, self.pane._active_icsr_task, self.pane.stf_preview._active_task,
            self.pane.spl_preview._active_task,
        ))

    @staticmethod
    def _row(table: QTableWidget, row: int) -> tuple[str, ...]:
        return tuple(table.item(row, column).text() if table.item(row, column) is not None else ""
                     for column in range(table.columnCount()))

    def capture(self, view: str, position: QPoint) -> RecordAnchor:
        record = self.record()
        if record is None:
            raise ValueError("Open a record before creating an anchor.")
        if view == "record":
            return RecordAnchor(record, RecordLocation())
        if self._loading():
            raise ValueError("Wait for the document preview to finish loading.")
        stat = Path(record.document_path).stat() if record.document_path is not None else None
        stamp = (stat.st_size, stat.st_mtime_ns) if stat is not None else None
        if view in self.text_widgets:
            widget = self.text_widgets[view]
            cursor = widget.textCursor()
            if not cursor.hasSelection():
                cursor = widget.cursorForPosition(position)
            study = self.pane.stf_preview._study if view == "stf_overview" else None
            location = TextLocation(view, cursor.selectionStart(), cursor.selectionEnd(),
                                    self._digest(view), self._dataset(view), study.key if study else None)
            return RecordAnchor(record, location, cursor.selectedText(), stamp)
        if view in self.tables:
            table = self.tables[view]
            index = table.indexAt(position)
            if not index.isValid():
                return RecordAnchor(record, RecordLocation())
            values = self._row(table, index.row())
            return RecordAnchor(record, TableLocation(view, values, index.column(), self._dataset(view)),
                                values[index.column()], stamp)
        if view == "pdf":
            regions = []
            texts = []
            for page, selection in self.pane.pdf_view._selection:
                regions.append(PdfRegion(page, tuple(
                    (rect.x(), rect.y(), rect.width(), rect.height())
                    for polygon in selection.bounds() for rect in (polygon.boundingRect(),)
                ), selection.startIndex(), selection.endIndex() - selection.startIndex()))
                texts.append(selection.text())
            if not regions:
                point = self.pane.pdf_view.pdf_position(position)
                if point is None:
                    raise ValueError("Select a location inside a PDF page.")
                page, coordinates = point
                size = self.pane.pdf_document.pagePointSize(page)
                x, y = max(0., coordinates.x() - 3), max(0., coordinates.y() - 3)
                regions.append(PdfRegion(page, ((x, y, min(6., size.width() - x), min(6., size.height() - y)),)))
            return RecordAnchor(record, PdfLocation(tuple(regions)), "\n".join(texts), stamp)
        return RecordAnchor(record, RecordLocation())

    def _entries(self) -> list[tuple[RecordLink, RecordAnchor, RecordAnchor]]:
        record = self.record()
        if record is None:
            return []
        result = []
        seen: set[tuple[str, RecordAnchor]] = set()
        for link in self.cached_links:
            for anchor, target in ((link.source, link.target), (link.target, link.source)):
                key = link.id, anchor
                if anchor.record.record_id == record.record_id and key not in seen:
                    seen.add(key)
                    result.append((link, anchor, target))
        return result

    def hits(self, view: str, position: QPoint) -> list[tuple[RecordLink, RecordAnchor, RecordAnchor]]:
        from PySide6.QtCore import QRectF
        hits = []
        for entry in self._entries():
            _link, anchor, _target = entry
            location = anchor.location
            if view == "pdf" and isinstance(location, PdfLocation):
                point = self.pane.pdf_view.pdf_position(position)
                if point is not None and any(
                    region.page == point[0] and any(QRectF(*rect).adjusted(-2, -2, 2, 2).contains(point[1])
                                                   for rect in region.rectangles)
                    for region in location.regions
                ):
                    hits.append(entry)
            elif view in self.text_widgets and isinstance(location, TextLocation) and location.view == view:
                widget = self.text_widgets[view]
                if location.dataset == self._dataset(view) and location.digest == self._digest(view):
                    cursor_position = widget.cursorForPosition(position).position()
                    if location.start <= cursor_position <= location.end:
                        hits.append(entry)
            elif view in self.tables and isinstance(location, TableLocation) and location.view == view:
                table = self.tables[view]
                index = table.indexAt(position)
                if (index.isValid() and index.column() == location.column
                        and location.dataset == self._dataset(view)
                        and self._row(table, index.row()) == location.row_values):
                    hits.append(entry)
        return hits

    def refresh(self) -> None:
        from PySide6.QtCore import QRectF
        self._refreshing = True
        try:
            record = self.record()
            manager = self.controller.manager
            self.cached_links = manager.links(record.record_id) if manager is not None and record else []
            self.link_action.setEnabled(record is not None and record.document_path is not None
                                        and Path(record.document_path).is_file())
            self.link_action.setToolTip("{} user links, stored outside source files.".format(len(self.cached_links)))
            self.pane.dataset_preview.summary.set_user_links([
                (link_caption(link, link.target if manager.endpoint_matches(link, "source", record.record_id)
                              else link.source),
                 link.target if manager.endpoint_matches(link, "source", record.record_id) else link.source)
                for link in self.cached_links
            ] if record is not None else [])
            if self.destination is not None and (
                record is None or self.destination.record.record_id != record.record_id
            ):
                self.destination = None
            entries = [entry[1] for entry in self._entries()]
            if self.destination is not None:
                entries.append(self.destination)
            pdf_rectangles = []
            for anchor in entries:
                if isinstance(anchor.location, PdfLocation):
                    for region in anchor.location.regions:
                        pdf_rectangles.extend(
                            (region.page, QRectF(*rect), anchor == self.destination)
                            for rect in region.rectangles)
            self.pane.pdf_view.user_link_regions = pdf_rectangles
            self.pane.pdf_view.viewport().update()
            for view, widget in self.text_widgets.items():
                selections = [selection for selection in widget.extraSelections()
                              if not selection.format.property(OVERLAY_ROLE)]
                digest = self._digest(view)
                for anchor in entries:
                    location = anchor.location
                    if (not isinstance(location, TextLocation) or location.view != view
                            or location.digest != digest or location.dataset != self._dataset(view)):
                        continue
                    selection = QTextEdit.ExtraSelection()
                    cursor = QTextCursor(widget.document())
                    cursor.setPosition(location.start)
                    cursor.setPosition(location.end, QTextCursor.MoveMode.KeepAnchor)
                    if location.start == location.end:
                        cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
                    selection.cursor = cursor
                    selection.format.setProperty(OVERLAY_ROLE, True)
                    selection.format.setUnderlineStyle(selection.format.UnderlineStyle.SingleUnderline)
                    selection.format.setUnderlineColor(QColor("#4488bb"))
                    if anchor == self.destination:
                        selection.format.setBackground(QColor(255, 190, 45, 100))
                    selections.append(selection)
                widget.setExtraSelections(selections)
            for view, table in self.tables.items():
                for row in range(table.rowCount()):
                    for column in range(table.columnCount()):
                        item = table.item(row, column)
                        if item is None:
                            continue
                        original = item.data(FONT_ROLE)
                        if isinstance(original, QFont):
                            item.setFont(original)
                            item.setData(FONT_ROLE, None)
                        if any(isinstance(anchor.location, TableLocation)
                               and anchor.location.view == view and anchor.location.column == column
                               and anchor.location.dataset == self._dataset(view)
                               and anchor.location.row_values == self._row(table, row) for anchor in entries):
                            item.setData(FONT_ROLE, item.font())
                            font = QFont(item.font())
                            font.setUnderline(True)
                            item.setFont(font)
            if self.pending_destination is not None and not self._loading():
                self._finish_navigation()
        finally:
            self._refreshing = False

    def _select_view(self, location: TextLocation | TableLocation) -> None:
        pane, view = self.pane, location.view
        if location.dataset is not None:
            matches = [dataset for dataset in pane._define_datasets if dataset.name == location.dataset]
            if len(matches) != 1:
                raise ValueError("The anchor's dataset is missing or ambiguous.")
            pane.show_define_dataset(matches[0])
        elif view == "define_inventory" or view == "define_grid":
            pane.show_define_inventory()
        elif view == "text":
            if pane.document_path is not None and pane.document_path.name.casefold() == "define.xml":
                pane._show_define_source()
            else:
                pane.viewer_stack.setCurrentWidget(pane.text_preview)
        elif view.startswith("icsr"):
            pane.viewer_stack.setCurrentWidget(pane.icsr_tabs)
            pane.icsr_tabs.setCurrentWidget(pane.icsr_raw_page if view == "icsr_source" else pane.icsr_report)
        elif view.startswith("spl"):
            pane.viewer_stack.setCurrentWidget(pane.spl_preview)
            pane.spl_preview.tabs.setCurrentWidget(
                pane.spl_preview.source if view == "spl_source" else pane.spl_preview.labeling_page)
        elif view.startswith("stf"):
            pane.viewer_stack.setCurrentWidget(pane.stf_preview)
            if isinstance(location, TextLocation) and location.study_key is not None:
                from study_tagging import build_study_catalog
                if pane.study_application is None:
                    raise ValueError("Load the containing application to open this study anchor.")
                studies = [study for study in build_study_catalog(pane.study_application).studies
                           if study.key == location.study_key]
                if len(studies) != 1:
                    raise ValueError("The anchor's study is missing or ambiguous.")
                pane.stf_preview.show_study(studies[0])
            pane.stf_preview.setCurrentIndex(1 if view == "stf_source" else 0)

    def navigate(self, anchor: RecordAnchor) -> None:
        self.destination = None
        self.pending_destination = anchor
        self.schedule()

    def _finish_navigation(self) -> None:
        from PySide6.QtCore import QPointF
        anchor = self.pending_destination
        if anchor is None:
            return
        record = self.record()
        if record is None or record.record_id != anchor.record.record_id:
            self.pending_destination = None
            raise ValueError("The destination record changed before its anchor could be opened.")
        try:
            anchor.check_source()
        except (OSError, ValueError):
            self.pending_destination = None
            raise
        location = anchor.location
        if isinstance(location, PdfLocation):
            if self.pane.pdf_document.status() != self.pane.pdf_document.Status.Ready:
                if self.pane.pdf_document.status() == self.pane.pdf_document.Status.Loading:
                    return
                self.pending_destination = None
                raise ValueError("The destination does not have an available PDF preview.")
            self.pending_destination = None
            if any(region.page >= self.pane.pdf_document.pageCount() for region in location.regions):
                raise ValueError("The destination page no longer exists.")
            text = []
            for region in location.regions:
                if region.start is not None:
                    selection = self.pane.pdf_document.getSelectionAtIndex(region.page, region.start, region.length)
                    text.append(selection.text())
            if text and "\n".join(text) != anchor.text:
                raise ValueError("The PDF text no longer matches this anchor. Re-anchor the link.")
            region = location.regions[0]
            self.pane.pdf_view.clear_text_selection()
            self.pane.pdf_view.pageNavigator().jump(
                region.page, QPointF(region.rectangles[0][0], region.rectangles[0][1]), self.pane.zoom_factor)
        elif isinstance(location, (TextLocation, TableLocation)):
            self.pending_destination = None
            self._select_view(location)
            if isinstance(location, TextLocation):
                widget = self.text_widgets[location.view]
                if location.digest != self._digest(location.view):
                    raise ValueError("The destination preview changed. Re-anchor this link; its old position was not used.")
                cursor = QTextCursor(widget.document())
                if location.end >= widget.document().characterCount():
                    raise ValueError("The destination text position no longer exists.")
                cursor.setPosition(location.start)
                cursor.setPosition(location.end, QTextCursor.MoveMode.KeepAnchor)
                if cursor.selectedText() != anchor.text:
                    raise ValueError("The destination text no longer matches the saved anchor.")
                widget.setTextCursor(cursor)
                widget.ensureCursorVisible()
                if location.view == "spl_report":
                    self.pane.spl_preview.reveal_position(location.start)
                widget.setFocus()
            else:
                table = self.tables[location.view]
                rows = [row for row in range(table.rowCount()) if self._row(table, row) == location.row_values]
                if len(rows) != 1:
                    raise ValueError("The destination table row is missing or ambiguous.")
                item = table.item(rows[0], location.column)
                if item is None:
                    raise ValueError("The destination table cell is unavailable.")
                table.setCurrentItem(item)
                table.scrollToItem(item)
                table.setFocus()
        self.destination = anchor
        self.refresh_timer.start(0)

    def _follow(self, hits: list[tuple[RecordLink, RecordAnchor, RecordAnchor]], global_position: QPoint) -> None:
        if len(hits) == 1:
            self.controller.run(lambda: self.controller.navigate(hits[0][2]))
        else:
            menu = QMenu(self.pane)
            for link, _anchor, target in hits:
                menu.addAction(link_caption(link, target)).triggered.connect(
                    lambda _checked=False, value=target: self.controller.run(lambda: self.controller.navigate(value)))
            menu.exec(global_position)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        view = self._views.get(watched)
        if view is None:
            return False
        if event.type() == QEvent.Type.ContextMenu:
            def show_menu() -> None:
                anchor = self.capture(view, event.pos())
                widget = self.text_widgets.get(view)
                menu = widget.createStandardContextMenu() if widget is not None else QMenu(self.pane)
                self.controller.add_menu(menu, anchor, self.hits(view, event.pos()))
                menu.exec(event.globalPos())
            self.controller.run(show_menu)
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position().toPoint()
        elif event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            position = event.position().toPoint()
            click = self._press is not None and (position - self._press).manhattanLength() < 10
            self._press = None
            hits = self.hits(view, position) if click else []
            if hits:
                if view == "pdf":
                    self.pane.pdf_view.clear_text_selection()
                self._follow(hits, event.globalPosition().toPoint())
                return True
        elif event.type() == QEvent.Type.MouseMove and not event.buttons():
            hits = self.hits(view, event.position().toPoint())
            if hits:
                QToolTip.showText(event.globalPosition().toPoint(), tooltip_text(hits), self.pane)
                if isinstance(watched, QWidget):
                    watched.setCursor(Qt.CursorShape.PointingHandCursor)
                return True
            QToolTip.hideText()
            if view != "pdf" and isinstance(watched, QWidget):
                watched.unsetCursor()
        elif event.type() == QEvent.Type.Leave:
            QToolTip.hideText()
        return False
