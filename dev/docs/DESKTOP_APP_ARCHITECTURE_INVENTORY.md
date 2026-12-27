# `desktop_app.py` preliminary architecture inventory

Status: Phase 5C planning only. This document does not describe or approve a refactor. No
structural changes to `desktop_app.py` were made for this assessment.

Snapshot date: 2026-12-27, after the focused Phase 5B restorations.

## Size and shape

| Measure | Value |
| --- | ---: |
| Physical lines | 18,383 |
| Classes | 67 |
| Methods on classes | 607 |
| Module-level functions | 32 |
| Total functions/methods | 639 |
| `EctdWindow` | 11,380 lines, 364 methods |
| `DocumentViewerPane` | 2,377 lines, 87 methods |
| Other 65 classes combined | about 4,600 lines |

`EctdWindow` is 62% of the file and 57% of the methods. `DocumentViewerPane` is another
13% of the file. The remaining classes and helper functions are comparatively small.

The module imports 88 top-level modules/packages, including 65 local project modules. It
also keeps a `sys.modules.setdefault("desktop_app", ...)` entry when run as `__main__`,
because executable worker flags and tests address this module by file name.

## 1. Major classes and responsibilities

| Class | Current lines | Methods | Main responsibility | Main dependencies/coupling |
| --- | ---: | ---: | --- | --- |
| `EctdWindow` | 11,380 | 364 | Main window: menus, docks, actions, product/application workspace state, lifecycle tree, navigation, search orchestration, document opening, reports/export, DMS, record links, hidden records, study tagging and settings integration. | Nearly every local feature module; Qt widgets, dialogs, workers and `QSettings`; child widgets call back into the window. |
| `DocumentViewerPane` | 2,377 | 87 | Reusable document viewer: PDF view/navigation/bookmarks, text, DOCX, image, ICSR, Define-XML, Excel, eSTAR forms, search highlighting, zoom and remote links. | `SelectablePdfView`, `pdf_search`, `content_sources`, viewer task classes, Qt PDF classes, callbacks/signals to `EctdWindow`. |
| `ApplicationLibraryPanel` | 488 | 17 | Application discovery/library window: scan roots, cached applications, scan progress, opening applications and persisting roots. | `LibraryScanTask`/dialog, `session_manager`, `workspace_applications`, `identity_registry`, `QSettings`, callbacks to `EctdWindow`. |
| `ProductNavigatorModel` | 431 | 21 | Proxy model for the product navigator: tree rows, columns, display text, filtering and sorting. | `submission_model`, `display_preferences`, `date_evidence`, `node_classification`; shared with `NavigatorHeader`/delegate. |
| `SubmissionParseDialog` | 287 | 17 | Background submission parsing dialog and indexed PDF inspection coordination. | `SubmissionParseTask`, `RecordMetadataTask`, `UnindexedScanTask`, `IndexedPdfInspectionRequest`, `correspondence`, `estar`. |
| `SearchTask` | 284 | 5 | Background content search across PDF, text, Office, email and containers. | `pdf_search`, content sources, `SearchHit`/`SearchCandidate`, cancel event and signals. |
| `SelectablePdfView` | 276 | 14 | QPdfView subclass for text selection, coordinate mapping, link hover/click geometry and painting. | Qt PDF view types, PDF search spans, `DocumentViewerPane` hover/click callbacks. |
| `RegulatorySummaryEditDialog` | 169 | 7 | Displays/edits extracted regulatory summary fields with overrides and original values. | `application_summary`, `FIELDS`/`FIELD_GROUPS`, application identity helpers. |
| `WorkspaceRestoreDialog` | 144 | 8 | Restores workspace jobs in sequence using the submission parse dialog flow. | `SubmissionParseDialog`, `WorkspaceRestoreJob`, `EctdWindow` restore callbacks. |
| `LibraryScanTask` | 101 | 3 | Background application library scan. | `session_manager`, `workspace_applications`, scan roots. |
| `ApplicationRegulatoryEditor` | 94 | 4 | Edits application regulatory identifiers with suggestions and confirmation. | `application_identifiers`, `application_summary`, `QSettings`. |
| `UiZoomController` | 89 | 5 | Applies and persists UI zoom and filters application events. | `QSettings`/zoom preference helper, application widgets. |
| `HistoryFilterDialog` | 86 | 3 | Collection date filter dialog for history views. | `HistoryFilters`, `date_display`. |
| `ManageHiddenRecordsDialog` | 63 | 5 | Lists and unhides hidden records. | `HiddenRecordStore`, `section_key`/`unresolved_key`. |
| `UnindexedScanTask` | 52 | 3 | Scans unindexed eCTD content in the background. | `non_ectd_content`, `UnindexedScanResult`, signals. |
| `LibraryScanDialog` | 39 | 4 | Progress/cancel dialog for library scans. | `LibraryScanTask`, `LibraryScanSignals`. |
| `AssociateApplicationDialog` | 39 | 3 | Associates a folder/document with an application. | Application identity helpers, library panel callbacks. |
| `DocxRenderTask` | 39 | 2 | Renders DOCX preview content in the background. | `docx_renderer`, content source input, signals. |
| `StartupSplash` | 37 | 2 | Startup splash/progress display. | Qt only. |
| `SubmissionParseTask` | 35 | 2 | Parses and snapshots submission metadata in the background. | `submission_model`, `application_snapshot`, signals. |
| `NavigatorItemDelegate` | 33 | 2 | Tooltips and style options for navigator cells. | Navigator model roles and Qt delegates. |
| `NewApplicationDialog` | 30 | 2 | Creates a workspace application record. | Workspace application helpers. |
| `DefineTask` | 30 | 2 | Loads Define-XML metadata in the background. | `define_metadata`, `DefineTaskSignals`. |
| `ImageTask` | 29 | 2 | Loads image preview content in the background. | Content sources, `ImageTaskSignals`. |
| `EmptyContentPanel` | 28 | 2 | Placeholder/empty document panel. | Qt only. |
| `IcsrTask` | 24 | 2 | Loads and parses ICSR files in the background. | `icsr_reader`, signals. |
| `ExtractedFormTask` | 23 | 2 | Extracts XFA forms in the background. | `form_extractors`, content sources, signals. |
| `SeparateDocumentWindow` | 22 | 3 | Top-level window that hosts a separate document viewer. | `DocumentViewerPane`, Qt window events. |
| `RecordMetadataTask` | 22 | 2 | Schedules/loads correspondence metadata in the background. | `correspondence`, signals. |
| `ContentReadTask` | 21 | 2 | Reads document content in the background. | Content source helpers, `ContentReadSignals`. |
| `NavigatorHeader` | 15 | 3 | Navigator column header with click interaction. | `ProductNavigatorModel`, Qt header. |

