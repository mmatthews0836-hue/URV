# Session Handoff

## 2026-12-31 - Commercial licence option added (dual licensing)

- Owner request: URV stays free software now, but should allow sale of copies of the executable later. Added root `COMMERCIAL-LICENSING.md` and `CONTRIBUTING.md`; revised root `README.md`, the About dialog (`desktop_app.py` and its test), notice-package text (`packaging/notice_package.py`), `ThirdPartyLicenses/README.txt`, `docs/DECISIONS.md`, the four licence compliance documents, `RELEASE_BUILD.md`, `CURRENT_STATE.md`, `FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`, and the licence-review status statements; regenerated `dev/license_review/PACKAGE_MANIFEST.json`.
- Licence model: public source remains GPL-3.0-or-later; the copyright holder may also offer URV, including `URV.exe`, under a separate paid commercial licence (written agreement). GPL copies already released, including candidate-003 and its frozen notice package and archive, stay under GPL-3.0-or-later and were not changed. Contributions require a written contributor licence agreement.
- Limits: a commercial URV licence covers only the copyright holder's code. Third-party terms still apply; a proprietary executable needs Qt/PySide6 LGPL-3.0 compliance (or a commercial Qt licence), Microsoft runtime terms, and notices. Counsel review of this route remains open (D-3, D-4, D-5; F-07 partially resolved). Not legal advice.
- No code behaviour, dependency, lock, build config, exe, signed candidate-003, notice package on disk, or archive changed. The source notice package and About dialog now differ from candidate-003, which was built earlier; a new build and signature are needed before an executable carries the new wording.
- Checks: notice package assemble and verify passed (259 components, 335 files, 332 licence files); focused tests passed (4 tests: About dialog text and notice-package assembly/verification/CLI); `validate_package.py --write-manifest` regenerated `PACKAGE_MANIFEST.json` (132 files), and normal validation still reports only the known source-snapshot drift and indexed-copy drift, now including the files changed here. No legal clearance or release approval is claimed.

## 2026-12-30 - VirusTotal scan of the signed candidate-003 executable

- The owner approved the upload and supplied a VirusTotal API key. `dist\URV.exe` (SHA-256 `2F4A741D…`) was not on VirusTotal before the upload. Uploaded 2026-12-30; report dated 2026-12-30 18:30 UTC.
- Result: 74 engines; 0 malicious, 0 suspicious, 67 undetected, 1 confirmed timeout (Tamiza), 6 type unsupported (mobile/non-PE engines), 0 failure. VirusTotal shows the signature as `Signed` (Universal Regulatory Viewer 0.4.2). No false-positive report was needed. The API key is not in the repo or the records.
- The raw report was added to the signed archive (`verification/virustotal-result.json`), and the archive was rebuilt: 76,113,817 bytes, SHA-256 `3D50AD78208F85F67A29DBED087BF5ED407534144390C7F3BAD0C3F057AB039D`, 567 entries, `SHA256SUMS.txt` with 348 files. The zip, checksum file, and archive record were updated.

## 2026-12-30 - Final artifact comparison, security scans, and signed archive (candidate-003)

