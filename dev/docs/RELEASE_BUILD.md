# URV Windows release build

## Outputs and prerequisites

- Application: [`dist/URV.exe`](../dist/URV.exe), a **single-file Windows GUI executable** (`console=False`), with an embedded multi-resolution URV icon.
- Recipient notices: `dist/THIRD-PARTY-NOTICES/` (`README.md`, `THIRD-PARTY-LICENSES.md`, `licenses/`, `manifest.json`), assembled from `ThirdPartyLicenses/` and the runtime lock by `packaging/notice_package.py` next to `URV.exe`. An unsigned Beta 0.4.2 evaluation candidate was built on 2026-12-29 at `C:\URV-builds\candidate-001\dist\URV.exe` with a verified `THIRD-PARTY-NOTICES/` folder (255 components, 321 files, 319 licence files). The candidate is not signed or production-approved; see "Candidate-001 build record" below. The latest unsigned candidate is candidate-003 (2026-12-30), built from commit `126a65f` with a verified notice package; see "Candidate-003 build record" below.
- Build inputs: [`urv.spec`](../urv.spec), [`build_release.bat`](../build_release.bat), and the SHA-256-locked [`requirements-build-win.lock`](../requirements-build-win.lock).
- Windows version metadata: [`packaging/version_info.txt`](../packaging/version_info.txt), currently application/display version **Beta 0.5** (`URV_VERSION = "0.5"`), numeric version **0.5.0**, and Windows file/product version **0.5.0.0**. Updated for Beta 0.5; see [RELEASE_NOTES_BETA_0.5.md](RELEASE_NOTES_BETA_0.5.md). No Beta 0.5 executable has been built yet. The Beta 0.4.2 candidate records below are historical; the signed candidate-001 and candidate-003 executables report FileVersion/ProductVersion `0.4.2`.
- Build machine: Windows x64, CPython **3.15 x64** on `PATH` (tested with 3.15.2), internet access to obtain the pinned wheels or an approved package mirror/cache.
- End users do not need Python, Qt, or a separately installed application DLL folder.

The BAT entry point creates a short-lived isolated virtual environment, verifies all dependency hashes, runs `pip check`, runs `validate_code.py`, and invokes PyInstaller. It does not activate or modify the developer's environment, request elevation, disable Windows protections, or execute the newly built application.

## Candidate-001 build record (2026-12-29, F-08)

