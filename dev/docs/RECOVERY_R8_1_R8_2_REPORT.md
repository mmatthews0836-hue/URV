# URV Recovery Phases R8.1 and R8.2 — Report

Date: 2026-12-26. Scope: Beta 0.4 version/documentation preparation (R8.1) and Windows build-environment, dependency/license inventory, authentic third-party license materials, and source-side packaging verification (R8.2). Repository: `C:\Users\mmatt\OneDrive\Desktop\URV-Dev`, branch `main`, revision `4463ee9c17affe406db111bb0df913a5e18334fe`. All pre-existing uncommitted R0-R7 changes were preserved. No commit, push, reset, clean, executable build, signing, publication, Combined PDF restoration, runtime dependency addition, runtime PyMuPDF reintroduction, or application-functionality change was performed. R8.3 was not started.

Status summary:
- **R8.1 — Beta 0.4 version and documentation: VALIDATED** (version, UI/About metadata, tests, release notes, and current docs evidence recorded below).
- **R8.2 — Build environment and licensing: VALIDATED for the defined source-side assessment/inventory/packaging-check scope.** Unresolved licensing blockers, absence of a built artifact, and two unrelated flaky/test-shutdown regression observations remain documented; no packaged-runtime validation is claimed.
- **R8 overall: IN PROGRESS; not complete.** R8.3 (authorized isolated build, packaged-runtime smoke, artifact metadata/license inspection, signing/security/clean-machine validation) remains outstanding.

## 1. Version changes

- `URV_VERSION` was updated from `"0.3"` to `"0.4"` in both current constants: `dev/desktop_app.py` (line 228) and the duplicate in `dev/combined_pdf.py` (line 26). No centralized version module previously existed; existing conventions were preserved.
- Display version is **Beta 0.4**:
  - startup/main window title expression builds `"URV Beta " + URV_VERSION` → `URV Beta 0.4`;
  - startup welcome text → `Welcome to URV Beta 0.4`;
  - About dialog → `Version Beta 0.4` (plus the existing product/copyright text);
  - splash screen still uses the existing convention `"Version " + URV_VERSION` → `Version 0.4`.
- Numeric/Windows metadata in `dev/packaging/version_info.txt`:
  - `filevers=(0, 4, 0, 0)` and `prodvers=(0, 4, 0, 0)` → **0.4.0.0**;
  - `StringStruct("FileVersion", "0.4.0")` and `StringStruct("ProductVersion", "0.4.0")` → numeric version **0.4.0**;
  - `CompanyName`, `ProductName`, `FileDescription`, `LegalCopyright` were left unchanged.
- Build configuration uses `str(root / "packaging" / "version_info.txt")` in `urv.spec`; `build_release.bat`/`packaging/build_release.py` do not hardcode the current application version. No installer configuration was found in the repository; only the PyInstaller executable/build scripts and specs apply.
- No application identifiers, QSettings keys, user data locations, storage formats, or source records were changed. No data migration was added for the version change. Existing settings/startup behavior remains covered by the passing user-preferences/core tests.
- Historical version records were preserved unchanged: the planning baseline lines in `RECOVERY_PLAN_R1_R8.md` that describe Beta 0.3 at plan creation, R7 report historical metadata statements, Alpha 0.2 release/packaging docs, and the historical product vision/log. Current-status documents were updated to Beta 0.4 as listed below.
- The internal `ThirdPartyLicenses/_Tracker.xlsx` still contains old internal review rows (including a legacy PDF-parser row); it remains an internal working record and is explicitly excluded from proposed packaging. It is not recipient material.

## 2. Files modified

