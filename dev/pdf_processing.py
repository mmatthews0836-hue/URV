"""Backend-neutral, bounded read access to PDF page data."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QFile, QIODevice
from PySide6.QtPdf import QPdfDocument

from input_limits import (
    MAX_FILE_BYTES,
    MAX_PDF_PAGES,
    InputLimitError,
    checked_file,
)


_qt_application: QCoreApplication | None = None


def _ensure_qt_application() -> None:
    global _qt_application
    if QCoreApplication.instance() is None:
        _qt_application = QCoreApplication([])


class _BytesDevice(QIODevice):
    def __init__(self, data: bytes) -> None:
        super().__init__()
        self._data = data
        self.open(QIODevice.OpenModeFlag.ReadOnly)

    def isSequential(self) -> bool:
        return False

    def size(self) -> int:
        return len(self._data)

    def readData(self, maximum: int) -> bytes:
        position = self.pos()
        return self._data[position:position + maximum]

    def writeData(self, _data: bytes) -> int:
        del _data
        return -1


class PdfDocument:
    def __init__(self, source: Path | bytes) -> None:
        self._source = source
        self._device: QIODevice | None = None
        self._document: QPdfDocument | None = None

    def __enter__(self) -> "PdfDocument":
        if self._document is not None:
            raise RuntimeError("PDF document is already open.")
        _ensure_qt_application()
        if isinstance(self._source, bytes):
            if len(self._source) > MAX_FILE_BYTES:
                raise InputLimitError("File exceeds the safe processing size limit.")
            device = _BytesDevice(self._source)
        else:
            path = checked_file(Path(self._source))
            device = QFile(str(path))
            if not device.open(QIODevice.OpenModeFlag.ReadOnly):
                raise OSError("PDF file could not be opened for reading.")
        document = QPdfDocument()
        self._device = device
        self._document = document
        try:
            document.load(device)
            error = document.error()
            if error != QPdfDocument.Error.None_:
                self._raise_load_error(error)
            if document.status() != QPdfDocument.Status.Ready:
                raise PdfProcessingError("PDF could not be loaded.")
            if document.pageCount() > MAX_PDF_PAGES:
                raise InputLimitError("PDF exceeds the safe page-count limit.")
        except (OSError, RuntimeError, ValueError):
            self.close()
            raise
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback) -> None:
        del _exc_type, _exc_value, _traceback
        self.close()

    @property
    def page_count(self) -> int:
        if self._document is None:
            raise RuntimeError("PDF document is not open.")
        return self._document.pageCount()

    def page_text(self, page_index: int) -> str:
        if self._document is None:
            raise RuntimeError("PDF document is not open.")
        if not 0 <= page_index < self.page_count:
            raise IndexError("PDF page index is outside the document.")
        return self._document.getAllText(page_index).text()

    def close(self) -> None:
        if self._document is not None:
            self._document.close()
            self._document = None
        if self._device is not None:
            self._device.close()
            self._device = None

    @staticmethod
    def _raise_load_error(error: QPdfDocument.Error) -> None:
        if error == QPdfDocument.Error.IncorrectPassword:
            raise PdfPasswordError("PDF is password-protected.")
        if error == QPdfDocument.Error.UnsupportedSecurityScheme:
            raise PdfProcessingError("PDF uses an unsupported security scheme.")
        if error == QPdfDocument.Error.InvalidFileFormat:
            raise PdfProcessingError("PDF is invalid or unreadable.")
        if error == QPdfDocument.Error.FileNotFound:
            raise PdfProcessingError("PDF file could not be found.")
        raise PdfProcessingError("PDF could not be read.")


class PdfProcessingError(ValueError):
    """A PDF could not be loaded or read by the selected backend."""


class PdfPasswordError(PdfProcessingError):
    """A password is required to read the PDF."""
