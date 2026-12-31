# URV Third-Party Software License Audit

Audit date: 2026-12-28
Project: Universal Regulatory Viewer (URV), source version Beta 0.4.2 (0.4.2 / 0.4.2.0)
Repository: `local-urv-dev` (working tree = commit `13bcadd`, branch `main`)
Scope: Dependency inventory and license assessment prepared 2026-12-28. Later same-day source-side remediation for F-02 to F-06 is recorded in section 12; sections 1 to 11 and Appendix A/B describe the pre-remediation snapshot. On 2026-12-29 URV was licensed GPL-3.0-or-later; section 13 records F-07 as PARTIALLY RESOLVED. On 2026-12-29 an unsigned Beta 0.4.2 candidate was built and inspected; section 14 records F-08 as PARTIALLY RESOLVED and lists the open checks. Section 15 records the 2026-12-29 F-02 technical completion (59 Qt components, 2 official Qt 6.12.0 SBOMs); F-02 remains PARTIALLY RESOLVED only for D-4 counsel review. Section 16 records the 2026-12-29 F-03 technical completion (bundled WOFF2 notice; Windows prebuilt Skia archive/binary evidence); F-03 remains PARTIALLY RESOLVED only for legal review. Section 17 records the 2026-12-29 F-04 technical completion (full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, source/archive/binary verification); F-04 remains PARTIALLY RESOLVED only for legal review. Section 18 records the 2026-12-29 F-05 technical completion (official Microsoft 14.44.35211.0 payload comparison, import scan, build-machine packaged smoke 15/15); F-05 remains PARTIALLY RESOLVED only for D-5 entitlement/legal review. Section 19 records the 2026-12-29 F-06 technical completion (URV GPL-3.0-or-later LICENSE copied unchanged into the recipient notice package; source package 259 components, 335 files, 332 licence files); Section 20 records the 2026-12-29 F-07 technical completion (licence-compatibility inventory, source-publication readiness, and public source publication); F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; public source publication is complete (GitHub repository public at `1130ed6`). Section 21 records the 2026-12-29 F-01 technical completion (LGPLv3 dialog notices, Qt/SOURCE-OFFER.md, Qt/BUILD-AND-RELINK.md; required materials 67 to 69); candidate-003 completed next-candidate build/artifact verification on 2026-12-30; F-01 remains PARTIALLY RESOLVED only for D-3/D-4 counsel review. Candidate-003 (2026-12-30) built from commit `126a65f` and passed notice-package verification (259 components, 335 files, 332 licence files) and independent 20-check artifact inspection; F-08 remains PARTIALLY RESOLVED for signing, clean-machine smoke/manual checks, and final scans. On 2026-12-31 the owner added a commercial dual-licence option (GPL-3.0-or-later for the public source and existing copies, plus a separate paid commercial licence from the copyright holder; root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). F-07 remains PARTIALLY RESOLVED, and counsel review now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 or a commercial Qt licence; D-3, D-4, D-5). This is a technical assessment, not legal advice.

---

## 1. Purpose, scope, and audit status

This report identifies the third-party software, libraries, native binaries, assets, and build tools used by URV. It records the license evidence found for each component, the component's distribution status, and the verification limits.

**Audit status: NOT CLEARED for public distribution on third-party licensing grounds.**

Main reasons:

1. The Qt/PySide6 LGPLv3 compliance package for the planned one-file Windows executable is incomplete. It has no corresponding Qt source offer, no relinking/replacement mechanism, and no full Qt third-party notices. No commercial Qt license is evidenced.
2. The planned distribution artifacts (Beta 0.4.2 `URV.exe` or a release archive) do not exist in the workspace. All bundle findings describe the source-side configuration, not a built executable.
3. Embedded third-party code in `mtdxpdf` (`dxpdf/_native.pyd`), `cryptography` (`_rust.pyd`), Qt plugins/codecs, and Microsoft runtime DLLs does not have complete recipient-facing notices or entitlement evidence.
4. URV has no license file of its own (repository README: "No licence file is currently included in this repository"). The distribution model is not decided. The internal tracker says "URV will be open source on GitHub", but no license or public confirmation exists.

---

## 2. Audit basis and method

Evidence inspected:

- Dependency manifests and locks: `requirements.txt`, `requirements-win.lock`, `requirements-build-win.lock`, `requirements-build-macos.lock`.
- Installed runtime environment: `dev/.venv/Lib/site-packages` dist-info METADATA, RECORD, `licenses/`, and `sboms/` for the 13 locked runtime packages, plus pip and pyflakes.
- Source imports: AST-style scan of production and test Python files for non-stdlib imports.
- Packaging configuration and build scripts: `urv.spec`, `urv_macos.spec`, `packaging/build_release.py`, `packaging/build_macos.py`, `packaging/rthook_worker_stdio.py`, `packaging/generate_icon.py`, `packaging/version_info.txt`, `build_release.bat`, `build_release.ps1`, `static_checks.py`, `test_release_build.py`, `test_macos_build.py`.
- Recipient materials: every file in `ThirdPartyLicenses/` (66 recipient files plus internal `_Tracker.xlsx` and `.gitkeep` placeholders).
- Project documentation: `README.md`, `docs/RELEASE_BUILD.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/CURRENT_STATE.md`, `docs/RECOVERY_R8_1_R8_2_REPORT.md`, `docs/ALPHA_0_2_PACKAGING_INVENTORY.md`, `Code clean up files/URV-runtime-provenance.md`, `docs/RELEASE_NOTES_BETA_0.4.md`.
- Distribution artifacts: searched the workspace for `*.exe`, `*.zip`, `*.msi`, `*.whl`, `*.dll`, `*.pyd`, `*.so`, `*.dylib`, `*.app`, `dist/`, `build/`, `URV builds/`, `Archive/`. **None exist.**
- Git history: `git log`, `git grep` at HEAD, and history search for PyMuPDF references.
- Authoritative upstream sources fetched on 2026-12-28:
  - Qt Licensing (Qt 6.12): https://doc.qt.io/qt-6/licensing.html
  - Third-Party Code Used in Qt (Qt 6.12): https://doc.qt.io/qt-6/licenses-used-in-qt.html
  - Qt PDF Licensing: https://doc.qt.io/qtpdf/qtpdf-licensing.html
  - Qt LGPL obligations FAQ: https://www.qt.io/faq/qt-open-source-licensing
  - Qt notes on PDF licensing: https://doc.qt.io/qt-6/pdf-licensing.html
  - PySide6 6.12.0 on PyPI: https://pypi.org/project/PySide6/6.12.0
  - PyInstaller licensing docs and COPYING: https://pyinstaller.org/en/stable/license.html
  - mtdxpdf 0.4.0 on PyPI: https://pypi.org/project/mtdxpdf
  - dxpdf crate dependencies: https://crates.io/crates/dxpdf
  - cryptography installation/changelog and wheel SBOM (installed): https://cryptography.io/en/latest/installation.html
  - PyPI pages for pefile, pywin32-ctypes, macholib, altgraph, packaging, setuptools, pyflakes.
  - Qt third-party license data came from Qt's published attribution pages. Installed wheel metadata came from `dev/.venv`.

Important limitation on upstream verification: installed package files could not be re-downloaded against the lock hashes in this audit (no install/network verification of wheels). They were inspected as installed. The lock files contain SHA-256 hashes for the pinned wheels, and `pip check` was reported clean in the R8 report; wheel hashes were not re-verified here.

---

## 3. Distribution status definitions

| Status | Meaning |
| --- | --- |
| Distributed (planned) | The Windows spec, hooks, or verifier place the component in the planned `URV.exe` bundle. No built executable exists to confirm this. |
| Distributed (build tool output) | Only a small part of the component is embedded in the executable (for example, the PyInstaller bootloader). |
| Build / packaging only | Used on the build machine or in the isolated build environment. Not shipped to end users. |
| Development / validation only | Used by developers, tests, or validation scripts. Not shipped. |
| Optional runtime | Used only when a feature is available; may be present in the bundle. |
| Excluded | Present in an installation or environment, but explicitly removed or excluded from the bundle. |
| Historical / not active | Found only in documentation, old records, or git history. Not in current dependencies, source, or packaging. |

**Artifact limitation:** Because no Beta 0.4.2 executable or release archive exists, every "Distributed (planned)" status is inferred from `urv.spec`, `packaging/build_release.py`, PyInstaller hook behavior, and the R8 provenance review of an earlier Alpha artifact. The actual contents of a future executable must be verified after a build.

---

## 4. Inventory summary

### 4.1 Windows runtime dependencies (direct and transitive)

Sources: `requirements.txt`, `requirements-win.lock`, installed `dev/.venv` metadata, source imports.

| Component | Version | Purpose in URV | Direct / transitive | License (SPDX where established) | License source | Distribution status | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PySide6_Essentials | 6.12.0 | Qt UI shell: QtCore, QtGui, QtWidgets, QSettings, widgets, painting | Direct | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial Qt license also available | Installed METADATA; PySide6 PyPI; Qt docs | Distributed (planned) | High for license options; native payload contents medium (no artifact) |
| PySide6_Pdf | 6.12.0.140 | Qt PDF and Qt PDF widgets (`QPdfDocument`, `QPdfView`, bookmarks) | Direct | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial Qt license also available. Qt PDF docs also state LGPLv3/GPLv2/commercial | Installed METADATA; Qt PDF licensing page | Distributed (planned) | High for license options; embedded PDFium snapshot notices incomplete |
| shiboken6 | 6.12.0 | Python binding runtime for PySide6 | Transitive (PySide6_Essentials, PySide6_Pdf) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial Qt license also available | Installed METADATA; PySide6 licensing | Distributed (planned) | High |
| pypdfium2 | 5.16.0 | PDF text/structure extraction, search, form-field reads, comparison, PDF report writing, product identity/relevance, published output check | Direct | BSD-3-Clause OR Apache-2.0 (wrapper); PDFium BSD-3-Clause; PDFium dependency licenses in `BUILD_LICENSES` | Installed METADATA; wheel `LICENSES/` and `BUILD_LICENSES/`; pypdfium2 README licensing section | Distributed (planned) | High for listed licenses; binary-to-license correspondence needs artifact check |
| pypdf | 7.3.1 | PDF parsing, merging, AcroForm/links/attachments (`pypdf[crypto]`) | Direct | BSD-3-Clause | Installed METADATA; wheel LICENSE | Distributed (planned) | High |
| cryptography | 51.0.1 | AES/crypto backend for `pypdf[crypto]` | Direct (also required by pypdf extra) | Apache-2.0 OR BSD-3-Clause; native OpenSSL 4.1.1 Apache-2.0; Rust crates per wheel SBOM | Installed METADATA, LICENSE files, `sboms/`; cryptography docs | Distributed (planned) | High for package licenses; native notices incomplete |
| cffi | 2.1.1 | Foreign-function backend required by cryptography | Transitive (cryptography) | MIT-0 | Installed METADATA; wheel LICENSE | Distributed (planned) | High |
| pycparser | 3.12 | C parser required by cffi | Transitive (cffi) | BSD-3-Clause | Installed METADATA; wheel LICENSE | Distributed (planned) | High |
| openpyxl | 3.1.5 | XLSX viewer and Excel report export | Direct | MIT | Installed METADATA; wheel `LICENCE.rst` | Distributed (planned) | High |
| et_xmlfile | 2.0.0 | XML writer required by openpyxl | Transitive (openpyxl) | MIT (plus Python-derived notice and AUTHORS) | Installed METADATA; wheel `LICENCE.rst`, `LICENCE.python`, `AUTHORS.txt` | Distributed (planned) | High |
| defusedxml | 0.7.1 | Safer XML parsing for untrusted input | Direct | PSF-2.0 (metadata: `PSFL`; license text is PSF License v2) | Installed METADATA; wheel LICENSE (PSF-2.0 text) | Distributed (planned) | High |
| olefile | 0.47 | OLE/compound-file parsing (EML/MSG metadata) | Direct | BSD-2-Clause (includes PIL-derived permission notice) | Installed METADATA; wheel LICENSE.txt + package license docs | Distributed (planned) | High |
| mtdxpdf | 0.4.0 | DOCX-to-PDF rendering (import name `dxpdf`); feature degrades to text preview if unavailable | Direct | MIT (package); native `_native.pyd` contains Skia and Rust crates per wheel SBOM | Installed METADATA; wheel LICENSE and `sboms/dxpdf.cyclonedx.json`; PyPI | Distributed (planned) | High for package MIT; low/medium for native dependency contents and notices |

Notes:

- `cffi` and `pycparser` are explicitly pinned in `requirements-win.lock` as transitive packages. `shiboken6` is pinned as the PySide6 dependency.
- `pypdf[crypto]` uses `cryptography` only for AES-encrypted PDF support. `cryptography` also requires `cffi>=2.1.1` on Python 3.15. `pycparser` is required by `cffi`.
- `typing-extensions` is a conditional dependency only for Python < 3.11, so it is not installed with CPython 3.15.
- The dev virtual environment matches the runtime lock (13 packages) plus `pip` 26.2.2 and `pyflakes` 4.1.0.

### 4.2 Qt / PySide6 native payload (planned Windows bundle)

Evidence: `urv.spec`, `docs/RELEASE_BUILD.md` ("Required Qt/PySide runtime"), `Code clean up files/URV-runtime-provenance.md` (earlier Alpha artifact), installed `PySide6` package layout, PySide6 hooks.

| Component group | Planned members | License status |
| --- | --- | --- |
| Qt Python bindings | `PySide6/QtCore.pyd`, `QtGui.pyd`, `QtWidgets.pyd`, `QtNetwork.pyd`, `QtPdf.pyd`, `QtPdfWidgets.pyd`, possibly `QtSvg.pyd`; `PySide6/pyside6.abi3.dll` | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (or commercial) |
| Qt core libraries | `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`, `Qt6Network.dll`, `Qt6Pdf.dll`, `Qt6PdfWidgets.dll`, `Qt6Svg.dll` | LGPLv3/GPLv3 or commercial (Qt); Qt PDF is LGPLv3/GPLv2 or commercial. Qt docs list embedded third-party code inside these libraries. |
| shiboken | `shiboken6/Shiboken.pyd`, `shiboken6.abi3.dll` | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (or commercial) |
| Platform plugins | `plugins/platforms/qwindows.dll` (required), `qminimal.dll`, `qoffscreen.dll`, `qdirect2d.dll` | Qt terms; plugin-specific third-party code needs notice review |
| Image / icon plugins | `imageformats/qico.dll` (required), `qsvg.dll`, `qjpeg.dll`, `qgif.dll`, `qtiff.dll`, `qwebp.dll`, `qicns.dll`, `qtga.dll`, `qwbmp.dll`, `qpdf.dll`; `iconengines/qsvgicon.dll` | Qt Image Formats includes libtiff 4.7.2 and libwebp 1.6.0; Qt GUI includes libjpeg-turbo 3.2.1 and libpng 1.6.59 (Qt docs) |
| Style / input / network plugins | `styles/qmodernwindowsstyle.dll`, `generic/qtuiotouchplugin.dll`, `tls/qschannelbackend.dll`, `qcertonlybackend.dll`, `qopensslbackend.dll`, `networkinformation/qnetworklistmanager.dll` | Qt terms; Qt Network includes libpsl (BSD-3-Clause) and Public Suffix List data (MPL-2.0) per Qt docs |
| Translations | Qt `translations/*.qm` selected by hooks | Qt terms |
| Software OpenGL fallback | `opengl32sw.dll` | Qt attribution page lists "Mesa llvmpipe" under MIT License and Boost Software License 1.0. Exact bundled build not verified. |
| MSVC runtime DLLs | MSVC runtime DLLs beside Python, PySide6, and shiboken6 (for example `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`, `MSVCP140*.dll`; shiboken6 also contains `concrt140.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`) | Microsoft Visual C++ redistributable terms; no local license text or entitlement evidence |

Positive control: `urv.spec` excludes `PySide6.QtQml`, `QtQuick`, `QtQuickWidgets`, `QtWebEngine*`, `QtVirtualKeyboard`, `QtTest`, PyQt5/6, PySide2. It also strips `qtvirtualkeyboardplugin.dll` and Qt QML/Quick DLLs if hooks collect them. Qt Virtual Keyboard is a GPLv3-only Qt module; its exclusion is important for an LGPL-only route. The exclusion is verified by `packaging/build_release.py` for a built executable, but no executable has been built yet.

### 4.3 Native binaries and runtime components in the planned Windows package

These are the CPython runtime and embedded native libraries. The earlier Alpha provenance review inspected a PyMuPDF-era artifact; the current bundle is expected to have the same CPython/native framework minus PyMuPDF. Exact current bundle contents are unverified.

| Component | Version evidence | Files (expected) | License | Source of license info | Status |
| --- | --- | --- | --- | --- | --- |
| CPython runtime | 3.15.2 x64 (tested build interpreter) | `python315.dll`, `python3.dll`, CPython `.pyd` extensions | PSF-2.0 plus incorporated-component notices in CPython `LICENSE.txt` | Installed CPython LICENSE.txt; runtime provenance review | Distributed (planned) |
| OpenSSL (CPython) | 3.5.9 (from PythonCore runtime; PE metadata/API per provenance) | `libcrypto-3.dll`, `libssl-3.dll` | Apache-2.0 | Official OpenSSL 3.5.9 LICENSE.txt copied; provenance review | Distributed (planned) |
| SQLite | 3.53.4 (runtime API per provenance) | `sqlite3.dll` | Public domain (deliverable code) | SQLite copyright page; `SQLite/NOTICE.txt` is a provenance note | Distributed (planned) |
| libffi | Version not established (file `libffi-8.dll`) | `libffi-8.dll` | MIT-style notice inside CPython LICENSE.txt | CPython LICENSE.txt; provenance review | Distributed (planned) |
| Expat | 2.9.0 (provenance) | `pyexpat.pyd` | MIT-style notice inside CPython LICENSE.txt | CPython LICENSE.txt | Distributed (planned) |
| bzip2 | Exact linked version not established | `_bz2.pyd` | bzip2 permissive license in CPython LICENSE.txt | CPython LICENSE.txt | Distributed (planned) |
| zlib-ng | Runtime reports `1.3.1.zlib-ng` | zlib support inside Python binary/extensions | zlib-style notice; verify exact copy | CPython LICENSE.txt | Distributed (planned) |
| liblzma / XZ | Version not established | `_lzma.pyd` | Component-specific; notice in CPython LICENSE.txt (verify) | CPython LICENSE.txt | Distributed (planned) |
| mpdecimal | 4.0.0 (provenance) | `_decimal.pyd` | BSD-style notice in CPython LICENSE.txt | CPython LICENSE.txt | Distributed (planned) |
| Zstandard | Version not established | `_zstd.pyd` | BSD-3-Clause notice in CPython LICENSE.txt | CPython LICENSE.txt | Distributed (planned) |
| Unicode data | Bundled with CPython | inside CPython runtime | Unicode license terms in CPython LICENSE.txt | CPython LICENSE.txt | Distributed (planned) |
| PDFium via pypdfium2 | PDFium 161.0.8216.0 (wheel `pypdfium2_raw/version.json`; origin `sourcebuild-toolchained`) | `pypdfium2_raw/pdfium.dll` (8.08 MB) | BSD-3-Clause plus 34 dependency license files under `pypdfium2/LICENSES/` and `BUILD_LICENSES/` | Installed wheel metadata and license files | Distributed (planned) |
| PDFium inside Qt PDF | Snapshot bundled in Qt 6.12 PDF module | Inside `Qt6Pdf.dll` / `qpdf.dll` | PDFium BSD plus Qt PDF third-party list (Abseil, AGG, FreeType, lcms, Chromium, fast_float, ICU, libjpeg-turbo, libpng, zlib) | Qt PDF licensing page | Distributed (planned) |
| cryptography Rust/OpenSSL extension | cryptography 51.0.1; OpenSSL 4.1.1 static (wheel `sboms/sbom.json`) | `cryptography/hazmat/bindings/_rust.pyd` (10.28 MB) | cryptography Apache-2.0 OR BSD-3-Clause; OpenSSL 4.1.1 Apache-2.0; 40 Rust crates per SBOM | Installed wheel license files and SBOMs | Distributed (planned) |
| cffi native backend | cffi 2.1.1 | `_cffi_backend.cp315-win_amd64.pyd` | MIT-0 | Installed wheel metadata | Distributed (planned) |
| mtdxpdf native renderer | mtdxpdf 0.4.0; Rust crates and Skia per wheel SBOM | `dxpdf/_native.pyd` (42.27 MB) | MIT package; ~130 Rust crates and Skia via native library | Installed wheel LICENSE and `sboms/dxpdf.cyclonedx.json` | Distributed (planned) |
| PyInstaller bootloader | 6.22.3 (build lock) | `URV.exe` bootloader, embedded runtime hooks | GPL-2.0-or-later WITH Bootloader-exception; runtime hooks Apache-2.0 | Official COPYING.txt copied; PyInstaller docs | Distributed (build tool output) |
| Microsoft VC++ runtime | 14.51.36247.0 / 14.44.35211.0 in earlier provenance review | `VCRUNTIME140*.dll`, `MSVCP140*.dll`, etc. | Microsoft proprietary redistributable terms | No local license evidence | Distributed (planned) |

### 4.4 XML processing

| Component | Version | Purpose | License | Status |
| --- | --- | --- | --- | --- |
| Python standard library `xml.etree.ElementTree` / `xml` modules, `expat` | CPython 3.15.2; Expat 2.9.0 | eCTD backbone/index XML, Define-XML, regional XML, SPL, ICSR, STF, XFA datasets, XLSX/DOCX XML | PSF-2.0; Expat MIT notice in CPython LICENSE.txt | Distributed via CPython |
| defusedxml | 0.7.1 | Safer XML parsing on untrusted files | PSF-2.0 | Distributed (planned) |

No `lxml`, `xmlsec`, `ElementTree` backports, or other third-party XML libraries are present in manifests or imports.

### 4.5 Document viewing, conversion, and reporting libraries

| Component | Role | License | Status |
| --- | --- | --- | --- |
| Qt PDF (`PySide6_Pdf`, `Qt6Pdf.dll`, `Qt6PdfWidgets.dll`) | In-app PDF viewer, bookmarks, page rendering | LGPLv3/GPLv2/commercial (Qt PDF); embedded PDFium and third-party components need notices | Distributed (planned) |
| pypdfium2 / PDFium | PDF text/structure extraction, search, form fields, report PDF pages, comparison, identity/relevance | BSD-3-Clause OR Apache-2.0 (wrapper); PDFium BSD-3-Clause plus BUILD_LICENSES dependencies | Distributed (planned) |
| pypdf | PDF merge (Combined PDF), parsing, AcroForm/links/attachments | BSD-3-Clause | Distributed (planned) |
| mtdxpdf / dxpdf | DOCX-to-PDF rendering | MIT + native third-party dependencies | Optional runtime feature; bundled |
| openpyxl / et_xmlfile | XLSX viewing and XLSX report export | MIT / MIT | Distributed (planned) |
| olefile | OLE/EML/MSG parsing | BSD-2-Clause + PIL-derived notice | Distributed (planned) |
| Python standard library `zipfile`, `email`, `sqlite3`, `hashlib`, `ssl` | ZIP/EML/eSTAR/XPT containers, record-link SQLite database, crypto | PSF-2.0 plus incorporated OpenSSL/SQLite notices | Distributed via CPython |

### 4.6 JavaScript / web components

`dev/web-demo/` contains `index.html`, `styles.css`, `data.js`, `app.js`, and `README.md`. Inspection found:

- No third-party JavaScript or CSS libraries.
- No CDN links, web fonts, remote images, analytics, or external scripts.
- Only local stylesheet and script references.
- Fictional content authored for the demo.

It is not referenced by `urv.spec` and is not part of the Windows executable. If URV later publishes the web demo as a separate website, it is URV-authored code and is subject to the same URV source-license decision (currently no license file). It adds no third-party license obligations.

### 4.7 Fonts, icons, images, and other assets

| Asset | Evidence | License / provenance | Status |
| --- | --- | --- | --- |
| `assets/urv.svg` | Simple original vector; `RELEASE_BUILD.md` describes it as the original document/check icon | URV project asset (copyright Michael Matthews per version info) | Bundled (planned) |
| `assets/urv.ico` | Generated from `urv.svg` by `packaging/generate_icon.py`; structure tested in `test_release_build.py` | URV project asset | Bundled (planned) and embedded as exe icon |
| `assets/logo.png` | 1254x1254 PNG, 1,186,439 bytes, no PNG text metadata; no references found in source or docs | **Provenance unverified.** It will be bundled because `urv.spec` includes all `.png` files under `assets/` | Bundled (planned); origin needs confirmation or exclusion |
| `config/ectd_v4_contexts.json` | eCTD v4 context label mapping | Project configuration; whether label text is copied from ICH controlled vocabulary is not documented | Bundled (planned) |
| `docs/DMS_PROFILE_*.json` | DMS profile schema and mock profiles | Project-authored schema/mock data | Bundled (planned) |
| General document fonts | `docs/RECOVERY_R8_1_R8_2_REPORT.md`: URV bundles no general document fonts; `report_export.py` uses system Unicode font fallbacks; `dxpdf/fonts/manifest.json` has empty `fonts` list | No bundled font files | Not bundled |
| Qt embedded fonts/resources | Qt GUI includes DejaVu Fonts 2.37 (Bitstream Vera Font License) and other attributed components per Qt docs | Qt third-party notices required | Inside Qt DLLs |