R8 additions/changes (all uncommitted; existing R0-R7 edits to shared files remained in place):
- `dev/desktop_app.py` — `URV_VERSION`, About text, Help > Third-Party Software component/notice text (no functional logic change).
- `dev/combined_pdf.py` — duplicate `URV_VERSION`.
- `dev/packaging/version_info.txt` — fixed version tuple and FileVersion/ProductVersion strings.
- `dev/urv.spec` — collects recipient `ThirdPartyLicenses/` files while excluding hidden/placeholder files and internal `_Tracker.xlsx`; requires non-empty recipient materials and README.
- `dev/packaging/build_release.py` — added `REQUIRED_THIRD_PARTY_LICENSES` (33 key source paths), `REQUIRED_LICENSE_RESOURCES` (13 explicit installed-package license paths for pypdfium2/pypdf/cryptography/cffi/pycparser/defusedxml/mtdxpdf), and their archive requirements in `REQUIRED_RESOURCES`. Existing `REQUIRED_MODULES` (49) and Combined PDF entries were retained.
- `dev/static_checks.py` — extended with version/Windows-metadata consistency, `ThirdPartyLicenses` presence/required-resource checks, spec/version-info/runtime-hook checks, PDFium/dxpdf resource checks, and legacy PyMuPDF reference scan for packaging/dependency files.
- `dev/test_document_viewer_dock.py` — updated expected startup title/welcome/About/third-party dialog strings for Beta 0.4 and accurate component list.
- `dev/test_release_build.py` — updated PyInstaller metadata expectations (4/0 and `0.4.0`); added non-skipped `test_version_constants_and_windows_metadata_are_consistent`, `test_third_party_license_materials_are_present_and_selected`, and `test_spec_with_installed_distributions_selects_all_required_resources`.
- `dev/ThirdPartyLicenses/README.txt` — replaced placeholder with recipient-facing Beta 0.4 inventory, evidence hashes/URLs, component notes, and unresolved blockers.
- New authentic/license/provenance materials under `dev/ThirdPartyLicenses/`: **65 files** (66 recipient files including `README.txt`) across `Python`, `OpenSSL`, `SQLite`, `PyInstaller`, `Qt`, `pypdfium2`, `pypdf`, `cryptography`, `cffi`, `pycparser`, `openpyxl`, `et_xmlfile`, `defusedxml`, `olefile`, and `mtdxpdf`. Existing `.gitkeep` placeholders and `_Tracker.xlsx` were not modified; both are excluded from packaging.
- `dev/docs/RELEASE_NOTES_BETA_0.4.md` — new Beta 0.4 release notes with all 18 required sections.
- `dev/docs/RECOVERY_R8_1_R8_2_REPORT.md` — this report.
- `dev/docs/RELEASE_BUILD.md` — current Beta 0.4 metadata, ThirdPartyLicenses bundling, verifier/license status, and R8.1/R8.2 source-side notes.
- `dev/docs/CURRENT_STATE.md` — release-blocked/licensing status and R8.1/R8.2 test evidence; historical evidence preserved.
- `dev/docs/KNOWN_LIMITATIONS.md` — current source-side licensing/notice status and unresolved blockers; historical entries preserved.
- `dev/docs/RECOVERY_PLAN_R1_R8.md` — R8.1/R8.2 evidence/status, R8 overall IN PROGRESS, updated known blockers; historical baseline preserved.

Temporary artifacts used during license preparation (`/tmp/r8_licenses` and `dev/_r8_license_prep.py`) were removed before finish. Pre-existing R0-R7 modified files (`product_identity.py`, `product_relevance.py`, `published_output_check.py`, `report_export.py`, `report_ui.py`, `release_smoke.py`, other test files, `urv_macos.spec`, `build_macos.py`, historical docs) were not reset or reverted.

## 3. Release notes created

`dev/docs/RELEASE_NOTES_BETA_0.4.md` was created with the 18 requested sections: overview; PyMuPDF removal; current PDF dependencies; core functionality recovered; PDF functionality validated; search and indexing restoration; product initialization improvements; eCTD/eSTAR improvements; non-eCTD correspondence validation; PDF comparison capabilities/limitations; PDF report export improvements; Product Relevance Review; Published Output Check; PDF linked-record navigation; test coverage summary; known limitations; deferred Combined PDF functionality; and remaining validation requirements.

The notes distinguish restored functionality, defect corrections, validation improvements, and limitations, explicitly state that Beta 0.4 has not been built/released/distributed and that packaged-runtime validation has not passed, and preserve historical documentation. R6.6 Combined PDF is documented as deferred/unavailable under approved Option C.

## 4. Build environment findings

