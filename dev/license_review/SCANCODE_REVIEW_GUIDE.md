# ScanCode Review Guide

This guide documents local ScanCode Toolkit scans for URV. On 2026-12-30, ScanCode Toolkit 33.0.0 ran locally for the Source, Notices, and Artifact profiles and produced four JSON reports. The tool was installed with user permission in a temporary isolated Python 3.14 environment outside the project. No data was uploaded, and no project dependency or `URV.exe` was changed. The reports are raw scan evidence; they are not legal conclusions. The reconciliation of these reports is recorded in `SCANCODE_RECONCILIATION.md`.

## Tool and environment

- Windows PowerShell 5.1 or PowerShell 7.
- ScanCode Toolkit available as `scancode` on `PATH`, or pass `-ScanCodeExe <path>`.
- For the 2026-12-30 run, ScanCode Toolkit 33.0.0 (SPDX License List 3.28, ScanCode output format 4.1.0) was installed at `%TEMP%\urv-license-review\scancode-tools\venv\Scripts\scancode.exe`.
- The package does not install ScanCode and does not upload data. ScanCode runs locally.
- Generated reports and logs default to `%TEMP%\urv-license-review\scancode`. Use `-OutputDirectory` to choose another folder. Keep reports out of Git or in a non-committed evidence folder. The 2026-12-30 run is archived outside Git at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`.
- No ScanCode credentials are used or stored.

The runner uses these ScanCode options:

- `-l` (`--license`): licence detection.
- `-c` (`--copyright`): copyright detection.
- `-p` (`--package`): package identification.
- `-i` (`--info`): file information (path, type, size, hashes where provided by ScanCode).
- `--json-pp <file>`: pretty-printed JSON report.
- `-n <number>`: worker processes (default 4).
- `--ignore <pattern>`: exclusion patterns for the Source and Artifact profiles.

The runner stops on a non-zero exit code and does not claim success without a created report.

## Scan profiles and targets

### Source profile

Scans the repository root so tracked URV source, tests, docs, config, assets, web demo, and existing notice materials are visible.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Source
```

Default excludes for this profile:

- `.git` (Git internals)
- `.freebuff` (local tool state)
- `.venv` (virtual environment at any depth)
- `__pycache__`, `*.pyc`, `*.pyo` (generated caches)
- `**/dev/license_review` (this review package and its generated snapshot, not URV product source)
- `**/dev/build/**`, `**/dev/dist/**` (generated build outputs from local builds)
- `*.log`, `*~$*` (temporary/log files, including Office lock files)

These exclusions do not hide distributed components: `dev/assets`, `dev/config`, `dev/docs` DMS profiles, `dev/ThirdPartyLicenses`, and all production modules remain in scope. The built executable and its notice folder are outside the repository and are covered by the Artifact and Notices profiles. If a distributed component is ever placed under an excluded path, update the script before relying on the scan.

### Notices profile

Scans the repository `dev/ThirdPartyLicenses/` inventory and, when candidate-003 is found, the recipient `dist/THIRD-PARTY-NOTICES/` folder. It creates two separate reports: `scancode-notices.json` for the repository inventory and `scancode-notices-candidate.json` for the candidate folder. ScanCode 33.0.0 rejects multiple absolute input paths on Windows, so the runner gives each target its own report.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Notices
```

Use these reports to check copyright/licence text extraction in existing notices, detect attribution gaps, and cross-check the 259-component manifest. ScanCode may report many licence matches inside licence text files themselves; that is expected and is not evidence that those files are executable components.

### Artifact profile

Scans the candidate-003 `dist` folder, which must contain only `URV.exe` and `THIRD-PARTY-NOTICES`. The runner stops if extra entries are present.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Artifact -CandidateRoot "$env:USERPROFILE\OneDrive\URV development\builds\candidate-003"
```

`-CandidateRoot` is optional if the folder is found through `URV_CANDIDATE_ROOT`, the default OneDrive builds path, or `C:\URV-builds\candidate-003`. ScanCode inspects bytes and strings; it does not unpack a PyInstaller one-file archive and cannot prove the licence of statically linked native code. Use this report alongside the notice package and `distribution_inventory/`, not as a replacement for binary composition evidence.

### All profile