### 4.8 Build and packaging dependencies (not shipped, except bootloader/hook parts)

Source: `requirements-build-win.lock`, `requirements-build-macos.lock`, PyPI metadata.

| Component | Version | Purpose | License | Shipped? | Confidence |
| --- | --- | --- | --- | --- | --- |
| PyInstaller | 6.22.3 | Freezes Python app into one-file Windows exe (and macOS prototype) | GPL-2.0-or-later WITH Bootloader-exception; runtime hooks Apache-2.0 | Bootloader and runtime hooks embedded in `URV.exe` | High (official docs + COPYING) |
| pyinstaller-hooks-contrib | 2026.9 | Community PyInstaller hooks | GPL-2.0-or-later (standard hooks); Apache-2.0 (runtime hooks) | Build-time hooks; runtime hooks may be embedded | High (wheel license) |
| altgraph | 0.17.5 | PyInstaller dependency graph library | MIT | No (build only) | Medium-high (PyPI metadata; not installed locally) |
| packaging | 26.3 | Version/packaging utilities (also PyInstaller dependency) | Apache-2.0 OR BSD-2-Clause | No (build only) | Medium-high (PyPI metadata; not installed locally) |
| pefile | 2024.8.26 | PE inspection during executable verification | MIT | No (verification tool only) | High (PyPI) |
| pywin32-ctypes | 0.2.3 | Windows helpers for PyInstaller | BSD-3-Clause | No (build only) | High (PyPI) |
| setuptools | 84.2.1 | Build environment tooling | MIT | No (build only) | High (PyPI) |
| macholib | 1.16.4 | macOS build dependency (separate macOS lock) | MIT | No (macOS prototype build only) | High (PyPI) |
| CPython | 3.15.2 x64 | Build and runtime interpreter | PSF-2.0 | Runtime binaries shipped | High |
| pip | 26.2.2 | Creates isolated build/development environments | MIT | No | High (installed metadata) |

### 4.9 Development, test, and validation dependencies (not shipped)

| Component | Version | Purpose | License | Shipped? |
| --- | --- | --- | --- | --- |
| pyflakes | 4.1.0 | Static undefined-name check in `validate_code.py` and build validation | MIT | No (spec excludes it; build verifier checks no test/dev payload) |
| Python `unittest` | stdlib (CPython 3.15.2) | Test runner | PSF-2.0 | No |
| pip | 26.2.2 | Environment management | MIT | No |

### 4.10 Optional, excluded, unused, and historical components

| Component | Status | Evidence |
| --- | --- | --- |
| mtdxpdf / dxpdf | Optional feature, but always bundled in planned Windows build | `docx_renderer.py` imports lazily; `urv.spec` hiddenimports and `build_release.py` require `dxpdf` and `dxpdf._native.pyd`; fallback to text preview if unavailable |
| ReadStat (`pyreadstat`, `_readstat`) | Excluded | `urv.spec` excludes and verifier rejects; `requirements*.lock` have no ReadStat; XPORT viewer is pure Python |
| NumPy, Narwhals, pandas, scipy, matplotlib, IPython | Excluded | `urv.spec` excludes; not in locks or imports |
| PyQt5, PyQt6, PySide2 | Excluded | `urv.spec` excludes; not installed |
| Qt QML, Quick, WebEngine, VirtualKeyboard, QtTest | Excluded | `urv.spec` excludes modules and strips QML/Quick/VirtualKeyboard binaries; verifier rejects them in a built exe; no source usage |
| `assets/logo.png` | Unused / unknown provenance | No references; bundled by assets allowlist |
| `ThirdPartyLicenses/_Tracker.xlsx` | Internal working record; excluded from packaging | `urv.spec` skips `_Tracker.xlsx`; `test_release_build.py` asserts exclusion; contains stale/contradictory rows (see gaps report) |
| `web-demo/` | Not bundled; no third-party code | `urv.spec` does not reference it |
| `Code clean up files/` | Historical records, not bundled | `urv.spec` does not reference it |
| PyMuPDF / MuPDF (`pymupdf`, `fitz`, `_mupdf.pyd`, `_extra.pyd`, `mupdfcpp64.dll`) | **Historical only; not active** | See section 14 below |

---

## 5. Per-component license verification (Phase 2)

Legend for obligation columns: "Yes" means the license normally creates the obligation; "No" means it normally does not; "Conditional" means it depends on the specific license choice or facts. This is a technical summary of license terms, not legal advice.

| Component | License and version | Multiple options? | Commercial use | Redistribution | Source disclosure | Copyright notice | License text with distribution | Attribution | Modification obligations | Patent / trademark |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CPython 3.15.2 | PSF-2.0 plus incorporated notices | No | Yes | Yes | No (not for proprietary modifications; change summary if Python itself is modified and distributed) | Yes (PSF notice) | Yes | Yes (notices) | Include brief summary of changes if modified | No patent grant; Python trademark not granted |
| PySide6 / Qt / shiboken6 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial Qt license available | Yes | Yes | Yes | Yes under LGPLv3/GPL (corresponding library source and, for LGPL combined work, relinking mechanism) | Yes | Yes (LGPLv3 + GPLv3 texts for LGPL route; plus notices) | Yes (prominent statement, copyright notice per LGPLv3 §4) | State modifications; relinking/replacement required under LGPLv3; GPL route has full copyleft | LGPLv3 includes patent terms; Qt trademarks limited; Adobe PDF trademark caution per Qt docs |
| Qt embedded third-party code (PDFium, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, Chromium code, libpsl, PSL MPL-2.0, DejaVu fonts, Mesa llvmpipe, etc.) | Mixed permissive: BSD-3-Clause, MIT, Apache-2.0, FTL, IJG, Zlib, libpng, Bitstream Vera, BSL-1.0, MPL-2.0, etc. | Some dual options | Yes | Yes | Mostly no; MPL-2.0 requires source for MPL-covered files | Yes | Yes (most require license text) | Yes | Mark modifications where required; MPL-2.0 file-level copyleft | Some patent clauses (Apache-2.0/MPL-2.0); font and trademark terms |
| pypdfium2 5.16.0 | BSD-3-Clause OR Apache-2.0; docs CC-BY-4.0 | Yes (wrapper) | Yes | Yes | No (permissive) | Yes | Yes | Yes | Mark modified Apache files if Apache option used | Apache-2.0 patent grant (if Apache option); no trademark rights |
| PDFium (pypdfium2 build) | BSD-3-Clause; dependency licenses in `BUILD_LICENSES` | No for PDFium core; dependency components vary | Yes | Yes | No | Yes | Yes | Yes | No major copyleft; preserve notices | No express patent grant in BSD |
| pypdf 7.3.1 | BSD-3-Clause | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No express patent grant |
| cryptography 51.0.1 | Apache-2.0 OR BSD-3-Clause (package); OpenSSL 4.1.1 Apache-2.0; Rust crates per SBOM | Yes (package) | Yes | Yes | Apache-2.0 requires source for modified Apache files only; no general source disclosure for unmodified use | Yes | Yes | Yes | State modifications; preserve NOTICE if present | Apache-2.0 patent grant if Apache option; export-control notes upstream |
| cffi 2.1.1 | MIT-0 | No | Yes | Yes | No | No (MIT-0 omits attribution requirement) | No (MIT-0) | No (MIT-0) | Preserve any third-party notices included in files | No |
| pycparser 3.12 | BSD-3-Clause | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No express patent grant; no endorsement rights |
| openpyxl 3.1.5 | MIT | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No |
| et_xmlfile 2.0.0 | MIT; Python-derived notice | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No |
| defusedxml 0.7.1 | PSF-2.0 | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No patent grant; trademark not granted |
| olefile 0.47 | BSD-2-Clause plus PIL-derived permission notice | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No endorsement rights; no express patent grant |
| mtdxpdf 0.4.0 | MIT | No | Yes | Yes | No | Yes | Yes | Yes | Preserve notices | No |
| mtdxpdf native dependencies (Skia, ~130 Rust crates) | MIT, Apache-2.0, BSD-3-Clause, Zlib, Unicode-3.0, LLVM-exception, Unlicense, ISC, 0BSD, etc. (per SBOM) | Many dual options | Yes | Yes | No (all permissive per SBOM; verify Skia C++ contents) | Yes | Yes | Yes | Preserve notices; Apache NOTICE if present | Apache-2.0 patent grant for Apache-option components |
| OpenSSL 3.5.9 (CPython) | Apache-2.0 | No | Yes | Yes | Modified files only | Yes | Yes | Yes | State modifications; preserve NOTICE if present | Patent grant; export controls; trademark |
| SQLite 3.53.4 | Public domain (deliverable code); optional warranty purchase | No | Yes | Yes | No | No | No | No | No | No |
| PyInstaller 6.22.3 (bootloader/hooks) | GPL-2.0-or-later WITH Bootloader-exception; runtime hooks Apache-2.0 | No | Yes | Yes | GPL applies to PyInstaller source itself; exception allows any license for built bundles | Yes for PyInstaller source; official docs state no license/credit needed for built bundles | COPYING included (conservative) | Not required by official docs for built bundles; included | Modifications to PyInstaller files remain GPL; mark Apache modifications | GPL patent terms for PyInstaller itself; exception permits proprietary bundle |
| pyinstaller-hooks-contrib 2026.9 | GPL-2.0-or-later (standard hooks) / Apache-2.0 (runtime hooks) | No | Yes | Yes | Standard hooks are build-time; runtime hooks Apache-2.0 | Yes if runtime hooks embedded | License file included | Apache notices for runtime hooks | Mark Apache modifications | Build-time GPL compatibility (not embedded in output except runtime hooks) |
| Build-only tools (altgraph, packaging, pefile, pywin32-ctypes, setuptools, macholib, pip, pyflakes) | MIT, Apache-2.0 OR BSD-2-Clause, MIT, BSD-3-Clause, MIT, MIT, MIT, MIT | packaging has dual option | Yes | Yes | No | Yes | Not shipped | Not shipped | Preserve notices only if redistributed | Minimal |
| Microsoft VC++ runtime DLLs | Microsoft Visual C++ redistributable terms (proprietary) | No | Yes, subject to Microsoft terms | Yes, subject to Microsoft redistributable license | No | Microsoft terms | Microsoft terms | Microsoft terms | Follow Microsoft redistribution terms | Microsoft license terms; no patent grant | 
| CPython incorporated libs (Expat, libffi, bzip2, zlib-ng, liblzma, mpdecimal, Zstandard, Unicode) | MIT/BSD-style/zlib/bzip2/Unicode per CPython LICENSE.txt | No | Yes | Yes | No | Yes | Yes (CPython LICENSE.txt) | Yes | Preserve notices | Minimal |

Additional notes:

- **LGPLv3 combined-work route (Qt).** Qt's LGPLv3 terms allow URV's own code to stay under a different license if URV meets the combined-work conditions. Those conditions include prominent notices, the LGPLv3 and GPLv3 texts, a relinking/replacement mechanism, and either library source delivery or a written offer under URV's control. Qt's FAQ states that a link to Qt's own source is not sufficient as the offer. The one-file PyInstaller model extracts Qt DLLs at runtime and does not give users a practical way to replace a Qt DLL and run the app. Relinking facts are technical; whether a specific package satisfies LGPLv3 §4(d) is a legal question.
- **GPL route.** If URV is released as an open-source GPLv3-compatible work, recipients receive the complete source, which removes most relinking and source-offer friction. Notice, license-text, and third-party notice duties remain. GPL-only Qt modules must stay excluded unless URV is itself GPLv3-compatible.
- **Apache-2.0 notices.** OpenSSL and cryptography use Apache-2.0 (or Apache option). Apache-2.0 §4 requires a copy of the license and retention of attribution/NOTICE content where present. The repository has OpenSSL `LICENSE.txt` (3.5.9), and cryptography's `LICENSE.APACHE`; no separate NOTICE file was found for either copy.
- **MPL-2.0 inside Qt Network.** The Public Suffix List data is MPL-2.0. If the built Qt6Network.dll contains it, MPL-2.0 §3.2 requires making the source of MPL-covered files available and informing recipients how to obtain it. No MPL-2.0 text or PSL notice is in `ThirdPartyLicenses/`.
- **Patent/trademark.** BSD/MIT-style licenses contain no express patent grant. Apache-2.0 contains a patent grant and patent-litigation termination. LGPLv3 includes patent terms and anti-tivoization language. Qt's documentation notes a trademark caution for Adobe PDF marks; this is a trademark issue, not a copyright license issue.