- **Machine/interpreter:** Windows 11 x64; CPython **3.15.2** x64 in `dev/.venv/Scripts/python.exe`; Git Bash. `pip check` → `No broken requirements found.` (exit 0).
- **Runtime lock:** all 13 packages in `requirements-win.lock` are installed and match the lock versions: PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0, pypdfium2 5.16.0, pypdf 7.3.1, cryptography 51.0.1, cffi 2.1.1, pycparser 3.12, openpyxl 3.1.5, et-xmlfile 2.0.0, defusedxml 0.7.1, olefile 0.47, mtdxpdf 0.4.0.
- **Build-only tools absent in development venv:** importlib metadata reports PyInstaller, pefile, altgraph, pyinstaller-hooks-contrib, pywin32-ctypes, packaging, and setuptools as not installed. (`find_spec("packaging")` resolves the local `dev/packaging` namespace directory, not the PyPI build dependency.) Exact build-lock versions in `requirements-build-win.lock`: PyInstaller 6.22.3, altgraph 0.17.5, packaging 26.3, pefile 2024.8.26, pyinstaller-hooks-contrib 2026.9, pywin32-ctypes 0.2.3, setuptools 84.2.1, all with SHA-256 hashes and the runtime lock included.
- **Existing build procedure:** `build_release.bat` → `packaging/build_release.py` requires Windows x64 CPython 3.15, creates a temporary isolated venv, installs the build lock with `--require-hashes --only-binary=:all:` (requiring internet or an approved mirror/cache), runs `pip check`, invokes PyInstaller on `urv.spec`, and verifies the executable. No build-only tool was installed during R8.1/R8.2, and no executable was built.
- **Readiness conclusion:** the machine has the required OS, CPython 3.15.2 x64, complete runtime lock, and documented isolated build procedure, but the current development venv is **not provisioned with PyInstaller/pefile**. After explicit authorization and availability of the locked wheels/network, the documented isolated procedure can provision the build environment without modifying the development venv. Actual build/sign/release remains blocked as listed in sections 9-10.
- **Qt/PDF/runtime hooks/resources:** `urv.spec` uses the worker stdio runtime hook `packaging/rthook_worker_stdio.py` (file exists); all 8 worker flags agree between `worker_stdio`, `desktop_app.py __main__`, and `build_release.py`; required modules include `published_output_check`, `pypdf`, `release_smoke`, PDFium modules, and preserved disabled Combined PDF modules. Qt plugin/binaries/PDFium/`dxpdf` native resource expectations remain unchanged; Windows Qt is the production target. `urv_macos.spec`/`build_macos.py` (development prototype) were not changed in R8.
- **Font dependencies:** URV does not bundle general document fonts; `report_export` uses available system Unicode font fallbacks (`%WINDIR%\Fonts` and platform fallbacks) within measured-width wrapping. Packaged/clean-machine Unicode font behavior is unverified.

## 5. Dependency inventory

The recipient-facing evidence copies are in `ThirdPartyLicenses/` (65 files + README). "Available" below means authentic project/package evidence is present, not that redistribution compliance is cleared.