- **Build:** Unsigned Beta 0.4.2 evaluation candidate from commit `149e692`, built with the isolated hash-locked pipeline: `python -B dev/packaging/build_release.py --allow-unsigned-candidate --output-root "C:/URV-builds/candidate-001"` (the BAT entry point delegates to the same script).
- **Artifact:** `C:\URV-builds\candidate-001\dist\URV.exe`, 78,268,468 bytes, SHA-256 `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`; FileVersion/ProductVersion `0.4.2`; signature `NotSigned`. Metadata: `C:\URV-builds\candidate-001\build\release`.
- **Validation:** Hash-locked `pip check` passed; `validate_code.py` passed (208 files, 127 modules); PyInstaller 6.22.3 produced the executable; the source executable verifier passed; notice-package verification passed (255 components, 321 files, 319 licence files). Headless packaged `--release-smoke` passed 15/15 from a non-project directory on 2026-12-29 (F-05/F-08; build machine); the candidate SHA-256 was unchanged.
- **Static inspection:** PE AMD64/GUI subsystem with icon/version resources; 592 archive entries; all 384 resources, 76 binaries, 503 data entries, and 632 modules present; prohibited/development content absent; embedded and recipient licence files match source hashes; native modules match the locked wheel inputs. Full evidence is in [CANDIDATE_001_ARTIFACT_INSPECTION.md](CANDIDATE_001_ARTIFACT_INSPECTION.md).
- **Discrepancies to resolve before release:** unsigned `libcrypto-3-x64.dll` and `libssl-3-x64.dll` came from the Freebuff Git `ucrt64` `bin` directory outside the locked inputs; MSVC runtime payload/import work is complete (10 bundled DLLs are the full imported set; F-05/D-5 entitlement and legal review remain); the frozen candidate notice folder has no root `LICENSE`, and its build-time notice manifest/README predate this record (seven unresolved findings plus F-08; F-06 source-side URV `LICENSE` addition completed 2026-12-29, next build refresh required). The `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` `6.140.0.0` versions are resolved: they match Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (`PySide6_Pdf==6.12.0.140`). Candidate-002 (2026-12-30) resolves the unsourced OpenSSL DLL and stale-notice discrepancies for new builds; candidate-001 remains unchanged (see the next section).
- **Open F-08 checks:** clean rebuild completed 2026-12-30 by candidate-002 and candidate-003 (build-input PATH cleanup; no unsourced OpenSSL x64 DLLs); MSVC record and omitted-DLL runtime confirmation completed 2026-12-29 (F-05/D-5 entitlement and legal review remain); notice package refreshed and verified by candidate-002 and candidate-003 (259 components / 335 files / 332 licence files; includes URV `LICENSE`, F-01 Qt `SOURCE-OFFER.md`/`BUILD-AND-RELINK.md`, and F-02/F-03/F-04/F-06 additions); sign/timestamp and recompute the hash/status (completed 2026-12-30; the owner directed that the clean-machine test is finished, and the automated `--release-smoke` was not run and was accepted as not required; the manual clean-machine checklist is partly done and UNKNOWN / not-tested items remain); final security scans completed and the final signed archive retained on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`). The Qt PDF version/notice item is resolved (F-02 technical notices complete; D-4 counsel review open).
- This is an evaluation candidate only. It is not signed and is **NOT CLEARED for public distribution**.

## Candidate-002 build record (2026-12-30, F-08)

- **Build-input fix:** `packaging/build_release.py` removes any `PATH` entry that contains `libcrypto-3-x64.dll` or `libssl-3-x64.dll` before running pip, validation, and PyInstaller; `urv.spec` and `verify_executable` reject those DLLs if collected. Candidate-002 was built from the local `main` tree after `fb06eda` with this fix, while the caller's `PATH` still contained the Freebuff Git `ucrt64\bin` entry; the build script removed it.
- **Build:** Unsigned Beta 0.4.2 evaluation candidate: `python -B dev/packaging/build_release.py --allow-unsigned-candidate --output-root "C:/URV-builds/candidate-002"`.
- **Artifact:** `C:\URV-builds\candidate-002\dist\URV.exe`, 75,870,983 bytes, SHA-256 `2159b2d91f305e4f6b8ac5ab7977e8e1c8d6dee71ae7ead597bcc47720410ac8`; signature `NotSigned`. Metadata: `C:\URV-builds\candidate-002\build\release`.
- **Validation and inventory:** Hash-locked `pip check` passed; `validate_code.py` passed; PyInstaller 6.22.3 produced the executable; the source executable verifier passed; notice-package assembly and verification passed (259 components, 335 files, 332 licence files). The 74 bundled binaries contain no `libcrypto-3-x64.dll` or `libssl-3-x64.dll`; the CPython `libcrypto-3.dll` and `libssl-3.dll` remain. The recipient `THIRD-PARTY-NOTICES/licenses/` mirror matches all 332 source files; `LICENSE`, `README.md`, `licenses/Qt/SOURCE-OFFER.md`, and `licenses/Qt/BUILD-AND-RELINK.md` are present.
- **Follow-up:** Candidate-002 is unsigned and has not been smoke-tested or manually checked on a clean machine. Signing, clean-machine smoke/manual checks, and final security scans remain open under F-08. Candidate-001 is unchanged.

## Candidate-003 build record (2026-12-30, F-08)

- **Build:** Unsigned Beta 0.4.2 evaluation candidate from commit `126a65f`, built with the isolated hash-locked pipeline: `python -B dev/packaging/build_release.py --allow-unsigned-candidate --output-root "C:/URV-builds/candidate-003"`.
- **Artifact:** `C:\URV-builds\candidate-003\dist\URV.exe`, 75,872,894 bytes, SHA-256 `7a3c37a4d0dba6ae1c8da151c70084ee3b45c7295eb6e9264e417a84ac5a4194`; FileVersion/ProductVersion `0.4.2`; signature `NotSigned`. Metadata: `C:\URV-builds\candidate-003\build\release`.
- **Validation and notice package:** Hash-locked `pip check` passed; `validate_code.py` passed; PyInstaller 6.22.3 produced the executable; the source executable verifier passed; notice-package assembly and verification passed (259 components, 335 files, 332 licence files). `THIRD-PARTY-NOTICES/LICENSE` matches repository root `LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`). `licenses/Qt/SOURCE-OFFER.md` and `licenses/Qt/BUILD-AND-RELINK.md` are present and match the source files; the 59 Qt attributions and 2 Qt 6.12.0 CycloneDX SBOMs are included.
- **Static inspection:** PE AMD64/GUI subsystem with icon/version resources; 603 archive entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present (631 in `PYZ.pyz` plus root `struct`); prohibited/development content absent; all 332 source `ThirdPartyLicenses/` files are embedded in the executable and match the recipient mirror and source byte for byte; 57 embedded wheel licence files match the locked packages; native modules match the locked wheel inputs; no binary came from outside the locked inputs; the 74 bundled binaries contain no `libcrypto-3-x64.dll` or `libssl-3-x64.dll`; CPython `libcrypto-3.dll` and `libssl-3.dll` 3.5.9 remain. All 20 inspection checks passed; the generated notice README has no pre-build wording. The executable does not embed URV's root `LICENSE` as its own file; the recipient `THIRD-PARTY-NOTICES/` folder supplies it, and the GPL-3.0 text is also embedded at `ThirdPartyLicenses/Qt/GPL-3.0-only.txt`.
- **Frozen snapshot note:** The candidate-003 executable and recipient notice folder are the frozen build-time snapshot from commit `126a65f`. Later source-side record updates to `ThirdPartyLicenses/README.txt`, `ThirdPartyLicenses/Qt/SOURCE-OFFER.md`, `ThirdPartyLicenses/Qt/third-party/README.md`, and `ThirdPartyLicenses/Qt/third-party/LGPL-OBLIGATIONS.md` are not in that snapshot; its manifest and 332 embedded/recipient files still match each other byte for byte.
- **Manual clean-environment smoke test (2026-12-30, tester-reported):** PASS, 9/9, in Windows Sandbox on a Windows 11 Pro host with the synthetic eCTD application IND 731415; no failures. It covered launch without a development environment, the main interface, application load, regulatory history/eCTD hierarchy, PDF render, Dark skin, PDF text search, chronology navigation, and combined PDF. The report did not record the executable's build identifier, version, or SHA-256, so the tested file is not yet tied to the candidate-003 hash. See `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`.
- **Follow-up:** The build at `C:\URV-builds\candidate-003` is unsigned. A signed candidate-003 executable was produced on 2026-12-30 at the OneDrive path below. The owner directed on 2026-12-30 that the clean-machine test is finished; the automated `--release-smoke` was not run and was accepted as not required. Final artifact/notice comparison (39/39 checks), security scans, and the signed archive were completed on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`). Open under F-08: the UNKNOWN / not-tested manual checklist items. Candidate-001 and candidate-002 are unchanged.

## Candidate-003 signed executable (2026-12-30, F-08)

