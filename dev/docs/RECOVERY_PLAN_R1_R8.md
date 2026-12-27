# URV Recovery Plan (Phases R1-R8)

Document status: Planning only. No functional code, version, or feature was
changed when this plan was created (2026-12-26).

## Overall recovery objective

Restore URV's core review functionality after the removal of PyMuPDF, while
preserving the existing architecture, existing user data and configurations,
source documents, read-only review behavior, DMS connector functionality, and
core product principles. Do not reintroduce PyMuPDF.

## Recovery principles

1. Restore functionality before cleanup.
2. Address one phase at a time. Do not proceed automatically between phases.
3. Prefer minimal, targeted changes.
4. Preserve existing user data and configurations.
5. Preserve source documents without modification.
6. Maintain read-only regulatory document review.
7. Do not reintroduce PyMuPDF. Use existing PDF dependencies (`pypdfium2`,
   `pypdf`) where appropriate.
8. Preserve DMS connector functionality.
9. Avoid unrelated refactoring.
10. Validate each phase before proceeding. Mark a phase `VALIDATED` only when
    test evidence exists.
11. Do not claim functionality is restored without tests.
12. Do not permanently delete a feature without approval. If a feature cannot
    be restored, recommend temporarily disabling its UI entry point.

## Working baseline observed at plan creation

Repository: `C:\Users\mmatt\OneDrive\Desktop\URV-Dev`, source in `dev/`,
documentation in `dev/docs/`. Current application version is Beta 0.3
(`URV_VERSION = "0.3"`, Windows metadata 0.3). The working tree was clean.

Important observations:

- Commit `3c2e520` ("Restore PDF-related features...") already added source
  implementations for R1, R2, R3, R4, R6.1, R6.2, R6.3, R6.4, and R6.5. These
  implementations have not been validated by the recovery test plan and are
  not marked validated in this document.
- R6.6 (`combined_pdf.create_combined_pdf`) is still an explicit stub that
  raises "Combined-PDF generation is temporarily unavailable." The UI entry
  point is already labeled and handled as unavailable, and the worker entry
  point returns the same error.
- No static undefined-name/import check is configured in the repository.
- Existing tests do not directly cover most of the R1-R4 and R6 functions.
- Documentation contains stale references (see R7).

## Phase descriptions

### R0 - Baseline testing and static analysis

Establish a reproducible baseline of the current development repository before
beginning R1: repository verification, environment inventory, static analysis,
controlled import and worker checks, and focused automated test results. R0 is
testing and documentation only. Do not repair application functionality.

- Status: `VALIDATED` (completed 2026-12-26).
- Evidence: [RECOVERY_BASELINE_R0.md](RECOVERY_BASELINE_R0.md).
- Tested revision: `main` at `4463ee9c17affe406db111bb0df913a5e18334fe`.
- Key R0 findings: 0 syntax errors in 109 production and 49 test files; one
  genuine undefined global (`run_smoke` in `release_smoke.py`); 45/45 selected
  production modules imported; indexed PDF worker executed with synthetic
  input; 609 tests ran with 42 files passing, 6 failing and one test file
  timing out.
- R1-R4 and R6.1-R6.5 implementations are present but not validated.

### R1 - Restore product initialization

- Target: `product_identity.detected_product_name`.
- Investigate and restore the missing function and resolve `NameError`
  failures affecting new product initialization and dependent features.
- Validate product creation, metadata initialization, and existing product
  loading.
- Preserve saved Product Name / Product ID settings, legacy setting keys, and
  existing product registration data.
- Validation: focused tests for new product creation, explicit
  `Product Name:` detection in PDF/text/DOCX cover letters, placeholder and
  missing values, saved-setting compatibility, and existing product loading in
  an isolated settings profile.
- Status: `VALIDATED` (completed 2026-12-26). The existing implementation from
  commit `3c2e520` was validated rather than recreated. One targeted repair was
  made: `_cover_text` now reads only the documented first five PDF pages
  (`_COVER_PDF_PAGES = 5`) instead of all pages. No saved settings or source
  files are changed.
- Added `dev/test_product_identity.py` (9 focused R1 tests). Evidence:
  `test_product_identity.py` 9 passed; `test_application_summary.py` 15
  passed; `test_product_order.py` 6 passed; `test_user_entity_data.py` 11
  passed; `test_restore_authority.py` 13 passed with the same 2 pre-existing
  licensing setup errors recorded in R0 (not related to R1).

### R2 - Restore indexed PDF inspection

- Target: `desktop_app._indexed_pdf_inspection_worker`.
- Restore indexed PDF inspection required by eCTD loading and document
  inspection workflows, using the current PDFium-based architecture.
- Validate worker execution (stdin/stdout JSON protocol, progress lines, error
  responses, exit codes) and representative eCTD loading paths.
- Preserve worker entry point and security restrictions, PDF size/page/text
  limits, and source file immutability.
- Validation: worker protocol tests, eSTAR detection caching tests, and
  representative eCTD loading tests.
- Status: `VALIDATED` (completed 2026-12-26). The existing implementation from
  commit `3c2e520` was validated rather than recreated. One targeted repair was
  made in `dev/desktop_app.py`: `_add_indexed_estar_events_steps` previously
  raised `RuntimeError` when a worker request failed or returned no results,
  which aborted ordinary eCTD loading. It now records the error in
  `state.indexed_estar_errors` and `state.content_scan_errors`, logs a warning,
  shows a status message, and continues loading without eSTAR detection. It
  also rejects result lists with an invalid length. No cache format, worker
  protocol, packaging, dependency, or PyMuPDF-related code was changed.
- Added `dev/test_indexed_pdf_inspection.py` (12 focused tests). The direct
  `inspect_indexed_pdf_entries` tests cover readable non-eSTAR and
  representative eSTAR PDFs, missing/corrupt/zero-byte/password-protected/
  empty-password-encrypted PDFs, multiple sources, a bounded 12-page PDF,
  repeated inspection, valid cache reuse, invalid cache entries, changed-file
  and timestamp invalidation, invalid requests, and unchanged source bytes.
  Worker subprocess tests use the real `--indexed-pdf-inspection-worker` entry
  point and verify progress lines, structured results, exit code 0, JSON error
  responses with exit code 1, and unchanged sources. eCTD loading tests use
  synthetic sequences and isolated settings; they verify synchronous loading,
  cache population and invalidation, background `SubmissionParseDialog` loading
  through the real worker, and graceful fallback without blocking eCTD loading
  when inspection raises, returns invalid results, or the worker fails to start.
- Test results: `test_indexed_pdf_inspection.py` 12 passed (exit 0);
  `test_document_lifecycle.py` 7 passed; `test_application_summary.py` 15
  passed; `test_ectd_v4.py` 12 passed; `test_pdf_restoration.py` 11 passed;
  `test_product_identity.py` 9 passed; `test_product_order.py` 6 passed;
  `test_user_entity_data.py` 11 passed; `test_content_sources.py` 10 passed;
  targeted `test_release_build.py` worker-pipe tests 3 passed;
  `py_compile` passed for `desktop_app.py` and the new test file.
  `test_security_boundaries.py` had 1 pre-existing error
  (`test_excluded_dsur_is_never_opened`, the obsolete `application_summary.open_pdf`
  patch already recorded in R0), unrelated to R2.
- Remaining limitations: background inspection has no explicit overall timeout
  or user cancellation in `SubmissionParseDialog`; it relies on the worker
  process failure/exit handling and the existing worker CPU limit (3600s).
  Cache validity is the existing `(mtime_ns, size)` stamp, so an identical
  stamp and size could theoretically reuse a stale result. Missing-file results
  do not evict an old cache entry; the file is still checked again and missing
  files are reported during workspace restoration. Background dialog tests were
  slow on the current host but completed. Native Windows interactive dialogs
  were not manually observed; tests ran offscreen. Detailed eSTAR chronology
  behavior remains under R3.

### R3 - Restore indexed eSTAR chronology

- Target: `EctdWindow._add_indexed_estar_events`.
- Restore chronology integration for indexed eSTAR records. Preserve existing
  chronology ordering, metadata, and source references.
- Must use the inspection path restored in R2.
- Validation: representative eSTAR indexing tests (detected and non-eSTAR
  indexed PDFs, cache reuse, unavailable/error handling, unchanged ordering
  and source references).
- Status: `VALIDATED` (completed 2026-12-26). The existing chronology path was
  validated rather than redesigned. One targeted repair was made in
  `dev/desktop_app.py`: `_add_indexed_estar_event` now sets
  `event.associated_sequence = sequence.number` when no saved override exists,
  using the same convention as other sequence-associated chronology records.
  Previously the `LifecycleTreeItem` carried the sequence, but the event's
  `associated_sequence` metadata stayed empty, so chronology history/report
  rows and sequence lookup consumers could not associate indexed eSTAR events
  with their originating eCTD sequence.
- Added `dev/test_indexed_estar_chronology.py` (10 focused tests) using
  synthetic eCTD sequences, synthetic eSTAR PDFs, isolated settings, and
  unchanged source checks. Tests cover: a single indexed eSTAR PDF with
  attachment, metadata, source path, sequence association, and navigation
  targets; multiple indexed eSTAR PDFs across multiple sequences with dates,
  ordering, and association; no-eSTAR submissions preserving ordinary
  chronology; repeated chronology construction without duplicate events and
  with cache reuse; cache invalidation after a PDF changes and changes back;
  negative detection producing no false events; missing and malformed results
  reported through existing error lists without blocking chronology; worker
  failure and invalid result lists preserving ordinary chronology; documented
  `file_modified` date fallback; and background `SubmissionParseDialog` loading
  through the real R2 worker creating the indexed eSTAR event.
- Test results: `test_indexed_estar_chronology.py` 10 passed (exit 0);
  `test_indexed_pdf_inspection.py` 12 passed; `test_document_lifecycle.py` 7
  passed; `test_application_summary.py` 15 passed; `test_ectd_v4.py` 12 passed;
  `test_pdf_restoration.py` 11 passed; `test_product_identity.py` 9 passed;
  `test_product_order.py` 6 passed; `test_user_entity_data.py` 11 passed;
  `test_content_sources.py` 10 passed; targeted
  `test_document_viewer_dock.py` date-format test passed, while
  `test_lifecycle_dates_overrides_sorting_and_summary` has the same pre-existing
  stale ordering expectation recorded in the R0 baseline (not caused by R3).
  `py_compile` passed for `desktop_app.py` and both focused test files.