| Package | Version | License identifier | Copyright/notice requirement | Required text / availability | Bundled native components | Redistribution considerations | Source of license evidence | Materials available? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (metadata) | Qt/PySide copyrights, LGPL/GPL notices, third-party notices, commercial reference notice | Qt v6.12.0 GNU texts + installed `LicenseRef-Qt-Commercial.txt` (470 bytes) copied; **full third-party/plugin notices unresolved** | Qt6Core/Gui/Widgets/Network/Svg DLLs, Core/Gui/Widgets/Network `.pyd`, plugins (platforms/imageformats/styles/TLS/networkinformation/generic), `opengl32sw.dll`, MSVC runtime DLLs | Preserve notices; satisfy chosen LGPL/GPL source/relinking obligations or commercial entitlement; inventory codec/Mesa/LLVM/plugin notices | Installed dist-info metadata/files; official Qt v6.12.0 LICENSES files | Project/GNU texts yes; full Qt dossier **blocker** |
| PySide6_Pdf | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (metadata) | Same Qt/PDF notices; commercial reference notice | Same GNU texts + installed commercial notice copied; PDF component/third-party notices unresolved | `Qt6Pdf.dll`, `Qt6PdfWidgets.dll`, `QtPdf.pyd`, `QtPdfWidgets.pyd`, `qpdf.dll`, `qsvgicon.dll` etc. | Same Qt obligations; verify exact Qt PDF/incorporated-code terms/notices | Installed dist-info metadata/files; official Qt v6.12.0 LICENSES files | Partial; **blocker** |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (metadata) | Same Qt/shiboken notices | Same GNU texts + installed commercial notice copied | `shiboken6.abi3.dll`, `Shiboken.pyd`, MSVC runtime DLLs | Same Qt obligations; verify entitlement/source | Installed dist-info metadata/files; official Qt v6.12.0 LICENSES files | Partial; **blocker** |
| pypdfium2 | 5.16.0 | BSD-3-Clause, Apache-2.0, dependency licenses (`CC-BY-4.0` etc.) | pypdfium2/PDFium and all bundled dependency copyright/notice/license texts | All installed wheel license files: `LICENSES/BSD-3-Clause.txt`, `Apache-2.0.txt`, `CC-BY-4.0.txt`, and 40 `BUILD_LICENSES/**` files copied | `pypdfium2_raw/pdfium.dll` (PDFium and statically incorporated libraries) | Preserve complete PDFium/dependency notices; verify DLL matches locked wheel and build-license set | Installed `pypdfium2-5.16.0.dist-info/licenses` | Yes for locked wheel; binary-match verification still needed |
| pypdf | 7.3.1 | BSD-3-Clause | pypdf copyright/license notice | `LICENSE` copied | Pure Python (uses cryptography for AES) | Include BSD notice; no additional runtime deps added | Installed `pypdf-7.3.1.dist-info/licenses/LICENSE` | Yes |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | cryptography copyright/notice; native dependency notices | `LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD` copied; native dependency notices not enumerated by wheel | `cryptography/hazmat/bindings/_rust.pyd` | Include chosen license texts; **verify statically linked Rust/OpenSSL/other native notices/source obligations** | Installed `cryptography-51.0.1.dist-info/licenses` | Project texts yes; native notices **unresolved blocker** |
| cffi | 2.1.1 | MIT-0 | cffi copyright/permission notice | `LICENSE` copied | `_cffi_backend.cp315-win_amd64.pyd` | Include notice; verify native build/compiler components | Installed `cffi-2.1.1.dist-info/licenses/LICENSE` | Yes |
| pycparser | 3.12 | BSD-3-Clause | pycparser copyright/license notice | `LICENSE` copied | Pure Python | Include notice | Installed `pycparser-3.12.dist-info/licenses/LICENSE` | Yes |
| openpyxl | 3.1.5 | MIT | openpyxl copyright/permission notice | `LICENCE.rst` copied | Pure Python | Include notice | Installed `openpyxl-3.1.5.dist-info/LICENCE.rst` | Yes |
| et-xmlfile | 2.0.0 | MIT; Python-derived material notice | et-xmlfile and Python notice; authors attribution | `LICENCE.rst`, `LICENCE.python`, `AUTHORS.txt` copied | Pure Python | Include all license/attribution files | Installed `et_xmlfile-2.0.0.dist-info` | Yes |
| defusedxml | 0.7.1 | PSFL (Python Software Foundation License) | PSF license/copyright | `LICENSE` copied (2409 bytes) | Pure Python | Include license notice | Installed `defusedxml-0.7.1.dist-info/LICENSE` | Yes |
| olefile | 0.47 | BSD | olefile copyright/license notice | `olefile-0.47.dist-info/LICENSE.txt`, `olefile/LICENSE.txt`, `doc/License.html`, `doc/License.md` copied | Pure Python | Include copyright/conditions/disclaimer | Installed dist-info/package files | Yes |
| mtdxpdf / dxpdf | 0.4.0 | MIT | mtdxpdf copyright/permission notice; font manifest/review | `LICENSE` and `fonts/README.md` copied (manifest states no fonts bundled) | `dxpdf/_native.pyd` (Rust/Skia and other statically linked code) | Preserve MIT text; **obtain Rust/Skia SBOM and all incorporated notices/source obligations** | Installed `mtdxpdf-0.4.0.dist-info/licenses/LICENSE`, `dxpdf/fonts/licenses/README.md` | Project/font notice yes; native SBOM/notices **blocker** |
| CPython runtime | 3.15.2 x64 | PSF-2.0 plus incorporated-software licenses | PSF and incorporated library copyrights/notices | Installed CPython `LICENSE.txt` copied (35,407 bytes; includes incorporated software notices) | `python315.dll`, `python3.dll`, CPython `.pyd` extensions | Retain PSF/incorporated notices; record modifications; verify exact compiled library versions/provenance | Installed CPython 3.15.2 `LICENSE.txt` and existing runtime provenance | Yes; exact compiled provenance review still needed |
| OpenSSL | 3.5.9 | Apache-2.0 | Apache license, attribution/NOTICE, modification marking if any | Official OpenSSL 3.5.9 `LICENSE.txt` fetched and copied (SHA-256 recorded) | `libcrypto-3.dll`, `libssl-3.dll` (via PythonCore) | Provide Apache-2.0; verify exact build/third-party NOTICE content | Official OpenSSL tag `openssl-3.5.9` LICENSE.txt | Yes; exact build/NOTICE review still needed |
| SQLite | 3.53.4 | Public domain (deliverable code) | No license text required by SQLite itself | `SQLite/NOTICE.txt` factual provenance note copied | `sqlite3.dll` (via PythonCore) | Public domain; retain provenance note; check local policy/changes | SQLite public-domain statement URL and runtime version; existing provenance | Yes (provenance note) |
| PyInstaller bootloader | 6.22.3 (build lock) | GPL-2.0-or-later with bootloader exception | GPL/bootloader exception and copyright notices; other bundled hook licenses | Official v6.22.3 `COPYING.txt` fetched and copied (SHA-256 recorded) | One-file `URV.exe` bootloader | Preserve notices; verify exception/modifications and actual embedded runtime hooks | Official PyInstaller tag `v6.22.3` COPYING.txt | Yes; build-time application unverified |
| PyInstaller Community Hooks | 2026.9 (build lock) | GPL-2.0-or-later for standard hooks; Apache-2.0 for runtime hooks | Respective GPL/Apache notices | License extracted from locked PyPI wheel and copied as `hooks-contrib-LICENSE.txt` | Runtime hooks/utility modules if embedded by PyInstaller | Include applicable license/notices; verify actual selected runtime hooks in built artifact | Locked `pyinstaller_hooks_contrib-2026.9-py3-none-any.whl` | Yes; build-time selection unverified |
| Microsoft Visual C++ runtime | e.g. 14.51.36247.0 / 14.44.35211.0 (per provenance) | Microsoft distributable-code terms (not an OSS license) | Microsoft terms/redistribution rights | **No local license/redistribution text verified or copied** | `VCRUNTIME140*.dll`, `MSVCP140*.dll` alongside Python/PySide6/shiboken6 | Confirm redistribution rights/terms for exact DLL versions | Existing runtime provenance notes; no local license file | **No — unresolved blocker/question** |

