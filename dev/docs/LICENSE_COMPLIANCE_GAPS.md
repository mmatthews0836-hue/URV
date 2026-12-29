# URV License Compliance Gaps

Audit date: 2026-12-28
Repository revision: `local-urv-dev` at commit `13bcadd`
Related report: [THIRD_PARTY_LICENSE_AUDIT.md](THIRD_PARTY_LICENSE_AUDIT.md)
Nature of report: Findings, evidence, severity, and unresolved questions from the audit. Not legal advice. A later same-day source-side implementation pass for F-02 to F-06 is recorded in section 5; all five are PARTIALLY RESOLVED. On 2026-12-29 the owner selected open source and GPL-3.0-or-later; section 6 records F-07 as PARTIALLY RESOLVED. F-01 and built-artifact verification remain open.

## Severity scale

- **CRITICAL:** Confirmed issue that materially prevents compliant distribution under the intended model.
- **HIGH:** Significant potential licensing conflict or missing obligation that requires resolution before distribution.
- **MEDIUM:** Compliance documentation or packaging gap that should be corrected.
- **LOW:** Minor issue or recommended improvement.
- **INFORMATIONAL:** No confirmed issue; documentation or monitoring would be useful.

"Confirmed" means the repository or installed-package evidence directly shows the condition. It does not mean a court or counsel has decided a legal question.

---

## 1. Findings summary

| ID | Component affected | Version | Severity | Confirmed / suspected | Blocks public release? | Short description |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | PySide6 / Qt / shiboken6 (one-file Windows bundle) | 6.12.0 / 6.12.0.140 | CRITICAL | Confirmed deficiency; legal sufficiency requires counsel | Yes | LGPLv3 compliance materials are incomplete: no Qt source or written offer, no relinking/replacement mechanism, no commercial license evidence, partial notices |
| F-02 | Qt embedded third-party components (PDFium snapshot, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, AGG, Chromium, lcms, fast_float, DejaVu, libpsl, PSL MPL-2.0, Mesa llvmpipe) | Qt 6.12.0 | HIGH | Confirmed (Qt docs + file inventory) | Yes | Qt third-party copyright notices and license texts are absent from recipient materials |
| F-03 | mtdxpdf / dxpdf native engine | 0.4.0 (`_native.pyd` 42.27 MB) | HIGH | Confirmed | Yes | Native Rust/Skia third-party notices and license texts are not provided; wheel SBOM is not collected or shipped |
| F-04 | cryptography native extension | 51.0.1 (`_rust.pyd` 10.28 MB; OpenSSL 4.1.1; 40 Rust crates) | HIGH | Confirmed | Yes | Native third-party notices/license texts are missing; wheel SBOMs are not collected; OpenSSL 4.1.1 provenance not recorded |
| F-05 | Microsoft VC++ runtime DLLs | 14.51.36247.0 / 14.44.35211.0 (earlier provenance) | HIGH | Confirmed documentation gap; entitlement unverified | Yes (until verified) | No local Microsoft redistribution terms or entitlement evidence; tracker says "Review Complete" while README says unresolved |
| F-06 | Recipient-facing notice package | Beta 0.4.2 config | HIGH | Confirmed | Yes | Build produces only `dist/URV.exe` and build metadata; no `THIRD-PARTY-NOTICES` folder/file is generated; notices are hidden inside the one-file exe |
| F-07 | URV's own license and distribution model | Repository HEAD | HIGH | Confirmed | Yes | No URV license file; README says add one before sharing; tracker says "open source on GitHub" without confirmation; model determines Qt obligations |
| F-08 | Built-artifact verification | Beta 0.4.2 | MEDIUM | Confirmed absence | Yes (gate) | No executable or release archive exists; artifact contents, versions, and license files are unverified |
| F-09 | OpenSSL in CPython runtime | 3.5.9 | MEDIUM | Suspected/partial | Yes (verify) | License text present; exact build, NOTICE content, and attribution for bundled copy not verified against final artifact |
| F-10 | CPython incorporated libraries | CPython 3.15.2 | MEDIUM | Suspected/partial | Verify before release | CPython LICENSE.txt present; exact compiled versions of libffi, bzip2, zlib-ng, liblzma, mpdecimal, Expat, Zstandard not verified for final artifact |
| F-11 | `ThirdPartyLicenses/README.txt` accuracy | Beta 0.4.2 inventory | MEDIUM | Confirmed | Yes (correct before shipping) | Recipient README contains inaccurate counts and outdated statements (for example "40 files" vs actual 34 `BUILD_LICENSES`; mtdxpdf SBOM described as missing when the wheel includes one) |
| F-12 | pypdfium2 copyright attribution | 5.16.0 | LOW | Confirmed | Recommended | Shipped BSD-3-Clause text has placeholder `<year> <owner>`; no pypdfium2 copyright/author notice in recipient materials |
| F-13 | `assets/logo.png` | Unknown | LOW | Confirmed unreferenced; provenance unverified | Recommended | 1254x1254 PNG has no source/provenance note and is bundled by the assets scan |
| F-14 | macOS prototype build license bypass | `build_macos.py` / `urv_macos.spec` | LOW | Confirmed | No (internal prototype only) | Qt license inventory check is bypassed for macOS prototype builds, guarded by a "DO NOT DISTRIBUTE" warning |
| F-15 | Internal `_Tracker.xlsx` | Beta 0.4.2 | LOW | Confirmed | No (excluded from packaging) | Stale/contradictory status rows (PyMuPDF, MS runtime, "URV will be open source on GitHub"); internal only |
| F-16 | PyMuPDF / MuPDF remnants | Historical | INFORMATIONAL | Confirmed not active | No | No active dependency, import, or build reference; historical docs, tracker, and static-check guard only; no artifact to inspect |
| F-17 | `config/ectd_v4_contexts.json` label origin | Repository HEAD | INFORMATIONAL | Suspected | No (confirm) | Labels may be derived from ICH eCTD v4 controlled terms; reuse terms not documented |
| F-18 | Qt PDF trademark note | Qt 6.12 | INFORMATIONAL | Confirmed note exists | No (review) | Qt documents Adobe PDF trademark restrictions; check marketing/UI usage of PDF marks |
| F-19 | SBOM/notice automation | Build pipeline | LOW | Confirmed | No (recommended) | Build does not generate an artifact SBOM or assembly of third-party notices from SBOM data |

---

## 2. Detailed findings

### F-01 — Qt/PySide6 LGPLv3 combined-work compliance package is incomplete

