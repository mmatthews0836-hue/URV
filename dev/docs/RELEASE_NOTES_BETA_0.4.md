# URV Beta 0.4 Release Notes

Status: **prepared for source-side review; Beta 0.4 has not been built, signed, released, or distributed.** These notes describe the current source tree after recovery phases R0-R7 and release-preparation phases R8.1 and R8.2. No executable exists for Beta 0.4 and packaged-runtime validation has not passed. Validation evidence below is from offscreen Qt tests and source-side checks on synthetic data with isolated settings.

Version identifiers for this source:
- Display version: **Beta 0.4**
- Numeric version: **0.4.0**
- Windows file/product version metadata: **0.4.0.0**
- Application version constant: `URV_VERSION = "0.4"`

## 1. Beta 0.4 overview

Beta 0.4 is the first recovery release prepared after URV's PDF backend migration. It restores the core review workflows that depended on the removed PDF backend and validates the optional PDF features that remain available, while preserving local user settings, source records, storage formats, and the existing review-only behavior. The recovery evidence covers R0-R5, R6.1-R6.5, and R7; R6.6 (Combined PDF) is deliberately deferred and remains unavailable. This is a source-preparation document, not a release announcement.

## 2. PyMuPDF removal

- **Defect correction / dependency change:** PyMuPDF/MuPDF is removed from the production PDF stack. No PyMuPDF package, import, or packaging/dependency reference remains in the current source or Windows dependency locks; static checks verify that packaging and dependency files contain no `pymupdf`/`fitz` references.
- PDF viewing and inspection now use Qt PDF, `pypdfium2` (PDFium), and `pypdf`. DOCX rendering uses the existing optional `mtdxpdf` (`dxpdf`) dependency. ReadStat was already excluded from new builds.
- No new runtime dependency was introduced during recovery. Historical release notes and Alpha 0.2 documentation are preserved as historical records and are not current installation instructions.

## 3. Current PDF dependencies

| Component | Locked version | Purpose |
| --- | --- | --- |
| `PySide6_Essentials`, `shiboken6` | 6.12.0 | Qt desktop shell, document UI, PDF viewing widgets |
| `PySide6_Pdf` | 6.12.0.140 | Qt PDF bindings for PDF rendering and navigation |
| `pypdfium2` | 5.16.0 | PDFium rendering/search and selected PDF text/forms inspection |
| `pypdf` | 7.3.1 | PDF form/field inspection and encrypted-object support used by PDF helpers |
| `cryptography` | 51.0.1 | PDF AES decryption backend used by `pypdf` |
| `cffi`, `pycparser` | 2.1.1, 3.12 | Supporting runtime dependencies |
| `mtdxpdf` (`dxpdf`) | 0.4.0 | Optional DOCX-to-PDF rendering; fallback remains available if unavailable |
| `openpyxl`, `et-xmlfile`, `defusedxml`, `olefile` | 3.1.5, 2.0.0, 0.7.1, 0.47 | Workbook, XML/OLE parsing and export support |
| Python runtime | CPython 3.15.2 x64 | Windows runtime and standard library (with OpenSSL 3.5.9 and SQLite 3.53.4) |

Licensing materials and unresolved notice questions for these components are described in `ThirdPartyLicenses/README.txt` and section 16.

## 4. Core functionality recovered

- **Restored product initialization (R1):** product cover-letter initialization works again for PDF, text, and DOCX cover letters. Existing saved Product Name/Product ID settings and registered product data remain compatible; no settings migration was required. **Defect correction:** `_cover_text` now reads only the first five PDF cover pages instead of all pages.
- **Restored indexed PDF inspection (R2):** indexed PDFs are inspected through the PDFium-based worker for loading and eSTAR detection, with cache invalidation and source-preserving behavior. **Defect correction:** a failed or malformed inspection result is recorded and reported without aborting ordinary eCTD loading.
- **Restored indexed eSTAR chronology (R3):** indexed eSTAR events integrate into chronology with ordering, metadata, source references, cache reuse, and sequence association. **Defect correction:** indexed eSTAR event records now populate `associated_sequence` so chronology history and reports can associate them with their originating sequence.
- **Restored non-eCTD scanning (R4):** correspondence and non-eCTD records are extracted and classified through the shared PDFium/pypdf, Office, text, email/MSG, and SPL/ICSR paths. Per-file failures remain isolated; sources are unchanged. No production change was required in R4.
- **Core workflow validation (R5):** startup, settings recovery, product creation/reopen, multi-sequence eCTD with eSTAR chronology, document viewing, and search/indexing were validated together with synthetic data. **Defect correction:** document-open indexing previously raised "PDF indexing is unavailable" from a leftover stub; the existing SearchTask index path now runs (document indexing and search restoration are described in section 6).
- Existing DMS connector functionality, read-only source handling, workspace persistence, and local review metadata remain preserved.