## 6. Licensing and notice status

- `ThirdPartyLicenses/` now contains **66 recipient files** (65 authentic license/notice/provenance files plus `README.txt`). Internal `_Tracker.xlsx` and existing `.gitkeep` placeholders remain in the source tree for working/placeholder purposes and are excluded from packaging. No license text was fabricated; `SQLite/NOTICE.txt` is explicitly a factual provenance note, not license text.
- Upstream files are traceable in `ThirdPartyLicenses/README.txt` with source URLs and SHA-256 values for fetched texts: OpenSSL `openssl-3.5.9/LICENSE.txt`, PyInstaller `v6.22.3/COPYING.txt`, Qt `v6.12.0/LICENSES/{LGPL-3.0-only,GPL-2.0-only,GPL-3.0-only}.txt`, and the locked hooks-contrib wheel license. Installed package copies came from locked runtime package dist-info/package paths; the CPython license came from the installed 3.15.2 interpreter.
- **Resolved/prepared source-side:** project license texts for all runtime packages, pypdfium2/PDFium full wheel license set, CPython licensing/incorporated notices, OpenSSL/ PyInstaller/hooks-contrib texts, SQLite provenance, Qt GNU texts and installed commercial-reference notices, and installed package commercial/attribution notices are present. The packaging spec selects the recipient folder and required paths are checked source-side.
- **Unresolved release blockers/questions (not resolved by installation success):**
  1. **Qt/PySide6/shiboken6:** full module/plugin/third-party notices, LGPL relinking/source-availability obligations, and commercial/open-source entitlement are not established by wheel metadata/GNU texts; bundled codecs/plugins, `opengl32sw.dll` (Mesa/LLVM suspicion per provenance), and other native content need exact build review.
  2. **mtdxpdf:** native `_native.pyd` Rust/Skia (and other statically linked) SBOM/versions/notices/source obligations are unresolved; existing provenance review marks this ongoing.
  3. **Microsoft Visual C++ runtime:** exact redistribution terms/entitlement for shipped DLL versions have no local license evidence.
  4. **cryptography:** native `_rust.pyd` dependency notices (Rust/OpenSSL/other) are not enumerated in the wheel.
  5. **Exact runtime provenance:** verify the built artifact's OpenSSL/SQLite/CPython/Qt/compiled library versions and notices (including OpenSSL third-party/NOTICE obligations and Python incorporated libraries such as libffi/bzip2/zlib-ng/libmpdec/Expat/libzstd/liblzma); existing `Code clean up files/URV-runtime-provenance.md` records unresolved items.
  6. **Built-artifact verification:** source-side checks cannot prove what PyInstaller actually embedded; inspect the eventual executable's archive/resources and license paths.