- Remaining limitations: indexed eSTAR event metadata is still read through
  `CorrespondenceService._read_event` and its existing content/metadata cache
  after the R2 worker detects eSTAR; the R2 background timeout/cancellation
  limitations remain. Event dates use the existing extraction rules (PDF
  content/PDF metadata/filename/`file_modified`), not the sequence submission
  date; `file_modified` dates are marked for review. Event titles use PDF
  metadata when present. Source PDFs remain byte-for-byte unchanged. Native
  Windows interactive dialogs were not manually observed; tests ran offscreen.
  Non-eCTD scanning remains under R4.

### R4 - Restore non-eCTD scanning

- Target: `CorrespondenceService._read_source_event`.
- Restore extraction and scanning of non-eCTD records and correspondence.
  Preserve source files, metadata, and existing record classification behavior.
- Validation: representative non-eCTD workflows (PDF, text, DOCX, email, XML,
  folders, missing/corrupt files, eSTAR files) and unchanged source bytes.
- Status: `VALIDATED` (completed 2026-12-26). The existing implementation in
  commit `3c2e520` was validated without redesign. No production files were
  modified for R4; no confirmed defect required repair. Callers use the shared
  path `_read_cached_source_event` -> `_read_event` / `MetadataCache` ->
  `_read_source_event`, including `_correspondence_events`,
  `correspondence_inventory`, eSTAR folder events, unindexed sequence content,
  linked non-eCTD files, and `_add_content_folder_steps` chronology items.
- Findings: supported extraction uses `pypdfium2`/`pypdf` PDF helpers,
  `zipfile` Office text/core properties, bounded text decoding for
  TXT/XML/CSV/JSON/HTML/XSL/XSD/DTD/LOG/MD, email/MSG readers, and existing
  SPL/ICSR XML readers; no PyMuPDF remains in the correspondence path.
  Classification, source types (`Correspondence`, `Non-eCTD`, `ICSR`, `Other`),
  date precedence/fallbacks, application-ID evidence, event titles, email
  attachments, eSTAR records, and unindexed-sequence association behave as
  documented by existing code. Unsupported extensions become `Other` records.
  Failed files remain isolated: per-file extraction errors are stored on the
  event and shown in tooltips, details, and report warnings, while one raised
  read error is collected in `scan_errors` without stopping other events.
  Sources remain byte-for-byte unchanged across extraction, scans, cache use,
  refresh, chronology, and navigation. The shared chronology cache was
  validated for reuse, source-change invalidation, invalid-payload recovery,
  missing-file handling, and R3 indexed eSTAR compatibility.
- Added `dev/test_correspondence_scanning.py` (10 focused tests) using synthetic
  PDF, DOCX, TXT, MD, XML, CSV, HTML, EML, MSG, SPL, ICSR, encrypted/corrupt/
  empty/unsupported files, and synthetic eCTD/non-eCTD folders with isolated
  settings and source snapshots. Tests cover: PDF text/PDF metadata extraction;
  DOCX core metadata and metadata-date fallback; text/CSV/HTML formats and
  filename/`file_modified` fallbacks without invented metadata; EML/MSG
  metadata, application headers, dates, and attachment children; SPL and ICSR
  special XML extraction; missing, empty, corrupt, encrypted, invalid-UTF-8,
  unsupported, and unusual-filename files; per-file failure isolation and
  repeated scans; cache reuse, invalidation, invalid entries, and missing
  files; single-document and mixed/nested folder chronology, ordering, folder
  structure, product/application separation, sequence association, eSTAR folder
  events, tooltip/report error reporting, navigation targets, duplicate
  prevention, and unchanged source bytes.
- Test results: `test_correspondence_scanning.py` 10 passed (exit 0);
  `test_email_records.py` 5 passed; `test_content_sources.py` 10 passed;
  `test_document_lifecycle.py` 7 passed; `test_icsr_viewer.py` 11 passed;
  `test_indexed_estar_chronology.py` 10 passed;
  `test_indexed_pdf_inspection.py` 12 passed; `test_product_identity.py` 9
  passed; `test_product_order.py` 6 passed; `test_user_entity_data.py` 11
  passed; `test_application_summary.py` 15 passed; `test_ectd_v4.py` 12 passed;
  `test_pdf_restoration.py` 11 passed; targeted
  `test_document_viewer_dock.py::test_sequence_date_format_and_invalid_values`
  1 passed; `test_lifecycle_dates_overrides_sorting_and_summary` has the same
  pre-existing stale ordering expectation recorded in the R0 baseline (not
  caused by R4). `py_compile` passed for the changed/relevant modules and new
  test file.
- Remaining limitations: `_read_source_event` accepts `metadata_only` but still
  performs bounded full extraction; this is a performance characteristic, not
  a metadata defect. Unreadable files in a non-eCTD content folder carry their
  error on the event/tooltip/details/report warnings but are not appended to
  `state.content_scan_errors` by `_add_content_folder_steps`; linked individual
  files do append it to `content_scan_errors`. Malformed generic XML is treated
  as bounded text because only SPL/ICSR XML are parsed; HTML/CSV are likewise
  text, matching existing conventions. Event records do not store full body
  text; extracted text is used for metadata/classification and supplied through
  existing viewer/container paths. Native Windows interactive dialogs were not
  manually observed; tests ran offscreen. Core cross-phase interactive smoke
  testing remains under R5.

### R5 - Core functional regression testing

Test the restored core workflows:

- Application startup
- Product creation
- Existing product loading
- eCTD loading
- eCTD navigation
- Indexed PDF inspection
- Indexed eSTAR chronology
- Non-eCTD folder scanning
- Correspondence navigation
- DMS source navigation
- Document viewing
- Search functionality

Include representative records and edge cases. Run focused automated tests and
appropriate interactive Windows testing. Document remaining limitations. Do not
repair unrelated optional features during R5.

- Status: `VALIDATED` (completed 2026-12-26). Evidence:
  [RECOVERY_R5_REGRESSION_REPORT.md](RECOVERY_R5_REGRESSION_REPORT.md).
- One targeted repair was made in `dev/desktop_app.py`:
  `EctdWindow._launch_search_task` raised `RuntimeError("PDF indexing is
  unavailable.")` for `mode == "index"`. As a result, opening or activating
  supported documents (through `_schedule_document_index`) could raise when
  `_schedule_document_index` was not patched, and document text indexing never
  ran. The stub was removed and the existing `SearchTask` index path now runs
  with a valid search generation, using the existing PDFium and bounded text
  extraction code. No new dependency was added and no other index/search
  behavior was redesigned.
- Added `dev/test_core_workflows_r5.py` (8 focused tests) covering isolated
  and existing settings startup, shutdown, malformed-settings recovery,
  product creation/reopen, multi-sequence eCTD with indexed eSTAR chronology
  and unchanged sources, PDF/DOCX/TXT/XML/HTML viewing plus multi-page
  navigation and corrupt/encrypted/missing files, document indexing and
  Current Document search, PDF content vs metadata search, non-eCTD unreadable
  file reporting, and corrupt identity registry recovery with the modal
  warning suppressed.
- Test results: `test_core_workflows_r5.py` 8 passed; `test_leafy.py` 14
  passed (R0 failure fixed); full bounded suite: 52 completed files, 650 tests
  run, 625 passed, 13 failures, 10 errors, 2 skipped; `test_identity_registry.py`
  timed out at 240 s after 3 passed (blocking modal warning, classified as
  test setup plus intentional application behavior; recovery verified in the
  new R5 test). Focused R1-R5 and mock DMS suites passed after the repair.
- Investigated R4 observation: content-folder extraction errors remain visible
  in the tooltip, Record Details and exported report warnings, and valid files
  still load. No user-visible reporting defect was demonstrated; no change was
  made.
- Remaining limitations: native Windows interactive validation was not
  performed (offscreen Qt only); manual checklist included in the report.
  Packaged-runtime behavior was not tested. Pre-existing test drift and the
  missing `release_smoke.run_smoke` release gate remain unchanged. R6 awaits
  explicit authorization.

### R6 - Optional PDF feature recovery

Assess and address each feature individually:

| ID | Feature | Target |
| --- | --- | --- |
| R6.1 | PDF comparison | `pdf_comparison.extract_pdf` |
| R6.2 | PDF report export | `report_export._write_pdf` |
| R6.3 | Product Relevance Review | `product_relevance.scan_record` |
| R6.4 | Published Output Check | `published_output_check.inspect_signature_and_forms` |
| R6.5 | PDF linked-record navigation | `DocumentViewerPane._remote_destination_page` |
| R6.6 | Combined PDF generation | `combined_pdf.create_combined_pdf` |

For each feature:

1. Investigate the missing implementation.
2. Determine the intended behavior.
3. Review existing callers and UI actions.
4. Restore functionality using supported libraries, where feasible.
5. Validate against representative inputs.
6. Document any unsupported capabilities.

If a feature cannot reasonably be restored, recommend temporarily disabling
its UI entry point instead of leaving an action that always fails. Do not
permanently delete a feature without approval. Do not assume a disabled feature
is obsolete.

#### R6.1 - PDF comparison

- Status: `VALIDATED` (completed 2026-12-26). Evidence: this section and
  `dev/test_pdf_comparison.py` (17 focused tests).
- Implementation assessment: `pdf_comparison.extract_pdf` exists and was
  introduced by commit `3c2e520`. It uses `pypdfium2` under `_PDFIUM_LOCK` and
  existing `checked_file`/`input_limits` guards. No PyMuPDF import or assumption
  remains in `pdf_comparison.py`, `pdf_comparison_ui.py`,
  `document_comparison.py`, or the `desktop_app.py` comparison callers/worker.
  The comparison itself (`compare_pdfs`, `compare_sections`, formatting and
  export) existed before PyMuPDF removal and was preserved unchanged.
- Supported behavior: text-only comparison of extracted paragraphs with page
  numbers, old/new page counts, added/modified/removed/unchanged section
  counts, blank-page warnings, a no-extractable-text error, and bounds on PDF
  pages (10,000), sections (10,000), file size (existing checked-file limit),
  and extracted bytes (4 MiB). Formatting, images, metadata, and scanned text
  are not compared or OCR'd.
