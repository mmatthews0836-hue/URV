"""Options, progress and in-memory viewing for combined review packages."""

import json
import logging
from pathlib import Path
import sys
from typing import Iterable, Optional

from PySide6.QtCore import QBuffer, QIODevice, QModelIndex, QPointF, QProcess, Qt
from PySide6.QtPdf import QPdfBookmarkModel, QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QProgressBar, QPushButton, QSplitter, QTreeView, QVBoxLayout, QWidget,
)

from combined_pdf import PackageOptions, PackageRecord, create_combined_pdf
from file_security import atomic_export

logger = logging.getLogger(__name__)
MAX_MEMORY_PDF = 512 * 1024 * 1024


def combined_pdf_worker() -> int:
    def message(value: dict) -> None:
        sys.stderr.write(json.dumps(value, ensure_ascii=True) + "\n")
        sys.stderr.flush()
    try:
        request = json.load(sys.stdin)
        records = [PackageRecord(Path(item["path"]), item["title"],
                                 tuple(tuple(parent) for parent in item["parents"]))
                   for item in request["records"]]
        options = PackageOptions(**request["options"])
        def progress(done: int, total: int) -> None:
            message({"type": "progress", "done": done, "total": total})
        document, warnings, count = create_combined_pdf(records, options, progress)
        with document:
            if request["output"]:
                document.save(request["output"], garbage=3, deflate=True)
            else:
                data = document.tobytes(garbage=3, deflate=True)
                if len(data) > MAX_MEMORY_PDF:
                    raise ValueError("The package exceeds the in-memory viewer limit; save it instead.")
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
        message({"type": "complete", "warnings": warnings, "count": count})
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, OverflowError) as error:
        logger.exception("Unable to create combined PDF")
        message({"type": "error", "error": str(error)})
        return 1


