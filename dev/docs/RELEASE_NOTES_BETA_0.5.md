# URV Beta 0.5 Release Notes

Status: **prepared for source-side review; Beta 0.5 has not been built, signed, released, or distributed.** These notes describe the current source tree after the Beta 0.5 implementation phases. No executable exists for Beta 0.5, and packaged-runtime validation has not passed. Validation evidence below is from source-side checks and offscreen Qt tests with isolated settings.

Version identifiers for this source:
- Display version: **Beta 0.5**
- Numeric version: **0.5.0**
- Windows file/product version metadata: **0.5.0.0**
- Application version constant: `URV_VERSION = "0.5"` (same in `desktop_app.py` and `combined_pdf.py`)

## 1. Beta 0.5 overview

Beta 0.5 changes the product name, moves skin selection to the View menu, fixes dark-skin text contrast, removes the temporary license-tier test menu, replaces the Viewer Actions dropdown with direct toolbar buttons, and adds a beta notice to startup, About, and the status bar. Existing settings keys, stored data, source files, and viewing behavior are preserved. No unrelated refactoring is included.

## 2. Product name

- Current-facing text now uses **Unified Regulatory Viewer**: the About dialog, startup splash, startup notice, README, current project docs, tests, and Windows version metadata (`ProductName`, `FileDescription`).
- The short name URV and existing identifiers (`URV.exe`, QSettings organization/application names, file names, URLs, keys, and the `urv` prefixes) are unchanged for compatibility.
- Beta 0.4.2 historical records are unchanged. This includes `docs/DECISIONS.md`, `docs/SESSION_HANDOFF.md`, `docs/RELEASE_NOTES_BETA_0.4.md`, the Beta 0.4.2 verification and audit records, all of `dev/license_review/**`, and the `ThirdPartyLicenses/` records that describe the Beta 0.4.2 build evidence.

## 3. Skin selection moved to View > Skin

- Removed the Skin selector from the Navigator Display panel.
- Added a **View > Skin** submenu with three exclusive, checkable actions in the same order: **Classic**, **Light**, **Dark**.
- The saved preference key is unchanged (`display/skin`, mirrored to the user-data store as `display.skin`). Classic remains the default when the value is missing, empty, or unknown.
- A failed save restores the previous selection and shows the existing warning. Switching skins still preserves UI zoom.

## 4. Dark skin contrast

- `dev/skins.py` now styles dark-skin menu item text, disabled text for buttons, menus, combo boxes, check boxes, radio buttons, labels, and group boxes, and combo-box popup lists (`QComboBox QAbstractItemView`).
- Classic and Light stylesheets are unchanged.
- Offscreen screenshot checks show readable dark-skin text in the View > Skin submenu and in a remaining combo popup, with the check mark visible. Disabled text colors are covered by a stylesheet test; they were not checked in a screenshot.

## 5. License tier

- Removed **Tools > License Tier (Testing)**, `_set_license_tier`, and `_license_actions`.
- `LicenseManager`, both tier values, the stored `license/tier` key, startup validation, and feature guards remain for future use.
- The default tier when no value is stored is now **Professional**, so multiple submissions, non-eCTD folders, and user links remain available without the testing menu. An invalid stored value still fails startup validation and triggers the settings recovery dialog.
- Updated `USER_DATA_STORAGE.txt`.

## 6. Viewer toolbar

- Removed the Viewer **Actions** button, its menu, and `_sync_document_actions_button`.
- The Viewer toolbar now shows Bookmarks followed by direct buttons: **Reveal in Submission Tree**, **Open in Separate Window**, **Open in Default Application**, **View Linked Records**, and (when applicable) **View DMS Metadata & Provenance**. **Form Viewer** and **Original PDF Pages** remain after them when applicable.
- Labels, tooltips, enabled states, and visibility rules are unchanged. At narrow widths, extra buttons move into the built-in QToolBar overflow menu. The toolbar test confirms the overflow button appears at 320 px and no visible button is clipped.

## 7. Beta notice

- The existing startup dialog now states that URV is beta software, features and behavior may change, and important information must be verified against the original source documents. The phrase "For evaluation and testing purposes." was removed. No second startup dialog was added.
- The **Help > About URV** dialog includes the same beta notice. No new Help menu item was added.
- The status bar shows a plain left label **URV Beta 0.5** with theme colors and no icon. Temporary status messages hide it, and it returns when the message ends. The persistent "Ready" messages were removed so the label is the normal left content.

## 8. Snapshot startup dormant