Runs Source, Notices, and Artifact reports in one command and requires a candidate-003 folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile All -CandidateRoot "$env:USERPROFILE\OneDrive\URV development\builds\candidate-003"
```

## Results from the 2026-12-30 run

All four reports are valid JSON with no top-level errors, no warnings, and zero per-file `scan_errors`.

| Report | Target | Files | Licence files (detections) | Copyright files (copyrights) | Package files | Scan errors | Bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `scancode-source.json` | Repository root | 632 | 344 (1,687) | 261 (1,435) | 3 | 0 | 6,836,829 |
| `scancode-notices.json` | `dev/ThirdPartyLicenses/` | 343 | 324 (1,438) | 247 (1,403) | 0 | 0 | 4,476,699 |
| `scancode-notices-candidate.json` | Candidate `dist/THIRD-PARTY-NOTICES/` | 336 | 328 (1,908) | 250 (1,408) | 0 | 0 | 6,245,788 |
| `scancode-artifact.json` | Candidate `dist/` | 337 | 329 (1,927) | 251 (1,410) | 1 | 0 | 6,555,554 |

Report SHA-256 values:

```text
2762052df1b366c8448d6d68a3b5045f6a79b67825651e322eb2b50d44707bfb  scancode-source.json
008df32e72bb8590c234966826dd1131fb380c4b1dc2062b91a04a6f252f2cb6  scancode-notices.json
1d926c96b555734cdb378f718f7b995d58d672bba01398d3810068eac9048043  scancode-notices-candidate.json
1f1e6213594644e5376744930634e16c5b96e0acc457c9de95537cdfddf62f1e  scancode-artifact.json
77ad82ee233ea1a36ee73e0616d3adeb569defe98682840c18b0eb4d6049172c  scancode-command-log.txt
```

Run observations:

- The Source report contains no `.git`, `.venv`, `license_review`, or `__pycache__` paths. It covers 632 of the 634 tracked files. ScanCode's built-in default VCS ignores skip `.gitignore` and `dev/.gitattributes`; those two files have no product-code licence signal.
- The repository notice report covers all 343 files under `dev/ThirdPartyLicenses/`, including `_Tracker.xlsx`.
- The candidate notice report covers all 336 files in `dist/THIRD-PARTY-NOTICES/`, including `manifest.json`.
- The artifact report covers exactly two top-level entries: `dist/URV.exe` and `dist/THIRD-PARTY-NOTICES/` (336 files). ScanCode records `URV.exe` as 75,883,952 bytes, PE32+ GUI x86-64, SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`. That matches the current signed candidate-003 executable. The report has 19 licence detections and 2 copyright findings for the executable.
- The reports and command history are archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30` (four JSON reports and `scancode-command-log.txt`). The archive folder is outside Git, and its files were byte-compared with the run output and match. The archive is not included in `PACKAGE_MANIFEST.json`.
- Reconciliation with the 259-component notice manifest and component inventory is recorded in `SCANCODE_RECONCILIATION.md`. All 335 manifest files are present and match their recorded SHA-256 values; 257 of 259 components have at least one licence detection. The two components without a detection are `qt:qtgui:icc-srgb-color-profile` (permission text present, custom ICC terms) and `runtime:msvc` (proprietary terms record). The artifact report adds no confirmed component.

## Expected reports and record keeping

The runner creates one JSON report per ScanCode target in the output directory:

- `scancode-source.json`
- `scancode-notices.json` (repository notices)
- `scancode-notices-candidate.json` (candidate notice package, when found)
- `scancode-artifact.json` (candidate `dist`, when found)

It also writes `scancode-command-log.txt` with the version, targets, command lines, output summaries, and report paths. Record the ScanCode version, command, date/operator, report path, report SHA-256, and any scan warnings. A report hash can be generated with:

```powershell
Get-FileHash -Algorithm SHA256 "$env:USERPROFILE\OneDrive\URV development\license_review_evidence\scancode-2026-12-30\scancode-source.json"
```

## Scope limitations

- **Source scan** sees URV's own code, tests, docs, vendored notice materials, and the browser demo. It cannot establish which Python modules are actually bundled; compare with `distribution_inventory/bundled_files.json`.
- **Source default ignores:** ScanCode 33.0.0 skips `.gitignore` and `dev/.gitattributes` by default. These are Git configuration files, not runtime components.
- **Pattern quoting:** do not start an ignore pattern with `~`. ScanCode expands a leading `~` to the user profile path. Use `*~$*` for Office lock files.
- **Notice scan** extracts licence and copyright text from licensing documents. It does not prove that a notice matches a binary or that all obligations are met.
- **Artifact scan** is a byte/string scan of a compiled executable and its notice folder. It cannot enumerate PyInstaller archive members, Rust crates, Qt internal components, or OpenSSL versions. Use `snapshots/release_artifacts/candidate-003/` and the existing artifact inspection records.
- **PyInstaller one-file executable:** ScanCode may not identify package/binary contents reliably. The candidate snapshot's `bundled-resources.json` and notice manifest are the authoritative file lists for this review.
- **No third-party database update:** ScanCode license detection uses the installed ScanCode version's SPDX License List 3.28 index. Record the tool version; do not update license caches inside the repository.
- **False positives and false negatives:** generated code, minified/derived code, short licence snippets, and binary licence text need human review. Missing detection is a coverage gap, not a confirmed legal violation.
- **Git-tracked vs candidate snapshot:** the source scan uses the current working tree, which has 11 pre-existing modified record files. The Artifact scan uses the frozen candidate-003 folder. Differences between them are expected where candidate-003 predates later record edits; record them instead of treating them as a build match.
- **Do not scan:** `.git`, `dev/.venv`, caches, `dev/license_review` (unless specifically reviewing the review package), generated build intermediates, or temporary files. The script excludes them in the Source profile; the Artifact profile selects only the distribution output.

ScanCode 33.0.0 ran locally on 2026-12-30 for Source, Notices, and Artifact. `SCANCODE_RECONCILIATION.md` records the reconciliation of these reports with the component inventory and notice manifest. The reconciliation is technical evidence only. It does not provide legal clearance or close the open legal and release items in `COVERAGE_GAPS.md`.