- **Signed artifact:** `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe`, 75,883,952 bytes, SHA-256 `2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE`; FileVersion/ProductVersion `0.4.2`. Authenticode: `Valid` ("Signature verified."). Signer: `CN=Michael Matthews, O=Michael Matthews, L=Frederick, S=Maryland, C=US`; issuer `CN=SSL.com Code Signing Intermediate CA RSA R1, O=SSL Corp, L=Houston, S=Texas, C=US`; certificate thumbprint `538662B3EC70FF4D8B010C445314339D5C0EDEB2`, valid 2026-12-07 to 2027-12-07. Timestamp signer: `CN=SSL.com Timestamping Unit 2026 E1, O=SSL Corp`.
- **Relation to the unsigned build:** the size is 11,058 bytes larger than the recorded unsigned candidate-003 (75,872,894 bytes), consistent with the added signature. `build\release\URV.exe.sha256` holds the signed hash `2F4A741D…`; the pre-signing hash `7a3c37a4…` is kept in `build\release\URV.exe.pre-signing.sha256`. `build\release\signature-status.txt` reads `Signed` (written 08:42, after the 08:20 build). These metadata files are in `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\build\release`.
- **Recipient notice folder:** `dist\THIRD-PARTY-NOTICES\` has 336 files (335 listed in `manifest.json` plus the manifest). All listed sizes and SHA-256 hashes match the files on disk. Root `LICENSE` is 35,147 bytes, SHA-256 `8ceb4b9e…`. The manifest lists unresolved items F-01 to F-08. `packaging/notice_package.py --verify` against the current source fails on 4 files (`licenses/Qt/SOURCE-OFFER.md`, `licenses/Qt/third-party/LGPL-OBLIGATIONS.md`, `licenses/Qt/third-party/README.md`, `licenses/README.txt`); the differences are later status-wording edits in the current source (see the frozen snapshot note above), not internal inconsistencies of the package.
- **Manual checks (tester-reported, 2026-12-30):** PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery, in addition to the Windows Sandbox smoke test (9/9). UNKNOWN / NOT EVALUATED: error paths, worker timeouts, and cleanup. The tester did not name: eCTD v4 and restart persistence, links and Product Relevance Review/Leafy, the full PDF/XLSX/XML/SPL/XPT viewer set, application-control policy, cancellation, and source-file integrity.
- **Clean-machine test (owner decision, 2026-12-30):** the owner directed that the clean-machine test for candidate-003 is finished. The evidence is the tester-reported Windows Sandbox run on the signed executable (9/9). The automated `--release-smoke` (15 checks, without a system VC++ runtime) was not run; the owner accepted it as not required.
- **Final artifact/notice comparison, security scans, and signed archive (completed 2026-12-30):** the signed executable's PyInstaller archive opens (603 entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present); all 332 embedded `ThirdPartyLicenses/` files match the recipient `licenses/` files and manifest SHA-256; 39/39 checks passed. Windows Defender found no threats; OSV returned 0 vulnerabilities for the 20 locked pins; VirusTotal (74 engines) reported 0 malicious and 0 suspicious (67 undetected, 1 timeout, 6 type unsupported). Signed archive: `...\builds\candidate-003\release\URV-Beta-0.4.2-candidate-003-signed-20261230.zip`, 76,113,817 bytes, SHA-256 `3D50AD78…`. See `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- **Open under F-08:** the UNKNOWN / not-tested manual items above. Signing and these checks do not clear the other release gates. Legal reviews (D-3, D-4, D-5; F-01 to F-05) remain open.

## Pre-build validation

The build runs `validate_code.py` in the locked environment before PyInstaller. It checks Python syntax, undefined names with Pyflakes, and imports of production modules under `QT_QPA_PLATFORM=offscreen`. New failures stop the build. Known unresolved issues in `validation_baseline.json` are reported and do not stop the build in this version.

Pyflakes is pinned only in `requirements.txt` and the build lock files for this check; it is not an application runtime dependency and is not bundled. To run the same check independently before tests:

```bat
cd dev
.venv\Scripts\python.exe -B validate_code.py
```

The Windows runtime lock pins the `mtdxpdf` wheel used for optional DOCX
rendering. The PyInstaller spec explicitly includes `docx_renderer`, `dxpdf`,
its path helper and native module, and collects the renderer's license files. The release
verifier requires the renderer modules and `dxpdf\_native.pyd` in the
executable; a missing renderer therefore fails the build rather than reaching
end users. Users do not install it separately. If the renderer is unavailable
at runtime, URV still starts and DOCX files use the text preview with a warning.

For source development, install the pinned runtime dependencies into the
interpreter selected in VS Code, for example
`python -m pip install -r requirements.txt`. This is a developer setup step,
not an end-user requirement; the release build uses its own locked environment.

From the project directory:

```bat
build_release.bat
```

By default, an unsigned artifact is built but the command exits unsuccessfully with an explicit **release-blocked** message. To intentionally produce an evaluation candidate:

```bat
build_release.bat --allow-unsigned-candidate
```

Existing `dist\URV.exe` or `build\release` metadata is never silently overwritten. Archive the previous output or select a different output root:

```bat
build_release.bat --output-root "C:\URV-builds\candidate-001" --allow-unsigned-candidate
```

That produces `C:\URV-builds\candidate-001\dist\URV.exe`. The existing PowerShell helper delegates to the same BAT/Python pipeline and retains its `-OutputRoot` and `-AllowUnsignedCandidate` options; it is still subject to local script policy.

## Application resources

