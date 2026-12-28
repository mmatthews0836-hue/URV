# Progressive Application Loading — Assessment and Implementation Plan

Status: Phases 1-5 are implemented and tested at source level. Phase 5 keeps one startup parse stream by deferring the library scan until restore finishes and by reusing already loaded models. Source release smoke checks pass. Native visible UI, OneDrive hydration, and packaged executable validation remain outstanding because no packaged build is present in this workspace.
Scope: reduce the time from T0 (user clicks OK in the initial startup notice) to the main window becoming usable.
Source inspected: `dev/desktop_app.py`, `dev/workspace_applications.py`, `dev/snapshot_startup.py`, `dev/metadata_cache.py`, `dev/feature_flags.py`, `dev/PERF_BASELINE.md`, `dev/docs/ARCHITECTURE.md`, and the `dev/test_*.py` suite.

Label key used below:
- **Confirmed**: observed directly in the source code or existing project documents.
- **Hypothesis**: requires measurement before acting on it.
- **Recommendation**: proposed change, not yet implemented.
- **Risk / Open question**: needs a decision or verification.

## A. Current startup sequence and dependency map (Confirmed)

Call chain: `main()` (`desktop_app.py`) -> `_run_gui()` -> `EctdWindow.__init__()` -> `window.show()` -> `qt_application.exec()`.

1. `main()` creates `QApplication`, shows `StartupSplash`, validates runtime resources (`_validate_runtime_resources`), creates `UserDataManager(register_session=True)`, loads and validates settings (`_prepare_startup_settings`), then calls `_run_gui()`.
2. `_run_gui()` shows the modal startup notice (`QMessageBox`, "Welcome to URV Beta 0.4.2") and waits in `startup_notice.exec()`. The moment it returns is **T0**.
3. `_run_gui()` then constructs `EctdWindow(...)` **completely** before calling `window.show()`.
4. `EctdWindow.__init__()` order:
   - Window style, widget shell and state fields.
   - Service and configuration loading: `LicenseManager`, `PreferenceSettings`, `ReviewDataBridge`, `IdentityRegistry`, `EntityDataBridge`, `HiddenRecordStore`, `RecordLinkController`, `FeatureFlags`, `DisplayPreferences`, `RegulatoryMetadataStore`, `NonEctdFolders`, `RegionalAdapterRegistry`, `DmsSourceStore`, and `CorrespondenceService` (when non-eCTD is enabled).
   - Optional snapshot load only when `FeatureFlags.enable_snapshot_startup` is true (default false).
   - `ApplicationLibraryPanel(...)` constructor. On the normal path (`cached_applications is None`) the constructor calls `self.scan()`.
     - `scan()` starts `LibraryScanTask` (a `QRunnable` on `QThreadPool.globalInstance()`) and waits in a nested `QEventLoop` with the modal `LibraryScanDialog`.
     - The worker walks every configured library root, then calls `load_submission()` on every detected application (`include_records` follows the `display/ectd` setting), and refreshes registered workspace applications.
     - `_apply_library_scan()` finalizes on the UI thread.
   - Navigator tree, viewer dock/tabs, menus, status bar, document tab setup.
   - Workspace restore: `_restore_workspace()`.
     - Reads `workspace/session` (or falls back to registered workspace applications when no session exists).
     - Builds a `WorkspaceRestoreJob` list in saved session path order. For a workspace product, its linked `ectd_sources` jobs are inserted before the product's own job.
     - If there are jobs, creates the modal `WorkspaceRestoreDialog` (`setWindowModality(ApplicationModal)`), calls `dialog.start()`, then blocks in `dialog.exec()` until all jobs finish.
     - Each job runs the same existing pipeline: `SubmissionParseTask` (worker thread) -> `UnindexedScanTask` (worker thread, for eCTD with sequences) -> UI-thread incremental tree construction generator (`SubmissionParseDialog._continue_construction`, batches of 25 steps or 8 ms) -> optional indexed PDF inspection in a `QProcess` subprocess -> per-application tree finalization.
     - After all jobs, `finalize()` restores expanded and selected items and logs counts. Failed jobs create `UnavailableWorkspaceApplication` items and the method then shows a modal `QMessageBox.warning` if any errors exist.
   - `UiZoomController` is created.
5. Back in `_run_gui()`, `window.show()` runs (**T1 today**), the splash closes, and `qt_application.exec()` starts the main event loop.
6. There are currently **no application-startup background jobs** after the event loop starts. Later background work (search, Define-XML, datasets, viewer rendering, reports) is user-triggered.

Dependency map:

```
T0 (OK clicked)
  |
  v
EctdWindow.__init__
  |-- settings/services (LicenseManager, PreferenceSettings, HiddenRecordStore, ...)   [UI thread]
  |-- ApplicationLibraryPanel.__init__
  |     '-- scan(): LibraryScanTask [worker] -> modal wait -> finalize [UI thread]
  |-- widgets/docks/menus/status                                                       [UI thread]
  |-- _restore_workspace
  |     |-- read session / registered apps                                             [UI thread]
  |     '-- for each job in saved order (linked sources before parent product):
  |           SubmissionParseTask [worker]
  |             -> UnindexedScanTask [worker]
  |               -> tree/lifecycle construction generator [UI thread batches]
  |                 -> indexed PDF inspection [QProcess subprocess]
  |                   -> per-app finalize                                             [UI thread]
  |     '-- finalize expanded/selected state, error warning                            [UI thread]
  '-- UiZoomController
  |
  v
window.show()  == T1 today (equals T2 and T3)
  |
  v
event loop
```