- **Finding ID:** F-01
- **Component affected:** PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0, and Qt 6.12.0 native libraries/plugins in the one-file Windows bundle
- **Exact version:** 6.12.0 / 6.12.0.140
- **Description:** URV plans to ship Qt/PySide6 under the open-source LGPLv3 option (the wheels' metadata is `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`). The repository contains the LGPLv3/GPLv2/GPLv3 license texts and the 470-byte commercial-reference notices, but it contains no Qt corresponding source or source offer, no relinking or library-replacement mechanism, no written offer under URV's control, and no evidence of a paid commercial Qt license. Qt's LGPLv3 combined-work obligations include a prominent statement that Qt is used under LGPLv3, inclusion of the LGPLv3 and GPLv3 texts, copyright notices where the app displays copyright notices, and a relinking mechanism or corresponding application code. The planned product is a PyInstaller one-file executable; Qt DLLs are extracted to a temporary `_MEI*` directory at runtime and are not practical for a recipient to replace.
- **Evidence from repository:**
  - `ThirdPartyLicenses/README.txt` item 2: "UNRESOLVED RELEASE BLOCKER: full Qt module/plugin/third-party notices, relinking and source-availability obligations, and commercial/licensing entitlement are not established by these files."
  - `ThirdPartyLicenses/Qt/` contains only three GNU license texts and three `LicenseRef-Qt-Commercial.txt` files (one per package). Those commercial-reference files only say that licensees with a commercial agreement may use the software; they do not grant a license.
  - `urv.spec` creates one-file `EXE(...)`; `docs/DECISIONS.md` ("Single-file windowed releases") confirms the single-file extraction model.
  - `docs/RELEASE_BUILD.md` ("Recommended release folder structure") lists `THIRD-PARTY-NOTICES/` as "approved licenses/notices and any required source offers", but no source offer exists and no script creates this folder.
  - Searches for "source offer", "written offer", "relinking", "corresponding source" in production source and scripts found no implementation.
  - `_Tracker.xlsx` sheet says "URV will be open source on GitHub" for Qt/PySide6 and links to the GNU GPL FAQ. That is an internal note, not a published license or a completed compliance package.
- **Applicable license provision:** LGPL-3.0-only §4 (Combined Works), including §4(a) prominent notice, §4(b) license texts, §4(c) copyright notice, §4(d)(0)/(1) corresponding application code/relinking and installation information; GPL-3.0 §6 (conveying non-source forms) where relevant. Also GPLv3/LGPLv3 patent and anti-circumvention terms.
- **Confirmed or suspected:** Confirmed that the materials and mechanism are absent. Whether a particular LGPLv3 compliance design is legally sufficient is a legal question.
- **Severity:** CRITICAL
- **Recommended corrective action:** Choose the distribution model and Qt license route, then implement one of: (a) open-source URV under a GPLv3-compatible license with source publication and notice package, (b) proprietary/free route with LGPLv3 compliance package (source offer or delivered Qt source, documented relinking/replacement method, notices), or (c) commercial Qt license entitlement with written confirmation. See remediation actions A-1 and A-2.
- **Alternative resolutions:** Replace Qt with a permissively licensed UI toolkit is not recommended: it is a large architectural rewrite and no license defect exists in Qt itself. A one-folder (`onedir`) Windows package makes Qt DLL replacement easier than one-file and may reduce relinking friction, but it changes the packaging decision and still needs notice/source-offer work.
- **Estimated implementation complexity:** Medium (documentation, release packaging, notices, offer) for LGPL/open-source route; High for changing distribution architecture or licensing model.
- **Required before public release:** Yes.

### F-02 — Qt embedded third-party notices and license texts are missing

- **Finding ID:** F-02
- **Component affected:** Qt 6.12.0 libraries/plugins bundled by PySide6 (QtCore, QtGui, QtWidgets, QtNetwork, QtPdf, QtPdfWidgets, QtSvg, platform/image/style/TLS/networkinformation plugins, `opengl32sw.dll`)
- **Exact version:** Qt 6.12.0 (PySide6_Essentials 6.12.0; PySide6_Pdf 6.12.0.140)
- **Description:** Qt's published attribution lists many third-party components inside the Qt binaries URV plans to ship. Examples: Qt PDF includes a PDFium snapshot plus Abseil (Apache-2.0), Anti-Grain Geometry (MIT), FreeType (FTL), Little CMS (MIT), PDFium (BSD), Chromium code (BSD-3-Clause), fast_float (MIT), ICU (multiple permissive licenses), libjpeg-turbo (IJG/BSD-3/Zlib), libpng, and zlib. Qt GUI includes libjpeg-turbo 3.2.1, libpng 1.6.59, FreeType rasterizer/BDF/PCF components, DejaVu Fonts 2.37 (Bitstream Vera Font License), pixman 0.17.12, and others. Qt Image Formats includes libtiff 4.7.2 and libwebp 1.6.0. Qt Network includes libpsl (BSD-3-Clause) and Public Suffix List data under MPL-2.0. Qt also attributes Mesa llvmpipe (`opengl32sw.dll`) under MIT License and Boost Software License 1.0. None of these Qt-specific notices or license texts are in `ThirdPartyLicenses/`. The pypdfium2 license set covers PDFium and its dependencies for the `pypdfium2_raw/pdfium.dll` copy; it does not cover Qt's separately built PDFium snapshot or the other Qt components, and it lacks MPL-2.0, FTL, libpng, libtiff, libwebp, DejaVu, Boost, and others.
- **Evidence from repository and sources:**
  - `ThirdPartyLicenses/` file list: only Qt GNU/commercial-reference texts; no Qt third-party notices.
  - Installed `pyside6_essentials-6.12.0.dist-info/licenses/` and `pyside6_pdf-6.12.0.140.dist-info/licenses/` contain only `LicenseRef-Qt-Commercial.txt`.
  - Qt 6.12 "Third-Party Code Used in Qt" page: https://doc.qt.io/qt-6/licenses-used-in-qt.html (lists Qt GUI, Qt Image Formats, Qt Network, Qt PDF, Mesa llvmpipe, and Qt SBOM availability).
  - Qt PDF licensing page: https://doc.qt.io/qtpdf/qtpdf-licensing.html ("The module includes a snapshot of PDFium. As such, users need to respect the licenses of PDFium and third-party code included in it.")
  - `docs/RELEASE_BUILD.md` lists planned Qt plugins including image decoders, TLS backends, style plugin, and `opengl32sw.dll`.
  - Qt docs state SBOMs are published from Qt 6.8+ (SPDX/CycloneDX) at https://doc.qt.io/qt-6/sbom.html; installed PySide6 wheels contain no SBOM files.
- **Applicable license provision:** Notice and license-text requirements of BSD-3-Clause, MIT, Apache-2.0 §4, FTL, IJG, Zlib, libpng, Bitstream Vera, BSL-1.0; MPL-2.0 §3.2 (source availability and notice for MPL-covered files, including PSL data); LGPLv3 §4 notice duties.
- **Confirmed or suspected:** Confirmed missing from recipient materials; the exact set of third-party code embedded in the final built Qt DLLs/plugins is not yet mapped.
- **Severity:** HIGH
- **Recommended corrective action:** Obtain Qt 6.12.0 SBOM/attribution files for the exact Qt modules and plugins in the built bundle; assemble a "Qt third-party notices" section with full license texts and copyright notices; include MPL-2.0 text and a source-availability statement for libpsl/PSL; verify the final artifact's Qt file set.
- **Alternative resolutions:** If the built bundle contains fewer Qt libraries/plugins than the spec suggests, limit notices to shipped components (Qt docs say to acknowledge only components actually shipped). Do not strip required Qt plugins just to reduce notice work without packaged testing.
- **Estimated implementation complexity:** Medium (collect from Qt SBOM/attribution pages, assemble notices; one-time per Qt version).
- **Required before public release:** Yes.

### F-03 — mtdxpdf native engine third-party notices are missing

- **Finding ID:** F-03
- **Component affected:** mtdxpdf 0.4.0 / `dxpdf/_native.pyd`
- **Exact version:** mtdxpdf 0.4.0; `skia-safe`/`skia-bindings` 0.93.1 per wheel SBOM; ~130 Rust crates per wheel SBOM
- **Description:** The mtdxpdf Python package is MIT-licensed (`Copyright (c) 2026 nerdy.pro`), but its 42.27 MB native `_native.pyd` is a Rust and Skia DOCX-to-PDF engine. The installed wheel includes `mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json` (CycloneDX 1.5, 130 components; mostly `MIT OR Apache-2.0`, plus MIT, BSD-3-Clause, Zlib, Unicode-3.0, LLVM-exception, Unlicense, ISC, 0BSD, etc.). The repository's recipient materials contain only the mtdxpdf MIT `LICENSE` and an empty-fonts README. The SBOM is not copied into `ThirdPartyLicenses/` and is not collected by `urv.spec`; even if it were, an SBOM lists component names/licenses but not the full license texts and copyright notices. The Skia C++ library and its own third-party contents are not fully enumerated in the Rust SBOM. The current `ThirdPartyLicenses/README.txt` calls for a "native Rust/Skia SBOM", but the wheel already contains a Rust SBOM; supplier/license clearance for Skia contents remains unresolved.
- **Evidence from repository and installed wheel:**
  - `.venv/Lib/site-packages/dxpdf/_native.pyd` (42,271,744 bytes); `dxpdf/fonts/manifest.json` has `"fonts": []`.
  - `.venv/Lib/site-packages/mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json` exists; license summary: 89 `MIT OR Apache-2.0`, 12 `MIT`, 7 `Apache-2.0 OR MIT`, 4 `Unlicense OR MIT`, 3 `BSD-3-Clause`, and others; contains `skia-safe` 0.93.1, `skia-bindings` 0.93.1, `fontcull-*`, `quick-xml` 0.39.4.
  - `ThirdPartyLicenses/mtdxpdf/` contains only `LICENSE` and `fonts/README.md`.
  - `urv.spec` hiddenimports require `dxpdf`, `dxpdf._paths`, `dxpdf._native`; `packaging/build_release.py` requires `dxpdf/_native.pyd` in the executable.
  - `ThirdPartyLicenses/README.txt` item 12: "UNRESOLVED RELEASE BLOCKER: the native Rust/Skia extension and any other statically incorporated third-party libraries require an SBOM and attribution/notice review".
  - `_Tracker.xlsx`: mtdxpdf status "Ongoing — Need to contact supplier."
- **Applicable license provision:** MIT (mtdxpdf/third-party crates), Apache-2.0 §4 (license, attribution/NOTICE, modification marking), BSD-3-Clause, Unicode-3.0, LLVM-exception, and other permissive terms: reproduction of copyright notice and license text in binary distributions.
- **Confirmed or suspected:** Confirmed that third-party notices/texts are missing. Exact contents of `_native.pyd` beyond the SBOM (especially Skia C++ third-party code) are unverified.
- **Severity:** HIGH
- **Recommended corrective action:** Extract and review the wheel's `dxpdf.cyclonedx.json`; obtain Skia's license/attribution inventory for the `skia-bindings` build; collect full license texts and copyright notices for all components that require them (or at minimum all MIT/BSD/Apache/Unicode/LLVM/ISC/Zlib components in the compiled binary); include the SBOM as provenance and add a notices section to recipient materials; update `urv.spec`/`build_release.py` checks as needed.
- **Alternative resolutions:** If mtdxpdf's native dependencies cannot be documented, remove mtdxpdf from the bundle and use the existing text-preview fallback for DOCX (this removes DOCX-to-PDF rendering; it is a functional tradeoff and only warranted if the notices cannot be resolved). Replacing with a different DOCX renderer is not recommended without a substantiated need. Contacting the supplier is useful but not a substitute for shipping required open-source notices.
- **Estimated implementation complexity:** Medium (SBOM-based notice compilation; Skia verification may need source/build inspection).
- **Required before public release:** Yes.

### F-04 — cryptography native dependency notices are missing

- **Finding ID:** F-04
- **Component affected:** cryptography 51.0.1 / `cryptography/hazmat/bindings/_rust.pyd`
- **Exact version:** cryptography 51.0.1; statically linked OpenSSL 4.1.1 per wheel `sboms/sbom.json`; 40 Rust crates per `sboms/cryptography-rust.cyclonedx.json`
- **Description:** The cryptography package is Apache-2.0 OR BSD-3-Clause. The installed wheel contains `LICENSE`, `LICENSE.APACHE`, and `LICENSE.BSD`, which are shipped. However, the wheel also statically links OpenSSL 4.1.1 (`no-shared`, win64) and 40 Rust crates into `_rust.pyd` (10.28 MB). The wheel's `sboms/sbom.json` and `sboms/cryptography-rust.cyclonedx.json` document these components but are not collected by `urv.spec` or placed in `ThirdPartyLicenses/`. The Rust crate license list includes MIT OR Apache-2.0, Apache-2.0 OR BSD-3-Clause, BSD-3-Clause, MIT, Apache-2.0, Apache-2.0 WITH LLVM-exception, Unicode-3.0, and one `Apache-2.0 OR GPL-2.0-only` component (`self_cell` 1.3.0, where the Apache-2.0 option is available). The repository's `ThirdPartyLicenses/OpenSSL/LICENSE.txt` is OpenSSL 3.5.9 from the Python runtime, not a provenance record for the OpenSSL 4.1.1 copy inside cryptography; the Apache-2.0 text is the same, but NOTICE/attribution for the bundled copy is unrecorded.
- **Evidence from repository and installed wheel:**
  - `.venv/Lib/site-packages/cryptography-51.0.1.dist-info/licenses/{LICENSE,LICENSE.APACHE,LICENSE.BSD}`.
  - `.venv/Lib/site-packages/cryptography-51.0.1.dist-info/sboms/sbom.json` lists `openssl` 4.1.1 with build flags `no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit`.
  - `.venv/Lib/site-packages/cryptography-51.0.1.dist-info/sboms/cryptography-rust.cyclonedx.json` lists 40 components.
  - `urv.spec` package list collects license files by name/metadata only, so `sboms/` is not collected. `packaging/build_release.py` requires only `licenses/cryptography/.../license`, `license.apache`, `license.bsd`.
  - `ThirdPartyLicenses/README.txt` item 5: "UNRESOLVED QUESTION: the wheel does not provide a separate notice file enumerating statically linked Rust, OpenSSL, or other native dependencies embedded in _rust.pyd."
  - `docs/KNOWN_LIMITATIONS.md` and `docs/RECOVERY_R8_1_R8_2_REPORT.md` list cryptography native notices as an open blocker.
- **Applicable license provision:** Apache-2.0 §4 (license copy, attribution/NOTICE retention, modification marking) for OpenSSL 4.1.1 and Apache-option crates; MIT/BSD-3-Clause/Unicode-3.0/LLVM-exception notice requirements; cryptography's own Apache-2.0 OR BSD-3-Clause license.
- **Confirmed or suspected:** Confirmed that SBOM-derived third-party notices/texts are not in recipient materials. Whether any Apache NOTICE files exist for the compiled crates/OpenSSL 4.1.1 is unverified.
- **Severity:** HIGH
- **Recommended corrective action:** Copy the wheel SBOMs to a source-side license/provenance folder and include an SBOM-derived notices section (full license texts and copyright notices for the bundled crates and OpenSSL 4.1.1); record OpenSSL 4.1.1 provenance/source URL and any NOTICE content; update `urv.spec`/verifier to require these materials if they become part of the recipient package.
- **Alternative resolutions:** If notice collection is impractical, remove the `pypdf[crypto]` extra and `cryptography`/`cffi`/`pycparser` from the bundle, losing AES-encrypted PDF support. This is a functional reduction and not recommended while a targeted notice fix is feasible. The `self_cell` GPL-2.0-only option is not a problem if Apache-2.0 is selected; document the license choice.
- **Estimated implementation complexity:** Medium (SBOM export to notices; verify NOTICE files for OpenSSL/crates).
- **Required before public release:** Yes.

### F-05 — Microsoft Visual C++ runtime terms/entitlement are not documented

- **Finding ID:** F-05
- **Component affected:** Microsoft Visual C++ runtime DLLs bundled alongside CPython, PySide6, and shiboken6 (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`, `MSVCP140*.dll`, and shiboken6 extras such as `concrt140.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`)
- **Exact version:** 14.51.36247.0 (PythonCore copy) and 14.44.35211.0 (PySide6/shiboken6 copies) per the earlier provenance review; current build not verified
- **Description:** The Windows executable is expected to bundle Microsoft C/C++ runtime DLLs from the Python and PySide6/shiboken6 wheels. These are proprietary Microsoft redistributables governed by Microsoft's Visual C++ redistributable terms, not an open-source license. The repository has no local copy of those terms, no record of the license/entitlement check, and the recipient materials do not mention them. The internal `_Tracker.xlsx` says "MS Runtime DLL — Review Complete — Signatures verified ... No unresolved blocker identified", but `ThirdPartyLicenses/README.txt` item 16 and the R8 report list it as an unresolved release blocker/question, and there is no written evidence supporting the tracker row.
- **Evidence from repository:**
  - `ThirdPartyLicenses/README.txt` item 16: "No local license/redistribution file is available in this folder. UNRESOLVED RELEASE BLOCKER/QUESTION: confirm Microsoft Visual C++ redistributable terms and entitlement for the exact runtime DLLs bundled by the Python/Qt/PySide6 toolchain before distributing an executable."
  - `Code clean up files/URV-runtime-provenance.md` lists the MSVC DLL copies and recommends verifying redistribution rights.
  - `_Tracker.xlsx` row "MS Runtime DLL" contradicts the README.
  - `.venv/Lib/site-packages/shiboken6` contains `concrt140.dll`, `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcamp140.dll`, `vccorlib140.dll`, `vcomp140.dll`, `vcruntime140.dll`; `.venv/Lib/site-packages/PySide6` contains `msvcp140.dll`, `msvcp140_1.dll`, `msvcp140_2.dll`, `msvcp140_codecvt_ids.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`.
- **Applicable license provision:** Microsoft Visual C++ Redistributable license terms (redistribution permitted only per Microsoft's terms and with a properly licensed Visual Studio/compiler toolchain, or via the redistributable package).
- **Confirmed or suspected:** Confirmed documentation gap; entitlement is unverified (suspected acceptable once verified).
- **Severity:** HIGH
- **Recommended corrective action:** Record the exact bundled MSVC DLL versions from a built artifact, review Microsoft's current "Redistributing Visual C++ files" terms for those versions, document the redistribution basis, and add a short notice/provenance entry to recipient materials as required by Microsoft's terms. Correct the tracker contradiction.
- **Alternative resolutions:** Use the Microsoft VC++ redistributable installer as a prerequisite instead of bundling DLLs (adds an installation step and changes packaging). Not recommended unless bundling rights cannot be confirmed.
- **Estimated implementation complexity:** Low-Medium (documentation + one-time verification).
- **Required before public release:** Yes (verification and documentation).

### F-06 — No recipient-facing notices package is generated for distribution

- **Finding ID:** F-06
- **Component affected:** Windows release packaging (`packaging/build_release.py`, `urv.spec`, `docs/RELEASE_BUILD.md`, About/Help dialogs)
- **Exact version:** Beta 0.4.2 build configuration
- **Description:** The planned build creates `dist/URV.exe` and `build/release/` metadata only. License files are embedded inside the one-file exe archive (`ThirdPartyLicenses/` and `licenses/<package>/`), which is extracted to a temporary `_MEI*` folder at runtime and deleted on exit. `docs/RELEASE_BUILD.md` recommends a distribution archive with `README.txt`, `THIRD-PARTY-NOTICES/`, and `release-manifest/`, but no build step creates that archive or folder. A recipient who receives only `URV.exe` does not receive a readily readable license/notice document. The About dialog states notices are "available in the release package", and the Help > Third-Party Software dialog lists 15 component names without license texts or copyright notices. MIT, BSD, Apache-2.0, PSF, and LGPLv3 §4(b) expect license/notice materials to accompany the distribution in an accessible form.
- **Evidence from repository:**
  - `packaging/build_release.py` `build()` writes only `URV.exe`, `components.json`, `bundled-resources.json`, `URV.exe.sha256`, `signature-status.txt`.
  - `docs/RELEASE_BUILD.md` "Recommended release folder structure" is not implemented by any script.
  - `desktop_app.py` `_show_about()` says "Third-party software notices available in the release package." `_show_third_party_software()` lists component names and points to "ThirdPartyLicenses folder or bundled notice materials".
  - No `THIRD-PARTY-NOTICES`, `THIRD_PARTY_LICENSES`, or release README exists in the workspace.
- **Applicable license provision:** Notice/license-text reproduction duties in MIT, BSD-3-Clause, BSD-2-Clause, Apache-2.0 §4, PSF-2.0, LGPLv3 §4(b), and similar terms.
- **Confirmed or suspected:** Confirmed packaging gap.
- **Severity:** HIGH
- **Recommended corrective action:** Generate a release-level `THIRD-PARTY-NOTICES/` folder (or a single `THIRD_PARTY_LICENSES.txt` plus the license texts) next to `URV.exe` as part of the release process, include the existing `ThirdPartyLicenses/` content plus the new Qt/mtdxpdf/cryptography/MSVC sections, and reference it in the About/Help dialogs and a release `README.txt`. Keep the embedded copy for completeness, but do not rely on it as the only copy.
- **Alternative resolutions:** Have the Help dialog open a readable copy extracted next to the executable or install a `licenses` folder beside the exe in the release package. A web-hosted notice page alone is weaker evidence unless it is clearly referenced and kept with the release.
- **Estimated implementation complexity:** Low-Medium (copy/assemble folder in release script; update docs/dialog text).
- **Required before public release:** Yes.

### F-07 — URV has no own license and the distribution model is unresolved

- **Finding ID:** F-07
- **Component affected:** URV application source and distribution model
- **Exact version:** Repository HEAD `13bcadd`
- **Description:** The repository has no `LICENSE` file for URV. Root `README.md` states: "No licence file is currently included in this repository. Add one before sharing or distributing the code." The internal tracker says "URV will be open source on GitHub" for Qt/PySide6 and PyMuPDF rows, and the repository has a GitHub remote (`https://github.com/mmatthews0836-hue/URV.git`), but no license choice or publication is confirmed in the project docs. The three candidate models (free/proprietary, commercial/proprietary, open source) carry different Qt LGPLv3 and source-disclosure obligations.
- **Evidence from repository:**
  - `README.md` "Licence" section.
  - No `LICENSE`, `COPYING`, or `NOTICE` file for URV itself in `git ls-files`.
  - `ThirdPartyLicenses/_Tracker.xlsx` rows for PySide6/Qt and PyMuPDF say "URV will be open source on GitHub".
- **Applicable license provision:** Not a third-party license provision itself; it determines how URV meets third-party obligations (especially LGPLv3 §4, GPL compatibility) and what rights recipients receive for URV code.
- **Confirmed or suspected:** Confirmed absence; business/legal choice pending.
- **Severity:** HIGH
- **Recommended corrective action:** Decide and document the URV license and distribution model before release. If open source, add the chosen license file and confirm GPLv3/LGPLv3 compatibility. If proprietary, prepare the LGPLv3 compliance route or obtain a commercial Qt license.
- **Alternative resolutions:** None required until model selection; keep the source private and do not distribute executables in the meantime.
- **Estimated implementation complexity:** Low (documentation/decision) to Medium (if proprietary LGPL compliance package needed).
- **Required before public release:** Yes.

### F-08 — No built artifact exists; artifact-level compliance is unverified

- **Finding ID:** F-08
- **Component affected:** Beta 0.4.2 Windows executable and release archive
- **Exact version:** Beta 0.4.2 / 0.4.2.0 (source metadata)
- **Description:** No `dist/URV.exe`, release archive, `build/` directory, or `URV builds/` directory exists in the workspace. `README.md` and `docs/*REPORT*.md` state that Beta 0.4.2 has not been built, signed, or distributed. The spec/verifier are source-side checks; they cannot prove the actual executable includes required license files, excludes QML/Quick/VirtualKeyboard/ReadStat/PyMuPDF, or contains the expected native versions. The earlier Alpha provenance review inspected a different executable that contained PyMuPDF and must not be treated as current evidence.
- **Evidence from repository:**
  - Workspace glob for `.exe`, `.zip`, `.msi`, `.whl`, `.dll`, `.pyd`, `.so`, `.dylib`, `.app` returned 0 files.
  - `docs/RELEASE_BUILD.md`: "no Beta 0.4.2 executable was built, so built-artifact metadata is unverified."
  - `ThirdPartyLicenses/README.txt` status: "Beta 0.4.2 has NOT been built, signed, released, or distributed."
  - `docs/RECOVERY_R8_1_R8_2_REPORT.md` section 9.
- **Applicable license provision:** Verification obligation for all applicable notices and license materials; release gate.
- **Confirmed or suspected:** Confirmed absent artifact; compliance status of future artifact unverified.
- **Severity:** MEDIUM (verification gap; blocks sign-off)
- **Recommended corrective action:** After authorization, build with the isolated locked pipeline; inspect the executable archive and PE resources; verify every required license/notice file and module; compare native binary hashes against locked wheels/PythonCore; confirm no PyMuPDF/ReadStat/QML/Quick/VirtualKeyboard/development payload; record the results.
- **Alternative resolutions:** None; artifact inspection is required before distribution.
- **Estimated implementation complexity:** Low-Medium (uses existing build/verifier plus inspection).
- **Required before public release:** Yes.

### F-09 — OpenSSL 3.5.9 exact build and NOTICE content not verified

- **Finding ID:** F-09
- **Component affected:** OpenSSL 3.5.9 bundled via CPython (`libcrypto-3.dll`, `libssl-3.dll`)
- **Exact version:** 3.5.9 (from PythonCore runtime provenance review; not verified against a built Beta 0.4.2 exe)
- **Description:** Official OpenSSL 3.5.9 `LICENSE.txt` (Apache-2.0) is present in `ThirdPartyLicenses/OpenSSL/`. Apache-2.0 also asks redistributors to retain attribution/NOTICE content where present and mark modified files. The earlier provenance review records the OpenSSL version from installed runtime checks, but the exact DLL copies in a future build and any OpenSSL `NOTICE` or third-party notices have not been verified. The OpenSSL license file also does not itself record provenance of the bundled copy.
- **Evidence from repository:**
  - `ThirdPartyLicenses/OpenSSL/LICENSE.txt`; `ThirdPartyLicenses/README.txt` item 13.
  - `ThirdPartyLicenses/README.txt` unresolved question: "verify the exact OpenSSL copy shipped with the built CPython/PySide6 binaries and any third-party code notice obligations not covered by the project LICENSE.txt."
  - `docs/KNOWN_LIMITATIONS.md` and R8 report list exact runtime provenance/OpenSSL notices as open.
- **Applicable license provision:** Apache-2.0 §4 (license copy, attribution/NOTICE retention, modification marking).
- **Confirmed or suspected:** Suspected/partial; license text present, exact build/NOTICE verification pending.
- **Severity:** MEDIUM
- **Recommended corrective action:** Verify the OpenSSL version and source of the built `libcrypto-3.dll`/`libssl-3.dll`; check the OpenSSL 3.5.9 distribution for a NOTICE file; record provenance and include any required attribution.
- **Alternative resolutions:** None needed beyond verification.
- **Estimated implementation complexity:** Low.
- **Required before public release:** Yes (verification).

### F-10 — CPython incorporated library versions not verified against final artifact

- **Finding ID:** F-10
- **Component affected:** CPython 3.15.2 runtime and native extensions (`libffi`, `bzip2`, `zlib-ng`, `liblzma`, `mpdecimal`, `Expat`, `Zstandard`, Unicode data, `sqlite3`, OpenSSL)
- **Exact version:** CPython 3.15.2; component versions partially recorded in the earlier provenance review (Expat 2.9.0, libmpdec 4.0.0, zlib-ng 1.3.1, SQLite 3.53.4, OpenSSL 3.5.9)
- **Description:** `ThirdPartyLicenses/Python/LICENSE.txt` includes CPython's notices for incorporated software, which is the right primary document. However, exact compiled versions and provenance for some incorporated native libraries in `python315.dll` and `.pyd` extensions are not established for the current build, and some notices are version-dependent (bzip2, liblzma/XZ, zlib-ng, Zstandard, libffi). This is a verification gap rather than a confirmed missing license.
- **Evidence from repository:**
  - `ThirdPartyLicenses/Python/LICENSE.txt`.
  - `Code clean up files/URV-runtime-provenance.md` tables list `libffi-8.dll` version unknown, bzip2 exact linked version not established, liblzma version unknown, zstd version unknown, zlib-ng, libmpdec, Expat.
  - `ThirdPartyLicenses/README.txt` item 1 and "Additional bundled/compiled runtime components".
- **Applicable license provision:** PSF-2.0 and the incorporated libraries' permissive notice requirements (MIT/BSD/zlib/bzip2/Unicode).
- **Confirmed or suspected:** Suspected/partial.
- **Severity:** MEDIUM
- **Recommended corrective action:** Record the exact CPython build source (PythonCore 3.15.2) and inspect final binary versions/resources; confirm CPython LICENSE.txt covers those components and add any missing notice if a component's license requires attribution not present.
- **Alternative resolutions:** None needed beyond verification.
- **Estimated implementation complexity:** Low.
- **Required before public release:** Verify before release.

### F-11 — `ThirdPartyLicenses/README.txt` contains inaccurate or outdated statements

- **Finding ID:** F-11
- **Component affected:** Recipient-facing license inventory (`ThirdPartyLicenses/README.txt`)
- **Exact version:** Beta 0.4.2 source inventory
- **Description:** The recipient README is useful, but parts are inaccurate or outdated:
  - It says `pypdfium2/BUILD_LICENSES/**` contains "40 files"; the wheel and `ThirdPartyLicenses/` contain 34 files.
  - It describes mtdxpdf as requiring an SBOM; the installed mtdxpdf 0.4.0 wheel includes `sboms/dxpdf.cyclonedx.json` (not copied).
  - It states "No executable has been built" (accurate), but also describes the folder as "recipient-accessible license inventory for the proposed Windows Beta 0.4.2 distribution", which may read as a finished compliance package even though unresolved blockers are listed later.
  - It labels `LicenseRef-Qt-Commercial.txt` under Qt/PySide6 files without making clear to a recipient that the file does not grant a commercial license.
- **Evidence from repository:** `ThirdPartyLicenses/README.txt` item 3 ("40 files"), item 12, header/status section; actual file count: 34 `BUILD_LICENSES` files (verified by `find ... | wc -l`); installed `mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json`.
- **Applicable license provision:** Documentation accuracy supporting notice obligations; inaccurate notices can undermine compliance evidence.
- **Confirmed or suspected:** Confirmed.
- **Severity:** MEDIUM
- **Recommended corrective action:** Correct counts and wording when assembling the final notice package; include the SBOM-derived mtdxpdf/cryptography notices; keep the blocker list until resolved; regenerate README as part of the notice-building step (not by hand in this audit).
- **Alternative resolutions:** Replace the free-text README with a generated `THIRD-PARTY-NOTICES` index in the remediation step.
- **Estimated implementation complexity:** Low.
- **Required before public release:** Yes (correct before shipping).

### F-12 — pypdfium2 copyright attribution text has placeholders

- **Finding ID:** F-12
- **Component affected:** pypdfium2 5.16.0
- **Exact version:** 5.16.0
- **Description:** The wheel's `LICENSES/BSD-3-Clause.txt` is a template with `Copyright (c) <year> <owner>.` placeholders, and the recipient materials contain no pypdfium2 copyright/author line (the project metadata shows SPDX copyright `2026 geisserml <geisserml@gmail.com>` and the package is dual `Apache-2.0`/`BSD-3-Clause`). If URV relies on the BSD-3-Clause option, the copyright notice should identify the copyright holder; the Apache-2.0 option requires license text and attribution notices (and no NOTICE file is present in the wheel's LICENSES directory).
- **Evidence from repository:** `ThirdPartyLicenses/pypdfium2/LICENSES/BSD-3-Clause.txt` first line; installed `pypdfium2-5.16.0.dist-info/METADATA` lines 66-67 and licensing section lines 875-891; `ThirdPartyLicenses/README.txt` item 3.
- **Applicable license provision:** BSD-3-Clause §2 (reproduce copyright notice); Apache-2.0 §4 (attribution).
- **Confirmed or suspected:** Confirmed placeholder; practical risk low because pypdfium2 is dual-licensed and PDFium's own BSD text (`BUILD_LICENSES/pdfium.txt`, `Copyright 2014 The PDFium Authors`) is present.
- **Severity:** LOW
- **Recommended corrective action:** Add a short pypdfium2 attribution/copyright notice (author/project and SPDX license choice) to the notices package; choose Apache-2.0 or BSD-3-Clause explicitly in the notice documentation.
- **Alternative resolutions:** Rely on the Apache-2.0 option and include its license text plus attribution; document the choice.
- **Estimated implementation complexity:** Low.
- **Required before public release:** Recommended.

### F-13 — `assets/logo.png` has unverified provenance and is bundled

- **Finding ID:** F-13
- **Component affected:** `assets/logo.png`
- **Exact version:** File present in repository (1,186,439 bytes; 1254x1254 RGB PNG; no PNG text metadata)
- **Description:** `urv.spec` bundles every `.png` file under `assets/`. `assets/logo.png` is not referenced by production source, docs, or build scripts. Its origin and license are undocumented. It is not described in `docs/RELEASE_BUILD.md` (which describes `urv.ico` and `urv.svg` only).
- **Evidence from repository:** `assets/` contains `logo.png`, `urv.ico`, `urv.svg`; `urv.spec` resource allowlist includes `.png`; grep for `logo.png` returned no references; PNG metadata has no text chunks.
- **Applicable license provision:** Unknown; if third-party, notice/license obligations apply.
- **Confirmed or suspected:** Confirmed unreferenced and unverified.
- **Severity:** LOW
- **Recommended corrective action:** Confirm the file was created for URV (and record copyright), or remove it from `assets/` or add an explicit exclusion in the spec. Update asset documentation.
- **Alternative resolutions:** Keep if confirmed original; exclude from bundle if not needed.
- **Estimated implementation complexity:** Low.
- **Required before public release:** Recommended.

### F-14 — macOS prototype build bypasses Qt license inventory checks

- **Finding ID:** F-14
- **Component affected:** `urv_macos.spec`, `packaging/build_macos.py`
- **Exact version:** Development prototype config (not a production release)
- **Description:** `build_macos.py` defines `PROTOTYPE_QT_LICENSE_EXCEPTIONS` for `pyside6_essentials`, `pyside6_pdf`, `shiboken6` and calls `verify_inventory(..., prototype_qt_license_exception=True)`. It prints a prominent "INTERNAL macOS PROTOTYPE ONLY - DO NOT DISTRIBUTE" warning. The exception only applies when `sys.platform == "darwin"`. It is documented as a temporary exception with a TODO ("Resolve Qt licensing validation before any public distribution").
- **Evidence from repository:** `packaging/build_macos.py` lines 30-33 and 67-74; `docs/MACOS_DEVELOPMENT_BUILD.md`.
- **Applicable license provision:** LGPLv3 notice/source/relinking obligations if a macOS prototype were distributed.
- **Confirmed or suspected:** Confirmed; risk controlled by warning and platform restriction but no technical block.
- **Severity:** LOW
- **Recommended corrective action:** Keep the prototype non-distributed; either harden the build to refuse distribution artifacts or mark the prototype output clearly and remove the exception before any macOS public release.
- **Alternative resolutions:** Do not distribute macOS prototype builds.
- **Estimated implementation complexity:** Low.
- **Required before public release:** No (macOS prototype only); required before any macOS distribution.

### F-15 — Internal `_Tracker.xlsx` is stale and contradictory

- **Finding ID:** F-15
- **Component affected:** `ThirdPartyLicenses/_Tracker.xlsx`
- **Exact version:** Working file in repository
- **Description:** The workbook contains stale rows: "PyMuPDF | Ongoing | URV will be open source on GitHub"; "MS Runtime DLL | Review Complete | ... No unresolved blocker identified"; "mtdxpdf | Ongoing | Need to contact supplier"; "PySide6 / Qt | Ongoing | URV will be open source on GitHub". It contradicts `ThirdPartyLicenses/README.txt` (which lists MS runtime, Qt, mtdxpdf as unresolved) and records an unconfirmed open-source plan. It is explicitly excluded from packaging by `urv.spec` and asserted excluded in `test_release_build.py`.
- **Evidence from repository:** Workbook dump (2026-12-28); `urv.spec` `_Tracker.xlsx` exclusion; `ThirdPartyLicenses/README.txt`; `test_release_build.py`.
- **Applicable license provision:** Internal record hygiene; not a recipient-facing document.
- **Confirmed or suspected:** Confirmed.
- **Severity:** LOW
- **Recommended corrective action:** Update or archive the tracker after the license route is decided; keep it excluded from distribution; do not treat its status rows as compliance evidence.
- **Alternative resolutions:** Replace with a simple Markdown decision log.
- **Estimated implementation complexity:** Low.
- **Required before public release:** No (excluded), but recommended to correct before recording compliance decisions.

### F-16 — PyMuPDF historical references only; no active violation found

- **Finding ID:** F-16
- **Component affected:** Historical PyMuPDF/MuPDF references
- **Exact version:** Not active; historical Alpha artifact contained PyMuPDF/MuPDF 1.28.2 per `Code clean up files/URV-runtime-provenance.md`
- **Description:** PyMuPDF/MuPDF is not in active dependencies, installed packages, source imports, or build configurations. Current source uses Qt PDF, pypdfium2, pypdf, and mtdxpdf. Historical references remain in docs, the internal tracker, and static-check guard code. No current executable or distribution directory exists to inspect; the old Alpha executable is not in the workspace and must not be distributed under its AGPL/commercial terms.
- **Evidence from repository:** See audit section 7; `requirements*.lock`, `urv.spec`, `dev/.venv`, `static_checks.py` lines 268-278, git history.
- **Applicable license provision:** AGPL-3.0 (historical Alpha only) or Artifex commercial license; not applicable to current source.
- **Confirmed or suspected:** Confirmed not active.
- **Severity:** INFORMATIONAL
- **Recommended corrective action:** Keep the static-check guard; verify the built artifact has no `pymupdf`/MuPDF modules or binaries; do not distribute historical Alpha executables.
- **Alternative resolutions:** None.
- **Estimated implementation complexity:** Low (covered by artifact verification).
- **Required before public release:** No active issue; artifact check required.

### F-17 — Origin of eCTD v4 context labels is not documented

- **Finding ID:** F-17
- **Component affected:** `config/ectd_v4_contexts.json` (bundled)
- **Exact version:** File present at HEAD
- **Description:** The file maps OIDs to lower-case eCTD v4 context labels (for example `ich_2`: "m2 common technical document summaries"). Some text looks like headings from ICH eCTD v4 specifications/controlled terminology. The repository does not state whether the labels were transcribed from an ICH publication or independently authored. If copied from an ICH document, review ICH's copyright/use terms.
- **Evidence from repository:** `config/ectd_v4_contexts.json`; `urv.spec` bundles `config/ectd_v4_contexts.json`.
- **Applicable license provision:** Potentially ICH document copyright/terms; not established.
- **Confirmed or suspected:** Suspected only; may be purely factual/independently authored.
- **Severity:** INFORMATIONAL
- **Recommended corrective action:** Record the source/authoring method for the label file. If transcribed from an ICH publication, confirm reuse terms or replace with independently authored descriptions.
- **Alternative resolutions:** Keep as project-authored if that is the actual origin.
- **Estimated implementation complexity:** Low.
- **Required before public release:** No, but confirm during documentation cleanup.

### F-18 — Qt PDF trademark guidance should be reviewed

- **Finding ID:** F-18
- **Component affected:** URV marketing/UI text about PDF features
- **Exact version:** Qt 6.12 documentation
- **Description:** Qt's "Notes about PDF Licensing" page states that Adobe places restrictions on use of its trademarks (including logos) with PDF, for example "Adobe PDF." URV uses generic "PDF" terms in its UI/docs; no Adobe marks were found, but the final product naming/help text should avoid implying Adobe affiliation.
- **Evidence from repository:** `docs/RELEASE_BUILD.md`, source UI strings use "PDF" generically; Qt page https://doc.qt.io/qt-6/pdf-licensing.html.
- **Applicable license provision:** Trademark law/Adobe trademark guidelines, not a copyright license.
- **Confirmed or suspected:** Informational.
- **Severity:** INFORMATIONAL
- **Recommended corrective action:** Review product/help/marketing text for Adobe PDF trademark usage before public release.
- **Alternative resolutions:** Avoid Adobe-branded marks; use generic "PDF" wording.
- **Estimated implementation complexity:** Low.
- **Required before public release:** No (recommended review).

### F-19 — No automated notice/SBOM assembly in the build pipeline

- **Finding ID:** F-19
- **Component affected:** Build and release process
- **Exact version:** Current pipeline (`build_release.py`, `urv.spec`, `static_checks.py`)
- **Description:** The build captures `components.json` (all build-venv packages) and `bundled-resources.json` (planned names), and copies declared license files. It does not assemble notices from the cryptography/mtdxpdf SBOMs, generate a release-level notice document, or produce a standardized SBOM for the artifact. This makes manual omissions likely (as seen in F-02 to F-04).
- **Evidence from repository:** `packaging/build_release.py`, `urv.spec`, `packaging/build_macos.py`; `docs/RELEASE_BUILD.md` ("not a standardized SBOM").
- **Applicable license provision:** Process control supporting notice obligations.
- **Confirmed or suspected:** Confirmed process gap.
- **Severity:** LOW
- **Recommended corrective action:** Add a small notice-assembly step or checklist to the release process; records the artifact SBOM/hash list and validates that all required notice files exist in the release folder.
- **Alternative resolutions:** Manual checklist with review; less robust.
- **Estimated implementation complexity:** Low-Medium.
- **Required before public release:** No (recommended).

---

## 3. Unresolved questions requiring legal or external advice

1. **LGPLv3 §4(d) for a one-file executable.** Does a release package containing URV source, Qt source/written offer, build scripts, and instructions satisfy the relinking/replacement requirement for a PyInstaller one-file executable, or is an onedir layout or different packaging required? (Legal review; technical packaging analysis can support it.)
2. **Scope of "Corresponding Application Code"** for a Python application using PySide6/Qt (Python source plus build scripts, or more).
3. **Commercial Qt license status.** Is any commercial Qt entitlement held for URV? No evidence exists in the repository. If not, the LGPLv3/open-source route must be used or a license purchased.
4. **GPL compatibility of URV's chosen open-source license.** If URV is released as open source, confirm the chosen license is GPLv3-compatible and whether any bundled permissive/native component creates incompatible terms (none identified so far; `self_cell` has an Apache-2.0 option; Qt GPL-only modules remain excluded).
5. **MPL-2.0 obligations for Public Suffix List data inside Qt6Network.dll.** Confirm whether URV must provide the PSL data source or a written offer, and how to document it.
6. **Microsoft VC++ runtime redistribution.** Confirm entitlement and any notice requirements for the exact DLL versions shipped.
7. **mtdxpdf native content.** Confirm from the supplier or build artifacts whether `skia-bindings` bundles Skia and which third-party libraries inside Skia require notices; verify the SBOM covers every statically linked component.
8. **OpenSSL 4.1.1 and Rust crate NOTICE files.** Confirm whether any compiled component has a NOTICE file requiring reproduction.
9. **ICH eCTD v4 label reuse** in `config/ectd_v4_contexts.json`.
10. **Adobe PDF trademark usage** in product/marketing text.

---

## 4. Open-source vs. proprietary impact on findings

- If URV is released as a GPLv3-compatible open-source application with complete source, F-01's source-offer/relinking burden decreases substantially, but F-02, F-03, F-04, F-05, F-06, and F-11 remain and must be fixed. The LGPLv3 notice/text requirements remain.
- If URV is released as free or commercial proprietary software, F-01 requires the full LGPLv3 compliance package (source offer or delivered Qt source, documented relinking, notices) or a commercial Qt license. F-06 (recipient-facing notices), F-02, F-03, F-04, F-05, and F-07 remain.
- In all models, the technical fixes (artifact verification, notice assembly, `logo.png` provenance, tracker cleanup, PyMuPDF artifact check) are the same.

---

## 5. Remediation implementation update (2026-12-28, F-02 to F-06)

Source-side corrective action was implemented after this audit. Sections 1 to 4 remain the audit snapshot. No dependency, lock file, `urv.spec`, application feature, or URV licensing model changed; no commit or push was made; no executable was built, so F-08 and packaged-artifact evidence remain open and public distribution is still not supported.

| Finding | Final status | Short evidence |
| --- | --- | --- |
| F-02 | PARTIALLY RESOLVED | 55 Qt third-party attributions (44 exact 6.12.0-tag, 9 Qt PDF, 2 llvmpipe/LLVM) plus MPL-2.0/LGPL/shipped-inventory files; Qt PDF/opengl32sw versions from 6.12.1-labeled docs; artifact matching and F-01/F-07/D-4 open |
| F-03 | PARTIALLY RESOLVED | mtdxpdf SBOM + 130 Rust component license sets + Skia license and 9 third-party notices; fork-maintainer confirmation of exact Skia build contents and artifact check open |
| F-04 | PARTIALLY RESOLVED | cryptography SBOMs + OpenSSL 4.1.1 license/NOTICE check + 40 Rust component license sets; `self_cell` Apache-2.0 documented; artifact/legal review open |
| F-05 | PARTIALLY RESOLVED | 22 expected DLLs inventoried with hashes/signers; Microsoft terms review written; licensed Visual Studio entitlement, Qt-signed copy review, built-artifact DLL set open |
| F-06 | PARTIALLY RESOLVED | `packaging/notice_package.py` assembly/verification integrated in `build_release.py`; manifest has 255 components and 321 files (319 mirrored); verified source-side; real executable build not run |

### F-02 — Qt third-party notices: PARTIALLY RESOLVED

- **Original issue:** Qt 6.12.0 third-party notices, license texts, and MPL-2.0/PSL source statement were missing (see F-02 above).
- **Corrective action taken:** Created a Qt third-party catalogue scoped to shipped modules: 44 entries from exact Qt 6.12.0 source tags (`qtbase`, `qtimageformats`), 9 Qt PDF entries and 2 `opengl32sw.dll` entries (Mesa llvmpipe, LLVM) from Qt 6.12 online attribution pages (site label 6.12.1), 6 non-Windows exclusions with reasons, MPL-2.0 source statement, separate LGPLv3 obligations list, expected bundle inventory, and hashed `components.json`. Qt PDF libpng page 404 was replaced by the qtbase v6.12.0 libpng notice with a note. Updated README item 2, `build_release.py` required paths, and the notice package.
- **Files created or modified:** `ThirdPartyLicenses/Qt/third-party/{README.md,components.json,MPL-2.0-SOURCE-STATEMENT.md,LGPL-OBLIGATIONS.md,SHIPPED-INVENTORY.md}`, `attribution/*.txt` (55); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** Exact tag versions differ from current 6.12.1 docs (for example libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2, TinyCBOR 7.0, MD4C 0.5.3) and were used for exact-tag entries; `components.json` holds raw tag/revision sources and hashes; wheels contain only `LicenseRef-Qt-Commercial.txt` and no SBOM.
- **Tests performed:** `static_checks.py` PASS; third-party material/spec selection and notice-package tests pass; no compiled Qt artifact to inspect.
- **Remaining obligations:** Exact Qt 6.12.0 SBOM for Qt PDF and `opengl32sw.dll`; built Qt file list matching (F-08); LGPLv3 compliance (F-01); licensing model/Qt route (F-07); MPL-2.0 counsel review (D-4).
- **Final status:** PARTIALLY RESOLVED.

### F-03 — mtdxpdf native notices: PARTIALLY RESOLVED

- **Original issue:** mtdxpdf SBOM was not preserved; Skia and about 130 Rust crate notices were missing (see F-03 above).
- **Corrective action taken:** Preserved SBOM; mapped all 130 declared components with selected license texts and authors/copyright (docs.rs crate archives; repository texts where archives lacked files); recorded selection rule and `brotli-decompressor` BSD-3-Clause fallback; added Skia BSD-3 license and DEPS-pinned notices for FreeType, HarfBuzz, ICU, Expat, libjpeg-turbo, libpng, zlib, Wuffs; recorded `skia-bindings` metadata `m145-0.92.0`, rust-skia commit `319323662b1685a112f5459850463271d984b156`, and `_native.pyd` string corroboration. Checked the public mtdxpdf 0.4.0 sdist (PyPI owner MtRick, source github.com/mtt-mtt/dxpdf-mt, commit 68fef23c0f564418c67805281ede7d3189f39bb4; SHA-256 961878866e6c1b905d896903200b77fb1c5fee25e749f925768949ca9f496068): skia-safe 0.93.1 features are embed-freetype, textlayout, and svg, plus gl on Windows (defaults binary-cache, embed-icudtl, pdf); the notice was corrected from the earlier no-GPU statement. nerdy.pro replied on 2026-12-29 that mtdxpdf is not theirs and looks like a fork of dxpdf; the fork maintainer is the correct contact and no request has been sent to them yet.
- **Files created or modified:** `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`; `ThirdPartyLicenses/mtdxpdf/third-party/` (README.md, components.json, 130 license sets/132 files, skia/NOTICE.md, skia/LICENSE.txt, 9 skia/licenses files); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `ThirdPartyLicenses/_Tracker.xlsx`.
- **Supporting evidence:** SBOM SHA-256 `8cba424927a72ca8120804be428ad5f0d405d7f27824206dade5adacd2850e7b`, 130 components; selected licenses 119 MIT, 4 BSD-3-Clause, 2 Apache-2.0, 1 BSD-3-Clause AND MIT, 1 Zlib, 1 ISC, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0.
- **Tests performed:** Notice package includes 130 Rust and 9 Skia components with non-empty notices; static checks and release tests pass; no built artifact.
- **Remaining obligations:** Fork-maintainer confirmation (mtt-mtt/dxpdf-mt) of exact Skia build/prebuilt binary composition and any additional Skia third-party code (upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork, not theirs; request to the fork maintainer not yet sent); built-artifact verification (F-08); legal review.
- **Final status:** PARTIALLY RESOLVED.

### F-04 — cryptography native notices: PARTIALLY RESOLVED

- **Original issue:** Wheel SBOMs not collected; OpenSSL 4.1.1 and 40 Rust crate notices missing; OpenSSL provenance/NOTICE unrecorded (see F-04 above).
- **Corrective action taken:** Copied both wheel SBOMs; recorded OpenSSL 4.1.1 source URL/SHA-256/build flags; included OpenSSL 4.1.1 `LICENSE.txt` and recorded that NOTICE is absent (HTTP 404); mapped all 40 components with selected license texts/authors; documented `self_cell` 1.3.0 Apache-2.0 selection from `Apache-2.0 OR GPL-2.0-only`; noted seven workspace crates use project `LICENSE.APACHE`; kept separate from CPython OpenSSL 3.5.9.
- **Files created or modified:** `ThirdPartyLicenses/cryptography/sboms/{sbom.json,cryptography-rust.cyclonedx.json}`; `ThirdPartyLicenses/cryptography/third-party/` (README.md, components.json, openssl/LICENSE.txt, 40 license sets/41 files); `ThirdPartyLicenses/README.txt`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** OpenSSL source SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`, flags `no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit`, win64; Rust SBOM SHA-256 `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079`; selected licenses 27 MIT, 9 Apache-2.0, 2 BSD-3-Clause, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0; OpenSSL LICENSE.txt 10,175 bytes SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`.
- **Tests performed:** Notice package includes both SBOMs, OpenSSL license, and 40 Rust components; static checks and release tests pass; no built artifact.
- **Remaining obligations:** Built-artifact verification of `_rust.pyd` (F-08); legal review of notices/NOTICE obligations (D-7).
- **Final status:** PARTIALLY RESOLVED.

### F-05 — Microsoft VC++ runtime: PARTIALLY RESOLVED

- **Original issue:** No local inventory or terms/entitlement record; tracker said Review Complete while README said unresolved (see F-05 above).
- **Corrective action taken:** Inventoried 20 wheel DLLs (10 PySide6 + 10 shiboken6) with versions, Authenticode status, signer, and SHA-256, plus 2 PythonCore DLLs from prior provenance; reviewed Microsoft Visual Studio 2022 redistributable and C++ redistribution pages; documented `VC\redist` permission, `debug_nonredist` exclusion, licensed-Visual-Studio-user limitation, app-local vs. central deployment, signing split (3 Microsoft-signed, 7 Qt-signed per wheel), missing local REDIST byte comparison, and version differences; updated README item 16 and tracker row.
- **Files created or modified:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** 20 hashed wheel rows (14.44.35211.0 except `vcamp140`/`vcomp140` 14.24.28127.4) plus 2 PythonCore rows (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` 14.51.36247.0); Microsoft URL citations and quoted terms; no `debug_nonredist` files.
- **Tests performed:** Static checks and release tests confirm presence, required-path inclusion, and notice-package inclusion; no built executable.
- **Remaining obligations:** Owner confirmation of licensed Visual Studio redistribution entitlement (D-5); legal review of Qt-signed copies against unmodified-file terms; built-artifact DLL set verification (F-08); mixed-version decision.
- **Final status:** PARTIALLY RESOLVED.

### F-06 — Recipient notice package: PARTIALLY RESOLVED

- **Original issue:** No release-level `THIRD-PARTY-NOTICES/` folder/file was generated; notices hidden in the one-file executable; dialogs lacked a concrete pointer (see F-06 above).
- **Corrective action taken:** Added standard-library-only `packaging/notice_package.py` with deterministic assembly and verification; integrated into `build_release.build()` beside `dist/URV.exe` and added `--verify-notice-package`; output contains README.md, THIRD-PARTY-LICENSES.md, licenses/ mirror (319 files; excludes `_Tracker.xlsx`, `.gitkeep`, dotfiles, `~$`), and manifest.json (schema `urv-third-party-notices/1`, 255 components, 321 hashed files, exclusions, unresolved obligations F-01 to F-07, MPL-2.0 source-availability entry); extended required notice paths; updated About/Help dialogs and tests; documented in `docs/RELEASE_BUILD.md`.
- **Files created or modified:** `packaging/notice_package.py` (new); `packaging/build_release.py`; `desktop_app.py`; `test_document_viewer_dock.py`; `test_release_build.py`; `static_checks.py`; `docs/RELEASE_BUILD.md`; `ThirdPartyLicenses/README.txt`.
- **Supporting evidence:** Reproducible byte-identical re-assembly; verification checks required files, schema, sizes/hashes, extra/internal files, unique component ids/entries, notice existence, runtime-lock and build-metadata match, excluded components (PyMuPDF, MuPDF, ReadStat, PyQt5/6, PySide2, NumPy, Narwhals), mandatory notices, and source-mirror equality; no internal tracker in package.
- **Tests performed:** `static_checks.py` PASS; four new notice-package tests and existing spec/license tests pass; About/Help tests pass; source-side `release_smoke` passes (15 checks including Qt startup, PDF viewing, DOCX conversion). No isolated executable build was possible (PyInstaller/pefile absent from dev venv; release build requires isolated Windows x64 CPython 3.15), so build-time assembly was not executed against a real executable.
- **Remaining obligations:** Run isolated hash-locked build; confirm `dist/THIRD-PARTY-NOTICES/` is generated and verified next to real `URV.exe`; compare built file inventory to the manifest; record signed-artifact evidence (F-08); add recipient release README if an archive is assembled. Automated verification is not legal approval.
- **Final status:** PARTIALLY RESOLVED.

**Other gaps touched:** F-11 partially corrected (`ThirdPartyLicenses/README.txt`: `BUILD_LICENSES` 40 to 34, updated statuses); F-15 partially corrected (tracker rows updated; still excluded); F-19 partially addressed (notice assembly/verification added; no standardized artifact SBOM). F-01, F-07, F-08, F-09, F-10, F-12, F-13, F-14, F-16, F-17, F-18 remain open or unmodified. This update is not legal advice and does not clear URV for public distribution.

---

## 6. Owner licensing decision update (2026-12-29, F-07)

The owner decided that URV will be open source under GPL-3.0-or-later. Root `LICENSE` (GNU GPL version 3 text), root `README.md` (notice, SPDX identifier, copyright), and `docs/DECISIONS.md` record the decision. The internal tracker, `ThirdPartyLicenses/README.txt`, the Qt licence-catalogue status, and the notice package were updated to match.

**F-07 — URV licence and distribution model: PARTIALLY RESOLVED.** The original issue (no licence file; undecided model; unconfirmed tracker note) is addressed by an explicit owner decision and licence documents. It is not RESOLVED because public source publication and counsel confirmation of licence compatibility (D-3) remain open.

**F-01 — Qt/PySide6 compliance: open.** The open-source route is selected, which changes the expected source-availability approach, but URV still needs published source and build instructions and the remaining Qt notices and relinking/source-availability materials. No executable was built. F-02 to F-06 are unchanged (PARTIALLY RESOLVED). URV remains **NOT CLEARED for public distribution**; this note is not legal advice.