- Do not treat `ThirdPartyLicenses/` or this report as legal clearance or a complete recipient compliance package for distribution.

## 7. Packaging configuration findings

- `urv.spec` now iterates `ThirdPartyLicenses/` safely (inside project root, no symlink escape), appends authentic files to `datas` under `ThirdPartyLicenses/<relative directory>`, skips hidden components (`__pycache__`, `.gitkeep`, dot-parts), internal `_Tracker.xlsx`, and Office temp `~$` files, and fails if the folder/README is missing or selects nothing. The existing runtime license collection (`licenses/<package>/...`) remains intact for all listed packages.
- `packaging/build_release.py` adds 33 key `ThirdPartyLicenses` paths and 13 explicit installed-package license paths to `REQUIRED_RESOURCES`, so the executable verifier (when run on an actual artifact) now checks PDFium/PDF/cryptography/cffi/pycparser/defusedxml/mtdxpdf license materials in addition to existing openpyxl/et-xmlfile/olefile paths and generic PDFium notice. `REQUIRED_MODULES` still has 49 modules including `published_output_check`, `pypdf`, `release_smoke`, PDFium modules, and preserved disabled Combined PDF modules.
- Source-side checks passed:
  - static checks: 0 syntax/undefined-name/missing-production-import defects; 8/8 worker flags consistent; 49/49 required production modules import; version metadata consistent (display 0.4, file 0.4.0); 33 required third-party license paths present/required; spec/hooks/version-info verified; no `pymupdf`/`fitz` references in `urv.spec`, `urv_macos.spec`, build helpers, or requirements/locks.
  - packaging tests: `test_release_build.py` 25 ran (22 passed, 3 skipped for missing PyInstaller/pefile); including three new R8 tests verifying non-skipped version metadata consistency, all actual `ThirdPartyLicenses` files selected while `.gitkeep`/`_Tracker.xlsx` excluded, and actual installed locked distributions selecting all required resource/license paths. `test_document_viewer_dock.py` 46 passed (updated Beta 0.4/About/help expectations included).
- Preserved requirements: all eight worker flags consistent; PDFium dependency `pypdfium2_raw/pdfium.dll` required; pypdf included; Published Output Check included; report-export font fallback code untouched and covered by existing tests; Combined PDF remains explicitly unavailable with disabled modules retained; no PyMuPDF reintroduced; no new runtime dependency added.
- **Scope distinction:** all packaging/license results are source-side configuration verification. No executable was built, so no claim is made that a packaged artifact contains these resources or metadata; artifact inspection is an R8.3/release gate. `urv_macos.spec` remains the separate development-prototype config and is not part of the Windows Beta 0.4 build verification.

## 8. Tests executed