Dependencies between steps (Confirmed):
- First application usability depends on: parse -> unindexed discovery -> UI tree construction (including eSTAR inspection, hidden records, identities, product tree finish).
- A workspace product job depends on its linked eCTD source jobs being processed first (the job list encodes this by ordering).
- Saved expanded/selected state and workspace empty-state depend on loaded tree items.
- Library scan is largely independent of workspace restore. Restore reads the session and `workspace_applications.get()` directly; the scan does not supply session paths. Both use `product_id_store`/`QSettings`, so they share state but have no ordering dependency today.
- Snapshot startup is an optional, synchronous alternative to `_restore_workspace()`.

## B. Identified startup bottlenecks (Confirmed unless marked)

1. **The main window is shown only after everything finishes.** All workspace restoration happens inside `EctdWindow.__init__` before `window.show()`. T1, T2 and T3 currently occur together.
2. **Modal workspace restore of every application.** `WorkspaceRestoreDialog.exec()` holds the startup path until all jobs finish; it cannot be cancelled and explains why there is no "work while loading" today.
3. **Synchronous library scan in the panel constructor.** `ApplicationLibraryPanel.__init__` calls `scan()`, which walks every library root, parses every detected application with records, and waits in a nested event loop. This is application discovery, and it runs before workspace restore and before the window is shown.
4. **Duplicate discovery and parsing.** `LibraryScanTask` parses library applications; workspace restore parses saved workspace applications again. `UnindexedScanTask` walks each application tree again. `PERF_BASELINE.md` also records that a linked folder was traversed twice at the time of measurement and that linked-folder record/directory collection is now one walk.
5. **UI-thread work during restore.** Tree construction (batched at ~8 ms, but total time adds up), timeline sorting, hidden-record application, identity registration, navigator projection refresh, `_remember_product_order` (a QSettings transaction per application), and finalization. `ARCHITECTURE.md` notes a previously observed stall in `_remember_product_order` with a corrupt registry.
6. **Indexed PDF inspection for eSTAR** runs through a subprocess for each restored eCTD application; this is slow I/O and may hydrate OneDrive online-only files. It is not bounded per application except by the worker limits in the subprocess path.
7. **Blocking cursor in `_prepare_startup_settings`** and QSettings sync writes are small but synchronous on the UI thread.
8. **Measurement note (Confirmed):** `startup_started` in `_run_gui()` is adjusted to include the time spent waiting in the startup notice, so the existing "startup" timing starts before the notice and includes user wait time. A new T0 timestamp right after `startup_notice.exec()` is needed.
9. **Hypothesis:** on large libraries, the library scan cost can exceed the workspace restore cost. On a typical saved workspace, duplicate parsing of the same applications is likely a large share of total time; measurement is required.
10. **Hypothesis:** PDF inspection and OneDrive hydration are the largest variable costs for large eCTD applications; not measured here.

## C. Proposed progressive-loading architecture (Recommendation)

Core idea: separate **UI construction** from **application initialization**, and let startup run as an explicit, observable job queue instead of a modal wait inside the constructor.

Components:
1. **Show the window first.** `EctdWindow.__init__` builds the empty shell, services, widgets, menus and docking state only. `_run_gui()` calls `window.show()` right after construction. The window displays an explicit loading/empty state (first application "Queued/Loading", status bar progress) instead of blocking.
2. **`ApplicationLoadingController` (new, small, owned by `EctdWindow`).** It owns:
   - the existing `WorkspaceRestoreJob` list construction (extracted from `_restore_workspace` without changing job ordering);
   - a priority queue of application keys with state transitions;
   - reuse of the existing `SubmissionParseTask`, `UnindexedScanTask`, UI-thread construction generator, and indexed PDF subprocess flow;
   - a dedicated `QThreadPool` for background parsing/discovery with a conservative thread count (recommended: 2 slots total, background jobs limited to 1 concurrent; a foreground request may use the other slot). Do not use `QThreadPool.globalInstance()` for long startup jobs, so viewer, search and dataset workers are not delayed.
   - UI-thread construction runs through `QTimer.singleShot(0, ...)` batches, reusing the existing 25-step / 8 ms logic, so the event loop stays responsive.
