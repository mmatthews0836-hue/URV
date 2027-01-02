# URV Beta 0.5 - Manual Testing Report

Recorded: 2027-01-02
Build reference: local pre-exe source build of Beta 0.5
Note: No Beta 0.5 executable was built, signed, or released. The tester supplied no commit hash for this build. Results below are tester-reported manual checks.

## Purpose

Record the manual checks of the Beta 0.5 pre-exe build before executable packaging and release work.

## 1. Completed manual tests

| Feature | Status | Notes |
| --- | --- | --- |
| Startup screen and beta notice | PASS | Shows URV Beta 0.5, "Unified Regulatory Viewer", the beta-software identification, and the behavior warning. |
| Progressive loading | PASS | Continues to work. |
| Skin menu location | PASS | Skin choices are under View > Skin, not Tools. They were removed from Display. |
| Skin selection persistence | PASS | The selected skin stays active after restart. |
| Skin change with zoom | PASS | Changing skin while a PDF is zoomed in keeps the zoom level. |
| Dark skin contrast | PARTIAL | Skin menu option text is now white and readable. A few other dark-skin cases still need text color changes so users can read them. Fix planned for the next revision. |
| Viewer action buttons | PASS | The buttons moved correctly. All buttons still work. |
| Toolbar at narrow width | PASS | A narrow window still lets the user access the buttons. |
| Removed Tools items | PASS | Tools no longer shows License Tier (Testing) or Enable Snapshot Startup (Experimental). |
| About URV | PASS | Help > About URV has the correct text. |
| Status bar label | PASS | The status bar shows URV Beta 0.5. |
| Product name check | PASS | No instance of "Universal Regulatory Viewer" was found in the app. |
| Startup and close | PASS | Normal start and close work. |

## 2. Defects and follow-up

| Item | Status | Follow-up |
| --- | --- | --- |
| Dark skin text contrast | OPEN | A few dark-skin cases still have unreadable text. Fix the text colors in the next revision. The skin menu option text is fixed. |

No other defects were reported.

## 3. Not tested

| Area | Status | Notes |
| --- | --- | --- |
| Workspace and stored data migration | NOT TESTED | The tester chose not to fully test workspace and stored data in this pass. The automated UDP-2 tests passed with temporary profiles. |
| DMS path | NOT TESTED | The tester could not test the DMS path in this pass. DMS automated tests remain blocked by missing profile files in this checkout. |

## 4. Overall assessment

The Beta 0.5 pre-exe build passed the manual checks for startup, progressive loading, skin behavior, toolbar changes, removed menu items, product name, and status bar. One open defect remains: some dark-skin text is still hard to read. The planned fix is in the next revision. Workspace/stored data migration and the DMS path were not manually tested.

## 5. Instructions recorded

1. Record these manual testing results as the completed Beta 0.5 manual report.
2. Fix the remaining dark-skin text colors in the next revision.
3. Do not start executable packaging, signing, or release work from this report alone.