Environment: Windows 11 x64, Git Bash, CPython 3.15.2 x64 `dev/.venv/Scripts/python.exe`, `QT_QPA_PLATFORM=offscreen`, `PYTHONDONTWRITEBYTECODE=1`, synthetic fixtures/isolated settings. Command pattern per file: `timeout 240 .venv/Scripts/python.exe -B -m unittest -q <file>` (full bounded loop), plus direct focused/smoke/static commands.

### 8.1 Full bounded source regression suite (2026-12-26)

- Files: **59** (same test files as R7; 3 new test methods added in `test_release_build.py`).
- Collected/started: **750** (R7: 747).
- Passed: **743** (R7: 741).
- Failures: **0** (R7: 0).
- Errors: **1** (R7: 0) — detailed below.
- Skipped: **6** (same categories as R7: 2 macOS-only, 1 Windows symlink privilege, 3 missing build-tool `PyInstaller`/`pefile`).
- Timeouts: **0** (R7: 0).
- Sum of per-file wall times: **586 s** (R7: 583.4 s).
- Exit statuses: **57/59** files exited 0; the two non-zero files are documented below. `test_reports.py` body reported 16 tests `OK` but its timeout-wrapped process exited 127 after the summary; the other 57 files' body results were OK.

Priority/R8-relevant checks:
- Application import/version check (`QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -B -c "import desktop_app, combined_pdf; ..."`): **PASS**, exit 0, both modules report `URV_VERSION 0.4`.
- `test_release_build.py`: **25 ran, 22 passed, 3 skipped** in 9.801 s (exit 0).
- `test_document_viewer_dock.py`: **46 ran, 46 passed** in 34.925 s (exit 0), including Beta 0.4 startup/welcome/About/help dialog expectations.
- `static_checks.py`: **PASS**, exit 0 — 165 Python files; syntax 0; undefined names 0; missing production imports 0; allowed build-only/POSIX imports `PyInstaller` (`packaging/build_release.py`, `test_release_build.py`), `pefile` (`packaging/build_release.py`), `resource` (`worker_security.py`); worker flags 8 consistent; required production modules 49/49; version metadata consistent (`display 0.4, file 0.4.0`); third-party license materials present and required 33; packaging config/hooks/version-info verified (source-side).
- Source `--release-smoke` direct run: **15/15 checks pass**, exit 0, report `passed: true`; `combined_pdf` detail confirms expected unavailable/deferred Beta 0.4 behavior; no executable was involved.
- Actual spec dry run with installed locked distributions (`test_spec_with_installed_distributions_selects_all_required_resources`): selected all required resource/license paths (assets/config/docs/licenses/ThirdPartyLicenses); native-binary resources remain produced by PyInstaller Analysis as before.

### 8.2 Non-zero files investigated (unrelated to R8 edits)

1. **`test_identity_registry.py`** — 14 tests ran in ~5.4 s, **13 passed, 1 error**: `IdentityRegistryTests.test_concurrent_creation_does_not_duplicate_or_lose_entries` raised `IdentityRegistryError: Unable to save the identity registry.` from a worker thread inside the pre-existing `ThreadPoolExecutor` concurrency test. `identity_registry.py`/`user_data_manager.py` were not changed in R8 (or R0-R7 recovery production changes). Isolated reruns of the same file: run 1 **14 passed** (exit 0), run 2 **14 passed** (exit 0), run 3 **same 1 error** (exit 1). This is an intermittent pre-existing same-process concurrency/locking test failure (2 passes, 2 failures across full + 3 isolated attempts), not caused by version or R8 packaging edits. It was not "fixed" by changing unrelated production code.
2. **`test_reports.py`** — full run and one timeout-wrapped isolated rerun each printed `Ran 16 tests ... OK` but the wrapper returned **exit 127** after the summary; a direct invocation without the timeout wrapper returned **exit 0** with 16 tests OK (17.348 s). This matches the previously documented intermittent Qt/Python interpreter-shutdown exit anomaly; the R7 single run happened to exit 0 for all files. It is not a test-assertion failure and not attributable to R8 changes.

### 8.3 Comparison with R7 baseline

