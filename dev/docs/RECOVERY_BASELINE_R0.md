# URV Recovery Phase R0 Baseline

Document date: 2026-12-26. Scope: testing, investigation and documentation
only. No production code, tests, dependencies, packaging files or version
information were changed. No commit or push was made.

## 1. Repository identification

- Git root: `C:\Users\mmatt\OneDrive\Desktop\URV-Dev`
- Application source directory: `dev/`
- Git command used to confirm the root: `git rev-parse --show-toplevel`
- Working tree at start: clean except untracked `dev/docs/RECOVERY_PLAN_R1_R8.md`
  from the planning task. No tracked files were modified.
- Working tree during R0: only the two recovery documentation files
  (`dev/docs/RECOVERY_PLAN_R1_R8.md` and `dev/docs/RECOVERY_BASELINE_R0.md`)
  are untracked. No other changes.

### Current revision

- Branch: `main`
- HEAD commit: `4463ee9c17affe406db111bb0df913a5e18334fe`
  ("Fix GitHub helper scripts for Windows")
- Recent history:
  - `4463ee9` Fix GitHub helper scripts for Windows
  - `a006a41` Log startup verification message
  - `3c2e520` Restore PDF-related features and add Windows dev launch scripts
  - `2e2a4b8` Initial commit: URV source, tests, build config and project docs.
- Commit `3c2e520` is present in the current branch history
  (`git merge-base --is-ancestor 3c2e520 HEAD` returned success).

### Recovery target implementations

All planned targets exist in the tested revision:

| Target | Location | Current state |
| --- | --- | --- |
| `product_identity.detected_product_name` | `dev/product_identity.py:74` | Implementation present |
| `desktop_app._indexed_pdf_inspection_worker` | `dev/desktop_app.py:1437` | Implementation present |
| `EctdWindow._add_indexed_estar_events` | `dev/desktop_app.py:14063` | Implementation present (helper at 14086) |
| `CorrespondenceService._read_source_event` | `dev/correspondence.py:1103` | Implementation present |
| `pdf_comparison.extract_pdf` | `dev/pdf_comparison.py:43` | Implementation present |
| `report_export._write_pdf` | `dev/report_export.py:135` | Implementation present |
| `product_relevance.scan_record` | `dev/product_relevance.py:143` | Implementation present |
| `published_output_check.inspect_signature_and_forms` | `dev/published_output_check.py:251` | Implementation present |
| `DocumentViewerPane._remote_destination_page` | `dev/desktop_app.py:5471` | Implementation present |
| `combined_pdf.create_combined_pdf` | `dev/combined_pdf.py:49` | Deliberate stub: raises `ValueError("Combined-PDF generation is temporarily unavailable.")` |

The presence of an implementation is not evidence that it is correct or
validated.

## 2. Environment inventory

- Operating system: Windows 11, version 10.0.26300.10251 (from `cmd /c ver`;
  Git Bash reports MINGW64_NT-10.0-26300).
- Python under test: `dev\.venv\Scripts\python.exe`
  - CPython 3.15.2, 64-bit (AMD64), MSC v.1951
  - `Windows-11-10.0.26300-SP0`
- System Python: Python 3.15.2 at
  `C:\Users\mmatt\AppData\Local\Programs\Python\Python315\python.exe`, with
  only pip installed (no project dependencies). `py` and `python` are not
  available on the Git Bash PATH; the `python` alias points to the Microsoft
  Store placeholder.
- Virtual environment matches the Windows runtime lock versions
  (`requirements-win.lock`), and `pip check` reports no broken requirements.

Installed packages in `dev\.venv`:

| Package | Version | Notes |
| --- | --- | --- |
| PySide6_Essentials | 6.12.0 | Qt UI and PDF rendering |
| PySide6_Pdf | 6.12.0.140 | Qt PDF module |
| shiboken6 | 6.12.0 | Qt bindings |
| pypdfium2 | 5.16.0 | PDF text/structure extraction, PDF report writing |
| pypdf | 7.3.1 | PDF parsing (AcroForm, links, attachments) |
| cryptography | 51.0.1 | pypdf crypto backend |
| cffi | 2.1.1 | dependency |
| pycparser | 3.12 | dependency |
| openpyxl | 3.1.5 | Excel viewer/report export |
| et_xmlfile | 2.0.0 | openpyxl dependency |
| defusedxml | 0.7.1 | safe XML parsing |
| olefile | 0.47 | OLE/email parsing |
| mtdxpdf | 0.4.0 | DOCX renderer; imported as `dxpdf` |
| pip | 26.2.2 | environment tool |

- No PyMuPDF package is installed. No `pymupdf`/`fitz` runtime import was
  found in active source.

Testing and analysis tools:

- Python standard library `unittest` is available.
- `pyflakes`, `ruff`, `flake8`, `mypy`, `pylint`, `pytest` and `pyright` are
  not installed in the project venv, the system Python, or on PATH. No
  analyzer was installed.

Environment limitations and differences from the intended Windows release
runtime:

- Tests ran with `QT_QPA_PLATFORM=offscreen`, `PYTHONDONTWRITEBYTECODE=1`
  using the source tree and a development virtual environment.
- The intended release runtime is a one-file, windowed `URV.exe` built from
  the isolated locked build environment with PyInstaller and pefile. Those
  build-only tools are not installed in the development venv, so build-helper
  tests that import `pefile` or `PyInstaller` fail here. This is an
  environment limitation, not a runtime failure.
- Qt was exercised only with the offscreen platform. Native Windows UI
  behavior, focus, scaling, dialogs and packaged-runtime behavior were not
  tested in R0.
- The locked release environment requires Windows x64 CPython 3.15. The dev
  venv uses CPython 3.15.2 x64 on Windows, which matches that requirement at
  the interpreter level.

## 3. Static analysis results

No Pyflakes-compatible analyzer is installed. A read-only fallback check was
used with the project Python:

- Command:
  `.venv\Scripts\python.exe -B C:/Users/mmatt/AppData/Local/Temp/urv_r0_static.py`
- Method: `ast.parse` for syntax, AST import walk with
  `importlib.util.find_spec` against the dev venv for import resolution, and
  `symtable` global-reference analysis for undefined global names. The
  script was written to the system temp folder, outside tracked source.
- Files analyzed: 109 production `.py` files (all non-test modules under
  `dev/`, excluding `.venv`, `__pycache__`, `web-demo`, and the
  `Code clean up files` folder) and 49 test files.

Diagnostic counts:

| Category | Production | Tests |
| --- | --- | --- |
| Syntax errors | 0 | 0 |
| Missing imports | 3 | 1 |
| Undefined global names | 1 | 0 |

Missing import diagnostics:

| File | Line | Module | Classification |
| --- | --- | --- | --- |
| `packaging/build_release.py` | 57 | `pefile` | Build-time only; absent from dev venv by design. Not a runtime defect. |
| `packaging/build_release.py` | 58 | `PyInstaller.archive.readers` | Build-time only; absent from dev venv by design. Not a runtime defect. |
| `worker_security.py` | 12 | `resource` | POSIX-only import inside the `os.name != "nt"` branch. False positive on Windows; resolves on POSIX. |
| `test_release_build.py` (test) | 55 | `PyInstaller.utils.win32.versioninfo` | Build-time test dependency absent from dev venv. Environment limitation. |

Undefined global name diagnostic:

| File | Location | Name | Classification |
| --- | --- | --- | --- |
| `release_smoke.py` | `main()`, line 106 | `run_smoke` | Genuine defect. No definition or import exists for `run_smoke`. Confirmed at runtime (see section 4). |

Targeted checks on the focus functions:

- No syntax, import or undefined-global diagnostic was found in
  `product_identity.py`, `desktop_app.py`, `correspondence.py`,
  `pdf_comparison.py`, `report_export.py`, `product_relevance.py`,
  `published_output_check.py` or `combined_pdf.py`.