3. **Loading state is separate from `_loaded_applications`.** `_loaded_applications` keeps its current meaning: only ready applications. A new map (for example `_application_load_states`) holds state, phase text, error text and generation per application key. Existing code paths, search and reports therefore continue to see only ready applications.
4. **Non-modal progress.** Reuse the status bar and navigator placeholders for progress. Do not use modal dialogs for normal background loading. Keep the existing `WorkspaceRestoreDialog` available for explicit foreground restore/refresh flows and as the fallback behind an internal flag.
5. **Ordering preserved.** The controller consumes the same ordered job list as today. Background jobs start in that order. The first loadable job gets the first start. Existing navigator ordering (including `product_order` ranking) is unchanged.
6. **Feature flag and rollout.** Add one internal `FeatureFlags` field (for example `enable_progressive_startup`, default false) so the existing synchronous path stays intact for rollback and for the first implementation phases. No new dependency is needed: Qt `QThreadPool`, `QRunnable`, `Signal`, `QTimer` and `QProcess` are already used throughout URV.
7. **Existing `SubmissionParseDialog` and `WorkspaceRestoreDialog`** remain for explicit "open application" and refresh flows. For the progressive path, factor the shared construction/continuation logic into a helper rather than duplicating it.
8. **Library scan moved off the critical path** (later phase): `ApplicationLibraryPanel` should be constructible without a blocking scan; trigger the existing scan after the window is shown (and preferably after the first application becomes usable), or reuse already loaded models. Preserve the library panel's existing UI and error reporting.

Why this fits the current code: the expensive pieces (parsing, unindexed discovery, indexed PDF inspection) already run off the UI thread; the UI construction generator already yields in small batches; and worker results already arrive through Qt signals. The change is mainly in **where the work is triggered from and what the UI waits for**, not in the parsers.

## D. First-application readiness criteria (Confirmed + Recommendation)

**What "first application" means today (Confirmed).** At startup, URV loads the applications saved in `workspace/session` (`paths` list, plus product `ectd_sources`), not the sorted rows of the Application Library.
- `_restore_workspace()` builds jobs in saved session path order. A workspace product's linked eCTD sources are inserted before the product job.
- The navigator then sorts top-level products by the saved `product_order` rank (`_product_order_ranks`); non-product top-level items keep insertion order.
- The Application Library list is sorted by identifier/name/folder and is a discovery list, not the startup load list.
- Therefore "first application" should be defined as **the first loadable job in the existing restore job list**, preserving current order. Do not re-sort the queue.

**Can URV do A–E?**
- A. Identify the first application: yes, from the first `WorkspaceRestoreJob` entry (job order already computed).
- B. Initialize it before the others: yes, using the existing parse -> discovery -> UI construction pipeline.
- C. Build its navigation tree and metadata: yes, the existing incremental generator builds the current navigator view's tree for one application; Study metadata is already deferred with a "Loading study metadata..." placeholder.
- D. Open the main window once it is usable: yes. Recommended sequence is to show the window earlier (T1) with an explicit loading state, then mark the first application READY (T2). If the product decision is that the window must appear only when the first application is ready, the same controller still supports that by showing the window after the first job; this is an open question (see L).
- E. Immediate navigate/open documents: yes, because the first application follows the same complete pipeline as today before it is marked READY and selected.

**READY criteria (Recommendation, matching current behavior):**
1. Model loaded (`load_submission` or `refresh_submission` succeeded, or workspace product refreshed).
2. Unindexed discovery completed successfully (current dialog fails the application on discovery failure; preserve this unless changed deliberately).
3. Tree item built in the current navigator view: sequences/sections/documents, non-eCTD content, unindexed content, indexed eSTAR events, hidden records applied, identities registered, product tree finished.
4. Application is recorded in `_loaded_applications` with a valid `tree_item`; the window can select it, update title/status bar/refresh action, and open its documents.
5. Deferred pieces that already exist today (for example Study catalog loading) may remain deferred.

**Zero configured applications:** if the session is empty and there are no registered applications, the controller has no jobs. `_update_workspace_empty_state()` must still run, the empty-workspace state must be visible, and the window must open normally. Do not leave a spinner or "Loading" indicator showing.

## E. Background loading and prioritization design (Recommendation)

**Existing infrastructure to reuse (Confirmed):** `QRunnable` + `QThreadPool` (global instance currently), `QObject` signal classes (`SubmissionParseSignals`, `LibraryScanSignals`) for queued delivery to the UI thread, `QProcess` for subprocess workers (search, summary, PDF comparison, DOCX render, product relevance, published output, indexed PDF inspection), `QTimer.singleShot` for UI batching, and the `abandoned`/generation pattern used by `SubmissionParseDialog` and `_search_generation`. No `QThread`/`moveToThread` is used. No third-party dependency is needed.

**Queue and priorities:**
- Priority classes: Foreground user request > First startup application > Background startup jobs (in existing saved order).
- Data structure: a small controller-owned ordered queue keyed by application key (`_application_key`, resolved path casefold). Each entry: key, job/model, priority, generation, state.
- Scheduling: dedicated `QThreadPool` with `maxThreadCount = 2`. Background startup runs at most one parse/discovery at a time. A foreground request (user selects or opens an application) may start in the second slot while a background task is still running.
- UI-thread construction: one active generator at a time on the UI thread. A foreground generator preempts a background generator between Qt batches (the background generator is resumable and stays hidden in its staging tree). Background construction runs in the existing small batches and yields between applications.

**Priorities are cooperative, not preemptive (Confirmed constraint):**
- A running `QRunnable` cannot be interrupted safely: `SubmissionParseTask` and `UnindexedScanTask` have no cancellation check inside parse/walk, and Qt offers no safe thread kill. Do not kill or abandon a running thread.
- Control points are between stages and between UI batches: after parse returns, after discovery returns, before starting UI construction, and at each generator slice. If the job was superseded/cancelled, discard its result on the UI thread.
- Promotion: a QUEUED background job can be moved to the front safely. A LOADING job already in a worker cannot be sped up; instead, start the user's job in the other slot if free. If both slots are busy, finish the shorter/current parse first or report "Loading" for the user's selection rather than freezing the UI.
- Pausing: pause background **scheduling** (do not start the next queued job) while a foreground request is pending. Pause background UI construction between batches. Do not claim pause of an in-flight parse.