- Callers and UI: `PdfComparisonPane` runs the real
  `desktop_app.py --pdf-comparison-worker` subprocess and reads `{report}` or
  `{error}` JSON. The navigator context menu offers `Compare PDF Versions...`
  for one selected PDF and `Compare PDFs` for two selected PDFs;
  `_choose_pdf_order` asks which selected file is older. The pane displays the
  report read-only, supports find next/previous, TXT/HTML export with HTML
  escaping and protected-root checks, a 120-second timeout, and cancellation
  when the tab/document is closed. Worker execution has no progress percentage
  or progress protocol; the UI shows a fixed "Comparing PDF text..." status.
- Confirmed defects: none in production code. The existing implementation met
  all focused validation requirements; no production file was modified for
  R6.1. One test-harness issue found during validation (test-created top-level
  panes were not disposed, causing interpreter shutdown exit code 127) was
  corrected in the new test cleanup only.
- Files modified for R6.1: `dev/test_pdf_comparison.py` (new) and this recovery
  plan. No application source, worker, dependency, packaging, version, R6.2-
  R6.6, or R1-R5 production code was changed.
- Tests added: `dev/test_pdf_comparison.py` (17 tests) uses synthetic PDFs,
  temporary directories, isolated `QSettings`, and offscreen Qt. Extraction
  tests cover page order/boundaries/lines, blank and image-only pages, missing/
  corrupt/encrypted PDFs, unusual Unicode characters, and page/section/byte
  limits. Comparison tests cover identical content, differing metadata, changed,
  added and removed text with page locations, reordered pages, no-text errors,
  blank-page warnings, error handling, and unchanged source bytes. Worker
  tests run the real subprocess, check request/response serialization, structured
  errors and unchanged sources, and validate TXT/HTML export escaping and
  protected roots. Offscreen UI tests cover the pane's worker result display,
  search, export, cancel and error display (disabled exports), window order
  selection/validation, and navigator context-menu actions for one and two
  selected PDFs with real comparison navigation.
- Test results (Python 3.15.2 venv, pypdfium2 5.16.0, pypdf 7.3.1, PySide6
  6.12.0, `QT_QPA_PLATFORM=offscreen`): `test_pdf_comparison.py` 17 passed,
  exit 0 (also passed individually). Focused regressions: `test_pdf_restoration.py`
  11 passed, `test_indexed_pdf_inspection.py` 12 passed,
  `test_indexed_estar_chronology.py` 10 passed,
  `test_correspondence_scanning.py` 10 passed, `test_content_sources.py` 10
  passed, `test_leafy.py` 14 passed, `test_study_tagging.py` 19 passed,
  `test_core_workflows_r5.py` 8 passed, `test_product_identity.py` 9 passed,
  `test_document_lifecycle.py` 7 passed, `test_application_summary.py` 15
  passed, `test_ectd_v4.py` 12 passed. `test_document_viewer_dock.py` ran 46
  tests with 43 passed and the same 3 pre-existing failures recorded in R5
  (lifecycle date ordering, viewer toolbar action count, reports tools/view
  actions); no new regression was introduced and that test file was not changed.
  Totals for the focused run: 200 tests ran, 197 passed, 3 pre-existing failures.
- Remaining limitations: comparison is text-only and does not detect visual,
  formatting, image, metadata-only, or scanned-page differences; OCR is not
  used. Reordered pages are detected as add/remove changes, but because matching
  is text-sequence based one moved section can be counted as unchanged while
  the other is reported as added and removed; unchanged sections do not show
  page-move locations. Encrypted PDFs fail with an explicit PDFium password
  error (no password prompt); corrupt/missing files return explicit errors.
  Worker progress is indeterminate (no percentage) and cancellation kills the
  worker process. Native Windows interactive dialogs and packaged-runtime
  behavior were not tested; all UI validation was offscreen. R6.1 is validated
  independently; R6.2-R6.6 remain not started.

#### R6.2 - PDF report export

- Status: `VALIDATED` (completed 2026-12-26). Evidence: this section and
  `dev/test_report_export.py` (18 focused tests).
- Implementation assessment: `report_export._write_pdf` exists and was
  introduced by commit `3c2e520`. It uses `pypdfium2` under `_PDFIUM_LOCK` and
  is called only through `export_report` (from `report_ui._ExportTask`, the
  Study Inventory dialog, and direct callers/tests). Supported export formats
  are CSV, XLSX, and PDF. PDF export is used by the Regulatory Submissions
  Report, Record Date Report, and Study Inventory Report builders. The User
  Data Report supports only CSV/XLSX and does not use `_write_pdf`. No PyMuPDF
  import or assumption remains in the report export path.
- Existing behavior and formatting: the report PDF is a simple portrait
  A4-sized (595 x 842 point) text document with 36-point margins, Helvetica
  8-point text, 10.5-point line spacing, title, applications, report date,
  notice, warnings, pipe-delimited column headings, and one pipe-delimited
  line per report row (row Newlines normalized to spaces). Tables have no
  drawn grid, repeating headers, page headers/footers, or page numbers.
- Confirmed defects and repairs:
  - R6.2-D1 - Unicode text was corrupted: characters outside the Helvetica
    WinAnsi range (for example Greek, Cyrillic, CJK, and some symbols) were
    written as `ÿ` or disappeared. Root cause: `FPDFPageObj_NewTextObj` with
    built-in `Helvetica` encodes only WinAnsi even when text is passed as
    UTF-16LE. Repair: text that fits Windows-1252 keeps the existing standard
    Helvetica path and appearance. Text that does not fit uses a system
    Unicode TrueType font loaded with `FPDFText_LoadFont` (CID mode) and
    `FPDFPageObj_CreateTextObj`; the selection prefers SimSun for CJK text,
    Lucida Sans Unicode (`l_10646.ttf`) for other non-WinAnsi text, and
    Arial/Segoe UI/DejaVu/Segoe UI Symbol fallbacks. No dependency or bundled
    font was added; Unicode reports are larger because the system font is
    embedded (about 186 KB for the non-CJK font and about 10 MB for the CJK
    font on this Windows host).
  - R6.2-D2 - Long lines extended beyond the page: wrapping used a fixed
    128-character count, not glyph width. Measured output reached x=913.98 on
    a 595-point-wide page. Root cause: `textwrap.wrap(width=128)` ignored
    Helvetica glyph widths. Repair: wrap with measured glyph widths from
    `FPDFFont_GetGlyphWidth` at the existing font size, bounded by the 523-point
    content width; break at word spaces and split tokens that are longer than a
    line. Embedded newlines/tabs/control characters in report fields are
    normalized to spaces instead of becoming stray PDF text characters.
  - R6.2-D3 - Regulatory report display raised `IndexError` when the report
    had both User Notes and Application Number columns (7 columns), because
    `report_ui.RegulatorySubmissionsReportDialog._completed` assumed a 6-item
    column-width tuple. Root cause: fixed tuple indexed by column number.
    Repair: add the 7th width limit and a fallback width for any extra columns;
    report content and export formats are unchanged.
- Files modified for R6.2: `dev/report_export.py` (Unicode font loading and
  width-based wrapping in `_write_pdf`), `dev/report_ui.py` (7-column width
  guard), new `dev/test_report_export.py`, and this recovery plan. No
  dependency, packaging, version, R6.1 comparison, R6.3-R6.6, or R1-R5
  production behavior was changed.
- Tests added: `dev/test_report_export.py` (18 tests) uses synthetic report
  data, temporary directories, isolated paths, and offscreen Qt. Generation
  tests cover simple, multi-page (300 rows), empty, long-paragraph, long-table,
  special-character/control-character, and Unicode reports; page order and
  boundaries; start x/y within margins; text completeness; missing values not
  invented; and width-based wrapping. Report type tests cover actual
  `build_regulatory_submissions_report`, `build_record_date_report`, and
  `build_study_inventory_report` paths, compare PDF content with CSV cells,
  check chronology order/dates, warnings, record and sequence associations,
  missing references, and unchanged synthetic source files. Error tests cover
  atomic replacement of existing files, missing destination directories, a
  directory as destination, read-only destination on Windows, write/replace
  failures preserving existing files and cleaning temporary files, invalid
  formats/columns/Date-column/row data, and protected roots. UI tests cover
  Regulatory and Study Inventory dialogs: export actions, no-suffix extension
  handling, wrong suffix warning, success feedback, missing-directory and
  protected-root error feedback, disabled/re-enabled buttons, source
  preservation, and close/reject blocking while an export is in progress.
- Test results (Python 3.15.2 venv, pypdfium2 5.16.0, pypdf 7.3.1, openpyxl
  3.1.5, PySide6 6.12.0, `QT_QPA_PLATFORM=offscreen`):
  `test_report_export.py` 18 passed, exit 0; `test_reports.py` 16 passed,
  exit 0 (direct run); `test_study_tagging.py` 19 passed;
  `test_application_summary.py` 15 passed; `test_document_lifecycle.py` 7
  passed; `test_pdf_restoration.py` 11 passed; `test_pdf_comparison.py` 17
  passed (R6.1 remains functional); `test_docx_renderer.py` 12 passed;
  `test_core_workflows_r5.py` 8 passed; `test_correspondence_scanning.py` 10
  passed; `test_ectd_v4.py` 12 passed; `test_security_boundaries.py` 31 ran,
  30 passed, 1 pre-existing error (`test_excluded_dsur_is_never_opened`, the
  obsolete `application_summary.open_pdf` patch recorded in R0/R5; test file
  unchanged). Focused total: 176 ran, 175 passed, 1 pre-existing error. Visual
  check: a generated sample PDF was opened with Qt PDF, pages 1 and 2 were
  rendered to PNG and inspected directly; text was readable, Unicode rendered,
  long lines wrapped inside the right margin, and page 2 continued rows without
  a blank or truncated page. `py_compile` passed for `report_export.py`,
  `report_ui.py`, and `test_report_export.py`.
- Remaining limitations: PDF report output is a simple text/pipe layout and
  does not add table grids, repeated table headers, page headers/footers, or
  page numbers (existing formatting conventions preserved). Export has no
  cancel operation; the dialog blocks close/reject and shows an in-progress
  message until the worker finishes. No action opens an exported report. PDF
  document metadata is not written. Unicode relies on available system fonts;
  characters without a glyph in the selected font (for example some color
  emoji or unsupported scripts) may not render, and CJK/non-WinAnsi exports are
  larger due to embedded fonts. Native Windows interactive dialogs and
  packaged-runtime   behavior were not tested; UI validation was offscreen.
  R6.3-R6.6 remain not started.

#### R6.3 - Product Relevance Review

- Status: `VALIDATED` (completed 2026-12-26). Evidence: this section,
  `dev/test_product_relevance_r63.py` (11 focused tests), and the existing
  `dev/test_product_relevance.py` (8 tests).
