# URV Code Quality Review

Date: 2026-11-10

## Scope and method

Reviewed active root-level Python application modules, entry points, and existing tests. Historical backups, packaged executables, mock content, and reference PDFs were excluded as implementation targets. The review combines targeted source inspection, an AST inventory of all active Python files, a static internal-import graph, Pylance diagnostics and reference checks, and the existing unittest suite. It is not a security audit or an exhaustive proof that dynamically referenced symbols are unused.

Severity describes the current impact; change risk estimates the regression risk of the proposed remediation, not the existing defect. Performance observations describe code paths and scaling risks, not benchmark results, unless stated otherwise.

### Baseline

- `desktop_app.py` has 7,095 physical lines, 268 functions/methods, and 10 functions over 100 lines. `EctdWindow` spans 3,562 lines and `DocumentViewerPane` spans 1,506. `correspondence.py` is 787 lines, `application_health.py` 600, and `ectd_index.py` 543. Across active source there are 17 functions over 100 physical lines, including signatures and blank lines.
- The static active-source import graph contained no cycles. Dynamic imports and runtime plugin behavior were not proven cycle-free.
- The AST check found no exactly identical multi-statement function bodies in active source. Similar workflows and repeated extraction remain below; distinct report products should not automatically be merged.
- No TODO, FIXME, HACK, XXX, NotImplemented, or `pragma: no cover` markers were found in Python files. This is not evidence that no other technical debt exists.
- Pylance reported an unused `Section` import in `ectd_statistics.py`; its unused-import preview confirms it. Many other "not accessed" diagnostics concern callback parameters or intentional cache-key arguments and are not, by themselves, dead code.

## Findings

### 1. Central UI module has too many responsibilities

- **Severity:** High
- **File:** `desktop_app.py:1587`, `desktop_app.py:3470`
- **Description:** The viewer and main window own widget construction, document-specific behavior, search orchestration, navigator rebuilding, settings, report snapshots, and extraction-related helpers. Their size and shared mutable state make changes difficult to isolate and increase the regression surface. For example, the main window constructor is 268 lines and the viewer constructor is 249.
- **Recommended solution:** Incrementally extract cohesive controllers and views, starting with independently testable search, navigator, and document-format components. Keep public behavior, signals, settings keys, and worker lifecycle stable; add characterization tests before moving code.
- **Estimated risk of change:** High; Qt object ownership, signals, and saved state cross these boundaries.

### 2. Dataset profiling and form extraction are embedded in the UI module

- **Severity:** Medium
- **File:** `desktop_app.py:1034`, `desktop_app.py:1289`, `desktop_app.py:2400`
- **Description:** The 253-line `_xport_dataset_profile` computes domain and data-quality heuristics in the UI module; FDA XFA extraction also lives there and is passed into application-summary processing. These computations are not intrinsically widgets, but importing them requires loading the large desktop module and its Qt/UI dependencies.
- **Recommended solution:** Move dataset profiling and FDA form extraction to focused non-UI modules, accepting data or explicit dependencies and returning structured results. Keep rendering in the viewer and preserve existing heuristic wording.
- **Estimated risk of change:** Medium; extraction and screening results need regression tests against representative files.

### 3. Report and summary domain logic depends on Qt persistence service internals

- **Severity:** Medium
- **File:** `reports.py:7`, `correspondence.py:18`, `application_summary.py:11`, `application_summary.py:174`, `desktop_app.py:3907`
- **Description:** The supposedly UI-independent report module imports `SOURCE_TYPES` through `correspondence.py`, which imports Qt `QSettings`. Application summary calls private classification/date methods on `CorrespondenceService`, while the report snapshot calls its private identity helper. These couplings make reuse, isolated testing, and changes to persistence harder than necessary.
- **Recommended solution:** Extract shared domain constants, classification/date functions, and record identity into explicit non-Qt interfaces; have persistence, summaries, and reporting consume those interfaces.
- **Estimated risk of change:** Medium; identity normalization and legacy settings compatibility must not change.

### 4. Non-eCTD metadata extraction is repeated on the UI thread