**Deduplication and state safety:**
- One entry per application key. If a key is QUEUED, LOADING or READY, a new request returns/uses the existing state. A FAILED application starts a new generation only on an explicit user retry/open.
- `_loaded_applications` continues to contain only READY applications; partial state stays out of it (the existing generator already removes the key while yielding).
- All state transitions and all Qt widget/tree updates happen on the UI thread. Workers return plain data through signals only; workers must not touch widgets, tree items or QSettings.
- Product dependency: a workspace product's linked source jobs keep their dependency order. If a user opens a product whose linked source is not yet ready, load the linked sources first (same as the current restore order); mark the product READY only under the same rules as today.
- Transitions: `NOT_LOADED -> QUEUED -> LOADING -> READY | FAILED`, plus cancellation back to `NOT_LOADED` when an application is removed or settings invalidate it. Every state entry stores the generation; results from an older generation are ignored.

**Resource contention with active viewing:** long parsing/PDF inspection can consume CPU, disk and OneDrive hydration bandwidth. Conservative default: 1 background parse slot, 1 background UI construction stream, no background eSTAR PDF inspection ahead of the first application. Later tuning (concurrency, deferring inspection for non-visible apps) requires measurements and is listed as a later phase.

## F. Thread-safety and failure-handling strategy (Recommendation)

**Thread safety:**
- Reuse the existing worker contract: `QRunnable.run()` only parses/reads source files and emits an object/error string; UI objects mutate the tree on the UI thread in response to signals. Keep this invariant for the new controller.
- Keep `SubmissionParseTask`'s `deepcopy(refresh_model)` behavior so worker-side refresh never mutates the live model.
- Do not share a `CorrespondenceService` or its SQLite metadata cache connection across threads. Today the cache context is used on the UI thread during tree construction; keep background tree construction on the UI thread in batches. If metadata extraction is ever moved to workers, the existing `metadata_cache` SQLite locking/invalidation must be evaluated first. Do not add a new cache.
- Do not put `QSettings`, `QTreeWidgetItem`, `SubmissionModel` mutation or dialogs in workers.
- Guard late signals: keep a per-job generation/token and an `abandoned`/cancelled check in every UI-thread callback, matching `SubmissionParseDialog`.

**Failure handling table:**

| Scenario | Existing behavior | Proposed behavior |
|---|---|---|
| Application fails to initialize | `SubmissionParseTask` catches Exception, emits error; restore marks job failed and creates an `UnavailableWorkspaceApplication` item | Same catch paths; mark that application FAILED with a short message; continue queue. No modal dialog during background loading. |
| Missing or inaccessible source directory | `local_path()`/parse raises OSError/ValueError; caught by tasks | Mark FAILED, keep entry with the existing unavailable placeholder; remaining applications continue. |
| Disconnected network location | Network/UNC targets are rejected by the local-only path guard (`file_security.py`); local mapped/OneDrive paths can block in OS I/O | Fail-fast for rejected paths. For a blocked local/OneDrive read, the worker slot can stay busy; do not kill the thread. Limit background to 1 slot so foreground still has a slot; show the application as LOADING. Decide timeout policy (see L). |
| Invalid or incomplete metadata | Parse/metadata errors raise and are caught per task/generator step; discovery errors recorded | Per-application FAILED; preserve scan error reporting (`content_scan_errors`, `unindexed_scan_errors`). Do not silently convert errors into success. |
| Background worker raises unexpectedly | Task wrappers catch broad `Exception` and log | Also wrap the controller's signal handlers and generator advance in try/except; mark only that application FAILED and continue. |
| User closes URV during background init | `closeEvent` ignores close while `_submission_parse_dialog` or `library_panel._scan_dialog` is active; pool tasks are not cancelled | Stop starting new jobs, set cancel flags, close active construction generators, kill/stop owned subprocesses (indexed PDF inspection), let in-flight read-only workers finish and ignore their late signals; use a bounded wait, not an unbounded `waitForDone()`. Preserve the full saved workspace (including pending paths) when saving the session. |
| User changes applications during loading | Tree selection changes normal loaded applications | High-priority queue promotion for the selected application; user selection of a QUEUED application promotes it; LOADING shows a subtle indicator; never block the UI thread. |
| Application removed or reconfigured during loading | Removal path edits `_loaded_applications`, tree, `workspace_applications`, session | Invalidate the controller entry: cancel queued work, close generator, ignore in-flight result, then run the existing removal/reconfigure path. If already READY, existing behavior is unchanged. |

**Critical persistence risk (Confirmed):** `_workspace_snapshot()` builds `paths` from `_loaded_applications` plus `_unrestored_workspace_paths`. If the window closes while some applications are still QUEUED/LOADING, those applications must be included in the saved session (for example keep them in `_unrestored_workspace_paths` or a separate pending list) or they will be dropped from the workspace on next start. This must be covered by a test.

## G. Regression risk assessment