---

## 6. Dependency graph

```
URV (desktop_app.py)
├── PySide6_Essentials 6.12.0
│   └── shiboken6 6.12.0
├── PySide6_Pdf 6.12.0.140
│   └── PySide6_Essentials 6.12.0
├── pypdfium2 5.16.0
│   └── (bundled pypdfium2_raw/pdfium.dll; no Python deps)
├── pypdf 7.3.1 [crypto extra]
│   └── cryptography 51.0.1
│       └── cffi 2.1.1
│           └── pycparser 3.12
├── openpyxl 3.1.5
│   └── et-xmlfile 2.0.0
├── defusedxml 0.7.1
├── olefile 0.47
└── mtdxpdf 0.4.0 (imports as dxpdf)
    └── bundled dxpdf/_native.pyd (Rust crates + Skia)

CPython 3.15.2 stdlib (PSF-2.0):
  xml.etree.ElementTree + pyexpat (Expat), zipfile, email, sqlite3 (SQLite),
  hashlib/ssl (OpenSSL), ctypes (libffi), decimal (mpdecimal), lzma, bz2,
  zlib-ng, zstandard, uuid, unicodedata, etc.

Build environment (not shipped):
  PyInstaller 6.22.3 -> altgraph, packaging, pefile, pywin32-ctypes,
  pyinstaller-hooks-contrib 2026.9, setuptools
```

---

## 7. PyMuPDF / MuPDF investigation (Phase 3)

Question: Does PyMuPDF or any associated binary remain in active dependencies, source imports, build configurations, packaged executables, or distribution directories?

| Location | Finding | Evidence |
| --- | --- | --- |
| Requirements and locks | Not present | `requirements.txt`, `requirements-win.lock`, `requirements-build-win.lock`, `requirements-build-macos.lock` contain no `pymupdf`, `fitz`, or `mupdf` entry |
| Installed packages | Not installed | `dev/.venv/Lib/site-packages` has no `pymupdf` package or `fitz` module |
| Source imports | None | No production or test module imports `pymupdf` or `fitz`; PDF stack uses PySide6 Qt PDF, pypdfium2, pypdf, and mtdxpdf |
| Packaging config | None | `urv.spec`, `urv_macos.spec`, `packaging/build_release.py`, `packaging/build_macos.py` have no PyMuPDF references. `packaging/build_release.py` `REQUIRED_RESOURCES` and verifier expect `pypdfium2_raw/pdfium.dll`, not MuPDF |
| Static check guard | Guard only | `static_checks.py` lines 268-278 scan packaging/dependency files for `fitz|pymupdf` and fail if found. This is a defensive check, not an active dependency |
| Packaged executables | None exist | No `.exe` in the workspace; no `dist/` or `build/` output. Beta 0.4.2 was not built per repository docs |
| Distribution directories | None exist | No `URV builds/`, release archive, or distribution folder present; those paths are gitignored |
| Historical records | Present, historical only | `Code clean up files/URV-runtime-provenance.md` and `docs/ALPHA_0_2_PACKAGING_INVENTORY.md` describe an older Alpha executable that contained PyMuPDF/MuPDF 1.28.2 under AGPL-3.0/commercial terms. `docs/RECOVERY_BASELINE_R0.md`, `docs/RECOVERY_PLAN_R1_R8.md`, and `docs/RELEASE_NOTES_BETA_0.4.md` record the removal. `ThirdPartyLicenses/_Tracker.xlsx` still has a stale "PyMuPDF | Ongoing" row |
| Git history | Historical commits | Commits `a0cf882` (PyMuPDF removal recovery) and earlier history reference PyMuPDF in tracked files; HEAD `13bcadd` tracked files contain only the `static_checks.py` guard |

Conclusion: PyMuPDF/MuPDF is not an active dependency, import, build input, or artifact in the current repository. The only references are historical documentation, the internal tracker workbook (excluded from packaging), and the static-check guard. The earlier Alpha executable that contained PyMuPDF is not present in the workspace and must not be distributed; its AGPL/commercial issue remains documented in the historical provenance review.

---

## 8. Runtime downloads and dynamically loaded components

- No code was found that downloads, installs, or updates third-party components at runtime. No `urllib.request`, `urlopen`, `requests`, `QNetworkAccessManager`, or update-client pattern appears in production source.
- Qt Network (`Qt6Network.dll`) is bundled because Qt PDF requires it. The application uses `QProcess` for local workers, not network downloads.
- User-configured DMS connectors can make network requests to user-supplied endpoints. Loopback mock URLs exist for development tests (`127.0.0.1` ports 8093, 8094, 8096). This is feature behavior, not a software download mechanism.
- Qt plugins and libraries are loaded from the PyInstaller extraction directory (`_MEI*`) at runtime. They are bundled, not downloaded.
- `QSettings` and temporary JSON files store user data; no dynamic component loading from user data was found.

---

## 9. Current Windows packaging and distribution compliance review (Phase 4)

### 9.1 What the current build produces

From `packaging/build_release.py` and `urv.spec`:

- `dist/URV.exe` — a single-file, windowed PyInstaller executable (`console=False`, `upx=False`).
- `build/release/` metadata: `components.json` (all packages in the build venv, not only shipped packages), `bundled-resources.json` (planned resource/binary/module names), `URV.exe.sha256`, `signature-status.txt`.
- No `THIRD-PARTY-NOTICES` folder, no `THIRD_PARTY_LICENSES.txt`, no `README.txt`, and no release archive are produced by the build script.
- `docs/RELEASE_BUILD.md` describes a "Recommended distribution archive after approval" with `README.txt`, `THIRD-PARTY-NOTICES/`, and `release-manifest/`. No script creates this archive.

### 9.2 License and notice materials that would be inside `URV.exe`

`urv.spec` collects:

1. `ThirdPartyLicenses/**` (66 recipient files plus README) under `ThirdPartyLicenses/` inside the exe archive. It excludes `.gitkeep`, `_Tracker.xlsx`, and dot-files.
2. Per-package license files from installed distributions under `licenses/<package>/...` for PySide6_Essentials, PySide6_Pdf, shiboken6, pypdfium2, pypdf, cryptography, cffi, pycparser, openpyxl, et-xmlfile, defusedxml, olefile, and mtdxpdf.
3. `urv.spec` does not collect `cryptography` SBOMs (`sboms/`), `mtdxpdf` SBOM (`sboms/`), or any Qt SBOM.

### 9.3 Recipient access to notices

- The license files are inside the one-file executable archive. A recipient gets only `URV.exe` unless a separate notice folder is shipped. The one-file bootloader extracts files to a temporary `_MEI*` directory while running and normally removes them at exit.
- The About dialog says: "Third-party software notices available in the release package." The Help > Third-Party Software dialog lists 15 component names (Python, PyInstaller, PySide6/Qt/shiboken6, OpenSSL, SQLite, pypdfium2/PDFium, pypdf, cryptography, cffi, pycparser, openpyxl, et_xmlfile, defusedxml, olefile, mtdxpdf) and says "See the ThirdPartyLicenses folder or bundled notice materials for license and attribution information." It does not display license texts or copyright notices.
- No recipient-facing `README.txt` or `THIRD-PARTY-NOTICES` file currently exists outside the executable.
- **Assessment:** notice materials are planned for inclusion inside the executable archive, but there is no accessible recipient-facing notice file/folder in the distribution output. This is a confirmed packaging gap for notice-based licenses and LGPLv3 §4.

### 9.4 What is included vs. missing

| Item | Present in source/planned bundle? | Evidence |
| --- | --- | --- |
| Full texts for CPython, OpenSSL 3.5.9, SQLite provenance note, PyInstaller/hooks-contrib, Qt LGPLv3/GPLv2/GPLv3, PySide6 commercial reference notices, pypdfium2 full wheel license set, pypdf, cryptography, cffi, pycparser, openpyxl, et_xmlfile, defusedxml, olefile, mtdxpdf MIT | Yes (source folder + spec) | `ThirdPartyLicenses/` file list; `README.txt` |
| Qt third-party notices (embedded in QtCore/Gui/Widgets/Network/Svg/ImageFormats/PDF: PDFium snapshot, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, AGG, Chromium, lcms, fast_float, DejaVu fonts, libpsl, Public Suffix List MPL-2.0, Mesa llvmpipe) | No | `ThirdPartyLicenses/` has only pypdfium2's build licenses; no Qt-specific third-party notice set; PySide6 wheels ship only `LicenseRef-Qt-Commercial.txt` |
| Qt corresponding source or written offer; relinking/replacement mechanism | No | No source offer, no Qt source archive, no relink instructions; one-file exe design |
| mtdxpdf native third-party notices (Skia, Rust crates) | No (SBOM exists in installed wheel, not copied) | `mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json` (130 components); `ThirdPartyLicenses/mtdxpdf/` has only MIT LICENSE and fonts README |
| cryptography native notices (OpenSSL 4.1.1 static, 40 Rust crates) | Partial (Apache-2.0 / BSD texts only; SBOMs not copied) | `cryptography-51.0.1.dist-info/licenses/` and `sboms/` |
| Microsoft VC++ runtime redistributable terms/evidence | No | `README.txt` item 16; no license file |
| OpenSSL 3.5.9 exact build/NOTICE verification; OpenSSL 4.1.1 provenance | Partial | `ThirdPartyLicenses/OpenSSL/LICENSE.txt`; `README.txt` marks unresolved |
| Recipient-facing release-level notices file/folder | No | No script generates it; no artifact exists |
| Full component copyright/attribution statements | Partial | Some package license files contain copyrights; Qt copyright notice and LGPLv3 §4(a)/(c) statements are not in the UI or a release notice file |
| SBOM for the built executable | No | `components.json` lists build-environment packages; not a standardized SBOM for the artifact |

### 9.5 Assessment of three distribution models

These are possible models, not decided business choices.

| Obligation | 1. Free application (no charge; source not necessarily published) | 2. Commercially licensed application (paid; proprietary) | 3. Open-source application (for example GPLv3-compatible) |
| --- | --- | --- | --- |
| Permissive license notices (MIT, BSD, Apache-2.0, PSF, etc.) | Required | Required | Required |
| Reproduce license texts for permissive components | Required | Required | Required |
| PyInstaller bootloader exception | Satisfied if unmodified PyInstaller and dependency licenses are met | Same | Same |
| Qt/PySide6 | LGPLv3 route requires notices, LGPLv3+GPLv3 texts, source offer or source delivery, relinking mechanism; or buy commercial Qt license | Same as free/proprietary; commercial Qt license removes LGPL relinking/source-offer burden for Qt modules but Qt PDF's embedded PDFium/third-party notices still apply | If URV is GPLv3-compatible and full source is published, recipients get source and relinking ability; notices, license texts, and third-party notices still required |
| Qt GPL-only modules (Virtual Keyboard etc.) | Must stay excluded | Must stay excluded under LGPL route; allowed if commercial license covers them | Allowed if app is GPLv3-compatible (still excluded today for other reasons) |
| URV source disclosure | Not required for URV's own code if LGPLv3 combined-work conditions are met, but Qt library source or offer is required; URV code needed for relinking if no other mechanism | Not required for URV's code with commercial Qt license or compliant LGPL route; LGPL route needs relinking-capable form of URV code or packaging | Required under the chosen open-source license |
| mtdxpdf/Skia/Rust notices | Required | Required | Required |
| cryptography/OpenSSL notices | Required | Required | Required |
| Microsoft VC++ runtime terms | Must be verified | Must be verified | Must be verified |
| URV own license/EULA | Need terms (free license or EULA) | Need EULA | Need open-source license (e.g., GPLv3) |
| Patent/trademark notes | Review PDF/Adobe and Qt trademark guidance | Same | Same |

Obligations that stay the same in all three models:

- Identify and ship notices/license texts for all permissive and native third-party components.
- Keep Qt GPL-only modules out unless the model and Qt license allow them.
- Resolve mtdxpdf, cryptography, Qt third-party, and VC++ runtime notices/entitlements.
- Verify the exact built artifact (license files, no PyMuPDF/ReadStat, no development payload).
- Provide recipient-facing notices; do not rely only on files hidden inside the one-file exe.
- Keep PyMuPDF out.

