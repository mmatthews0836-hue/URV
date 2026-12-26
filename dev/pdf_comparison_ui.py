"""Viewer tab for PDF comparison reports."""

import json
import logging
from pathlib import Path
import sys
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from pdf_comparison import export_pdf_comparison

logger = logging.getLogger(__name__)
MAX_WORKER_OUTPUT = 64 * 1024 * 1024


class PdfComparisonPane(QWidget):
    def __init__(self, older: Path, newer: Path, protected_roots: Callable[[], Iterable[Path]],
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.protected_roots = protected_roots
        self.report: Optional[str] = None
        self._buffer = bytearray()
        self._finished = False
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
        search = QHBoxLayout()
        search.addWidget(QLabel("Find in report:"))
        self.search_field = QLineEdit()
        self.search_field.setAccessibleName("Find in comparison report")
        self.search_field.returnPressed.connect(self._find_next)
        search.addWidget(self.search_field)
        previous = QPushButton("Previous")
        previous.clicked.connect(self._find_previous)
        search.addWidget(previous)
        next_button = QPushButton("Next")
        next_button.clicked.connect(self._find_next)
        search.addWidget(next_button)
        layout.addLayout(search)
        self.search_status = QLabel()
        self.search_status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.search_status)
        self.status = QLabel("Comparing PDF text...")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)

        self._process = QProcess(self)
        self._timer = QTimer(self._process)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120_000)
        self._timer.timeout.connect(self._timeout)
        self._process.started.connect(self._timer.start)
        self._process.readyReadStandardOutput.connect(self._read_output)
        self._process.errorOccurred.connect(self._process_error)
        self._process.finished.connect(self._process_finished)
        args = ["--pdf-comparison-worker"]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(__file__).with_name("desktop_app.py")))
        self._process.start(sys.executable, args)
        self._process.write(json.dumps({"older": str(older), "newer": str(newer)}).encode("utf-8"))
        self._process.closeWriteChannel()

    def _read_output(self) -> None:
        self._buffer.extend(bytes(self._process.readAllStandardOutput()))
        if len(self._buffer) > MAX_WORKER_OUTPUT and not self._finished:
            self._fail("Comparison output exceeds the safety limit.")
            self._process.kill()

    def _fail(self, message: str) -> None:
        self._finished = True
        self._timer.stop()
        self.status.setText(message)

    def _timeout(self) -> None:
        if not self._finished:
            self._fail("PDF comparison exceeded the time limit.")
            self._process.kill()

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if not self._finished:
            self._fail("PDF comparison failed. Check application-control policy and access to "
                       "the URV executable: " + self._process.errorString())
            logger.warning("PDF comparison worker failed: %s", error)

    def _process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._timer.stop()
        self._read_output()
        if self._finished:
            return
        if exit_status != QProcess.ExitStatus.NormalExit or exit_code != 0:
            detail = bytes(self._process.readAllStandardError()).decode("utf-8", errors="replace").strip()
            self._fail(
                "PDF comparison worker exited (code {}) or exceeded its resource limits. "
                "Check application-control policy and available resources.{}".format(
                    exit_code, "\n" + detail if detail else "")
            )
            logger.warning("PDF comparison worker exited with code %s", exit_code)
            return
        try:
            message = json.loads(self._buffer.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("Invalid worker response.")
            if isinstance(message.get("error"), str):
                self._fail(message["error"])
                return
            report = message["report"]
            if not isinstance(report, str):
                raise ValueError("Invalid worker report.")
        except (ValueError, KeyError, TypeError, UnicodeError) as error:
            self._fail("Unable to read PDF comparison report: " + str(error))
            return
        self._finished = True
        self.report = report
        self.preview.setPlainText(report)
        self.status.setText("Comparison complete. Review any warnings in the report.")
        self.txt_button.setEnabled(True)
        self.html_button.setEnabled(True)

    def cancel(self) -> None:
        self._finished = True
        self._timer.stop()
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(1000)

    def _find_next(self) -> None:
        self._find(False)

    def _find_previous(self) -> None:
        self._find(True)

    def _find(self, backward: bool) -> None:
        query = self.search_field.text()
        if not query:
            self.search_status.setText("Enter text to search.")
            return
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        if self.preview.find(query, flags):
            self.search_status.setText("Match found.")
            return
        cursor = self.preview.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End if backward else QTextCursor.MoveOperation.Start)
        self.preview.setTextCursor(cursor)
        self.search_status.setText("Search wrapped." if self.preview.find(query, flags) else "No matches found.")

    def _export(self, file_format: str) -> None:
        if self.report is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save PDF Comparison", "pdf-comparison." + file_format,
            "Text files (*.txt)" if file_format == "txt" else "HTML files (*.html)",
        )
        if not filename:
            return
        try:
            export_pdf_comparison(self.report, Path(filename), file_format, self.protected_roots())
        except (OSError, ValueError, RuntimeError) as error:
            logger.warning("Unable to export PDF comparison: %s", type(error).__name__)
            QMessageBox.warning(self, "Export Failed", str(error))
            return
        self.status.setText("Report saved to {}.".format(filename))