Existing baseline caveat (Confirmed from `PERF_BASELINE.md` and recovery reports): the full offscreen suite is not clean (about 26 failure reports, 5 error reports, 3 skips at last recorded full run; `test_identity_registry` concurrency test is flaky; a corrupt-registry `_remember_product_order` stall was previously observed; a product-details test has a 50 ms timing dependency; combined PDF generation is deliberately unavailable in Beta 0.4; packaged-runtime validation is outstanding). These are **existing defects/limits**, not risks introduced by this work. Do not fix them silently and do not use them as evidence of a new regression.

| Area | Risk | Why / what changes | Mitigation |
|---|---|---|---|
| eCTD application loading | Medium | Same parse/dicovery tasks reused; timing and UI visibility change | Keep `SubmissionParseTask`/`UnindexedScanTask` unchanged in early phases; flag-gated rollout; compare node counts and models with flag off/on |
| Regional XML navigation and adapters | Medium | Tree construction generator may be suspended/resumed between batches | Generators are UI-thread state; add regression run of `test_regional_toc.py`, `test_regional_generic_integration.py`, `test_regional_xml_interpreter.py`, `test_regional_detection.py` |
| Generic XML interpretation | Low–Medium | Same tree construction path | Same tree/model equivalence assertions |
| Ordinary folder-based applications | Medium | Non-eCTD content and workspace-product tree assembly; placeholder ordering | Keep `_load_library_application`/`_build_non_ectd_content_steps` behavior; flag off fallback; folder integration tests |
| SharePoint / OneDrive sources | Medium | Startup not blocked by hydration/DMS browse; background read can be slow | Dedicated pool with spare slot; no worker touches UI/DMS sessions; unit-test slow-worker simulation; native OneDrive behavior still unmeasured |
| DMS-connected sources | Low–Medium | Reference/DMS browsing is not part of startup restore today | Do not call DMS/session code from workers; keep existing DMS UI flows; run `test_dms_*` |
| Document viewing | Low–Medium | Shared global pool contention if startup uses it | Use dedicated pool; no shared mutable cache across threads |
| Search functionality | Medium | "All Loaded Applications" search sees only READY apps; partial apps excluded | Document/communicate in UI; test search during loading; generation guards already exist |
| Application switching | Medium | Selection during incremental tree insertion | Only READY apps enter `_loaded_applications`; restore saved selection when that app becomes ready; never steal focus for background completion |
| Navigation tree state | Medium | Expanded/selected restoration split over time | Restore per-app expanded state on READY; keep final selection rules; add expand/collapse regression test |
| Application configuration persistence | High | Close during loading could drop pending paths; QSettings writes must stay on UI thread | Preserve pending paths in session snapshot; test close-while-loading; never write settings from workers |
| Combined PDF generation | None currently | Feature is explicitly unavailable (`COMBINED_PDF_UNAVAILABLE`); not assumed functional | Do not claim coverage; preserve existing stubbed behavior |
| eSTAR functionality | Medium | Indexed PDF inspection subprocess timing/ordering; chronology entries appear later | Keep inspection per application before READY in early phases; test `test_indexed_estar_chronology.py`, `test_indexed_pdf_inspection.py`, `test_pdf_restoration.py`, `test_core_workflows_r5.py` |
| eCTD v4 / mixed applications | Medium | Same shared model and tree path | Existing v4 tests (`test_ectd_v4.py`, `test_regional_*`) plus model equivalence |
| Snapshot startup (optional) | Low (default off) | Two startup paths could diverge | Keep snapshot path untouched and flag off by default; define precedence in Phase 2 |

## H. Existing tests available for reuse (Confirmed)

The suite has 69 `test_*.py` modules (see `docs/URV_TEST_INVENTORY.md`). Most relevant to reuse:

- Startup, main window, splash, notice: `test_document_viewer_dock.py` (`test_startup_shows_main_window_without_requiring_library`, `test_splash_tracks_window_initialization_and_closes_before_event_loop`, `test_startup_closes_splash_on_resource_failure`, `test_startup_closes_splash_on_unexpected_error`, `test_startup_closes_splash_when_settings_recovery_exits`). Note several assert the current splash progress sequence `[25, 30, 40, 55, 70, 85, 95, 100]`; if progressive startup adds steps, update or extend these deliberately.
- Core startup/shutdown and malformed settings: `test_core_workflows_r5.py::test_startup_shutdown_reopen_and_malformed_settings` plus its workflow fixtures.
- Startup session/lifecycle: `test_session_manager.py::SessionStartupTests`, `test_user_data_manager.py::UserDataStartupTests`, `test_restore_authority.py`, `test_restore_readiness.py`, `test_restore_transaction.py`, `test_backup_snapshot.py`, `test_user_entity_data.py` (product order), `test_product_order.py`.
- Workspace/product behavior: `test_product_identity.py`, `test_user_review_data.py`, `test_user_preferences.py`, `test_application_summary.py`, all of which construct `EctdWindow` directly.
- Navigation/model/content: `test_navigator_dock.py`, `test_current_cmc_view.py`, `test_document_lifecycle.py`, `test_correspondence_scanning.py`, `test_unindexed_classification.py`, `test_hidden_records.py`, `test_define_metadata.py`, `test_study_tagging.py`, `test_core_workflows_r5.py`, `test_pdf_linked_navigation_r65.py`.
- Regional and v4: `test_regional_toc.py`, `test_regional_generic_integration.py`, `test_regional_xml_interpreter.py`, `test_regional_detection.py`, `test_ectd_v4.py`.
- eSTAR/PDF/subprocess: `test_indexed_estar_chronology.py`, `test_indexed_pdf_inspection.py`, `test_pdf_restoration.py`, `test_pdf_diagnostics_r823.py`, `test_pdf_compatibility_r82.py`.
- Performance instrumentation: `test_performance_metrics.py` (metrics manager/timing), and `PERF_BASELINE.md` timing methodology (offscreen Qt, warmed trials, alternating cases, UI event-gap measurement).
- Release/packaged smoke: `release_smoke.py` (15 checks; `--release-smoke`), `test_release_build.py`, `static_checks.py`.

