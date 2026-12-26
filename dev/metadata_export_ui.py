"""Field selection and non-blocking metadata export."""

import logging
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from metadata_export import ExportRecord, FIELDS, export_metadata

logger = logging.getLogger(__name__)


class ExportCancelled(Exception):
    pass


class ExportSignals(QObject):
    progress = Signal(int)
    finished = Signal(str)


class ExportTask(QRunnable):
    def __init__(self, path: Path, count: int, fields: tuple[str, ...], roots: tuple[Path, ...]):
        super().__init__()
        self.path, self.count, self.fields, self.roots = path, count, fields, roots
        self.queue: Queue[ExportRecord] = Queue(maxsize=32)
        self.cancelled = Event()
        self.signals = ExportSignals()

    def run(self) -> None:
        def records():
            for _ in range(self.count):
                while not self.cancelled.is_set():
                    try:
                        yield self.queue.get(timeout=0.1)
                        break
                    except Empty:
                        continue
                else:
                    raise ExportCancelled()
            if self.cancelled.is_set():
                raise ExportCancelled()

        try:
            def progress(count: int) -> None:
                if count % 64 == 0 or count == self.count:
                    self.signals.progress.emit(count)

            export_metadata(self.path, records(), self.count, self.fields, self.roots,
                            progress)
        except ExportCancelled:
            self.signals.finished.emit("cancelled")
        except Exception as error:
            logger.exception("Metadata export failed")
            self.signals.finished.emit(str(error) or type(error).__name__)
        else:
            self.signals.finished.emit("")


class MetadataExportDialog(QDialog):
    def __init__(
        self, count: int, read_record: Callable[[int, tuple[str, ...]], ExportRecord],
        protected_roots: Iterable[Path], parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export Metadata to JSON")
        self.count, self.read_record = count, read_record
        self.roots = tuple(protected_roots)
        self.task: Optional[ExportTask] = None
        self.next_record = 0
        self.producer_error = ""
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"{count} selected record(s)."))
        row = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setPlaceholderText("Choose a JSON file")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path)
        row.addWidget(browse)
        layout.addLayout(row)
        self.checkboxes: dict[str, QCheckBox] = {}
        for field in FIELDS:
            checkbox = QCheckBox(field.display_name)
            checkbox.setChecked(True)
            self.checkboxes[field.internal_name] = checkbox
            layout.addWidget(checkbox)
        notice = QLabel("Parsed Text uses already cached text only; unavailable text is exported as null.")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.progress = QProgressBar()
        self.progress.setRange(0, count)
        self.progress.hide()
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        self.start_button = QPushButton("Export")
        self.start_button.clicked.connect(self._start)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.feed_timer = QTimer(self)
        self.feed_timer.timeout.connect(self._feed)
        self.progress_timer = QTimer(self)
        self.progress_timer.setSingleShot(True)
        self.progress_timer.timeout.connect(self.progress.show)
        self.resize(520, 460)

    def _browse(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Metadata to JSON", self.path.text() or "metadata.json", "JSON files (*.json)")
        if filename:
            self.path.setText(filename)

    def _start(self) -> None:
        filename = self.path.text().strip()
        if not filename:
            QMessageBox.warning(self, "Export Metadata", "Choose an output JSON file.")
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".json")
        fields = tuple(name for name, checkbox in self.checkboxes.items() if checkbox.isChecked())
        self.task = ExportTask(path, self.count, fields, self.roots)
        self.task.signals.progress.connect(self.progress.setValue)
        self.task.signals.finished.connect(self._finished)
        self.start_button.setEnabled(False)
        self.path.setEnabled(False)
        for checkbox in self.checkboxes.values():
            checkbox.setEnabled(False)
        self.progress_timer.start(2000)
        QThreadPool.globalInstance().start(self.task)
        self.feed_timer.start(5)

    def _feed(self) -> None:
        task = self.task
        if task is None or task.cancelled.is_set():
            self.feed_timer.stop()
            return
        try:
            for _ in range(16):
                if self.next_record >= self.count or task.queue.full():
                    break
                record = self.read_record(self.next_record, task.fields)
                try:
                    task.queue.put_nowait(record)
                except Full:
                    break
                self.next_record += 1
        except Exception as error:
            logger.exception("Unable to gather metadata for export")
            self.producer_error = str(error) or type(error).__name__
            task.cancelled.set()
            self.feed_timer.stop()
        if self.next_record == self.count:
            self.feed_timer.stop()

    def _finished(self, error: str) -> None:
        self.feed_timer.stop()
        self.progress_timer.stop()
        task = self.task
        self.task = None
        if task is None:
            return
        if self.producer_error:
            QMessageBox.warning(self, "Metadata Export Failed", self.producer_error)
            self.producer_error = ""
            self._reset()
        elif error == "cancelled":
            super().reject()
        elif error:
            QMessageBox.warning(self, "Metadata Export Failed", error)
            self._reset()
        else:
            QMessageBox.information(self, "Metadata Export Complete",
                                    f"Exported {self.count} record(s) to:\n{task.path}")
            self.accept()

    def _reset(self) -> None:
        self.next_record = 0
        self.progress.setValue(0)
        self.progress.hide()
        self.start_button.setEnabled(True)
        self.path.setEnabled(True)
        for checkbox in self.checkboxes.values():
            checkbox.setEnabled(True)

    def reject(self) -> None:
        if self.task is not None:
            self.task.cancelled.set()
            self.feed_timer.stop()
            self.cancel_button.setEnabled(False)
        else:
            super().reject()
