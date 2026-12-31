# License Review Checklist

Use this checklist while evaluating FOSSA and ScanCode results for URV. Record evidence and decisions in a separate review record. Do not overwrite the existing URV compliance documents or treat a checked box as a legal conclusion.

## A. Review package and evidence integrity

- [ ] `validation` result recorded for this package: manifest hashes, JSON parsing, required files, no credential patterns, no local-user-path patterns, PowerShell syntax.
- [ ] Confirm the review snapshot identity: branch `main`, commit `126a65f9b4bf8167b1d601018e0726ad34331b5f`, and 11 pre-existing modified files listed in `source_inventory/source_manifest.json`.
- [ ] Confirm no production code, dependency, packaging file, license decision, or existing compliance document was changed by the review package; `dev/license_review/` is the only new untracked folder.
- [ ] Verify `source_inventory/source_files.sha256` against the working tree if the snapshot is used after source changes (a changed source tree makes the snapshot stale).
- [ ] Confirm `dependency_inventory/pip_check.txt` reports no broken requirements.
- [ ] Confirm 15 installed distributions in `dev/.venv` and 13 runtime packages in `requirements-win.lock` are correctly distinguished from build-only packages.
- [ ] Confirm the candidate-003 snapshot copies match the frozen build metadata and top-level notice files recorded in `PACKAGE_MANIFEST.json`.
- [x] Signed candidate-003 facts are recorded: 75,883,952 bytes, SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`, Authenticode `Valid`, SSL.com timestamp. `URV.exe.sha256` now records the signed hash and `URV.exe.pre-signing.sha256` keeps the pre-signing hash `7a3c37a4...`; see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- [x] A full post-signing re-inspection of `URV.exe` was run on 2026-12-30 (39/39 checks; see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`).

## B. FOSSA preparation and analysis

- [x] FOSSA CLI installed separately with permission; version recorded: FOSSA CLI 3.24.1 in `%TEMP%\urv-license-review\fossa-tools`; release SHA-256 verified. No API key was set.
- [x] Run default local-only script: `Prepare-Fossa.ps1`. It exited 0, performed no upload, and logged local target discovery. FOSSA CLI 3.24.1 `list-targets` listed all repository targets with its no-filter warning.
- [x] Confirm `fossa/.fossa.yml` targets the runtime lock closure; CLI 3.24.1 did not detect `dev/requirements-win.lock` by filename. The config targets `dev/license_review/fossa`, containing `requirements-win.txt`, a byte-identical copy of the lock.
- [x] Review target discovery: `analyze` applied the filter, selected the one `dev/license_review/fossa` target, and skipped three other targets. Local output has 14 pins (13 runtime plus `pyflakes`). No FOSSA upload or licence report occurred.
- [ ] If upload is authorized separately: record authorization, existing `FOSSA_API_KEY` source (never the key value), interactive confirmation, transmission time, FOSSA project/revision, report URL/export.
- [ ] Record report or export path and SHA-256; record FOSSA CLI version and date/operator.
- [ ] Compare FOSSA-discovered Python packages with the 13 runtime packages in `COMPONENT_INVENTORY.md` section 1.
- [ ] Check whether FOSSA found `pyflakes`, `pip`, PyInstaller, altgraph, packaging, pefile, hooks-contrib, pywin32-ctypes, setuptools, or macholib; if found, mark them build/dev-only, not distributed Python packages.
- [ ] Add or check manual declarations for: Qt/PySide6/shiboken6 and 59 Qt components; PDFium, pypdfium2, pypdf, Qt PDF, mtdxpdf/Skia/Rust; cryptography/OpenSSL 4.1.1/Rust; OpenSSL 3.5.9; CPython incorporated libraries; Microsoft runtime; PyInstaller bootloader/hooks; application assets/config; build tools.
- [ ] Check whether FOSSA's outer-package licences (mtdxpdf MIT, cryptography Apache-2.0 OR BSD-3-Clause, PySide6 LGPL/GPL options) hide native-binary components; record the limitation.
- [ ] Do not mark FOSSA complete unless the report/export exists and its scope is recorded.

## C. ScanCode Toolkit analysis

