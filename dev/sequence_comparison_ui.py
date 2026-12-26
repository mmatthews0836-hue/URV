"""Read-only viewer tab for a dynamically generated sequence comparison."""

import logging
from pathlib import Path
from threading import Event
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from sequence_comparison import SequenceComparison, compare_sequences, export_sequence_comparison, format_sequence_comparison
from hidden_records import HiddenVisibility
from submission_model import SubmissionModel, SubmissionSequence

logger = logging.getLogger(__name__)


class _ComparisonSignals(QObject):
    completed = Signal(object, object, str)


class _ComparisonTask(QRunnable):
    def __init__(self, application: SubmissionModel, previous: SubmissionSequence,
                 current: SubmissionSequence, visibility: Optional[HiddenVisibility] = None) -> None:
        super().__init__()
        self.application = application
        self.previous = previous
        self.current = current
        self.visibility = visibility
        self.cancelled = Event()
        self.signals = _ComparisonSignals()

    def run(self) -> None:
        report = None
        error = ""
        try:
            report = compare_sequences(self.application, self.previous, self.current, self.cancelled, self.visibility)
        except InterruptedError:
            return
        except (OSError, ValueError, RuntimeError) as exc:
            logger.warning("Unable to generate sequence comparison: %s", type(exc).__name__)
            error = str(exc)
        self.signals.completed.emit(self, report, error)


class SequenceComparisonPane(QWidget):
    def __init__(self, application: SubmissionModel, previous: SubmissionSequence,
                 current: SubmissionSequence, protected_roots: Callable[[], Iterable[Path]],
                 parent: Optional[QWidget] = None, visibility: Optional[HiddenVisibility] = None) -> None:
        super().__init__(parent)
        self.protected_roots = protected_roots
        self.report: Optional[SequenceComparison] = None
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.txt_button = QPushButton("Save report as TXT")
        self.html_button = QPushButton("Save report as HTML")
        for button, file_format in ((self.txt_button, "txt"), (self.html_button, "html")):
            button.setEnabled(False)
            button.clicked.connect(lambda _checked=False, fmt=file_format: self._export(fmt))
            controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)
        self.status = QLabel("Comparing indexed documents...")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)
        self._task: Optional[_ComparisonTask] = _ComparisonTask(application, previous, current, visibility)
        self._task.signals.completed.connect(self._completed)
        QThreadPool.globalInstance().start(self._task)

    def cancel(self) -> None:
        if self._task is not None:
            self._task.cancelled.set()

    def _completed(self, task: _ComparisonTask, report: Optional[SequenceComparison], error: str) -> None:
        if task is not self._task:
            return
        self._task = None
        if error or report is None:
            self.status.setText("Unable to generate sequence comparison: " + error)
            return
        self.report = report
        self.preview.setPlainText(format_sequence_comparison(report))
        self.status.setText("Comparison complete." if not report.warnings else
                            "Comparison complete with warnings; review the report.")
        self.txt_button.setEnabled(True)
        self.html_button.setEnabled(True)

    def _export(self, file_format: str) -> None:
        if self.report is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Sequence Comparison", "sequence-comparison." + file_format,
            "Text files (*.txt)" if file_format == "txt" else "HTML files (*.html)",
        )
        if not filename:
            return
        try:
            export_sequence_comparison(self.report, Path(filename), file_format, self.protected_roots())
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning("Unable to export sequence comparison: %s", type(error).__name__)
            QMessageBox.warning(self, "Export Failed", str(error))
            return
        self.status.setText("Report saved to {}.".format(filename))
