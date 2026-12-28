# URV Modularization Baseline (MOD-0)

Date: 2026-12-28
Branch: `mod-0-baseline`
Baseline commit: `3de0b1f` (Beta 0.4.1). The source code is the same as `4f81f07` except for version strings.
No production code was moved or changed in this step.

## Environment

- Windows x64, CPython 3.15.2.
- Local environment: `dev/.venv`, created from `dev/requirements-win.lock` with hash checks.
- Commands run from `dev/`.

## Baseline measurements for `desktop_app.py`

These replace the 2026-12-27 snapshot figures in `DESKTOP_APP_ARCHITECTURE_INVENTORY.md` for this baseline.

| Measure | Value |
| --- | ---: |
| File size (Git blob, LF) | 1,001,205 bytes |
| Physical lines | 20,492 |
| Top-level classes | 71 |
| Module-level functions | 34 |
| Top-level import statements | 102 |
| Distinct imported top-level roots | 113 (88 local project modules) |
| `EctdWindow` | 12,491 lines, 400 methods |
| `DocumentViewerPane` | 2,681 lines, 102 methods |

## Compatibility contract

The guard test is [`dev/test_modularization_contracts.py`](../test_modularization_contracts.py). It checks two rules:

1. All 76 names in `DESKTOP_APP_CONTRACT_NAMES` stay available from `desktop_app`. Tests and production modules read these names from `desktop_app`, including `mock.patch("desktop_app....")` targets. Moved names must stay re-exported from `desktop_app` until callers are migrated in a separate change.
2. No new production module imports `desktop_app`. Existing production importers at this baseline are `published_output_ui.py`, `record_link_ui.py`, `release_smoke.py`, `snapshot_startup.py` and `workspace_snapshot.py`. Do not add to this list. New modules must use their own helpers or accept values and callbacks.

Other contract rules for later steps:

- Keep every QSettings key, cache format, worker flag and worker start-up path unchanged.
- Do not change behavior in a move commit. Move code and update imports only.
- One area per branch. Run `validate_code.py` and the tests for the moved area after each step.
- Do not move the areas deferred in the modularization plan until a later review.

## Validation at baseline

- `.venv/Scripts/python.exe -B validate_code.py`: **PASS** (195 files syntax, 0 undefined names, 116 modules imported, 0 failures).
- `test_modularization_contracts`: **2 tests OK**.
- Baseline targeted regression (each module run separately with Qt offscreen, `python -B -m unittest -q`):

| Module | Tests | Result |
| --- | ---: | --- |
| `test_indexed_pdf_inspection` | 29 | OK |
| `test_indexed_estar_chronology` | 12 | OK |
| `test_pdf_diagnostics_r823` | 24 | OK |
| `test_document_viewer_dock` | 46 | OK |
| `test_progressive_loading` | 8 | OK |
| `test_progressive_startup` | 17 | OK |
| `test_release_build` | 26 | OK (3 skipped: build tools not installed) |

Total: **162 tests, 0 failures, 3 skipped**.

Note: `test_product_order` and `test_application_summary` also fail in the same way at baseline `3de0b1f`; these are existing failures, not caused by modularization.

## Step 1 — pure helpers and task contracts (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name.

- `navigator_display.py`: `_plain_tooltip`, `format_sequence_display_name`, `format_application_display_name`, `format_navigator_display_name`, `_is_fda_regional_wrapper`, `_application_summary_tooltip` (with their private constants).
- `identity_keys.py`: `_identity_path_key`, `_identity_record_path_key`, `_identity_record_key`, `_identity_model_keys`, `_register_identity_keys`.
- `task_contracts.py`: `SearchHit`, `SearchCandidate`, `EStarFormSelection`, `EStarAttachmentSelection`, `UnindexedScanResult`, `IndexedPdfInspectionRequest`, and the task signal classes `RecordMetadataSignals`, `SubmissionParseSignals`, `DefineTaskSignals`, `IcsrTaskSignals`, `SearchTaskSignals`, `ContentReadSignals`, `ZipIndexSignals`, `ImageTaskSignals`, `DocxRenderSignals`, `ExtractedFormSignals`, `LibraryScanSignals`.
- Tests `test_document_viewer_dock` and `test_identity_registry` now check the new module log channels (`navigator_display`, `identity_keys`).
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; affected targeted tests pass (see Step 1 commit message).

## Step 2 — startup helpers and UI zoom (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name. `_prepare_startup_settings`, `StartupSplash`, `main` and `_run_gui` stay in `desktop_app.py`, so patch targets such as `desktop_app._startup_recovery_choice` and `desktop_app._validate_runtime_resources` keep working.

- `startup.py`: `AUTO_SEARCH_COMMON_FOLDERS_SETTING`, `_validate_startup_settings`, `_startup_recovery_choice`, `_validate_runtime_resources`, `_release_user_data_session`.
- `ui_zoom.py`: `UI_ZOOM_SETTING`, `_read_ui_zoom`, `UiZoomController`.
- `UiZoomController` now annotates its window parameter as `QMainWindow` instead of the forward string `EctdWindow`, to satisfy the static undefined-name check without importing `desktop_app`.
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; `test_user_preferences` (21), `test_user_review_data` (16), `test_user_data_manager` (12), `test_session_manager` (16, 1 skipped), `test_restore_transaction` (16), `test_document_viewer_dock` (46) and `test_progressive_startup` (17) all pass.

## Step 3 — Navigator model and view (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name.

