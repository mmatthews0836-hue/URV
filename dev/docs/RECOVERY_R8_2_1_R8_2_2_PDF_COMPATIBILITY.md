# URV Beta 0.4 - R8.2.1/R8.2.2 PDF Compatibility Recovery

Date: 2026-12-27

Baseline checkpoint: `a0cf882c823b9c9a6ac6cb0f807e485ab6f76e61` (preserved; no commit,
push, build, sign, publish, or version/packaging change in this work).

## 1. Confirmed preview root cause

The intermittent preview failure was reproduced as a temporary PDFium lock
contention bug, not an invalid PDF:

1. Selecting a document schedules `RecordMetadataTask`.
2. `RecordMetadataTask.run` calls `CorrespondenceService._read_source_event`,
   which uses PDFium while holding the process-wide `_PDFIUM_LOCK`.
3. `DocumentViewerPane.set_document` calls `_pdf_preview_info` and
   `inspect_pdf_structure` on the UI thread.
4. `_PdfiumStructureBackend.inspect` tried `_PDFIUM_LOCK.acquire(blocking=False)`
   and returned `reason="pdfium_busy"` when the metadata task held the lock.
5. The preview catch-all reported `Unable to determine whether this PDF can be
   previewed.` even though the PDF was valid and renderable.

This was reproduced deterministically with the lock held, and with the real
background metadata task plus viewer opening. The same preflight is used by the
contained-record/attachment preview path, so that path received the same retry
handling.

## 2. Preview correction

- Added a bounded asynchronous retry for `pdfium_busy` in local-file and
  contained PDF previews. Retry interval: 50 ms. Retry budget: 10 seconds.
  Retries use Qt timers, so the UI event loop is not blocked while waiting.
- A new document selection or pane reset cancels the previous pending retry
  through a token check. A stale retry cannot replace the current document.
- When the retry budget expires, the preview shows a busy-specific message
  instead of claiming the PDF is invalid or unsupported.
- Preview errors are now classified as temporary busy, password-protected,
  unsupported security scheme, damaged/unreadable, missing file, size/page
  limit, or other inspection failure. Logs contain only the reason/error type,
  not document contents.
- `_PDFIUM_LOCK` remains in use. File-size and page-count limits, security
  restrictions, structural validation, XFA handling, and source-file handling
  were preserved. The Qt invalid-file message no longer says "unsupported" for
  a genuine invalid file; it reports damaged or unreadable.
- `metadata_only=True` was investigated but not changed. In
  `CorrespondenceService._read_source_event`, `metadata_only` is currently
  discarded and extracted content contributes to application ID evidence,
  date evidence, event/source classification, and chronology. Skipping
  full-page text extraction would change metadata or chronology behavior, so it
  is recorded below as future work rather than applied here.

## 3. Text-selection investigation

The selection path was traced end to end:

- `QPdfDocument` (Qt PDF) supplies text and selection geometry through
  `getAllText`, `getSelection`, and `getSelectionAtIndex`; Qt PDF also renders
  the page.
- `SelectablePdfView` maps viewport mouse positions to PDF points through
  `pdf_position` and `_page_rectangles`, snaps endpoints with
  `_nearest_text_point`, builds selections in `_update_selection`, and paints
  the returned polygons scaled to the page rectangle.
- Zoom changes are reflected in `_page_rectangles`; rotated text and rotated
  pages were tested; embedded fonts were tested with a synthetic embedded
  Arial PDF; an invisible text layer was tested to represent an imperfect PDF
  text layer.
- Available local example PDFs were inspected read-only. Partial-selection
  bounds tracked the selected characters (including text in a local exported
  email PDF and a form PDF); no private document content was copied into the
  repository or reported.

Two application selection defects were demonstrated and repaired:

1. **Backward same-page selection lost the endpoint character.** Selecting
   right-to-left on one page passed the points to Qt in reverse order, which
   could exclude the final character. Same-page endpoints are now ordered by
   text position before calling `getSelection`.
2. **Line snapping could jump to a longer neighbouring line.** The nearest
   point was chosen by Euclidean distance to bounding rectangles. Releasing
   just past the end of a short line could choose a longer line below/above and
   highlight unintended text. The nearest point now prefers a line whose
   vertical band contains the pointer before falling back to distance.

The reported exported-email PDF was not available for direct reproduction in
this session. Synthetic exported-email layouts (headers, table rows, columns,
mixed font sizes, rotated text/page, zoom, multi-line, embedded font) produced
accurate per-line bounds. A PDF with an invisible/misplaced text layer still
highlights the PDF's text layer rather than visible artwork; that is a PDF
text-layer limitation, not an application geometry defect. OCR and a viewer
redesign were not introduced.