### Small helper/data classes (not detailed above)

- Search/navigation/lifecycle values: `SearchHit`, `SearchCandidate`, `LoadedApplicationState`,
  `UnavailableWorkspaceApplication`, `StudySelection`, `LifecycleTreeItem`, `NonEctdFolder`,
  `NavigatorOccurrence`, `HistoryRow`, `HistoryFilters`, `DmsNavigationSource`,
  `DmsNavigationDocument`, `DmsHistoryEvent`, `EStarFormSelection`,
  `EStarAttachmentSelection`, `ApplicationLibraryEntry`, `LibraryScanResult`,
  `UnindexedScanResult`, `WorkspaceRestoreJob`, `IndexedPdfInspectionRequest`.
- Signal carriers: `RecordMetadataSignals`, `SubmissionParseSignals`, `DefineTaskSignals`,
  `IcsrTaskSignals`, `SearchTaskSignals`, `ContentReadSignals`, `ZipIndexSignals`,
  `ImageTaskSignals`, `DocxRenderSignals`, `ExtractedFormSignals`, `LibraryScanSignals`.
- Small UI helpers/dialogs: `QLabel` (subclass at line 246), `NumericTableItem`,
  `NewProductDialog`, `RenameProductDialog`, `ZipIndexTask`.

### Module-level functions

- Display/identity helpers: `_navigator_file_node`, `_plain_tooltip`,
  `format_sequence_display_name`, `format_application_display_name`,
  `format_navigator_display_name`, `_is_fda_regional_wrapper`, `_dms_reference_format`,
  `_application_id_review_message`, `_application_summary_tooltip`,
  `_identity_path_key`, `_identity_record_path_key`, `_identity_record_key`,
  `_identity_model_keys`, `_register_identity_keys`,
  `_confirm_high_confidence_application_id`.
