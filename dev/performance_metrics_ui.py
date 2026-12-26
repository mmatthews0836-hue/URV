"""Local diagnostics window and privacy-safe metrics export."""

import json
from pathlib import Path
from typing import Callable, Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from file_security import atomic_export
from performance_metrics import MetricsManager, process_memory


FIELDS = (
    ("Startup", (
        ("Startup duration", "startup_ms", "ms"),
        ("Settings load time", "settings_load_ms", "ms"),
        ("Application load time", "application_load_ms", "ms"),
        ("Navigator build time", "navigator_build_ms", "ms"),
    )),
    ("Scanning", (
        ("Products loaded", "products_loaded", ""),
        ("Applications loaded", "applications_loaded", ""),
        ("Records loaded", "records_loaded", ""),
        ("Files scanned", "files_scanned", ""),
        ("Total scan time", "scan_ms", "ms"),
        ("Average records per second", "records_per_second", "/s"),
    )),
    ("Search", (
        ("Search result count", "search_result_count", ""),
        ("Search execution time", "search_ms", "ms"),
        ("Average search time for session", "average_search_ms", "ms"),
    )),
    ("File viewing", (
        ("File type", "file_type", ""),
        ("Load time", "file_load_ms", "ms"),
        ("Viewer initialization time", "viewer_initialization_ms", "ms"),
    )),
    ("Memory", (
        ("Current memory usage", "memory_current_bytes", "bytes"),
        ("Peak memory usage", "memory_peak_bytes", "bytes"),
        ("Cached record count", "cached_records", ""),
        ("Cached document count", "cached_documents", ""),
    )),
    ("Session", (
        ("Session start time", "session_start", ""),
        ("Session duration", "session_duration_ms", "ms"),
    )),
)


class PerformanceMetricsDialog(QDialog):
    def __init__(
        self, parent: QWidget, manager: MetricsManager,
        gauges: Callable[[], dict], reset_private: Callable[[], None],
        protected_roots: Callable[[], Iterable[Path]],
    ) -> None:
        super().__init__(parent)
        self.manager = manager
        self.gauges = gauges
        self.reset_private = reset_private
        self.protected_roots = protected_roots
        self.setWindowTitle("Performance Metrics")
        self.resize(580, 700)
        layout = QVBoxLayout(self)
        notice = QLabel(
            "Local session diagnostics. Query and file name are shown only here and are excluded from exports."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        contents = QWidget()
        groups = QVBoxLayout(contents)
        self.values: dict[str, QLabel] = {}
        for heading, fields in FIELDS:
            group = QGroupBox(heading)
            form = QFormLayout(group)
            if heading in {"Search", "File viewing"}:
                key, title = (("query", "Last search query") if heading == "Search"
                              else ("filename", "Last file opened"))
                label = QLabel()
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                label.setText("Unavailable")
                self.values[key] = label
                form.addRow(title + ":", label)
            for title, key, _unit in fields:
                label = QLabel()
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self.values[key] = label
                form.addRow(title + ":", label)
            groups.addWidget(group)
        groups.addStretch()
        scroll.setWidget(contents)
        layout.addWidget(scroll)
        self.details = QLabel(
            "Timings are wall time and may overlap. Scan counts include repeat visits; "
            "throughput covers indexed and correspondence records in instrumented scans. "
            "Peak memory is the process-lifetime working set, including before reset."
        )
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        buttons = QHBoxLayout()
        for title, callback in (
            ("Refresh Metrics", self.refresh),
            ("Reset Session Metrics", self.reset),
            ("Export Metrics Report", self.export),
        ):
            button = QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.refresh()

    def _snapshot(self) -> dict:
        data = self.manager.snapshot()
        data.update(self.gauges())
        try:
            current, peak = process_memory()
        except (OSError, ValueError):
            current = peak = None
        data["memory_current_bytes"] = current
        data["memory_peak_bytes"] = peak
        return data

    def refresh(self) -> None:
        data = self._snapshot()
        for _heading, fields in FIELDS:
            for _title, key, unit in fields:
                value = data.get(key)
                text = "Unavailable" if value is None else (
                    "{:.2f} {}".format(value, unit).strip() if isinstance(value, float)
                    else "{} {}".format(value, unit).strip()
                )
                self.values[key].setText(text)
    def reset(self) -> None:
        self.manager.reset()
        self.reset_private()
        self.values["query"].setText("Unavailable")
        self.values["filename"].setText("Unavailable")
        self.refresh()

    def export(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Metrics Report", "urv-performance-metrics.json", "JSON files (*.json)"
        )
        if not filename:
            return
        report = {
            "description": "URV local session metrics; query and file name omitted.",
            "metrics": self._snapshot(),
            "notes": [
                "Startup excludes imports and confirmation wait; startup timings overlap.",
                "Scan time and file visits include repeated instrumented scans.",
                "Throughput uses indexed and correspondence records processed in instrumented scans.",
                "Peak memory is the process-lifetime working set, not a resettable session peak.",
                "Viewer load includes asynchronous completion where supported; unavailable otherwise.",
            ],
        }
        try:
            with atomic_export(Path(filename), self.protected_roots()) as destination:
                destination.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Export Failed", "Unable to export metrics:\n{}".format(error))