Important test-harness note: many tests patch `ApplicationLibraryPanel.scan` and/or construct `EctdWindow` with isolated `QSettings`; keeping the progressive path behind a default-off `FeatureFlags` field avoids breaking them. Direct `EctdWindow` construction currently assumes workspace restore finishes synchronously inside the constructor (visible in `test_user_entity_data.py`, `test_application_summary.py`, etc.). New behavior must be tested with the flag on, and existing tests re-run with the flag off.

## I. Additional tests required (Recommendation)

Suggested new module: `test_progressive_loading.py` (plus focused additions to existing startup tests).

Functional scenarios:
1. Zero configured applications: empty session and no registrations -> normal window, empty state visible, queue idle, no stuck indicator.
2. One application: T1 before/at first ready; application READY and navigable.
3. Multiple applications: queue preserves saved order; first job becomes READY first; remaining follow the same order.
4. Large application (synthetic 250+ documents like `PERF_BASELINE.md`): UI thread stays responsive (timer-tick gap measurement), all nodes present.
5. Slow source simulation: wrap/monkeypatch a task or filesystem read with a delay; verify UI ticks continue and other applications are not blocked.
6. Failed initialization for each class: missing folder, corrupt `index.xml`, inaccessible file, invalid metadata, worker exception, discovery exception. Verify FAILED state, error retained, other applications still become READY, no crash.
7. User selects an application not yet initialized (QUEUED) -> promoted and loaded; no duplicate parse; correct final state/selection.
8. User selects application D while B is LOADING -> D is prioritized without blocking the UI; B result still handled correctly when it arrives; no duplicate initialization.
9. Close URV while workers are active -> no crash/orphaned UI updates, bounded close, saved session still contains all pending applications.
10. Application removed or reconfigured while loading -> in-flight result ignored; no stale tree item; session consistent.
11. Repeated startup and shutdown cycles -> no leaked workers, timers, subprocesses, or sessions.
12. Product with linked eCTD applications -> dependency order preserved, product READY rules match current behavior; linked-source failure does not prevent unrelated applications.
13. Saved expanded/selected state -> restored correctly per application; selection does not jump to a background app.
14. Search during loading -> only READY applications appear in "All Loaded Applications" (or explicitly indicated scope), and app becomes searchable after READY.
15. Windows packaged executable behavior -> run the `--release-smoke` path and a scripted native startup/close scenario against the packaged build on Windows; verify no console/window errors, worker exit, and shutdown. (Not achievable in offscreen source tests alone.)

Timing measurements (existing vs proposed, same fixtures):
- Checkpoints: **T0** = return from `startup_notice.exec()` in `_run_gui()`; **T1** = `window.show()` returned and first paint/expose event observed; **T2** = first ordered application state READY and selectable; **T3** = all startup jobs terminal (READY or FAILED) and background queue idle.
- Also record maximum UI event-loop gap and per-stage durations using existing `privacy_logging` timing hooks / `metrics_manager` (no source paths in logs).
- Method: same synthetic fixtures, isolated settings, warmed trials, alternating existing/proposed, report medians and ranges. Do not promise a percentage improvement. Offscreen results are exploratory; native Windows and OneDrive/network timing need separate observation.

## J. Phased implementation roadmap (Recommendation)

Each phase is independently testable and flag-gated where behavior changes. No phase introduces a new dependency or broad refactor.

### Phase 1 — Measurement and load-state foundation (no user-visible behavior change)
- Objective: add explicit checkpoint timing (T0–T3 hooks) and an internal `ApplicationLoadState` model/controller skeleton without changing the current startup order.
- Files/modules: `desktop_app.py` (timing hooks only, minimal), new small `progressive_loading.py` (state enum, queue/controller stubs, no startup wiring by default), `privacy_logging.py` timing category names if needed, new `test_progressive_loading.py`.
- Dependencies: none.
- Approach: define state values `NOT_LOADED`, `QUEUED`, `LOADING`, `READY`, `FAILED` and a generation token; add timing calls around T0 (`_run_gui` after notice), T1 (after `window.show()` / first paint), and restore completion; leave `FeatureFlags.enable_progressive_startup` default false. Unit-test state transitions, deduplication keys and generation rules without UI.
- Tests: new unit tests; existing startup tests unchanged; `test_performance_metrics.py`.
- Acceptance: flag off behavior identical; timings emitted safely without paths; state model tests pass.
- Regression risks: low (additive only).
- Rollback: remove new module/flag/timing hooks; no production path depended on them.