## 4. Search investigation

The search workflow was traced through `SearchTask`, `search_pdf`,
`PdfiumSearchBackend.search`, result aggregation, error collection, and result
navigation.

- `_serialized_pdfium` waits for `_PDFIUM_LOCK` with cancellation checks, so
  temporary lock contention in search is not treated as a permanent
  unsearchable result.
- The confirmed search defect was in `PdfiumSearchBackend.search`: any PDF with
  `FORMTYPE_ACRO_FORM` was rejected before text extraction with
  `fallback_reason="acro_form_compatibility"`, producing a search error and an
  unsearchable-document count even though PDFium can extract and search its
  text. Direct extraction on a local AcroForm example confirmed matches.
- `coordinate_mapping_unavailable` and `match_coordinate_count_mismatch`
  continue to raise an explicit search error rather than silently omitting
  locations or misclassifying the document. No fallback was reintroduced.
- Valid PDFs with no matches and image-only/blank PDFs return zero matches with
  no extraction error. Corrupted, encrypted, and missing PDFs remain visible in
  the search error list and are counted as documents that could not be
  searched. Metadata-only candidate hits do not duplicate content hits.

## 5. Confirmed defects

Confirmed and repaired:

1. Preview rejected valid PDFs with `pdfium_busy` during temporary metadata
   lock contention and displayed a generic invalid-preview message.
2. Preview errors did not distinguish busy/password/corruption/missing/limit
   causes (and the catch-all masked all inspection failures).
3. PDF search pre-emptively excluded standard AcroForm PDFs.
4. Same-page backward text selection could miss the endpoint character.
5. Text-selection snapping could jump from a short line to a longer neighbour
   when the pointer passed the line end.

Investigated, not an application defect, or intentionally deferred:

- No text-layer/visual mismatch defect was reproduced in available PDFs;
  imperfect text layers remain PDF-dependent and invisible text highlights its
  text layer.
- Coordinate-mapping search failures remain a documented limitation because no
  synthetic or available example demonstrated a safe location-preserving
  repair. Genuine failures remain visible.
- `metadata_only=True` full-text-extraction optimization is deferred to avoid
  changing correspondence metadata/classification/chronology behavior.

## 6. Files modified

Production:

- `dev/desktop_app.py`: asynchronous bounded preview retry, preview error
  classification, contained-PDF retry path, same-page selection ordering, and
  line-band snapping.
- `dev/pdf_search.py`: removed the pre-emptive AcroForm rejection so PDFium
  extracts and searches AcroForm text.

Tests and documentation:

- `dev/test_pdf_compatibility_r82.py` (new): focused R8.2.1/R8.2.2 tests.
- `dev/docs/RECOVERY_R8_2_1_R8_2_2_PDF_COMPATIBILITY.md` (new): this report.
- `dev/docs/RECOVERY_PLAN_R1_R8.md`: follow-up phase rows/status added.
- `dev/docs/KNOWN_LIMITATIONS.md`: removed the fixed standard-AcroForm search
  limitation statement while retaining the coordinate-mapping limitation.

No application version, packaging, build/sign/publish files, dependencies, or
real regulatory source documents were changed. The pre-existing working-tree
deletion `dev/_PRODUCT_VISION_AND_LOG.txt` was left untouched.

## 7. Tests added

`dev/test_pdf_compatibility_r82.py` adds 27 focused tests using synthetic PDFs
and isolated temporary settings:

- Preview compatibility (12): lock available; real `RecordMetadataTask`
  holding lock; cached/free and contended metadata paths; repeated rapid
  selection; multiple background tasks; bounded busy timeout; event-loop
  responsiveness; contained PDF busy retry; corrupted, encrypted, missing
  classification; page-count and file-size limits; source preservation.
- Search compatibility (10): searchable multi-page PDF; AcroForm PDF alongside
  other documents; no-match and image-only not errors; corrupt/encrypted/missing
  visible error counts; temporary lock contention; metadata-extraction lock
  contention; concurrent PDF opening; metadata/content overlap; repeated
  searches and index refresh; result navigation/counts.
- Selection compatibility (5): ordinary forward/backward/multiline/zoom;
  short-line endpoint snapping regression; exported-email layout, columns,
  font sizes, rotated text; rotated page and embedded font; imperfect
  invisible text layer and source preservation.

## 8. Test results

Environment: Windows, `QT_QPA_PLATFORM=offscreen`, existing `dev/.venv`
(Python 3.15.2, PySide6 6.12.0, pypdfium2 5.16.0, pypdf 7.3.1). No new
dependencies were installed.