class CombinedPdfViewer(QWidget):
    """A viewer for a generated in-memory or saved PDF."""

    def __init__(self, data: bytes | Path, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.document = QPdfDocument(self)
        self.buffer: Optional[QBuffer] = None
        if isinstance(data, bytes):
            self.buffer = QBuffer(self)
            self.buffer.setData(data)
            if not self.buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                raise OSError("Unable to open the generated PDF in memory.")
            self.document.load(self.buffer)
        else:
            self.document.load(str(data))
        if self.document.error() != QPdfDocument.Error.None_:
            raise ValueError("Unable to load the generated PDF in the viewer.")
        self.bookmarks = QPdfBookmarkModel(self)
        self.bookmarks.setDocument(self.document)
        self.tree = QTreeView()
        self.tree.setModel(self.bookmarks)
        self.tree.setHeaderHidden(True)
        self.tree.clicked.connect(self._navigate)
        self.view = QPdfView()
        self.view.setDocument(self.document)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        splitter = QSplitter()
        splitter.addWidget(self.tree)
        splitter.addWidget(self.view)
        splitter.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    def _navigate(self, index: QModelIndex) -> None:
        page = self.bookmarks.data(index, QPdfBookmarkModel.Role.Page)
        if page is None or int(page) < 0:
            return
        location = self.bookmarks.data(index, QPdfBookmarkModel.Role.Location)
        zoom = self.bookmarks.data(index, QPdfBookmarkModel.Role.Zoom)
        self.view.pageNavigator().jump(int(page), location or QPointF(),
                                       float(zoom) if zoom is not None and float(zoom) > 0 else self.view.zoomFactor())


class CombinedPdfDialog(QDialog):
    def __init__(self, records: list[PackageRecord], options: PackageOptions,
                 protected_roots: Iterable[Path], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create Combined PDF")
        self.records = records
        self.options = options
        self.protected_roots = tuple(protected_roots)
        self.output_path: Optional[Path] = None
        self.pdf_data: Optional[bytes] = None
        self.open_result = False
        self._process: Optional[QProcess] = None
        self._transaction = None
        self._stdout = bytearray()
        self._stderr = bytearray()
        self._messages: list[str] = []
        self._result: Optional[dict] = None
        self._failure = ""
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("{} unique selected record(s). Hidden records are excluded.".format(len(records))))
        notice = QLabel(
            "DOCX, text, email, Excel and XML use URV's preview, not a faithful original layout. "
            "Images, charts and email attachments may be omitted. Unsupported or unreadable records are reported and skipped."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.output = QComboBox()
        self.output.addItems(["Open in URV (in memory)", "Save PDF", "Save and open in URV"])
        layout.addWidget(self.output)
        self.cover = QCheckBox("Include Cover Page")
        self.toc = QCheckBox("Include Table of Contents")
        layout.addWidget(self.cover)
        layout.addWidget(self.toc)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, len(records))
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        self.create = QPushButton("Create")
        self.create.clicked.connect(self._start)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(self.create)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.resize(540, 260)

    def _start(self) -> None:
        output_path = None
        if self.output.currentIndex() != 0:
            filename, _ = QFileDialog.getSaveFileName(
                self, "Save Combined PDF", "combined-review-package.pdf", "PDF files (*.pdf)")
            if not filename:
                return
            output_path = Path(filename)
            try:
                self._transaction = atomic_export(output_path, self.protected_roots)
                stage = self._transaction.__enter__()
            except (OSError, ValueError) as error:
                self._transaction = None
                QMessageBox.warning(self, "Unable to Save", str(error))
                return
        else:
            stage = None
        self.output_path = output_path
        self.open_result = self.output.currentIndex() != 1
        self._stdout.clear()
        self._stderr.clear()
        self._messages.clear()
        self._result = None
        self._failure = ""
        self.create.setEnabled(False)
        self.output.setEnabled(False)
        self.cover.setEnabled(False)
        self.toc.setEnabled(False)
        self.status.setText("Preparing records...")
        options = {
            "product_ids": self.options.product_ids,
            "product_names": self.options.product_names,
            "application_numbers": self.options.application_numbers,
            "include_cover": self.cover.isChecked(),
            "include_toc": self.toc.isChecked(),
        }
        request = {"records": [{"path": str(record.path), "title": record.title,
                                "parents": record.parents} for record in self.records],
                   "options": options, "output": str(stage) if stage else ""}
        process = QProcess(self)
        self._process = process
        process.readyReadStandardOutput.connect(self._read_stdout)
        process.readyReadStandardError.connect(self._read_stderr)
        process.errorOccurred.connect(self._process_error)
        process.finished.connect(self._finished)
        args = ["--combined-pdf-worker"]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(__file__).with_name("desktop_app.py")))
        process.start(sys.executable, args)
        process.write(json.dumps(request, ensure_ascii=True).encode("utf-8"))
        process.closeWriteChannel()

    def _read_stdout(self) -> None:
        if self._process is None:
            return
        self._stdout.extend(bytes(self._process.readAllStandardOutput()))
        if len(self._stdout) > MAX_MEMORY_PDF:
            self._failure = "The package exceeds the in-memory viewer limit; save it instead."
            self._process.kill()

    def _read_stderr(self) -> None:
        if self._process is None:
            return
        self._stderr.extend(bytes(self._process.readAllStandardError()))
        while b"\n" in self._stderr:
            line, _, remaining = self._stderr.partition(b"\n")
            self._stderr = bytearray(remaining)
            try:
                message = json.loads(line.decode("utf-8"))
            except (ValueError, UnicodeError):
                self._messages.append(line.decode("utf-8", errors="replace"))
                continue
            if message.get("type") == "progress":
                self.progress.setValue(message["done"])
                self.status.setText("Processing {} of {} records...".format(message["done"], message["total"]))
            elif message.get("type") in {"complete", "error"}:
                self._result = message

    def _abort_transaction(self) -> None:
        if self._transaction is not None:
            transaction, self._transaction = self._transaction, None
            transaction.__exit__(RuntimeError, RuntimeError("Generation cancelled"), None)

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if self._process is not None and error == QProcess.ProcessError.FailedToStart:
            self._fail("Unable to start PDF generation. Check application-control policy and access to "
                       "the URV executable: " + self._process.errorString())

    def _fail(self, text: str) -> None:
        try:
            self._abort_transaction()
        except OSError as error:
            text += "\nUnable to remove the temporary output: " + str(error)
        self._process = None
        self.status.setText(text)
        self.create.setEnabled(True)
        self.output.setEnabled(True)
        self.cover.setEnabled(True)
        self.toc.setEnabled(True)
        QMessageBox.warning(self, "Combined PDF Failed", text)

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        if self._process is None:
            return
        self._read_stdout()
        self._read_stderr()
        result = self._result or {}
        self._process = None
        if status != QProcess.ExitStatus.NormalExit or code != 0 or result.get("type") != "complete":
            detail = (result.get("error") or self._failure
                      or ("The PDF worker exited unexpectedly. Check application-control policy, "
                          "temporary-folder access and available resources. " + "\n".join(self._messages)))
            self._fail(detail)
            return
        try:
            if self._transaction is not None:
                transaction, self._transaction = self._transaction, None
                transaction.__exit__(None, None, None)
            else:
                self.pdf_data = bytes(self._stdout)
                if not self.pdf_data:
                    raise ValueError("The worker returned an empty PDF.")
        except (OSError, ValueError) as error:
            self._fail("Unable to save the generated PDF: " + str(error))
            return
        warnings = result.get("warnings", [])
        if warnings:
            QMessageBox.information(self, "Combined PDF: Records and Conversion Notices", "\n".join(warnings))
        self.accept()

    def reject(self) -> None:
        if self._process is not None:
            process, self._process = self._process, None
            process.kill()
            process.waitForFinished(3000)
        try:
            self._abort_transaction()
        except OSError as error:
            QMessageBox.warning(self, "Combined PDF Cleanup Failed",
                                "Unable to remove the temporary output: " + str(error))
        super().reject()
