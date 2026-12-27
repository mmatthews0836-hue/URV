# URV Beta 0.4 - R8.2.3 PDF Viewer Diagnostics and Record Metadata

Date: 2026-12-27

Baseline checkpoint: `a0cf882c823b9c9a6ac6cb0f807e485ab6f76e61` (preserved; no
commit, push, build, sign, publish, reset, clean, version, packaging,
dependency, or real regulatory document change in this work). Prior R8.2.1 and
R8.2.2 uncommitted changes and the pre-existing working-tree deletion
`dev/_PRODUCT_VISION_AND_LOG.txt` were preserved.

## 1. Implementation assessment

R8.2.3 added two narrow usability improvements without redesigning the viewer
or the Record Details panel:

- PDF display failures now use the most specific verified message available.
  Evidence from input-limit checks, filesystem errors, PDFium inspection
  reasons, and Qt PDF load errors is classified separately. A generic load or
  inspection failure is no longer described as a damaged PDF without evidence.
  Temporary PDFium lock contention remains a retryable busy condition, not
  corruption.
- Record Details now displays `File Size` and `Page Count` immediately after
  `File Format` and before `Status`:
  `File Format`, `File Size`, `Page Count`, `Status`.
  File Size is read live from filesystem metadata only. Page Count reuses the
  existing background metadata extraction and cache path instead of adding a
  new metadata architecture or synchronously calling PDFium on the UI thread.

Existing limits (`512 MiB` files, `10,000` PDF pages), security checks, XFA
dynamic-form handling, PDFium locking, retry cancellation, tabs/navigation,
remote-link R6.5 behavior, and source-file immutability were preserved.

## 2. Files modified

Production:

- `dev/desktop_app.py`: exact evidence-based PDF failure messages and helpers;
  local and contained preview error mapping; `_add_record_summary` File Size
  and Page Count rows and formatting helpers; page-count/size values passed
  from all existing record-summary call sites; no change to R6.5 remote-link or
  XFA dynamic-form logic.
- `dev/correspondence.py`: optional `pdf_page_count` field on
  `RegulatorySummaryRecord`/`LifecycleEvent`; set only after a successful
  `inspect_pdf_structure` call in `_read_source_event`.
- `dev/metadata_cache.py`: validates the optional `pdf_page_count` field when
  decoding cached events. Existing `_parser_version` file hashing invalidates
  older cache entries after the event model change.

Tests:

- `dev/test_pdf_diagnostics_r823.py` (new): focused R8.2.3 tests for viewer
  diagnostics and Record Details (21 tests).
- `dev/test_pdf_compatibility_r82.py`: updated preview message assertions to
  the R8.2.3 messages (behavior assertions preserved).
- `dev/test_core_workflows_r5.py`: updated the missing-PDF message assertion.
- `dev/test_application_summary.py`: updated the Record Details row index after
  inserting two rows before `Status`.
- `dev/test_study_tagging.py`: updated User Notes row indices after inserting
  two rows before `Status`.

Documentation:

- `dev/docs/RECOVERY_R8_2_3_PDF_DIAGNOSTICS.md` (new): this report.
- `dev/docs/RECOVERY_PLAN_R1_R8.md`: added R8.2.3 status/evidence and updated
  the R8 summary row.
- `dev/docs/KNOWN_LIMITATIONS.md`: documented the Record Details page-count
  scope and binary size-label convention.

No application version, packaging, build/sign/publish files, dependencies, or
real regulatory source documents were changed. No PyMuPDF code was
reintroduced. Combined PDF remains unavailable.

## 3. Error classifications

Messages are used only when the underlying evidence supports the category:

