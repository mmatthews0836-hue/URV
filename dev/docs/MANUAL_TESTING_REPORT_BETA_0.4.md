# URV Beta 0.4 - Manual Testing Report

Recorded: 2026-12-27
Build reference: Git commit `cc08eb0`, Windows executable
Note: `cc08eb0` is not present in this local repository clone (latest local commit is `f460f55`). The reference is recorded as supplied by the tester.

## Purpose

Document the results of initial manual testing after the recovery of functionality affected by PyMuPDF removal and the implementation of recent URV features.

## 1. Completed manual tests

| Feature | Status | Notes |
| --- | --- | --- |
| Combined PDF generation | PASS | Works very well. The restored functionality appears successful from the user's perspective. No issues identified. |
| PDF viewing | PASS | PDF documents display correctly. Viewing works well. No issues identified. |
| PDF search | PASS | Works correctly during manual testing. No issues identified. |
| Application search | PASS | Works correctly. No issues identified. |
| Current CMC View | PASS | Behaves exactly as intended and provides the desired regulatory navigation experience. No changes requested. |
| Navigator detachment | PASS | The navigator can be detached successfully. Works well during manual testing. No changes requested. |

## 2. Performance observations

### Application startup

Status: NEEDS INVESTIGATION

Startup timing does not appear noticeably faster than previous builds. This is a qualitative observation; no formal timing measurements have been collected.

Requested follow-up: investigate startup performance and identify potential bottlenecks. Do not implement performance optimizations yet. First establish measurable startup timing and identify where time is spent. Distinguish between:

- Executable launch time
- Time until the main window appears
- Time until the interface becomes responsive
- Time required to restore or load an application

Provide findings and recommendations before making performance-related code changes.

## 3. Testing pending

| Area | Status | Pending work |
| --- | --- | --- |
| Regional XML | NOT YET TESTED | Generate additional representative regional XML files. Future testing must include multiple regional Module 1 structures. The implementation must remain region-agnostic. |
| Reports and exports | NOT YET TESTED | PDF report generation, Excel report generation, multi-row Excel exports, report content verification. |
| eSTAR functionality | NOT YET TESTED | eSTAR identification, eSTAR inspection, relevant navigation and chronology behavior. |
| Application loading performance | NOT YET MEASURED | Small application loading, large application loading, initial versus repeat loading. |

## 4. Overall assessment

Initial manual testing is encouraging. Six functional areas passed initial user testing without reported problems. The combined-PDF restoration is particularly successful. Current CMC View meets the intended design requirements. Navigator detachment also works well. The only concern reported so far is the lack of noticeable startup performance improvement. This is not yet a confirmed regression. Additional testing is required before declaring the build fully validated.

## 5. Instructions recorded from the test report

1. Record these manual testing results.
2. Do not modify features that passed testing unless a specific defect is subsequently found.
3. Treat startup performance as an investigation task, not an immediate optimization task.
4. Do not begin Phase 5C architectural refactoring.
5. Do not make unrelated code changes.
6. Do not commit, push, or generate another executable based solely on this report.
7. Await further manual testing results or specific implementation instructions.

## 6. Clean-environment smoke test and manual checks (2026-12-30, Beta 0.4.2)

The tester reported a Windows Sandbox smoke test of the signed Beta 0.4.2 candidate-003 executable (SHA-256 `2F4A741D…`, Authenticode `Valid`) with the synthetic eCTD application IND 731415. Nine checks passed with no failures: launch without a development environment, main interface, application load, regulatory history/eCTD hierarchy, PDF render, Dark skin, PDF text search, chronology navigation, and combined PDF. The tester also reported manual checks on the same file: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery; UNKNOWN for error paths, worker timeouts, and cleanup. On 2026-12-30 the owner directed that the clean-machine test is finished; the automated `--release-smoke` was not run and was accepted as not required. Full report and open items: [CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md](CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md).