- Implementation assessment: `product_relevance.scan_record` exists and was
  introduced by commit `3c2e520`. It checks explicit line-labeled product
  names and application numbers using existing conservative rules:
  `Product Name:`, `Application Number:`/`Application No.`/`Application #`
  with optional `FDA` prefix; placeholders (`N/A`, `NA`, `None`,
  `Not available`, `Not provided`, `Unknown`, `Unknown Product`) are ignored;
  names compare case-insensitively with punctuation ignored; application
  numbers compare after optional type prefix and digit normalization; a
  labeled field that contains a recognized name/alias is not a conflict.
  PDFs use `pypdfium2` with existing checked-file and page-count limits; no
  PyMuPDF import or assumption remains. Non-PDF formats use
  `extract_non_pdf_text` (text suffixes plus DOCX, EML, and MSG). Findings are
  explicit conflicts with kind, value, location, excerpt, and deterministic ID;
  records with no explicit comparable fields get a warning instead of a
  conflict. A missing mention is never treated as proof of irrelevance.
- Callers and user review: `relevance_worker` runs through the real
  `desktop_app.py --product-relevance-worker` entry point. The Product
  Relevance View action builds candidate records from visible indexed and
  non-eCTD/correspondence sources, excludes hidden and disabled records, and
  opens `ProductRelevanceDialog`. The dialog shows a review-only notice,
  product names and application numbers, saved aliases, scan progress, possible
  conflict rows (record title, conflict kind, excerpt, source path/location,
  status), warnings for unassessable records, dismiss/restore controls, and
  source-record opening. Findings are suggestions, not regulatory conclusions.
  Scan findings are held in memory for the window and cleared on identity or
  refresh changes; aliases and dismissed finding IDs are persisted through
  `RelevanceSettings` (QSettings and product entity data).
- Confirmed defect and repair:
  - R6.3-D1 - Invalid worker requests were accepted or processed incorrectly.
    Reproduction: a request with `records` as a string iterated each character
    and returned per-record warnings plus `complete` with exit code 0; a
    request with `names` as a string treated each character as a product name
    and could silently miss conflicts. Root cause: `relevance_worker` did not
    validate the request shape before processing. Repair: validate that the
    request is an object, `records` is a list of objects with a string `path`,
    and `names`/`numbers` are lists of strings. Invalid requests return a
    structured error and exit code 1 before any record result is emitted.
    Worker architecture, relevance rules, and successful request behavior are
    unchanged.
- Files modified for R6.3: `dev/product_relevance.py` (worker request
  validation), new `dev/test_product_relevance_r63.py`, and this recovery
  plan. No dependency, packaging, version, R1-R5, R6.1 comparison, R6.2 report
  export, R6.4-R6.6, or Combined PDF behavior was changed.
- Tests added: `dev/test_product_relevance_r63.py` (11 tests) uses synthetic
  documents, temporary directories, isolated QSettings, and offscreen Qt.
  Scanning tests cover relevant, unrelated, ambiguous, and incomplete records;
  multiple product names and aliases; matching/conflicting application numbers;
  PDF page locations; blank/image-only, encrypted, corrupt, missing, directory,
  unsupported, and page-limit cases; TXT, XML, Markdown, DOCX, and EML formats;
  corrupt DOCX and invalid UTF-8 text; unchanged source bytes; and deterministic
  finding IDs. Worker tests run the real subprocess entry point and verify JSON
  progress/record/complete messages, per-record warnings that do not stop later
  records, exit code 0 with no traceback, and exit code 1 structured errors for
  malformed JSON and invalid shapes (including no partial record output). UI
  tests cover progress, finding columns and source traceability, warnings,
  review-only status, dismiss/restore persistence, alias persistence, repeated
  review consistency, worker start failure and invalid response feedback,
  cancellation without publishing results, action availability, product names
  and application numbers, hidden-record exclusion, source opening, metadata
  preservation, and the no-application message.
- Test results (Python 3.15.2 venv, pypdfium2 5.16.0, pypdf 7.3.1, PySide6
  6.12.0, `QT_QPA_PLATFORM=offscreen`): `test_product_relevance_r63.py` 11
  passed, exit 0; `test_product_relevance.py` 8 passed; `test_product_identity.py`
  9 passed; `test_user_entity_data.py` 11 passed;
  `test_correspondence_scanning.py` 10 passed; `test_pdf_restoration.py` 11
  passed; `test_document_lifecycle.py` 7 passed;
  `test_indexed_pdf_inspection.py` 12 passed; `test_application_summary.py` 15
  passed; `test_core_workflows_r5.py` 8 passed; `test_pdf_comparison.py` 17
  passed; `test_report_export.py` 18 passed; `test_security_boundaries.py` 31
  ran, 30 passed, 1 pre-existing error (`test_excluded_dsur_is_never_opened`, the
  obsolete `application_summary.open_pdf` patch recorded in R0/R5; test file
  unchanged). Focused total: 168 ran, 167 passed, 1 pre-existing error.
  `py_compile` passed for `product_relevance.py` and the new test file. No
  source PDF or synthetic record bytes changed.
- Remaining limitations: relevance checks are line-oriented explicit-field
  checks, not general semantic or AI assessment. Inline HTML/JSON/CSV/XML
  markup is not parsed into labeled lines, so ordinary markup may produce a
  cannot-assess warning rather than a finding. Values are bounded to 160
  characters per field and matched against the expected names/aliases and
  application numbers; placeholders are exact apart from case/whitespace.
  The system reports only possible conflicts and cannot-assess/error warnings;
  it does not represent an "uncertain relevance" class or prove relevance or
  irrelevance, and a clear result does not establish relevance. PDFs are
  text-only (no OCR or scanned-image analysis), findings are discarded if a
  later PDF page fails, and only aliases/dismissed IDs persist across restarts;
  scan flags are cleared on refresh, source removal, or identity change.
  `_product_relevance_flags` is in-memory per window. The UI has no per-record
  cancel action; closing cancels/kills the worker and discards partial results,
  with a 120-second scan timeout. Native Windows interactive dialogs and
  packaged-runtime behavior were not tested; UI validation was offscreen.
  R6.4-R6.6 remain not started.

#### R6.4 - Published Output Check

- Status: `VALIDATED` (completed 2026-12-26). Evidence: this section,
  `dev/test_published_output_r64.py` (18 focused tests), and the focused R1-R6.3
  regression suites (169 tests passed total).
- Implementation assessment: `published_output_check.inspect_signature_and_forms`
  exists and was introduced by commit `3c2e520`. The feature is a read-only
  review of one published US FDA eCTD 3.2 or 3.2.2-compatible sequence, not
  formal technical validation or a regulatory compliance authority. No
  PyMuPDF import or assumption remains in `published_output_check.py` or
  `published_output_ui.py`.
- Structure and rules: `check_sequence` requires a four-digit sequence folder
  with `index.xml`; it parses the bounded XML, accepts only an `ectd` root with
  `dtd-version` 3.2 or 3.2.2 (3.2 is reported as compatible with 3.2.2, with no
  independent patch verification), and links `us-regional.xml` within the same
  sequence. Non-US regional links, cross-sequence paths, absolute paths, URLs,
  and unsafe references are rejected or reported; other sequences and
  unreferenced files are never searched. Indexed references are resolved
  case-insensitively into a deduplicated inventory, duplicate references merge
  their titles/evidence, `operation="delete"` leaves are skipped, and missing
  referenced files produce a `Warning` while unsafe references produce
  `Review Required`; both make the report incomplete. US regional metadata is
  extracted with XML file/element/attribute provenance. Missing metadata is
  shown as unavailable, not assumed required; sequence mismatch is a `Warning`,
  conflicting application numbers or dates and uninterpretable dates are
  `Review Required`, and application type suggests FDA Form 1571/356h/3938 only
  as a review aid. Cover letters and FDA forms are detected from titles,
  hierarchy, filename, PDF title/page text, and existing XFA datasets; PDF
  candidates receive signature assessment. No DTD/schema validation, controlled
  terminology, or official validation claim is made.
- PDF inspection capabilities: `inspect_signature_and_forms` checks file and
  page limits, readability, encryption status, PDF document title, page text
  via `pypdfium2`, AcroForm fields via `pypdf`, and existing XFA packet data
  without modifying the PDF. It recognizes FDA form identifiers 1571, 356h, and
  3938 in title/text/XFA; reports populated signature-labelled form or XFA
  fields and signature fields with values as `Apparently Signed`, empty digital
  signature fields as `Unsigned`, and readable/encrypted/corrupt/missing cases
  as `Unable to Determine` with evidence. It does not inspect PDF annotations,
  embedded attachments, images/OCR, cryptographic/certificate trust, wet-ink
  signatures, or non-PDF formats; annotation and attachment content are not
  treated as signature or form evidence. Inspection failures are findings of
  `Unable to Determine`, never `Pass`.
- Callers, worker, and UI: the real `--published-output-worker` subprocess reads
  a JSON folder request and emits line-delimited JSON progress messages
  (document inspection only), one report message, or one structured error with
  exit code 1. The worker has no cancellation protocol; UI cancellation kills
  the worker and discards partial results. `PublishedOutputDialog` provides the
  review-only notice, folder, status, progress bar, seven-section results tree
  (`Item`, `Result / Value`, `Explanation`, `Source / XML Location`), warnings,
  and source opening. Non-pass findings are displayed in their section and
  repeated in section G; section F shows a `No candidate document assessed`
  row when no candidate exists. Source opening is restricted to existing files
  inside the selected sequence and uses a read-only preview dialog. The Tools
  menu action, sequence context entry point, and 3.2.2 sequence guard were
  validated. Report generation is the in-memory `CheckReport`; no export/save
  action exists.
- Confirmed defect and repair:
  - R6.4-D1 - PDF signature/form field values were handled incorrectly across
    `/Kids` and null values. Reproduction: a PDF signature field whose `/V`
    signature dictionary is on the parent field with a child widget annotation
    was reported as `Unsigned` with `Empty digital-signature field ...` because
    `_pdf_fields` recursed into `/Kids` without passing the parent value and
    appended only the terminal child with an empty value. A signature field with
    `/V null` was reported as `Apparently Signed` because `str(NullObject())`
    was treated as signature data. Root cause: `_pdf_fields` did not inherit
    parent field values through child widgets and did not normalize null values.
    Repair: pass the parent `/V` to child widgets and treat `NullObject` as an
    absent value. Result structures, severity rules, interfaces, and valid PDF
    behavior are unchanged.