| Resource | Bundling and use |
| --- | --- |
| `assets\urv.ico` | Required. Original document/check icon, 16/20/24/32/48/64/128/256-pixel images. Embedded in the Windows executable and included as data for the application's window/taskbar icon. |
| `assets\urv.svg` | Editable original vector for the icon. Included with designated application assets. Regenerate the ICO using `python packaging\generate_icon.py` after editing it. |
| `assets\`, `templates\`, `config\` | Only these designated resource directories are scanned. The spec bundles supported image, font, Qt UI/style/translation/resource, document/template and configuration formats while preserving relative directories. Hidden files, test directories/fixtures, and Python/development files are not included. Extend the explicit extension allowlist when adding a new required format. |
| Templates | **None currently required by runtime code.** There is no existing template directory; the spec supports it without bundling development/reference documents. |
| `config\ectd_v4_contexts.json` | Required eCTD v4 context labels, loaded at runtime and checked at startup and by the executable verifier. |
| User configuration | Feature flags, Display selections, notes, preferences and overrides use QSettings/Windows registry. No user settings, repository paths, secrets or annotations are copied into the executable. |
| Dependency license texts | Metadata-declared license files and recognized license/notice files from the pinned runtime distributions are embedded under `licenses\<package>\` with their installed relative paths preserved. The Windows spec collects license files for PySide6 (Essentials/PDF), shiboken6, pypdfium2, pypdf, cryptography, cffi, pycparser, openpyxl, et-xmlfile, defusedxml, olefile and mtdxpdf. The build fails for missing declared or selected files and duplicate license destinations. R8.2 extended the executable verifier to require key PDFium/pypdf/cryptography/cffi/pycparser/defusedxml/mtdxpdf license paths in addition to the existing openpyxl/et-xmlfile/olefile paths and PDFium notice; update those checks when changing locked versions. Wheel contents and embedded notices alone do not establish redistribution compliance; review the actual terms and provide any additional required recipient-accessible notices and materials. |
| `ThirdPartyLicenses\` | Recipient-accessible Beta 0.4 license/notice inventory prepared in R8.2 and extended for findings F-02 to F-05: Qt 6.12.0 third-party attributions (59 components, including Qt PDF 6.140.0 and Mesa 11.2.2/LLVM 3.6.2) and two official Qt 6.12.0 CycloneDX SBOMs, MPL-2.0 and LGPLv3 statements; mtdxpdf SBOM, 130 Rust crate notices (including bundled Google WOFF2 C++ in woofwoof 1.0.2) and Skia third-party notices with verified Windows prebuilt archive/binary evidence; cryptography SBOMs, OpenSSL 4.1.1 license, AUTHORS and ACKNOWLEDGEMENTS, full Apache-2.0 text for the openssl 0.10.82 crate, pyo3-ffi 0.30.1 ACKNOWLEDGEMENTS, and 40 Rust crate notices; and the Microsoft VC++ runtime inventory/terms record with official Microsoft 14.44.35211.0 payload comparison, import scan, and runtime confirmation (F-05 technical work complete; D-5 entitlement/legal review open). The Windows spec collects the folder's authentic files under `ThirdPartyLicenses\`, excluding hidden placeholder files and internal `_Tracker.xlsx`; `packaging/build_release.py` requires key paths (README, Python, OpenSSL, SQLite notice, PyInstaller/hooks-contrib, Qt GNU/commercial notices and third-party entries, mtdxpdf/cryptography SBOMs and third-party entries, Microsoft runtime record, and per-package license files). Source-side tests verify presence and selection. The unsigned candidate-001 executable and notice package were statically inspected on 2026-12-29 (319 embedded `ThirdPartyLicenses/` files match the source and notice mirror); the current source inventory adds the completed F-02 Qt set, F-03 WOFF2/Skia evidence, and F-04 cryptography/OpenSSL notice additions (332 recipient-visible files; notice package 259 components, 335 files, 332 licence files with URV's own LICENSE and Qt source-offer/build-relink documents). Unresolved licensing blockers remain documented in `ThirdPartyLicenses\README.txt`, in the notice package's unresolved-obligations list, and in `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`. |
| `THIRD-PARTY-NOTICES\` | Recipient notice package assembled next to `dist\URV.exe` during the release build by `packaging/notice_package.py` (F-06): `LICENSE` (unchanged copy of repository root `LICENSE`), `README.md`, `THIRD-PARTY-LICENSES.md`, `licenses\` (recipient-visible mirror of `ThirdPartyLicenses\`, excluding `_Tracker.xlsx`, `.gitkeep`, dotfiles and `~$` files), and `manifest.json`. Assembly is deterministic (no timestamps; sorted files and components). The build verifies the package before accepting the candidate. See "Recipient third-party notice package" below. |

Use `Path(__file__).resolve().parent / "assets"` (or the equivalent designated directory) for read-only bundled resources, **not the current working directory**. PyInstaller sets the entry script's `__file__` inside its extraction directory. Never save preferences or notes next to bundled resources.

## Recipient third-party notice package

`packaging/notice_package.py` (standard library only) implements finding F-06. During `build_release.build()`, after the executable is verified and its build metadata (`build/release/components.json`, `bundled-resources.json`) is written, the build creates `dist/THIRD-PARTY-NOTICES/` next to `URV.exe`:

```text
dist\
    URV.exe
    THIRD-PARTY-NOTICES\
        LICENSE                   URV's own GPL-3.0-or-later licence, unchanged copy of repository root LICENSE
        README.md                 recipient overview, source/MPL-2.0 statement, unresolved items
        THIRD-PARTY-LICENSES.md   component index (URV licence, packages, runtime, Qt, mtdxpdf, Skia, cryptography, Microsoft)
        licenses\                 mirror of ThirdPartyLicenses\ (license texts, notices, attribution files, SBOM copies)
        manifest.json             schema urv-third-party-notices/1: components, exclusions, unresolved items, files with size/SHA-256