- **Severity:** High
- **File:** `desktop_app.py:5438`, `desktop_app.py:5487`, `desktop_app.py:6165`, `correspondence.py:278`, `correspondence.py:391`
- **Description:** A navigator refresh discards and rebuilds children. For enabled non-eCTD content it first walks and extracts every file via `correspondence_events`, then walks the folder tree again to create folder nodes. File extraction can open PDFs and read all pages or parse other content. View changes and individual metadata edits trigger this path; the work occurs synchronously in UI orchestration. Large or slow folders can therefore make routine actions unresponsive.
- **Recommended solution:** Build one reusable scan snapshot in a cancellable worker, cache extracted metadata with a reliable file-change signature, and update affected nodes on edits. Preserve warnings, overrides, ordering, and the selected item; explicitly invalidate on changes.
- **Estimated risk of change:** High; asynchronous refresh and cache invalidation affect user edits, errors, and tree state.

### 5. PDF and email extraction workflows are duplicated across features

- **Severity:** Medium
- **File:** `correspondence.py:391`, `correspondence.py:404`, `application_summary.py:159`, `non_ectd_content.py:93`
- **Description:** Correspondence scanning and application-summary refresh independently traverse content and extract whole PDF text and metadata; email record extraction parses headers separately from the full-message parse used for text. These paths can repeat expensive I/O and have separate exception and metadata handling. Search is another independent consumer, though it has distinct matching/location requirements.
- **Recommended solution:** Introduce a shared extraction result and carefully scoped, invalidatable cache or scan snapshot. Retain feature-specific classification, date precedence, error reporting, and PDF search locations rather than forcing identical behavior.
- **Estimated risk of change:** Medium; metadata precedence, document changes, and per-feature error behavior must remain intact.

### 6. XPORT processing blocks the viewer and materializes entire datasets

- **Severity:** High
- **File:** `desktop_app.py:2400`, `desktop_app.py:2428`, `desktop_app.py:1034`, `desktop_app.py:769`
- **Description:** Dataset preview calls `pyreadstat.read_xport(..., output_format="dict")` and profiles the full dataset synchronously before showing the page. Search also reads all columns/rows and builds a single text string. Large datasets can consume substantial memory and block the viewer; no thresholds or measurements were established in this review.
- **Recommended solution:** Move preview/profile work off the UI thread, provide progress and cancellation, and consider chunked or bounded processing while explicitly documenting any sampling. Preserve full-search semantics unless the user approves a change.
- **Estimated risk of change:** High; results, decoding, and cancellation behavior need real XPORT fixtures and explicit equivalence tests.

### 7. XPORT decoding policy differs between preview and search

- **Severity:** Medium
- **File:** `desktop_app.py:769`, `desktop_app.py:2400`
- **Description:** On a Unicode decoding failure, search retries with `cp1252`, whereas preview retries with `latin1`. The two encodings can produce different text for the same bytes, so previewed and searchable values may differ. Both paths duplicate file-reading logic.
- **Recommended solution:** Define one documented decoding policy in a shared XPORT reader and test the fallback using representative non-ASCII bytes. Preserve existing behavior deliberately if compatibility requires it.
- **Estimated risk of change:** Medium; changing decoding can alter displayed data and search matches.

### 8. Define-XML cache hits still read the entire file; misses parse it twice

- **Severity:** Medium
- **File:** `define_metadata.py:68`, `define_metadata.py:80`, `define_metadata.py:85`, `define_metadata.py:234`
- **Description:** Each call hashes the entire file before consulting the cache. A miss then performs separate overview and detail `iterparse` passes, with cache access and parsing under a shared lock. This favors content-sensitive invalidation and correctness, but can cause repeated I/O and serialize concurrent requests for large files.
- **Recommended solution:** Measure real workloads first. Consider a combined parse and a cache strategy with explicit file-change guarantees; do not replace the content digest with timestamp-only validation without deciding the correctness tradeoff. Reduce lock scope if safe.
- **Estimated risk of change:** High; cross-reference resolution, ambiguous IDs, cache freshness, and concurrent access must remain correct.

### 9. Lifecycle tree construction can repeatedly scan sibling lists