- Files modified for R6.4: `dev/published_output_check.py` (PDF field value
  inheritance and null normalization), new `dev/test_published_output_r64.py`,
  and this recovery plan. No dependency, packaging, version, R1-R5, R6.1, R6.2,
  R6.3, R6.5-R6.6, or Combined PDF behavior was changed. No PyMuPDF was
  reintroduced.
- Tests added: `dev/test_published_output_r64.py` (18 tests) uses synthetic
  eCTD sequences, synthetic PDFs, temporary directories, isolated QSettings,
  real worker subprocesses, and offscreen Qt. Rule tests cover valid sequences
  and report round-trip, metadata mismatch/conflicts/invalid dates/missing
  fields, missing/malformed/unsupported/empty sequences, 3.2 and 3.2.2 versions,
  non-US and missing/unlinked regional XML, missing/unsafe/encoded/duplicate/
  delete/unreferenced references, multiple sequences, source paths/locations,
  byte-level source integrity, cancellation, and corrupt/encrypted/missing PDF
  candidates. PDF tests cover readable plain/multi-page/typed/placeholder/blank
  PDFs, AcroForm text and signature fields, `/Kids` fields, null values, XFA
  form/signature evidence, form identifiers, annotations and attachments not
  used as evidence, corrupt/missing/encrypted inputs, page limit, cancellation,
  and unchanged source bytes. Worker tests cover valid progress/report
  serialization, Unicode paths, partial document failures, invalid JSON/shapes
  and exit codes, and unchanged sources. UI tests cover action availability,
  sequence guard, progress, sections/severity/traceability, duplicated review
  items, missing metadata/unassessed candidates, source opening boundaries,
  worker errors/invalid responses/start failure/cancellation, and read-only
  preview navigation.
- Test results (Python 3.15.2 venv, `pypdfium2` 5.16.0, `pypdf` 7.3.1,
  PySide6 6.12.0, `QT_QPA_PLATFORM=offscreen`): `test_published_output_r64.py`
  18 passed; `test_document_lifecycle.py` 7 passed; `test_leafy.py` 14 passed;
  `test_correspondence_scanning.py` 10 passed; `test_pdf_restoration.py` 11
  passed; `test_indexed_pdf_inspection.py` 12 passed;
  `test_application_summary.py` 15 passed; `test_product_identity.py` 9 passed;
  `test_user_entity_data.py` 11 passed; `test_core_workflows_r5.py` 8 passed;
  `test_pdf_comparison.py` 17 passed; `test_report_export.py` 18 passed;
  `test_product_relevance.py` 8 passed; `test_product_relevance_r63.py` 11
  passed. Focused total: 169 ran, 169 passed, exit 0. `py_compile` passed for
  `published_output_check.py` and the new test file. Source files remained
  unchanged in byte-level and mtime snapshots. Native Windows interactive
  dialogs and packaged-runtime behavior were not tested; UI validation was
  offscreen.
- Remaining limitations: only one US FDA eCTD 3.2/3.2.2-compatible sequence is
  reviewed; eCTD 4.0, application-root folders, other regions, DTD/schema
  validation, controlled terms, submission applicability, and regulatory
  compliance are not validated. Only indexed within-sequence references are
  inventoried; duplicates are merged without a separate duplicate finding;
  unreferenced files and other sequences are not reported. PDF inspection is
  text/metadata/AcroForm/XFA based, with no OCR, annotation inspection, embedded
  attachment inspection, cryptographic signature validation, or image/wet-ink
  signature detection. The UI has no report export action and findings are
  session-only; progress is reported only during document inspection; findings
  are distinguished by result text and sections rather than color severity;
  closing/cancelling kills the worker and discards partial results, with a
  120-second timeout. Worker requests are bounded to 16 KiB and invalid shapes
  return structured error text without friendly field validation; no worker
  cancellation protocol exists. R6.5-R6.6 remain not started; R6 is not marked
  complete.

#### R6.5 - PDF Linked-Record Navigation

- Status: `VALIDATED` (completed 2026-12-26). Evidence: this section,
  `dev/test_pdf_linked_navigation_r65.py` (10 focused tests: 9 passed, 1
  environment-skipped), and the focused R1-R6.4 regression suites (256 tests:
  252 passed, 3 pre-existing viewer-dock failures, 1 pre-existing security-test
  error).
- Implementation assessment: `DocumentViewerPane._remote_destination_page`
  exists in `dev/desktop_app.py` (introduced by commit `3c2e520`) and is called
  only by `_open_remote_link`. No PyMuPDF import or assumption remains in the
  PDF link, navigation, or target-path code. Internal links and named internal
  destinations are handled by Qt PDF/PDFium (`QPdfLinkModel` and `QPdfView`);
  `_finish_link_at_click` and the delayed fallback use Qt's resolved
  `link.page()`. GoToR links are resolved by `_open_remote_link` through
  `_resolve_remote_target_path` and `_remote_destination_page`, then emitted as
  `remote_document_requested(target, zero_based_page, source)`. Window
  handling opens a new tab or activates and navigates an existing target pane
  through `_open_remote_document`, `_add_document_tab`, and
  `navigate_to_destination`; per-pane `pageNavigator()` history and existing
  tab/source identity are preserved. No viewer redesign, new dependency, or
  external-link permission was added.
- Confirmed defects and repairs:
  - R6.5-D1 - A GoToR annotation with no `/D` or `/Dest` returned page 0
    instead of failing. Repair: reject a missing destination with a
    `ValueError`, which `_open_remote_link` reports as an invalid destination.
  - R6.5-D2 - A fractional destination such as `[1.5 /Fit]` was truncated to
    page index 1, silently selecting the wrong page. Repair: require a
    non-boolean integer page index; reject floats and strings. Zero-based
    numeric page arrays remain supported.
  - R6.5-D3 - Corrupt or password-encrypted target PDFs raised an uncaught
    `PdfDocumentProcessingError`/`RuntimeError` from target structure
    inspection, and source parse errors such as `PyPdfError` were not converted
    to link-validation errors. Repair: wrap target inspection and source
    parsing errors as `ValueError` so `_open_remote_link` reports a clear
    message and leaves the viewer usable. Empty-password encrypted targets that
    are readable still resolve and open; password-required encrypted targets
    are rejected gracefully.
  - R6.5-D4 - When several GoToR links on the page targeted the same filename
    and the click position matched none, the resolver fell back to the first
    candidate and could return the wrong destination page. Repair: use the
    unique link whose rectangle contains the click; keep the existing
    single-candidate fallback; reject ambiguous multiple-candidate or
    overlapping matches.
  - R6.5-D5 - A failed remote-link validation or target load replaced a ready
    source PDF view with the message page, leaving the original document
    inaccessible until the tab was reopened. Repair: add `_show_pdf_link_error`
    and use it in the five `_open_remote_link` error paths. When a source PDF is
    ready, the error is shown as a `QMessageBox.warning` titled `Unable to
    Follow PDF Link` and the source PDF view, page, and document path remain
    active; non-PDF or not-ready panes keep the existing message-page fallback.
    Navigation interfaces, history, and error message wording are preserved.
- Supported link types (validated with synthetic PDFs and offscreen Qt
  clicks):
  - Internal same-document page links using `/Dest` arrays with page
    references, including first page, last page, same-page, and multi-page
    zero-based targets.
  - Internal `/A /GoTo` actions and internal named destinations in
    `/Names /Dests` (resolved by Qt PDFium). Qt link rectangles, click
    handling, and the delayed internal fallback navigate correctly; per-pane
    back/forward history works.
  - Remote local PDF GoToR links with relative paths, relative subdirectories,
    spaces in names, `file:` local URIs, absolute local paths inside the
    allowed repository root, and file specification dictionaries (`/F` with
    `/UF`). Target paths resolve to local paths and target filenames are
    matched against the GoToR file specification.
  - Remote numeric destination arrays with zero-based integer page indices,
    including page 0, last page, and in-range intermediate pages; destination
    pages are validated against the target PDF page count. Readable
    empty-password encrypted target PDFs open at the selected destination page.
  - PDFs without links and malformed link annotations do not crash the viewer
    or change the current page.
- Unsupported or rejected link types/actions:
  - Remote named destinations and non-array destination objects; missing
    destinations; empty arrays; negative, boolean, string, fractional, or
    out-of-range page indices; malformed or ambiguous link annotations.
  - GoToR targets outside the loaded repository boundary (except the existing
    source-parent fallback when no repository root contains the source),
    targets that are missing or not `.pdf`, network/UNC or non-local URL
    schemes, and targets reached through filesystem reparse points that resolve
    outside the boundary.
  - Corrupt or password-required encrypted target PDFs (reported clearly; no
    password prompt was added).
  - URI actions (for example `https://`) and Launch actions (for example an
    executable): URV reports that the remote action is not supported and does
    not call `QDesktopServices.openUrl` or launch the target. Remote PDF named
    destinations remain unsupported and were not newly implemented.
  - Conflicting action-level `/F` and `/UF` filenames are resolved according to
    Qt file-specification behavior; no new override policy was introduced.
- Files modified for R6.5: `dev/desktop_app.py` (`_remote_destination_page`,
  new `_show_pdf_link_error`, and `_open_remote_link` error paths), new
  `dev/test_pdf_linked_navigation_r65.py`, and this recovery plan. No
  dependency, packaging, version, R1-R5, R6.1-R6.4, R6.6, DMS, Combined PDF, or
  unrelated PDF behavior was changed. No PyMuPDF was reintroduced.
- Tests added: `dev/test_pdf_linked_navigation_r65.py` (10 tests) uses synthetic
  PDFs, temporary directories, isolated QSettings, and offscreen Qt. It covers
  internal `/Dest`, `/GoTo`, named destinations, first/last/same-page links,
  no-link PDFs, fallback navigation, history back/forward, numeric remote
  destinations, zero-based page mapping, missing/empty/malformed/float/
  negative/boolean/string/named/out-of-range destinations, page-count
  boundaries, file specification `/UF`, missing/corrupt/password-encrypted/
  empty-password targets, relative/subdirectory/space/absolute/encoded paths,
  target path resolution and URL-scheme rejection, root-escape and reparse-point
  rejection, URI/Launch non-execution, ambiguous/overlapping same-target links,
  source-preserving errors, empty-password encrypted target opening, target
  shrink/removal and source reload navigation, eCTD and non-eCTD window
  navigation, new-tab/existing-tab behavior, return to source, target reload,
  and byte/mtime source integrity.