## 5. PDF functionality validated

- PDF rendering, page navigation, bookmarks, selectable/copyable text, internal links, and document search use Qt PDF and `pypdfium2`.
- Indexed PDF inspection detects readable, non-eSTAR, eSTAR, encrypted, corrupt, empty, zero-byte, missing, and multi-page files within existing size/page limits. Source PDFs remain byte-for-byte unchanged in the tests.
- Qt PDF and `pypdfium2` inspection paths were exercised through worker subprocess and offscreen UI tests. **Validation scope:** offscreen source tests only; native Windows interactive rendering, packaged native PDF libraries, and clean-machine behavior remain unverified.
- Scanned/image-only PDFs do not gain OCR. XFA forms are readable through stored datasets/extracted form view, but dynamic XFA layout remains external-viewer territory.

## 6. Search and indexing restoration

- **Defect correction:** opening or activating a supported document could raise `RuntimeError("PDF indexing is unavailable.")` because `_launch_search_task` retained a disabled stub for `mode == "index"`. The stub was removed in R5; the existing `SearchTask` index path now uses valid search generations and PDFium/bounded text extraction.
- Opening text and PDF documents now finishes indexing and populates document text for Current Document search; searches distinguish PDF content from metadata.
- Search scopes retain Current Document, Current Sequence, Current Application, and All Loaded Applications behavior. Unsupported formats, image-only or unreadable PDFs, and unreadable files remain explicit limitations.
- Source-side worker and offscreen UI coverage exist; packaged search-worker behavior under the windowed bootloader has not been run because no executable was built.

## 7. Product initialization improvements

- New product and existing product loading were validated with isolated `QSettings` and synthetic cover letters.
- Cover-letter `Product Name:` detection supports PDF, text, and DOCX, with placeholder/empty/missing handling and fallback to the application number or `Unknown Product` as documented. Legacy Product ID/Product Name settings remain readable and preserved.
- PDF cover-letter reading is bounded to the first five pages. Unreadable cover letters fall back without modifying sources.
- No data migration was performed for the version change.

## 8. eCTD and eSTAR improvements

- **Restored/validated:** indexed PDF inspection for eCTD loading, eSTAR detection caching and invalidation, indexed eSTAR chronology events, embedded-file navigation, and sequence association.
- **Defect corrections:** inspection failures no longer abort eCTD loading; indexed eSTAR events now carry their sequence association; background parsing dialogs use the real inspection worker and report errors without blocking ordinary chronology.
- Existing eCTD v3.2/v4 browsing, chronology/current-view behavior for supported v3 content, lifecycle operations, FDA regional parsing, and eCTD 4.0 initial browsing remain available as documented. eCTD 4.0 lifecycle-derived views, non-US regional metadata, and formal validation remain outside scope.
- Native Windows dialog timing and packaged worker behavior remain unverified; background inspection has no explicit user cancellation or overall timeout beyond worker failure handling and limits.

## 9. Non-eCTD correspondence validation

- **Validated (no production changes):** PDF, DOCX, text/CSV/HTML/Markdown, XML, email (`EML`/`MSG`), SPL, ICSR, folders, nested folders, unusual file names, encrypted/corrupt/empty/unsupported files, and eSTAR files were exercised through the shared correspondence extraction path.
- Classification, date fallbacks, application-ID evidence, event titles, email attachment children, and sequence association follow existing behavior. Failures remain per-file and visible in tooltips/details/report warnings; one failed file does not stop other records.
- Source snapshots remained unchanged across scanning, cache refresh, chronology, and navigation. Legacy embedded DOC/MSG preview limits and no-OCR PDF limits remain.
- Native Windows interactive use and packaged runtime behavior remain unverified.

## 10. PDF comparison capabilities and limitations

- **Validated (no production changes):** `Compare PDF Versions...` / `Compare PDFs` extracts paragraphs with PDFium and compares normalized text, reporting added, removed, modified, and unchanged sections with old/new page numbers and approximate headings.
- Worker subprocess execution, request/response JSON, structured errors, cancellation/timeout handling, read-only report search, and protected TXT/HTML exports were validated.
- **Limitations:** comparison is extractable text only; it does not detect visual/layout differences, images, metadata-only changes, forms without extractable text, or scanned pages (no OCR). Limits include 4 MiB extracted text and 10,000 sections per PDF, 10,000 pages, existing file limits, and 120-second worker wall/60-second CPU/1-GiB limits. Reordered pages can be classified heuristically; users must review original PDFs.

