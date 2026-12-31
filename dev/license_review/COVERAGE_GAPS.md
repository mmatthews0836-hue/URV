# Coverage Gaps and Review Concerns

This file separates confirmed evidence gaps from potential concerns and external legal questions. A missing record or an automated-tool miss is not a legal violation. No legal conclusion is made here.

## 1. Snapshot, artifact, and tool status

### Confirmed facts

- **Source snapshot is a dirty working tree.** Branch `main` is at commit `126a65f9b4bf8167b1d601018e0726ad34331b5f` with 11 pre-existing modified tracked files. `source_inventory/source_manifest.json` records them. Those edits were present before this review package was created and were not changed or reverted.
- **Candidate-003 is a frozen build-time snapshot.** It was built from committed `126a65f`. The four `ThirdPartyLicenses/` text files later edited in the working tree are not the candidate's frozen copies; the candidate's notice manifest still matches its own frozen folder. The current source inventory therefore differs from the candidate snapshot for those documents.
- **Candidate-003 is now signed after the build.** The moved executable is 75,883,952 bytes with SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`. `Get-AuthenticodeSignature` reports `Valid`, signer `CN=Michael Matthews`, issuer `SSL.com Code Signing Intermediate CA RSA R1`, and timestamp signer `SSL.com Timestamping Unit 2026 E1`. This replaces the earlier observed unsigned state (75,872,894 bytes, SHA-256 `7a3c37a4...`).
- **Signed hash metadata is recorded (updated 2026-12-30).** `build/release/URV.exe.sha256` records the signed hash `2f4a741d...`; the pre-signing hash `7a3c37a4...` is kept in `URV.exe.pre-signing.sha256`; `build/release/signature-status.txt` says `Signed`. The compliance records describe candidate-003 as signed at the OneDrive path, and the final verification record is `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`. (At snapshot time the hash file still held the unsigned hash.) This review package snapshot was not rewritten.
- **The drift between the candidate and the existing records was reconciled on 2026-12-30.** The review package snapshot retains the state at capture time; the current status and evidence are in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- **Recipient notice package integrity is confirmed for the manifest.** The project verifier returned `status: ok` with 259 components, 335 files, and 332 licence files; an independent check found all 335 manifest-listed files present with matching SHA-256 values, no extra files except `manifest.json`, and `LICENSE` equal to the repository root `LICENSE` (`8ceb4b9e...`). This does not prove legal sufficiency.
- **A post-signing executable inspection was run on 2026-12-30.** The signed file passed 39/39 checks: the PyInstaller archive opened (603 entries), all resources, binaries, data, and modules were present, and the 332 embedded `ThirdPartyLicenses/` files matched the recipient `licenses/` files and the manifest SHA-256 byte for byte. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- **FOSSA ran locally without upload.** FOSSA CLI 3.24.1 was installed in a temporary folder and ran `fossa analyze --output --json` on 2026-12-30. It selected one `setuptools` target and produced 14 pinned packages matching `requirements-win.lock` (13 runtime plus `pyflakes`). `FOSSA_API_KEY` is not set, so no upload, cloud project, server-side licence report, or attribution report exists. See `FOSSA_REVIEW_GUIDE.md`.
- **ScanCode ran locally and findings were reconciled.** ScanCode Toolkit 33.0.0 was installed with permission in a temporary isolated Python 3.14 environment and ran Source, Notices, and Artifact on 2026-12-30. Four JSON reports and `scancode-command-log.txt` are archived outside Git at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`, with zero scan errors. No data was uploaded. `SCANCODE_RECONCILIATION.md` records the reconciliation: all 335 manifest files and hashes match, 259/259 components have notice files, 257/259 components have at least one licence detection, and all 8 no-detection manifest files were reviewed. The two zero-detection components are `qt:qtgui:icc-srgb-color-profile` and `runtime:msvc`. Counts, hashes, and limits are in `SCANCODE_REVIEW_GUIDE.md`.
- **FOSSA config target behavior is verified for CLI 3.24.1.** CLI 3.24.1 did not detect `dev/requirements-win.lock` by filename and lists requirements files as a `setuptools` target. `.fossa.yml` now targets `dev/license_review/fossa`; `fossa/requirements-win.txt` is a byte-identical copy of the lock. Local analysis selected only that target and skipped three other discovered targets. Keep the copy in sync when the lock changes.
- **ScanCode scope details are verified for this run.** The runner uses `-l -c -p -i --json-pp -n --ignore`. ScanCode 33.0.0 rejects multiple absolute input paths on Windows, so Notices writes separate repository and candidate reports. ScanCode's built-in VCS ignore skips `.gitignore` and `dev/.gitattributes`, leaving 632 of 634 tracked files in the Source report.

