# URV Recovery Phase R5 - Core Functional Regression Report

Document date: 2026-12-26. Scope: core functional regression testing after
PyMuPDF removal. One targeted repair was made. No dependencies, packaging,
version information, optional R6 PDF features, or real user data were changed.
No commit, push, reset, checkout or clean was performed.

## 1. Test environment

- Operating system: Windows 11 (MINGW64_NT-10.0), x64.
- Repository root: `C:\Users\mmatt\OneDrive\Desktop\URV-Dev`
- Source directory: `dev/`
- Python: `dev\.venv\Scripts\python.exe`, CPython 3.15.2 (MSC v.1951, 64-bit).
- Qt: PySide6 6.12.0 with `QT_QPA_PLATFORM=offscreen` and
  `PYTHONDONTWRITEBYTECODE=1`.
- PDF stack: `pypdfium2` 5.16.0 and `pypdf` 7.3.1. No PyMuPDF package or
  source import was added.
- All tests used synthetic files, temporary directories and isolated
  `QSettings` Ini files. No real regulatory records or user settings were
  accessed or modified.

## 2. Git revision and working tree

- Branch: `main`
- Current revision: `4463ee9c17affe406db111bb0df913a5e18334fe`
  ("Fix GitHub helper scripts for Windows").
- Preserved uncommitted R1-R4 changes: modified `dev/desktop_app.py` and
  `dev/product_identity.py`; untracked recovery documents and R1-R4 test
  files.
- R5 changes: `dev/desktop_app.py` (one targeted repair) and new
  `dev/test_core_workflows_r5.py`, `dev/docs/RECOVERY_R5_REGRESSION_REPORT.md`.
- `dev/docs/RECOVERY_PLAN_R1_R8.md` updated for R5 status.
- No commit or push was made.

## 3. Core workflows tested

| Phase | Workflow | Evidence |
| --- | --- | --- |
| R5-2 | Import, initialization, main window, navigation actions, startup with new and existing settings, malformed settings recovery, shutdown | `test_core_workflows_r5.py::test_startup_shutdown_reopen_and_malformed_settings`; `test_user_preferences.py` (21 passed) |
| R5-3 | Product creation, existing product reopening, display name, application metadata, workspace persistence | `test_core_workflows_r5.py::test_product_creation_reopen_and_application_metadata`; `test_product_identity.py` (9 passed); `test_product_order.py` (6 passed); `test_user_entity_data.py` (11 passed) |
| R5-4 | Standard eCTD loading, multiple sequences, indexed PDF inspection, indexed eSTAR chronology, sequence/document navigation, reopening, source preservation | `test_core_workflows_r5.py::test_ectd_sequences_estar_chronology_and_source_preservation`; `test_indexed_pdf_inspection.py` (12 passed); `test_indexed_estar_chronology.py` (10 passed); `test_ectd_v4.py` (12 passed); `test_document_lifecycle.py` (7 passed); `test_application_summary.py` (15 passed) |
| R5-5 | Non-eCTD folder scanning, nested folders, mixed formats, correspondence classification, chronology, refresh, missing/unreadable documents, error reporting | `test_correspondence_scanning.py` (10 passed); `test_core_workflows_r5.py::test_content_folder_unreadable_file_is_reported_in_user_visible_surfaces`; `test_content_sources.py` (10 passed); `test_email_records.py` (5 passed); `test_icsr_viewer.py` (11 passed) |
| R5-6 | PDF, DOCX, TXT, XML, HTML viewing; multi-page PDF navigation; missing, corrupt and encrypted PDFs; source preservation | `test_core_workflows_r5.py::test_document_viewing_formats_missing_corrupt_encrypted_and_navigation`; `test_pdf_restoration.py` (11 passed); `test_docx_renderer.py` (12 passed) |
| R5-7 | Document indexing on open, Current Document search for text and PDF, PDF content vs metadata search, search worker paths | `test_core_workflows_r5.py::test_document_open_indexes_text_and_pdf_and_search_finds_matches` and `test_search_task_distinguishes_metadata_and_pdf_content`; `test_study_tagging.py` (19 passed, real search worker); `test_leafy.py` (14 passed) |
| R5-8 | DMS connector configuration, browsing, retrieval, persistence, reopening, errors, read-only behavior | Existing mock-backed suites: `test_dms_connector.py` (10 passed), `test_dms_sources.py` (4 passed), `test_dms_connection_management.py` (8 passed), `test_dms_integration_ui.py` (20 passed), `test_mastercontrol_connector.py` (7 passed), `test_universal_dms_connector.py` (10 passed), `test_zenqms_connector.py` (9 passed). Mock DMS profiles under `dev/docs/DMS_PROFILE_*_MOCK.json` were used by the existing tests. |
| R5-9 | Identity registry tests and corrupt-registry window loading | Investigated separately; see section 6. `test_core_workflows_r5.py::test_corrupt_identity_registry_recovers_when_warning_is_suppressed` passes with the modal warning suppressed. |
| R5-10 | Broader automated suite with bounded timeouts | Full bounded run of all 53 test files; see section 5. |

