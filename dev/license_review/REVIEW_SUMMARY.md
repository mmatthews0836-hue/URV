# URV Licensing Review Summary

## 1. Files created

The dedicated review package is in `dev/license_review/`:

- `REVIEW_PACKAGE_README.md`
- `COMPONENT_INVENTORY.md`
- `FOSSA_REVIEW_GUIDE.md`
- `SCANCODE_REVIEW_GUIDE.md`
- `SCANCODE_RECONCILIATION.md`
- `COVERAGE_GAPS.md`
- `LICENSE_REVIEW_CHECKLIST.md`
- `REVIEW_SUMMARY.md`
- `PACKAGE_MANIFEST.json` (integrity manifest for this package)
- `source_inventory/` (source manifest, SHA-256 list, exact build-configuration copies)
- `dependency_inventory/` (direct requirements, installed package metadata, lock pins, dependency graph, build environment, `pip check`)
- `distribution_inventory/` (259 notice components, 74 mapped binaries, full bundled resource/data/module lists, artifact observations)
- `existing_compliance_materials/` (25 exact copies plus index: reports, decisions, remediation plan, Qt/MSVC records, SBOMs, component catalogues, root LICENSE, README)
- `snapshots/release_artifacts/candidate-003/` (frozen build metadata and top-level notice files)
- `fossa/.fossa.yml`, `fossa/Prepare-Fossa.ps1`, `fossa/requirements-win.txt`
- `scancode/Invoke-ScanCode.ps1`
- `tools/build_snapshot.py`, `tools/render_component_inventory.py`, `tools/validate_package.py`

No pre-existing URV file was overwritten or modified. No production code, dependency, packaging configuration, license decision, or existing compliance document was changed. No commit or push was made.

## 2. Components inventoried

- **Source:** 634 Git-tracked files, 9,823,385 bytes, branch `main`, commit `126a65f`; dirty working tree with 11 pre-existing modified tracked files captured unchanged.
- **Installed environment:** 15 distributions in `dev/.venv` (CPython 3.15.2, `pip check` passed): 13 runtime packages, `pyflakes` (validation only), and `pip`.
- **Runtime Python packages:** PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0, pypdfium2 5.16.0, pypdf 7.3.1, cryptography 51.0.1, cffi 2.1.1, pycparser 3.12, openpyxl 3.1.5, et_xmlfile 2.0.0, defusedxml 0.7.1, olefile 0.47, mtdxpdf 0.4.0.
- **Candidate build environment:** 22 recorded packages (including build tools; not all are distributed).
- **Recipient notice inventory:** 259 component records (13 Python packages, 8 runtime/infrastructure, 59 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust); 335 listed files, 332 licence files; manifest and files verified.
- **Candidate-003 bundled content:** 397 resources (332 embedded `ThirdPartyLicenses/`, 57 wheel license files, 8 application resources), 74 native binaries/DLLs, 516 data entries, 632 Python modules.
- **Existing SBOMs copied:** 5 files (two Qt 6.12.0 CycloneDX SBOMs, mtdxpdf CycloneDX SBOM, cryptography OpenSSL SBOM, cryptography Rust CycloneDX SBOM).

Full rows are in `COMPONENT_INVENTORY.md`.

## 3. Review coverage achieved