### F-08 status (updated 2026-12-30; see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`)

- The post-signing SHA-256 and signature metadata are recorded in the release records.
- Clean-machine test: the owner directed on 2026-12-30 that it is finished, based on the tester-reported Windows Sandbox run (9/9) on the signed executable. The automated `--release-smoke` was not run and was accepted as not required. See `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`.
- The UNKNOWN / not-tested manual checks in `docs/RELEASE_BUILD.md` remain open.
- Final security scans (Windows Defender, OSV, VirusTotal) and the final signed-artifact comparison against the notice manifest and bundled-resource inventory are complete; the signed archive and checksums are retained.
- Candidate-001 and candidate-002 remain older unsigned evaluation builds.

## 2. Distribution vs source/development scope

Confirmed scope differences:

| Item | Source / development | Candidate-003 distribution |
| --- | --- | --- |
| `pyflakes` 4.1.0 | Direct requirement; validation only | Not bundled |
| `pip` 26.2.2 | Present in `dev/.venv` and candidate build environment | Not bundled |
| PyInstaller, altgraph, packaging, pefile, pyinstaller-hooks-contrib, pywin32-ctypes, setuptools | Build toolchain in `requirements-build-win.lock` | Not ordinary Python packages; PyInstaller bootloader and hooks-contrib runtime code are embedded |
| `macholib` | macOS build lock only | Not used for Windows |
| `dev/web-demo/` JavaScript, CSS, HTML | Custom fictional browser demo | Not bundled by `urv.spec` |
| Tests, docs, `Code clean up files/`, `_Tracker.xlsx` | Repository only | Not bundled |
| `dev/license_review/` | Review package | Not bundled |
| `assets/logo.png` | Bundled by the `assets/` allowlist; unreferenced | Bundled; provenance unverified (F-13) |
| `config/ectd_v4_contexts.json` | Bundled | Bundled; label origin undocumented (F-17) |
| `dev/ThirdPartyLicenses/` source texts | Source inventory | 332 files embedded in `URV.exe`; recipient mirror in `THIRD-PARTY-NOTICES/licenses/` |

The installed `dev/.venv` has 15 distributions. Candidate-003's `build/release/components.json` records 22 packages, including build tools. The difference is explained in `dependency_inventory/installed_packages.json` and `candidate_build_environment.json`; do not count all 22 as distributed Python packages.

## 3. Automated-tool coverage gaps

### FOSSA

- The configured target covers only the Windows runtime requirements lock closure (13 runtime packages plus `pyflakes`). FOSSA CLI 3.24.1 detects the `.txt` copy, not the `.lock` filename. The local-only run returned all 14 pins as direct dependencies with no dependency edges because the lock is a flat list. Build tools, development tools, and the macOS lock are excluded by design and need a separate review if wanted.
- FOSSA will not automatically discover components embedded inside compiled binaries: Qt's 59 third-party components, PDFium internals, Skia, mtdxpdf's Rust crates, cryptography's OpenSSL 4.1.1 and Rust crates, CPython's incorporated libraries, or Microsoft runtime DLLs.
- The PySide6 wheels declare only `LicenseRef-Qt-Commercial.txt` and contain no Qt SBOM. FOSSA cannot derive Qt third-party obligations from the wheel metadata.
- FOSSA may report the outer licence of `mtdxpdf` (MIT) and `cryptography` (`Apache-2.0 OR BSD-3-Clause`) without showing their native third-party contents.
- Vendored licence texts and SBOMs under `dev/ThirdPartyLicenses/` are evidence documents, not package manifests. They need manual declarations or attachment to the FOSSA project.
- The rust SBOM component lists are conservative supersets. FOSSA cannot confirm which crates are linked; binary evidence shows only part of the set.
- The executable and its notice package are outside FOSSA's source dependency discovery; attach the distribution inventory manually in the review record.
- The FOSSA CLI local run produced no server-side licence report or policy result. Set `FOSSA_API_KEY` and run an authorized upload to get those results.

### ScanCode Toolkit

