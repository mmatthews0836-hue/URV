# R6.6 Combined PDF Recovery Assessment

Date: 2026-12-26

Status: **Assessment complete. Option C approved by Michael on 2026-12-26:**
keep Combined PDF disabled for Beta 0.4 and defer restoration. Restoration has
not been implemented. Combined PDF remains unavailable, and R6.6 is `DEFERRED`
and is not validated. This document is assessment and planning only. No
production code, tests, UI, packaging, dependencies, version, or settings were
changed.

## 1. Existing implementation assessment

### Code that remains

- `dev/combined_pdf.py` contains the preserved public records and option
  dataclasses:
  - `PackageRecord(path, title, parents)`
  - `PackageOptions(product_ids, product_names, application_numbers,
    include_cover=False, include_toc=False)`
  - `PREVIEW_NOTICE` and `_xml_preview`, plus imports for existing workbook,
    Define-XML, SPL, ICSR, eSTAR, and non-PDF text helpers.
- `dev/combined_pdf.py:create_combined_pdf(records, options, progress=None)` is
  an explicit stub that raises
  `ValueError("Combined-PDF generation is temporarily unavailable.")`.
- `dev/combined_pdf_ui.py` is substantially intact:
  - `combined_pdf_worker` reads a JSON request from stdin, reconstructs
    `PackageRecord` and `PackageOptions`, calls `create_combined_pdf`, writes
    JSON progress/complete/error messages to stderr, and either saves the
    returned document or writes its bytes to stdout for the viewer.
  - The worker expects `create_combined_pdf` to return
    `(document, warnings, count)`. It uses `with document:`,
    `document.save(path, garbage=3, deflate=True)`, and
    `document.tobytes(garbage=3, deflate=True)`. It enforces a 512 MiB
    in-memory limit.
  - `CombinedPdfViewer` loads bytes or a saved file with Qt `QPdfDocument`,
    shows a `QPdfBookmarkModel` tree, and navigates with `QPdfView`.
  - `CombinedPdfDialog` provides the notice, output mode selector, cover and
    contents checkboxes, progress bar, Create/Cancel buttons, protected
    `atomic_export` staging, worker process handling, warning display, and
    cancellation kill/cleanup.
- `dev/desktop_app.py` contains the full selection and UI orchestration:
  - `_combined_pdf_selection` collects selected tree/search records, excludes
    hidden and display-disabled paths, de-duplicates resolved paths, preserves
    tree/search order, promotes selected ancestors to their visible children,
    and records hierarchy in `parents`.
  - `_create_combined_pdf_enabled` builds options, opens `CombinedPdfDialog`,
    and opens a `CombinedPdfViewer` tab when requested.
  - However, the active `_create_combined_pdf` method only shows the
    unavailable message. All Tools, Navigator, and search context-menu entries
    call the unavailable path.
  - The action label and status tip say "temporarily unavailable".
  - The `--combined-pdf-worker` dispatch prints an error JSON line and exits 1;
    it does not call `combined_pdf_ui.combined_pdf_worker`.
- `dev/worker_stdio.py` still recognizes `--combined-pdf-worker`.
- Packaging and release references still list `combined_pdf` and
  `combined_pdf_ui`: `dev/urv.spec`, `dev/urv_macos.spec`,
  `dev/packaging/build_release.py`, and `dev/packaging/build_macos.py`.
- Existing test coverage is limited to
  `dev/test_document_viewer_dock.py::test_combined_pdf_is_unavailable_from_ui_and_worker`,
  which verifies the disabled UI message and the worker error exit. There are
  no generator, merge, bookmark, sanitization, or mixed-format tests.

### Disconnected or obsolete code

- `create_combined_pdf` is disconnected from working generation.
- `combined_pdf_ui.combined_pdf_worker` and
  `desktop_app.EctdWindow._create_combined_pdf_enabled` are not reachable from
  the active UI/worker dispatch.
- Imports and `_xml_preview` in `combined_pdf.py` are remnants of the removed
  generator; they are not currently exercised by successful generation.
- Documentation (`CURRENT_STATE.md`, `KNOWN_LIMITATIONS.md`) still describes
  the historical feature and its limitations, not current availability.