## 4. Test commands

Base environment:

```text
cd C:\Users\mmatt\OneDrive\Desktop\URV-Dev\dev
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
```

Full bounded suite (one 240-second timeout per test file):

```text
for f in test_*.py; do
  timeout 240 .venv/Scripts/python.exe -B -m unittest -q "$f"
done
```

Focused regression set:

```text
for f in test_product_identity.py test_indexed_pdf_inspection.py \
  test_indexed_estar_chronology.py test_correspondence_scanning.py \
  test_leafy.py test_core_workflows_r5.py test_document_lifecycle.py \
  test_application_summary.py test_ectd_v4.py test_pdf_restoration.py \
  test_dms_connector.py test_dms_sources.py test_dms_connection_management.py \
  test_mastercontrol_connector.py test_universal_dms_connector.py \
  test_zenqms_connector.py; do
  timeout 180 .venv/Scripts/python.exe -B -m unittest -q "$f"
done
```

Syntax check: `.venv/Scripts/python.exe -B -m py_compile desktop_app.py
test_core_workflows_r5.py` (exit 0).

## 5. Test results

### New R5 focused suite

`test_core_workflows_r5.py`: **8 ran, 8 passed, exit 0**.

### Full bounded suite (53 files, including R1-R4 tests; R5 file added after the loop ran and was executed separately)

- Files completed with a summary: 52.
- Tests run in those 52 files: **650**.
- Passed: **625**.
- Failures: **13**.
- Errors: **10**.
- Skipped: **2** (`test_macos_build.py` 1, `test_session_manager.py` 1).
- Timeout: `test_identity_registry.py` (14 defined; 3 passed before a
  blocking modal warning; process exited with timeout code 124 at 240 s).
- Failing files: `test_document_viewer_dock.py` (3 failures),
  `test_feature_flags.py` (9 failures, 3 errors), `test_release_build.py`
  (1 failure, 4 errors), `test_restore_authority.py` (2 errors),
  `test_security_boundaries.py` (1 error).
- All other 47 completed files passed.
- `test_leafy.py` passed (14 tests) after the R5 repair. This file failed in R0
  with the PDF indexing error.

### Focused R1-R5 regression set after the R5 repair

16 suites ran, 156 tests passed, exit 0 for every suite: R1 9; R2 12;
R3 10; R4 10; `test_leafy.py` 14; R5 8; document lifecycle 7; application
summary 15; eCTD v4 12; PDF restoration 11; mock DMS suites 10, 4, 8, 7, 10
and 9. The targeted repair did not change any R1-R4 interface or behavior.

## 6. Confirmed defects and repairs

### R5-D1 - Opening a supported document raises "PDF indexing is unavailable"

- Reproduction: `test_leafy.py` failed at
  `_open_document_from_tree` -> `_open_record_source` ->
  `_schedule_document_index` -> `_launch_search_task("index", ...)`, which
  raised `RuntimeError("PDF indexing is unavailable.")`. The same path runs
  when a PDF finishes loading, when a search result is opened, and when a
  document tab becomes active.
- Root cause: a leftover stub in `EctdWindow._launch_search_task` raised for
  `mode == "index"` even though `SearchTask` already supports index mode with
  the PDFium backend (`search_pdf`) and bounded non-PDF text extraction. The
  existing tests mostly patched `_schedule_document_index`, so the defect was
  hidden outside `test_leafy.py`.
