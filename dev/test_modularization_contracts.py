"""Modularization guard tests for the MOD-0 baseline.

These tests lock the compatibility surface of desktop_app.py before any
module extraction. Moved names must stay importable from desktop_app until
callers and tests are migrated in a separate change. New production modules
must not import desktop_app; desktop_app imports from them instead.
"""

import ast
import os
from pathlib import Path
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent

# Names that tests and production modules read from desktop_app at the MOD-0
# baseline (2026-12-28). Keep each name importable from desktop_app after a
# move. Change this list only when callers are migrated on purpose.
DESKTOP_APP_CONTRACT_NAMES = (
    "AUTO_SEARCH_COMMON_FOLDERS_SETTING",
    "ApplicationLibraryPanel",
    "ApplicationRegulatoryEditor",
    "COMBINED_PDF_ACTION_LABEL",
    "CorrespondenceService",
    "DmsNavigationDocument",
    "DmsNavigationSource",
    "DocumentViewerPane",
    "DocxRenderTask",
    "EStarAttachmentSelection",
    "EStarFormSelection",
    "EctdWindow",
    "HistoryFilters",
    "IndexedPdfInspectionRequest",
    "IndexedPdfInspectionWorker",
    "LeafyAssistant",
    "LibraryScanDialog",
    "LibraryScanTask",
    "LifecycleTreeItem",
    "LoadedApplicationState",
    "LoadingWorkspaceApplication",
    "ManageHiddenRecordsDialog",
    "NonEctdFolder",
    "QApplication",
    "QDesktopServices",
    "QFileDialog",
    "QInputDialog",
    "QLabel",
    "QMessageBox",
    "QPdfDocument",
    "QSettings",
    "RecordMetadataTask",
    "RegulatorySubmissionsReportDialog",
    "RenameProductDialog",
    "SearchCandidate",
    "SearchHit",
    "SearchTask",
    "SelectablePdfView",
    "StartupSplash",
    "StudySelection",
    "SubmissionParseDialog",
    "SubmissionParseTask",
    "UI_ZOOM_LEVELS",
    "UI_ZOOM_SETTING",
    "UnavailableWorkspaceApplication",
    "_REGIONAL_HIDDEN_ANCESTORS_ROLE",
    "_dms_reference_format",
    "_identity_path_key",
    "_identity_record_path_key",
    "_limit_worker_lifetime",
    "_plain_tooltip",
    "_prepare_startup_settings",
    "_run_gui",
    "_search_worker",
    "_startup_recovery_choice",
    "_submission_search_documents",
    "_summary_worker",
    "_validate_runtime_resources",
    "_validate_startup_settings",
    "checked_file",
    "extract_fda_1571_xfa_fields",
    "extract_word_preview",
    "format_application_display_name",
    "format_sequence_display_name",
    "inspect_estar",
    "inspect_indexed_pdf_entries",
    "inspect_pdf_structure",
    "json",
    "load_submission",
    "local_path",
    "main",
    "read_define_metadata",
    "show_license_required",
    "sys",
    "time",
    "walk_content",
)

# Production modules that already import desktop_app at the MOD-0 baseline.
# Do not add new modules here. An extracted module must not import
# desktop_app, even lazily; use explicit callbacks or values passed in.
EXISTING_DESKTOP_APP_IMPORTERS = {
    "published_output_ui.py",
    "record_link_ui.py",
    "release_smoke.py",
    "snapshot_startup.py",
    "workspace_snapshot.py",
}


def _production_modules():
    for path in sorted(ROOT.glob("*.py")):
        if path.name == "desktop_app.py" or path.name.startswith("test_"):
            continue
        yield path


def _imports_desktop_app(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "desktop_app":
            return True
        if isinstance(node, ast.Import):
            if any(alias.name == "desktop_app" for alias in node.names):
                return True
    return False


class ModularizationContractTests(unittest.TestCase):
    def test_contract_names_remain_available_from_desktop_app(self):
        import desktop_app

        missing = sorted(
            name for name in DESKTOP_APP_CONTRACT_NAMES
            if not hasattr(desktop_app, name)
        )
        self.assertEqual(
            missing, [],
            "These names are still used through desktop_app; keep them "
            "importable from desktop_app or migrate callers first: "
            + ", ".join(missing),
        )

    def test_no_new_production_module_imports_desktop_app(self):
        unexpected = sorted(
            path.name for path in _production_modules()
            if path.name not in EXISTING_DESKTOP_APP_IMPORTERS
            and _imports_desktop_app(path)
        )
        self.assertEqual(
            unexpected, [],
            "New or extracted production modules must not import desktop_app. "
            "Pass values or callbacks in instead: " + ", ".join(unexpected),
        )


if __name__ == "__main__":
    unittest.main()