- Worker entry points/helpers: `_inspect_indexed_pdf`,
  `_indexed_pdf_inspection_worker`, `_summary_worker`, `_sequence_application_numbers`,
  `_submission_search_documents`, `_search_worker`.
- Measurement/zoom helpers: `_measure_document_load`, `_measure_document_completion`,
  `_read_ui_zoom`.
- Startup/process entry: `_validate_startup_settings`, `_startup_recovery_choice`,
  `_prepare_startup_settings`, `_validate_runtime_resources`,
  `_release_user_data_session`, `main`, `_run_gui`.
- Utility decorator: `_limit_worker_lifetime`.

## 2. Logical groups of related functionality

### Inside `EctdWindow`

Most methods are private and grouped by behavior rather than by separate controller objects.
The main clusters are:

1. **Window construction and layout** — `__init__` (473 lines),
   `_create_dock_widgets` (210), `_create_actions_and_menus` (206), status/status-bar and
   tree setup, `_create_tree_context_menu` (301).
2. **Workspace and application lifecycle** — loading/refreshing applications, workspace
   restore, removing applications, product/source preparation, library integration,
   application snapshot persistence.
3. **Navigator and selection** — `_show_selection` (339), tree/navigator synchronization,
   hidden-record filtering, lifecycle tree population and item payload dispatch.
4. **Lifecycle/content tree building** — `_build_lifecycle_tree_steps`,
   `_add_node_steps`, `_add_unindexed_content_steps`, `_add_non_ectd_content_steps`,
   `_sequence_lifecycle_event`, indexed eSTAR events, DMS document insertion.
5. **Search** — `_start_search` (116), `_render_search_results` (141),
   `_open_search_hit` (178), pending application search and search-result navigation.
6. **Document viewing and opening** — opening selections in `DocumentViewerPane` or a
   separate window, viewer signal handling, remote links, DOCX/ICSR/Define/form routing.
7. **Application summary, regulatory fields and reports** — summary refresh worker,
   regulatory summary dialogs, report/export actions, metadata export.
8. **DMS integration** — source synchronization, browser dialogs, document insertion,
   DMS session/history handling and external link resolution.
9. **Study tagging, record links and hidden records** — dialogs, context actions, visibility
   filtering and persistence.
10. **Preferences, display and startup behavior** — display settings changes, zoom,
    product ordering/context, window geometry, close/cleanup.
11. **Combined PDF placeholder** — disabled UI action and stale hook; outside the current
    restoration scope.

### Outside `EctdWindow`

- **Document viewer subsystem** — `DocumentViewerPane`, `SelectablePdfView`,
  `SeparateDocumentWindow`, `EmptyContentPanel`, content tasks (`ZipIndexTask`, `ImageTask`,
  `ContentReadTask`, `DocxRenderTask`, `ExtractedFormTask`, `DefineTask`, `IcsrTask`).
- **Application library subsystem** — `ApplicationLibraryPanel`, `LibraryScanDialog`,
  `LibraryScanTask`, `LibraryScanResult`/signals, `NewApplicationDialog`,
  `NewProductDialog`, `RenameProductDialog`, `AssociateApplicationDialog`.
- **Navigator subsystem** — `ProductNavigatorModel`, `NavigatorHeader`,
  `NavigatorItemDelegate`, `NavigatorOccurrence`, display formatters, history filters.
- **Submission parsing/restoration subsystem** — `SubmissionParseDialog`,
  `WorkspaceRestoreDialog`, parsing/scanning/metadata/PDF-inspection tasks and worker
  protocol helpers.
- **Search subsystem** — `SearchTask`, `SearchHit`, `SearchCandidate`, `_search_worker`,
  `_submission_search_documents`, `_sequence_application_numbers`.
- **Dialogs/editing subsystem** — `ApplicationRegulatoryEditor`,
  `RegulatorySummaryEditDialog`, `HistoryFilterDialog`, `ManageHiddenRecordsDialog`.
- **Startup entry subsystem** — startup validation/recovery/resource checks and
  `main`/`_run_gui`.

## 3. Potential candidates for extraction