- Repair: removed the `mode == "index"` raise and assigned a valid search
  generation for index tasks. The existing `SearchTask`, cache update,
  `_on_search_completed` index handling, progress, and error reporting paths
  are unchanged. No new dependency was added.
- Regression evidence: `test_leafy.py` 14 passed; new R5 tests confirm that
  opening TXT and PDF documents finishes indexing, clears `_document_indexing`,
  populates `_text_cache`, and that Current Document text and PDF searches
  return hits. `test_core_workflows_r5.py` 8 passed.

### Investigated R4 observation - content folder extraction errors and `state.content_scan_errors`

- Confirmed behavior: a corrupt PDF in a non-eCTD content folder is isolated
  from valid records. Its `LifecycleEvent` carries `extraction_error`; the
  error is shown in the navigator tooltip ("Metadata extraction failed"), in
  Record Details ("Metadata extraction"), and in exported regulatory report
  warnings. It is not appended to `state.content_scan_errors` by
  `_add_content_folder_steps`.
- No user-visible reporting defect was demonstrated. The new R5 test asserts
  the tooltip and report warning surfaces; the valid file still loads. No
  error-reporting change was made.

### Investigated R0 timeout - `test_identity_registry.py::test_corrupt_registry_does_not_prevent_window_loading`

- Root cause: not an infinite loop and not a settings file failure. With a
  corrupt identity registry, `_remember_product_order` attempts to resolve the
  product identity, catches the registry error, logs a warning and opens a
  modal `QMessageBox.warning("Unable to Save Product Order", ...)` during
  application loading. The test runs offscreen without stubbing that modal, so
  `exec()` blocks until the external timeout.
- The test passes 3 earlier cases; the 4th blocks at that modal. When the modal
  is stubbed, the window loads, the corrupt registry bytes are unchanged, and
  the expected desktop_app error log is produced (new R5 test).
- Classification: application behavior (intentional blocking error dialog) plus
  test setup (missing modal stub under offscreen). It is not a hang and the
  window does load in interactive use after dismissal. No production change was
  made, because the warning is the existing user-visible error report and the
  R5 scope is core recovery; the manual checklist includes checking this
  dialog. The existing test was not modified.

## 7. Remaining failures and classification

| File / test | Result | Classification | Notes |
| --- | --- | --- | --- |
| `test_document_viewer_dock.py` (3 failures) | 3 F | Pre-existing stale test expectations | Record Date Report vs User Data Report, viewer toolbar action count (4 vs 2), lifecycle date/summary ordering. Present in R0; unrelated to R1-R5. |
| `test_feature_flags.py` (9 F, 3 E) | 12 | Pre-existing stale test setup/expectations | `_enabled_content_folders` is called by the test before an application is loaded, causing `_tree_content_service` KeyError; tree scan now also walks eCTD unindexed content roots, which the test does not expect. Present in R0; not caused by R1-R5. |
| `test_release_build.py` (1 F, 4 E) | 5 | Environment limitation and pre-existing release-smoke defect | Missing build-only `pefile`/`PyInstaller` (3 errors); `release_smoke.run_smoke` is absent from `release_smoke.py` (1 error, 1 failure). The `run_smoke` defect is a release/R8 gate, not a core workflow regression; recorded in R0. |
| `test_restore_authority.py` (2 E) | 2 | Pre-existing licensing test setup | `workspace.add` without professional tier raises `LicenseRequiredError`. Present in R0. |
| `test_security_boundaries.py` (1 E) | 1 | Pre-existing obsolete test reference | Patches removed `application_summary.open_pdf`. Present in R0. |
| `test_identity_registry.py` | Timeout | Test setup / environmental interaction with blocking modal | See section 6; recovery verified with modal stub. |

No new regression was found in R1-R5 functionality.

## 8. Comparison with R0