- Removed **Tools > Enable Snapshot Startup (Experimental)** and its settings handler. The menu item did not show a clear difference in normal use: it acted only after a clean close and next start, fell back after incomplete scans or setting changes, and competed with the default progressive startup path.
- The snapshot code, `features/enable_snapshot_startup` flag (off by default), and startup handling remain in source as a dormant option. No menu control sets the flag in Beta 0.5. When the flag is enabled by settings, close still saves a snapshot and the next start still restores it.

## 9. User configuration consolidation (UDP-2)

- Added `dev/user_config.py`, a store-backed bridge for the remaining user configuration keys. Runtime startup attaches the active `UserDataManager` to the shared QSettings object. Managed values use `settings.json` under `user_settings` first, fall back to QSettings when the store has no value, migrate valid legacy values into the store, and dual-write on save.
- Consolidated keys include workspace registrations and session, library roots, linked folders and files, license tier, DMS connection profiles and sources, feature flags, display content areas, relevance settings, Leafy enablement and frequency, and the link-project folder.
- QSettings is **not retired**. Temporary default settings, isolated INI profiles, unmigrated keys, and Leafy position keep their existing QSettings behavior. Restore authority suppresses legacy fallback for settings.
- Reset Settings also clears consolidated configuration in the store but keeps review, entity, identity, and link data. Backup snapshot materialization includes unmigrated managed QSettings values in the copied `user_settings` object.
- Invalid stored configuration falls back to QSettings when settings are not authoritative and raises an error when they are authoritative. Updated `USER_DATA_STORAGE.txt`, `docs/ARCHITECTURE.md`, and `URV_User_Data_Inventory.md`. Added `test_user_config.py`.

## 10. Version and metadata

- `URV_VERSION` is `"0.5"` in `desktop_app.py` and `combined_pdf.py`.
- `packaging/version_info.txt` uses `filevers`/`prodvers` `(0, 5, 0, 0)` and strings `FileVersion`/`ProductVersion` `0.5.0`.
- Updated build checks in `static_checks.py`, fallbacks in `packaging/notice_package.py`, and release tests in `test_release_build.py`.
- Updated current version text in `docs/RELEASE_BUILD.md` and `docs/CURRENT_STATE.md`. Historical Beta 0.4 and Beta 0.4.2 references are preserved.

## 11. Validation status

Source-side validation run on 2027-01-01:
- `validate_code.py`: PASS (syntax, undefined names, and imports).
- `static_checks.py`: PASS; version metadata consistent (display `0.5`, file `0.5.0`).
- Focused offscreen tests (`test_document_viewer_dock`, `test_user_preferences`, `test_licensing`, `test_release_build`, `test_combined_pdf`): 127 tests ran; 4 skipped, 1 error. The error is the pre-existing baseline issue in `test_spec_with_installed_distributions_selects_all_required_resources`: `docs/DMS_PROFILE_MASTERCONTROL_MOCK.json` is missing from this checkout. No new failures.
- Notice package assembly and verification tests pass with application version `0.5`.
- UDP-2 focused tests (`test_user_config`, `test_user_data_manager`, `test_user_preferences`, `test_licensing`, `test_feature_flags`, `test_product_relevance`, `test_restored_workflows`, `test_user_entity_data`, `test_user_review_data`, `test_backup_snapshot`, `test_restore_*`, `test_session_manager`, `test_record_links`, `test_hidden_records`, `test_core_workflows_r5`, `test_dms_sources`): passed, except the pre-existing `test_record_links` tree-index test was corrected earlier and DMS mock-profile tests remain blocked by missing profile files in this checkout.

Manual checking on 2027-01-02 (pre-exe build, tester-reported):
- PASS: startup beta screen, product name "Unified Regulatory Viewer", progressive loading, View > Skin menu location, skin persistence, zoom kept after skin change, Viewer action buttons, narrow-window button access, removal of the two Tools items, About URV text, URV Beta 0.5 status-bar label, normal startup and close, and no visible "Universal Regulatory Viewer" text.
- PARTIAL: dark skin contrast. Skin menu text is fixed. A few other dark-skin text cases remain unreadable and are deferred to the next revision.
- NOT TESTED manually: workspace/stored data migration and the DMS path.
- Full report: [MANUAL_TESTING_REPORT_BETA_0.5.md](MANUAL_TESTING_REPORT_BETA_0.5.md).

Not yet done (see Phase 9 of the plan):
- Isolated locked Windows build of `URV.exe`.
- Executable verification, notice package verification against the built executable, and packaged metadata inspection.
- Windows Sandbox smoke test and packaged-runtime manual checks.
- Signing, timestamping, security scans, and release archive.