- Test results (Python 3.15.2 venv, `pypdfium2` 5.16.0, `pypdf` 7.3.1,
  PySide6 6.12.0, `QT_QPA_PLATFORM=offscreen`):
  `test_pdf_linked_navigation_r65.py` 10 ran: 9 passed, 1 skipped (Windows
  symlink creation requires a privilege; the non-privileged simulated reparse
  point test passed). Regression suites: `test_document_viewer_dock.py` 46 ran
  / 43 passed with 3 pre-existing failures; `test_core_workflows_r5.py` 8
  passed; `test_pdf_restoration.py` 11 passed; `test_indexed_pdf_inspection.py`
  12 passed; `test_document_lifecycle.py` 7 passed; `test_leafy.py` 14 passed;
  `test_correspondence_scanning.py` 10 passed; `test_application_summary.py`
  15 passed; `test_security_boundaries.py` 31 ran / 30 passed with 1
  pre-existing error; `test_indexed_estar_chronology.py` 10 passed;
  `test_pdf_comparison.py` 17 passed; `test_report_export.py` 18 passed;
  `test_product_relevance.py` 8 passed; `test_product_relevance_r63.py` 11
  passed; `test_published_output_r64.py` 18 passed; `test_product_identity.py`
  9 passed; `test_user_entity_data.py` 11 passed. Regression total: 256 ran,
  252 passed, 3 failures and 1 error (all pre-existing and unrelated to R6.5).
  No new regressions. All Qt validation was offscreen; native Windows
  interactive validation was not performed.
- Pre-existing regression classifications: the three
  `test_document_viewer_dock.py` failures are stale UI expectations
  (`test_lifecycle_dates_overrides_sorting_and_summary`,
  `test_reports_tools_and_view_actions_without_main_toolbar`,
  `test_viewer_action_toolbar_and_zoom_shortcuts_work`) from earlier recovery
  UI changes; the `test_security_boundaries.py` error
  (`test_excluded_dsur_is_never_opened`) is a stale mock of removed
  `application_summary.open_pdf`. These were documented previously and were not
  modified for R6.5.
- Security and source-integrity findings: navigation uses the existing
  `repository_roots` boundary (or source parent when no loaded root contains
  the source), `local_path` reparse resolution, and existing file-type checks.
  Relative escapes, absolute paths outside the root, network/UNC/file-server
  URLs, encoded or unusual path components that resolve outside, and simulated
  reparse-point escapes are rejected without navigation; no new permissions were
  added. URI and Launch actions are rejected without external execution, and
  `QDesktopServices.openUrl` is not called. Source PDFs and all target PDFs
  remained unchanged in byte and mtime snapshots in the tests. No linked source
  file is rewritten.
- Remaining limitations and deferred items: Qt validation is offscreen only;
  native Windows interactive link clicking, modal warning presentation, and
  packaged-runtime behavior remain for later interactive validation. Direct
  symlink creation could not be exercised due to the Windows environment
  privilege, though a simulated junction/reparse-point escape was rejected.
  Remote named destinations, URI links, Launch actions, password-protected
  target unlocking, and non-PDF targets are not supported by existing policy.
  Conflicting `/F` and `/UF` names are left to Qt's file-specification handling.
  R6.5 does not change R6.6 (`combined_pdf`) functionality; R6.6 was not
  assessed during R6.5 (see R6.6 below), and R6 is not marked complete.

#### R6.6 - Combined PDF Recovery Assessment

- Status: `DEFERRED` (Option C approved by Michael on 2026-12-26; assessment
  complete 2026-12-26; restoration not implemented). Combined PDF remains
  disabled and unavailable for Beta 0.4. R6.6 is not validated. Evidence and
  full analysis:
  [RECOVERY_R66_COMBINED_PDF_ASSESSMENT.md](RECOVERY_R66_COMBINED_PDF_ASSESSMENT.md).
- Approved disposition: **Option C** — keep Combined PDF disabled for Beta 0.4
  and restore it only after a new authorization. No production code, tests, UI,
  packaging, dependencies, version, or settings were changed. R7 was not
  started automatically.
- Existing implementation assessment: `combined_pdf.create_combined_pdf` is an
  explicit unavailable stub. `combined_pdf_ui.py` is substantially intact:
  worker JSON protocol, progress/cancel handling, protected atomic save,
  in-memory viewer, bookmark viewer, dialog/options, and selection orchestration
  remain. `desktop_app.py` disables the active Combined PDF path with a clear
  unavailable action label/message and worker error exit; `_combined_pdf_selection`
  and `_create_combined_pdf_enabled` are preserved but disconnected. Packaging
  and worker flag references remain. Only the unavailability UI/worker test
  exists; there are no generator, merge, bookmark, sanitization, or mixed-format
  tests. Available Git history contains the full UI but no historical generator
  body (the initial commit already lacks it; commit `3c2e520` added the stub).
- Historical behavior: documentation and preserved interfaces describe PDF page
  copy without rasterization, local page links/internal bookmarks, omission of
  annotations/interactive fields/non-local links, skipping redaction-annotated
  and encrypted/unreadable PDFs, mixed-format URV previews, optional cover and
  clickable contents, tree/search selection order with hidden exclusion and
  deduplication, protected save/in-memory viewer modes, worker progress and
  cancellation, and unchanged sources. Exact page-label, metadata, attachment,
  partial-failure, overwrite, and cover/TOC layout details are not documented or
  available in generator code and are treated as assumptions requiring decision.
- Dependency capability findings (existing dependencies only, no installs):
  pypdf 7.3.1 can merge/copy pages, preserve/remap local links and hierarchical
  outlines, set page labels/metadata, and create annotations/bookmarks, but
  merge probes show forms/widgets, URI/Launch/non-local links, and redaction
  annotations survive by default and must be explicitly sanitized; page labels
  and metadata are not automatically preserved. pypdfium2 5.16.0 can create
  simple text pages and read/render, but `import_pages` dropped bookmarks and
  page labels in probes, so it is not the primary merger. mtdxpdf 0.4.0
  (`dxpdf`, MIT package metadata with unresolved Rust/Skia notice/SBOM work)
  converts DOCX to PDF only and would change historical preview behavior; it is
  not needed for PDF merging. Network-free Qt HTML rendering via
  `QPdfWriter`/`QTextDocument` was not validated for searchable text or
  bookmarks. No general HTML-preview-to-PDF renderer or PDF sanitizer exists.
- Source-integrity requirements: read-only source access through existing path
  security; output only outside protected roots via `atomic_export`; explicit
  overwrite behavior; avoid partial output; deduplicate ordered selections;
  validate/limit inputs and output; skip unreadable/encrypted/redaction PDFs
  with clear warnings; strip annotations/forms/actions/non-local links and
  define an attachment policy; verify the assembled PDF before committing;
  abort staging on cancellation; report all failures and skipped records.
- Restoration options assessed: Option A (complete historical functionality),
  Option B (reduced PDF merge/navigation scope first), and Option C (keep
  disabled for Beta 0.4). Recommendation: **Option C for Beta 0.4** to avoid
  delaying the release for a new security-sensitive PDF assembler/sanitizer and
  mixed-format renderer with no generator tests; if Combined PDF is required in
  Beta 0.4, Option B with an explicit PDF-only scope is the lower-risk fallback;
  defer Option A until the core is validated.
- Decisions deferred until a future restoration is authorized: choose Option B
  or A; define supported input/preview scope, DOCX conversion route,
  page-label/metadata/attachment/redaction policies, partial-failure and
  overwrite rules, licensing/SBOM work, and UI/docs updates. R7/R8 are not
  started or authorized by the Option C approval.
- Files created/modified for R6.6 assessment: new
  `dev/docs/RECOVERY_R66_COMBINED_PDF_ASSESSMENT.md` and this recovery plan.
  No production code, tests, UI, packaging, version, or dependency files were
  changed. Combined PDF remains unavailable and is not marked validated.

### R7 - Documentation, tests, and packaging

Status: `VALIDATED` (2026-12-26). Evidence: [URV_TEST_INVENTORY.md](URV_TEST_INVENTORY.md) and [RECOVERY_R7_READINESS_REPORT.md](RECOVERY_R7_READINESS_REPORT.md).

After functional recovery:

1. Update `KNOWN_LIMITATIONS.md`.
2. Update `CURRENT_STATE.md`.
3. Review `RELEASE_BUILD.md`.
4. Review packaging module lists (`urv.spec`, `packaging/build_release.py`,
   `urv_macos.spec`, requirements locks).
5. Identify obsolete tests.
6. Identify missing test fixtures.
7. Resolve stale documentation references.
8. Verify Windows packaging requirements.
9. Review worker entry-point consistency.
10. Add a fast static check for undefined names and import failures.

Preserve historical release documentation. Do not perform broad architectural
refactoring. Treat large-scale `desktop_app.py` decomposition as a separate
future maintenance project.

### R8 - Beta 0.4 release preparation

R8.1, R8.2, R8.2.1, R8.2.2, and R8.2.3 are complete and VALIDATED for release
preparation; R8 as a whole remains **IN PROGRESS** (not complete). R8.3 packaged
build/runtime validation has not started and requires explicit authorization; no
executable was built. Evidence: [RECOVERY_R8_1_R8_2_REPORT.md](RECOVERY_R8_1_R8_2_REPORT.md),
[RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md](RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md),
and [RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md](RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md).

#### R8.1 - Beta 0.4 version and documentation

- Status: `VALIDATED` (completed 2026-12-26).
- Updated `dev/desktop_app.py` and `dev/combined_pdf.py` `URV_VERSION` from
  `0.3` to `0.4`; startup title/welcome now show `URV Beta 0.4` and the About
  dialog shows `Version Beta 0.4`. `dev/packaging/version_info.txt` now uses
  fixed tuple `(0, 4, 0, 0)` and FileVersion/ProductVersion `0.4.0`. Build
  scripts/spec read this metadata file without hardcoded versions.
- Updated current version tests (`test_document_viewer_dock.py` startup/welcome/
  About/help expectations and the PyInstaller metadata test in
  `test_release_build.py`) and added a non-skipped source-side test verifying
  `desktop_app.py`/`combined_pdf.py` version constants and Windows metadata
  consistency.
- Created [RELEASE_NOTES_BETA_0.4.md](RELEASE_NOTES_BETA_0.4.md) covering all
  18 required sections and distinguishing new, restored, defect-correction,
  validation, and limitation content. Preserved historical release records
  (Alpha 0.2 docs, R0/R5/R6.6/R7 reports, prior plan baseline references).