- Compared the signed candidate-003 executable with its build manifest and recipient notice package: 39/39 checks passed (PyInstaller archive opens, 603 entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present; 332 embedded `ThirdPartyLicenses/` files equal the recipient `licenses/` files and manifest hashes; 335/335 manifest files match on disk). The certificate table starts at offset 75,872,896 (2 padding bytes + 11,056 bytes) to the file end; the size increase is 11,058 bytes.
- Security scans on the signed executable: Windows Defender `MpCmdRun -Scan -ScanType 3` found no threats (signature 1.469.40.0), hash unchanged; OSV querybatch for 20 locked pins returned 0 vulnerabilities. An online multi-engine scan (e.g. VirusTotal) was not run; it uploads the exe to a third party and needs owner approval.
- Built the signed archive `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\release\URV-Beta-0.4.2-candidate-003-signed-20261230.zip` (rebuilt after the VirusTotal scan: 76,113,817 bytes, SHA-256 `3D50AD78208F85F67A29DBED087BF5ED407534144390C7F3BAD0C3F057AB039D`; the first build was 76,106,039 bytes, SHA-256 `D206BB42…`) with the exe, notice package, build manifest, and verification records; zip integrity checked.
- Recorded results in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md` and updated F-08 status lines. Still open: UNKNOWN / not-tested manual items, Beta 0.4.2 release notes and source archive, final release package, legal reviews D-3, D-4, D-5 and F-01 to F-05. Not a legal or release approval.

## 2026-12-30 - Owner decision: clean-machine test finished (candidate-003)

- The owner directed that the clean-machine test for the signed candidate-003 executable is finished. The evidence is the tester-reported Windows Sandbox smoke test (9/9) on that file.
- The automated clean-machine `--release-smoke` (15 checks) was not run. The owner accepted it as not required.
- Still open under F-08: the UNKNOWN / not-tested manual items (error paths, worker timeouts, cleanup, and the checklist items not named by the tester), the final artifact/notice comparison for the signed executable, final scans, and the final signed archive. Legal reviews D-3, D-4, D-5 remain open. F-08 stays PARTIALLY RESOLVED.
- The decision is recorded in the release records. No code or executable was changed. Not a legal or release approval.

## 2026-12-30 - Signed hash recorded; documentation updates committed

- Updated `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\build\release\URV.exe.sha256` to the signed hash `2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE`; the pre-signing hash `7a3c37a4d0dba6ae1c8da151c70084ee3b45c7295eb6e9264e417a84ac5a4194` is kept in `URV.exe.pre-signing.sha256` in the same folder.
- Updated the signed-hash status in the release records and committed the documentation updates (report, F-08 records, session handoff). No push.
- Still open under F-08: automated clean-machine `--release-smoke`, UNKNOWN manual items (error paths, worker timeouts, cleanup) and checklist items not named by the tester, final scans, final signed archive. Legal reviews D-3, D-4, D-5 remain open. No code or executable was changed.

## 2026-12-30 - Signed candidate-003 and manual checks recorded (Beta 0.4.2)

- The tester confirmed the smoke-test file was candidate-003: `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe`, 75,883,952 bytes, SHA-256 `2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE`, FileVersion/ProductVersion `0.4.2`. I checked it on this machine: Authenticode `Valid`, signed for Michael Matthews by SSL.com Code Signing Intermediate CA RSA R1, timestamped by SSL.com. This differs from the recorded unsigned pipeline build (`C:\URV-builds\candidate-003`, 75,872,894 bytes, SHA-256 `7a3c37a4…`, `NotSigned`); the size difference is consistent with the added signature.
- Its `THIRD-PARTY-NOTICES` folder matches its manifest (335 listed files, 336 files on disk, root `LICENSE` 35,147 bytes, SHA-256 `8ceb4b9e…`). `notice_package.py --verify` against the current source fails on 4 files because the current source has later status-wording edits; the package is internally consistent.
- Tester-reported manual checks on the signed candidate-003: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, settings recovery; UNKNOWN for error paths, worker timeouts, cleanup. These are recorded in `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md` and `docs/RELEASE_BUILD.md` ("Candidate-003 signed executable").
- Still open under F-08: automated clean-machine `--release-smoke` (15 checks, no system VC++ runtime); the UNKNOWN manual items and checklist items not named by the tester; final scans; final signed archive. Legal reviews D-3, D-4, D-5 remain open.
- No code, executable, build, commit, or push was made. Not a legal or release approval.

## 2026-12-30 - Clean-environment smoke test recorded (Beta 0.4.2)

- Recorded the tester's Windows Sandbox smoke-test report in [CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md](CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md): 9/9 checks passed on the unsigned Beta 0.4.2 executable with synthetic eCTD application IND 731415 (launch without a development environment, main interface, application load, history/eCTD hierarchy, PDF render, Dark skin, PDF text search, chronology navigation, combined PDF).
- The report did not record the executable's build identifier, version, or SHA-256. Confirm which candidate was tested (candidate-003 is the latest) before using the report as candidate evidence.
- Updated F-08 status in `docs/RELEASE_BUILD.md`, `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`, `docs/LICENSE_REMEDIATION_PLAN.md`, `docs/MANUAL_TESTING_REPORT_BETA_0.4.md`, `docs/CURRENT_STATE.md`, and `ThirdPartyLicenses/README.txt`. The manual checklist is partly addressed; the automated clean-machine `--release-smoke`, remaining manual checks, signing, final scans, and legal review (D-3, D-4, D-5) remain open.
- No code, executable, build, commit, or push was made. Not a legal or release approval.

## 2026-12-27 - Beta 0.4 initial manual testing recorded

- Recorded the Beta 0.4 manual testing report for Windows build `cc08eb0` in [MANUAL_TESTING_REPORT_BETA_0.4.md](MANUAL_TESTING_REPORT_BETA_0.4.md). Six areas passed: combined PDF generation, PDF viewing, PDF search, application search, Current CMC View, and Navigator detachment.
- Application startup is marked NEEDS INVESTIGATION: startup did not appear noticeably faster, but no timing measurements exist yet. The report asks for measurement and bottleneck findings before any performance code change, separating executable launch, main window appearance, interface responsiveness, and application restore/load time.
- Pending manual tests: regional XML with multiple Module 1 structures, PDF/Excel reports and exports, eSTAR identification/inspection/chronology, and small/large/repeat application loading.
- No code, build, commit, or push was made. Passed features must not be changed without a specific defect. Phase 5C architectural refactoring must not start. Wait for further manual testing results or specific instructions.

## Current recovery note (R7, 2026-12-26)

- Recovery R7 completed documentation consolidation, the full 59-file/747-test inventory, stale test corrections, source-side release smoke restoration (15 checks), static checks (`static_checks.py`), and Windows packaging readiness assessment. All entries below are preserved as historical records; where older entries mention PyMuPDF, 14 frozen smoke checks, Combined PDF availability, or unresolved test failures, use [CURRENT_STATE.md](CURRENT_STATE.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), [URV_TEST_INVENTORY.md](URV_TEST_INVENTORY.md) and [RECOVERY_R7_READINESS_REPORT.md](RECOVERY_R7_READINESS_REPORT.md) for current verified status. No executable was built in R7; packaged-runtime validation remains an R8/release gate.

## 2026-12-05 - DOCX external-save preview investigation

- Confirmed two failures with regression tests before patching: a permission-denied read on the first save notification was not retried, and PDF-load fallback reread the DOCX instead of using its already-loaded bytes. Added bounded background read retries and retained the successful snapshot in `DocxRenderTask`; no watcher, cache-key or source-storage redesign was needed.
- Reviewed source handles, ZIP extraction, renderer pipes, PDF validation and Qt buffers. Disk/ZIP/PyMuPDF handles are context-managed; DOCX rendering is byte-based with no preview temporary files. The SHA-256 session cache handles changed content, and file plus directory watches track modification-time/size changes and replacement/restoration.
- Validation: all 12 `test_docx_renderer` tests pass, including real Windows exclusive read/write access before conversion and while displaying the preview, a native sharing lock followed by release, atomic replacement, same-size timestamp refresh, transient and persistent read failures, content-cache refresh and snapshot-based fallback. Two new regression tests failed before the fix. Pylance syntax checks passed.
- Broader Viewer run: 89 tests, 85 passed and four failed. All four failures reproduce with the original DOCX worker logic restored only in memory: MSG empty-state expectation, toolbar action count, Reports menu contents and pane layout count. No unrelated repairs were made.
- No executable was rebuilt. Actual Microsoft Word save/repreview and packaged-runtime acceptance are still needed to establish whether the reported restart-dependent incident has another cause; long-lived external locks/ACL failures remain explicit errors after the bounded retry window.

## 2026-11-26 - Browser demo desktop-fidelity revision

- Replaced the web-dashboard design with a classic Qt-inspired URV layout based on `desktop_app.py`: 270-pixel Navigator and 300-pixel right dock at desktop size, Display controls, date-ordered Chronology View, document tabs and Bookmarks/Actions toolbar, and Search/Record Details/Metadata Panel tabs. Records and planning items appear in the same chronology as sequence folders; eCTD records are nested under sequence/module folders.
- Added working display filters, scoped search, Viewer tabs, mock Application Library and Refresh. Unsupported real-file, editing, reporting and export controls are disabled rather than simulated as real operations. The guided tour, fictional records, links, dataset summary and structured labeling remain client-side and read-only.
- Browser checks covered chronology order and tree expansion, linked-record navigation, search terms and scopes, tabs, bookmarks, filters, tour, library, mock refresh, panel widths and narrow layout. A locally hosted same-origin iframe passed links, search, library and tour checks without external requests or JavaScript errors. The demo remains an approximation of the desktop and requires acceptance in the actual website and supported browsers. No desktop source or release artifact was changed.

## 2026-11-26 - Standalone interactive browser demo

- Added `web-demo/`, a dependency-free static demo for embedding in the website. Fictional Exampavax / BLA 125999 records demonstrate chronology, sequences, correspondence, meetings, labeling, datasets, planned activities and navigable cross-record links. A seven-step tour and search operate entirely in the browser; no login, uploads, edits, persistence or network service are used.
- The dedicated timeline and invented dataset summary illustrate desktop workflows without claiming exact desktop feature parity. The demo has no download link because an approved release URL and artifact are not established. Embedding and limitations are documented in `web-demo/README.md`.
- Browser validation: 15 timeline records, tree expansion, the FDA request-to-response-to-study-to-dataset links, four requested search terms and no-match behavior, all seven tour steps, SPL section links, tour back/close, data-link integrity and narrow-screen layout were exercised. A locally hosted same-origin iframe also passed tour, search and record-navigation checks with no external requests or JavaScript errors observed. No desktop source, dependencies, submission data or executable was modified.
- Next: host the folder on the website, perform acceptance in the target site's iframe and supported browsers, and add an approved download link at the website level when a release is authorized. Existing release gates and test-suite caveats below remain open.

## 2026-11-26 - Executable readiness and release handoff

- Fixed Product Relevance Review's windowed worker IPC by adding its flag to the shared pre-import stream restoration. Source-interpreter, `pythonw`, and simulated frozen-stream regressions cover the worker.
- Added startup validation for feature/display settings, hidden records, workspace data and window-state types. A recovery dialog offers explicit Reset Settings, temporary Continue with Defaults, or Exit. Reset removes all saved URV settings and local metadata only when selected; temporary defaults preserve the original settings, mark the workspace as temporary, and are discarded on exit. Hidden records may be visible in that temporary workspace.
- The executable verifier now requires the eCTD v4 JSON, core Qt/PDF and MuPDF components, and the relevant viewer, XPT, Excel, linking, relevance, report and smoke modules. Startup checks the icon and v4 configuration. Worker, export, settings and temporary-directory failures have more actionable messages; the windowed bootloader can display unhandled Python startup errors.
- Added `release_smoke.py` and the executable `--release-smoke` mode. Its isolated synthetic checks cover window construction, PDF, Excel, XML, SPL, XPT, search, XLSX report export, combined PDF, links, model refresh, relevance, Leafy and eCTD v4. Instructions and a manual release checklist are in [RELEASE_BUILD.md](RELEASE_BUILD.md).
- Validation on this machine: 161 targeted test executions passed across separate runs, including an actual recovery-dialog choice test. A temporary current-source PyInstaller build passed expanded static verification and all 14 frozen smoke checks with Qt offscreen from a non-project working directory. It used the installed environment, not the isolated locked release pipeline; the temporary executable and report were removed. No signed or distributable candidate was produced.
- Remaining test caveats: running search and PDF comparison suites together exposed two selection-dependent failures although each suite passed separately; the cause is not established. A broader security-boundary run also failed on an existing test import of missing `document_lifecycle._target_key`; focused affected security-boundary tests passed. No full-suite pass is claimed.
- Next release gates: build from the current revision using the isolated locked pipeline, resolve the test-suite issues, obtain signing and timestamping, perform component/licensing review, and run the smoke checklist and native manual acceptance on a clean Windows machine without Python, including managed policy, permissions, long paths, real regulatory samples and settings recovery. The archived internal executable is stale and must not be distributed as the current build.
- Implementation files: `worker_stdio.py`, `desktop_app.py`, `product_relevance_ui.py`, `pdf_comparison_ui.py`, `combined_pdf_ui.py`, `file_security.py`, `release_smoke.py`, `packaging/build_release.py`, `urv.spec`. Tests: `test_release_build.py`, `test_display_preferences.py`, `test_application_search.py`, `test_document_viewer_dock.py`, `test_security_boundaries.py`. No source regulatory files or dependency manifests were changed.

## 2026-11-25 - Leafy regulatory assistant

- Implemented the optional, disabled-by-default experimental assistant under Tools > Regulatory Assistant (Experimental). The draggable animated overlay remembers its position; closing or hiding it for the session preserves enablement, and Show Leafy restores it. Its messages are deterministic, local, and read-only; there is no AI service or source-document modification.
- Expanded observations using loaded chronology, planning, cached user links, SPL and dataset information, with navigation tips and explicitly clicked actions for chronology, search, Record Details and related records. Recent messages are rotated. Normal frequency defaults to one automatic observation at most every 30 seconds; Low uses 120 seconds and Manual only speaks on click. Frequency persists in local QSettings.
- User selected a 15-day upcoming-record window. Leafy considers today through 15 days ahead, excludes file-modification fallback dates, and describes record dates rather than asserting deadlines. Sequence-number gaps are not presented as proof of missing submissions; uncertain XPT counts remain ranges. Related-link observations use cached open-preview data, so they are not a complete project-wide inventory.
- Recorded offscreen validation: `python -m unittest -q test_leafy test_spl test_xport test_record_links test_application_refresh test_document_viewer_dock test_workspace_applications` ran **126 tests successfully**. A subsequent focused `test_leafy` run passed **14 tests**, including frequency-menu persistence and save-error handling. Pylance syntax checks passed for the changed Python files. These were targeted tests, not a full-suite or packaged-runtime verification.
- Implementation and tests: `leafy_assistant.py`, `desktop_app.py`, `test_leafy.py`. Related behavior is documented in `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md` and `docs/KNOWN_LIMITATIONS.md`. No executable was rebuilt; native Windows appearance, focus, scaling and packaged-runtime behavior remain unverified.

## 2026-11-25 - Completed comparisons and initial eCTD 4.0 browsing

- Implemented indexed sequence comparison with SHA-256, explicit unverified/fallback results and TXT/HTML export, plus PDF text comparison with user-selected version order, searchable reports and TXT/HTML export. Both open read-only Viewer tabs and leave source documents unchanged. Earlier targeted runs included 82 comparison-related tests and 21 PDF/release tests, including a real `pythonw` worker test.
- Created the separate fictional mixed-version mock (`Mock submissions/URV-Example-eCTD4-Transition/ind246810`; now kept in `C:\Users\mmatt\OneDrive\Mock stuff\Mock submissions\`). It contains v3 sequences `0000` and `0001`, v4 sequences `2` and `3`, 13 searchable PDFs, cross-sequence document reuse and a context replacement. Both v4 messages passed the supplied ICH XSD; references and checksums were checked. It is test data, not evidence of FDA business-rule compliance or gateway acceptance. Existing mock submissions were not modified; the tagged MockDocket `ind113575/0000/index-metadata.json` is not a v4 message.

- Added `ectd_v4.py` and version-specific ICH/FDA context labels in `config/ectd_v4_contexts.json`. `submission_model.py` discovers and combines v3.2.2 and v4.0 sequences in numeric order without changing the existing v3 parser. It resolves earlier v4 document UUIDs, title-only updates and same-application v3 forward-compatible leaf references. External, future, unsafe and unresolved references are not guessed.
- Reused the existing library, Chronology View, timeline, metadata, search, document viewer, sequence comparison and refresh paths. Source context IDs/status/keywords/replacements and declared document checksums are retained as metadata, not interpreted as v4 lifecycle or integrity validation. The v3 Current View, Study View and health check explicitly cannot operate on an application containing v4 sequences.
- Final validation: with `QT_QPA_PLATFORM=offscreen`, `python -B -m unittest -q test_ectd_v4 test_document_lifecycle test_study_tagging test_application_refresh test_application_search test_application_summary test_application_health test_workspace_applications test_sequence_comparison test_node_icons test_display_preferences test_report_export test_release_build.ReleaseBuildTests.test_windowed_spec_is_onefile_and_bundles_only_designated_resources` ran 137 tests successfully. The fictional mixed application loaded all four sequences (14 context records), including a sequence-3 reference to a sequence-2 PDF. Pylance found no syntax errors or error diagnostics in the new parser; the updated lookup has 93 compatible callers and one existing test passes a statically optional path. This was a targeted run, not a full-suite or packaged-runtime test; an earlier unrelated security test failed while importing the missing `document_lifecycle._target_key`.
- No source submissions or dependencies were changed; no executable was rebuilt. The earlier failed test run exposed an incorrectly placed UI statement, corrected before the successful run. Native Windows and packaged-runtime acceptance remain outstanding.
- Files added: `ectd_v4.py`, `config/ectd_v4_contexts.json`, `test_ectd_v4.py`. Files changed: `submission_model.py`, `desktop_app.py`, `document_lifecycle.py`, `application_health.py`, `workspace_applications.py`, `node_classification.py`, project overview/current state/architecture/limitations/roadmap, and this handoff. No formal FDA/ICH validation or regulatory acceptance is claimed.

## 2026-11-24 - SAS Dataset Summary and read-only XPT table

- User explicitly approved adding the missing XPT reader/table alongside the requested summary, using pure Python rather than reintroducing native ReadStat. User also chose explicit observation-count ranges and marked uncertain rows when XPORT padding makes the exact total unknowable.
- Added typed immutable V5/V8 transport models, bounded read-only parsing, IBM numeric/special-missing decoding, V5 136/140-byte descriptors, long V8 names and LABELV8/LABELV9 labels. Independent fixture verification exposed four-digit V8 writer counts and physical numeric-first column ordering; both are now supported with structural validation.
- Added dedicated asynchronous Dataset Summary and lazy read-only table, stale-task protection and multi-member selection. Summary fields include title, Define description or exact unavailable message, metadata-derived dataset type, XPT format, human-readable file size, full observation counts/ranges, variable/character/numeric counts and metadata status. Up to 12 key variables prefer Define labels; there is no editing or User Notes.
- Extended Define parsing compatibly with defaulted dataset standards. Type is derived from 2.0 StandardName or 2.1 IG declarations/StandardOID; unrecognized, missing or conflicting evidence yields Unknown. Dataset matching prefers safe archive references/member names and accepts only unique noncontradictory name-only matches. Missing/malformed/unsafe metadata produces visible context warnings rather than fabricated data.
- Related Records includes existing Define documentation, locally found ADRG/SDRG and incoming/outgoing user links. Link create/delete changes refresh the list; navigation reuses exact saved-anchor routing. XPT table right-click anchors are whole-record, not new exact-cell anchor types. Other notes, metadata stores, binary search, Define-to-XPT restrictions and external-opening confirmation are unchanged. All XPT/XML/source records remain untouched.
- Validation: `python -B -m unittest -q test_xport test_define_metadata test_record_links test_document_viewer_dock test_viewer_bookmarks test_viewer_empty_state`, offscreen Qt/no bytecode, **127 tests passed**, exit 0. New utilities and link integration have no Pylance error diagnostics; main source has no syntax errors. Two independent public Roche/pyreadstat synthetic fixtures parsed without importing ReadStat: V5 SAMPLE has 7 variables and a 5-6 count range; V8 DATES has 9 variables and 19 exact rows.
- Offscreen preview/layout inspection used a validation-only Windows Arial font load because the default offscreen backend rendered missing glyphs. Production fonts were not changed. Native Windows focus/scaling and packaged-runtime acceptance remain unverified; no executable or dependency manifest was changed.
- Added: `xport_reader.py`, `dataset_summary.py`, `dataset_ui.py`. Modified: `desktop_app.py`, `define_metadata.py`, `record_link_ui.py`, `test_xport.py`, `test_define_metadata.py`, `test_record_links.py`, `Non-eCTD Content - Supported File Types.txt`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/PROJECT_OVERVIEW.md`, this handoff.
- Limits: 512-MiB files, 128 members, 10,000 variables, 16-MiB observations. Source bytes are retained in memory, but cells are lazy. XPORT has no row-count/encoding declaration: ambiguity is exposed and Windows-1252 is disclosed, with undefined bytes escaped. Numeric date/time/custom formats and variable statistics are not rendered. Metadata discovery is ancestral and bounded to the permitted root, not a recursive library index. Temporary specifications/reference fixtures/rendering checks were task scratch, not application deliverables.