- `navigator_ui.py`: `ProductNavigatorModel`, `NavigatorHeader`, `NavigatorItemDelegate`, `NavigatorOccurrence`, `HistoryFilters`, `HistoryRow`, `DmsHistoryEvent`, `_application_id_review_message`, `_DMS_ICON_INFO_ROLE`, and the tree payload dataclasses `LifecycleTreeItem`, `NonEctdFolder`, `UnavailableWorkspaceApplication` that the model checks with `isinstance`.
- `HistoryFilterDialog`, `_REGIONAL_HIDDEN_ANCESTORS_ROLE`, `_DMS_UNDATED_GROUP_ROLE`, chronology and lifecycle tree building stay in `desktop_app.py`.
- `test_core_workflows_r5.py` now checks the `identity_keys` log channel for its corrupt identity registry test (the logger moved in Step 1).
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; `test_navigator_dock` (6), `test_current_cmc_view` (11), `test_node_icons` (6), `test_hidden_records` (7), `test_metadata_export` (7), `test_document_viewer_dock` (46), `test_indexed_estar_chronology` (12), `test_correspondence_scanning` (11), `test_core_workflows_r5` (8), `test_unindexed_classification` (8), `test_regional_generic_integration` (9), `test_feature_flags` (18) and `test_identity_registry` (14) all pass.

## Step 4 — Small dialogs with callbacks (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name. Data stores, override logic, saving and window wiring stay in `desktop_app.py`.

- `application_summary_ui.py`: `LOCAL_METADATA_NOTICE`, `_confirm_high_confidence_application_id`, `ApplicationRegulatoryEditor`, `RegulatorySummaryEditDialog`.
- `hidden_records_ui.py`: `ManageHiddenRecordsDialog` (it now uses its own `hidden_records_ui` logger; tests do not check that log channel).
- `HistoryFilterDialog` stays in `desktop_app.py`.
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; `test_hidden_records` (7), `test_correspondence_scanning` (11), `test_core_workflows_r5` (8), `test_metadata_export` (7), `test_study_tagging` (19), `test_security_boundaries` (31) and `test_document_viewer_dock` (46) all pass. `test_application_summary` has the same 1 failure and 2 errors as baseline `3de0b1f` (rechecked in a separate worktree: `test_enabling_ectd_initializes_product_and_updates_navigator`, `test_product_id_from_first_cover_and_persistence`, `test_ui_overrides_refresh_restart_export_and_sequence_summary`).

## Step 5 — Viewer subsystem (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name.

- `document_viewer.py`: `DocumentViewerPane`, `SelectablePdfView`, `SeparateDocumentWindow`, `EmptyContentPanel`, `NumericTableItem`, `QLabel`, the viewer tasks (`DefineTask`, `IcsrTask`, `ZipIndexTask`, `ImageTask`, `ContentReadTask`, `DocxRenderTask`, `ExtractedFormTask`), `_measure_document_load`, `_measure_document_completion`, `IMAGE_SUFFIXES` and `MAX_IMAGE_PIXELS`.
- Viewer log messages now use the `document_viewer` logger. Timing logs from `privacy_logging` still use `desktop_app` and were not changed.
- Tests that patched moved implementation names now patch `document_viewer`: `read_define_metadata` in `test_define_metadata.py`; `DocxRenderTask.run` and `extract_word_preview` in `test_dms_integration_ui.py`; `checked_file` and `inspect_pdf_structure` in `test_pdf_diagnostics_r823.py`; `checked_file` in `test_pdf_compatibility_r82.py`.
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; `test_document_viewer_dock` (46), `test_pdf_diagnostics_r823` (24), `test_pdf_compatibility_r82` (27), `test_pdf_linked_navigation_r65` (10, 1 skipped), `test_content_sources` (10), `test_excel_viewer` (3), `test_icsr_viewer` (11), `test_define_metadata` (17), `test_docx_renderer` (12), `test_spl` (13), `test_xport` (19), `test_restored_workflows` (5), `test_published_output_r64` (18), `test_security_boundaries` (31), `test_progressive_loading` (8) and `test_progressive_startup` (17) pass. `test_record_links` has 1 failure and `test_dms_integration_ui` has 1 failure and 1 error; both fail the same way on the Step 4 commit `e036ef2` (checked in a separate worktree).

## Step 6 — Application library panel (completed 2026-12-28)

Moved without logic changes. `desktop_app.py` imports and re-exports every moved name.

- `application_library_ui.py`: `ApplicationLibraryEntry`, `AssociateApplicationDialog`, `NewApplicationDialog`, `NewProductDialog`, `RenameProductDialog`, `LibraryScanResult`, `LibraryScanTask`, `LibraryScanDialog` and `ApplicationLibraryPanel`.
- `test_progressive_startup.py` now patches `application_library_ui.LibraryScanDialog` for the modal-dialog checks. Its `desktop_app.load_submission` patch stays on `desktop_app` because that test counts workspace restoration loads and checks that the library scan reuses those models.
- Checks: `validate_code.py` PASS; `test_modularization_contracts` 2 tests OK; `test_feature_flags` (18), `test_identity_registry` (14), `test_user_entity_data` (11), `test_core_workflows_r5` (8), `test_document_viewer_dock` (46), `test_navigator_dock` (6), `test_hidden_records` (7), `test_leafy` (14), `test_progressive_loading` (8), `test_session_manager` (16, 1 skipped), `test_user_data_manager` (12), `test_restore_transaction` (16) and `test_progressive_startup` (17) all pass. `test_application_summary` and `test_product_order` keep the same failures as baseline `3de0b1f`.