- Static checks: `cd dev && .venv/Scripts/python.exe -B static_checks.py` ->
  PASS (166 Python files, 0 syntax errors, 0 undefined names, worker flags
  consistent), exit 0.
- New focused tests: `python -B -m unittest -v test_pdf_compatibility_r82` ->
  27 passed, 0 failed, exit 0.
- Bounded cross-feature regression set (each file run separately with a
  120-second bound, synthetic/isolated tests): 21 files, 345 tests ran,
  344 passed, 1 skipped, 0 failed. Files: `test_pdf_restoration` (11),
  `test_document_lifecycle` (7), `test_document_viewer_dock` (46),
  `test_core_workflows_r5` (8), `test_record_links` (43),
  `test_pdf_linked_navigation_r65` (10, 1 skipped), `test_indexed_pdf_inspection`
  (12), `test_pdf_comparison` (17), `test_correspondence_scanning` (10),
  `test_indexed_estar_chronology` (10), `test_published_output_r64` (18),
  `test_report_export` (18), `test_product_relevance` (8),
  `test_security_boundaries` (31), `test_leafy` (14),
  `test_product_relevance_r63` (11), `test_study_tagging` (19),
  `test_email_records` (5), `test_spl` (13), `test_xport` (19),
  `test_application_summary` (15).
- After the final contained-preview change, reran the new file plus
  `test_core_workflows_r5`, `test_document_viewer_dock`,
  `test_document_lifecycle`, and `test_security_boundaries`: all passed
  (27 + 8 + 46 + 7 + 31).
- Read-only check on a local AcroForm example after the fix:
  `search_pdf` returned 31 located matches across 11 pages with
  `extracted_form=False` (no error).
- No failures required classification as new regression, pre-existing failure,
  or unresolved defect in this bounded run. The full cross-project suite was not
  rerun; native interactive Windows validation remains outstanding.

## 9. Remaining limitations

- `CorrespondenceService._read_source_event(metadata_only=True)` still performs
  the existing full document access; a future narrow optimization must preserve
  application ID evidence, event/date classification, and chronology and add
  targeted tests/measurements before it is enabled.
- PDF search still reports an explicit error when PDFium cannot map searchable
  matches to coordinates (`coordinate_mapping_unavailable` or count mismatch).
  No fallback was reintroduced; genuine failures remain visible.
- Image-only PDFs have no text layer and return zero matches without OCR;
  OCR is not planned in this phase.
- XFA search continues to use the existing extracted-form text path; dynamic
  form rendering remains unsupported in the viewer.
- Text selection follows the PDF's text layer. PDFs whose visible artwork and
  text layer do not coincide (for example invisible/imperfect OCR layers) will
  highlight the text layer, not the artwork. Native validation should use the
  specific exported-email PDF reported by Michael to confirm whether its text
  layer is normal.
- Preview detection of temporary busy is bounded at 10 seconds; a sustained
  lock hold beyond that shows a busy message and requires reopening the
  document. The viewer does not block during the wait.

## 10. Native Windows validation requirements

Offscreen automated tests do not prove native Windows interaction behavior.
Before release, perform native Windows manual checks:

1. Select multiple valid PDFs rapidly while record metadata is loading; confirm
   they open without `Unable to determine whether this PDF can be previewed.`
2. Leave a large PDF metadata extraction running and open another PDF; confirm
   the UI remains responsive and the preview loads after contention clears.
3. Confirm corrupted, password-protected, missing, and oversized PDFs show
   distinct user messages and never claim a temporary busy PDF is unsupported.
4. Select text forward and backward, across lines and columns, at multiple zoom
   levels and on rotated pages; confirm highlights follow displayed text.
5. Open the specific exported-email PDF that showed a large rectangular
   highlight, select representative words/lines, and record whether the text
   layer itself is misplaced or the selection geometry is still wrong.
6. Search an application containing standard AcroForm PDFs; confirm no
   AcroForm document is counted as unsearchable when PDFium can read its text,
   and confirm genuinely corrupt/encrypted/missing PDFs remain counted.
7. Reopen repeated searches and navigate each hit to the correct document/page;
   verify source files remain unchanged.

## 11. R8.3 readiness assessment

R8.2.1 is `VALIDATED` for the preview lock-contention repair, bounded async
retry, error classification, and focused/regression tests. R8.2.2 is
`VALIDATED` for the AcroForm search repair, confirmed selection geometry
repairs, selection investigation, and search/selection regression tests, with
remaining limitations documented above. R8.3 has not started. R8.3 can begin
safely from a source-change perspective after Michael's explicit authorization,
subject to the native Windows validation requirements above and the existing
licensing/release gates in `ThirdPartyLicenses/README.txt`; no commit, push,
build, sign, or publish was performed here.