- [x] ScanCode installed separately with permission; version recorded: ScanCode Toolkit 33.0.0 in a temporary isolated Python 3.14 environment, 2026-12-30.
- [x] Run Source profile; report path, SHA-256, counts, and command recorded in `SCANCODE_REVIEW_GUIDE.md`. Zero scan errors.
- [x] Review Source exclusions: `.git`, `.freebuff`, `.venv`, caches, `dev/build`, `dev/dist`, `license_review`. Confirm no distributed component is hidden by an exclusion. ScanCode's default VCS ignores skip `.gitignore` and `dev/.gitattributes`.
- [x] Run Notices profile; two reports recorded (343 repository notice files and 336 candidate notice files) with hashes; expected matches occur inside licence texts.
- [x] Run Artifact profile with resolved candidate-003; report and SHA-256 recorded; 337 files scanned (`URV.exe` and 336 notice files), zero scan errors.
- [x] Confirm `URV.exe` scan is not treated as proof of embedded module, Rust crate, Qt component, or OpenSSL contents. Recorded in `SCANCODE_RECONCILIATION.md` section 5.
- [x] Reconcile ScanCode licence/copyright findings with `COMPONENT_INVENTORY.md`, candidate notice manifest, and existing audit findings. Results: all 335 manifest files and hashes match; 257/259 components have at least one licence detection; record in `SCANCODE_RECONCILIATION.md`.
- [x] Record false positives, false negatives, and items requiring manual evidence; do not classify missing detection as a confirmed violation. Recorded in `SCANCODE_RECONCILIATION.md` sections 2 and 6.
- [x] Archive all four reports and `scancode-command-log.txt` outside Git at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`; archived files match the run output byte for byte.
- [x] Do not mark ScanCode review complete unless all four report files exist, hashes are recorded, and findings are reconciled (or the chosen subset is stated). ScanCode review for this run is complete: all four reports exist, hashes are in `SCANCODE_REVIEW_GUIDE.md`, and findings are reconciled in `SCANCODE_RECONCILIATION.md`. Re-run after tree or candidate changes; legal and release items remain open.

## D. Component-by-component reconciliation

### Core runtime and packages

- [ ] 13 runtime Python packages and versions match `requirements-win.lock`, candidate notice manifest, and installed package metadata: PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0, pypdfium2 5.16.0, pypdf 7.3.1, cryptography 51.0.1, cffi 2.1.1, pycparser 3.12, openpyxl 3.1.5, et_xmlfile 2.0.0, defusedxml 0.7.1, olefile 0.47, mtdxpdf 0.4.0.
- [ ] Runtime infrastructure recorded: CPython 3.15.2, OpenSSL 3.5.9, OpenSSL 4.1.1, SQLite 3.53.4, PyInstaller bootloader 6.22.3, PyInstaller Community Hooks 2026.9, Qt/PySide6/shiboken6 6.12.0, Microsoft VC++ runtime 14.44.35211.0 / 14.51.36247.0.
- [ ] Notice components total 259: 13 python-package, 8 runtime, 59 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust.
- [ ] Confirm no excluded component appears: PyMuPDF/MuPDF, ReadStat/pyreadstat, PyQt5/PyQt6/PySide2, NumPy, Narwhals, QML/Quick/WebEngine/VirtualKeyboard/QtTest, test/development files.

### Qt / PySide6 / shiboken6

- [ ] Confirm LGPL-3.0 option statement, Qt copyright notice, LGPL-3.0/GPL-2.0/GPL-3.0 texts, and LGPL obligations record are present.
- [ ] Confirm 59 Qt attribution files and 2 official Qt 6.12.0 CycloneDX SBOMs are present.
- [ ] Confirm Qt PDF 6.140.0 mapping: `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` 6.140.0.0 from `PySide6_Pdf 6.12.0.140`, `qtwebengine` v6.140.0, `qtwebengine-chromium` commit `e2b413ea...`.
- [ ] Confirm `opengl32sw.dll` Mesa 11.2.2 / LLVM 3.6.2 attribution.
- [ ] Review D-3: GPL-3.0-or-later compatibility, Qt licence option, one-file combined-work structure, relinking/source offer, installation information, and the 2026-12-31 commercial dual-licence option (a commercial/proprietary executable needs LGPL-3.0 compliance or a commercial Qt licence; root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`). Record counsel outcome separately.
- [ ] Review D-4: MPL-2.0 source-availability statement for Public Suffix List/libpsl.
- [ ] Confirm modified-Qt rebuild proof is still not executed; do not claim it is verified.

### PDF and document stack