| Candidate module group | Contents | Risk | Notes |
| --- | --- | --- | --- |
| Value objects and pure helpers | Dataclasses, signal classes, formatting/identity functions, timeout decorator | Low | No Qt window state; good first seam. Move signal classes with their tasks. |
| Startup helpers | `_validate_startup_settings`, `_startup_recovery_choice`, `_prepare_startup_settings`, `_validate_runtime_resources`, `_release_user_data_session`, `_run_gui` | Low | Keep `desktop_app.py` as the executable/worker launcher and `main` entry point. |
| Leaf dialogs/widgets | `StartupSplash`, `EmptyContentPanel`, `UiZoomController`, `HistoryFilters`/`HistoryFilterDialog`, `ApplicationRegulatoryEditor`, `RegulatorySummaryEditDialog`, `ManageHiddenRecordsDialog`, `NavigatorItemDelegate`, `NavigatorHeader` | Low-to-medium | Some accept callbacks to `EctdWindow`; convert those boundaries to explicit signals/callables during extraction. |
| Background work and worker entry functions | `SearchTask`, `SubmissionParseTask`, `UnindexedScanTask`, `RecordMetadataTask`, `DefineTask`, `IcsrTask`, `LibraryScanTask`, `ContentReadTask`, `ZipIndexTask`, `ImageTask`, `DocxRenderTask`, `ExtractedFormTask`, `_search_worker`, `_summary_worker`, `_indexed_pdf_inspection_worker` | Medium | Move shared result/signal dataclasses first. Preserve worker command-line protocol and stdout markers. |
| Navigator model | `ProductNavigatorModel`, navigator display helpers and related dataclasses | Medium | Mostly self-contained model logic, but tied to display preferences, hidden records and tests that inspect column text/filter behavior. |
| PDF selection view | `SelectablePdfView` | Medium | Cohesive leaf widget; depends on PDF search span geometry and callbacks to `DocumentViewerPane`. |
| Document viewer subsystem | `DocumentViewerPane`, PDF view integration, viewer tasks, `SeparateDocumentWindow`, `EmptyContentPanel` | Medium-high | Large but clear boundary (2,377 lines). Needs callback/signal interface to `EctdWindow` and shared content-source types. |
| Application library subsystem | `ApplicationLibraryPanel`, library scan dialog/task, add/rename/associate dialogs | Medium-high | Depends on workspace/session storage and window callbacks; extract after leaf dialogs/helpers. |
| Search feature controller | Search methods currently on `EctdWindow` plus search task/worker | High | Interleaves UI rendering, tree selection, document opening and background tasks; needs explicit controller state. |
| Lifecycle tree builder | Lifecycle tree population, unindexed/eSTAR/DMS/non-eCTD insertion methods | High | Core behavior with many data sources, hidden-record rules and selection side effects; preserve characterization tests first. |
| Regulatory summary/report/export/DMS/study/record-link controllers | Feature method clusters in `EctdWindow` | High | Many dialogs, filesystem exports, DMS sessions and user prompts; split one feature at a time. |
| Main window shell | Remaining `EctdWindow` layout, actions, workspace persistence and coordination | Highest/last | Leave this as the composition root after features move out. |

Explicit non-candidate for this phase: the stale combined-PDF path
(`combined_pdf_ui` / `combined_pdf.create_combined_pdf`). Cleanup or restoration is a
separate decision and should not be coupled to structural extraction.

## 4. Dependencies and coupling that can make extraction difficult

1. **`EctdWindow` state is implicit and large.** `__init__` is 473 lines and creates many
   attributes used directly by 364 methods. Extracted methods need an explicit state/service
   object or narrow interfaces; otherwise they keep reaching back into the window.
2. **Bidirectional widget callbacks and signals.** `DocumentViewerPane`, dialogs and the
   library panel call parent methods or emit signals handled by `EctdWindow`; some dialogs
   are constructed with window-bound callbacks and depend on selection/state at call time.
3. **Tests patch implementation paths.** 36 test modules reference `desktop_app`; there are
   about 174 patch/attribute references, including `desktop_app.QMessageBox.*`,
   `desktop_app.SearchTask`, `desktop_app.DocxRenderTask`, helper functions and
   `EctdWindow` methods/attributes. Moving definitions without compatibility imports or
   updating tests will break mocks. Extract with re-exports and run targeted tests at each
   step.
