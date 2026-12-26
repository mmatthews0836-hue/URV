"""Review possible product-identity conflicts without changing source records."""

import json
from html import escape
from pathlib import Path
import sys
from typing import Callable

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from product_relevance import RelevanceSettings


class ProductRelevanceDialog(QDialog):
    def __init__(self, records: list[dict], names: list[str], numbers: list[str],
                 settings: RelevanceSettings, changed: Callable[[list[dict]], bool | None],
                 open_record: Callable[[Path, str], None], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Product Relevance Review")
        self.records, self.names, self.numbers = records, names, numbers
        self.settings, self.changed, self.open_record = settings, changed, open_record
        self.saved = settings.load()
        self.findings: list[dict] = []
        self.warnings: list[str] = []
        self.process: QProcess | None = None
        self.buffer = b""
        self.complete = False
        self.failure = ""
        layout = QVBoxLayout(self)
        notice = QLabel(
            "Possible conflicts are suggestions, not conclusions. Shared records may be relevant. "
            "Only explicit labeled product names and application numbers are checked; "
            "missing mentions do not imply irrelevance. Hidden records are excluded."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        baseline = QLabel()
        baseline.setTextFormat(Qt.TextFormat.PlainText)
        baseline.setText("Product names: {}   |   Application numbers: {}".format(
            ", ".join(names) or "Not available", ", ".join(numbers) or "Not available"))
        baseline.setWordWrap(True)
        layout.addWidget(baseline)
        layout.addWidget(QLabel("Additional product name aliases (one per line):"))
        self.aliases = QPlainTextEdit()
        self.aliases.setPlainText("\n".join(self.saved["aliases"]))
        self.aliases.setMaximumHeight(75)
        layout.addWidget(self.aliases)
        row = QHBoxLayout()
        self.scan_button = QPushButton("Scan Records")
        self.scan_button.clicked.connect(self.start_scan)
        row.addWidget(self.scan_button)
        self.show_dismissed = QCheckBox("Show dismissed flags")
        self.show_dismissed.toggled.connect(self.render)
        row.addWidget(self.show_dismissed)
        row.addStretch()
        layout.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, max(1, len(records)))
        layout.addWidget(self.progress)
        self.status = QLabel("{} records available. Scan to check the current view.".format(len(records)))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Record", "Possible conflict", "Evidence", "Location", "Status"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self.open_selected())
        layout.addWidget(self.table)
        self.warning_text = QPlainTextEdit()
        self.warning_text.setReadOnly(True)
        self.warning_text.setMaximumHeight(100)
        self.warning_text.setPlaceholderText("Records that could not be fully assessed will be listed here.")
        layout.addWidget(self.warning_text)
        buttons = QHBoxLayout()
        dismiss = QPushButton("Dismiss Selected")
        dismiss.clicked.connect(lambda: self.set_dismissed(True))
        restore = QPushButton("Restore Selected Flag")
        restore.clicked.connect(lambda: self.set_dismissed(False))
        open_button = QPushButton("Open Record")
        open_button.clicked.connect(self.open_selected)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        for button in (dismiss, restore, open_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.resize(1000, 650)

    def start_scan(self) -> None:
        aliases = list(dict.fromkeys(line.strip() for line in self.aliases.toPlainText().splitlines() if line.strip()))
        if not (self.names or aliases or self.numbers):
            QMessageBox.warning(self, "Product Relevance Review",
                                "Provide a product name alias or application number before scanning.")
            return
        try:
            data = dict(self.saved, aliases=aliases)
            self.settings.save(data)
            self.saved = data
        except OSError as error:
            QMessageBox.warning(self, "Product Relevance Review", str(error))
            return
        self.findings = []
        self.warnings = []
        if self.changed([]) is False:
            self.status.setText("Product identity changed. Close and reopen this review before scanning.")
            self.scan_button.setEnabled(False)
            return
        self.render()
        self.warning_text.clear()
        self.progress.setValue(0)
        self.complete, self.failure, self.buffer = False, "", b""
        self.scan_button.setEnabled(False)
        self.aliases.setEnabled(False)
        self.status.setText("Scanning records...")
        process = QProcess(self)
        self.process = process
        timer = QTimer(process)
        timer.setSingleShot(True)
        timer.setInterval(120_000)
        timer.timeout.connect(lambda: self._timeout(process))
        process.started.connect(timer.start)
        process.finished.connect(timer.stop)
        process.readyReadStandardOutput.connect(self._read)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._error)
        args = ["--product-relevance-worker"]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(__file__).with_name("desktop_app.py")))
        process.start(sys.executable, args)
        process.write(json.dumps({"records": self.records, "names": self.names + aliases,
                                  "numbers": self.numbers}, ensure_ascii=True).encode("utf-8"))
        process.closeWriteChannel()

    def _timeout(self, process: QProcess) -> None:
        if self.process is process:
            self.failure = "The scan exceeded its 120-second limit. Results were not applied."
            process.kill()

    def _read(self) -> None:
        if self.process is None:
            return
        self.buffer += bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            try:
                message = json.loads(line.decode("utf-8"))
                if message["type"] == "record":
                    index = message["index"]
                    if not isinstance(index, int) or not 1 <= index <= len(self.records):
                        raise ValueError("Invalid record index.")
                    record = self.records[index - 1]
                    for finding in message["findings"]:
                        self.findings.append(dict(finding, path=record["path"], title=record["title"]))
                    if message["warning"]:
                        self.warnings.append("{}: {}".format(record["path"], message["warning"]))
                    self.progress.setValue(index)
                elif message["type"] == "complete":
                    self.complete = True
                elif message["type"] == "error":
                    self.failure = message["error"]
                else:
                    raise ValueError("Unexpected worker response.")
            except (ValueError, KeyError, TypeError, UnicodeError) as error:
                self.failure = "Invalid worker response: {}".format(error)
                self.process.kill()
                return

    def _error(self, error: QProcess.ProcessError) -> None:
        if self.process is not None and error == QProcess.ProcessError.FailedToStart:
            self.failure = ("Unable to start scan. Check application-control policy and access to "
                            "the URV executable: " + self.process.errorString())
            self._finish_failure()

    def _finish_failure(self) -> None:
        process, self.process = self.process, None
        if process is not None:
            process.deleteLater()
        self.scan_button.setEnabled(True)
        self.aliases.setEnabled(True)
        self.findings = []
        self.render()
        self.status.setText("Scan failed; no results applied. " + self.failure)

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        if self.process is None:
            return
        self._read()
        if status != QProcess.ExitStatus.NormalExit or code != 0 or not self.complete or self.failure:
            if not self.failure:
                detail = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace").strip()
                self.failure = (
                    "The scan worker exited unexpectedly (code {}). Check application-control policy, "
                    "temporary-folder access and available resources.{}".format(
                        code, "\n" + detail if detail else "")
                )
            self._finish_failure()
            return
        process, self.process = self.process, None
        process.deleteLater()
        self.scan_button.setEnabled(True)
        self.aliases.setEnabled(True)
        self.warning_text.setPlainText("\n".join(self.warnings))
        self.render()
        self._publish()

    def render(self) -> None:
        dismissed = set(self.saved["dismissed"])
        rows = [item for item in self.findings if self.show_dismissed.isChecked() or item["id"] not in dismissed]
        self.table.setRowCount(len(rows))
        for row, item in enumerate(rows):
            for col, value in enumerate((item["title"], item["kind"], item["excerpt"],
                                         "{} - {}".format(item["path"], item["location"]),
                                         "Dismissed" if item["id"] in dismissed else "Review suggested")):
                cell = QTableWidgetItem(value)
                cell.setToolTip("<qt>{}</qt>".format(escape(value).replace("\n", "<br>")))
                cell.setData(Qt.ItemDataRole.UserRole, item)
                self.table.setItem(row, col, cell)
        if self.complete:
            self.status.setText("{} possible conflict(s); {} record(s) could not be fully assessed. "
                                "A clear result does not establish relevance.".format(
                                    sum(item["id"] not in dismissed for item in self.findings), len(self.warnings)))

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _publish(self) -> None:
        dismissed = set(self.saved["dismissed"])
        if self.changed([item for item in self.findings if item["id"] not in dismissed]) is False:
            self.findings = []
            self.complete = False
            self.render()
            self.scan_button.setEnabled(False)
            self.status.setText("Product identity changed. Results were discarded; close and reopen this review.")

    def set_dismissed(self, dismiss: bool) -> None:
        item = self._selected()
        if item is None:
            return
        ids = set(self.saved["dismissed"])
        if dismiss:
            ids.add(item["id"])
        else:
            ids.discard(item["id"])
        data = dict(self.saved, dismissed=sorted(ids))
        try:
            self.settings.save(data)
        except OSError as error:
            QMessageBox.warning(self, "Product Relevance Review", str(error))
            return
        self.saved = data
        self.render()
        self._publish()

    def open_selected(self) -> None:
        item = self._selected()
        if item is not None:
            self.accept()
            self.open_record(Path(item["path"]), item["title"])

    def reject(self) -> None:
        if self.process is not None:
            process, self.process = self.process, None
            process.kill()
            process.waitForFinished(3000)
        super().reject()