- [ ] Confirm PDFium and pypdfium2 notices; note F-12 placeholder copyright/author notice gap and whether independent review considers it resolved.
- [ ] Confirm pypdf 7.3.1 licence text.
- [ ] Confirm mtdxpdf 0.4.0 SBOM, 130 Rust crate notice sets (including WOFF2 license for woofwoof 1.0.2), Skia notice set, and Windows prebuilt archive/binary evidence; mark SBOM as superset, not proof of all linked crates.
- [ ] Confirm Qt PDF third-party notice set and no separate PDFium/Adobe claim beyond evidence.
- [ ] Confirm no PyMuPDF/MuPDF active content or binary in candidate-003.

### cryptography, OpenSSL, and Rust

- [ ] Confirm cryptography 51.0.1 licence files, two wheel SBOMs, 40 Rust crate notice sets, OpenSSL 4.1.1 LICENSE/AUTHORS/ACKNOWLEDGEMENTS, and selected licence rule.
- [ ] Confirm OpenSSL 4.1.1 is statically linked in `_rust.pyd`; confirm OpenSSL 3.5.9 is the separate CPython runtime copy (`libcrypto-3.dll`, `libssl-3.dll`).
- [ ] Confirm no unsourced `libcrypto-3-x64.dll` or `libssl-3-x64.dll` is in candidate-003.
- [ ] Review F-09 (OpenSSL 3.5.9 exact build/NOTICE/provenance) and F-10 (CPython incorporated libraries) evidence; note both remain open.
- [ ] Review D-7 legal review of OpenSSL/Rust notices; record outcome.

### Microsoft runtime

- [ ] Confirm 10 of 22 inventoried runtime DLLs are bundled: 5 PySide6, 3 shiboken6, 2 PythonCore root files; 12 omitted files are not imported per existing record.
- [ ] Confirm 8 wheel DLLs match official Microsoft 14.44.35211.0 PE payloads after signature removal; 2 Qt-signed copies are PySide6 `MSVCP140_1.dll` and `MSVCP140_2.dll`.
- [ ] Confirm D-5 owner entitlement (licensed Visual Studio user with redistribution rights) and legal review of Qt-signed copies; record evidence separately; do not rely on the repository as entitlement proof.
- [ ] Confirm no `debug_nonredist` files and no Microsoft licence text copied as if it were a grant.

### Native binaries and app content

- [ ] Confirm all 74 bundled binary entries are mapped in `distribution_inventory/bundled_binaries.json` and match notice/licence records.
- [ ] Confirm 397 resources = 332 `ThirdPartyLicenses/` files + 57 wheel license files + 8 application resources (`3` assets, `config/ectd_v4_contexts.json`, `4` DMS profile JSONs).
- [ ] Confirm 516 data entries and 632 modules; confirm no unexpected components beyond `bundled_files.json`.
- [ ] Confirm `assets/logo.png` provenance (F-13) and `config/ectd_v4_contexts.json` origin (F-17); record as open or resolved with evidence.
- [ ] Confirm web demo (`dev/web-demo/`) is custom code and not bundled.
- [ ] Confirm internal `_Tracker.xlsx` is excluded and not treated as authoritative.

### Documentation, legal, and final release items

- [ ] Review D-8 (ICH eCTD v4 label reuse) and D-9 (PDF trademark wording).
- [ ] Confirm F-11/F-15 documentation accuracy items are tracked and existing records in this package are preserved unchanged.
- [ ] Confirm F-14 macOS prototype is not distributed.
- [ ] Confirm F-18/F-19 items are recorded.
- [ ] Confirm every tool finding is labelled: confirmed evidence gap, potential concern, manual declaration needed, or not a violation; do not use "legal violation" without a legal basis.

## E. Final evidence and release gate

- [ ] Archive FOSSA and ScanCode reports, logs, report SHA-256 values, tool versions, dates, operators, and manual declaration notes outside the source tree.
- [x] The signed candidate-003 hash, `URV.exe.sha256`, and `signature-status.txt` were reconciled in the release records on 2026-12-30; queued snapshot copies stay unchanged.
- [x] Clean-machine test (owner decision 2026-12-30; see `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`) and final security/AV/CVE scans completed; the UNKNOWN / not-tested manual items remain open. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- [ ] Obtain and record legal/owner outcomes for D-3, D-4, D-5, D-7, F-09, F-10, and other open items as applicable.
- [ ] Confirm whether the independent reviewer accepts the evidence; this checklist and the automated tools do not provide legal clearance or public-distribution approval.
- [ ] Do not commit or push review outputs unless the owner explicitly requests it.