Obligations that depend on the model:

- Whether URV must publish its own source (open-source model: yes; proprietary models: generally no, subject to LGPL relinking conditions).
- Whether Qt is used under LGPLv3 with source offer/relinking, or under a paid commercial Qt license.
- Whether URV's own code can be GPL-incompatible.
- Whether GPL-only Qt modules could ever be used.

---

## 10. Verification limits and unresolved questions

1. **No built artifact.** No `URV.exe`, release archive, `build/` directory, or `URV builds/` directory exists in the workspace. Package contents, Qt plugin/DLL selection, native binary versions, and license file inclusion in a real executable are unverified. Historical Alpha provenance documents a different build that contained PyMuPDF and must not be used as current evidence.
2. **License texts fetched from upstream vs. installed wheels.** Qt GNU texts, OpenSSL 3.5.9, and PyInstaller 6.22.3 licenses were fetched from official tags per `ThirdPartyLicenses/README.txt`; hashes are recorded there. This audit did not re-download them. Installed wheel copies were inspected locally.
3. **Exact native dependency contents cannot be proven by package metadata alone.** Qt's DLLs, `dxpdf/_native.pyd`, and `cryptography/_rust.pyd` contain statically linked code. The SBOMs in the cryptography and mtdxpdf wheels list Rust crates (and OpenSSL for cryptography), but they do not include full license texts, copyright notices, or, for mtdxpdf, evidence that the SBOM covers every Skia C++ third-party component. Binary-level dependency analysis is still needed.
4. **Legal interpretation.** LGPLv3 combined-work compliance for a one-file PyInstaller executable, the scope of "Corresponding Application Code", MPL-2.0 source availability for PSL data inside Qt Network, and whether a written source offer is sufficient are legal questions. This report gives technical facts, not legal conclusions.
5. **Microsoft VC++ redistribution entitlement.** No local Microsoft license terms or entitlement evidence exist. Verification of the exact DLL versions and distribution rights is outstanding.
6. **Asset provenance.** `assets/logo.png` and the origin of `config/ectd_v4_contexts.json` labels are undocumented.
7. **OpenSSL 3.5.9 vs. 4.1.1.** The repository has the OpenSSL 3.5.9 license text for the Python runtime copy. The cryptography wheel statically links OpenSSL 4.1.1 (per installed `sboms/sbom.json`). Apache-2.0 text is the same, but provenance and NOTICE content for the 4.1.1 copy are not recorded.
8. **CPython incorporated library versions.** CPython LICENSE.txt contains notices, but exact versions of libffi, bzip2, zlib-ng, liblzma, mpdecimal, Zstandard, and Unicode data in the final built runtime are not independently verified.

---

## 11. Authoritative sources consulted

- Qt 6.12 licensing: https://doc.qt.io/qt-6/licensing.html
- Qt 6.12 third-party code list: https://doc.qt.io/qt-6/licenses-used-in-qt.html
- Qt PDF licensing: https://doc.qt.io/qtpdf/qtpdf-licensing.html
- Qt LGPL obligations: https://www.qt.io/faq/qt-open-source-licensing and https://www.qt.io/licensing/open-source-lgpl-obligations
- Qt PDF/trademark note: https://doc.qt.io/qt-6/pdf-licensing.html
- PySide6 6.12.0 PyPI license: https://pypi.org/project/PySide6/6.12.0
- PyInstaller license and COPYING: https://pyinstaller.org/en/stable/license.html and https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt
- cryptography installation and wheel SBOM: https://cryptography.io/en/latest/installation.html; installed `cryptography-51.0.1.dist-info/sboms/`
- mtdxpdf: https://pypi.org/project/mtdxpdf; installed `mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json`; https://crates.io/crates/dxpdf
- PyPI metadata for pefile, pywin32-ctypes, macholib, altgraph, packaging, setuptools, pyflakes
- SQLite copyright: https://www.sqlite.org/copyright.html
- OpenSSL 3.5.9 LICENSE: https://raw.githubusercontent.com/openssl/openssl/openssl-3.5.9/LICENSE.txt (per `ThirdPartyLicenses/README.txt`)
- Local evidence: `requirements*.txt`/`*.lock`, `urv.spec`, `packaging/*.py`, `ThirdPartyLicenses/**`, `dev/.venv/**/METADATA|RECORD|licenses|sboms`, `docs/RELEASE_BUILD.md`, `docs/RECOVERY_R8_1_R8_2_REPORT.md`, `Code clean up files/URV-runtime-provenance.md`.

---

## Appendix A: `ThirdPartyLicenses/` recipient inventory (66 files plus README)

- `README.txt` — recipient-facing inventory and open blockers.
- `Python/LICENSE.txt`
- `OpenSSL/LICENSE.txt`
- `SQLite/NOTICE.txt`
- `PyInstaller/COPYING.txt`, `PyInstaller/hooks-contrib-LICENSE.txt`
- `Qt/LGPL-3.0-only.txt`, `Qt/GPL-2.0-only.txt`, `Qt/GPL-3.0-only.txt`, `Qt/PySide6_Essentials/LicenseRef-Qt-Commercial.txt`, `Qt/PySide6_Pdf/LicenseRef-Qt-Commercial.txt`, `Qt/shiboken6/LicenseRef-Qt-Commercial.txt`
- `pypdfium2/LICENSES/{BSD-3-Clause,Apache-2.0,CC-BY-4.0}.txt` and 34 files under `pypdfium2/BUILD_LICENSES/**`
- `pypdf/LICENSE`
- `cryptography/LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD`
- `cffi/LICENSE`
- `pycparser/LICENSE`
- `openpyxl/LICENCE.rst`
- `et_xmlfile/LICENCE.rst`, `LICENCE.python`, `AUTHORS.txt`
- `defusedxml/LICENSE`
- `olefile/olefile-0.47.dist-info/LICENSE.txt`, `olefile/olefile/LICENSE.txt`, `olefile/olefile/doc/License.html`, `olefile/olefile/doc/License.md`
- `mtdxpdf/LICENSE`, `mtdxpdf/fonts/README.md`

Excluded internal files: `ThirdPartyLicenses/_Tracker.xlsx`, `.gitkeep` placeholders.

## Appendix B: Package license files collected by `urv.spec` under `licenses/`

`urv.spec` copies metadata-declared and recognized license/notice files from the installed distributions of: PySide6_Essentials, PySide6_Pdf, shiboken6, pypdfium2, pypdf, cryptography, cffi, pycparser, openpyxl, et-xmlfile, defusedxml, olefile, mtdxpdf. It does not copy `sboms/` directories from cryptography or mtdxpdf, and installed PySide6 packages contain no third-party notice files beyond `LicenseRef-Qt-Commercial.txt`.

---

## 12. Remediation implementation update (2026-12-28, F-02 to F-06)

This section records the authorized source-side implementation pass. The audit text above is a pre-remediation snapshot: recipient materials grew from 66 files to 319 files (excluding `_Tracker.xlsx` and `.gitkeep`), and the cryptography/mtdxpdf SBOMs and Qt third-party attributions are now present under `ThirdPartyLicenses/`. No dependencies, locks, `urv.spec`, application functionality, or URV licensing model changed; no commit or push was made. No `URV.exe` or release archive exists, so no artifact statement below is verified against a built executable.

| Finding | Final status | Summary |
| --- | --- | --- |
| F-02 | PARTIALLY RESOLVED | 55 Qt third-party attributions plus MPL-2.0/LGPL/shipped-inventory records added; Qt PDF and opengl32sw/Mesa/LLVM pages remain 6.12.1-labeled docs; built Qt file matching and F-01/F-07/D-4 review open |
| F-03 | PARTIALLY RESOLVED | mtdxpdf SBOM, 130 Rust component license sets, and Skia license plus 9 third-party notices added; fork-maintainer confirmation of exact Skia build contents and artifact check open |
| F-04 | PARTIALLY RESOLVED | cryptography SBOMs, OpenSSL 4.1.1 license and NOTICE check, and 40 Rust component license sets added; `self_cell` Apache-2.0 choice documented; artifact/legal review open |
| F-05 | PARTIALLY RESOLVED | 22 expected DLLs inventoried with versions/hashes/signers; Microsoft terms review in `Microsoft/MSVC-RUNTIME.md`; Visual Studio entitlement, Qt-signed copy review, built-artifact DLL set open |
| F-06 | PARTIALLY RESOLVED | `packaging/notice_package.py` assembles/verifies `THIRD-PARTY-NOTICES/` and is integrated in `build_release.py`; 255 components, 321 files, 319 mirror files verified source-side; real executable build not run |

### F-02 — Qt third-party licensing

- **Original issue:** Qt 6.12.0 third-party copyright notices and license texts were absent from recipient materials; PySide6 wheels contain only `LicenseRef-Qt-Commercial.txt` and no SBOM.
- **Corrective action taken:** Generated 44 entries from exact Qt 6.12.0 tags (`qtbase`, `qtimageformats`) with copyright/license texts; added 9 Qt PDF entries and 2 `opengl32sw.dll` entries (Mesa llvmpipe, LLVM) from Qt 6.12 online attribution pages; excluded 6 documented non-Windows components with reasons; wrote MPL-2.0 source statement, separate LGPLvf3 obligations list, expected bundle inventory, and `components.json`; updated README/required paths/notice package.
- **Files created or modified:** `ThirdPartyLicenses/Qt/third-party/` (README.md, components.json, MPL-2.0-SOURCE-STATEMENT.md, LGPL-OBLIGATIONS.md, SHIPPED-INVENTORY.md, 55 attribution files); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** `components.json` records module/version/license/raw source/hash; tag data reflects Qt 6.12.0 versions rather than newer 6.12.1 docs (libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2, TinyCBOR 7.0, MD4C 0.5.3); Qt PDF libpng page 404 handled with qtbase v6.12.0 notice and note; Qt Svg/Widgets/PDF Widgets have no third-party entries in the official list.
- **Tests performed:** `static_checks.py` PASS; third-party material and spec selection tests pass; notice-package assembly/verification passes; no compiled Qt artifact.
- **Remaining obligations:** Qt 6.12.0 SBOM for Qt PDF and `opengl32sw.dll`; actual built Qt file matching (F-08); LGPLv3 compliance (F-01); licensing model/Qt route (F-07); MPL-2.0 counsel review (D-4).
- **Final status:** PARTIALLY RESOLVED.

### F-03 — mtdxpdf native third-party notices

- **Original issue:** mtdxpdf 0.4.0 SBOM was not preserved; notices for Skia and about 130 Rust crates were missing.
- **Corrective action taken:** Preserved the SBOM; mapped all 130 declared components to selected license texts and copyright/author records (docs.rs crate archives; project repository texts where archives omitted files); documented the selection rule and the `brotli-decompressor` BSD-3-Clause choice; included Skia BSD-3 and DEPS-pinned third-party notices for FreeType, HarfBuzz, ICU, Expat, libjpeg-turbo, libpng, zlib, Wuffs; updated README/required paths/notice package/tracker.
- **Files created or modified:** `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`; `ThirdPartyLicenses/mtdxpdf/third-party/` (README.md, components.json, 130 license sets, skia/NOTICE.md, skia/LICENSE.txt, 9 skia/licenses files); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `ThirdPartyLicenses/_Tracker.xlsx`.
- **Supporting evidence:** SBOM SHA-256 `8cba424927a72ca8120804be428ad5f0d405d7f27824206dade5adacd2850e7b` (130 components); selected licenses 119 MIT, 4 BSD-3-Clause, 2 Apache-2.0, 1 BSD-3-Clause AND MIT, 1 Zlib, 1 ISC, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0; `skia-bindings` metadata `m145-0.92.0` and rust-skia commit `319323662b1685a112f5459850463271d984b156`; mtdxpdf 0.4.0 source (sdist; PyPI owner MtRick / github.com/mtt-mtt/dxpdf-mt commit 68fef23c0f564418c67805281ede7d3189f39bb4; SHA-256 961878866e6c1b905d896903200b77fb1c5fee25e749f925768949ca9f496068) declares skia-safe features `embed-freetype`, `textlayout`, `svg`, and `gl` on Windows (plus defaults); `_native.pyd` strings corroborate libraries; missing build information and the corrected fork contact are recorded in `skia/NOTICE.md`.
- **Tests performed:** Notice package includes 130 Rust and 9 Skia components with non-empty notices; static checks and release tests pass; no built artifact.
- **Remaining obligations:** Fork-maintainer confirmation (mtt-mtt/dxpdf-mt) of exact Skia build/prebuilt contents and any additional Skia components (upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork, not theirs; request to the fork maintainer not yet sent); built-artifact verification (F-08); legal review.
- **Final status:** PARTIALLY RESOLVED.