- **Severity:** Medium
- **File:** `document_lifecycle.py:136`
- **Description:** For each active record and each ancestor section, `build_current_view` linearly searches existing child nodes and recomputes section keys. Wide trees with many distinct siblings can exhibit quadratic work. The UI also recomputes the view on relevant refreshes.
- **Recommended solution:** Maintain a per-parent dictionary keyed by the existing section identity while retaining ordered child lists and current matching semantics; benchmark wide and deep synthetic trees.
- **Estimated risk of change:** Medium; section identity, ordering, warning output, and lifecycle history are sensitive.

### 10. Application search rescans content and buffers all hits

- **Severity:** Medium
- **File:** `desktop_app.py:934`, `desktop_app.py:977`, `desktop_app.py:806`, `desktop_app.py:4541`
- **Description:** Each application-wide query starts a new process, walks enabled non-eCTD folders, and constructs `SearchTask` with an empty text cache. `SearchTask.run` accumulates all hits before the completion callback sends batches, so hits are not delivered while documents are being searched. Repeated queries can reread content and common terms can create large in-memory result sets, despite incremental UI rendering.
- **Recommended solution:** Profile representative applications, then consider a bounded, invalidatable index or shared extraction cache and genuine streaming of hit batches. Preserve cancellation, application context, error reporting, and exhaustive-result behavior.
- **Estimated risk of change:** High; process lifecycle, stale results, memory limits, and result ordering require careful tests.

### 11. Report collection remains coupled to the navigator and runs before the worker

- **Severity:** Medium
- **File:** `report_ui.py:163`, `desktop_app.py:3883`
- **Description:** The dialog synchronously invokes `collect_records` before starting its background task. Collection traverses Qt tree items and creates report records on the UI thread; non-eCTD report data and warnings come from the loaded navigator snapshot. Large snapshots can still delay the interface, and report completeness depends on what that tree contains.
- **Recommended solution:** Maintain a UI-independent loaded-record snapshot and hand an immutable copy to the report worker. Preserve the explicitly selected scope, overrides, duplicate handling, and scan warnings.
- **Estimated risk of change:** Medium; snapshot freshness and current/sequence-view parity must be preserved.

### 12. Report status is a hard-coded semantic placeholder

- **Severity:** Medium
- **File:** `reports.py:67`, `report_ui.py:208`
- **Description:** Every row receives `Complete` regardless of its underlying state. The dialog correctly explains that status is a placeholder rather than a validation result, but copied or future exported rows could lose that context and be misinterpreted. This is a documented product limitation, not evidence of actual completion.
- **Recommended solution:** When product requirements permit, represent unknown/unavailable status explicitly in the model and all output surfaces, or ensure the placeholder notice travels with every export. Do not invent a completion determination.
- **Estimated risk of change:** Medium; this changes visible output and existing report expectations and requires a product decision.

### 13. Unreachable branch and likely unused symbols add maintenance noise

- **Severity:** Low
- **File:** `desktop_app.py:736`, `desktop_app.py:760`, `desktop_app.py:6847`, `ectd_statistics.py:9`, `ectd_statistics.py:99`
- **Description:** The second text-suffix branch in `SearchTask._read_document` is unreachable: all its suffixes are already in `TEXT_SUFFIXES` handled by the preceding branch. Pylance references for `_get_selected_document` and `compare_sequences` returned only their declarations in the workspace; `Section` is an unused import. `compare_sequences` is public and may be intended for future or external use, so absence of in-workspace references does not prove it is safe to remove.
- **Recommended solution:** Remove the unreachable branch and unused import after targeted tests; review the private wrapper for removal. Keep, document, or deliberately retire the public comparison API only after confirming intended consumers.
- **Estimated risk of change:** Low for the branch/import; medium for removing symbols that may have dynamic or external callers.

### 14. Long, nested parsers and classification flows are difficult to change safely

- **Severity:** Medium
- **File:** `define_metadata.py:85`, `define_metadata.py:234`, `correspondence.py:378`, `icsr_reader.py:126`, `ectd_index.py:152`, `application_summary.py:83`, `application_health.py:368`
- **Description:** These functions range from 114 to 233 physical lines and combine several parsing, classification, or reporting steps. A simple AST count found 57 branch/loop/try nodes in `extract_suggestions`, 48 in `check_application`, and deeply nested paths in both Define-XML passes and `_read_event`. These metrics are indicators of review difficulty, not proof of defects.
- **Recommended solution:** Extract named, domain-focused stages with typed inputs/results, starting at independently testable boundaries. Add edge-case tests before changing parser traversal, date precedence, ambiguity handling, or warning generation.
- **Estimated risk of change:** High for parser and health-check restructuring because regulatory interpretation and source fidelity are sensitive.