- Updated current docs (`RELEASE_BUILD.md`, `CURRENT_STATE.md`,
  `KNOWN_LIMITATIONS.md`, this plan) and `ThirdPartyLicenses/README.txt` for the
  current version/evidence. No application identifiers, user data locations,
  settings keys, storage formats, or source records were changed; no data
  migration was added.
- Focused validation (offscreen Qt, isolated settings, synthetic data): version/
  packaging/docking tests passed after updates (`test_release_build.py` 25 ran,
  3 skipped; `test_document_viewer_dock.py` 46 passed), static checks report
  `version metadata consistent: yes (display 0.4, file 0.4.0)`. The full bounded
  59-file suite ran 750 tests: 743 passed, 0 failures, 1 error, 6 skipped, 0
  timeouts. The error is an isolated/transient same-process concurrency flake in
  `test_identity_registry.py`; `test_reports.py` returned 16 OK but exited 127 at
  interpreter shutdown under the timeout wrapper (direct rerun exit 0). Both are
  documented as pre-existing/unrelated test-environment caveats in the R8
  report. No R8 version/documentation test failed; no executable was built.

#### R8.2 - Build environment and licensing

- Status: `VALIDATED` (completed 2026-12-26) for build-environment assessment,
  dependency/license inventory, authentic recipient materials, and source-side
  packaging/license configuration verification. Actual build and
  packaged-runtime validation remain outstanding (R8.3/release gates).
- Build environment assessed: Windows 11 x64, CPython 3.15.2; all 13 runtime
  lock packages installed and matching `requirements-win.lock`; build-only
  packages are absent from the development venv (PyInstaller 6.22.3, pefile
  2024.8.26, altgraph 0.17.5, packaging 26.3, pyinstaller-hooks-contrib 2026.9,
  pywin32-ctypes 0.2.3, setuptools 84.2.1, all pinned with SHA-256 hashes in
  `requirements-build-win.lock`). The documented BAT helper would install them
  only in a temporary isolated venv; no tools were installed during R8.1/R8.2.
- Dependency/license inventory recorded in `ThirdPartyLicenses/README.txt` and
  the R8 report for PySide6_Essentials, PySide6_Pdf, shiboken6, pypdfium2,
  pypdf, cryptography, cffi, pycparser, openpyxl, et-xmlfile, defusedxml,
  olefile, mtdxpdf, PyInstaller/hooks-contrib, CPython, OpenSSL, SQLite, and
  Microsoft VC++ runtime considerations.
- Populated `ThirdPartyLicenses/` with authentic installed/upstream license
  files (65 license/notice files plus recipient README.txt = 66 recipient files;
  internal `_Tracker.xlsx` remains excluded from packaging): package license
  files, Qt GNU texts and installed commercial-reference notices, CPython
  LICENSE.txt, official OpenSSL 3.5.9 LICENSE, official PyInstaller 6.22.3
  COPYING, locked hooks-contrib license, SQLite provenance notice, and full
  pypdfium2/PDFium license set. Rewrote
  `ThirdPartyLicenses/README.txt` as a recipient-facing Beta 0.4 inventory.
  Unresolved blockers are documented rather than fabricated: Qt full
  module/plugin/third-party notices/re-linking/source/entitlement, mtdxpdf
  Rust/Skia SBOM/notices, Microsoft VC++ redistribution terms, cryptography
  native dependency notices, exact built-artifact OpenSSL/CPython/Qt provenance.
- Packaging configuration verified and hardened source-side: `urv.spec` now
  collects recipient `ThirdPartyLicenses/` files while excluding `.gitkeep` and
  internal `_Tracker.xlsx`; `packaging/build_release.py` adds required license
  resources for pypdfium2/pypdf/cryptography/cffi/pycparser/defusedxml/mtdxpdf
  and required `ThirdPartyLicenses/` paths; `static_checks.py` verifies version
  metadata, license materials/selection requirements, runtime hook/version-info
  config, worker flags and no PyMuPDF references in packaging/dependencies.
  Combined PDF remains explicitly unavailable and its deferred modules remain;
  no PyMuPDF dependency was reintroduced and no runtime dependency was added.
- Full bounded regression suite, static checks, source release smoke and
  targeted packaging tests executed on 2026-12-26: 750 ran / 743 passed / 0
  failures / 1 error / 6 skipped / 0 timeouts; static checks PASS (165 files,
  49/49 modules, 8 worker flags, 33 required license paths); source release
  smoke 15/15 PASS. The error and a `test_reports.py` post-OK exit-127 shutdown
  anomaly are documented in the R8 report; no executable was built or inspected.

#### R8.2.3 - PDF viewer diagnostics and Record Details metadata

- Status: `VALIDATED` (completed 2026-12-27).
- Added exact, evidence-based PDF viewer failure messages for file-size limit,
  page-count limit, password-protected, corrupted/invalid structure, missing
  source, file access error, temporary PDFium busy, unsupported feature, and
  unknown failure. Preserved the R8.2.1 asynchronous busy retry, token
  cancellation, security/resource limits, XFA dynamic-form path, navigation,
  and R6.5 remote-link behavior; generic load/inspection failures are not
  labelled corruption without evidence.
- Added `File Size` and `Page Count` to Record Details in the order `File
  Format`, `File Size`, `Page Count`, `Status`. File Size reads live filesystem
  metadata only, uses the existing binary `human_size` convention, shows exact
  bytes in a tooltip, and shows `Unable to determine` when unavailable. Page
  Count reuses the existing background `RecordMetadataTask`/
  `LifecycleEvent` extraction and cache via a new optional `pdf_page_count`
  field populated from the existing `inspect_pdf_structure` call; it shows the
  actual count for local PDFs, `Not applicable` for non-PDFs, and
  `Unable to determine` for unavailable PDFs (never zero on failure). Cache
  validation was extended for the new field and stale async results remain
  guarded by path/application/stamp checks.
- Focused tests: `dev/test_pdf_diagnostics_r823.py` 21 passed, covering 12 PDF
  diagnostics cases and 15 Record Details cases. Prior R8.2.1/R8.2.2 suite 27
  passed. Bounded cross-feature regression 31 files / 483 tests: 482 passed, 1
  skipped, 0 failed. Static checks PASS (167 Python files). Source files and
  prior uncommitted R8.2.1/R8.2.2 changes preserved; no commit, push, build,
  sign, or publish. Native Windows interactive validation remains required.
  See [RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md](RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md).

R8 acceptance requirements remaining after R8.1/R8.2:

1. Isolated locked Windows build and Beta 0.4 artifact verification (including
   metadata 0.4.0.0 and license/resource contents).
2. Windows packaged-runtime smoke testing and clean-machine/native validation.
3. Resolution of remaining licensing/notice blockers and final security,
   signing/timestamping/artifact-hash gates.

Do not represent incomplete functionality as fully validated. Do not build or
publish a release without approval.

## Dependencies between phases

- R0 precedes all phases and is required before R1 begins.
- R1 has no other recovery-phase dependency. It should be first because product
  initialization affects new product flows, application loading, reports, and
  dependent features.
- R2 depends on R1 only through application loading paths. R2 must complete
  before R3.
- R3 depends on R2 (inspection results and cache protocol).
- R4 uses shared PDF/record extraction helpers. It is independent of R2 and R3,
  but should follow R1 and may run alongside R2/R3.
- R5 depends on R1-R4.
- R6 depends on R1 (shared product identity) and R2 where PDF inspection is
  used. R6.1-R6.5 are independent of each other and may be handled one at a
  time after R5, or earlier only with explicit approval. R6.6 should be
  assessed last because it is the largest missing feature and its UI is
  already safely disabled.
- R7 depends on R5 and on the completed or formally deferred items in R6.
- R8 depends on R7 and supporting validation evidence.

Recommended sequence: R0 -> R1 -> R2 -> R3 -> R4 -> R5 -> R6 (R6.1
through R6.6 individually) -> R7 -> R8. R2 and R4 may be sequenced before R3 without
changing the plan.

## Acceptance criteria

### R1
- `detected_product_name` exists and is callable with no `NameError`.
- New product creation and existing product loading succeed.
- Saved and legacy product settings remain compatible.

### R2
- `--indexed-pdf-inspection-worker` runs successfully with JSON input.
- Representative eCTD loading reports inspection results and errors correctly.
- No PyMuPDF import is introduced.

### R3
- Indexed eSTAR records appear in chronology with the existing order, metadata,
  and source references.
- Cache, error, and unavailable-file behavior remain explicit.

### R4
- Non-eCTD files and correspondence are scanned and classified as before.
- Source files remain unchanged.

### R5
- All listed core workflows are exercised with representative data and edge
  cases.
- Focused automated tests pass, and interactive Windows observations are
  recorded.
- Remaining limitations are documented.

### R6 (per feature)
- Intended behavior, callers, and UI actions are documented.
- The feature is restored with a supported library, or its UI entry point is
  recommended for temporary disabling.
- Representative inputs pass, and unsupported capabilities are documented.
- No feature is permanently deleted without approval.

### R7
- `KNOWN_LIMITATIONS.md`, `CURRENT_STATE.md`, and `RELEASE_BUILD.md` are
  accurate for the recovered state.
- Packaging module lists match the shipped code.
- Obsolete tests and missing fixtures are identified.
- Worker entry points are consistent between `desktop_app.py`, UI launch code,
  and packaging.
- A fast static undefined-name and import check exists and passes.

### R8
- Display version is Beta 0.4 and numeric version is 0.4.0 in all applicable
  locations.
- Executable metadata reports 0.4.0.
- Beta 0.4 release notes and known limitations are prepared.
- Windows packaged-runtime smoke testing is recorded.
- Artifacts reflect Beta 0.4, and no artifact is built or published without
  approval.

## Validation requirements

- Every phase requires focused automated tests and a recorded result (command,
  environment, pass/fail counts, exit status).
- Use synthetic fixtures and isolated settings profiles. Do not modify user
  data, saved settings, or source documents.
- Run interactive Windows checks where the behavior is UI-driven; offscreen
  tests alone do not establish native Windows behavior.
- Do not mark a phase `VALIDATED` without supporting test evidence.
- Preserve existing tests; only replace a test when it is proven obsolete by
  the changed behavior, and record the reason.
- Keep worker, packaging, and source entry points aligned when a phase touches
  a worker.

## Known blockers