- Complete source manifest with per-file SHA-256, commit, branch, and dirty-tree record.
- Exact copies of build configuration, lockfiles, packaging scripts, and existing compliance materials.
- Installed package metadata and dependency graph from `Requires-Dist`; complete lockfile pins; `pip check`.
- Candidate-003 distribution inventory and notice manifest integrity check; current executable hash and Authenticode signature verification (without executing it).
- FOSSA CLI 3.24.1 was installed in a temporary folder and run in local-only output mode on 2026-12-30: one selected target, 14 pinned packages matching `requirements-win.lock`; no upload or cloud report because `FOSSA_API_KEY` is not set. The tested config uses `fossa/requirements-win.txt` because CLI 3.24.1 does not detect the `.lock` filename.
- Separate FOSSA guide/script and ScanCode runner/guide with explicit targets, exclusions, and limitations.
- ScanCode Toolkit 33.0.0 scans completed on 2026-12-30 for Source, Notices, and Artifact: four JSON reports and `scancode-command-log.txt` archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30` (outside Git), zero scan errors; counts and SHA-256 values are in `SCANCODE_REVIEW_GUIDE.md`.
- ScanCode reconciliation completed in `SCANCODE_RECONCILIATION.md`: all 335 manifest files and SHA-256 values match the candidate report; 259/259 components have notice files; 257/259 components have at least one licence detection (the exceptions are ICC sRGB and MSVC); all 8 no-detection manifest files were reviewed; source, repository-notice, and artifact results were compared. No new component or missing manifest notice file was confirmed.
- Coverage-gap analysis and a result-evaluation checklist.

**Validation performed:** `tools/validate_package.py` passed: package manifest (132 files excluding the manifest itself), 25 JSON files parsed, 634 source files verified against the source manifest, 20 build-configuration copies and 25 compliance copies verified, candidate-003 executable hash rechecked, 8 snapshot copies verified, 0 credential-pattern hits, 0 new local-user-path hits outside preserved public records, and PowerShell syntax OK for both review scripts. Two warnings are recorded for historical local paths inside the copied public compliance records; the copies were kept unchanged.

**Not achieved:** FOSSA server-side analysis did not run because `FOSSA_API_KEY` is not set and no upload was authorized. The local-only FOSSA run produced a dependency graph, not a licence report. ScanCode findings are reconciled at the technical level in `SCANCODE_RECONCILIATION.md`, but this is not a legal review. The package is prepared for analysis, and the ScanCode evidence is available in the archived evidence folder outside Git.

## 4. Candidate and evidence observations

- Candidate-003 is now **Authenticode-signed and timestamped**: `URV.exe` is 75,883,952 bytes, SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`; `Valid` signature by `CN=Michael Matthews` (issuer SSL.com Code Signing Intermediate CA RSA R1); timestamp signer SSL.com Timestamping Unit 2026 E1.
- `build/release/URV.exe.sha256` now records the signed hash `2f4a741d...`; the pre-signing hash `7a3c37a4...` is kept in `URV.exe.pre-signing.sha256`. The release records were updated to the signed file at the OneDrive path on 2026-12-30. (At snapshot time the hash file still held the unsigned hash.)
- The moved candidate folder is `%USERPROFILE%/OneDrive/URV development/builds/candidate-003`; the package refers to it portably and scripts accept `-CandidateRoot` or `URV_CANDIDATE_ROOT`.
- The recipient notice package verifies: 259 components, 335 listed files, 332 licence files, 336 actual files including `manifest.json`, no hash mismatches, `LICENSE` matches root `LICENSE`.
- A post-signing inspection of the signed executable was run on 2026-12-30: 39/39 checks passed, including the 332 embedded `ThirdPartyLicenses/` files matching the recipient `licenses/` files and manifest hashes. See `dev/docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.

## 5. Known coverage gaps

See `COVERAGE_GAPS.md` for details and evidence. Main gaps:

1. FOSSA has no server-side scan or report. FOSSA CLI 3.24.1 is installed in the temporary tool folder and local-only analysis ran on 2026-12-30, but `FOSSA_API_KEY` is not set and no upload occurred. ScanCode Toolkit 33.0.0 completed local Source, Notices, and Artifact scans on 2026-12-30 with zero scan errors, and `SCANCODE_RECONCILIATION.md` records the technical reconciliation. ScanCode's default VCS ignore skipped `.gitignore` and `dev/.gitattributes`, and the tool cannot prove binary composition.
2. FOSSA/ScanCode source analysis cannot see inside Qt DLLs, `pdfium.dll`, Skia/mtdxpdf Rust code, cryptography's OpenSSL 4.1.1/Rust code, CPython's embedded libraries, or Microsoft runtime DLLs. Manual declarations are required.
3. The 130-crate mtdxpdf SBOM and 40-crate cryptography SBOM are conservative supersets; actual linked crate subsets are not fully proven.
4. The 4 `ThirdPartyLicenses/` files edited after candidate-003 was built are in the live source tree but not in the frozen candidate snapshot; existing records note this drift.
5. OpenSSL 3.5.9 exact build/NOTICE (F-09) and CPython incorporated-library versions (F-10) remain unverified for the final artifact.
6. Asset/config provenance gaps remain: `assets/logo.png` (F-13), `config/ectd_v4_contexts.json` (F-17), and pypdfium2 copyright placeholder (F-12).
7. Some existing records are stale/duplicated (F-11/F-15) and were preserved unchanged as required.
8. F-08: the post-signing inspection, the owner's clean-machine decision, the final security scans (Windows Defender, OSV, VirusTotal), and the signed archive are complete. The UNKNOWN / not-tested manual items remain open. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.

## 6. Outstanding license concerns (not legal conclusions)

- **F-01 / D-3 (Qt/PySide6/shiboken6):** technical LGPLv3 package (dialog notices, `SOURCE-OFFER.md`, `BUILD-AND-RELINK.md`, notices) complete and verified in candidate-003; counsel review of GPL/LGPL compatibility, licence option, and one-file combined-work/relinking/installation wording remains open. A modified-Qt rebuild proof was not run.
- **F-02 / D-4:** 59 Qt attributions and 2 Qt SBOMs included; counsel review of the MPL-2.0 Public Suffix List source statement remains open.
- **F-03:** mtdxpdf/Skia/WOFF2 technical notices and Windows Skia evidence complete; legal review open.
- **F-04 / D-7:** cryptography/OpenSSL 4.1.1/Rust notices complete as a conservative set; legal review open.
- **F-05 / D-5:** Microsoft runtime technical payload/import/evidence complete; owner Visual Studio entitlement confirmation and legal review of the two Qt-signed DLL copies open.
- **F-06:** recipient notice package complete and verified for candidate-003; final signed-artifact reconciliation completed 2026-12-30 under F-08.
- **F-07:** URV is GPL-3.0-or-later with public source. On 2026-12-31 the owner added a commercial dual-licence option (root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`), so copies of the executable may also be sold under a separate commercial licence. Existing GPL copies are unchanged. Remains partially resolved for D-3 counsel review, which now also covers the commercial/proprietary route.
- **F-08:** the signed hash and signature records, post-signing archive inspection (39/39 checks), clean-machine decision, final security scans, and signed archive are complete; the UNKNOWN / not-tested manual items remain open. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- **F-09, F-10:** OpenSSL 3.5.9 and CPython incorporated-library provenance verification open.
- **F-12 to F-19:** pypdfium2 attribution, logo provenance, macOS prototype guard, tracker accuracy, PDF trademark review, eCTD label origin, and standardized artifact SBOM remain tracked items.
- **F-16:** PyMuPDF/MuPDF is not active in the current stack or candidate-003; historical Alpha builds must not be distributed.