## 11. PDF report export improvements

- **Defect corrections:**
  - Unicode text outside the Helvetica WinAnsi range is preserved by falling back to available system Unicode TrueType fonts (with CJK and non-CJK fallback chains); text that fits Windows-1252 keeps the existing Helvetica appearance.
  - Lines wrap using measured glyph widths instead of a fixed character count, keeping content inside the page margin; control characters and embedded newlines are normalized.
  - Regulatory report display no longer raises `IndexError` when both User Notes and Application Number columns are present (7-column report dialog).
- PDF export remains available for the Regulatory Submissions Report, Record Date Report, and Study Inventory Report with simple text/pipe layout, atomic protected export, and source preservation.
- **Limitations:** no table grids, repeating headers, page headers/footers, page numbers, or PDF metadata; no export cancellation. Unicode rendering depends on OS fonts; URV does not bundle general document fonts, and characters missing from the selected font may not render. Packaged/clean-machine font behavior is unverified.

## 12. Product Relevance Review

- **Validated; defect correction:** conservative line-oriented checks for explicit `Product Name:` and `Application Number:`/`Application No.`/`Application #` fields use PDFium for PDFs and bounded text extraction for other formats; aliases/dismissals persist locally and results remain advisory.
- The worker now rejects malformed request shapes (for example string-valued record/name lists) with structured errors and exit code 1 instead of processing them silently.
- **Limitations:** not semantic/AI relevance assessment, no OCR, line-oriented/Markup text may be unassessable, findings are session-local and must be rerun after refresh/identity changes; no per-record cancel action; packaged worker behavior unverified.

## 13. Published Output Check

- **Validated; defect correction:** read-only review of one US FDA eCTD 3.2/3.2.2-compatible sequence, including index/regional metadata, referenced-document inventory, cover-letter/form candidate identification, and PDF signature/form inspection using `pypdfium2` and `pypdf`.
- PDF signature/form handling now inherits parent `/V` values through `/Kids` widget fields and treats `/V null` as absent, fixing "Unsigned" and "Apparently Signed" misclassification for those cases.
- **Limitations:** this is an advisory review aid, not formal validation. Only indexed within-sequence references are inventoried; eCTD 4.0, other regions, DTD/schema validation, controlled terminology, OCR, annotation/attachment inspection, cryptographic/certificate trust, and wet-ink signature detection are not performed. Results are session-only and have no export action. Packaged behavior unverified.

## 14. PDF linked-record navigation

- **Validated; defect corrections:** internal PDF links/named destinations and local GoToR links to repository PDFs navigate with page validation and history. Corrections reject missing destinations, reject fractional/boolean/string/negative/out-of-range destinations, wrap corrupt/encrypted target errors into clear link errors, resolve ambiguous same-target click candidates safely, and preserve a ready source PDF view when link validation fails.
- **Limitations:** remote named destinations, URI links, Launch actions, password prompt/unlocking, non-PDF targets, paths outside the repository boundary, and unsafe/reparse-point escapes are rejected or unsupported. A Windows symlink-creation privilege test is skipped in this environment; a simulated reparse-point escape is covered. Native Windows clicking and packaged behavior unverified.

## 15. Test coverage summary

- **R7 source baseline (2026-12-26):** 59 test files; **747 collected/started**; **741 passed**, **0 failed**, **0 errors**, **6 skipped**, **0 timed out**; sum of per-file subprocess times **583.4 s** with a 240-second timeout per file. Source `--release-smoke` passed **15/15** checks, including the expected unavailable/deferred Combined PDF response. `static_checks.py` passed with 49/49 required production modules and 8 consistent worker flags.
- **R8.1/R8.2 source-side validation (2026-12-26):** bounded 59-file suite ran **750 tests** (747 + 3 new R8 tests): **743 passed, 0 failures, 1 error, 6 skipped, 0 timeouts**; sum of per-file times **586 s**. The single error was the pre-existing same-process concurrency test `test_identity_registry.py::test_concurrent_creation_does_not_duplicate_or_lose_entries` (isolated reruns: 2 pass, 1 fail); `test_reports.py` reported 16 tests OK but its timeout-wrapped process exited 127 at interpreter shutdown (direct rerun exit 0). Both are unrelated to R8 edits and are recorded in `dev/docs/RECOVERY_R8_1_R8_2_REPORT.md`; no R8 version, packaging, license, static-check, or release-smoke test failed. `test_release_build.py` ran 25 tests (22 passed, 3 build-tool skips); `test_document_viewer_dock.py` passed 46/46. `static_checks.py` passed with 165 Python files, 49/49 required production modules, 8 consistent worker flags, version metadata 0.4/0.4.0, and 33 required license paths; source `--release-smoke` passed 15/15 checks. No executable was built.
- **Coverage scope:** synthetic fixtures, isolated settings, offscreen Qt, source workers/subprocesses. No packaged-runtime, native Windows interactive, clean-machine, signing, real-DMS, or real regulatory submission validation is claimed.