| Metric | R7 | R8.1/R8.2 |
| --- | --- | --- |
| Test files | 59 | 59 |
| Tests collected/started | 747 | **750** (+3 R8 tests) |
| Passed | 741 | **743** (full run) |
| Failures | 0 | **0** |
| Errors | 0 | **1** (pre-existing concurrency flake) |
| Skipped | 6 | **6** |
| Timeouts | 0 | **0** |
| Sum per-file time | 583.4 s | **586 s** |
| Files exiting 0 | 59/59 | 57/59 (identity error; reports post-OK shutdown exit) |
| Static checks | PASS (165 files, 49/49 modules) | **PASS** (165 files, 49/49 modules, 8 worker flags, version/license checks) |
| Source release smoke | 15/15 PASS | **15/15 PASS** |
| Packaged-runtime smoke | not performed | **not performed** (no executable built) |

No version, packaging, license-selection, static-check, or release-smoke test failed. Residual test caveats above must be considered alongside the R8.1/R8.2 validation scope; no executable or packaged-runtime validation claim is made.

## 9. Remaining blockers

1. **Licensing/notices:** resolve Qt/PySide6/shiboken6 full notices/relinking/source/entitlement; mtdxpdf Rust/Skia SBOM/notices; Microsoft VC++ runtime redistribution terms; cryptography native dependency notices; exact built-artifact OpenSSL/CPython/Qt/compiled-library provenance and NOTICE obligations. `ThirdPartyLicenses/README.txt` records these as unresolved release blockers/questions; do not distribute on the basis of current materials alone.
2. **Build/artifact validation:** no Beta 0.4 executable has been built or inspected. Need isolated hash-locked build (requires authorizing the documented temporary venv install of PyInstaller 6.22.3, pefile 2024.8.26, and other build-lock tools), PE subsystem/icon/version metadata verification (Beta 0.4 / 0.4.0 / 0.4.0.0), archive resource/license/module inspection, no PyMuPDF/ReadStat payload, and packaged `--release-smoke` (15 checks) plus packaged worker stdio for all eight flags.
3. **Signing/security:** no trusted signing certificate/timestamping; post-signing SHA-256 absent; final component/CVE/AV/Smart App Control and policy/network tests outstanding. No release publication or distribution is authorized.
4. **Native/clean-machine validation:** native Windows interactive UI/dialog/fonts/DPI/multi-monitor behavior, Unicode report fonts on a clean system, large/real-world synthetic regulatory data, and clean-machine packaged runtime acceptance remain outstanding.
5. **Deferred functionality:** R6.6 Combined PDF stays DEFERRED/unavailable under Option C; restoration requires new authorization.
6. **Test-environment caveats:** the pre-existing `test_identity_registry.py` concurrency test flaked (2 pass/2 fail across attempts) and the known Qt/Python shutdown exit anomaly reappeared for `test_reports.py` under the timeout wrapper (direct run exit 0); single-process whole-suite shutdown behavior remains unmonitored. These are not R8-introduced functionality and were not hidden by modifying unrelated code.
7. **Build tools:** PyInstaller/pefile and other build-lock packages are absent from the development venv; installing them requires using the documented isolated build environment after approval, not modifying the development environment.

## 10. R8.3 readiness assessment

- **R8.1: VALIDATED** — current source version constants/UI/About and Windows metadata consistently identify Beta 0.4 / 0.4.0 / 0.4.0.0; version tests pass; `RELEASE_NOTES_BETA_0.4.md` exists; historical records preserved.
- **R8.2: VALIDATED for source-side build/licensing/packaging scope** — build environment and locked build requirements are identified, dependency licenses are inventoried with evidence, recipient materials are prepared from authentic sources, packaging configuration and source-side license checks pass, and remaining blockers are documented. Artifact inspection and legal clearance are explicitly not claimed.
- **R8 overall: not complete / IN PROGRESS.**
- **Can R8.3 begin safely?** Not automatically. R8.3 may begin **only after explicit authorization** and should be limited initially to an isolated locked validation build; source inputs (version metadata, release notes, spec changes, license materials, tests) are ready, but release/distribution must remain blocked until the licensing blockers in section 9 are resolved/accepted, the artifact passes metadata/resource/license/module inspection and packaged smoke, signing/timestamping and security/clean-machine validation are complete, and the automated test caveats are addressed or dispositioned. No executable may be published or distributed without those gates and explicit approval.
