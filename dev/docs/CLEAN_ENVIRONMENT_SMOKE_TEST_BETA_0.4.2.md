# URV Clean-Environment Smoke-Test Report (Beta 0.4.2)

Recorded: 2026-12-30
Reported by: Michael Matthews (tester)
Application: Universal Regulatory Viewer (URV), Beta 0.4.2 executable
Test type: Clean-environment functional smoke test
Test environment: Windows Sandbox on a Windows 11 Pro host
Test dataset: Synthetic eCTD application, IND 731415
Overall result: PASS (9 tests passed, 0 failures)

## Artifact identity

The report itself did not record the executable's build identifier, version, or hash. The tester later confirmed (2026-12-30) that the tested file was candidate-003, Beta 0.4.2: `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe`, 75,883,952 bytes, SHA-256 `2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE`, FileVersion/ProductVersion `0.4.2`, Authenticode `Valid` (signed by SSL.com for Michael Matthews, timestamped). The recorded unsigned pipeline build at `C:\URV-builds\candidate-003` has SHA-256 `7a3c37a4…` and `NotSigned`; the signed file is 11,058 bytes larger. See [RELEASE_BUILD.md](RELEASE_BUILD.md), "Candidate-003 signed executable".

## 1. Objective

Verify that the packaged URV executable launches and performs selected core functions in a clean Windows environment without development tools or dependencies installed on the host computer. The test also gives preliminary evidence of PDF function after the removal of PyMuPDF.

## 2. Test environment

- Testing used Windows Sandbox on a Windows 11 Pro computer.
- The packaged executable was copied into the sandbox and launched without installing Python, Qt development tools, or other development dependencies.
- A synthetic eCTD application was used to evaluate basic function.

Limitations stated in the report: the test was virtualized; hardware compatibility on physical computers was not evaluated; the build identifier and version were not recorded; testing covered selected core functions only.

## 3. Test results

| ID | Test description | Result |
| --- | --- | --- |
| ST-001 | Launch packaged executable without development environment | PASS |
| ST-002 | Display main application interface | PASS |
| ST-003 | Load synthetic eCTD application | PASS |
| ST-004 | Display regulatory history and eCTD hierarchy | PASS |
| ST-005 | Open and render PDF documents | PASS |
| ST-006 | Display Dark UI skin | PASS |
| ST-007 | Perform PDF text search | PASS |
| ST-008 | Navigate application chronology | PASS |
| ST-009 | Generate combined PDF | PASS |

Summary: 9 passed, 0 failures.

## 4. Observations reported

- **Startup:** URV launched in Windows Sandbox. The main interface showed the Navigator, Viewer, and Search panels. No immediate startup errors were observed.
- **eCTD navigation:** The synthetic IND 731415 application loaded. Regulatory history and the eCTD module hierarchy showed, including Module 2 document organization.
- **PDF:** Documents opened and rendered. PDF search and combined-PDF generation passed. The report calls this positive evidence that selected PDF function still works after PyMuPDF removal.
- **Interface:** The Dark skin showed. Navigator, document tabs, and the PDF viewer were visible and functional.

## 5. Not evaluated (from the report)

Large-workspace loading and performance; hardware compatibility; all supported document formats; DMS connectivity and network behavior; complete regional XML compatibility; all UI skins and display configurations; complete third-party licence compliance; installation, upgrade, and removal behavior. The report does not record these as defects; they were outside its scope.

## 6. Conclusion (from the report)

The packaged executable launched and performed selected core functions in a clean Windows Sandbox. Testing confirmed startup and interface rendering, synthetic eCTD load, regulatory history and chronology navigation, PDF viewing and search, combined-PDF generation, and Dark skin rendering. No failures were reported. The report states that it does not establish full application validation, compatibility on all environments, or readiness for commercial distribution.

## 7. Disposition and open items

The report recommends accepting the results and repeating clean-environment smoke testing for the next release candidate, especially after changes to packaging, third-party dependencies, or PDF function.

Status against the F-08 checks in [CANDIDATE_001_ARTIFACT_INSPECTION.md](CANDIDATE_001_ARTIFACT_INSPECTION.md):

- **Item 6 (manual clean-machine checks):** Partly addressed. This report covers normal launch, main interface, application load, PDF viewing, PDF search, and combined PDF. Follow-up manual checks on the same signed candidate-003 executable were reported by the tester on 2026-12-30 (table below): PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery. UNKNOWN: error paths, worker timeouts, and cleanup. Not recorded: eCTD v4 and restart persistence, links and Product Relevance Review/Leafy, the full PDF/XLSX/XML/SPL/XPT viewer set, application-control policy, cancellation, and source-file integrity.
- **Item 4 (signing):** Done for the executable. Authenticode is `Valid`; the timestamp is from SSL.com. `build\release\URV.exe.sha256` holds the signed hash `2F4A741D…`; the pre-signing hash `7a3c37a4…` is kept in `build\release\URV.exe.pre-signing.sha256`.
- **Item 5 (automated `--release-smoke`, 15 checks on a clean machine without a system VC++ runtime):** Not run. The Windows Sandbox test used the normal GUI launch, not `--release-smoke`. On 2026-12-30 the owner directed that the clean-machine test is finished and accepted this automated check as not required.
- **Final scans, final signed-artifact verification, and final signed archive:** Completed 2026-12-30 on the signed candidate-003 executable: artifact/notice comparison (39/39 checks), Windows Defender scan (no threats), OSV scan of 20 locked pins (0 hits), and the signed archive with checksums. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- **Licence/legal reviews (D-3, D-4, D-5 and F-01 to F-05):** Still open. This test does not address them.

### Owner decision on the clean-machine test (2026-12-30)

The owner directed on 2026-12-30 that the clean-machine test for candidate-003 is finished. The clean-machine evidence is the Windows Sandbox smoke test above (9/9) on the signed candidate-003 executable. The automated `--release-smoke` was not run; the owner accepted it as not required. The UNKNOWN and not-recorded manual items stay recorded as not tested.

## 8. Follow-up manual checks (tester-reported, 2026-12-30)

Same signed candidate-003 executable:

| Area | Result |
| --- | --- |
| Startup notice | PASS |
| DOCX | PASS |
| eCTD v3 | PASS |
| Reports and exports | PASS |
| eSTAR | PASS |
| Settings recovery | PASS |
| Error paths | UNKNOWN |
| Worker timeouts | UNKNOWN |
| Cleanup | UNKNOWN |

This record is a factual summary of the tester's reports, not a legal or release approval.