### Phase 2 — Window-first startup with sequential background restore (flag on)
- Objective: show the main window before workspace restoration; load the first ordered application, then the remaining applications sequentially in the background using the existing pipeline.
- Files/modules: `desktop_app.py` (`EctdWindow.__init__`, `_restore_workspace`, `_run_gui`, `closeEvent`, `_workspace_snapshot`, `ApplicationLibraryPanel` interaction untouched for now), `progressive_loading.py`, `feature_flags.py` (new flag, default false), tests.
- Dependencies: Phase 1.
- Approach: extract job-list building from `_restore_workspace` without changing order; make `EctdWindow.__init__` not call `_restore_workspace` on the progressive path; start the controller after `window.show()`. Reuse `SubmissionParseTask`, `UnindexedScanTask`, the incremental construction generator and indexed PDF QProcess flow on the UI thread. Keep the modal `WorkspaceRestoreDialog` path when the flag is off. Non-modal status/navigator loading placeholders; no background modal dialogs. Add cancellation/close handling and preserve pending paths in `_workspace_snapshot`. Resolve snapshot-startup precedence (progressive path vs `enable_snapshot_startup`).
- Tests: new progressive scenarios 2–6, 9, 11, 13; existing startup/core/navigation/product tests with flag off; `release_smoke.py`.
- Acceptance: T1 occurs before T2; T2 occurs after the first application reaches the existing READY criteria; UI event loop stays responsive; all applications reach READY/FAILED at T3; saved session preserved on close during load; flag off restores old behavior.
- Regression risks: selection/expansion restoration, product linked-source dependency, `_remember_product_order`, close/shutdown races.
- Rollback: set `features/enable_progressive_startup` false (or revert to the old `_restore_workspace` call inside `__init__`).

### Phase 3 — Move library discovery off the startup critical path
- Objective: stop blocking T0→T1 on `ApplicationLibraryPanel.scan()`; run library discovery after the window is shown (and after the first application is usable), or reuse already-loaded models to avoid duplicate parsing.
- Files/modules: `desktop_app.py` (`ApplicationLibraryPanel.__init__`, `scan`, library dialog flows; startup wiring), `progressive_loading.py`, tests.
- Dependencies: Phase 2.
- Approach: construct the panel without the blocking scan on the progressive path; schedule the existing scan after first application READY (or after show). Preserve modal behavior for explicit Rescan/Add Folder user actions. Ensure `_scan_succeeded` consumers (snapshot save, status messages) handle a pending scan; show a clear non-modal scanning status. Evaluate reuse of parsed models from library scan vs restore to avoid double parse (only with `deepcopy`/equality checks and cache invalidation considerations).
- Tests: new scenarios 1, 3, 4, 5, 7, 8, 15; library/scanning tests (`test_core_workflows_r5.py`, `test_security_boundaries.py`, snapshot/restore tests).
- Acceptance: T1 no longer waits for library root scan; library panel still lists applications and reports errors; workspace restore unchanged; tests that patch `ApplicationLibraryPanel.scan` still pass with flag off.
- Regression risks: code/tests assuming scan is finished at window construction; snapshot save gate; product ID store initialization order.
- Rollback: flag off or restore constructor scan call.

### Phase 4 — Loading states in the UI and user-priority loading
- Objective: make application state understandable and let user selection prioritize loading.
- Files/modules: `desktop_app.py` (navigator placeholders/status, selection handling, `_activate_application_context`, removal/reconfigure invalidation, search scope messaging), `progressive_loading.py`, tests.
- Dependencies: Phase 2 (and Phase 3 for library indicators if desired).
- Approach: subtle per-application indicator (icon/tooltip/label) for QUEUED/LOADING/FAILED in the navigator and library list; status bar text; no intrusive dialogs. Promote user-selected QUEUED applications; start foreground work in the spare pool slot; suspend background construction between batches; handle FAILED retry explicitly. Invalidate entries on removal/reconfigure.
- Tests: scenarios 6–10, 12, 14; navigator/selection/product tests.
- Acceptance: selecting D while B is loading promotes D (or starts it in the spare slot) without freezing the UI; no duplicate init; states match reality; failures are visible and isolated.
- Regression risks: tree placeholder/proxy ordering, selection races, generator suspension state.
- Rollback: disable UI placeholders/priority sub-flag; keep Phase 2 sequential loading.

### Phase 5 — Performance tuning and native/packaged validation
- Objective: conservative performance/resource improvements based on measurements; validate on Windows and packaged runtime.
- Files/modules: `progressive_loading.py`, `desktop_app.py`, `PERF_BASELINE.md` (measurements only), possibly worker scheduling parameters; no new cache.
- Dependencies: Phases 1–4 measurements.
- Approach: evaluate concurrency cap (1 vs 2), yielding policy, deferring indexed eSTAR inspection for non-visible background apps, avoiding duplicate scans/parses, and existing `metadata_cache` reuse. Do not add a new cache; any reuse must document invalidation (content fingerprint and parser-version behavior already in `metadata_cache.py`). Measure memory (avoid duplicate models) and UI gaps; run native Windows packaged smoke and slow OneDrive/network simulation.
- Tests: full relevant regression subsets (startup/core/navigation/regional/DMS/eSTAR/PDF/product), `release_smoke.py`, packaged executable checks.
- Acceptance: no regression against baseline beyond documented pre-existing issues; measured improvements reported with method and limits; packaged behavior verified.
- Regression risks: tuning trade-offs; deferred inspections changing chronology availability.
- Rollback: revert tuning constants/feature sub-flags to Phase 4 defaults.