- All nine implemented target functions and the `create_combined_pdf` stub
  are defined at the locations listed in section 1.
- Analyzer limits: the fallback check does not match Pyflakes output
  categories one-for-one. It does not fully check local-scope undefined
  names, dynamic imports, attribute existence, or type errors. Results are
  evidence for syntax, import resolution and global-name references only.

## 4. Import and worker results

### Production module imports

- Command: `.venv\Scripts\python.exe -B C:/Users/mmatt/AppData/Local/Temp/urv_r0_imports.py`
  with `QT_QPA_PLATFORM=offscreen`, `PYTHONDONTWRITEBYTECODE=1`, 120-second
  timeout.
- 45 of 45 selected production modules imported successfully, including
  `desktop_app`, `product_identity`, `correspondence`, `pdf_comparison`,
  `report_export`, `product_relevance`, `published_output_check`,
  `combined_pdf`, `release_smoke`, `worker_stdio`, `worker_security`,
  DMS connectors and viewers. Slowest import was `desktop_app` at about
  0.61 seconds. Successful import is not evidence of successful execution.

### Worker entry-point checks

All worker commands used the project venv Python with `-B`,
`QT_QPA_PLATFORM=offscreen`, `PYTHONDONTWRITEBYTECODE=1`, piped JSON input,
and a 30 to 60 second timeout.

| Entry point | Result |
| --- | --- |
| `--indexed-pdf-inspection-worker` | Starts and executes. Input `[]` returned `{"results": []}`, exit 0. A synthetic text PDF plus a missing path returned progress lines (`processed` 1 and 2), `checked` with `detected: false` and `missing`, exit 0. |
| `--search-worker` | Starts and executes with a complete request (`candidates`, `correspondence`, `sequence_roots`, `study_applications`, `generation`, `mode`, `query`). Returned `{"type": "completed", "errors": []}`, exit 0. An incomplete request missing the required `correspondence` key exited 1 with a privacy-safe log message; that is input-protocol validation, not an indexed-worker NameError. |
| `--summary-worker` | Starts and executes a minimal request file. Wrote result JSON with empty values/sources and no errors, exit 0. |
| `--published-output-worker` | Starts and validates input. Returned structured JSON errors for a nonexistent sequence path and for a `0000` folder missing `index.xml`, exit 1. Full successful sequence inspection was not exercised. |
| `--release-smoke` | Starts but fails. Wrote report `{"checks": {}, "passed": false, "error": "NameError: name 'run_smoke' is not defined"}`, exit 1. |
| `--combined-pdf-worker` | Starts and exits 1 with `{"type": "error", "error": "Combined-PDF generation is temporarily unavailable."}`. Expected for R6.6. |
| `--pdf-comparison-worker` | Starts; empty `{}` request returned `{"error": "'older'"}`, exit 0 (protocol validation). |
| `--product-relevance-worker` | Starts and executes an empty request; returned `{"type": "complete"}`, exit 0. |
| `--docx-render-worker` | Starts; empty `{}` request exited 1 with no stdout. Not a required R0 target; full request not tested. |

### Worker flag and packaging consistency

- `worker_stdio.configure_windowed_stdio` and the `desktop_app.py` dispatcher
  both list the same eight worker flags: `--search-worker`,
  `--summary-worker`, `--pdf-comparison-worker`, `--combined-pdf-worker`,
  `--product-relevance-worker`, `--docx-render-worker`,
  `--published-output-worker`, `--indexed-pdf-inspection-worker`.
- `--release-smoke` is handled in `desktop_app.py` but is not a stdio worker
  flag, which matches its design.
- Packaging observation: `published_output_check` is not in
  `REQUIRED_MODULES` in `packaging/build_release.py`, and `urv.spec`
  `hiddenimports` lists only `worker_stdio`, `docx_renderer`, `dxpdf`,
  `dxpdf._paths`, `dxpdf._native`, `pypdfium2.raw` and `pypdfium2_raw`.
  `desktop_app.py` imports `published_output_check` in its worker branch, so
  PyInstaller analysis may still collect it. Verify this in R7; no change was
  made in R0.