```

The current manifest contains 259 component records derived from the runtime lock, `Qt/third-party/components.json`, `mtdxpdf/third-party/components.json`, the Skia notice set, and `cryptography/third-party/components.json` (candidate-001's frozen manifest contains 255 components, 321 files, 319 licence files and has no root LICENSE); every file in the folder except `manifest.json` is listed with its byte size and SHA-256 hash. Unresolved or partially resolved obligations (F-01 to F-08 after the F-08 update; the frozen candidate-001 manifest still lists F-01 to F-07 because it predates that update) are recorded in the manifest and in `README.md` and are not presented as satisfied. URV's own licence is GPL-3.0-or-later: `THIRD-PARTY-NOTICES/LICENSE` is an unchanged copy of the repository root `LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`), labelled in `README.md`, `THIRD-PARTY-LICENSES.md`, and `manifest.json`; the current source package verifies with 259 components, 335 files, and 332 licence files; candidate-003 verified the same package and its 332 embedded copies on 2026-12-30. `licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md` gives the Public Suffix List source location and marks counsel review as pending (D-4); `licenses/Qt/third-party/LGPL-OBLIGATIONS.md` records Qt LGPLv3 compliance status: the technical package is complete, including `licenses/Qt/SOURCE-OFFER.md` (written source offer) and `licenses/Qt/BUILD-AND-RELINK.md` (rebuild/relink instructions), with F-01 partially resolved only for D-3/D-4 counsel review; candidate-003 completed next-candidate build/artifact verification on 2026-12-30. On 2026-12-31 the owner added a commercial licence option (root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). The public licence stays GPL-3.0-or-later; candidate-003 and its frozen notice package and archive are unchanged and still carry the earlier GPL-only wording, so a new build is needed to carry the new wording.

`assemble_notice_package` and `verify_notice_package` are reproducible without a build environment. After a build (or in a source checkout to test the package), run:

```bat
python -B packaging\notice_package.py --verify dist\THIRD-PARTY-NOTICES
python -B packaging\notice_package.py --assemble C:\temp\notice-test\THIRD-PARTY-NOTICES
python -B packaging\build_release.py --verify-notice-package dist\THIRD-PARTY-NOTICES
```

Verification checks that the notice directory and required files exist, the manifest parses and uses schema `urv-third-party-notices/1`, every listed file exists with the recorded size and SHA-256, no extra or internal files are present, component ids/entries are unique, every component notice exists and is non-empty, the runtime packages and versions match `requirements-win.lock` (and `build/release/components.json` when supplied by the build), no development-only package or excluded component (PyMuPDF, MuPDF, ReadStat, PyQt5/6, PySide2, NumPy, Narwhals) appears, mandatory notices are present and non-empty, URV's root `LICENSE` is present, labelled, contains GPLv3 text, and matches repository root `LICENSE` byte-for-byte, and the `licenses\` mirror matches `ThirdPartyLicenses\`. It does not inspect `URV.exe` itself and is not legal approval. For candidate-001 the build-time call path ran end to end and the notice package verified (255 components, 321 files, 319 licence files); static inspection of the executable and package was completed on 2026-12-29 and is recorded in `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`. The frozen candidate-001 manifest and README predate the F-08 update and the F-06 URV `LICENSE` addition (seven unresolved findings, no F-08, pre-build wording, and no root `LICENSE`); candidate-002 and candidate-003 regenerated and verified the refreshed package on 2026-12-30. F-06 technical work and candidate verification are complete; open F-08 checks remain.

Qt/PySide6/shiboken6 LGPLv3 (F-01): the technical package is complete. The About and Third-Party Software dialogs state the LGPL-3.0 use, Qt copyright, and notice location; `licenses/Qt/SOURCE-OFFER.md` gives the URV-controlled written source offer and upstream source locations; `licenses/Qt/BUILD-AND-RELINK.md` gives the rebuild/relink procedure for a modified Qt/PySide6/shiboken6 build. A modified-Qt rebuild was not executed. Candidate-003 completed next-candidate build/artifact verification on 2026-12-30. F-01 remains PARTIALLY RESOLVED only for D-3/D-4 counsel review. This document is not legal approval.

All required current application assets are bundled; no files from `Mock submissions`, `Mock_Correspondence`, `Archive`, `Reference materials` (all kept outside the repository in OneDrive), tests, session logs, or repository documents are recursively copied. No root-wide `collect_all` is used.

## Startup progress

The splash uses real startup milestones, not timed progress. The percentages
indicate stages rather than an estimate of elapsed or remaining time:

| Progress | Activity starting |
| --- | --- |
| 0% | Splash shown after Qt and application modules have loaded |
| 10% | Validate the icon and eCTD v4 configuration |
| 20% | Load and validate settings |
| 25% | Show the existing startup confirmation |
| 30% | Initialize window settings and services |
| 40% | Scan the configured application library |
| 55% | Build navigation, search and document viewers |
| 70% | Prepare menus and workspace controls |
| 85% | Restore workspace products and selection |
| 95% | Show the main window |
| 100% | Main window shown; close the splash |

Recovery can return progress to 20% while settings are repaired. Window layout
restoration is scheduled after the main window is shown, as before. Library
scanning and workspace restoration use worker-based loading dialogs; workspace
navigation is constructed in UI-thread batches. Some linked-content inspection
and navigation finalization remain synchronous and can still delay the UI.
The splash cannot cover PyInstaller extraction or imports that occur before the
Qt application exists.

## Required Qt/PySide runtime

PyInstaller's pinned official PySide6 hooks collect transitive DLLs, plugins, and runtime path setup for the imported Qt modules. Preserve their internal layout; do not flatten DLLs or guess a replacement `qt.conf`.

| Component | Purpose / release treatment |
| --- | --- |
| `QtCore.pyd`, `QtGui.pyd`, `QtWidgets.pyd`, `QtPdf.pyd`, `QtPdfWidgets.pyd` | Required Python bindings for the shell, documents, PDF rendering, search and bookmarks. |
| `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`, `Qt6Pdf.dll`, `Qt6PdfWidgets.dll` | Required native Qt libraries. |
| `Qt6Network.dll` | **Keep:** Qt PDF imports it. Its presence does not indicate application telemetry. |
| `pyside6.abi3.dll`, Shiboken bindings/native library | Required by the PySide wrappers. |
| `plugins\platforms\qwindows.dll` | **Required** Windows platform/input/windowing plugin. |
| `plugins\imageformats\qico.dll` | Required for the bundled ICO when used through Qt at runtime. |
| `Qt6Svg.dll`, `plugins\iconengines\qsvgicon.dll`, `plugins\imageformats\qsvg.dll` | SVG/icon support collected by Qt hooks; preserve with shipped SVG assets. |
| `plugins\styles\qmodernwindowsstyle.dll` | Native Windows style support collected by the Widgets hook. |
| `plugins\imageformats\qjpeg.dll`, `qgif.dll`, `qtiff.dll`, `qwebp.dll`, `qpdf.dll`, `qicns.dll`, `qtga.dll`, `qwbmp.dll` | Hook-selected image decoders. Kept for Qt compatibility; not a claim that URV has a separate preview page for each format. |
| `plugins\tls\qschannelbackend.dll`, `qcertonlybackend.dll`, `qopensslbackend.dll`; `plugins\networkinformation\qnetworklistmanager.dll` | Hook-selected QtNetwork backends/dependencies. Do not remove required transitive DLLs blindly. |
| `plugins\platforms\qminimal.dll`, `qoffscreen.dll`, `qdirect2d.dll`; `plugins\generic\qtuiotouchplugin.dll` | Additional platform/input compatibility collected by the official hooks. `qwindows.dll` is the production Windows requirement; optional plugins are retained rather than manually stripping native dependencies without packaged testing. |
| Qt `translations\*.qm` | Hook-selected Qt UI translations; distinct from any future URV translations. |
| `opengl32sw.dll`, MSVC runtime DLLs | Graphics fallback and native-runtime dependencies selected by binary analysis. |

This is a **PySide6-only** build, not a PyQt build. PyQt5/PyQt6/PySide2, QtTest, QML, Quick, WebEngine, VirtualKeyboard and their helper processes are excluded. The optional virtual-keyboard plugin and its QML/Quick DLL dependencies are also removed when Qt hooks discover them in a shared environment. Essentials + PDF replaces the large PySide6 umbrella/Addons dependency in the locked build.

The development configuration uses pinned `pypdfium2==5.16.0` for PDF search and selected AcroForm text-field reads. The wrapper is Apache-2.0/BSD-3-Clause; PDFium is BSD-3-Clause and the wheel declares additional bundled-component notices, including CC-BY-4.0. The runtime includes `pypdfium2_raw\pdfium.dll` on Windows or `pypdfium2_raw\libpdfium.dylib` on macOS. Both specs collect the wheel's declared license files under `licenses\pypdfium2\`; the Windows release verifier requires the PDFium binary and a license-notice payload. This dependency inventory is not legal advice; review the collected notices and redistribution terms for each release.

Other necessary native components include CPython's runtime/stdlib extensions and PDFium. ReadStat, NumPy and Narwhals are excluded from new builds. Application tests, dependency test suites, pytest, unittest, IPython, pip, setuptools and PyInstaller are not shipped.

The PyMuPDF/D8 removal and replacement PDF stack were validated by source-side recovery R0-R5 and R7; packaged-runtime validation remains outstanding. R8.1 updated the source version to Beta 0.4 / 0.4.0 / 0.4.0.0 and prepared `docs/RELEASE_NOTES_BETA_0.4.md`; R8.2 prepared the build-environment/licensing inventory and source-side packaging checks. No Beta 0.4 executable was built in R8.1/R8.2, signed, or released; see `docs/RECOVERY_R8_1_R8_2_REPORT.md`. An unsigned Beta 0.4.2 candidate was later built on 2026-12-29; see "Candidate-001 build record".

The exact machine-readable resource/native/module list is generated at **`build\release\bundled-resources.json`**. `components.json` records installed runtime **and build** package versions; it is a build-environment inventory, not a list claiming every build package is shipped and not a standardized SBOM.

For the historical Alpha 0.2 pre-build configuration review, see
[Packaging Inventory](ALPHA_0_2_PACKAGING_INVENTORY.md). That review is not a
substitute for the inventory generated from the actual executable build and
does not describe the current version or package set.

## No-console worker compatibility

The spec uses the **windowed bootloader**, not a console hidden after launch. Windows reports PE subsystem 2.
Unhandled Python startup errors use PyInstaller's windowed error dialog rather
than being silently suppressed. Failures before Python or Qt initializes may
still require Windows event logs or administrator support.

Search uses JSON over QProcess pipes. Windowed Python normally sets `sys.stdin`, `sys.stdout` and `sys.stderr` to `None`, which would break search if only `console=False` were changed. The custom runtime hook runs before application imports:

- In worker modes, it duplicates only valid inherited Windows pipe handles and restores UTF-8 Python streams.
- Missing worker pipes cause a failed exit, not discarded results.
- In the main GUI, absent output streams go to the OS null device, not a console or a file inside source data.
- Health and summary retain their private application-data request/result files and existing resource limits.

Source and `pythonw.exe` tests cover the worker entry points, including search,
summary, PDF comparison, product relevance, published output and the disabled
combined PDF worker. The release smoke command below also checks PDF content
search through the PDFium search worker, the expected unavailable response of
the combined PDF worker, and product relevance IPC in the executable being
tested. It does not replace native Windows acceptance.

## Size, extraction and integrity

- One-file compression, a minimal dependency environment, module exclusions and a resource allowlist keep the artifact smaller. **UPX is disabled** to avoid native-library compatibility and antivirus problems.
- Do not remove required QtNetwork, graphics fallback or Shiboken binaries merely because their names appear unrelated to the UI. NumPy is not required by the current build.
- A one-file executable **extracts its bundled runtime to a temporary `_MEI*` directory** while running. This is not a diskless application. Do not set a shared fixed `runtime_tmpdir`; do not run elevated. OS policy must allow its signed executable and extracted native code.
- The bootloader normally cleans extracted files at exit, but crashes can leave residue. The extraction location must not be a source repository. Use OS read-only source permissions and an approved per-user temporary-directory policy.
- Notes/settings remain in QSettings; derived worker JSON remains under `%LOCALAPPDATA%\URV\Temporary`. Neither is stored in the extraction folder.

The build statically verifies the PE GUI subsystem, icon resources, eCTD v4
configuration, core Qt/PDF binaries, Windows platform plugin, and
the required viewer, search, report, linking, relevance and smoke-test modules.
It also checks for unwanted Qt/development payloads. Static presence is not a
runtime test. The build emits:

```text
build\release\
    bundled-resources.json
    components.json
    URV.exe.sha256
    signature-status.txt