## 2026-11-24 - Persistent anchor-based user links

- User chose a separate SQLite database in a user-selected URV project folder outside submission content. Supported previews use exact anchors; unsupported previews and metadata-only records use explicitly labeled whole-record links.
- Added immutable record references, PDF/text/table/record anchors and links; versioned URV schema with endpoint indexes, relationship registration, complete selected text and UTC timestamps; transactional CRUD with closed connections and root/hard-link checks.
- Added shared main/detached-pane workflow: Create Link From Here, Complete Link Here, View Linked Records and Delete Link. Tools exposes project selection, link management and pending-link cancellation. Link confirmation/editing retains drafts on failed saves; management supports labels, all eight requested relationship types, both endpoint navigation, re-anchoring and confirmed deletion.
- Indicators are UI-only PDF painting, text extra selections and table fonts. Navigation restores PDF points/text bounds, text/XML/STF/ICSR views and Define dataset/cell context; multi-link anchors offer a destination choice. Fresh-session eCTD navigation loads the application and reveals the selected record. Unresolved leaves use native backbone/leaf metadata identities without opening unsafe references; missing attachments permit whole-record navigation but not exact file anchors.
- Reopening, sorting, zooming and async preview completion are covered. Changed sources, changed previews, malformed application XML, ambiguous/missing locations, invalid projects and write failures are explicit errors, not guessed destinations. Source files and PDF annotations remain untouched. No new dependency, source permission change, executable rebuild or native multi-monitor/scaling acceptance.
- Validation: 125 tests passed (23 new linking tests plus dependent docking/PDF/STF/notes/planning/Define/ICSR suites), exit 0. New utilities have no Pylance error diagnostics; main source has no syntax errors. Three callers of the updated multi-link chooser signature are compatible.
- Added: `record_links.py`, `record_link_ui.py`, `test_record_links.py`. Updated: `desktop_app.py`, `test_document_viewer_dock.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, this handoff.
- Limitations: project databases are plaintext and contain selected text/paths; use approved storage. Paths are not automatically relocated. Exact anchors require unchanged source/rendered context; unresolved leaves need a stable native identity. Pending unfinished links are session-local. Other metadata/planning stores remain in QSettings.

## 2026-11-24 - Removing the Viewer read-only badge

- Removed the Source: Read-only badge and its entire header row from the shared Viewer component, reclaiming space in main and detached panes. Removed its unused QFrame import and updated dependent layout assertions.
- Local-only notes/metadata/planning explanations and external-opening confirmation remain unchanged.
- Three targeted toolbar/zoom, detached external-opening and Cancel/confirmed-launch tests passed, exit 0. No executable was rebuilt.
- Modified `desktop_app.py`, `test_document_viewer_dock.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md` and this handoff.

## 2026-11-24 - Read-only reassurance: indicators, local edits and external opening

### Completed

- Implemented only the requested items 1, 2 and 5: persistent Source: Read-only Viewer badge; visible local-only notes/metadata/planning explanations; and confirmation before opening an original file externally.
- Badge uses a palette-styled frame outside the toolbar overflow area and stays with detached/empty Viewer panes. It describes source-write policy, not verified integrity or filesystem locks.
- Save Local Notes, Save Local Overrides and Save Local Plan preserve existing standard button roles, persistence keys and Save/Cancel behavior. Planning notices state that local records are not part of the submitted sequence. Existing metadata field ordering remains unchanged.
- Both external-opening controls route through the existing method, which now explains external editing risk and requires explicit Open with Cancel as the default. Missing-file and failed-launch reporting remain intact.
- No integrity checks, export changes, stricter deployment mode, OS permission changes, new dependencies or source submission edits were added.

### Validation

- Final offscreen command: `python -B -m unittest -q test_document_viewer_dock test_user_notes test_planned_activities test_correspondence_edit test_application_summary test_xport test_non_ectd_content test_study_tagging`: **105 run, 104 passed, one platform skip**, exit 0.
- Tests exercise Cancel/no launch, explicit confirmation from menu/fallback button, detached launches, persistent badge/header layout, local-only notices/custom button text and unchanged source bytes with existing save/cancel/persistence regressions. Pylance found no errors in inspected changed source files.
- Native Windows visual/scaling acceptance remains unverified; no executable was rebuilt. Existing unrelated report-layout and release/signing limitations remain unchanged.

### Files Modified

- Source: `desktop_app.py`, `user_notes_editor.py`, `planned_activity_dialog.py`.
- Tests: `test_document_viewer_dock.py`, `test_user_notes.py`, `test_planned_activities.py`, `test_correspondence_edit.py`, `test_application_summary.py`, `test_xport.py`, `test_non_ectd_content.py`.
- Documentation: `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, this handoff. Git remains unavailable; this is the tool-edit list, not a verified worktree diff.

## 2026-11-24 - Study Tagging Files, navigation, search and inventory

### Completed

- Added typed, bounded/read-only STF parsing, categories/tags/properties, unique backbone-reference resolution and explicit findings for malformed/missing/ambiguous/unsafe/future references. Fragment-only references in existing mock STFs resolve against their containing backbone with a warning.
- Added optional Navigator Study View with actual file-tag groups, current documents, per-sequence document history and source STF entries. Existing document payloads/icons/viewer actions remain in use; plans and non-eCTD content remain directly under the application. Late catalog results preserve planned selection and inline notes drafts.
- Added threaded Study Overview/XML Source previews with clickable existing documents, guarded local links, missing-file errors and stale-result protection. Application-specific search/tree context governs STF resolution, including nested loaded roots and cached previews.
- Added study ID/title/category/tag enrichment to linked-document search in the existing worker; Current Sequence projects history as of that sequence.
- Added Tools > Study Inventory Report with selected applications and existing CSV/Excel/PDF exports. Rows include metadata, STF sequences/source references, document sequence/tags, backbone operation/status and findings. No attachment, submission date, study completion status or source-file edit is fabricated.
- Study lineage uses explicit STF append/replace/delete relationships, never title matching. Independent branches with duplicate study IDs remain separate. Document replacements/appendices/deletions follow the existing backbone lifecycle engine, preserving original historical entries.

### Validation

