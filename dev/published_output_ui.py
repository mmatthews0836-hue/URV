"""Standalone review window backed by a cancellable, resource-limited worker."""

from html import escape
import json
import logging
from pathlib import Path
import sys
from typing import Callable

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QMessageBox, QProgressBar, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from file_security import local_path
from input_limits import MAX_TEXT_BYTES
from published_output_check import CheckReport, DISCLAIMER, SECTIONS, TITLE, report_from_dict


logger = logging.getLogger(__name__)


class PublishedOutputDialog(QDialog):
    def __init__(
        self, folder: Path, open_document: Callable[[Path, str, Path, QWidget], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.folder = local_path(folder)
        self.open_document = open_document
        self.report: CheckReport | None = None
        self._finished = False
        self._buffer = b""
        self._received = 0
        self._stderr = ""
        self.setWindowTitle(TITLE)
        self.resize(1100, 750)
        layout = QVBoxLayout(self)
        notice = QLabel(DISCLAIMER)
        notice.setWordWrap(True)
        notice.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(notice)
        selected = QLabel(str(self.folder))
        selected.setTextFormat(Qt.TextFormat.PlainText)
        selected.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        selected.setAccessibleName("Selected published sequence folder")
        layout.addWidget(selected)
        self.status = QLabel("Reading published sequence XML...")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setAccessibleName("Published output check progress")
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        layout.addWidget(self.progress)
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["Item", "Result / Value", "Explanation", "Source / XML Location"])
        self.results.setWordWrap(True)
        self.results.setAccessibleName("Published output check findings")
        self.results.setColumnWidth(0, 250)
        self.results.setColumnWidth(1, 160)
        self.results.setColumnWidth(2, 450)
        self.results.itemDoubleClicked.connect(lambda *_: self._open_source())
        self.results.itemSelectionChanged.connect(self._update_open_button)
        layout.addWidget(self.results)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.open_button = QPushButton("Open Selected Source for Review")
        self.open_button.setEnabled(False)
        buttons.addButton(self.open_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.open_button.clicked.connect(self._open_source)
        self.cancel_button = QPushButton("Cancel Analysis")
        buttons.addButton(self.cancel_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.cancel_button.clicked.connect(self.cancel)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.process = QProcess(self)
        from desktop_app import _limit_worker_lifetime
        _limit_worker_lifetime(self.process)
        self.process.readyReadStandardOutput.connect(self._read_worker)
        self.process.readyReadStandardError.connect(self._read_errors)
        self.process.finished.connect(self._worker_finished)
        self.process.errorOccurred.connect(self._worker_error)
        arguments = ["--published-output-worker"]
        if not getattr(sys, "frozen", False):
            arguments.insert(0, str(Path(__file__).with_name("desktop_app.py")))
        self.process.started.connect(self._send_request)
        self.process.start(sys.executable, arguments)

    def _send_request(self) -> None:
        self.process.write(json.dumps({"folder": str(self.folder)}, ensure_ascii=True).encode("utf-8"))
        self.process.closeWriteChannel()

    def _fail(self, detail: str) -> None:
        self._finished = True
        self.report = None
        self.progress.hide()
        self.cancel_button.setEnabled(False)
        self.status.setText(detail)
        logger.error("%s", detail)
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()

    def _read_worker(self) -> None:
        data = bytes(self.process.readAllStandardOutput())
        if self._finished:
            return
        self._received += len(data)
        if self._received > MAX_TEXT_BYTES:
            self._fail("Published output report exceeds the safe size limit; no partial results are presented.")
            return
        self._buffer += data
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            try:
                message = json.loads(line)
                if message["type"] == "progress":
                    self.status.setText(message["text"])
                    self.progress.setRange(0, message["total"])
                    self.progress.setValue(message["done"])
                elif message["type"] == "report":
                    self.report = report_from_dict(message["report"])
                elif message["type"] == "error":
                    self._fail("Published output check failed: " + message["error"])
                    return
                else:
                    raise ValueError("Unexpected worker message.")
            except (ValueError, KeyError, TypeError) as error:
                self._fail(f"Unable to read published output results: {error}")
                return

    def _worker_finished(self, code: int, status: QProcess.ExitStatus) -> None:
        self._read_worker()
        self._read_errors()
        if self._finished:
            return
        if code != 0 or status != QProcess.ExitStatus.NormalExit or self.report is None:
            detail = self._stderr.strip()
            if self.process.property("urv_timed_out"):
                detail = "The analysis exceeded its 120-second limit."
            self._fail("Published output check did not complete: " + (detail or "worker exited without a report."))
            return
        self._finished = True
        self.progress.hide()
        self.cancel_button.setEnabled(False)
        self.status.setText(
            "Review complete. Findings are not formal technical validation; verify review items manually."
            if self.report.complete else
            "Review finished with incomplete XML/document inventory. Manual verification is required.")
        self._render_report(self.report)

    def _read_errors(self) -> None:
        data = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace")
        self._stderr = (self._stderr + data)[-8192:]

    def _worker_error(self, _error: QProcess.ProcessError) -> None:
        if not self._finished:
            detail = ("The analysis exceeded its 120-second limit." if self.process.property("urv_timed_out")
                      else self.process.errorString())
            self._fail("Published output check failed: " + detail)

    def _render_report(self, report: CheckReport) -> None:
        self.results.clear()
        groups = {}
        for section in SECTIONS:
            group = QTreeWidgetItem([section])
            self.results.addTopLevelItem(group)
            groups[section] = group
            group.setExpanded(True)

        def row(group: QTreeWidgetItem, title: str, value: str, explanation: str,
                source: str = "", location: str = "") -> None:
            item = QTreeWidgetItem([title, value, explanation, source + ("\n" + location if location else "")])
            item.setData(0, Qt.ItemDataRole.UserRole, source)
            item.setToolTip(2, "<qt>" + escape(explanation).replace("\n", "<br>") + "</qt>")
            item.setToolTip(3, "<qt>" + escape(source + "\n" + location).replace("\n", "<br>") + "</qt>")
            group.addChild(item)

        missing = []
        for value in report.metadata:
            explanation = "Original XML value; no inferred value or URV metadata override was substituted."
            if not value.value:
                missing.append(value.name)
                explanation = "Unavailable in the readable XML. This field is not assumed required for every submission."
            row(groups[SECTIONS[1]], value.name, value.value or "(Unavailable)", explanation,
                value.source, value.location)
        for finding in report.findings:
            row(groups[finding.section], finding.title, finding.result, finding.explanation,
                finding.source, finding.location)
            if finding.section != SECTIONS[6] and finding.result not in {"Pass", "Not Applicable"}:
                row(groups[SECTIONS[6]], finding.title, finding.result, finding.explanation,
                    finding.source, finding.location)
        if missing:
            row(groups[SECTIONS[6]], "Missing metadata", "Review Required",
                "Unavailable values: " + ", ".join(missing) + ". Not all fields are required for every submission.")
        if not groups[SECTIONS[5]].childCount():
            row(groups[SECTIONS[5]], "No candidate document assessed", "Unable to Determine",
                "No cover-letter or relevant form candidate was available for signature assessment.")

    def _update_open_button(self) -> None:
        item = self.results.currentItem()
        self.open_button.setEnabled(bool(item is not None and item.data(0, Qt.ItemDataRole.UserRole)))

    def _open_source(self) -> None:
        item = self.results.currentItem()
        if item is None:
            return
        source = item.data(0, Qt.ItemDataRole.UserRole)
        if not source:
            return
        try:
            path = local_path(Path(source))
            if not path.is_relative_to(self.folder) or not path.is_file():
                raise ValueError("This source is missing, unsafe, or outside the selected sequence.")
            self.open_document(path, item.text(0), self.folder, self)
        except (OSError, ValueError) as error:
            logger.warning("Unable to open published output source: %s", error)
            QMessageBox.warning(self, "Unable to Open Source", str(error))

    def cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.report = None
        self.process.kill()
        self.process.waitForFinished(1000)
        self.progress.hide()
        self.cancel_button.setEnabled(False)
        self.status.setText("Analysis cancelled. No partial results are presented; source files were not changed.")

    def reject(self) -> None:
        self.cancel()
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.cancel()
        super().closeEvent(event)