## 16. Known limitations

See `KNOWN_LIMITATIONS.md` for the full list. Key limitations relevant to Beta 0.4 include:

- No Beta 0.4 executable has been built; packaged-runtime smoke, native Windows UI/worker/font/dialog acceptance, clean-machine testing, code signing/timestamping, security scans, and controlled network verification remain outstanding.
- **Licensing blockers/questions remain open:** full Qt/PySide6 module/plugin/third-party notices/re-linking/source obligations and entitlement; native `mtdxpdf` Rust/Skia SBOM and notices; Microsoft VC++ runtime redistribution terms; native `cryptography` dependency notices; exact Python/OpenSSL/SQLite provenance against a future built binary. `ThirdPartyLicenses/` is a source-side authentic inventory, not legal clearance.
- Combined PDF generation is restored (section 17).
- No OCR; dynamic XFA rendering/scripts require an external XFA viewer; PDF comparison is text-only; PDF report export layout is simple and relies on OS fonts.
- DMS validation uses loopback mocks; eCTD 4.0 lifecycle-derived views and formal regulatory validation are not implemented; some background workers lack explicit user cancellation or have bounded timeouts; historical offscreen single-process shutdown behavior remains unmonitored.
- R8.2 build-tool dependencies (`PyInstaller 6.22.3`, `pefile 2024.8.26`, and the other build-lock tools) are not installed in the development venv; the documented isolated build procedure would install them in a temporary locked venv after authorization.

## 17. Restored Combined PDF functionality (2026-12-27)

- **Restored:** Create Combined PDF now generates a read-only bookmarked PDF from selected records using pypdf and PDFium, without PyMuPDF. The worker `--combined-pdf-worker` returns the generated PDF in memory or saves it through the existing protected atomic export.
- Original PDF pages are copied without rasterization; local page links and local bookmarks are remapped. Annotations, form fields, non-local links and attachments are omitted with a notice; PDFs with redaction annotations are skipped. DOCX, text, email and Excel records use plain-text URV previews; XML uses recognized summaries or source text. Encrypted, unsupported and unreadable records are skipped with explicit warnings.
- Optional cover page, table of contents and hierarchical bookmarks are available. The release smoke's `combined_pdf` check now generates a package from synthetic PDF, XML and XLSX records and verifies pages, bookmarks and extracted text.

## 18. Remaining validation requirements

Before Beta 0.4 can be built, signed, released, or distributed (all require explicit authorization):

1. Resolve the licensing/notice blockers in `ThirdPartyLicenses/README.txt`, including Qt obligations, mtdxpdf Rust/Skia notices/SBOM, Microsoft VC++ redistribution terms, cryptography native notices, and exact runtime provenance for the built artifact.
2. Build in the documented isolated, hash-locked Windows x64 CPython 3.15 environment; inspect the built executable for PE subsystem/icon, archive resources, **Beta 0.4 / 0.4.0 / 0.4.0.0** metadata, all required modules, license materials, and absence of ReadStat/PyMuPDF/development payloads.
3. Run packaged `--release-smoke` (all 15 checks), packaged worker stdio checks for all eight flags, PDF/Unicode font/report behavior, and combined-PDF generation on a clean approved Windows machine.
4. Sign and timestamp the executable with an authorized certificate; regenerate and verify the post-signing SHA-256; complete component/advisory/AV scans and policy/network checks.
5. Complete native Windows interactive acceptance (dialogs, DPI/scaling, detached panes, link clicking, export, DMS mock/configured flows, PDF comparison/Published Output Check/Product Relevance Review, Combined PDF generation) and representative large/real-world synthetic regulatory data checks.
6. Do not mark R8 complete or publish Beta 0.4 until these validation gates pass.