- Final offscreen command: `python -B -m unittest -q test_study_tagging test_planned_activities test_document_lifecycle test_report_export test_application_search test_define_metadata test_document_viewer_dock test_display_preferences`: **131 passed**, exit 0. Sixteen new STF tests cover real worker search, structured/source previews and document links, missing/unsafe/ambiguous/future references, XML limits/entities, independent study branches, as-of history, STF/document append/replace/delete, notes draft preservation, nested application context, all three exports and source protection. Pylance reported no errors in changed source/tests; shared leaf-reference call sites are signature-compatible. This is targeted regression evidence, not a full-suite or packaged-runtime claim.
- Existing fictional `Mock submissions/ind169441` smoke test (folder now kept in `C:\Users\mmatt\OneDrive\Mock stuff\Mock submissions\`): 10 studies, 10 resolved study-document links, 20 findings (missing file tags and explicitly interpreted fragment-only references). No mock files were modified.
- Qt test waits explicitly process events and release the Python GIL between checks; tight `QTest.qWait` loops delayed worker completion in this Python runtime. A catalog measured about 0.005 seconds synchronously and about 0.021 seconds with event processing/thread scheduling. Test scheduling was corrected rather than increasing production timeouts.

### Files Modified

- Added `study_tagging.py`, `study_ui.py`, `test_study_tagging.py`.
- Updated `desktop_app.py`, `document_lifecycle.py`, `reports.py`, `report_export.py`.
- Updated `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/PROJECT_OVERVIEW.md`, `docs/FEATURE_ROADMAP.md`, `docs/KNOWN_LIMITATIONS.md` and this handoff. Git remains unavailable; this is the tool-edit list, not a verified worktree diff.

### Remaining Limits

- No STF authoring, DTD/controlled-term validation, dataset content parsing or regulatory acceptance conclusions. XML Source is read-only. Source references must remain within the selected application.
- Native Windows scaling/focus/interaction and frozen-executable acceptance remain unverified; no executable was rebuilt. The separate pre-existing report row-wrapping issue was not fixed; no full-suite claim is made. Existing release/signing gates remain unchanged.

## 2026-11-24 - Planned future activities in the application lifecycle

### Completed Today

- Added typed `PlannedActivity`/`PlannedActivitySelection`, local QSettings persistence with UUIDs and rollback/error handling, and Add Planned Activity modal validation. Add Planned Submission is adjacent to Regulatory Submissions Report and defaults to the currently viewed application. No source document/path is fabricated.
- Planned records now join the actual Chronology View timeline by target date, using existing format icons and `(Planned)` titles. Creation inserts one item without collapsing existing descendants. Current View preserves its eCTD grouping and shows date-ordered plans directly under the application. The former top-level Planning/Coming Soon node and Viewer pane are removed.
- Planning's deployment and Display defaults are enabled, at the user's explicit choice; saved choices remain unchanged. Planning can be hidden without deleting records and works with the actual content Display areas disabled.
- Selection shows planned metadata/status and reuses `UserNotesEditor`. Application-wide search includes planning metadata via stable IDs; planned search hits reveal the record without reading/opening/detaching a document. Reports and PDF/Excel/CSV exports include target dates, planned titles, notes and Planned status. Existing Source Type filters continue for actual records; enabled plans have no actual source classification and are included for selected applications.

### Validation

- Expanded command: `python -B -m unittest -q test_planned_activities test_node_icons test_feature_flags test_display_preferences test_non_ectd_folders test_document_viewer_dock test_application_search test_report_export test_user_notes test_document_lifecycle`: 142 run, one obsolete toolbar-list assertion failed; that assertion was updated for the requested action. All other tests passed.
- Final offscreen command: `python -B -m unittest -q test_planned_activities test_node_icons test_document_viewer_dock.DocumentViewerDockTests.test_main_toolbar_library_and_existing_menu_actions test_reports.ReportModelTests test_reports.ReportDialogTests.test_user_notes_are_loaded_wrapped_and_can_be_excluded`: **18 passed**, exit 0. New tests verify real modal validation/Save/Cancel, correct app association, mixed chronology, retained expansion, Current View, notes persistence/failure, real search worker, metadata-only no-I/O behavior, report generation and PDF/Excel/CSV output, stable IDs, visibility, invalid settings and storage rollback. Pylance inspections reported no errors; report-builder call sites are signature-compatible.

### Known Issues / In Progress

- No planning implementation remains in progress. Planning supports creation and notes editing, not full edit/delete, reminders, attachments or conversion to actual records. Native Windows visual/scaling acceptance remains unverified; no executable was rebuilt.
- The previously recorded report row-wrapping regression was not addressed or rerun as a full suite. Do not claim full-suite success or frozen-runtime validation; release/signing gates remain unchanged.

### Files Modified

- Added `planned_activities.py`, `planned_activity_dialog.py`, `test_planned_activities.py`.
- Updated `desktop_app.py`, `node_classification.py`, `feature_flags.py`, `display_preferences.py`, `reports.py`, `report_ui.py`, `report_export.py`, `test_display_preferences.py`, `test_document_viewer_dock.py`, `test_non_ectd_folders.py`, `test_report_export.py`.
- Updated `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/PROJECT_OVERVIEW.md`, `docs/FEATURE_ROADMAP.md`, `docs/DECISIONS.md` and this handoff. Git remains unavailable; this is the tool-edit list, not a verified worktree diff.

### Next Recommended Tasks

- Visually verify creating/revealing plans and notes at narrow dock widths/Windows scaling. Investigate the separate report row-wrapping issue. Add future planning workflows only at the user's direction; preserve metadata-only identities and the existing release process.

## 2026-11-24 - Simplified record summary and inline notes

### Completed Today

- At the user's confirmed scope, record summaries now show exactly Title, File Format, Record Date, Documents, Author, Description and User Notes. Application summaries retain their grouped layout. Metadata maps to real record/model/store values; unavailable values display Not Available, and empty notes display No notes added.
- Removed Data Source, Source Type, Content Origin and Record Format from record-summary rendering. Removed Source Type/Record Format controls from Edit Regulatory Summary while preserving internal classifications and report filtering. Define-XML/FDA Form 1571 detail fields remain in the technical Metadata Panel.
- Added typed Python/PySide6 `UserNotesEditor` instead of TypeScript/React, matching URV's framework. Read-only/Edit Notes/Save/Cancel uses existing QSettings record/sequence keys. Successful saves update the same editor immediately; Cancel restores original text; errors retain the draft and report failure. Storage synchronization failure restores the prior note key. Same-record metadata refresh preserves drafts; selection changes do not transfer drafts. No source files or dependencies were changed.

### Validation / Known Issues

- Final offscreen command: `python -B -m unittest -q test_user_notes test_correspondence_edit test_non_ectd_content test_non_ectd_folders test_define_metadata test_application_summary test_document_viewer_dock test_node_icons`: **113 run, 112 passed, one platform skip**, exit 0. Pylance found no errors in changed Python files; changed save callback call sites are signature-compatible.
- Expanded testing exposed `test_reports.ReportDialogTests.test_long_notes_wrap_when_scrolling_and_resizing`: row 99 remained height 30 instead of greater than default 30. It also failed in isolation; report code was not changed. Other report tests passed in the expanded run. This layout failure remains unresolved and should be investigated separately, without claiming a full passing suite.
- Notes editing requires an available record path; synthetic section/unresolved-file identities were intentionally not invented. Native Windows appearance/scaling acceptance remains unverified. No executable was rebuilt.

### Files Modified

- Added `user_notes_editor.py`.
- Updated `desktop_app.py`, `correspondence.py`, `test_user_notes.py`, `test_correspondence_edit.py`, `test_non_ectd_content.py`, `test_non_ectd_folders.py`, `test_define_metadata.py`, `test_application_summary.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. Git is unavailable; this is the tool-edit list, not a verified worktree diff.

### Next Recommended Tasks

- Visually check the seven-field layout and notes editor at narrow dock widths and Windows scaling settings; separately investigate the report row-wrapping failure. Use the existing release/signing gates for any requested executable rebuild.

## 2026-11-24 - Navigator file-type icons

### Completed Today

- Added `NodeType`, typed `NavigatorNode` and `classifyNode` in `node_classification.py`; added cached `getNodeIcon` rendering in `node_icons.py`. URV is Python/PySide6, so the helpers return `NodeType`/`QIcon`, not TypeScript/React values. No icon library or dependency was added.
- Replaced generic file and document-stack folder icons throughout the Navigator in both views. Parsed four-digit sequences and module XML ancestry are yellow; all other folders are gray, including lookalike folders under configured Non-eCTD roots. File classification uses real paths, not titles. Selection, payloads, sorting and expand/collapse handlers are unchanged.
- Validation: `python -B -m unittest -q test_node_icons test_document_lifecycle test_non_ectd_folders test_document_viewer_dock test_feature_flags` passed 76 tests. `python -B -m unittest -q test_non_ectd_content test_application_search test_display_preferences test_node_icons` ran 61 tests, 60 passed and one platform skip. Both used offscreen Qt; Pylance found no errors in the changed Python files.

### In Progress / Known Issues

- No source implementation remains in progress. Native Windows visual acceptance is not yet verified. Existing packaged executables were not rebuilt; signing and release gates remain unchanged.

### Files Modified

- Added `node_classification.py`, `node_icons.py`, `test_node_icons.py`.
- Updated `desktop_app.py`, `test_non_ectd_content.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, and this handoff. Git is unavailable, so this is a tool-edit list rather than a verified worktree diff.

### Next Recommended Tasks / Notes For Next Session

- Visually check icon legibility/alignment at Windows display scaling settings in both views. Rebuild only through the existing release process when requested.
- Keep eCTD folder detection grounded in parsed hierarchy context; do not classify arbitrary disk folders by names alone. Extend the extension registry and icon styles together for future types.

## Session close-out — 2026-11-15

### Completed Today

- Resolved Non-eCTD export protection after invalid settings recovery and built the unsigned internal Alpha 0.1.0 candidate. Details, affected source files, test evidence, and build hash are in the entries below.
- Assessed code and executable bulk without changing code. The large `desktop_app.py` is a maintainability concern, not proof of dead code. Qt and PyMuPDF account for much of the executable size and are actively used; the software OpenGL library is only a potential packaging optimization.

### In Progress

- No implementation is in progress. The user intends to request additional minor UI changes but has not specified them, and requested no code changes for now.

### Next Recommended Tasks

1. Obtain the user's specific UI requirements before making further changes.
2. Validate the candidate's launch and requested workflows in an authorized, policy-approved Windows environment; rebuild and retest after any subsequent source changes.
3. Consider incremental UI-module separation after alpha validation; defer package-size optimization until its impact and graphics compatibility can be tested.

### Known Issues

- The internal candidate is unsigned and has not been launched or functionally verified. Previous Windows Application Control blocked an unsigned native component; do not bypass policy. Signing, native-component trust, licensing and release qualification remain open.
- Existing roots erased by older Non-eCTD recovery versions cannot be reconstructed automatically. OS read-only source permissions are recommended.

### Files Modified

- Most recent source and documentation changes are listed in the Non-eCTD recovery entry below. The internal build produced `URV_Alpha_0.1.0_Internal/dist/URV.exe`, `dist/BUILD_REPORT.txt`, and build inventories. This close-out updates `docs/CURRENT_STATE.md` and this handoff. Git was unavailable; these are not verified worktree-diff lists.

### Notes For Next Session

- Latest full source suite: 292 run, 291 passed, one skipped. Release-build suite: 11 passed. No tests were rerun for this documentation-only close-out.
- Preserve the internal-candidate label and the production signing gate; do not represent source tests as frozen-executable validation.

## Latest — Unsigned internal alpha candidate

- Built `URV_Alpha_0.1.0_Internal/dist/URV.exe` using the existing `--allow-unsigned-candidate` mode in a fresh, hash-locked Windows x64 CPython 3.15.2 environment. Size 62,899,537 bytes; SHA-256 `BEF58DB51FC16BD8A617D18DFBE4594E8302D80576CC48CC1C1B7225F6C6890E`; Authenticode `NotSigned`. Production signing gate and application functionality were unchanged.
- Static GUI-subsystem, icon, resources, version and ReadStat-exclusion checks passed. Archive inspection also found no NumPy, Narwhals, pandas, SciPy, matplotlib, pytest, Jupyter or bundled build/test packages. The release-build test module passed all 11 tests. Full source suite before this build: 292 run, 291 passed, one skipped.
- The candidate was not launched: prior Windows Application Control blocked an unsigned native component. Frozen startup, UI and workflows remain unverified; use an authorized, policy-approved test environment without bypassing policy. PyInstaller import warnings, dependency/native inventory, hash and signature status are under the candidate's `build/`; `dist/BUILD_REPORT.txt` documents its internal-only status and risks. Signing, licensing, native-binary trust and release qualification remain open.

## Latest — Non-eCTD export protection recovery

- Invalid saved folder lists now block exports before reset; reset first persists a recovery marker containing the original value. The block persists across restarts and reconfiguration until the user explicitly confirms the complete list in the application context menu. All saved optional roots, including disabled/unloaded ones, are checked at export; report workers recheck before replacement. Health/summary temporary workspaces use the same fail-closed check. Previously erased roots without a marker cannot be reconstructed, and OS read-only permissions remain necessary for concurrent changes.
- Source validation: `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest discover -q`: **292 run, 291 passed, one skipped**. The six focused recovery/export suites passed all 76 tests. Coverage includes corruption, durable reset, failed confirmation, multiple applications, reconfiguration, disabled roots, live worker/export rechecks, all report formats, summary export, and Windows native QSettings. Pylance reported no errors in changed Python files. Native UI interaction and packaged behavior remain unverified.
- Changed `non_ectd_folders.py`, `file_security.py`, `application_health.py`, `report_export.py`, `report_ui.py`, `desktop_app.py`, `test_non_ectd_folders.py`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. No executable was rebuilt.

## Latest — Collapsed Navigator defaults

- Removed automatic application and sequence expansion while constructing or refreshing the Navigator. Newly loaded application roots and descendants start collapsed, including mixed or Non-eCTD-only content; existing expanded application roots remain expanded when another application loads. Explicit expand/collapse, search result navigation, Viewer Reveal, and PDF/XML/ICSR/Define bookmarks expand the required record path.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest -q test_document_viewer_dock test_application_search test_viewer_bookmarks test_define_metadata test_icsr_viewer test_non_ectd_folders test_display_preferences test_feature_flags`: **147 passed**, exit 0. Tests cover a 150-sequence synthetic mixed submission, multiple Non-eCTD roots, eCTD disabled, Current View, the Planning placeholder, search results and bookmarks. Pylance diagnostics found no errors in the changed Python files. Native Windows visual testing remains outstanding.
- Changed `desktop_app.py`, `test_document_viewer_dock.py`, `test_application_search.py`, `test_non_ectd_folders.py`, `test_viewer_bookmarks.py`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, and this handoff. No executable was rebuilt.

## Latest — Viewer limits and Non-eCTD settings recovery

- Added typed processing-limit errors and Viewer messages for PDFs exceeding 10,000 pages and XML exceeding 64 MiB; existing limits and valid ICSR handling are unchanged. Invalid per-application Non-eCTD folder JSON is logged, reset to an empty list, and reported before tree construction; users can immediately re-add folders. A failed reset stops loading before a partial tree and permits retry. Source records, other applications' settings, and notes are not reset.
- Full source regression: `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest discover -q` ran **283 tests: 282 passed, one Windows directory-symlink privilege skip**, exit 0. New tests include actual 10,000-, 10,001-, and 20,000-page PDFs, 64 MiB XML boundary/error paths, missing/empty/invalid/valid settings, preserved unrelated settings, reconfiguration, and simulated reset-write failure/retry. The exact-limit XML test does not render 64 MiB in Qt. Pylance diagnostics found no errors in the changed Python files.
- Changed `input_limits.py`, `non_ectd_folders.py`, `desktop_app.py`, `test_viewer_empty_state.py`, `test_non_ectd_folders.py`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. No executable was rebuilt. Signing, policy approval, packaging validation, native interaction, licensing and security-release gates remain open.

## Latest — Startup disclaimer and URV branding

- Updated the startup dialog to URV Alpha 0.1.0 with the requested evaluation/read-only disclaimer and automatic-search option text; its saved preference and startup behavior remain unchanged. Updated main/detached window titles, About menu/dialog, supported-file documentation, and the draft manual to use current branding.
- Retained the existing `eCTD Viewer` QSettings namespace to preserve settings and notes, and internal `freectd-health-*`/`freectd-summary-*` prefixes. Historical archived source and documents were not rewritten; the existing unsigned executable was not rebuilt and retains old UI text.
- Validation: 69 startup, Viewer, display-preference and feature-flag tests passed. Pylance syntax checks passed for the modified Python files. The real startup dialog and multiline checkbox fit in an offscreen Qt check; native Windows visual validation remains outstanding.
- Changed `desktop_app.py`, `test_document_viewer_dock.py`, `Non-eCTD Content - Supported File Types.txt`, `URV_USER_MANUAL_DRAFT.docx`, `docs/PROJECT_OVERVIEW.md`, `docs/CURRENT_STATE.md`, and this handoff. Rebuild and complete signing/policy-approved testing before distributing a new executable.

## Latest — ReadStat removal

- At the user's direction, removed pyreadstat and XPT dataset preview, profiling, and content extraction/search. XPT records remain navigable and openable in the default application; Define-XML metadata remains supported. External applications can modify files.
- Removed pyreadstat and its NumPy/Narwhals dependencies from the locks and license collection; explicitly excluded them from PyInstaller. New builds reject ReadStat components in the bundled inventory and executable archive.
- Built a separate clean, isolated, hash-locked unsigned candidate at `URV_Alpha_0.1.0_no_ReadStat/dist/URV.exe` (62,895,592 bytes; SHA-256 `88085daa3c299e386cb70152a16ba07cb5a0a3f621a3d0b939e6b598ed902757`). Static archive/PE checks passed and no ReadStat was bundled. PyInstaller reported optional/platform-specific missing modules; see the candidate's `build/pyinstaller/urv/warn-urv.txt`.
- Focused source regressions: 120 tests ran, one skipped; additional XPT navigation and archive-exclusion tests passed. Packaged startup and functional testing remain unverified. The candidate is unsigned and not approved for distribution; removal of ReadStat does not prove that other native binaries meet Smart App Control policy. Authorized signing and policy-approved testing remain necessary.

## Latest — Alpha startup failure investigation

- The user's Alpha 0.1.0 startup attempt reached the executable but failed during `pyreadstat` import. CodeIntegrity events 3077/3033 at 14:48 on 2026-11-15 identify the unsigned extracted `pyreadstat\_readstat_writer.cp315-win_amd64.pyd`; the matching archive bytes and flat SHA-256 were verified. Policy `VerifiedAndReputableDesktop` is Windows Smart App Control, not an AppLocker EXE/DLL block.
- `desktop_app.py` and `input_limits.py` import `pyreadstat`; its package imports `pyreadstat.pyreadstat`, which eagerly imports both parser and writer. URV requires its reader for SAS XPORT preview/profile and search, but does not call dataset-writing APIs. Pandas is neither installed nor bundled; the application requests dictionary output. Source-side XPORT/security tests: 22 passed.
- No application or packaging code was changed, and no rebuild was performed. Obtain authorized, trusted signed native components and executable through the release process, verify each against applicable policy, and perform approved packaged testing. Signing the outer executable alone does not establish trust in extracted native binaries. Further policy blocks may surface only after this one is resolved.

## Latest — Draft user manual

- Created `URV_USER_MANUAL_DRAFT.docx` for alpha reviewers, covering introduction, startup, Navigator, loading multiple applications and non-eCTD folders, Viewer, search, summaries, notes, reports and troubleshooting. It describes current source behavior and explicitly identifies the unsigned, unvalidated alpha limitation.
- Verified the document structure, ten contents links and six tables. Rendered it in a separate Word instance and inspected the eight-page layout; the user's existing Word session was left open. No application functionality changed.

## Latest — Alpha 0.1.0 unsigned build candidate

- At the user's explicit direction, deleted and recreated `build/`, `dist/`, and root `__pycache__/`, including prior beta/alpha packages in `dist/`. Built a new 80,774,138-byte windowed `URV_Alpha_0.1.0/URV.exe`, README and release notes. The executable is unsigned, unlaunched and not approved for production or alpha distribution.
- PyInstaller `--clean` used the shared CPython 3.15.2 environment. Installed locked versions matched, but wheel hashes were not reverified and extra packages affected the bundle. Qt hook collection initially included VirtualKeyboard/QML/Quick; the spec now removes that optional plugin and its six DLLs. Static PE/archive checks, exact version metadata, Qt import closure and hash equality of both copies passed. PyInstaller warnings remain in `build/pyinstaller/urv/warn-urv.txt`.
- Source-side feature tests: 131 run, 130 passed, one skipped. Four focused packaging tests passed. These do not validate the frozen application. Existing Application Control blocked an earlier unsigned candidate; this binary was not executed to retry or bypass that policy.
- Next: use the isolated hash-verified build, obtain authorized signing/timestamping, verify post-signing hash and test all requested workflows on an approved Windows machine; review licensing and security. No application functionality changed. Packaging inputs, packaging tests and release documentation were updated.

## Latest — Application Regulatory Summary editor

- Application metadata is now displayed as read-only summary labels. The application context menu and Tools menu open a dedicated staged Save/Cancel editor. Date validation, explicit blanks, source tooltips, suggestion refresh, export, and existing per-application QSettings overrides are preserved; background refresh does not discard unsaved editor text.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest -q test_application_summary test_display_preferences test_correspondence_edit test_user_notes test_reports test_document_viewer_dock test_application_search`: **111 passed**. Native Windows dialog layout and interactions remain to be checked; the packaged executable was not rebuilt.
- Changed `desktop_app.py`, `test_application_summary.py`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, and this handoff. Git was not available on PATH; this is not a verified worktree diff.

## 2026-11-15 — User Notes in Regulatory Submissions Report

### Completed and verified

- Added the checked-by-default Include User Notes option. Sequence and non-eCTD file/folder notes come from the existing per-application settings; disabling the option omits the column and notes from the generated snapshot and invalidates a prior report until regeneration.
- Added paginated PDF export alongside Excel and CSV. On-screen notes wrap with visible-row sizing; Excel wraps note cells and preserves their text within Excel limits. All exports use the generated snapshot and protected atomic output. PDF includes report warnings and the status-placeholder disclaimer; CSV retains spreadsheet formula-injection protection.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest -q test_reports test_report_export test_user_notes test_correspondence_edit test_non_ectd_content test_feature_flags test_display_preferences test_security_boundaries`: **108 tests run, 107 passed, one skipped**, exit 0. Pylance syntax and diagnostics reported no errors; changed report-builder and collector call sites were signature-compatible. A focused PDF rerun confirmed records after multipage notes remain present.
- Measured 10,000-row report display at about 0.005 seconds with long notes using lazy sizing; a 1,000-note settings snapshot took about 0.003 seconds on this environment. Native Windows visual and PDF/Excel application checks remain outstanding.

### Files modified

- Source: `desktop_app.py`, `correspondence.py`, `reports.py`, `report_ui.py`, `report_export.py`.
- Tests: `test_reports.py`, `test_report_export.py`.
- Project memory: `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/KNOWN_LIMITATIONS.md`, this handoff. Git is not available on PATH; this is not a verified worktree diff.

### Next steps

- Check long-note wrapping, PDF fonts/pagination, Excel row heights and export workflows on native Windows. The executable was not rebuilt; release qualification remains outstanding.

## 2026-11-15 — Remove Validation Messages panel

### Completed and verified

- Removed the static Validation Messages dock, its Window-menu entry, saved-layout hooks, vertical sizing, and static validation status label. Parsing, lifecycle warnings, indexing, viewing, and Application Health Check logic were not removed.
- Layout version 5 migrates legacy Qt dock states by removing the obsolete dock placeholder, preserving other dock visibility/floating state and the separate Viewer state. Tests cover old split-search layouts and bottom, tabbed, floating, and hidden Validation Messages layouts, including persisted restart and reclaimed space.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest discover -q`: **264 tests run, 263 passed, one skipped**, exit 0. Pylance syntax and diagnostics reported no errors in the changed Python files. The added reclaimed-space assertion also passed in a focused migration rerun.

### Files modified

- Source: `desktop_app.py`.
- Tests: `test_document_viewer_dock.py`.
- Project memory: `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, this handoff. Git is not available on PATH; this is not a verified worktree diff.

### Next steps

- Verify native Windows layout migration and resizing with existing user settings. The executable was not rebuilt; release qualification remains outstanding.

## 2026-11-15 — Viewer Actions dropdown

### Completed and verified

- Replaced the three icon-only Viewer actions with a single text-labeled Actions dropdown beside Bookmarks. The dropdown retains the same action labels, tooltips, handlers, and per-action availability; it is enabled when at least one action is available. Planning detachment and detached Viewer behavior remain available.
- The offscreen test verifies both labels fit on one row at a 320-pixel Viewer toolbar width, and opens an action through the actual dropdown. `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest -q test_document_viewer_dock test_viewer_bookmarks test_icsr_viewer test_display_preferences`: **78 passed**, exit 0. Pylance reported no errors in the changed Python files.

### Files modified

- Source: `desktop_app.py`.
- Tests: `test_document_viewer_dock.py`, `test_viewer_bookmarks.py`, `test_display_preferences.py`.
- Project memory: `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, this handoff. Git is not available on PATH; this is not a verified worktree diff.

### Next steps

- Check dropdown appearance, tooltips and keyboard navigation on native Windows. The executable was not rebuilt; release qualification remains outstanding.

## Latest — Viewer document actions toolbar

### Completed and verified

- Moved Reveal in Submission Tree, Open in Separate Window, and Open in Default Application from the record-tab menu to the per-pane Viewer toolbar beside Bookmarks. Compact icons retain descriptive tooltips and accessibility names. Close and Close All remain in the tab menu; detached panes retain their toolbar.
- Document action availability follows the active pane, loaded application, and source-file changes. Planning detachment remains available; file-specific actions require a file.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest -q test_document_viewer_dock test_viewer_bookmarks test_icsr_viewer test_display_preferences`: **77 passed**, exit 0. Pylance syntax and diagnostics reported no errors in the changed Python files. The offscreen default Viewer toolbar measured 464 pixels wide with all four actions visible on one row; file deletion and recreation were also tested.

### Files modified

- Source: `desktop_app.py`.
- Tests: `test_document_viewer_dock.py`, `test_viewer_bookmarks.py`, `test_icsr_viewer.py`, `test_display_preferences.py`.
- Project memory: `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, this handoff. Git was not available on PATH; this is not a verified worktree diff.

### Next steps

- Verify native Windows icon appearance, tooltips, keyboard accessibility, file availability updates and separate-window behavior. The executable was not rebuilt; release qualification remains outstanding.

## 2026-11-14 — Chronological regulatory events

### Completed and verified

- Chronology View now interleaves eCTD sequences, immediate Non-eCTD subfolder events and loose root files by date. Folder-event descendants remain nested; undated events sort last. Current View shows source folders directly under applications without a Non-eCTD wrapper. Disabling eCTD switches to Chronology View so remaining Non-eCTD events stay chronological.
- Regulatory Summary and its editor show Record Format as eCTD or Non-eCTD; Non-eCTD technical type remains available separately as File Format. Existing Source Type values, report Type values and saved metadata are unchanged.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest discover -q`: **261 tests run, 260 passed, one platform skip**, exit 0. Pylance syntax and source diagnostics showed no errors; the changed folder-builder signature's resolved call site is compatible. Native Windows appearance and interaction remain unverified.

### Files modified

- Source: `desktop_app.py`.
- Tests: `test_non_ectd_folders.py`, `test_non_ectd_content.py`, `test_document_viewer_dock.py`, `test_feature_flags.py`, `test_display_preferences.py`, `test_correspondence_edit.py`.
- Project memory: `docs/PROJECT_OVERVIEW.md`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/KNOWN_LIMITATIONS.md`, this handoff. Git is not available on PATH; this list is not a verified worktree diff.

### Next steps

- Verify native Windows chronology, event expansion, search/reveal and Display toggles. Folder dates default to filesystem modification dates, not child-document dates; use Edit to set a reliable event date. The executable was not rebuilt and existing release qualification gates remain open.

## 2026-11-14 — Consolidated Non-eCTD folders

### Completed and verified

- Removed the separate Correspondence Display/module switch. Applications now offer Add Non-eCTD Folder and per-folder Show/Remove actions; enabled source folders are grouped under Non-eCTD Records with their nested structures. Search, reports, application-summary inputs, protected exports and Display transitions use the folder list.
- Existing Non-eCTD and Correspondence folder settings migrate once per application, retaining the per-folder enabled state and the old Correspondence Display/deployment restrictions. Old keys and per-record metadata remain intact. Regulatory Summary shows Content origin separately; editable Source Type classifications, including Correspondence, are preserved.
- `QT_QPA_PLATFORM=offscreen` / `python -B -m unittest discover -q`: **260 tests run, 259 passed, one platform skip**, exit 0. Pylance reported no syntax errors in the new folder store, main UI, or new tests; inspected source diagnostics contained no errors. Native Windows folder-menu and interaction testing remains outstanding.

### Files modified

- Source: `non_ectd_folders.py`, `feature_flags.py`, `display_preferences.py`, `desktop_app.py`.
- Tests: `test_non_ectd_folders.py`, `test_feature_flags.py`, `test_display_preferences.py`, `test_application_search.py`, `test_reports.py`, `test_correspondence_edit.py`, `test_non_ectd_content.py`, `test_document_viewer_dock.py`.
- Project memory: `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/KNOWN_LIMITATIONS.md`, this handoff. Git was not available on PATH, so this is not a verified worktree diff.

### Next steps

- On a native Windows desktop, exercise folder add/show/hide/remove, restart persistence, legacy migration, multi-folder search and correspondence opening. Existing release/signing and packaged-runtime qualification gates remain open; the executable was not rebuilt.

## Session closeout — 2026-11-14

### Completed Today

- Viewer/navigation, unified Search, Navigator Display and local User Notes work, security remediation and production-oriented build preparation are recorded below with their focused test evidence.
- Delivered the 21-page [evaluation user manual](../URV_USER_MANUAL.docx), [complete demo ZIP](../URV_DEMO_SUBMISSION.zip) and 14-page [testing guide](../URV_DEMO_SUBMISSION/TESTING_GUIDE.docx). No application code changed for the manual/demo tasks.
- Final demo distribution: 77 files, ZIP 325,039 bytes; SHA-256 `b0faa4e7b8e345fd2b84c4f80dc8de613063da8b46b5ba2f5ab3b7181944b56f`. Final in-place integrity, ZIP hash and relocated extraction/parser checks passed. All 64 integrated source checks passed; additional launcher/settings and negative integrity checks passed.
- Removed task-generation/rendering scratch files. Updated Current State, Known Limitations and development-document references for handoff. This closeout is documentation-only; no application tests were rerun.

### In Progress

- No unfinished implementation or demo-generation task. Production qualification and native Windows UAT remain outstanding, not implicitly completed by source/offscreen tests.

### Next Recommended Tasks

1. Run the testing guide's manual checklist on an approved native Windows environment; record focus/shortcuts, bookmarks, links, detached windows, default-application behavior, Display persistence and source integrity.
2. Complete signing/timestamping, license review, exact-artifact/component scanning and authorized frozen-runtime/network/worker testing per [RELEASE_BUILD.md](RELEASE_BUILD.md). Do not bypass Application Control.
3. Investigate intermittent historical Qt/Python shutdown crashes, then measure larger-data search/rendering/memory before optimization.

### Known Issues

- The one-file candidate remains unsigned and statically inspected; source/Pythonw tests do not establish packaged-runtime approval. The product log marks VirusTotal/Defender evaluation complete, but this closeout did not independently verify scan reports or their exact artifact hashes.
- Demo metadata is URV-compatible synthetic eCTD-style test data, not schema/DTD-validated or agency-ready. Unsupported targets/formats and remaining manual tests are explicitly documented.
- Source Type and Record Format remain distinct; the blanket terminology rename was cancelled. Planning remains a gated placeholder.

### Files Modified / Delivered

- Source/build/security changes and tests are itemized in the feature entries below; these are session records, not a verified Git diff.
- Evaluation deliverables: `URV_USER_MANUAL.docx`, `URV_DEMO_SUBMISSION/` (including guide, helpers, expectations, results and manifest), `URV_DEMO_SUBMISSION.zip`, and `URV_DEMO_SUBMISSION.zip.sha256`.
- Closeout documentation: `docs/SESSION_HANDOFF.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/AI_DEVELOPMENT_RULES.md`. Reviewed `build/release/components.json` as the build-environment inventory; left it unchanged.

### Notes For Next Session

- Start with the authoritative project documents, then this closeout. The dated entries below preserve detailed implementation and validation history.
- Demo launcher uses its own external INI profile and preserves Display choices; normal URV settings are untouched. Keep exports outside source roots. The manifest excludes itself; verification reports 76 hashed files within the 77-file distribution.
- First recommended action: execute and record the manual UAT checklist, without attempting a policy-blocked executable.

## 2026-11-14 — Comprehensive synthetic demo repository

- Created `URV_DEMO_SUBMISSION/` and `URV_DEMO_SUBMISSION.zip` (325,039 bytes; 77 distributed files). Main IND123456 has sequences 0000/0001/0002, regional metadata, actual MD5 leaf/index checksums, Modules 1-5 and resolved new/replace/delete/append lifecycle. IND654321 supplies a second baseline application for search scopes.
- Includes original linked/bookmarked PDFs, heading/bookmark DOCX, ordinary XML, two-case E2B(R3), Define-XML 2.1, real three-row XPORT, synthetic 1571 field data, independent Non-eCTD/Correspondence folders, EML with harmless attachment, XLSX/PNG/JPG external-compatibility inputs, five type-specific search markers, notes targets and blank-file distinctions. Isolated `health_challenges/IND999998` supplies clearly labeled controlled faults.
- `TESTING_GUIDE.docx` is a 14-page Word-verified guide with linked TOC, Feature | Test File matrix, test steps/oracles, limitations and unexecuted manual acceptance checklist. Distinguishes URV-compatible test metadata from standards validation, unsupported non-PDF PDF targets/images/spreadsheets from supported previews, and Record Format from Source type/content ownership.
- `support/expected_results.json`, `support/validation_results.json`, `MANIFEST.json` and ZIP SHA-256 companion support reproducible checks. Source-run validation passed **64 checks**, including real search workers, Display exclusions/reloads, specialized UI previews, notes, exports and unchanged source bytes. Additional launcher smoke tests verified independent external INI settings and lightweight loading when eCTD is disabled; integrity checker rejected changed/missing/extra files on disposable copies. ZIP extraction passed integrity and relocated parser/lifecycle checks, including preservation of empty folders.
- `support/launch_demo.py --urv-source <source-folder>` loads the two baseline applications and independently associates optional areas in `%LOCALAPPDATA%/URV/DemoProfiles/<path-hash>/settings.ini`; it does not modify the ordinary URV profile or application code. `support/verify_integrity.py` is standard-library-only and read-only.
- Not agency-ready or schema/DTD validated. Native mouse-click/default-application/restart UAT and frozen-executable testing remain manual; existing production release gates are unchanged.

## 2026-11-14 — Evaluation user manual

- Created `URV_USER_MANUAL.docx`: 21 pages covering implemented navigation, Display settings, document tabs/windows, search, summaries/metadata, local User Notes, reports/exports, optional content and troubleshooting.
- Includes a title page, Word heading styles, populated linked table of contents, page numbers and seven actual UI screenshots using isolated synthetic records/settings. Appendices provide a shortcut reference, recommended additional screenshots and documentation follow-up topics.
- Clearly labels partial features/placeholders **Under Development**, distinguishes Record Format from Source type and content-area ownership, and explains read-only/local-storage boundaries. No application behavior was changed.
- Opened and saved in Microsoft Word, updated fields/pagination, inspected PDF-rendered pages, corrected table overflow, and verified all 21 pages, seven embedded images, table/page bounds, populated TOC and absence of external resource links. Temporary demonstration records and rendering/generation files were cleaned up.
- This is an evaluation guide based on current source/UI behavior, not validation-ready documentation or production approval. Existing signing, licensing and approved packaged-runtime test gates remain outstanding.

## 2026-11-14 — Production one-file build configuration

### Completed and verified

- Converted `urv.spec` from hidden-console/onedir to **one-file, `console=False`**, output **`dist/URV.exe`**. Added original SVG and 8-size ICO assets, set the Qt application icon from bundled data, and bundled designated assets/templates/config formats plus available runtime license notices. No templates or file-based runtime config currently exist; settings remain QSettings.
- Added `build_release.bat` and `packaging/build_release.py`: isolated short-path environment, locked wheel hashes/transitive dependencies, `pip check`, static PE GUI/icon/Qt/archive verification, inventories/checksum/signature status, no overwrite of existing executable/metadata, and explicit unsigned-candidate gate. Updated the PS helper to delegate to the same implementation. No policy changes, elevation, UPX or root-wide resource copying.
- Added `worker_stdio.py` and `packaging/rthook_worker_stdio.py` to recover inherited QProcess pipes before imports under windowed Python. Main GUI gets null output streams, never a console/log file in repository content. Missing worker pipes fail rather than losing results.
- Actual isolated BAT build succeeded; `dist/URV.exe` is **76,334,898 bytes (~72.8 MiB)**, PE GUI subsystem **2**, with embedded icon and required Qt/PDF/QtNetwork/Windows plugins. No QML/Quick/WebEngine/VirtualKeyboard, application test modules or development packages in the inspected archive. Official NumPy/ReadStat native compatibility helpers remain. `build/release` contains exact bundled resource/native/module inventory, build-environment components, SHA-256 and `NotSigned` status. Fixed and regression-tested space-safe Authenticode path handling after the first build invocation, then verified the actual artifact's signature separately. Earlier distributions were not overwritten.
- **75 final targeted tests passed** across search/health/summary/docking/build modules. Ten new packaging tests verify one-file/windowless/resource configuration, multi-size ICO, no overwrite, signature handling, UTF-8 inherited pipes and real `pythonw.exe` search/health/summary with no attached console and unchanged source bytes. Prior focused build/security run: 25 passed. Pylance Python syntax, BAT static-verification invocation, and PS wrapper syntax passed.
- User deliverables: `urv.spec`, `build_release.bat`, and **`docs/RELEASE_BUILD.md`** with the Qt/plugin/DLL/data inventory, build instructions, resource rules and recommended developer/distribution folder structures. Related Architecture/Current State/Decisions/Known Limitations updated.

### Remaining release gates

- Candidate is **unsigned**, not approved for production. The previous candidate was blocked by Application Control; the new executable was not run to retry/circumvent that restriction. Pythonw source tests are not frozen-runtime verification.
- Obtain authorized signing/timestamping, review licensing (including actual Qt/PySide/MuPDF distributions), scan exact components/artifact, regenerate hashes after signing, and perform approved packaged UI/worker/no-console/network/read-only/temp-cleanup tests. One-file extraction uses `_MEI*` OS temporary directories and needs compatible deployment policy.
- First next action: read `docs/RELEASE_BUILD.md` and complete the signing/testing gates in an approved environment. Do not remove required QtNetwork or hook-required native modules based only on filenames.

## Security review and remediation — latest state

### Completed

- Reviewed read-only behavior, write destinations, network paths, dependencies, input handling, PyInstaller contents, and privacy. User selected **Fix all issues** after the findings. Implemented the source remediations rather than changing the cancelled Source Type terminology feature.
- Added `file_security.py`: pre-resolution decoded reference/network/device/reparse checks; local contained references shared by eCTD, lifecycle and Define-XML; protected export destinations; shared atomic exports. Applied guards to PDF/default-application navigation, sequence loading, optional traversal and library discovery. Exports receive all loaded/configured source roots, including disabled areas. CSV/XLSX, health CSV and summary TXT cannot overwrite source bytes through external hard links. Final follow-up moved health/summary workspaces to `%LOCALAPPDATA%\URV\Temporary`, validating against source roots before any directory creation and reporting overlapping layouts explicitly.
- Added `input_limits.py` and `defusedxml`: bounded XML structure/entities/bytes, DOCX parts/text, PDF size/pages and metadata-first row/column-limited XPORT. Existing encodings and valid/empty-content behavior are preserved within documented limits. DSUR extraction now skips excluded roots.
- Added `privacy_logging.py`: event-location-only logging, no source values/paths/tracebacks, and private native diagnostic routing. Search-worker failures no longer print raw exceptions. Source labels default to PlainText; messages opt into trusted markup only where needed; untrusted metadata/tooltips are escaped. User-facing errors remain explicit.
- Added `worker_security.py`: actual Windows Job Object probe verified 1,073,741,824-byte process memory, 600,000,000 100-ns CPU units (60 seconds), flags 8450; parent QProcess timers enforce 120 seconds and kill only their own child. These are not security sandboxes.
- Pinned direct runtime dependencies, replaced PySide6 umbrella with Essentials/PDF, added SHA-256 runtime/build locks, `urv.spec`, and `build_release.ps1`. Installed `defusedxml==0.7.1`; clean build environment verified all lock hashes/transitive dependencies and `pip check`, and imported the app without Addons/WebEngine.
- Built final unsigned evaluation candidate in `release-security-candidate/dist/URV`, separate from the older `dist/` executable. QML/Quick/WebEngine/VirtualKeyboard binaries are absent; required QtNetwork remains. `components.json` and `bundle-hashes.json` accompany it. Hidden console bootloader preserves worker stdio by design, but packaged worker behavior is not yet verified.
- Full regression command: `QT_QPA_PLATFORM=offscreen` and `python -B -m unittest discover -q`: **244 run, 243 passed, one existing platform skip, exit 0**. After the final workspace-placement follow-up, all **48 focused security/export/health/summary tests passed**. Clean minimal-dependency PDF/bookmark/empty-state run: **37 passed**. Eighteen new security tests cover the original exploits and follow-on hard-link, workspace, tooltip, library/junction, resource and error-redaction boundaries. Pylance helper/main/test syntax and inspected diagnostics passed; PowerShell build-helper syntax passed. The candidate was rebuilt after the workspace change; its final integrity/native-version inventory was regenerated without attempting another policy-blocked execution.

### Blocked / release readiness

- **Not ready for production distribution.** No authorized trusted signing certificate was available. Windows Application Control blocked an attempted candidate search-worker smoke test with **WinError 4551** before execution. No further attempt was made to evade the policy. Packaged health/summary/UI/IPC tests consequently remain unverified.
- PowerShell policy also disallowed running the unsigned build helper. Standard Python/pip/PyInstaller tooling built the candidate without changing policy; the complete helper workflow has only syntax validation, not end-to-end execution.
- Native component/CVE/AV scanning, trusted signing/timestamping, Authenticode verification, post-signing hashes, approved packaged runtime/network/read-only tests, and native Windows visual checks remain external release gates. Public package advisory lookups returned no matches for queried versions, not a native-component safety clearance.
- Residuals: no native-parser/network sandbox; some parsing/rendering remains in-process; ordinary path checks cannot defeat a concurrently malicious filesystem writer. Notes/settings and crash-residual temporary JSON are plaintext. Default applications, clipboard/OS sync and OS crash dumps are outside URV's control. Use OS read-only source permissions and offline deployment policy where required.

### Files and next action

- Source: new `file_security.py`, `input_limits.py`, `privacy_logging.py`, `worker_security.py`, `test_security_boundaries.py`; modified `desktop_app.py`, `ectd_index.py`, `submission_model.py`, `document_lifecycle.py`, `non_ectd_content.py`, `correspondence.py`, `icsr_reader.py`, `define_metadata.py`, `application_summary.py`, `application_health.py`, `report_export.py`, `report_ui.py`, and export/XPORT/feature regression fixtures.
- Build: `requirements.txt`, `requirements-win.lock`, `requirements-build-win.lock`, `urv.spec`, `build_release.ps1`; project memory: Architecture, Current State, Decisions, Known Limitations, this handoff. No commits or machine policy changes.
- First action: obtain an authorized signing/policy-approved test environment, sign the exact candidate, regenerate integrity hashes, then verify packaged startup, PDF viewing, all worker modes, read-only exports and network behavior. Do not retry by disabling Application Control, changing machine policy, or unpacking the executable to bypass approval.

## Completed Today

- Added editable User Notes directly in Regulatory Summary via right-click Edit Notes / Copy Notes / Clear Notes. Dedicated resizable multiline editor has Save/Cancel, Ctrl+S/Esc, and the explicit local-only storage explanation; clearing requires the requested Yes/No confirmation. Copy uses the actual note text, not the empty-state label. Empty notes disable Copy/Clear.
- Reused local QSettings record/sequence `user_notes` keys through `RegulatoryMetadataStore` helpers. Existing notes and metadata editors remain compatible. Optional file/folder and sequence summaries expose the menu; eCTD document selections now expose their own independent notes field. Successful changes update navigator event notes and the summary immediately without source writes or document reloads. Failures are logged and shown explicitly.
- User Notes files: `desktop_app.py`, `correspondence.py`, new `test_user_notes.py`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, and this handoff. Automated tests verify multiline persistence, copy, context-menu wiring, save/cancel, confirmation, sequence/document isolation, shortcuts, save errors, and unchanged source bytes. Native Windows context-menu/editor appearance remains manually unverified.
- User Notes validation: `python -m unittest -q test_user_notes test_correspondence_edit test_reports test_display_preferences` passed all 47 tests, exit 0.

- Implemented persistent Navigator Display controls above the view selector/tree. Available eCTD, Non-eCTD, and Correspondence selections default on; Submissions Planning defaults off and is exposed only when its internal deployment flag permits it. Unavailable controls are hidden without changing saved preferences. eCTD remains internally available, independently of its user selection.
- Display selections now gate optional service initialization, startup/library record loading, navigation, document opening/indexing, search candidates and worker roots, reports, and summary inputs. eCTD-off applications retain folder identity without parsing index XML; toggling off releases parsed data and toggling on reparses it. Empty application roots are hidden. Source files and metadata overrides are preserved.
- Disabling cancels search/summary work, clears results/index caches, rejects stale task completions, and closes affected main/detached panes, with discard/cancel confirmation for modified editable content. Unaffected panes stay open. Active per-file extraction finishes before the transition returns. Planning opens a reusable, detachable Coming Soon Viewer page with the requested future-capabilities text; disabling removes the node and pane.
- Fixed the summary worker's index-reparse path to retain explicit optional-folder/exclusion limits. Derived summary caches are partitioned by effective content profile while user overrides remain shared. eCTD directory searches and FDA-form extraction exclude configured optional roots, including nested disabled content.
- Validation: final affected run `python -m unittest -q test_display_preferences test_feature_flags test_application_search test_application_summary test_reports test_document_lifecycle test_document_viewer_dock test_non_ectd_content test_viewer_bookmarks test_viewer_empty_state test_define_metadata test_icsr_viewer` ran 177 tests: 176 passed, one platform skip; exit 0. The new Display suite has 21 tests, including actual worker searches, nested-root exclusion, active indexing cancellation, persisted startup behavior, service/scan gating, failed save/reload handling, unsaved confirmation, and Planning menu detachment. Pylance syntax checks passed for all changed Python files; inspected diagnostics had no errors and resolved `load_submission` callers were signature-compatible. Native Windows visual verification remains outstanding.
- Display feature files: `display_preferences.py`, `feature_flags.py`, `submission_model.py`, `desktop_app.py`, `application_summary.py`, `test_display_preferences.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/DECISIONS.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. No dependency changes, commits, or packaged-executable rebuild.

- 2026-11-14: Superseded the split-search layout below with a unified Search tab, first in the top right tab strip: Search, Regulatory Summary, Metadata Panel. The same query/navigation/scope/statistics/status/progress widgets sit above the result tree, which expands and scrolls in the remaining space. Removed the separate Search Controls and Search Results docks/menu entries; Validation Messages stays at the bottom.
- Selecting Search focuses its enabled query after tab activation; Ctrl+F from main/detached Viewers reveals the unified workspace. Existing search algorithms, scopes, highlighting, results, and previous/next behavior are unchanged. Layout version 4 migrates version-3 and earlier layouts while preserving unrelated docks and embedded Viewer state.
- Validation: 49 search/docking tests passed, exit 0; Pylance source/test syntax checks passed. Coverage includes unified tab order, control/result ownership and geometry, query focus, visible results during navigation, old split-layout migration, persisted Search visibility, and detached Ctrl+F. Native Windows visual verification remains outstanding. Files: `desktop_app.py`, `test_application_search.py`, `test_document_viewer_dock.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, and this handoff.

- 2026-11-14: Modernized the right pane with top-positioned tabs ordered Regulatory Summary, Metadata Panel, Search Controls. Moved existing query/scope/navigation/statistics/progress widgets into Search Controls; kept the result tree in the separate bottom Search Results dock. Query field plus compact accessible previous/next arrows is the first row; Search Scope follows immediately. Removed the static "Enter text to search" prompt, including after clearing a search.
- Preserved live search algorithms, scopes, highlighting, result generation, and navigation. Ctrl+F reveals both docks and focuses the moved query, including from detached Viewers. Added Search Controls to Window-menu visibility and state saving; version-3 layout migration restores the requested right tab order without resetting other docks or embedded Viewer state.
- Validation: 48 search/docking tests passed, exit 0. Added top-tab ordering/visibility/geometry, compact row hierarchy/resizing, legacy layout migration, and version-3 visibility restoration coverage; updated moved-widget ownership, Ctrl+F, and cleared-query expectations. Pylance syntax checks passed and source diagnostics reported no errors (unused-variable hints only). Native Windows appearance remains manually unverified.
- Right-pane feature files: `desktop_app.py`, `test_application_search.py`, `test_document_viewer_dock.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, and this handoff. No new case-sensitivity options or search action buttons were added because none existed.

- 2026-11-14: Implemented Smart Bookmarks behavior with a single checkable Bookmarks action in each Viewer toolbar. Empty/loading/error navigation stays hidden with a disabled toggle; populated PDF outlines, Define-XML dataset/document links, and ICSR navigation auto-open. Added DOCX heading/named-bookmark and ordinary-XML hierarchy navigation using source-text positions; existing source records and read-only previews are preserved.
- Manual toggle choices survive updates on the same active document; switching records or reloading re-evaluates automatic visibility. Detached panes retain the controller/toolbar. Manual splitter widths persist in QSettings under `viewer/bookmarks_width`; automatic layout changes do not overwrite the saved preference. Default width is 180 pixels, subject to available space.
- Added `test_viewer_bookmarks.py` with 17 tests for PDF/Word/XML/Define-XML/ICSR navigation, toggles, same-document override, reload/tab switching, detached windows, stale async results, empty/corrupt records, Unicode positions, and persisted widths. Updated the existing Viewer toolbar-layout test. Affected suites ran 124 tests: 123 passed, one existing Windows symlink-permission skip; exit 0. Pylance source syntax checks passed, inspected diagnostics had no errors, and all 12 resolved constructor call sites were signature-compatible.
- Smart Bookmarks files: `desktop_app.py`, `non_ectd_content.py`, `test_viewer_bookmarks.py`, `test_document_viewer_dock.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. Native Windows appearance/focus/splitter ergonomics remain manually unverified; legacy DOC parsing was not added.

- Implemented internal module flags using the existing QSettings store: Non-eCTD and Correspondence default enabled; Planning defaults disabled; eCTD cannot be disabled. Flags are frozen at startup, with explicit invalid-configuration errors and no end-user flag controls or new toolbar buttons.
- User-selected folder migration: the legacy shared folder belongs to Non-eCTD; Correspondence uses the independent `correspondence_content` namespace. Optional content services, scans, navigator records, search worker roots, report snapshots, and summary worker inputs are gated. Shared eCTD record/sequence metadata persistence is separated into `RegulatoryMetadataStore`. Combined optional-folder chronology is preserved.
- Added 16 feature-flag tests covering all eight flag combinations, initialization, startup loading, menus/navigation, path association, search/summary worker requests, legacy configuration, eCTD overrides, invalid/overlapping roots, and exclusion of links into another module root. A 127-test affected regression run passed 126 with one existing Windows symlink-permission skip, exit 0. After the final guard for stale optional configuration when both modules are disabled, 17 focused tests passed, exit 0. Pylance source syntax checks passed; inspected diagnostics had no errors.
- Feature files: `feature_flags.py`, `correspondence.py`, `desktop_app.py`, `non_ectd_content.py`, `application_summary.py`, `test_feature_flags.py`, and the startup fixture in `test_document_viewer_dock.py`. Updated architecture, current state, decisions, limitations, and this handoff. Configuration keys, migration, restart requirements, and internal folder association are documented in Architecture.

- 2026-11-11: Standardized empty Viewer states with a reusable centered `EmptyContentPanel`, the exact message "No content is available for this file.", file type, and optional reason. Covered zero-byte files, blank extracted Word/text/XML/email content, HTML without visible body content, PDFs with no pages, empty Define-XML inventories, and ICSR reports/raw source without displayable content. Existing content rendering and distinct corruption errors are retained.
- Added `test_viewer_empty_state.py` with 12 tests, including valid content, corrupt Word/PDF/ICSR files, raw XML preservation, navigator opening, detached panes, and unsupported-format reasons. A focused 99-test run passed 98 with one skip before the final Define-XML loading adjustment. The final combined run had one PDF-search page-navigation assertion failure; that test passed on rerun together with the final empty-state/Define-XML tests (29 passed, exit 0). No syntax errors were reported by Pylance.
- Empty-state feature files: `desktop_app.py`, `non_ectd_content.py`, `test_viewer_empty_state.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, `docs/KNOWN_LIMITATIONS.md`, and this handoff. Legacy DOC/MSG content parsing was not added; the panel reports preview limitations accurately.
- 2026-11-11: Added the Viewer record-tab context menu: Open in Separate Window, Open in Default Application, Reveal in Submission Tree, separator, Close, and Close All. Actions target the clicked tab rather than the active tab. Reused existing detachment, platform file association, and tab-close behavior; no toolbar buttons were added.
- Added tab-to-navigator synchronization and shared tree lookup/selection for reveal. Explicit reveal expands parents, selects and scrolls to eCTD or lifecycle/non-eCTD records, and falls back to Chronology View for historical records. Zoom, text selection, search state, and ICSR report state are preserved.
- Close All closes the main tab strip only and leaves detached windows open. The current Viewer is read-only; a discard/cancel safeguard detects editable, modified text documents without prompting for read-only content updates. Closing a detached window still returns its pane to the main Viewer.
- Added 11 Viewer tests and exercised the tab menu with an actual ICSR fixture. Focused suites ran 93 tests (92 passed, one skipped); the final regression run passed 46 tests, both exit 0. Pylance syntax checks passed. Changed for this feature: `desktop_app.py`, `test_document_viewer_dock.py`, `test_icsr_viewer.py`, `docs/ARCHITECTURE.md`, `docs/CURRENT_STATE.md`, and this handoff.
- Completed a code-quality review and limited Phase 1 cleanup: removed confirmed unreachable code and an unused import, made small local naming improvements, and preserved public APIs. Added synthetic XPORT and sequence-statistics tests. The PDF hover failure was reproduced as a floating-dock test cleanup issue and the test cleanup was corrected.
- Recorded synthetic performance measurements in [PERF_BASELINE.md](../PERF_BASELINE.md); no performance optimization was performed. See [CODE_QUALITY_REVIEW.md](../Code%20clean%20up%20files/CODE_QUALITY_REVIEW.md) for remaining findings.
- Made Application Library the leftmost main-toolbar action and opened the existing library panel in a reusable independent top-level window without replacing the main workspace.
- Standardized recognized displayed dates as `YYYY MMM DD` using `date_display.py`, retaining stored values, chronological behavior, and unrecognized or partial source values.
- Added asynchronous Excel and UTF-8 CSV export for the generated Regulatory Submissions Report, including application labels, date cells where representable, and spreadsheet formula safety.
- Fixed Current Sequence search to honor the navigator-selected sequence and include associated records; added recognized ICSR XML and metadata coverage, actionable results, and document reuse/navigation.
- Consolidated visible search controls and previous/next navigation in the Search Results dock. Ctrl+F focuses Current Document search, including from detached viewers. ICSR results open the Safety Report by default; Raw XML remains an explicit option.
- Updated current-state, architecture, decisions, limitations, and this handoff documentation for the end of day.

## In Progress

- No feature implementation is recorded as in progress. Investigation of intermittent Qt/Python shutdown crashes and manual native-Windows UI verification remain outstanding.

## Next Recommended Tasks

1. Investigate intermittent Qt/Python interpreter-shutdown crashes without masking test or process failures.
2. Verify Navigator Display layout/toggling and the Planning page, library/search focus, Viewer tab context-menu placement, tree reveal, shortcut behavior, detached windows, and stacking on a native Windows desktop.
3. Measure end-to-end search rendering, cancellation, and parent-process memory; profile navigator refresh and XPORT handling with larger, wider synthetic datasets and slower storage before optimizing.
4. Prioritize remaining quality-review findings and URV branding as directed. Security remediation, the candidate build and evaluation manual are complete; qualification gates and manual acceptance testing remain open.

## Known Issues

- The final Display affected-suite run completed 177 tests: 176 passed and one platform skip; exit 0. An earlier full suite completed 139 tests: 138 passed and one was skipped for Windows symlink privilege; exit 0. Some historical runs passed assertions but exited abnormally during interpreter shutdown; the root cause remains unresolved.
- Search metadata and sequence associations for non-eCTD records reflect the populated navigator. Refresh it for newly added records. Unsupported or unreadable formats may not be searchable; scanned PDFs have no OCR.
- The Regulatory Submissions Report's status is a placeholder, not a validation finding. Exports contain the generated table, not warnings or the placeholder explanation; PDF export and printing are not implemented.
- Excel row and cell-text limits apply; dates before 1900 are exported as text. CSV formula-like values are prefixed with an apostrophe.
- The one-file candidate is unsigned and has not completed authorized frozen-runtime testing; future source changes require a separate rebuild. URV remains a review aid, not a formal validator.
- Git is unavailable on PATH and was not found in the standard installation locations checked. The worktree, diffs, and ownership of unrelated changes were not verified.

## Files Modified

Recorded session edits, not a verified Git diff:

- Source and dependencies: `desktop_app.py`, `ectd_statistics.py`, `date_display.py`, `reports.py`, `report_ui.py`, `report_export.py`, `spreadsheet_safety.py`, `application_health.py`, `application_summary.py`, `requirements.txt`.
- Navigator Display additions/edits: `display_preferences.py`, `feature_flags.py`, `submission_model.py`, `desktop_app.py`, `application_summary.py`, `test_display_preferences.py`.
- Tests: `test_application_search.py`, `test_document_viewer_dock.py`, `test_pdf_selection.py`, `test_xport.py`, `test_ectd_statistics.py`, `test_date_display.py`, `test_reports.py`, `test_report_export.py`, `test_application_health.py`, `test_application_summary.py`, `test_correspondence_edit.py`, `test_non_ectd_content.py`, `test_icsr_viewer.py`.
- Documentation and review artifacts: `Code clean up files/CODE_QUALITY_REVIEW.md`, `Code clean up files/Remediation roadmap.docx`, `PERF_BASELINE.md`, `2026_11_07 USER MANUAL DRAFTING.txt`, `docs/CURRENT_STATE.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/SESSION_HANDOFF.md`.

Timestamps also show other files changed today; timestamps do not establish authorship or whether those edits belong to this session.

## Notes For Next Session

- Bookmark availability/visibility lives in `DocumentViewerPane`, not main-window-only state. New viewers should populate their navigation source and call `_refresh_bookmarks`; asynchronous PDF model updates are already connected. Do not reset manual state on routine status/focus refresh for the same record. Keep `viewer/bookmarks_width` writes confined to manual splitter movement, and pass the main window's QSettings to new panes.

- Module ownership is folder-based, not inferred Source Type. Existing records retain their classifications and shared metadata/report filter choices. Global flags are deployment configuration, not licensing enforcement. Separate `display/*` preferences cannot override deployment availability. Planning has only its gated opt-in placeholder, not business services. Correspondence folder association is internal; Non-eCTD folder actions require both deployment availability and Display selection.
- Preserve `records_loaded=False` lightweight application discovery when eCTD is deselected. Do not reintroduce index parsing through library, summary, health, or search paths. Keep optional-root exclusions when rebuilding worker requests, profile-partition derived summary suggestions, and discard cancelled index generations even if the area has since been re-enabled.
- Preserve the separation between always-available `metadata_store` and optional `_content_services`; the legacy `correspondence_service` attribute points to the enabled Non-eCTD service or is `None`. Equal/nested module roots are rejected before optional scans, with explicit notification; both-disabled deployments ignore stale optional roots. Keep other-root exclusions in tree, service, search, and summary traversal.

- Empty states reuse one component rather than a separate design per format. PDFs with pages, including scans and blank pages, continue to render normally. Nonempty DOC/MSG and future unsupported formats are not classified as empty source files.
- Viewer tab menu and Close All are implemented. Close All does not close detached windows; closing those windows returns the existing pane to the tab strip. No record-editing or source-saving workflow was added. Native menu placement/stacking still needs manual verification.
- Preserve existing settings, source records, search scope and completeness, report snapshot/export behavior, and XPORT decoding unless a change is explicitly approved. Source Type and Record Format are separate.
- The performance baseline is exploratory, warm-cache synthetic data; it does not measure GUI search rendering or parent-process memory.
- Follow the user's documentation policy: update the handoff at session end; update other project memory at an explicit end-of-day update or when otherwise warranted.
- Suggested first prompt: Read `docs/AI_DEVELOPMENT_RULES.md` and this handoff, then ask which priority to pursue.

### End-of-Day Update

When invoked, inspect source changes first; if Git is unavailable, state that and use session history and timestamps without claiming a verified diff. Update current state, architecture only if changed, decisions only for durable decisions, and limitations when needed. Overwrite this handoff with completed/in-progress work, next tasks, known issues, changed files, and next-session notes. Do not modify application code as part of the documentation-only workflow.