- The 2026-12-30 ScanCode 33.0.0 run produced four reports with no scan errors: Source (632 files), repository notices (343), candidate notices (336), and artifact (`URV.exe` plus 336 notice files). ScanCode's licence and copyright detection is pattern based and may miss embedded binary licences or report false positives in notice text. The findings are reconciled against the component inventory and notice manifest in `SCANCODE_RECONCILIATION.md`; that review remains technical and does not close legal or release items.
- The one-file `URV.exe` is not unpacked by ScanCode. It cannot enumerate `PYZ.pyz` modules, Qt plugins, Rust crates, or static libraries.
- The Source profile scans the full working tree, including tests and docs, and excludes `.git`, `.venv`, caches, generated build folders, and this review package. These exclusions were verified in the report and do not remove any file that `urv.spec` bundles. ScanCode's built-in VCS ignore skips `.gitignore` and `dev/.gitattributes`.
- The Notices profile scans licence texts and may produce many expected matches in licence/attribution files. Those matches do not prove code presence.
- The Artifact profile scans the candidate `dist` folder after confirming it contains only `URV.exe` and `THIRD-PARTY-NOTICES`. Its package/licence detection is not a substitute for the build metadata or notice manifest.

## 4. Confirmed evidence and provenance gaps

These are open evidence gaps recorded in existing URV compliance documents. They are not classified here as violations.

| Area | Gap | Existing reference |
| --- | --- | --- |
| Qt combined work | Whether GPL-3.0-or-later compatibility and the one-file LGPLv3 source-offer/relinking/installation wording are sufficient requires counsel review. A modified-Qt rebuild was not executed. | F-01, D-3; `ThirdPartyLicenses/Qt/BUILD-AND-RELINK.md` |
| Qt MPL-2.0 | Sufficiency of the Public Suffix List source statement for MPL-2.0 section 3.2 requires counsel review. | F-02, D-4; `MPL-2.0-SOURCE-STATEMENT.md` |
| Qt PDF version/evidence | Qt PDF 6.140.0 is mapped from `PySide6_Pdf 6.12.0.140` and exact source tags, not a PySide6 wheel SBOM (none is provided). Technical evidence is recorded; confirm with independent review. | F-02; `ThirdPartyLicenses/Qt/third-party/README.md` |
| mtdxpdf / Skia | The 130-crate SBOM is a conservative superset. Existing evidence maps prebuilt Skia libraries and embedded ICU data, but there is no full reproducible-build proof of every linked crate or Skia C++ file. | F-03; `ThirdPartyLicenses/mtdxpdf/third-party/` |
| cryptography / OpenSSL 4.1.1 | The 40-crate SBOM is a conservative superset. Legal review of notices and any additional NOTICE/attribution duties is open. | F-04, D-7; `ThirdPartyLicenses/cryptography/third-party/` |
| OpenSSL 3.5.9 (CPython runtime) | Licence text is present; exact build, NOTICE content, and attribution for the bundled CPython copies are not verified against the final artifact. | F-09; `ThirdPartyLicenses/OpenSSL/LICENSE.txt` |
| CPython incorporated libraries | Exact compiled versions/provenance for libffi, bzip2, zlib-ng, liblzma, mpdecimal, Expat, and Zstandard are not fully established for the final artifact. | F-10; `ThirdPartyLicenses/Python/LICENSE.txt` |
| Microsoft VC++ runtime | Redistribution is limited to licensed Visual Studio users; entitlement is not established in the repository. Legal review of the two bundled Qt-signed DLL copies is open. | F-05, D-5; `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md` |
| PyInstaller bootloader / hooks | Bootloader is embedded though PyInstaller is a build tool. The bootloader exception and hooks-contrib licence scope need to be carried into the review record. | `COMPONENT_INVENTORY.md` sections 2 and 7 |
| pypdfium2 attribution | The shipped BSD-3-Clause template still has placeholder copyright terms; no separate pypdfium2 author notice was added. | F-12; `ThirdPartyLicenses/pypdfium2/LICENSES/BSD-3-Clause.txt` |
| `assets/logo.png` | Bundled, unreferenced, and provenance/licence is not documented. | F-13 |
| macOS prototype | `build_macos.py` has an internal prototype Qt licence exception and is not for distribution; no public macOS release should rely on it. | F-14 |
| Internal tracker | `_Tracker.xlsx` has stale/contradictory rows and is excluded from packaging. | F-15 |
| Historical PyMuPDF/MuPDF | Not active in current dependencies or candidate-003. Historical Alpha artifacts must not be distributed under AGPL/commercial terms. | F-16 |
| eCTD v4 labels | Origin/reuse basis for `config/ectd_v4_contexts.json` labels is undocumented. | F-17, D-8 |
| PDF trademark wording | Review of Adobe PDF trademark usage in UI/help/marketing text is open. | F-18, D-9 |
| Artifact SBOM | The notice package manifest is not a standardized artifact SBOM; existing SBOMs cover only selected Qt, mtdxpdf, and cryptography components. | F-19 |
| Existing record accuracy | Some existing records still contain stale candidate status/path wording and duplicate lines; this review package preserves them unchanged. | F-11, F-15; `existing_compliance_materials/` |