| Item | R0 | R5 |
| --- | --- | --- |
| Test files | 49 | 54 (53 in the bounded loop plus the new R5 suite) |
| Tests run | 609 across 48 files | 650 across 52 files, plus 8 R5 tests; `test_identity_registry.py` timed out |
| Passing files | 42 | 47 of 52 completed files, plus R5 suite |
| Failures / errors | 13 failures, 11 errors | 13 failures, 10 errors |
| Skipped | 2 | 2 |
| `test_leafy.py` | Failed: PDF indexing unavailable | Passed (14) after R5 repair |
| Indexed eSTAR chronology / non-eCTD tests | Not present as direct tests | R1-R4 focused suites passed (9 + 12 + 10 + 10) |
| `release_smoke.run_smoke` | Confirmed missing | Still missing; unchanged, outside R5 core scope |
| `test_identity_registry.py` | Timed out; unclassified | Root cause identified as blocking modal + missing test stub; recovery verified via R5 test |

## 9. Known limitations

- Native Windows interactive validation was not performed in R5. All evidence
  is from offscreen Qt tests on the development venv. No screenshots or
  manual mouse/keyboard checks were made against the actual desktop app.
- Packaged `URV.exe` runtime behavior and build tooling (`pefile`,
  `PyInstaller`) were not tested. `test_macos_build.py` skipped 1
  platform-specific test.
- The DMS validation used existing mock-backed connector suites and mock
  profile files; no live DMS system was contacted. Remote write operations are
  not part of the connector API; existing tests cover configuration, browsing,
  retrieval, persistence and error handling.
- `metadata_only` candidates for PDF files cannot currently suppress PDF content
  reads because the PDF-location search branch runs after the metadata-only
  check. Production search candidates use `metadata_only` for ZIP entries, not
  PDFs; this was not changed in R5.
- Search across all loaded applications uses the existing `--search-worker`
  subprocess and was exercised by `test_study_tagging.py` (19 passed) and the
  existing search tests; the R5 suite exercises Current Document indexing and
  search directly.
- `DisplayPreferences` can raise `OSError` when a malformed settings file is
  passed directly to `EctdWindow`. The normal startup path (`main`) catches
  this and offers reset/defaults/exit through `_prepare_startup_settings`;
  R5 tested that recovery path.
- Pre-existing test drift listed in section 7 remains. Tests were not changed
  merely to make the suite green.

## 10. Manual validation checklist for Michael (native Windows)

Use synthetic data only. Do not open or modify real regulatory records.

1. Start URV normally with a fresh settings profile and confirm the main
   window opens, menus and navigator are present, and Close exits normally.
2. Reopen URV with the same profile and confirm window layout and saved
   settings persist.
3. Open a synthetic eCTD application with at least two sequences and confirm
   sequence tree, document navigation, metadata panel and chronology display.
4. Open a synthetic non-eCTD/correspondence folder containing TXT, PDF, DOCX,
   XML and HTML files and confirm each opens in the viewer.
5. Open a multi-page PDF, move to page 2, and confirm page status updates.
6. Use Current Document search on a TXT file and on a PDF; confirm results
   highlight and navigate.
7. Use Current Application search across an eCTD sequence and a non-eCTD
   folder; confirm results open the right document.
8. Confirm a corrupt/missing/encrypted PDF shows an explicit message and does
   not block other records.
9. Open a configured mock DMS connection, browse and retrieve a document, and
   confirm no write operations occur.
10. Create a temporary corrupt identity registry in an isolated test profile
    only, start URV, confirm the "Unable to Save Product Order" warning appears
    and that the window loads after dismissal; confirm the file is unchanged.
11. Shut down and confirm there are no hanging processes or error dialogs.

## 11. R5 readiness assessment

R5 is `VALIDATED` for core automated regression purposes: startup, product and
application workflows, representative eCTD workflows, non-eCTD workflows, core
document viewing, core search/indexing behavior, DMS behavior via existing mock
suites, and corrupt-settings/corrupt-registry recovery were exercised with
synthetic data and isolated settings. One core defect was repaired and covered
by regression evidence. No unresolved critical core regression remains.

Native Windows interactive validation and packaged-runtime testing remain
outstanding (see sections 9 and 10) and must be recorded before R8 release
preparation. Pre-existing test drift and the `run_smoke` release defect remain
tracked for later phases.

R6 may begin after explicit authorization. Do not proceed automatically.