## 5. Focused automated test results

All tests ran with:

```text
cd C:\Users\mmatt\OneDrive\Desktop\URV-Dev\dev
QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
.venv\Scripts\python.exe -B -m unittest -q <test_file.py>
```

Each test file had a 180-second timeout. Temporary output stayed in the
system temp folder (`/tmp/urv_r0_tests`), outside tracked source. Tests used
their own temporary directories and settings; no real submissions or user
data were used.

Overall: **49 test files, 623 defined test methods**. 48 files produced a
summary: **609 tests ran**, 42 files passed, 6 files failed
(13 failures, 11 errors) and 2 tests were skipped. One file timed out before
completing. Every failure below is classified; none was repaired in R0.

### Group summary

| Phase group | Test files reviewed | Result |
| --- | --- | --- |
| R1 Product initialization | `test_product_order.py`, `test_application_summary.py`, `test_restore_authority.py`, `test_user_entity_data.py` | 47 ran; 45 passed; 2 errors. No test directly calls `detected_product_name`. |
| R2 Indexed PDF inspection | `test_pdf_restoration.py`, plus indirect `test_application_summary.py` | 11 ran, all passed. No test references `_indexed_pdf_inspection_worker` or `IndexedPdfInspection`. |
| R3 Indexed eSTAR chronology | `test_pdf_restoration.py`, `test_product_order.py` (indirect) | No test references `_add_indexed_estar_events` or `IndexedPdfInspection`. eSTAR detection tests in `test_pdf_restoration.py` passed (11). |
| R4 Non-eCTD scanning | `test_content_sources.py`, `test_reports.py`, `test_feature_flags.py`, `test_email_records.py`, `test_product_relevance.py` | 57 ran; 45 passed; 9 failures; 3 errors. `test_reports.py` only calls `_read_source_event` indirectly. |
| R5 Core workflows | Remaining core/UI suites: `test_document_viewer_dock.py`, `test_ectd_v4.py`, `test_document_lifecycle.py`, `test_record_links.py`, `test_sequence_comparison.py`, `test_security_boundaries.py`, `test_hidden_records.py`, `test_study_tagging.py`, `test_icsr_viewer.py`, `test_spl.py`, `test_excel_viewer.py`, `test_xport.py`, `test_define_metadata.py`, `test_docx_renderer.py`, `test_dms_*.py`, connectors, viewers | Mostly passed, with the failures and timeout listed below. |
| R6 Optional PDF features | `test_pdf_restoration.py`, `test_reports.py`, `test_product_relevance.py`, `test_document_viewer_dock.py`, `test_release_build.py` | 102 ran; 94 passed; 4 failures; 4 errors. No direct tests for `extract_pdf`, `_write_pdf`, `inspect_signature_and_forms`, `_remote_destination_page`, or successful `create_combined_pdf`. |

### Passing test files (42)

`test_application_summary.py` (15), `test_backup_snapshot.py` (12),
`test_content_sources.py` (10), `test_date_display.py` (3),
`test_define_metadata.py` (17), `test_dms_connection_management.py` (8),
`test_dms_connector.py` (10), `test_dms_integration_ui.py` (20),
`test_dms_sources.py` (4), `test_document_lifecycle.py` (7),
`test_docx_renderer.py` (12), `test_ectd_statistics.py` (3),
`test_ectd_v4.py` (12), `test_email_records.py` (5), `test_excel_viewer.py` (3),
`test_hidden_records.py` (7), `test_icsr_viewer.py` (11),
`test_licensing.py` (7), `test_macos_build.py` (8, 1 skipped),
`test_mastercontrol_connector.py` (7), `test_metadata_export.py` (7),
`test_node_icons.py` (6), `test_pdf_restoration.py` (11),
`test_performance_metrics.py` (9), `test_product_order.py` (6),
`test_product_relevance.py` (8), `test_record_links.py` (43),
`test_reports.py` (16), `test_restore_readiness.py` (5),
`test_restore_transaction.py` (16), `test_sequence_comparison.py` (6),
`test_session_manager.py` (16, 1 skipped), `test_spl.py` (13),
`test_study_tagging.py` (19), `test_universal_dms_connector.py` (10),
`test_user_data_manager.py` (12), `test_user_data_report.py` (4),
`test_user_entity_data.py` (11), `test_user_preferences.py` (21),
`test_user_review_data.py` (16), `test_xport.py` (19),
`test_zenqms_connector.py` (9).