| Category | Evidence used | User-facing message |
| --- | --- | --- |
| File size limit | `checked_file`/inspection `InputLimitError` for size | `This PDF exceeds URV's maximum supported file size of 512 MiB.` |
| Page count limit | `InputLimitError` for the PDF page-count limit | `This PDF exceeds URV's maximum supported page count of 10,000 pages.` |
| Password required | PDFium `pdfium_password_required`; Qt `IncorrectPassword` | `This PDF is password-protected and cannot be previewed without a password.` |
| Corrupted or invalid | PDFium `pdfium_format_error` / `pdfium_page_error`; Qt `InvalidFileFormat` | `This PDF could not be opened because its structure is invalid or damaged.` |
| Missing file | `FileNotFoundError`; Qt `FileNotFound`; missing contained source error | `The source PDF could not be found at its recorded location.` |
| File access error | `PermissionError`/other `OSError`; PDFium `pdfium_file_error`; Qt/contained errors supported by access evidence | `URV could not access this PDF. Check the file location and permissions.` |
| Temporary PDFium busy | Retry budget expired after `pdfium_busy` (50 ms retry, 10 s budget) | `PDF inspection is temporarily unavailable. Please try opening the document again.` |
| Unsupported feature | PDFium `pdfium_unsupported_security`; Qt `UnsupportedSecurityScheme`; unsupported-feature error text | `This PDF contains features that URV cannot currently preview.` |
| Unknown failure | Generic Qt load failure/exception or inspection failure without specific evidence | `URV could not display this PDF. The specific cause could not be determined.` |

Additional behavior:

- During active contention the existing `Waiting for another PDF task to
  finish...` status remains visible while the asynchronous retry runs. A new
  selection or reset cancels the stale retry by token.
- A Qt load exception or an unclassified inspection error shows the unknown
  message; it is not classified as corruption.
- User-facing PDF messages contain no source path, exception text, document
  contents, or credentials. Logging records only the error/reason category or
  exception type.
- R6.5 remote-link handling was not changed; a failed remote link still keeps
  the source PDF pane visible. XFA dynamic forms still use the existing
  Dynamic Form notice and extracted-form path.
- A failed preview clears pending navigation state for that pane and leaves
  other documents/tabs usable. Reopening a valid PDF after a failed preview
  works; temporary busy and missing/corrupt failures do not freeze the UI.

## 4. Record Details changes

`_add_record_summary` now adds:

1. `Title` (unchanged)
2. `File Format` (unchanged)
3. `File Size`
4. `Page Count`
5. `Status` (existing row, now two rows lower)
6. Existing date, documents, author, description, path, User Notes, and Actions
   rows (unchanged behavior and relative order)

File Size:

- Uses `Path.stat().st_size` through `file_security.local_path`; the file is
  not opened or read into memory.
- Works for all local document formats because it depends only on filesystem
  metadata, not format.
- Uses the existing `dataset_summary.human_size` convention: `bytes` for small
  files, then `KB`, `MB`, and `GB` with binary 1024 multiples (`KB`/`MB`/`GB`
  labels are the existing URV convention, not decimal SI units).
- Shows `0 bytes` only when the file actually exists and is empty.
- Shows `Unable to determine` for missing files, inaccessible files, folders,
  unavailable contained sizes, invalid values, or stat failures.
- Sets the exact byte count as a tooltip on the value label, for example
  `123456 bytes`.
- Contained ZIP entries and eSTAR attachments use their already-recorded
  explicit size where available. Contained records without an available size
  show `Unable to determine`.

Page Count:

- For local PDFs, shows the actual page count when `inspect_pdf_structure`
  succeeds and the existing metadata event is available.
- For non-PDF documents, shows `Not applicable`.
- For PDFs whose page count is unavailable (encrypted/password-protected,
  corrupted, missing, oversized, or inspection failed), shows
  `Unable to determine`; an inspection failure is never shown as `0`.
- Contained PDFs with no existing page-count metadata (for example ZIP/email
  attachments) show `Unable to determine`; no new synchronous PDF parsing was
  added. eSTAR form selections reuse the chronology event's page count when
  present. eSTAR attachment selections use their recorded size and show
  `Unable to determine` for PDF page count unless page-count metadata is
  available.
- Folder and sequence rows show `Not applicable` for Page Count and
  `Unable to determine` for File Size.
- Selection changes rebuild the summary and update both values. Existing
  Record Details actions and User Notes remain functional.

## 5. Metadata retrieval behavior

- `RegulatorySummaryRecord` (also exported as `LifecycleEvent`) has a new
  optional `pdf_page_count: Optional[int] = None` field. Existing constructions
  without the keyword remain compatible.
- `CorrespondenceService._read_source_event` already called
  `inspect_pdf_structure(target)` for PDFs to read metadata. It now records
  `structure.page_count` from that same successful result only when it is a
  non-negative integer. It does not perform a second PDF inspection.
- On an inspection exception, including `InputLimitError`, the field remains
  `None`; extraction errors continue through the existing error path.