### 15. Naming and type boundaries obscure record handling

- **Severity:** Low
- **File:** `correspondence.py:378`, `correspondence.py:689`, `application_summary.py:36`, `reports.py:38`
- **Description:** `_read_event` and `_title_from_filename` call their general-purpose file parameter `pdf_path` even though they handle folders, email, Word, XML, and other formats. Application-summary worker requests/results and health reports also use broad dictionaries, requiring consumers to rely on undocumented key shapes.
- **Recommended solution:** Rename generic file parameters where appropriate and introduce focused typed request/result structures or `TypedDict`s at worker boundaries, preserving serialized keys.
- **Estimated risk of change:** Low for local names; medium for worker-contract typing if serialization is altered.

### 16. XPORT and statistics lack direct behavioral regression tests

- **Severity:** Medium
- **File:** `desktop_app.py:1034`, `desktop_app.py:2400`, `ectd_statistics.py:69`, `ectd_statistics.py:99`, `test_define_metadata.py:283`
- **Description:** The existing tests exercise many viewer, lifecycle, parsing, report, and search cases. However, the XPORT references found in the test suite mock `read_xport` to verify it is not called for Define-XML links; no direct profile/preview/search assertions for real XPORT values were found. No direct tests for `calculate_sequence_statistics` or `compare_sequences` were found either.
- **Recommended solution:** Add small real or generated XPORT fixtures covering missing values, numeric and non-ASCII text, preview/search parity, and read errors; add direct statistics/comparison tests including duplicate identities and empty sequences.
- **Estimated risk of change:** Low for tests; fixtures must avoid real patient data and cover supported pyreadstat behavior.

### 17. Suite-level PDF hover tests are not reliable in this run

- **Severity:** Medium
- **File:** `test_pdf_selection.py:95`, `test_pdf_selection.py:110`, `desktop_app.py:1330`
- **Description:** The full offscreen suite failed both hover-cursor tests, while the same two tests passed together in an isolated rerun. This reproduces the earlier handoff's suite-level symptom; the cause remains unverified. A real Windows directory-symlink test was also skipped for missing privilege, although a simulated cycle test exists.
- **Recommended solution:** Investigate Qt event/timer and shared application state across the full suite, reproduce under both offscreen and supported Windows display environments, and make the tests deterministic without weakening their assertions. Run the real symlink case on a suitably privileged environment.
- **Estimated risk of change:** Medium; changing event handling or test synchronization can hide actual interaction regressions if done carelessly.

## Test evidence and limitations

- `py -m unittest discover -v` with `QT_QPA_PLATFORM=offscreen` and `PYTHONDONTWRITEBYTECODE=1`: **110 tests run; 107 passed, 2 failed, 1 skipped**. Failures were `test_hover_cursor_tracks_page_and_link` and `test_hover_cursor_updates_on_page_change_and_close`; the skip was the Windows directory-symlink test because the required privilege was unavailable.
- Reran those two tests together with the same environment: **2 passed**. No root cause was established.
- Pylance workspace diagnostics and targeted unused-import/reference previews were read-only. Exact-body duplication and static graph results do not detect semantic duplication, reflection, or external callers.
- No profiling benchmarks were performed. Existing large-report and incremental search-render tests provide useful coverage but do not by themselves establish end-to-end responsiveness for large real files or repeated scans.
- Git was unavailable on PATH, so no clean-worktree or diff claim is made. No application source code was modified for this review.

## Suggested priority order

1. Establish a reliable full-suite baseline and add direct XPORT/statistics tests.
2. Measure navigator refresh, XPORT preview, and repeated search on representative large inputs; address UI-thread work and invalidation first.
3. Extract non-UI domain and extraction boundaries incrementally, then decompose the main window and viewer behind characterization tests.
4. Address localized dead code, naming, and longer parsing functions as part of related work; revisit report status when product requirements are decided.