### Failing or incomplete test files

| File | Ran | Failures | Errors | Classification and details |
| --- | --- | --- | --- | --- |
| `test_document_viewer_dock.py` | 46 | 3 | 0 | Stale test expectations. Reports menu expects `record_date_report_action` but the window now exposes `user_data_report_action` ("User Data Report"). Viewer toolbar expects 2 actions but the pane has 4. Lifecycle date/summary ordering expectation differs. Not R1-R4 target functions; do not repair in R0. |
| `test_feature_flags.py` | 18 | 9 | 3 | Mixed. Menu/action expectation mismatches across all feature-flag combinations (8 failures) and overlapping-folder expectation (1 failure). `KeyError` in `_loaded_applications` for `_tree_content_service` during `_start_summary_refresh` (2 errors, `test_summary_worker_request_contains_only_enabled_roots`) and in `test_legacy_folders_are_consolidated_under_non_ectd` (1 error). Needs investigation in R4/R5; may be stale test setup or state regression. |
| `test_release_build.py` | 21 | 1 | 4 | Environment: 3 errors from missing build-only `pefile`/`PyInstaller`. Genuine defect: `run_smoke` missing from `release_smoke.py` causes 1 error (patch target absent) and 1 failure of the release-smoke subprocess test with `NameError: name 'run_smoke' is not defined`. |
| `test_restore_authority.py` | 15 | 0 | 2 | Licensing: two workspace tests call `workspace.add` without professional tier; `LicenseManager.require_folder` raises `LicenseRequiredError`. Likely test setup/default license state, not R1-R4 target code. Confirm in R1/R5. |
| `test_security_boundaries.py` | 31 | 0 | 1 | Obsolete test: patches `application_summary.open_pdf`, which no longer exists (PDF access moved to `pdf_processing.PdfDocument`). Stale test reference from the PDF backend change. |
| `test_leafy.py` | 14 | 0 | 1 | Functional failure in an optional feature: opening a correspondence event calls `_open_record_source` → `_schedule_document_index` → `_launch_search_task("index", ...)`, which raises `RuntimeError("PDF indexing is unavailable.")`. This shows the document-index path is disabled/missing after the PDF backend change. Leafy itself is optional, but the underlying index path can affect document opening. |
| `test_identity_registry.py` | Not completed | - | - | Timeout at 180 seconds (also at 40 seconds with `-v`). The first 4 tests passed; it then hung in `test_corrupt_registry_does_not_prevent_window_loading` during window construction. Classified as an environment/test hang requiring investigation; not evaluated in R0. |

No tests were modified. No timeouts other than `test_identity_registry.py`
occurred. No real regulatory files or user settings were used.

## 6. Comparison with the previous independent review

Historical review values (not current baseline):