### F-04 — cryptography native dependency notices

- **Original issue:** cryptography wheel SBOMs were not collected; notices for statically linked OpenSSL 4.1.1 and 40 Rust crates were missing; OpenSSL provenance/NOTICE status was unrecorded.
- **Corrective action taken:** Copied both wheel SBOMs; recorded OpenSSL 4.1.1 source URL/SHA-256/build flags; included `openssl/LICENSE.txt` and recorded the HTTP 404 NOTICE check; mapped all 40 components to license texts and copyright/author records; documented `self_cell` 1.3.0 selecting Apache-2.0; noted seven workspace crates use the project `LICENSE.APACHE`; updated README/required paths/notice package.
- **Files created or modified:** `ThirdPartyLicenses/cryptography/sboms/{sbom.json,cryptography-rust.cyclonedx.json}`; `ThirdPartyLicenses/cryptography/third-party/` (README.md, components.json, openssl/LICENSE.txt, 40 license sets); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** OpenSSL source SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`, flags `no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit`, win64; Rust SBOM SHA-256 `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079` (40 components); selected licenses 27 MIT, 9 Apache-2.0, 2 BSD-3-Clause, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0; OpenSSL LICENSE.txt SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`; separate from CPython OpenSSL 3.5.9.
- **Tests performed:** Notice package includes both SBOMs, OpenSSL license, and 40 Rust components; static checks and release tests pass; no built artifact.
- **Remaining obligations:** Built-artifact verification of `_rust.pyd` (F-08); legal review of notices and any crate/OpenSSL NOTICE obligations (D-7).
- **Final status:** PARTIALLY RESOLVED.

### F-05 — Microsoft Visual C++ runtime

- **Original issue:** No local inventory, terms review, or entitlement record; tracker and README contradicted each other.
- **Corrective action taken:** Inventoried the 20 wheel DLLs (10 PySide6 + 10 shiboken6) with version, Authenticode status, signer, and SHA-256, plus 2 PythonCore DLLs from prior provenance; reviewed Microsoft Visual Studio 2022 redistributable and C++ redistribution pages; documented `VC\redist` permissions, `debug_nonredist` exclusion, licensed-Visual-Studio-user limitation, app-local vs. central deployment, signing split, missing local REDIST comparison, and version differences; updated README item 16 and tracker row.
- **Files created or modified:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** `MSVC-RUNTIME.md` has 20 hashed wheel rows plus the 2 PythonCore rows, Microsoft URL citations and quoted terms, comparison table, and open items; all wheel DLLs are 14.44.35211.0 except `vcamp140`/`vcomp140` 14.24.28127.4; PythonCore copies are 14.51.36247.0; no `debug_nonredist` files.
- **Tests performed:** Static checks and release tests confirm presence, required-path inclusion, and notice-package inclusion; no built executable.
- **Remaining obligations:** Licensed Visual Studio entitlement confirmation (D-5); legal review of Qt-signed copies against unmodified-file terms; built-artifact DLL set verification (F-08); mixed-version decision.
- **Final status:** PARTIALLY RESOLVED.

### F-06 — Recipient notice package

- **Original issue:** Build produced only `URV.exe` and metadata; no `THIRD-PARTY-NOTICES/` folder or index; notices hidden inside the one-file executable.
- **Corrective action taken:** Added `packaging/notice_package.py` (`assemble_notice_package`, `verify_notice_package`, CLI), deterministic assembly of `dist/THIRD-PARTY-NOTICES/` with README.md, THIRD-PARTY-LICENSES.md, licenses/, manifest.json (schema `urv-third-party-notices/1`), integrated into `build_release.build()` and `--verify-notice-package`, extended required third-party paths, updated About/Help dialogs and tests, and documented in `docs/RELEASE_BUILD.md`.
- **Files created or modified:** `packaging/notice_package.py` (new); `packaging/build_release.py`; `desktop_app.py`; `test_document_viewer_dock.py`; `test_release_build.py`; `static_checks.py`; `docs/RELEASE_BUILD.md`; `ThirdPartyLicenses/README.txt`.
- **Supporting evidence:** 255 components (13 runtime packages, 8 runtime/infrastructure, 55 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust); 321 hashed files; 319 mirrored license files; deterministic re-assembly byte-identical; verification checks manifest/schema/hashes, extra/internal files, unique components, notice existence, runtime-lock and build-metadata match, exclusions, mandatory notices, mirror equality; unresolved obligations F-01 to F-07 listed in manifest/README and not presented as satisfied.
- **Tests performed:** `static_checks.py` PASS (204 Python files, 54 required materials); four new notice-package tests and existing spec/license tests pass; About/Help tests pass; source-side `release_smoke` passes (15 checks including Qt startup, PDF viewing, DOCX conversion). No isolated executable build was possible in this environment; build-time assembly has not run against a real executable.
- **Remaining obligations:** Run isolated build; confirm `dist/THIRD-PARTY-NOTICES/` next to real `URV.exe`; compare built file inventory to manifest; record signed-artifact evidence (F-08); add recipient archive README if an archive is assembled.
- **Final status:** PARTIALLY RESOLVED.

**Other items touched:** F-11 partially corrected (README counts/statuses; `BUILD_LICENSES` 40 to 34); F-15 partially corrected (tracker rows updated; still excluded); F-19 partially addressed (assembly/verification added; no standardized artifact SBOM). F-01, F-07, F-08, F-09, F-10, F-12, F-13, F-14, F-16, F-17, F-18 remain open or unmodified. The audit conclusion remains **NOT CLEARED for public distribution**.

---

## 13. Owner licensing decision update (2026-12-29, F-07)

The owner selected open source. URV's own licence is now GPL-3.0-or-later: root `LICENSE` contains the GNU GPL version 3 text, root `README.md` has the standard notice, copyright line, and SPDX identifier, and `docs/DECISIONS.md` records the decision. The internal tracker, `ThirdPartyLicenses/README.txt`, the Qt licence-catalogue status text, and the notice package status now reflect it. No dependencies, lock files, `urv.spec`, application functionality, packaging layout, or built artifact changed; no commit or push was made.

| Finding | Status | Basis |
| --- | --- | --- |
| F-07 | PARTIALLY RESOLVED | Owner decision and licence files are in place. Technical licence-compatibility inventory and publication readiness are complete; Public source publication is complete (GitHub repository public at `1130ed6`); D-3 counsel review remains pending; a licence file alone does not close the finding. |
| F-01 | Open | The open-source route is selected, but Qt/PySide6 source and build materials, prominent licence statements, and the relinking/source-availability approach are not complete. |

Sections 12's statements that the F-07 licensing decision is pending are superseded by this section; F-02 to F-06 remain PARTIALLY RESOLVED. The audit status remains **NOT CLEARED for public distribution**. At the time of this section no built executable existed; section 14 records the later unsigned candidate and its open checks. This is not legal advice.

---

## 14. Candidate build and artifact inspection update (2026-12-29, F-08)

An unsigned Beta 0.4.2 evaluation candidate was built from commit `149e692` with the isolated hash-locked pipeline: `C:\URV-builds\candidate-001\dist\URV.exe` (78,268,468 bytes, SHA-256 `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`, FileVersion/ProductVersion `0.4.2`, signature `NotSigned`). The build passed `pip check`, `validate_code.py`, PyInstaller packaging, the source executable verifier, and notice-package verification (255 components, 321 files, 319 mirrored licence files). The executable was not run. Full evidence is in [CANDIDATE_001_ARTIFACT_INSPECTION.md](CANDIDATE_001_ARTIFACT_INSPECTION.md).

**F-08 — built-artifact verification: PARTIALLY RESOLVED.** Static inspection of the executable and notice package is recorded; signing and clean-environment rebuild checks completed 2026-12-30; the owner directed that the clean-machine test is finished (the packaged `--release-smoke` was not run and was accepted as not required); the UNKNOWN / not-tested manual items remain open; the final artifact/notice comparison, security scans, and signed archive were completed on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`).

### Inspection results

- **PE and archive:** AMD64, GUI subsystem 2, icon/version resources, version `0.4.2`; executable SHA-256 matches build metadata. The archive has 592 entries, 631 PYZ modules plus root `struct`, all 384 resources, 76 binaries, 503 data entries, and 632 modules from `bundled-resources.json`; the source executable verifier passes. No PyMuPDF/MuPDF, ReadStat/`pyreadstat`, PyQt5/PyQt6/PySide2, QML/Quick/WebEngine/VirtualKeyboard/QtTest, NumPy, Narwhals, pandas, SciPy, Matplotlib, tkinter, pytest, IPython, unittest, doctest, pip, setuptools, wheel, PyInstaller modules, test files, `__pycache__`, or `debug_nonredist` paths.
- **Licence files:** 319 embedded `ThirdPartyLicenses/` files match the source and notice-package mirror byte for byte; 57 embedded wheel licence files match the expected selected set and the locked development packages; required licence paths and recorded SBOM/licence hashes match. Native module hashes match the locked wheels: `dxpdf/_native.pyd` `aa66e2dc...`, `cryptography/.../_rust.pyd` `2ae1a27c...`, `pypdfium2_raw/pdfium.dll` `8ce04d95...`, `_cffi_backend...pyd` `41f528cd...`.
- **Notice package:** 255 components (13 runtime packages, 8 runtime/infrastructure, 55 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust), 321 hashed files, 319 licence files; all manifest hashes, runtime package versions, and build component versions match; excluded components are absent. The build-time manifest lists F-01 to F-07 and omits F-08, and its README still contains pre-build wording; the candidate snapshot is retained, and new builds must regenerate it from the updated template.
- **Qt/PySide6/shiboken6:** 145 entries (140 PySide6, 5 shiboken6) match the locked wheels: 25 top-level files, 21 plugins (all expected plugins), and 99 translations. `PySide6/QtSvg.pyd` is absent (no separate third-party entry; inventory corrected). `Qt6Core/Gui/Widgets/Network/Svg.dll` report `6.12.0.0`; `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report `6.140.0.0`, which matches Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (`PySide6_Pdf==6.12.0.140`; Chromium 140.0.7339.264), not a discrepancy (section 15).
- **MSVC runtime:** 10 of 22 inventoried DLLs are bundled (5 PySide6, 3 shiboken6, 2 root). All present hashes, versions, and signatures match the record (8 Microsoft-signed, 2 Qt-signed, all Valid); 12 expected files are not bundled. Update the record and confirm the omitted files are not needed by smoke/manual tests; entitlement (D-5) and Qt-signed-copy review remain open (F-05).
- **Other runtime libraries:** CPython runtime and extension modules match the installed CPython 3.15.2 x64 files; `python315.dll` is version 3.15.2; `libcrypto-3.dll`/`libssl-3.dll` match the PythonCore files and report 3.5.9 (PSF-signed); `sqlite3.dll` 3.53.4.0 matches the PythonCore file. **Discrepancy:** unsigned `libcrypto-3-x64.dll` (`f8839fd7...`) and `libssl-3-x64.dll` (`6af55a4d...`), both 3.5.9, came from the Freebuff Desktop Git `ucrt64\bin` directory outside the locked inputs (`Analysis-00.toc`); they are not covered by provenance records.
- **URV licence:** the candidate recipient folder has no root `LICENSE`; `README.md` points to repository root `LICENSE`. The full GPLv3 text is present as `licenses/Qt/GPL-3.0-only.txt` (CRLF; LF-normalized SHA-256 equals root `LICENSE`, `8ceb4b9e...`). Add a labelled URV licence file to the recipient package (F-06/F-07).

### Open F-08 checks

The Qt PDF `6.140.0.0` version/notice check (formerly item 2) was resolved on 2026-12-29 (F-02, section 15). Open checks:

1. Clean rebuild completed 2026-12-30 by candidate-002 and candidate-003 (build PATH cleanup and DLL rejection; no `libcrypto-3-x64.dll` or `libssl-3-x64.dll`; candidate-002 SHA-256 `2159b2d9...`, 75,870,983 bytes; candidate-003 SHA-256 `7a3c37a4...`, 75,872,894 bytes; refreshed notice package 259 components / 335 files / 332 licence files in both). Candidate-003 passed independent 20-check artifact inspection: 603 archive entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present; 332 embedded `ThirdPartyLicenses/` files match the recipient mirror and source byte for byte; 57 wheel licence files match; native/Qt/MSVC hashes match; no outside-locked binary sources. Candidate-001 is unchanged.
2. Update the MSVC runtime record for the 10 bundled files and 12 omitted inputs; confirm omitted DLLs are not required; complete D-5 entitlement and Qt-signed-copy legal review (F-05).
3. Completed by candidate-002 and candidate-003 on 2026-12-30: URV's root licence file and the F-01 Qt documents are in the recipient package, and candidate-003 verified the refreshed manifest, hashes, and embedded/recipient matches (259 components / 335 files / 332 licence files). A signed candidate-003 executable was produced on 2026-12-30 (SHA-256 `2F4A741D…`, Authenticode `Valid`). The tester reported a Windows Sandbox smoke test (9/9 passed) and manual checks on that file: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, settings recovery; UNKNOWN for error paths, worker timeouts, cleanup (`docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`). The owner directed on 2026-12-30 that the clean-machine test is finished (the automated `--release-smoke` was not run and was accepted as not required). The UNKNOWN items remain open; the final artifact/notice comparison, security scans, and signed archive were completed on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`).
4. Sign and timestamp `URV.exe`, verify Authenticode `Valid`, recompute `URV.exe.sha256` and `signature-status.txt` after signing, and record the final hash.
5. Run packaged `--release-smoke` from a non-project directory on a clean Windows machine without Python or mtdxpdf; inspect all 15 checks including `docx_viewing`. Not run; the owner accepted this automated check as not required on 2026-12-30.
6. Complete the manual clean-machine and UI checklist in `docs/RELEASE_BUILD.md`.
7. Completed 2026-12-30 on the signed candidate-003 executable: final artifact/notice comparison (39/39 checks), security scans (Windows Defender no threats; OSV 0 hits for 20 locked pins; VirusTotal 74 engines: 0 malicious, 0 suspicious), and the signed archive with checksums (`URV-Beta-0.4.2-candidate-003-signed-20261230.zip`, 76,113,817 bytes, SHA-256 `3D50AD78…`); see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.

**Status:** F-08 is PARTIALLY RESOLVED (the Qt PDF version item and candidate-002/candidate-003 rebuild and notice-verification items are resolved; section 15). F-02 to F-07 remain PARTIALLY RESOLVED; candidate-003 completed F-01 next-candidate build/artifact verification on 2026-12-30, so F-01 remains partially resolved only for D-3/D-4 counsel review. The unsigned candidate is **NOT CLEARED for public distribution**. Automated inspection is not legal advice.

---

## 15. F-02 technical completion update (2026-12-29, F-02)

Qt technical notice work is complete: 59 attribution files (46 Qt 6.12.0 source-tag entries, 11 Qt PDF 6.140.0 entries from `qt/qtwebengine` v6.140.0 / `qtwebengine-chromium` commit `e2b413ea...`, and 2 Mesa llvmpipe 11.2.2 / LLVM 3.6.2 entries) and two official Qt 6.12.0 CycloneDX SBOMs (`qtbase`, `qtimageformats`) are in `ThirdPartyLicenses/Qt/third-party/`. Candidate-001's 145 Qt entries match the locked wheels; `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` 6.140.0.0 match Qt PDF 6.140.0 (`PySide6_Pdf==6.12.0.140`). F-02 remains PARTIALLY RESOLVED only for counsel review of the MPL-2.0 source-availability statement (D-4). F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 16. F-03 technical completion update (2026-12-29, F-03)

Technical notice and Windows Skia composition work for mtdxpdf 0.4.0 is complete for the current source inventory; F-03 remains PARTIALLY RESOLVED only for legal review. No fork-maintainer confirmation is pending (no request was sent; public source, prebuilt archive, and binary evidence close the technical gap).