4. **Shared worker protocol and entry-point identity.** `desktop_app.py` is the PyInstaller
   entry point and dispatches worker modes from `sys.argv`. `_run_gui`/`main` and worker
   flags must remain reachable at the same path. The `sys.modules["desktop_app"]` registration
   and frozen-process behavior are runtime contracts.
5. **Qt application context.** Widgets need QApplication and platform plugins; offscreen
   imports work with the pre-test validator, but module import alone is not proof of GUI
   behavior. Tests also rely on Qt signals, thread pools and event-loop timing.
6. **Import surface is broad.** The file imports 65 local modules and 88 top-level
   modules/packages. New extracted modules can easily create import cycles if they import
   `desktop_app` or `EctdWindow` at module scope; use narrow dependency modules, signals or
   `TYPE_CHECKING` imports.
7. **Shared dialogs inherit each other.** `WorkspaceRestoreDialog` subclasses
   `SubmissionParseDialog`; they must move together or keep inheritance across modules.
8. **Behavior is distributed across layers.** Data parsing, display text, state persistence
   and Qt classes are mixed in some helpers (identity keys, lifecycle tree items, display
   names, search results). Pure parts should be separated first and covered by tests.
9. **Cross-feature methods.** `_show_selection`, `_open_search_hit`,
   `_refresh_application`, `_restore_workspace`, `_combined_pdf_selection` and
   `_display_changed` touch several subsystems at once. They are not safe first extractions.
10. **Packaging and documentation coupling.** `urv.spec`, build scripts, validation probe,
    frozen-worker tests and docs refer to `desktop_app.py`. Keep the file in place as a thin
    facade while moving implementation.

## 5. Recommended extraction order (lowest risk first)

1. **Add characterization coverage and compatibility plan.** Record import/patch targets
   used by tests; decide that `desktop_app` will re-export moved symbols so existing patch
   paths keep working. Keep validation and targeted tests green before structural work.
2. **Extract pure value objects, signal classes and formatting/identity helpers** into a
   small module (for example `urv_types.py` or a narrow package). No behavior change; update
   imports and re-export names in `desktop_app.py`.
3. **Extract startup helpers** into `startup.py`, leaving `main`, `_run_gui`, worker flags
   and `sys.modules` registration in `desktop_app.py`.
4. **Extract self-contained leaf widgets and dialogs** one or two at a time, lowest
   callback coupling first (`StartupSplash`, `EmptyContentPanel`, `UiZoomController`,
   `HistoryFilterDialog`, `NavigatorHeader`/delegate, then editing dialogs). Convert parent
   callbacks to explicit signals/callables while preserving text and behavior.
5. **Extract background tasks and worker entry functions** after their shared data/signal
   types have moved. Verify subprocess worker protocol and frozen-worker tests.
6. **Extract navigator model and PDF selection view.** These are cohesive and testable;
   keep model roles, columns, filtering and display text identical.
7. **Extract `DocumentViewerPane` and its viewer tasks/window wrapper** together as a
   document-viewer module. Define one narrow host interface for opening links, document
   state, metrics and notifications.
8. **Extract dashboard/application library subsystem** (`ApplicationLibraryPanel` and its
   scan dialogs/tasks/add-rename-associate dialogs), using callbacks for workspace changes.
9. **Extract search orchestration** from `EctdWindow` into a search coordinator using the
   already extracted task/model types.
10. **Extract lifecycle tree building** into a builder/service with explicit inputs
    (application, DMS/non-eCTD sources, hidden records, eSTAR inspection, relevance
    settings) and test the resulting tree/selection behavior before switching callers.
11. **Extract feature controllers one at a time**: regulatory summary/report/export,
    workspace persistence, DMS, study tagging, record links, display/preferences/zoom.
12. **Leave `EctdWindow` as the composition shell** for widget construction, actions,
    signal wiring and workspace coordination. Only then consider splitting the remaining
    shell if measured maintenance cost still justifies it.

Each step should be a separate reviewable change with the pre-test validation, focused
tests for the moved behavior, import/startup smoke checks and no behavior changes hidden
inside the move. Do not start this work until explicitly requested.