### Interfaces that must be preserved if restoration is approved

- `PackageRecord` fields and `PackageOptions` fields/defaults.
- `create_combined_pdf(records, options, progress=None)` signature and return
  shape `(document-like object, warnings list, successful count)`.
- Worker request/response JSON shapes and stderr progress/complete/error
  messages.
- `combined_pdf_worker`, `CombinedPdfViewer`, and `CombinedPdfDialog` public
  behavior and dialog options.
- Selection order, duplicate removal, hidden/disabled exclusion, title
  overrides, protected export roots, and source read-only behavior.
- Existing `--combined-pdf-worker` entry point and packaging module names.

### PyMuPDF dependency and history

Available Git history contains only the initial commit and commit `3c2e520`.
The initial commit already had the full `combined_pdf_ui.py` but no generator
body in `combined_pdf.py`; commit `3c2e520` added the explicit stub. No
historical `fitz`/PyMuPDF generator implementation is available in the
repository or its history. The removed generator was evidently the code that
returned a document matching the worker's `save`/`tobytes(garbage=3,
deflate=True)` and context-manager API. That API is consistent with the removed
PyMuPDF document object, and `_xml_preview`/preview imports are consistent with
PyMuPDF-based HTML/Story preview rendering, but the exact historical code is
not available. Historical behavior below is taken from `CURRENT_STATE.md`,
`KNOWN_LIMITATIONS.md`, the preserved UI, and selection code, not from
recovered generator source.

## 2. Historical behavior

### Verified from preserved code and documentation

- **Input types:** Original PDF pages are copied without rasterization. DOCX,
  plain text, EML, XLSX/XLSM, and XML use URV previews rather than faithful
  original layout; recognized Define-XML, STF, SPL, and ICSR XML receive
  rendered/structured previews, and other XML uses source text. DOC and MSG are
  unsupported and skipped. Dynamic XFA forms/eSTAR attachments are unsupported
  and produce selection warnings or skipped-record notices.
- **Selection:** Users select records, chronology items, folders, sections,
  submissions, or search-result groups from the tree or search results. Hidden
  records and display-disabled content are excluded. Duplicate resolved files
  are included once. Selecting an ancestor includes its visible descendants.
  Selection order follows the visible tree/search order. Metadata title
  overrides apply.
- **Ordering:** Generation uses the selection order above. The dialog shows
  only a record count and has no reorder controls.
- **PDF processing:** Historical documentation states that original PDF pages,
  local page links, and internal bookmarks are copied without rasterization.
  PDF annotations, interactive fields, and non-local links are omitted for
  security and reported. PDFs with unapplied redaction annotations are skipped,
  because removing those marks could reveal underlying content. Local bookmark
  page targets and available position/zoom are copied; external-only bookmarks
  and other bookmark actions are omitted. Encrypted, unreadable, missing, and
  unsupported files are reported and skipped.
- **Previews:** The notice states that converted previews may omit formatting,
  images, charts, and email attachments. Cell formulas are not recalculated.
  XML previews use recognized summaries or source text. The package is a
  review aid, not a faithful office-document rendition.
- **Cover and contents:** The dialog offers optional cover page and
  table-of-contents pages. `CURRENT_STATE.md` describes the contents pages as
  clickable. The preserved options are `include_cover` and `include_toc`.
- **Output and naming:** The save dialog defaults to
  `combined-review-package.pdf` with a PDF filter. Modes are in-memory URV
  viewer, save PDF, or save and open in URV. Saved output uses `atomic_export`
  and protected source/export roots. The in-memory viewer has a 512 MiB output
  limit. Generation assembles in memory while processing one source at a time.
- **Progress and cancellation:** The worker reports `progress`, `complete`, and
  `error` messages; the dialog updates a progress bar/status. Cancel kills the
  worker and aborts the staging transaction. Source PDFs and input files are
  never modified.
- **Errors:** Failed/unsupported records are reported in warnings and skipped.
  Worker failure displays a warning dialog and leaves the Create controls
  enabled for retry. Successful generation with warnings shows an information
  dialog.
- **Opening result:** When the selected mode requests opening, URV adds a
  `Combined Review Package` tab with its own Qt PDF viewer/bookmark tree. It
  does not automatically open the saved file in an external PDF application.

### Not verified from available evidence (assumptions requiring a decision)

- Exact historical cover/TOC layout, typography, pagination, and bookmark
  hierarchy labels.
- Exact page-label strategy (whether page labels were set or simple physical
  page numbers were shown).
- Exact handling of PDF metadata, document title, producer, page size, and
  orientation for generated preview pages.
- Whether PDF embedded attachments were omitted or copied; historical
  documentation mentions annotation/link omission but does not state an
  attachment policy for Combined PDF.
- Whether all readable empty-password encrypted PDFs were skipped or only
  password-required PDFs; documentation says encrypted PDFs are skipped.
- Exact behavior when every selected record fails, or when the source changes
  during generation.
- Exact overwrite confirmation outside the native save dialog.

## 3. Dependency capability assessment

No dependencies were added or installed. Probes used the existing virtual
environment and temporary files only.

| Capability | pypdf 7.3.1 (BSD-3-Clause) | pypdfium2 5.16.0 (BSD-3-Clause/Apache-2.0 plus dependency notices) | mtdxpdf 0.4.0 (MIT; imported as `dxpdf`) | Other existing URV utilities |
| --- | --- | --- | --- | --- |
| PDF page merging/copying | Supported with `PdfWriter.append`/`merge`; pages copied without rasterization. | Supported through `PdfDocument.import_pages` and raw import APIs. | Not applicable (DOCX to PDF only). | `report_export._write_pdf` builds text PDFs with PDFium raw text objects. |
| Internal link preservation | Supported with page remapping in probes; `/Dest` local links remained and pointed to remapped pages. | Imported pages retained link annotations, but destination/action structure changed; needs validation. | Not applicable. | `combined_pdf_ui` expects original local links copied. |
| Bookmark/outline creation and copying | Supported. Probe confirmed hierarchical outline creation and preservation through `append` with `import_outline=True`. | `import_pages` dropped bookmarks in probe. Raw bookmark writing is not exposed as a simple Python API. | Not applicable. | Outline hierarchy can be mapped from `PackageRecord.parents`. |
| Page labels | `set_page_label` and reader labels exist; probe showed labels are lost by `append` and must be set explicitly per merged section. | `get_page_label` exists; probe labels were lost on imported output. | Not applicable. | No historical page-label evidence found. |
| Metadata | Metadata readable/writable; probe showed `append` changed metadata to pypdf producer, so combined metadata must be set explicitly. | Metadata can be read; imported output retained some source metadata and producer changed. | Not applicable. | No combined-document metadata specification found. |
| Encrypted PDFs | Encryption detection and decryption APIs exist; reading pages without decryption raises `FileNotDecryptedError`. Existing policy is to skip encrypted PDFs. | Can read some encrypted files only with handling; existing policy is skip. | No. | `pdf_search.inspect_pdf_structure` detects encryption/readability. |
| PDF forms | `append` retained `/AcroForm` and widget annotations in probe; `excluded_fields`, reattachment, and removal APIs exist, but forms must be explicitly stripped to meet historical omission policy. | Import retained widgets in probe; form editing is not a safe sanitization path. | No. | `pdf_search`/`pdf_structural_data` inspect forms; no sanitizer exists. |
| Embedded attachments | `append` did not preserve a source attachment in probe; `add_attachment` exists if a future policy requires copying. | Attachment copy APIs exist, but `import_pages` did not carry them in probe. | No. | No combined attachment policy or sanitizer exists. |
| Annotations and redaction handling | Annotation dictionaries are inspectable; probe confirmed URI, local link, widget, and `/Redact` annotations survive merge and must be filtered. | Annotation APIs exist; redaction detection would still be needed. | No. | No combined sanitizer exists. |
| Mixed formats / previews | No text/HTML layout or rendering engine; can assemble generated PDF pages. | Can create simple text pages with raw text objects and Unicode fonts (used by `report_export`); no HTML/office layout. | Converts DOCX bytes to high-fidelity PDF via `dxpdf.convert`; existing `docx_renderer` worker wraps this with timeout/cache. | `non_ectd_content` extracts previews/text; `_xml_preview` builds XML summaries; no general HTML-to-PDF renderer. |
| HTML preview rendering | No. | No. | No. | PySide6 `QTextDocument`/`QPdfWriter` exists, but a quick offscreen probe produced a PDF with a link annotation and no text extractable by pypdf; it is untested for searchable text, bookmarks, and fonts and is not currently used for PDF generation. |

### Capability conclusions and gaps

- **pypdf** is the strongest existing tool for the final merge, hierarchical
  bookmarks, page labels, metadata, and local-link remapping. It cannot render
  preview content and does not sanitize automatically; probe evidence shows
  forms, external links, redaction annotations, and widgets survive merge.
- **pypdfium2** is suitable for creating simple preview/cover/TOC text pages
  and for read-only validation/rendering. It is not suitable as the primary
  merger because page import dropped bookmarks and page labels in the probe.
- **mtdxpdf/dxpdf** can convert DOCX to PDF and is already an existing runtime
  dependency, but it covers only DOCX. Using it would change historical
  preview behavior, require its own sanitization/error/limit handling, and
  depends on unresolved Rust/Skia notice and SBOM work already identified in
  runtime provenance documentation.
- **Main gaps:** There is no production PDF assembler/bookmark/link sanitizer,
  no general HTML-preview-to-PDF converter using existing dependencies, no
  Combined PDF generator tests, and no approved policy for page labels,
  metadata, attachment omission, partial-success thresholds, or preview
  fidelity. Restoring the feature requires new code, not merely reconnecting an
  existing generator.

## 4. Source integrity and safety requirements

Any future restoration must satisfy all of the following:

1. Read source files read-only through `local_path`/`checked_file`; never
   modify, rename, or delete an input. Verify byte and modification-time
   integrity in tests.
2. Write only to the user-selected destination outside protected source/export
   roots. Continue using `atomic_export`; support existing file-target staging,
   cancellation cleanup, and no final partial file.
3. Detect destination aliases/reparse points through `export_destination` and
   require explicit overwrite confirmation (native save dialog and any
   programmatic path).
4. Validate input size/page/text limits through existing limits. Reject or skip
   unreadable, missing, zero-byte, encrypted, and unsupported files with clear
   warnings. Do not silently omit failed records.
5. Skip PDFs containing unapplied redaction annotations. Do not copy or reveal
   redacted content by removing annotations.
6. Strip PDF annotations, form fields/widgets, JavaScript/action dictionaries,
   non-local links, and external bookmark actions according to policy. Preserve
   only validated local page links and local bookmark destinations. State and
   enforce an attachment policy before implementation (default recommendation:
   omit and report).
7. De-duplicate selected paths case-insensitively after resolution, preserve
   selection order, and reject stale/unsafe/unavailable paths without reading
   outside allowed roots.
8. Process one source at a time, bound output memory (existing 512 MiB
   in-memory limit), validate the assembled PDF before committing it, and fail
   or warn explicitly when all records fail or only some records succeed.
9. Cancel by killing the worker, aborting the staging transaction, and removing
   temporary output. Apply existing worker resource limits if the worker is
   restored.
10. Report conversion notices for previews and skipped/omitted PDF content so
    the output cannot be mistaken for a faithful or complete copy.

## 5. User workflow assessment

- Users select records/folders/search groups from the Navigator or search
  results, with Ctrl/Shift selection. Selection is converted into ordered
  `PackageRecord` items; hidden and display-disabled content is excluded and
  duplicates are removed.
- Users cannot reorder items in the existing dialog. Order follows the visible
  tree/search order. Reordering is not a historical feature in preserved code.
- The dialog offers three output modes: open in URV in memory, save PDF, or
  save and open in URV. Save uses a PDF file dialog with the default name
  `combined-review-package.pdf` and protected atomic export.
- Progress is shown per processed record; Cancel is available while the worker
  runs and kills the worker/cleans staging. Errors appear as warning dialogs;
  conversion/skip notices appear on success.
- Results open only inside URV as a `Combined Review Package` tab when
  requested. Opening a saved file in an external application is not automatic.
- The existing dialog, viewer, selection, worker wrapper, and menu entry points
  can be reused. Until restoration is approved, the action must remain clearly
  labeled unavailable and the worker must continue returning the explicit
  unavailable error. No UI changes were made in this assessment.

## 6. Restoration options

### Option A — Restore complete historical Combined PDF functionality

- **Technical feasibility:** Feasible with existing dependencies, but requires
  building a new generator from scratch. Use pypdf for page merging, outline
  hierarchy, local-link remapping/sanitization, page labels, and metadata;
  generate PDF preview/cover/TOC pages with pypdfium2 text drawing and/or
  `dxpdf` for DOCX; implement all documented preview formats and PDF
  sanitization. The historical implementation is absent from Git.
- **Required changes:** New `combined_pdf.create_combined_pdf` and supporting
  modules/helpers; connect `_create_combined_pdf` to
  `_create_combined_pdf_enabled`; route `--combined-pdf-worker` to
  `combined_pdf_worker` and apply worker limits; update action labels/status
  and documentation; add comprehensive tests and packaging/licensing notes.
- **Dependencies:** No new runtime dependency. Uses existing pypdf,
  pypdfium2, mtdxpdf/dxpdf (only if high-fidelity DOCX conversion is approved),
  openpyxl, defusedxml, PySide6, and URV preview helpers.
- **Functional limitations:** pypdf does not render HTML/office previews;
  previews remain approximations. Forms/annotations/external links must be
  actively removed. Page labels, metadata, attachments, and exact cover/TOC
  details must be specified. Native Windows packaged behavior and password
  handling require validation. `mtdxpdf` has MIT package metadata but unresolved
  Rust/Skia third-party notices.
- **Regression risks:** Medium for new code paths and worker dispatch; low
  impact on existing viewer if isolated, but worker resource limits,
  cancellation, and packaging changes can affect other workflows. Mis-skipping
  or leaking redacted/active content is the highest security risk.
- **Testing requirements:** Synthetic mixed-format documents; PDF merge with
  annotations/forms/links/bookmarks/redactions/encryption/attachments;
  duplicate/ordering/error/cancellation/memory/staging tests; content
  verification; source immutability; UI offscreen tests; worker subprocess
  tests; focused R1-R6.5 regressions; native Windows interactive/packaged
  checks.
- **Packaging implications:** Modules are already listed, but worker dispatch
  and resource restrictions need updates; verify mtdxpdf/Rust/Skia licenses and
  notices; include pypdf/pypdfium2 notices already present; rebuild/verify
  packaged worker entry point.
- **Maintenance considerations:** New PDF writer/sanitizer becomes a
  security-sensitive maintenance area. Keep it isolated, bounded, and covered
  by regression tests. Avoid reviving PyMuPDF code.

### Option B — Reduced restoration: PDF merge and navigation first

- **Technical feasibility:** High for a deliberately reduced scope. Use pypdf
  for page merging, hierarchical bookmarks, local page-link remapping,
  sanitization, page labels, and metadata; use pypdfium2 text generation for
  simple cover/TOC pages. Defer mixed-format record conversion.
- **Required changes:** New generator supporting original PDFs plus optional
  simple cover/TOC; skip non-PDF and unsupported records with explicit warnings
  (or restrict selection before generation); connect worker and UI action;
  adjust dialog/action text to state the reduced scope; add tests for the
  supported subset and safety rules.
- **Dependencies:** Existing pypdf and pypdfium2 only; no mtdxpdf needed for
  the initial subset.
- **Functional limitations:** No DOCX/email/Excel/XML preview pages in the
  initial release; WYSIWYG/styled cover and TOC are deferred; advanced page
  labels/attachment metadata remain simplified; users expecting the historical
  full feature see a clearly reduced feature.
- **Regression risks:** Medium; smaller than Option A, but still introduces a
  new PDF merger/sanitizer and enables a previously disabled UI path. Scope
  messaging must prevent misleading output.
- **Testing requirements:** Full PDF merge/bookmark/link/security testing,
  cover/TOC navigation, warning/skip behavior, cancellation/progress, output
  staging/overwrite, source integrity, focused regressions, offscreen Qt and
  native packaged acceptance.
- **Packaging implications:** Existing module names and pypdf/pypdfium2
  notices; no new dependency; worker dispatch/limit change still required;
  update labels and docs.
- **Maintenance considerations:** Lower initial scope and fewer format
  adapters; leaves a defined later path to add preview formats and optional
  high-fidelity DOCX conversion.

### Option C — Keep Combined PDF disabled for Beta 0.4

- **Technical feasibility:** Immediate; current explicit disable path is
  already consistent between UI and worker and preserves source integrity.
- **Required changes:** None to production code. Only record assessment and
  keep the unavailable label/error. Optionally clarify release notes and
  known limitations during R7/R8.
- **Dependencies:** None new.
- **Functional limitations:** Users do not have Combined PDF generation in
  Beta 0.4; feature remains documented as temporarily unavailable. No combined
  review-package workflow is available until a future release.
- **Regression risks:** Lowest; no new PDF writer, sanitizer, worker behavior,
  UI path, or packaging risk in the Beta 0.4 release.
- **Testing requirements:** Keep the existing unavailability UI/worker test
  passing; rerun focused regression suites after R7/R8 documentation/packaging
  work. No generator tests required until restoration is approved.
- **Packaging implications:** None beyond keeping existing unavailable worker
  and module lists consistent; R7/R8 still own general license/notice work.
- **Maintenance considerations:** Preserves preserved UI/worker code and
  avoids maintenance burden while allowing a later gated Option B/A
  implementation.

## 7. Risks and limitations

- **Security:** A new generator must sanitize active content, annotations,
  forms, external links, redaction annotations, and attachments. The probes
  confirmed pypdf merge preserves forms, widgets, URI links, and redactions by
  default. A leak or omission mistake is more serious than a missing feature.
- **Historical uncertainty:** The original PyMuPDF generator is absent from
  available history. Page labels, metadata, attachments, overwrite behavior,
  and exact cover/TOC layout are documented only partially or not at all.
- **Mixed-format conversion:** Existing dependencies do not provide a general
  HTML-to-PDF renderer. pypdfium2 creates simple text pages; `dxpdf` handles
  only DOCX; Qt `QTextDocument`/`QPdfWriter` is unvalidated for searchable text
  and bookmarks. Full mixed-format restoration needs substantial new code.
- **Licensing/packaging:** pypdf is BSD-3-Clause and pypdfium2 is
  BSD-3-Clause/Apache-2.0 with dependency notices already collected. mtdxpdf
  is MIT at package level, but runtime provenance documentation records
  unresolved Rust/Skia source, SBOM, and notice work. Enabling high-fidelity
  DOCX conversion increases this exposure.
- **Release schedule:** Option A has the highest risk of delaying Beta 0.4 and
  distracting from R7/R8 documentation, packaging, and release validation.
  Option B has moderate schedule risk. Option C has no schedule risk but
  leaves a user-facing capability unavailable.
- **Validation:** Offscreen Qt tests are necessary but not sufficient for
  native Windows save dialogs, packaged workers, fonts, or cancellation
  behavior. Full acceptance requires packaged-runtime checks.

## 8. Recommended approach

**Recommend Option C for Beta 0.4:** keep Combined PDF disabled for Beta 0.4,
preserve the existing explicit unavailable behavior, and restore it in a
separately authorized implementation phase after the release. Beta 0.4 should
not be delayed for a new PDF assembler/sanitizer and mixed-format conversion
pipeline that has no generator tests and depends on unresolved historical and
security details.

If Combined PDF is a release-blocking requirement for Beta 0.4, the recommended
fallback is **Option B with an explicit PDF-only scope** (original PDFs plus
navigation/bookmarks and clearly labeled limitations), not Option A. Option A
should be planned only after Option B's merge/sanitization/navigation core is
implemented and validated, then extended with preview formats and optional
DOCX conversion.

Reasoning: R0-R6.5 recovery is validated but has only 4 known pre-existing test
issues and no Combined PDF generator coverage; source preservation and
redaction/active-content handling are safety-critical; existing PDF
dependencies can merge PDFs and create bookmarks/links/labels, but do not
supply a complete historical mixed-format renderer; and Beta 0.4 has R7/R8
work remaining. The current unavailable UI/worker behavior is already safe and
truthful.

## 9. Proposed acceptance criteria for a future restoration

Before any option is marked implemented or validated:

1. Public records, options, worker JSON protocol, viewer, dialog, selection
   ordering, and menu entry points match the approved scope or are explicitly
   updated with approval.
2. Source PDFs and all input records remain byte/mtime unchanged.
3. Only the user-selected output location is written; protected source roots
   are rejected; staging cleanup works on error/cancel; overwrite behavior is
   confirmed.
4. Duplicate selections resolve once and preserve approved order; hidden and
   disabled records stay excluded.
5. Valid PDFs merge without rasterization; local page links and local bookmark
   destinations/positions are remapped and work; outline hierarchy is
   preserved; page labels are applied according to the approved policy.
6. Annotations, interactive fields/widgets, JavaScript/actions, non-local
   links, external bookmark actions, and attachments follow the approved omit
   and report policy; PDFs with redaction annotations are skipped; encrypted,
   corrupt, missing, and unsupported records are skipped with explicit warnings.
7. Mixed formats follow the approved scope (Option B may skip them, Option A
   must render approved preview types) and show preview notices where
   applicable.
8. All records failing produces a clear failure and no output; partial success
   produces a valid package only with explicit warnings; in-memory output
   respects the 512 MiB limit and input limits remain enforced.
9. Worker progress, complete, and error messages work; cancellation kills the
   worker and removes staging; worker resource limits apply; source changes
   during generation are handled explicitly.
10. Tests cover merge/navigation/security/sanitization/redaction/encryption/
    duplicate/order/partial failure/cancellation/output/memory/source integrity,
    plus focused R1-R6.5 regressions and native Windows packaged checks.
11. Docs, UI labels, packaging module lists, and licenses/notices are updated;
    no PyMuPDF or new dependency is introduced without authorization.
12. R6.6 is marked `VALIDATED` only after test evidence; R6 is not marked
    complete until Michael approves the disposition.

## 10. Decision and remaining decisions requiring authorization

### Approved decision

1. **Beta 0.4 disposition:** Michael approved **Option C** on 2026-12-26:
   keep Combined PDF disabled for Beta 0.4 and defer restoration. R6.6 is
   `DEFERRED`, remains unvalidated, and Combined PDF remains unavailable. No
   production code, tests, UI, packaging, or documentation outside the two
   R6.6 recovery documents was changed. R7 was not started automatically.

### Decisions deferred until a future restoration is authorized

2. **Restoration scope:** choose Option B (PDF-only reduced restoration) or
   Option A (complete historical restoration); confirm supported input and
   preview scope; if previews are included, decide whether DOCX uses URV
   previews or `mtdxpdf`/`dxpdf` high-fidelity conversion.
3. **PDF policy:** confirm page-label style, metadata, outline hierarchy,
   attachment omission, redaction detection expectation, and whether every
   encrypted PDF is skipped.
4. **Partial failure policy:** decide whether a package with skipped records is
   accepted with warnings whenever at least one record succeeds, and whether
   any all-failed or changed-source condition must fail hard.
5. **Licensing/packaging:** approve the notice/SBOM work needed for mtdxpdf
   Rust/Skia and confirm pypdf/pypdfium2 notices before enabling new features.
6. **UI/docs:** R7/R8 should continue to describe Combined PDF as temporarily
   unavailable and keep the disabled action/worker behavior for Beta 0.4. Any
   later restoration must authorize UI label and documentation changes in that
   implementation phase.
7. **Sequencing:** R7/R8 are not started or authorized by the Option C approval.
   A future combined-PDF restoration requires a new authorization before any
   implementation begins.

Under the approved Option C, Combined PDF remains unavailable and no
implementation work may start without new authorization.
