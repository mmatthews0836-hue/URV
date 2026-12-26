"""Presentation of licensing restrictions."""

from PySide6.QtWidgets import QMessageBox, QWidget

from licensing import LicenseRequiredError


def show_license_required(parent: QWidget, error: LicenseRequiredError) -> None:
    dialog = QMessageBox(QMessageBox.Icon.Information, "Professional License Required", str(error), parent=parent)
    learn = dialog.addButton("Learn More", QMessageBox.ButtonRole.ActionRole)
    dialog.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
    dialog.exec()
    if dialog.clickedButton() is learn:
        QMessageBox.information(
            parent, "Professional Edition",
            "Professional Edition enables multiple eCTD submissions, additional regulatory "
            "record collections, and user link editing. Licensing is simulated for testing.",
        )