- `RecordMetadataTask` still calls the existing `_read_source_event` path in a
  background `QThreadPool` task. `metadata_only=True` was not changed; the
  deferred full-text optimization from R8.2.1 remains deferred.
- `metadata_cache._encode_event` includes the new field through dataclass
  serialization. `_decode_event` validates that `pdf_page_count` is `None` or
  a non-negative `int` and rejects malformed cached values. The cache parser
  version hashes `correspondence.py` and `metadata_cache.py`, so pre-R8.2.3
  cache payloads without the field are invalidated.
- File Size is intentionally not cached; it is read live at summary refresh so
  a selection after a file change shows the current filesystem size without
  loading file content.

## 6. Cache and concurrency behavior

- Existing `_record_file_metadata` behavior is reused: cache key is
  `(application.folder_path.absolute(), path.absolute())`; stamp is
  `(st_mtime_ns, st_size)`; a current-stamp entry is returned without starting
  another task.
- Selecting a PDF whose entry is not cached starts one existing
  `RecordMetadataTask`; the initial summary shows `Unable to determine` for
  Page Count until the background result arrives, so the UI thread is not
  blocked on PDFium.
- A changed file changes the stamp and schedules a fresh metadata task on the
  next refresh/selection. The old event is not reused for the new stamp.
- `_record_metadata_loaded` still checks the task application/path against the
  current selection and verifies the source stamp before caching or refreshing.
  A late result for an older record cannot overwrite the newer selection's
  Record Details.
- PDFium remains protected by the existing process-wide `_PDFIUM_LOCK` and the
  R8.2.1 bounded asynchronous preview retry. Record Details never calls PDFium
  directly on the UI thread.
- Encrypted, corrupt, missing, and oversized PDFs fail safely in metadata
  extraction and show `Unable to determine` for Page Count rather than a
  fabricated zero. Source files are only read/stat'ed; they are never written.

## 7. Tests executed

Environment: Windows, `QT_QPA_PLATFORM=offscreen`, existing `dev/.venv`
(Python 3.15.2, PySide6 6.12.0, pypdfium2 5.16.0, pypdf 7.3.1). No new
dependencies were installed.

- Static checks: `cd dev && .venv/Scripts/python.exe -B static_checks.py` ->
  PASS (167 Python files, 0 syntax errors, 0 undefined names, worker flags
  consistent, version metadata consistent), exit 0.
- New focused R8.2.3 tests: `python -B -m unittest -v test_pdf_diagnostics_r823`
  -> 21 passed, 0 failed, exit 0. Coverage includes:
  - PDF diagnostics (12): valid PDF; missing PDF; inaccessible PDF; oversized
    file limit; excessive page limit; password-protected PDF; corrupted PDF;
    temporary PDFium lock contention; unsupported feature; unknown inspection
    failure without path/content leakage; Qt PDF load failure (invalid and
    unknown); recovery after failed preview.
  - Record Details (15): small file; large file; empty file; missing file;
    inaccessible file/helper behavior; single-page known count; multi-page PDF;
    encrypted PDF; corrupted PDF; non-PDF document; rapid record switching;
    cache reuse; cache invalidation; late asynchronous metadata results; source
    file preservation. Synthetic files and isolated settings were used.
- Prior R8.2.1/R8.2.2 focused suite:
  `test_pdf_compatibility_r82.py` -> 27 passed, 0 failed, exit 0 (message
  assertions updated to R8.2.3 messages; preview/search/selection coverage
  preserved).
- Bounded cross-feature regression (each file run separately with a timeout;
  synthetic fixtures and isolated settings): 31 files, 483 tests ran, 482
  passed, 1 skipped, 0 failed. Files run:
  `test_application_summary` (15), `test_study_tagging` (19),
  `test_core_workflows_r5` (8), `test_pdf_compatibility_r82` (27),
  `test_pdf_diagnostics_r823` (21), `test_pdf_linked_navigation_r65`
  (10, 1 skipped), `test_document_viewer_dock` (46),
  `test_correspondence_scanning` (10), `test_document_lifecycle` (7),
  `test_pdf_restoration` (11), `test_content_sources` (10),
  `test_docx_renderer` (12), `test_pdf_comparison` (17),
  `test_indexed_pdf_inspection` (12), `test_indexed_estar_chronology` (10),
  `test_product_relevance` (8), `test_product_relevance_r63` (11),
  `test_record_links` (43), `test_published_output_r64` (18),
  `test_metadata_export` (7), `test_user_review_data` (16),
  `test_security_boundaries` (31), `test_product_identity` (9),
  `test_define_metadata` (17), `test_hidden_records` (7),
  `test_report_export` (18), `test_leafy` (14), `test_email_records` (5),
  `test_spl` (13), `test_xport` (19), `test_ectd_v4` (12).