```

The checksum describes the candidate at build time. **Signing changes the bytes: regenerate the checksum after signing.** No new application build should overwrite an already signed artifact.

## Recommended release folder structure

Developer/build tree:

```text
URV-project\
    desktop_app.py
    worker_stdio.py
    urv.spec
    build_release.bat
    build_release.ps1
    requirements.txt
    requirements-win.lock
    requirements-build-win.lock
    assets\
        urv.svg
        urv.ico
    templates\                 optional, only actual runtime templates
    config\
        ectd_v4_contexts.json  required eCTD v4 labels
    packaging\
        build_release.py
        generate_icon.py
        notice_package.py
        rthook_worker_stdio.py
    docs\
        RELEASE_BUILD.md
    build\
        pyinstaller\           intermediate analysis/build files, do not distribute
        release\               inventories, signature status and candidate hash
    dist\
        URV.exe
```

Recommended distribution archive after approval (extra documents are informational, not runtime dependencies):

```text
URV-<approved-version>-win-x64\
    URV.exe                    signed and timestamped; only application executable
    README.txt                 installation/support, supported OS, known limitations
    THIRD-PARTY-NOTICES\        assembled/verified by packaging/notice_package.py
        README.md
        THIRD-PARTY-LICENSES.md
        licenses\               license texts, attribution files, SBOM copies
        manifest.json           component/file inventory with SHA-256 hashes
    release-manifest\
        bundled-resources.json
        components.json
        URV.exe.sha256          recomputed after signing
        signature-status.txt   regenerated after signing