- R6.6 is `DEFERRED` under Michael's approved Option C (2026-12-26). Combined
  PDF remains deliberately unavailable for Beta 0.4 and is not validated;
  restoration requires a new authorization. R1-R5 and R6.1-R6.5 have recovery
  test evidence; R6.6 is an approved deferral rather than a validated feature.
- R7 added `dev/static_checks.py` (stdlib-only syntax, undefined-name, missing-import classification, worker flag consistency, and required-module import checks); it passes from source.
- Release signing and trusted certificate are not available; R7 did not build an executable, so the isolated locked build, packaged-runtime smoke test and clean-machine/native Windows validation remain R8/release gates.
- Historical documentation and release notes are intentionally preserved; current-status documents were corrected in R7 where confirmed inaccurate, and the R6.6 Combined PDF deferral remains in effect.
- Build-only `PyInstaller`/`pefile` are not installed in the development venv; three release-build tests skip by design until the build environment is provisioned. R8.2 confirmed exact build-lock versions and documented that the existing BAT helper installs them in an isolated temporary venv after authorization.
- R8.2 source-side licensing prep is complete, but unresolved licensing blockers remain before distribution: Qt full module/plugin/third-party notices/re-linking/source/entitlement, mtdxpdf Rust/Skia SBOM/notices, Microsoft VC++ redistributable terms, cryptography native dependency notices, and exact built-artifact OpenSSL/CPython/Qt provenance. See `ThirdPartyLicenses/README.txt`.
- No Beta 0.4 executable was built or inspected. Packaged-runtime smoke tests (15 checks), artifact version/license inspection, signing/timestamping, security scans, and native/clean-machine acceptance remain R8.3/release gates and were not performed.

## Phase status

Phases were initialized as `NOT STARTED`; current phase statuses are below. Valid statuses:

`NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `IMPLEMENTED - VALIDATION PENDING`,
`VALIDATED`, `DEFERRED`.

| Phase | Status | Evidence / notes |
| --- | --- | --- |
| R0 - Baseline testing and static analysis | VALIDATED | Completed 2026-12-26; see [RECOVERY_BASELINE_R0.md](RECOVERY_BASELINE_R0.md). |
| R1 - Product initialization | VALIDATED | Existing implementation validated; PDF cover-letter reading limited to first five pages; `test_product_identity.py` 9 passed plus related R1 suites. |
| R2 - Indexed PDF inspection | VALIDATED | Existing implementation validated; inspection failure no longer blocks eCTD loading; `test_indexed_pdf_inspection.py` 12 passed plus focused eCTD/worker/R1 regressions. |
| R3 - Indexed eSTAR chronology | VALIDATED | Existing implementation validated; indexed eSTAR events now carry `associated_sequence`; `test_indexed_estar_chronology.py` 10 passed plus focused R1/R2/eCTD regressions. |
| R4 - Non-eCTD scanning | VALIDATED | Existing implementation validated with no production changes; `test_correspondence_scanning.py` 10 passed plus focused R1-R3/correspondence regressions. |
| R5 - Core regression testing | VALIDATED | Completed 2026-12-26; document indexing launch stub repaired; `test_core_workflows_r5.py` 8 passed, `test_leafy.py` 14 passed, full bounded suite 650 ran with classification; see [RECOVERY_R5_REGRESSION_REPORT.md](RECOVERY_R5_REGRESSION_REPORT.md). |
| R6.1 - PDF comparison | VALIDATED | Existing text comparison and `pypdfium2` extraction validated with no production changes; `test_pdf_comparison.py` 17 passed plus focused R1-R5/PDF regressions (197 passed, 3 pre-existing viewer-dock failures). |
| R6.2 - PDF report export | VALIDATED | Existing PDF report export validated; Unicode font handling and measured-width wrapping repaired, plus 7-column report dialog width fix; `test_report_export.py` 18 passed, focused regressions 175 passed with 1 pre-existing error. |
| R6.3 - Product Relevance Review | VALIDATED | Existing relevance rules and PDFium/non-PDF scanning validated; worker request-shape validation added; `test_product_relevance_r63.py` 11 passed plus existing 8 and focused regressions (167 passed, 1 pre-existing error). |
| R6.4 - Published Output Check | VALIDATED | Existing structure/metadata/PDF signature and form rules validated; PDF `/Kids` value inheritance and null-value signature handling repaired; `test_published_output_r64.py` 18 passed and focused regressions 169 passed total, exit 0. |
| R6.5 - PDF linked-record navigation | VALIDATED | Existing Qt/PDFium internal links and GoToR navigation validated; missing/fractional/ambiguous destinations and corrupt/encrypted target errors repaired; source-preserving link errors added; `test_pdf_linked_navigation_r65.py` 10 tests (9 passed, 1 skipped) plus focused regression suites (256 ran, 252 passed, 4 known pre-existing failures/errors), exit 0 for all passing suites. |
| R6.6 - Combined PDF generation | DEFERRED | Assessment complete 2026-12-26; **Option C approved by Michael on 2026-12-26** to keep Combined PDF disabled for Beta 0.4 and defer restoration. Not implemented or validated; Combined PDF remains unavailable. See [RECOVERY_R66_COMBINED_PDF_ASSESSMENT.md](RECOVERY_R66_COMBINED_PDF_ASSESSMENT.md). |
| R7 - Documentation, tests, packaging | VALIDATED | Completed 2026-12-26. Restored 15-check `release_smoke.run_smoke` (source run passes 15/15); added `dev/static_checks.py` (PASS, 165 files, 49/49 required modules, 8 worker flags consistent); bounded per-file suite 59 files / 747 collected: 741 passed, 0 failed, 0 errors, 6 skipped, 0 timed out; corrected stale test expectations/setup in 6 files (no valid app behavior changed); corrected current docs; added `published_output_check`/`pypdf` to required module lists and runtime license collection to specs; no executable built. See [URV_TEST_INVENTORY.md](URV_TEST_INVENTORY.md) and [RECOVERY_R7_READINESS_REPORT.md](RECOVERY_R7_READINESS_REPORT.md). Packaged-runtime, signing and isolated locked-build evidence remain release gates for R8. |
| R8.1 - Beta 0.4 version and documentation | VALIDATED | Completed 2026-12-26. Display/constant Beta 0.4 (`URV_VERSION = "0.4"`), numeric 0.4.0, Windows metadata 0.4.0.0/0.4.0; About/startup strings updated; non-skipped version consistency test and focused tests pass; `RELEASE_NOTES_BETA_0.4.md` created; current docs updated; historical records preserved; no executable built. See [RECOVERY_R8_1_R8_2_REPORT.md](RECOVERY_R8_1_R8_2_REPORT.md). |
| R8.2 - Build environment and licensing | VALIDATED | Completed 2026-12-26 for build environment assessment, dependency/license inventory, authentic `ThirdPartyLicenses/` materials, and source-side packaging/license verification. Build-only tools identified with exact locked versions; unresolved licensing blockers documented; source-side license/packaging checks and release smoke pass; full bounded suite 750 ran / 743 passed with 1 pre-existing concurrency-test flake and 1 reported shutdown exit anomaly documented in the R8 report; no tools installed for build and no executable built/inspected. See [RECOVERY_R8_1_R8_2_REPORT.md](RECOVERY_R8_1_R8_2_REPORT.md). |
| R8.2.1 - PDF preview lock-contention repair | VALIDATED | Completed 2026-12-27. Confirmed `RecordMetadataTask`/`_PDFIUM_LOCK` race with non-blocking preview inspection; added bounded asynchronous retry (50 ms interval, 10 s budget) for local and contained PDF previews, busy-specific timeout message, cancellation on new selection, and classified preview errors (busy, password, security, damaged/unreadable, missing, size/page limit, other); preserved `_PDFIUM_LOCK`, limits, security, and source integrity; `metadata_only` optimization deferred to preserve metadata/chronology. Focused tests 27 passed in `test_pdf_compatibility_r82.py`; bounded cross-feature regression 21 files / 345 tests: 344 passed, 1 skipped, 0 failed; static checks PASS. Native Windows validation remains required. See [RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md](RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md). |
| R8.2.2 - PDF text selection and search recovery | VALIDATED | Completed 2026-12-27. Confirmed and repaired AcroForm search pre-emptive rejection in `PdfiumSearchBackend.search`; confirmed and repaired same-page backward selection endpoint truncation and short-line snapping to a longer neighbour line; investigated selection geometry across columns, font sizes, embedded fonts, rotated text/pages, zoom, email layouts, and imperfect invisible text layers; recorded hidden-layer limitation and coordinate-mapping search limitation without weakening errors. Focused tests 27 passed; bounded regression 21 files / 345 tests: 344 passed, 1 skipped, 0 failed; static checks PASS; local AcroForm read-only search returned 31 located matches across 11 pages. Native Windows validation of the reported exported-email PDF remains required. See [RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md](RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md). |
| R8.2.3 - PDF viewer diagnostics and Record Details metadata | VALIDATED | Completed 2026-12-27. Added nine exact evidence-based PDF failure messages (size/page limits, password, invalid structure, missing, access, temporary PDFium busy, unsupported feature, unknown) while preserving R8.2.1 retry/lock safeguards, limits, XFA, navigation, and R6.5 remote-link behavior; added Record Details `File Size` (live stat, existing binary `human_size`, exact-byte tooltip, `Unable to determine` when unavailable) and `Page Count` (reused cached background metadata via optional `pdf_page_count`; actual local PDF count, `Not applicable` non-PDF, `Unable to determine` failure; cache validation updated); `File Format`, `File Size`, `Page Count`, `Status` order. Focused tests 21 passed (12 diagnostics, 15 Record Details); prior R8.2.1/R8.2.2 suite 27 passed; bounded regression 31 files / 483 tests: 482 passed, 1 skipped, 0 failed; static checks PASS (167 files). Source/previous changes preserved; no commit/push/build; native Windows validation remains required. See [RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md](RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md). |
| R8 - Beta 0.4 release preparation | IN PROGRESS | R8.1, R8.2, R8.2.1, R8.2.2, and R8.2.3 are VALIDATED; R8 is not complete. R8.3 (isolated locked build, packaged-runtime smoke, artifact metadata/license inspection, signing/security/clean-machine validation) has not started and requires explicit authorization. Remaining licensing blockers documented in `ThirdPartyLicenses/README.txt`; native Windows manual validation of the reported exported-email PDF and interactive preview/search/selection checks remains outstanding. |

Update this document after each completed phase.