- No failures required classification as new regression, pre-existing failure,
  or unresolved defect in this bounded run. The full cross-project suite was
  not rerun. No native interactive Windows validation was performed.

## 8. Remaining limitations

- Native Windows interactive validation was not performed in this task
  environment; offscreen Qt tests are not equivalent to native interaction.
- Page Count for contained PDF records (ZIP entries, email attachments, and
  eSTAR attachments without an existing chronology event count) remains
  `Unable to determine`; no new contained-metadata async architecture was
  added. eSTAR form PDFs reuse the existing chronology event count when
  available.
- File Size and Page Count refresh on record selection/summary refresh. An
  external file change while the same record remains selected without a
  refresh depends on existing watcher/refresh behavior; File Size is reread
  live on every summary refresh.
- File Size wording uses URV's existing `human_size` binary convention with
  `bytes`/`KB`/`MB`/`GB` labels rather than `KiB`/`MiB`/`GiB` labels. The
  exact byte tooltip is available on the value label.
- A sustained PDFium lock hold beyond the 10-second preview retry budget shows
  the busy message and requires reopening the document; this is intentional.
- Generic Qt/inspection failures remain `Unknown` rather than being guessed as
  corruption; PDFs with imperfect/invisible text layers still depend on the
  PDF text layer for selection/search (R8.2.2 residual limitations).
- `metadata_only=True` full-text extraction optimization remains deferred to
  avoid changing existing metadata/chronology behavior.
- PDFium lock contention/retry and worker timeout limits from prior phases
  remain in effect; no new background timeout or cancellation behavior was
  added for Record Metadata tasks.

## 9. Native Windows validation requirements

Offscreen automated tests do not prove native Windows interaction behavior.
Before release, perform these manual checks in the packaged/native Windows
environment:

1. Open PDFs that fail for each category (missing, inaccessible, >512 MiB,
   >10,000 pages, password-protected, corrupted, temporarily busy during
   metadata extraction, unsupported security feature, and an unknown failure);
   confirm the specific R8.2.3 message appears, is readable, and exposes no
   local path or confidential content.
2. During a real PDF metadata extraction, open another PDF and confirm the UI
   remains responsive, the busy/waiting indicator behaves correctly, and the
   preview retries/opens after contention clears; reopen after failure and
   open other documents/tabs afterward.
3. Confirm R6.5 remote-link failure still leaves the source PDF visible, and an
   XFA dynamic form still shows the Dynamic Form notice/actions.
4. Select small, empty, large, and very large local files; confirm File Size
   displays the expected units, `0 bytes` only for an empty file, exact-byte
   tooltip, and `Unable to determine` for missing/inaccessible files.
5. Select single-page and multi-page PDFs, encrypted/corrupt PDFs, and non-PDF
   records; confirm Page Count shows the actual count, `Unable to determine`
   for unavailable PDFs (never `0`), and `Not applicable` for non-PDFs.
6. Rapidly switch between records while a slow metadata extraction is running;
   confirm both fields update for the new record and late results do not
   overwrite newer details. Resize the Record Details dock with long values,
   verify labels/values remain readable, and check User Notes and actions still
   work.
7. Confirm source test files remain unchanged after viewing/selection and that
   no automatic refresh or external change introduces stale Record Details.

## 10. R8.3 readiness assessment

R8.2.3 is `VALIDATED` from the source, automated offscreen, and regression
perspective: all focused R8.2.3 tests and prior R8.2.1/R8.2.2/affected
cross-feature suites passed, static checks passed, and source/confidentiality
constraints were preserved. Native interactive Windows validation remains
outstanding as documented above. R8.3 has not started. R8.3 can begin safely
from a source-change perspective after Michael's explicit authorization,
subject to the native Windows validation checklist above and the existing
licensing/release gates in `ThirdPartyLicenses/README.txt`; no commit, push,
build, sign, or publish was performed here. Do not proceed to R8.3
automatically.