```

Do not distribute the virtual environment, build tools, intermediates, tests, sample submissions, user registry data or temporary review records.

## Release gates and current validation

The configuration is production-oriented; **an unsigned build is not production approval**.

On 2026-12-29, unsigned Beta 0.4.2 candidate-001 was built by the isolated hash-locked pipeline from commit `149e692`. It passed `pip check`, `validate_code.py`, executable verification, notice-package verification, and static licence/native comparisons; it was not signed or executed. The discrepancies and open F-08 checks are recorded in `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; the candidate does not clear any release gate.

On 2026-12-30, the signed Beta 0.4.2 candidate-003 executable was produced: `C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe`, 75,883,952 bytes, SHA-256 `2F4A741D…`, Authenticode `Valid` (SSL.com code-signing certificate for Michael Matthews, timestamped). The tester confirmed it as the file used for the Windows Sandbox smoke test (9/9 passed) and for manual checks: startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery passed; error paths, worker timeouts, and cleanup are unknown. On 2026-12-30 the owner directed that the clean-machine test is finished; the automated `--release-smoke` was not run and was accepted as not required. Final artifact/notice comparison (39/39 checks), security scans, and the signed archive were completed on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`). This does not clear the remaining release gates: the UNKNOWN / not-tested manual items, the release notes, and the legal reviews are still open. See `docs/RELEASE_BUILD.md` and `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`.

On 2026-11-26, a temporary current-source build from the installed environment
passed static verification and all 14 synthetic frozen smoke checks using Qt
offscreen on the development machine. It was removed, was not built by the
isolated hash-locked release pipeline, and was not a signed release candidate.
Native UI, clean-machine and managed-policy acceptance remain outstanding.
That historical review also noted selection-dependent PDF-comparison failures
after search and a security-boundary test importing a missing symbol; those
test-suite issues were addressed in R7 (see below).

Recovery R7 (2026-12-26) corrected stale test expectations/setup in six
existing test files, added the missing `run_smoke` implementation (15 checks,
passing from source with explicit expected-unavailable detail for deferred
Combined PDF), added the stdlib-only `static_checks.py`, and added missing
`published_output_check`/`pypdf` module requirements and runtime license
collection entries to the packaging specs. The bounded per-file source suite
ran **59 files, 747 collected tests: 741 passed, 0 failed, 0 errors, 6 skipped,
0 timed out**; 3 release-build tests skipped because `PyInstaller`/`pefile` are
not installed in the development venv. No executable was built in R7, so
packaged-runtime smoke validation remains outstanding. See
[URV_TEST_INVENTORY.md](URV_TEST_INVENTORY.md) and
[RECOVERY_R7_READINESS_REPORT.md](RECOVERY_R7_READINESS_REPORT.md).

1. Review runtime licensing/redistribution terms for the exact wheels supplied.
2. Scan exact Python/native component versions and the final artifact with approved security tools.
3. Sign and timestamp `URV.exe` using an authorized trusted code-signing certificate.
4. Verify Authenticode using `Get-AuthenticodeSignature -LiteralPath ".\dist\URV.exe"`; require `Valid`. Record the post-signing SHA-256 using `Get-FileHash`.
5. Run the automated smoke checks and complete the manual checklist below on an approved clean Windows machine without Python, from a non-project working directory.
6. Publish only the approved signed archive and its final inventory/checksum.

Historical Alpha candidates do not necessarily contain current features and must
not be substituted for a new build. An earlier unsigned candidate was blocked
by Smart App Control while loading a ReadStat component. Current source uses a
pure-Python, bounded XPORT viewer and excludes ReadStat; this does not establish
trust or acceptance of any newly built executable or its native dependencies.

## Automated release smoke test

The executable has an isolated `--release-smoke` mode. It creates synthetic
documents, temporary QSettings and a link project in a private temporary
directory, then writes a JSON report to the supplied **new absolute path**.
Ensure the OS temporary directory is writable and outside source repositories.
Choose an existing, writable output directory outside all source repositories.
The output file must not already exist. The process exits 0 only when every
check passes; an exit failure without a report can indicate that the executable
could not start or that the report directory is unavailable.

For example, from PowerShell on the approved test machine:

```powershell
$exe = 'C:\URV-candidate\URV.exe'
$report = 'C:\URV-smoke\result.json'
$process = Start-Process -FilePath $exe -ArgumentList @('--release-smoke', ('"' + $report + '"')) -WorkingDirectory 'C:\URV-smoke' -Wait -PassThru
if (Test-Path -LiteralPath $report) { Get-Content -LiteralPath $report }
if ($process.ExitCode -ne 0) { throw "URV smoke test failed: $($process.ExitCode)" }
```

The 15 checks cover application window construction, PDF, DOCX-to-PDF, Excel,
XML, SPL and XPT viewers, search worker, XLSX report export, combined PDF worker
(verifying its expected unavailable/deferred response, not generation), SQLite
record links, model refresh, product relevance worker, Leafy and eCTD v4
records. The runner uses synthetic examples; it does not exercise every UI
gesture, the normal startup notice, real submission formats, or all edge cases.
Inspect every check in the report, not only the exit code.

For a source-side regression run:

```bat
python -m unittest test_release_build
```

## Release validation checklist

- [x] Candidate-001 (2026-12-29): build unsigned Beta 0.4.2 from commit `149e692`
  in the isolated locked environment, retain the inventory, verify the artifact,
  and statically inspect the executable and notice package; see "Candidate-001
  build record" above. This is an evaluation candidate only.
- [x] Candidate-002 (2026-12-30): clean rebuild with the build-input fix (no
  unsourced OpenSSL x64 DLLs) and refreshed notice package (259 components, 335
  files, 332 licence files); see "Candidate-002 build record" above. This is an
  evaluation candidate only and was not smoke-tested.
- [x] Candidate-003 (2026-12-30): build from commit `126a65f`; notice package
  verification (259 components, 335 files, 332 licence files) and independent
  20-check artifact inspection passed, including matching embedded notices and
  the URV `LICENSE` and F-01 Qt documents; see "Candidate-003 build record"
  above. This is an evaluation candidate only. The tester confirmed the tested
  file was the signed candidate-003 executable (SHA-256 `2F4A741D…`,
  Authenticode `Valid`): a manual clean-environment smoke test passed 9/9 in
  Windows Sandbox on 2026-12-30, and manual checks passed for startup notice,
  DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery. Error
  paths, worker timeouts, and cleanup are unknown. The automated clean-machine
  `--release-smoke` was not run; the owner directed on 2026-12-30 that
  the clean-machine test is finished and accepted this check as not required.
- [x] Sign and timestamp the Beta 0.4.2 executable: the signed candidate-003
  executable was produced and verified on 2026-12-30 (SHA-256 `2F4A741D…`,
  Authenticode `Valid`, SSL.com timestamp; see "Candidate-003 signed
  executable" above). `URV.exe.sha256` now holds the signed hash and the
  pre-signing hash is kept in `URV.exe.pre-signing.sha256`. Done: the final signature and post-signing hash are recorded in
  `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md` and kept in the signed archive.
- [x] Clean-machine test (owner decision, 2026-12-30): finished on the
  signed candidate-003 executable. The automated clean-machine
  `--release-smoke` was not run and the owner accepted it as not required.
- [x] Final artifact/notice comparison (39/39 checks), final security scans
  (Windows Defender found no threats; OSV: 0 hits for 20 locked pins), and the
  signed archive (`URV-Beta-0.4.2-candidate-003-signed-20261230.zip`, SHA-256
  `3D50AD78…`) completed 2026-12-30 (rebuilt after the VirusTotal scan); see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
- [ ] Address the remaining open F-08 checks (the UNKNOWN / not-tested
  manual items).
- [x] Candidate-001: verify `dist\THIRD-PARTY-NOTICES` (`python -B
  packaging\notice_package.py --verify dist\THIRD-PARTY-NOTICES`) and compare
  the executable's `bundled-resources.json` and Qt/native file list with the
  notice manifest and `ThirdPartyLicenses\README.txt`. Result: 255 components,
  321 files, 319 licence files; discrepancies are recorded in
  `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`.
- [ ] Repeat the notice verification and artifact comparison for the final signed
  executable. Candidate-003 (2026-12-30) already passed the refreshed notice
  verification and artifact comparison (259 components, 335 files, 332 licence
  files; URV `LICENSE` and F-01 Qt documents included).
- [ ] Run the executable smoke test above from a non-project directory on a
  clean Windows machine with neither Python nor mtdxpdf installed, and retain
  its report. Confirm `docx_viewing` passes; this requires the rendered PDF
  viewer and expected text, not the fallback.
- [x] Launch normally; check the startup notice, icon, window layout and exit.
  (2026-12-30, tester-reported: startup notice PASS; main interface, panels and
  Dark skin shown in Windows Sandbox.)
- [ ] Open representative PDF, XLSX, XML, SPL and supported XPT records; check
  navigation and viewer errors. Test eSTAR PDF attachments and document the
  XFA/non-PDF attachment limitations.
- [x] Open a representative DOCX in the installed or extracted release; confirm
  it appears in the PDF viewer without a rendering-failure warning.
  (2026-12-30, tester-reported: DOCX PASS.)
- [ ] Load eCTD v3 and v4 submissions and mixed product sources; refresh after a
  source change. Restart and confirm products, metadata and hidden records
  persist. (2026-12-30, tester-reported: eCTD v3 PASS; v4 and restart
  persistence not recorded.)
- [ ] Search all scopes; compare PDFs; create and inspect CSV, XLSX and PDF
  reports outside source roots. Confirm Create Combined PDF generates a
  bookmarked package with cover and contents from PDF and preview records.
  (2026-12-30, tester-reported: reports and exports PASS; combined PDF and PDF
  search PASS in Windows Sandbox; other items here not recorded.)
- [ ] Create and follow a record link after restart; exercise Product Relevance
  Review and Leafy.
- [x] Exercise malformed settings in a disposable Windows user profile: verify
  Exit preserves settings, Continue with Defaults uses a temporary workspace,
  and Reset Settings only acts after explicit selection.
  (2026-12-30, tester-reported: settings recovery PASS.)
- [ ] Test unavailable source folders, unwritable output and temporary
  locations, application-control policy, long local paths and expected network
  path restrictions. Confirm errors are actionable.
- [ ] Check cancellation, worker timeout behavior, source-file integrity and
  cleanup after normal and interrupted runs. Complete license and approved
  component/security scans for the exact signed artifact.