## 7. Readiness for FOSSA

**Local-only analyzed, not uploaded.** FOSSA CLI 3.24.1 is installed in the temporary folder and the config is validated: CLI 3.24.1 did not detect `dev/requirements-win.lock` by filename, so the config now targets `fossa/requirements-win.txt`, a byte-identical copy of the lock. Local `fossa analyze --output --json` exited 0 and selected one project with 14 pinned packages (13 runtime plus `pyflakes`). The run used no network upload and produced no licence report or cloud project. Upload remains blocked by the missing `FOSSA_API_KEY` and requires `-AuthorizeUpload` plus interactive `UPLOAD` confirmation. The script does not create or request credentials.

## 8. Readiness for ScanCode

**Local scans completed and reconciled on 2026-12-30.** ScanCode Toolkit 33.0.0 ran in a temporary isolated environment for Source, Notices, and Artifact. Four JSON reports and `scancode-command-log.txt` are archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30` (outside Git; byte-compared with the run output), with no top-level errors, no warnings, and zero per-file scan errors: Source (632 files), repository notices (343), candidate notices (336), and artifact `dist` (337: `URV.exe` plus 336 notice files). The Artifact report confirms `URV.exe` SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`, matching the signed candidate-003 executable. See `SCANCODE_REVIEW_GUIDE.md` for report hashes and limits, and `SCANCODE_RECONCILIATION.md` for the reconciliation. The reconciliation confirms complete manifest file and hash coverage (335/335), licence detection coverage for 257/259 components, and artifact/notice consistency. It found no new component, no missing manifest notice file, and no confirmed legal violation; two zero-detection components (ICC sRGB and MSVC) remain review questions or open legal items. ScanCode does not unpack the PyInstaller archive, so manual composition evidence is still required.

## 9. Exact actions required from the user

1. Review `COVERAGE_GAPS.md` and `COMPONENT_INVENTORY.md`, and confirm the 11 pre-existing modified files should remain as-is.
2. FOSSA CLI 3.24.1 and ScanCode Toolkit 33.0.0 already ran from temporary folders outside the project. To enable FOSSA server-side analysis, set your existing `FOSSA_API_KEY` in your own environment; do not put it in this package or paste it into a document.
3. Local preparation already ran without upload. To get FOSSA server-side findings, set your existing `FOSSA_API_KEY` in your environment, then run `dev/license_review/fossa/Prepare-Fossa.ps1 -FossaExe <path> -AuthorizeUpload` (or `fossa analyze --config dev/license_review/fossa/.fossa.yml`) and type `UPLOAD`. Capture and retain the FOSSA report URL/export and add the manual declarations listed in the guide.
4. The four ScanCode reports and command log are archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`, outside Git. The findings are reconciled in `SCANCODE_RECONCILIATION.md`; review that record, its evidence, and its review questions. Rerun the profiles after tree or candidate changes, and archive new reports separately.
5. The candidate-003 post-signing hash/signature records, post-signing inspection, clean-machine decision, final security scans, and signed archive were completed on 2026-12-30; see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`. The UNKNOWN / not-tested manual items remain open.
6. Obtain owner/counsel outcomes for D-3, D-4, D-5, D-7, F-09, F-10, and remaining findings. Treat missing evidence as a gap, not an automatic violation.
7. Do not commit or push the review package until you explicitly decide to do so.