| Item | Previous review | Current R0 result | Status |
| --- | --- | --- | --- |
| Pyflakes diagnostics | 76 | Not measured with Pyflakes; Pyflakes not installed | Cannot compare directly. Fallback static check found 0 syntax errors, 4 missing-import items, 1 undefined global. |
| Undefined names | 8 across 7 files | 1 genuine undefined global (`run_smoke` in `release_smoke.py`); 3 missing imports are build-only/POSIX-conditional; 0 in tests | Partly resolved; only one confirmed remaining in the fallback scope. The other historical undefined names cannot be rechecked with Pyflakes without installing it. |
| Tests executed | 115 | 609 ran across 48 files; 1 file timed out (14 defined tests in that file, 4 passed before hang) | The current suite is larger; different selection, so not a like-for-like comparison. |
| Failures | 4 | 13 | Changed test set; not comparable as a simple count. |
| Errors | 20 | 11 | Changed test set; not comparable as a simple count. |
| Skipped | 8 | 2 | Changed test set; not comparable as a simple count. |
| Indexed PDF worker NameError | Reported | Not reproducible. Worker starts, processes synthetic PDF and missing entries, exits 0. | Resolved or not present in this revision. Representative eCTD loading still needs R2/R5 validation. |
| Release smoke NameError | Reported | Reproducible. `run_smoke` is not defined; release smoke exits 1 and writes the NameError. | Remains open. |

Additional observations not in the earlier review:

- All nine target functions from R1-R4 and R6.1-R6.5 now have source bodies.
- `combined_pdf.create_combined_pdf` remains an explicit unavailable stub.
- Direct tests are missing for most restored functions (see section 5).

## 7. Known limitations

- No Pyflakes/Pyright/Ruff analyzer was available. Static analysis used a
  stdlib fallback and cannot be compared one-for-one with the historical
  Pyflakes counts.
- Tests ran offscreen on Windows; native interactive Windows behavior and
  packaged-runtime behavior were not tested.
- Several worker checks used minimal or invalid requests to verify startup
  and error handling; successful end-to-end paths were exercised only for
  the indexed PDF worker (synthetic PDF) and an empty search/summary request.
- Full successful Published Output Check execution was not tested.
- The share of test failures caused by stale test expectations versus
  product defects is not fully determined for `test_feature_flags.py`,
  `test_document_viewer_dock.py` and `test_restore_authority.py`.
- `test_identity_registry.py` could not be completed because of a hang.

## 8. Unresolved blockers

1. `release_smoke.run_smoke` is missing, so `--release-smoke` always fails
   with `NameError`. This blocks the packaged-release smoke gate for R8 and
   should be handled outside R1 unless it impacts a recovery target.
2. `_launch_search_task("index", ...)` raises "PDF indexing is unavailable",
   breaking the document-index path used when opening records (seen in
   `test_leafy`). The impact on core document opening and search must be
   checked in R5.
3. `test_identity_registry.py` hangs in window-construction testing; not yet
   classified.
4. Several existing tests are stale or fail due to environment limits
   (missing build tools, licensing setup, removed `open_pdf` attribute, UI
   action expectations). These must be triaged before R5/R7, but must not be
   "fixed" silently.
5. R1-R4 and R6.1-R6.5 implementations exist but lack direct tests. Do not
   mark any phase validated based on this baseline.
6. R6.6 combined PDF remains unavailable by design.

## 9. Recommendations for R1

1. Begin R1 with `product_identity.detected_product_name` only. The function
   exists; validate it with new focused tests using synthetic PDF/text/DOCX
   cover letters, placeholder names, missing cover letters, and existing
   saved Product Name/Product ID settings. Do not rewrite it before testing.
2. Keep R1 scope narrow. Do not fix `run_smoke`, document indexing, test
   drift or `combined_pdf` during R1.
3. Record R1 validation evidence in the recovery plan; mark R1
   `IMPLEMENTED - VALIDATION PENDING` only if a new implementation is needed,
   and `VALIDATED` only after focused tests pass.
4. Obtain approval before installing Pyflakes or another analyzer for future
   phases. A fast undefined-name check is planned for R7.
5. Do not treat this baseline's 609-test run as a full-suite pass or as
   packaged-runtime evidence.

## Reproducibility notes

- All commands ran from `C:\Users\mmatt\OneDrive\Desktop\URV-Dev\dev` with
  the project venv.
- Static-analysis and import-check helper scripts were written to the system
  temp folder and are not part of the repository.
- Test logs remain in the system temp folder (`/tmp/urv_r0_tests`, outside
  tracked source) and are not committed.
- No production code, existing test, dependency, packaging file, version, or
  feature was changed during R0.