- `woofwoof` 1.0.2 (pulled by `fontcull`'s default `woff2` feature; crate archive SHA-256 `6b724d1c19ed8a369027b646cedc4542cb9f6237190d400f75106c06627507a0`) compiles Google WOFF2 C++ from `vendor/woff2`. Its license is included at `ThirdPartyLicenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt` (1,090 bytes; SHA-256 `8cefe53dc80c1ac5ad0c3491da9999286433f1276044c85e3b4727f388d2619f`). The 130 Rust components now have 133 license files.
- rust-skia commit `319323662b1685a112f5459850463271d984b156` (`skia-bindings` 0.93.1) strips `embed-freetype` on Windows MSVC (`skia_use_freetype=false`). The published Windows prebuilt archive key is `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout` (SHA-256 `a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3`; 23,635,629 bytes; 14 entries). Its `icudtl.dat` (10,468,208 bytes; SHA-256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`) is embedded byte-for-byte in `dxpdf/_native.pyd` (`aa66e2dc...`; 42,271,744 bytes) at offset `0x1bee448`; 2,812 strings match prebuilt `skia.lib`.
- Prebuilt Skia libraries contain only Skia modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1-motley. No FreeType, libwebp, ANGLE, Vulkan, D3D, EGL, fontconfig, Brotli, WOFF2, DNG SDK, or XPS code is in the prebuilt Skia archive, and no FreeType strings are in the binary. The FreeType FTL notice is retained conservatively. This is not a full reproducible-build proof; archive key, source configuration, embedded ICU data, and binary strings agree.
- Candidate-001's frozen snapshot (255 components, 321 files, 319 licence files) predates the F-02, F-03, and F-04 source additions; the current source notice package verifies with 259 components, 332 files, and 330 licence files. Legal review remains open; this is not legal advice.

---

## 17. F-04 technical completion update (2026-12-29, F-04)

Technical notice and source/binary composition work for cryptography 51.0.1 is complete for the current source inventory; F-04 remains PARTIALLY RESOLVED only for legal review (D-7). No dependency, lock, `urv.spec`, or application functionality changed.

- **OpenSSL 4.1.1:** The published `openssl-4.1.1.tar.gz` source archive (55,863,916 bytes; SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`; 6,387 entries) was verified. No `NOTICE` file exists. `openssl/LICENSE.txt` (10,175 bytes; SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`), `openssl/AUTHORS.md` (1,022 bytes; SHA-256 `b9f638dfc06b59c2d3b808186c3b30f713805a5db390f5b77b1703ac58acb83e`), and `openssl/ACKNOWLEDGEMENTS.md` (159 bytes; SHA-256 `58dee45791f007ced048114717f86672778fe75c551827c57e760861446ce3c3`) are included. `ACKNOWLEDGEMENTS.md` only links to https://www.openssl.org/community/thanks.html. `external/perl/Text-Template-1.56` is a build-time Perl module used by `Configure`/`dofile.pl`, not compiled into `_rust.pyd`; it is the only other license-like file in the archive.
- **Published Rust crates:** All 33 published crate archives named in the SBOM were checked for NOTICE, COPYING, COPYRIGHT, AUTHORS, PATENT, and ACKNOWLEDGEMENTS files. No crate has a `NOTICE` file. `pyo3-ffi` 0.30.1 has `ACKNOWLEDGEMENTS` (source 259 bytes; SHA-256 `417ebd38ebf3dfb26a3796b69b6f657215a81bd43032d0efa658515ebd5a9d21`; CRLF copy 265 bytes, SHA-256 `2809da35ec67557a506d9520f57bf2f87b8ca0d8a0e7cc64b966bf7907365167`), added at `licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS`; it states that pyo3-ffi is a Rust reimplementation of the CPython public headers with PyPy metadata and points to CPython and PyPy. CPython's license is already in `Python/LICENSE.txt`; PyPy is not bundled. `openssl` 0.10.82 declares Apache-2.0 and its 618-byte `LICENSE` is only a short notice; full Apache-2.0 text was added at `licenses/openssl-0.10.82/LICENSE-APACHE` (source 11,358 bytes; SHA-256 `c6596eb7be8581c18be736c846fb9173b69eccf6ef94c5135893ec56bd92ba08`; CRLF copy 11,560 bytes, SHA-256 `2e54cd84a645bea25943c75dd8ae67cb291e66a47a11578333c9b4b3b6b86c85`). `vcpkg` 0.2.15 `LICENSE-MIT` and `target-lexicon` 0.13.6 `LICENSE` copies were corrected to match their crate archives. Selected license files match the archives after line-ending normalization. The 40 Rust component sets now contain 43 license/notice files; `self_cell` still selects Apache-2.0 and does not rely on GPL-2.0-only.
- **Workspace crates:** The seven `cryptography-*` 0.51.1 workspace crates were checked in the `pyca/cryptography` tag `51.0.1` source archive (SHA-256 `3fe395796769dbccd432fd17ef95c6771e2c089776359e21ade55243a85170d0`). Root `Cargo.toml` declares `Apache-2.0 OR BSD-3-Clause` and authors `The cryptography developers <cryptography-dev@python.org>`; no separate crate license/NOTICE/acknowledgement files exist; root `LICENSE`, `LICENSE.APACHE`, and `LICENSE.BSD` match the locked wheel; `vectors/LICENSE*` duplicates are test data.
- **Binary evidence:** Installed `cryptography/hazmat/bindings/_rust.pyd` is 10,275,328 bytes with SHA-256 `2ae1a27cbab160132751b03aea62b83a397ba1c050e17e786204c1061dc3468b`; it contains `OpenSSL 4.1.1 1 Dec 2026`, no external OpenSSL DLL name strings, cargo registry paths for 9 published crate versions (asn1 0.25.1, base64 0.23.1, itoa 1.0.19, once_cell 1.21.4, openssl-sys 0.9.118, openssl 0.10.82, pem 4.0.0, pyo3-ffi 0.30.1, pyo3 0.30.1), and source paths for all 7 workspace crates. The 40-component set is a conservative target-all/build-dependency superset; this is not a full reproducible-build proof. Candidate-001 matched `_rust.pyd` and embedded SBOM/license hashes (`07209067...`, `7d5450cb...`), but its frozen snapshot contains the earlier cryptography set (41 Rust files and `openssl/LICENSE.txt`) and predates the four new F-04 files.
- **Files updated:** `ThirdPartyLicenses/cryptography/third-party/{README.md,components.json,openssl/AUTHORS.md,openssl/ACKNOWLEDGEMENTS.md,licenses/openssl-0.10.82/LICENSE-APACHE,licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS,licenses/vcpkg-0.2.15/LICENSE-MIT,licenses/target-lexicon-0.13.6/LICENSE}`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `docs/RELEASE_BUILD.md`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files (candidate-001 frozen snapshot unchanged at 255/321/319); focused `test_release_build` tests pass; JSON/hash/line-ending checks passed. `git diff --check` reports only the two intentional blank-line-at-EOF entries for the upstream-exact `vcpkg-0.2.15/LICENSE-MIT` and `target-lexicon-0.13.6/LICENSE` copies. No legal clearance is claimed.
- **Remaining:** legal review of notices and any additional NOTICE/attribution obligations (D-7); candidate-001 refresh in F-08. F-04 remains PARTIALLY RESOLVED only for legal review; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 18. F-05 technical completion update (2026-12-29, F-05)

Technical review of the Microsoft Visual C++ runtime terms, official Microsoft 14.44.35211.0 payload comparison, import scan, and build-machine runtime confirmation is complete for the locked inputs and candidate-001. F-05 remains PARTIALLY RESOLVED only for D-5 (owner entitlement confirmation and legal review of the two bundled Qt-signed re-signed copies). No dependency, lock, `urv.spec`, or application functionality changed; no new licence files were added.

- **Official Microsoft comparison:** `VC_redist.x64.exe` 14.44.35211.0 (25,635,768 bytes; SHA-256 `cc0ff0eb1dc3f5188ae6300faaf32bf5beeba4bdd6e8e445a9184072096b713b`; Valid Microsoft Corporation) was downloaded from https://aka.ms/vs/17/release/vc_redist.x64.exe and its x64 minimum runtime MSI `vc_runtimeMinimum_x64.msi` (212,992 bytes; SHA-256 `1a02538446a0136b27ebf9965269454e515d7ce9619b7c53521df3d996fe3e4e`) was extracted. All 8 bundled wheel DLLs (`concrt140`, `msvcp140`, `msvcp140_1`, `msvcp140_2`, `msvcp140_codecvt_ids`, `vccorlib140`, `vcruntime140`, `vcruntime140_1`) match the official 14.44.35211.0 PE payload after zeroing the checksum and security directory and removing the certificate table; the signature block differs. This includes both bundled Qt-signed files `PySide6/MSVCP140_1.dll` and `MSVCP140_2.dll`; only the signature block differs. Wheel copies of `vcamp140.dll` and `vcomp140.dll` are older 14.24.28127.4 files that differ from the official payload; neither is bundled. Root `VCRUNTIME140.dll` and `VCRUNTIME140_1.dll` are 14.51.36247.0 from installed official PythonCore 3.15.2 with Valid Microsoft signatures. Version decision: keep the locked 10-file set; no DLLs were removed or replaced.
- **Candidate-001 imports and smoke:** 10 of 22 inputs are bundled (all match locked wheel/PythonCore inputs and signatures: 8 Microsoft, 2 Qt, all Valid). Import scan of all 76 bundled PE entries (normal and delay-load) found only `msvcp140.dll` (22), `msvcp140_1.dll` (4), `msvcp140_2.dll` (1), `vcruntime140.dll` (65), and `vcruntime140_1.dll` (18) imported; no entry imports `concrt140`, `msvcp140_codecvt_ids`, `vcamp140`, `vccorlib140`, `vcomp140`, or any of the 12 omitted DLL names. Packaged `URV.exe --release-smoke report.json` run from a non-project directory on the build machine (2026-12-29) exited 0 with 15/15 checks passed (report SHA-256 `8dc6d886c317e2eddf432175f3172ba62c837494262906415a0487599ccf7c1a`); candidate `URV.exe` hash was unchanged (`2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`). The build machine has system System32 VC runtime 14.42.34438.0; clean-machine smoke without a system VC++ runtime remains an F-08 check.
- **Files updated:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; and the four compliance documents. Notice package counts are unchanged (259 components, 332 files, 330 licence files); candidate-001 frozen snapshot is unchanged.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files; focused `test_release_build` tests pass; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** D-5 owner confirmation that distribution is covered by a licensed Visual Studio user with redistribution rights and legal review of whether the two bundled Qt-signed re-signed copies qualify as permitted unmodified redistributables. F-05 remains PARTIALLY RESOLVED only for D-5; F-02 to F-04 remain PARTIALLY RESOLVED only for their legal reviews; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. Clean-machine smoke is tracked under F-08.

---

## 19. F-06 technical completion update (2026-12-29, F-06)

Technical work for the recipient-facing notice package (F-06) is complete for the current source inventory. Candidate-002 and candidate-003 completed the next candidate rebuild and package verification on 2026-12-30; F-06 candidate verification is complete, with final signed-artifact verification remaining under F-08. No dependency, lock, `urv.spec`, or application code changed.

- **URV licence in the notice package:** `THIRD-PARTY-NOTICES` now includes `LICENSE` at its root. It is an unchanged copy of repository root `LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`; GPL-3.0-or-later). `README.md`, `THIRD-PARTY-LICENSES.md`, and `manifest.json` label it as URV's own licence, and `manifest.json` records `application.license = GPL-3.0-or-later` and `application.license_file = LICENSE`. The verifier requires the file, checks for GPLv3 text, and requires a byte-for-byte match with repository root `LICENSE`; it rejects a missing or changed `LICENSE`.
- **Package counts:** Source assembly and verification produce 259 components, 333 files, and 330 licence files (previously 332 files). The added file is the top-level `LICENSE`. Candidate-001's frozen snapshot is unchanged at 255 components, 321 files, and 319 licence files and has no root URV `LICENSE`.
- **Files updated:** `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 333 files, 330 licence files; focused `test_release_build` tests pass, including missing URV `LICENSE`, changed URV `LICENSE`, and missing repository `LICENSE` cases; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** candidate-002 and candidate-003 regenerated and verified the notice package on 2026-12-30 (259 components, 335 files, 332 licence files; root `LICENSE` and refreshed materials included); complete the remaining F-08 checks (signing, clean-machine smoke/manual checks, final scans). F-06 remains PARTIALLY RESOLVED only for that candidate rebuild/refresh under F-08; F-02 to F-05 remain PARTIALLY RESOLVED only for their legal reviews; F-07 remains PARTIALLY RESOLVED; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 20. F-07 technical completion update (2026-12-29, F-07)

Technical F-07 work is complete for the current source inventory, and public source publication is complete. F-07 remains PARTIALLY RESOLVED only for D-3 counsel review. No dependency, lock file, `urv.spec`, application code, or functionality changed.

- **Owner licence decision (already recorded):** URV is licensed under GPL-3.0-or-later (root `LICENSE`, `README.md`, `docs/DECISIONS.md`). Repository root `LICENSE` is the GNU GPL version 3 text (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`). The source notice package copies it unchanged to `THIRD-PARTY-NOTICES/LICENSE` and verifies it byte-for-byte (F-06).
- **Technical licence inventory (metadata check, not a legal conclusion):**

| Component | Version | Declared licence(s) or notice basis |
| --- | --- | --- |
| PySide6_Essentials, PySide6_Pdf, shiboken6 | 6.12.0 / 6.12.0.140 / 6.12.0 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| pypdfium2 | 5.16.0 | BSD-3-Clause, Apache-2.0, PDFium dependency licences (notices bundled) |
| pypdf | 7.3.1 | BSD-3-Clause |
| cryptography | 51.0.1 | `Apache-2.0 OR BSD-3-Clause` (OpenSSL 4.1.1 Apache-2.0 notice bundled) |
| cffi / pycparser | 2.1.1 / 3.12 | MIT-0 / BSD-3-Clause |
| openpyxl / et_xmlfile | 3.1.5 / 2.0.0 | MIT / MIT |
| defusedxml | 0.7.1 | PSF-2.0 |
| olefile | 0.47 | BSD |
| mtdxpdf | 0.4.0 | MIT, plus bundled Rust and Skia third-party notices (SBOM; F-03) |
| CPython, SQLite, OpenSSL, PyInstaller bootloader | 3.15.2; embedded; 3.5.9/4.1.1; bootloader | PSF-2.0; public domain; Apache-2.0; GPL-2.0-or-later with bootloader exception |
| Microsoft VC++ runtime DLLs | 14.44.35211.0 payload | Microsoft redistribution terms; technical payload/import evidence complete under F-05; entitlement/legal review D-5 remains open |

- **Technical result:** all locked runtime components declare permissive, LGPL/GPLv3-option, or bootloader-exception licence terms; no component metadata declares a proprietary licence apart from the Microsoft runtime DLLs, which are governed by Microsoft terms and remain under D-5. This is inventory metadata and notice-text evidence, not legal advice or a compatibility opinion. Counsel must still decide D-3: compatibility of GPL-3.0-or-later with the chosen Qt/PySide6/shiboken licence option, the combined-work structure (including the one-file PyInstaller distribution and LGPLv3 section 4 source/relinking requirements), and interactions with the MPL-2.0 source statement (D-4) and the Microsoft runtime (D-5).
- **GPL-only Qt module check:** the Windows lock contains only `PySide6_Essentials`, `PySide6_Pdf`, and `shiboken6`; `PySide6_Addons` is absent. `urv.spec` excludes `PySide6.QtQml`, `PySide6.QtQuick`, `PySide6.QtQuickWidgets`, `PySide6.QtWebEngineCore`, `PySide6.QtWebEngineWidgets`, `PySide6.QtWebEngineQuick`, `PySide6.QtVirtualKeyboard`, `PySide6.QtTest`, PyQt5, PyQt6, and PySide2, and removes `qtvirtualkeyboardplugin.dll`, `qt6virtualkeyboard.dll`, `qt6quick.dll`, and `qt6qml*.dll`. A scan of candidate-001's `bundled-resources.json` (384 resources, 76 binaries, 503 data entries, 632 modules) finds no QML, WebEngine, VirtualKeyboard, QtTest, PyQt, PySide2, QtSQL, QtDBus, QtCharts, QtMultimedia, QtBluetooth, QtOpcUa, QtSpatialAudio, QtQuick3D, or Qt6Test paths; the one `quick` substring match is the `quick-xml-0.39.4` licence path under mtdxpdf third-party licences. Candidate-001 inspection also confirms 145 Qt entries (140 PySide6 and 5 shiboken6), 21 plugins, 99 translations, no QML/Quick/WebEngine/VirtualKeyboard/QtTest, and no `QtSvg.pyd`.
- **Public source publication complete:** On 2026-12-29 the GitHub repository `https://github.com/mmatthews0836-hue/URV` was changed from private to public. GitHub API metadata reports `private: false` and `visibility: public`. An anonymous read test (`GIT_TERMINAL_PROMPT=0 git -c credential.helper= ls-remote https://github.com/mmatthews0836-hue/URV.git refs/heads/main`) succeeds and returns `1130ed6cefa8796c3fdb712db102517022ecf2dd refs/heads/main`. The public `main` branch at `1130ed6` ("Complete F-02 to F-07 licence compliance records and notices.") contains the source tree, root `LICENSE`, the root `README.md` Licence section (GPL-3.0-or-later, SPDX identifier, copyright, LICENSE link, and third-party notice pointer), `dev/docs/DECISIONS.md`, build/test instructions, and the F-02 to F-07 compliance and notice records (the earlier commit `149e692` added the original licence and notice records). Local `main` matched `origin/main` at `1130ed6` at verification. Public source publication is complete; no owner publication action remains for F-07. The F-01 Qt source-availability and relinking package remains separate and open.
- **Files updated for the F-07 work and publication update:** `packaging/notice_package.py`; `docs/DECISIONS.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `ThirdPartyLicenses/Qt/third-party/{README.md,LGPL-OBLIGATIONS.md,components.json}`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; and the four compliance documents.
- **Checks performed:** GitHub API metadata confirmed `private: false` and `visibility: public`, and an anonymous `git ls-remote` returns `1130ed6cefa8796c3fdb712db102517022ecf2dd refs/heads/main`; `static_checks.py` PASS (67 required materials); notice package assembly/verification returns 259 components, 333 files, and 330 licence files; the six focused `test_release_build` notice-package tests pass; JSON, hash, and line-ending checks pass; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries; temporary scripts are removed. No legal clearance is claimed.
- **Remaining:** (1) D-3 counsel review of GPL-3.0-or-later compatibility with Qt/PySide6/shiboken and all bundled components, including the combined-work structure and Qt licence option; (2) the F-01 Qt/PySide6 compliance package (source availability, relinking approach, and final notices). F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; F-02 to F-05 remain PARTIALLY RESOLVED only for their legal reviews; F-06 candidate refresh and verification are complete (candidate-003, 2026-12-30); final signed-artifact verification remains under F-08; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. This is not legal advice and does not clear URV for public binary distribution.

## 21. F-01 technical completion update (2026-12-29, F-01)

- **Technical result:** The technical Qt/PySide6/shiboken6 LGPLv3 compliance package is complete for the current source inventory. About and Third-Party Software dialogs state the LGPL-3.0 use, Qt copyright, notice location (`THIRD-PARTY-NOTICES\licenses\Qt`), and URV's GPL-3.0-or-later licence. `ThirdPartyLicenses/Qt/SOURCE-OFFER.md` gives the LGPL-3.0 statement, upstream Qt 6.12.0 source locations, public URV source pointer, and URV-controlled written source offer through https://github.com/mmatthews0836-hue/URV/issues (at least three years). `ThirdPartyLicenses/Qt/BUILD-AND-RELINK.md` gives the rebuild/relink procedure for modified Qt/PySide6/shiboken6; `LGPL-OBLIGATIONS.md` records each item and remaining counsel questions.
- **Integration and checks:** `build_release.py` requires both new Qt documents (69 required materials). `notice_package.py` includes them and records F-01 as partially resolved; the manifest adds a Qt/URV source-availability entry and points MPL-2.0 to D-4. `static_checks.py` PASS; `notice_package.py --assemble` and `--verify` return status ok (259 components, 335 files, 332 licence files); focused `test_release_build` and About/Help tests pass; JSON, hash, line-ending, and `git diff --check` checks pass.
- **Remaining:** D-3 counsel review of GPL-3.0-or-later compatibility, Qt licence option, and combined-work/relinking/installation wording; D-4 counsel review of the MPL-2.0 source statement; F-08 next-candidate build/artifact verification (modified-Qt rebuild not executed). F-01 remains PARTIALLY RESOLVED only for these items. No legal clearance is claimed.

---

## 2026-12-31 — Commercial licence option update (F-07)

The owner added a commercial dual-licence option on 2026-12-31. URV remains free software under GPL-3.0-or-later for the public source and for copies already released. The copyright holder (Michael Matthews) may also offer URV, including the executable, under a separate paid commercial licence (root `COMMERCIAL-LICENSING.md`). Outside contributions are accepted only under the contributor licence agreement in root `CONTRIBUTING.md`, so the copyright holder keeps the right to offer commercial licences. This is a policy and documentation change only; no dependency, code, binary, candidate, or archive changed. F-07 remains PARTIALLY RESOLVED: counsel review of GPL/LGPL compatibility (D-3) is still open and now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 relinking/source terms or a commercial Qt licence; Microsoft runtime D-5). This is not legal advice.