## K. Recommended first implementation phase

**Phase 1 (measurement + load-state foundation, no default behavior change)** is the smallest safe first step. It adds only additive code, defines the T0–T3 checkpoints and the explicit loading states, and gives a reliable before/after baseline without changing startup behavior. It also lets the team verify the existing baseline and pre-existing test failures before any behavior change.

The **first behavior-changing step** is Phase 2 (window-first startup with sequential background restore behind `features/enable_progressive_startup`, default false). It deliberately reuses the existing parse/discovery/construction pipeline and makes no priority or UI-placeholder redesign yet.

No implementation starts until explicit authorization is given.

## L. Open questions and architectural blockers

1. **Window before first application ready (T1 vs T2):** Should the main window appear immediately with a loading state (recommended for perceived responsiveness and matches T1/T2 separation), or only once the first application is usable? This affects the empty/loading UI design.
2. **Definition of "first application":** Confirm it is the first loadable entry in the saved restore job order (session paths, linked sources before parent product). Decide whether a saved selected application or `product_order` rank should be a tie-breaker. Preserve existing order by default.
3. **Stuck local/OneDrive worker:** A `QRunnable` cannot be cancelled or safely killed. Is it acceptable for one slow read to occupy the background slot until the OS returns (with a visible LOADING state), or is a timeout-to-FAILED policy required (which still leaves the thread running read-only until it ends)?
4. **Saved selection during progressive load:** If the saved selected application is not the first application, when should selection be restored? Recommendation: restore it when that application becomes READY; do not jump selection to background completions.
5. **Search scope during loading:** Should "All Loaded Applications" silently exclude QUEUED/LOADING applications (recommended, with an indication), or block until all are ready?
6. **Product dependency:** For a workspace product with linked eCTD applications, should the product become usable only after all its linked sources are ready (current restore behavior), or progressively per source?
7. **Library scan timing:** Is it acceptable that the Application Library panel may show its scanning state after the main window opens instead of blocking startup (Phase 3)? What should the panel show if the user opens it immediately?
8. **Close policy:** Should closing during background loading close immediately (letting in-flight read-only workers finish and discarding results) or wait briefly? Current `closeEvent` ignores close while a parse dialog or library scan dialog is active.
9. **Snapshot startup interaction:** `enable_snapshot_startup` (default false, synchronous restore) must be explicitly defined relative to progressive startup before both are enabled.
10. **Packaged-runtime verification:** Native Windows packaged behavior and OneDrive hydration are not covered by offscreen source tests. A native verification plan and machine are needed; current `test_release_build.py` marked PyInstaller-dependent tests skipped in the last recorded runs.
11. **Pre-existing defects:** The baseline suite is not clean (see G). Confirm these are out of scope and must not be changed during this work.

### Phase 5 source-side results

- Tuning applied: background library scanning starts after progressive restore finishes instead of after the first application. This keeps one startup parse/discovery stream active at a time. The library scan reuses parsed models that are already READY in the current startup instead of parsing those application folders again. No new cache or persisted store was added. Reuse is valid only for the live loaded models in this startup; an explicit Rescan, Refresh, or later start parses from disk again.
- Deterministic check: a synthetic two-application workspace with both applications under a configured library root was restored with the progressive flag on. A patched parser counter recorded 2 `load_submission` calls (one per application) and 2 library entries after the scan finished. Without model reuse the same path calls the parser for restore and again for each discovered library candidate.
- Slow-source check: a test added a 300 ms delay to the parse worker and counted 20 ms Qt timer ticks during the delay. The event loop kept ticking (at least 5 ticks observed) while the load stayed in LOADING state.
- Evaluated and left unchanged: parallel parse slots (startup stays sequential), indexed eSTAR PDF inspection before READY (keeping existing chronology availability), and the existing validated metadata cache. No wall-clock speedup or memory improvement is claimed from these exploratory offscreen checks.
- Source release smoke: `desktop_app.py --release-smoke` passed all 15 checks with Qt offscreen. No packaged executable exists in the workspace, so native visible Windows, packaged runtime, and slow OneDrive/network hydration were not verified. Full regression suite was not rerun for Phase 5.

## Deliverable map

- A. Current startup sequence and dependency map -> Section A.
- B. Identified startup bottlenecks -> Section B.
- C. Proposed progressive-loading architecture -> Section C.
- D. First-application readiness criteria -> Section D.
- E. Background loading and prioritization design -> Section E.
- F. Thread-safety and failure-handling strategy -> Section F.
- G. Regression risk assessment -> Section G.
- H. Existing tests available for reuse -> Section H.
- I. Additional tests required -> Section I.
- J. Phased implementation roadmap -> Section J.
- K. Recommended first implementation phase -> Section K.
- L. Open questions or architectural blockers -> Section L.