## 5. Potential concerns requiring evidence or interpretation

Potential concerns are questions, not confirmed violations:

- **GPL-3.0-or-later compatibility with the full dependency set.** The owner chose GPL-3.0-or-later and relies on the LGPL-3.0 option for Qt/PySide6/shiboken6. Compatibility with all bundled terms, including the one-file executable structure, still needs counsel review (D-3). On 2026-12-31 the owner added a commercial licence option (root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`). The public licence remains GPL-3.0-or-later; a proprietary commercial build would need counsel review of the same LGPL-3.0 relinking/source-offer or commercial Qt terms and third-party obligations.
- **One-file executable and LGPLv3 relinking/source availability.** The public source, `SOURCE-OFFER.md`, and `BUILD-AND-RELINK.md` are present, but their legal sufficiency and the installation-information question are unresolved (D-3).
- **MPL-2.0 Public Suffix List data.** The MPL-2.0 text and source pointer are included. Whether that satisfies MPL-2.0 section 3.2 for the distribution method is unresolved (D-4).
- **Microsoft runtime terms.** Whether the two Qt-signed DLL copies with the same PE payload as official Microsoft files count as unmodified redistributables is unresolved (D-5). Distribution is limited to licensed Visual Studio users.
- **Dual-license selections in Rust SBOMs.** `self_cell` 1.3.0 selects Apache-2.0 from `Apache-2.0 OR GPL-2.0-only`; other OR expressions use the documented selection rule. Independent review should confirm the selections and attribution.
- **PyInstaller bootloader exception.** The bootloader is distributed inside `URV.exe` under GPL-2.0-or-later with a bootloader exception; the exception and notice text need to be evaluated in the combined-work review.
- **OpenSSL/Rust NOTICE duties.** OpenSSL 4.1.1 has no NOTICE file per existing records; the cryptography crate archives were checked for NOTICE/acknowledgement files. Legal review of whether anything further is needed remains open (D-7).
- **Notice scope vs actual binaries.** Existing notice sets are comprehensive on paper, but binary mapping for Qt's 59 components, Rust crate subsets, and Skia C++ contents is not a reproducible-build proof.
- **ScanCode reconciliation questions.** The technical reconciliation in `SCANCODE_RECONCILIATION.md` adds no confirmed violation, but leaves questions for review: the custom ICC sRGB attribution wording; the XSVG licence label difference (HPND-sell-variant versus ScanCode `x11-keith-packard`); the 202 development Python files without detectable per-file licence text (repository-level GPL text exists); and short artifact-only labels (`ace-tao`, `fastcgi-devkit`, `x11-tiff`) that have no matching notice names and need no action unless binary evidence shows otherwise.

## 6. Coverage actions needed before relying on tool results

1. FOSSA CLI 3.24.1 and ScanCode Toolkit 33.0.0 already ran from temporary folders. FOSSA local output is recorded in `FOSSA_REVIEW_GUIDE.md`; no FOSSA server-side report exists.
2. To obtain FOSSA licence findings, set `FOSSA_API_KEY` in your own environment and run the authorized upload; capture the report and review the manual declarations.
3. Use the four ScanCode reports and command log archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`, review the reconciliation in `SCANCODE_RECONCILIATION.md` and its review questions, and archive any rerun results separately.
4. Obtain written confirmation for open owner/legal items (D-3, D-4, D-5, D-7, F-09, F-10, F-12 to F-19 as applicable).
5. The signed candidate-003 hash and status were reconciled in the release records on 2026-12-30; the clean-machine test decision, final security scans, post-signing inspection, and signed archive are recorded in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`. The UNKNOWN / not-tested manual checks remain open.
6. Do not convert an unresolved gap into a compliance claim solely because a tool does not report it.
