# Candidate-001 build and artifact inspection record (F-08)

Date: 2026-12-29

Status: **F-08 PARTIALLY RESOLVED.** The unsigned Beta 0.4.2 evaluation candidate was built with the isolated hash-locked pipeline and inspected statically. Its headless packaged `--release-smoke` passed 15/15 on the build machine on 2026-12-29 (F-05/F-08); it was not run as a normal GUI application. Signing, clean-environment rebuild checks, clean-machine smoke tests, and manual clean-machine checks remain open. The Qt PDF 6.140.0 version/notice question was resolved on 2026-12-29 (F-02 technical notices complete; only D-4 counsel review remains open for F-02). F-03 technical notice and Windows Skia composition work was completed on 2026-12-29 (bundled WOFF2 license added; Windows prebuilt Skia archive/binary evidence verified; only legal review remains open). F-04 technical cryptography/OpenSSL notice and source/binary composition work was completed on 2026-12-29 (full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, crate archive checks; only legal review remains open). F-05 technical Microsoft runtime payload-comparison, import, and runtime work was completed on 2026-12-29 (all 8 bundled wheel DLLs match official Microsoft 14.44.35211.0 payloads after signature removal; 12 omitted DLLs are not imported by bundled PE files; only D-5 entitlement/legal review remains open). F-06 technical notice-package work was completed on 2026-12-29: the source notice package now includes URV's own GPL-3.0-or-later LICENSE unchanged from repository root LICENSE (259 components, 333 files, 330 licence files), and the verifier requires it; F-06 remains PARTIALLY RESOLVED only for the next candidate rebuild and verification under F-08. Candidate-001's frozen notice snapshot predates the completed F-02, F-03, F-04, and F-06 source additions. URV is still **NOT CLEARED for public distribution**. This is technical evidence, not legal advice.

## Candidate build

| Item | Value |
| --- | --- |
| Source revision | `149e692` (`main`, pushed to `origin`; documentation recorded after the build is uncommitted at this record's creation) |
| Build command | `python -B dev/packaging/build_release.py --allow-unsigned-candidate --output-root "C:/URV-builds/candidate-001"` |
| Build environment | Isolated temporary virtual environment; `requirements-build-win.lock` with hashes; Windows x64; CPython 3.15.2; PyInstaller 6.22.3 |
| Pre-build validation | `pip check` passed; `validate_code.py` passed (208 files, 0 syntax errors, 0 undefined names, 127 modules, 0 import failures) |
| Executable | `C:\URV-builds\candidate-001\dist\URV.exe` |
| Executable size | 78,268,468 bytes |
| Executable SHA-256 | `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea` |
| Version metadata | FileVersion `0.4.2`; ProductVersion `0.4.2`; FileDescription `Universal Regulatory Viewer (URV)`; CompanyName `Michael Matthews`; LegalCopyright `Copyright © 2026 Michael Matthews` |
| Signature status | `NotSigned` (build metadata and independent PowerShell check) |
| Notice package | `C:\URV-builds\candidate-001\dist\THIRD-PARTY-NOTICES` |
| Build metadata | `C:\URV-builds\candidate-001\build\release` (`URV.exe.sha256`, `signature-status.txt`, `components.json`, `bundled-resources.json`) |

The SHA-256 in `build/release/URV.exe.sha256` matches an independent hash of `URV.exe`. The candidate is an evaluation build only. Signing changes the bytes, so the checksum and signature status must be regenerated after signing.

## Executable inspection

### PE metadata and archive structure

- PE machine `0x8664` (AMD64), subsystem `2` (Windows GUI), resource IDs `3`, `14`, `16`, and `24` (icon group, icon, version, manifest). The icon resources are present.
- PyInstaller archive: 592 entries, including 631 Python modules in `PYZ.pyz`. `struct` is stored as a root archive entry instead of in `PYZ.pyz`, so all 632 inventory modules are present.
- All 384 bundled resources, 76 binary entries, and 503 data entries recorded in `build/release/bundled-resources.json` are present in the archive. All required resource, module, third-party licence, and wheel licence paths from `packaging/build_release.py` are present.
- Re-running `packaging/build_release.py --verify-executable` against the candidate returned PASS.
- Forbidden/excluded content scan found no PyMuPDF/MuPDF, ReadStat/`pyreadstat`, PyQt5/PyQt6/PySide2, QML/Quick/WebEngine/VirtualKeyboard/QtTest, NumPy, Narwhals, pandas, SciPy, Matplotlib, tkinter, pytest, IPython, unittest, doctest, pip, setuptools, wheel, PyInstaller modules, test files, or `__pycache__` paths. No `debug_nonredist` file is present.

### Licence materials embedded in the executable

- 319 `ThirdPartyLicenses/` files are embedded. They match the 319 source files and the notice package mirror byte for byte (0 hash mismatches). The set excludes `_Tracker.xlsx`, dotfiles, and temporary files.
- The set includes 55 Qt attribution files, 130 mtdxpdf Rust crate licence sets (132 files), 11 Skia files, and 40 cryptography Rust crate licence sets (41 files).
- **Current source additions not in the candidate snapshot:** the completed F-02 Qt set (59 attributions, 2 official Qt 6.12.0 SBOMs), the F-03 WOFF2 notice (`mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt`, 1,090 bytes, SHA-256 `8cefe53dc80c1ac5ad0c3491da9999286433f1276044c85e3b4727f388d2619f`), and the F-04 cryptography/OpenSSL notices (`cryptography/third-party/openssl/AUTHORS.md`, `ACKNOWLEDGEMENTS.md`, `cryptography/third-party/licenses/openssl-0.10.82/LICENSE-APACHE`, and `cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS`) bring the source inventory to 330 licence files; the next build must regenerate and embed them.
- 57 wheel licence files are embedded under `licenses/`. They match both the 57 files expected from the locked package metadata and the same files in the development environment (0 mismatches).
- Recorded component hashes match the embedded copies:
  - mtdxpdf SBOM: `8cba424927a72ca8120804be428ad5f0d405d7f27824206dade5adacd2850e7b`
  - cryptography Rust SBOM: `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079`
  - OpenSSL 4.1.1 licence: `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`
- Native modules match the locked wheel inputs:
  - `dxpdf/_native.pyd`: `aa66e2dc75d17b2655bbc649c3073fe0c9577323e6901440b71d7ddd20feb6cf` (42,271,744 bytes)
  - `cryptography/hazmat/bindings/_rust.pyd`: `2ae1a27cbab160132751b03aea62b83a397ba1c050e17e786204c1061dc3468b` (10,275,328 bytes)
  - `pypdfium2_raw/pdfium.dll`: `8ce04d95762c702e1ca4ad22dc32cb3fbc196db80d77dfc9b5682059cb127eaa` (8,082,944 bytes)
  - `_cffi_backend.cp315-win_amd64.pyd`: `41f528cda715179bed45be6913f48aa07ae34c2c04f7ebbd74740632096d213d` (181,760 bytes)
- **Candidate gap (source-side F-06 fix, 2026-12-29):** The frozen candidate folder does not contain URV's own root `LICENSE` file, and the executable does not embed it as its own file. `THIRD-PARTY-NOTICES/README.md` points to the repository root `LICENSE`. The source notice package now copies the repository root `LICENSE` unchanged to `THIRD-PARTY-NOTICES/LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`), labels it in `README.md`, `THIRD-PARTY-LICENSES.md`, and `manifest.json`, and the verifier requires an exact match with the repository root `LICENSE`. The executable still does not embed URV's own licence as a separate file; the recipient notice folder supplies it. The full GPLv3 text is present as `licenses/Qt/GPL-3.0-only.txt` and `ThirdPartyLicenses/Qt/GPL-3.0-only.txt`; it has CRLF line endings (raw SHA-256 `0b383d5a63da644f628d99c33976ea6487ed89aaa59f0b3257992deac1171e6b`) and the same LF-normalized SHA-256 as root `LICENSE` (`8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`). The frozen candidate's missing URV licence file remains a candidate discrepancy; the next build must regenerate the notice package (F-06/F-08).

### Qt, PySide6, and shiboken6 files

- 145 archive entries under `PySide6/` and `shiboken6/` (140 and 5) match the locked development wheel files byte for byte (0 mismatches): 25 top-level files, 21 plugin files, and 99 translation files.
- The actual plugin set is: `generic/qtuiotouchplugin.dll`, `iconengines/qsvgicon.dll`, 10 image-format plugins (`qgif`, `qicns`, `qico`, `qjpeg`, `qpdf`, `qsvg`, `qtga`, `qtiff`, `qwbmp`, `qwebp`), `networkinformation/qnetworklistmanager.dll`, `platforms/{qdirect2d,qminimal,qoffscreen,qwindows}.dll`, `styles/qmodernwindowsstyle.dll`, and `tls/{qcertonlybackend,qopensslbackend,qschannelbackend}.dll`. This matches the expected list in `ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md`.
- Actual top-level Qt libraries: `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`, `Qt6Network.dll`, `Qt6Pdf.dll`, `Qt6PdfWidgets.dll`, `Qt6Svg.dll`, bindings for Core/Gui/Widgets/Network/Pdf/PdfWidgets, `pyside6.abi3.dll`, `opengl32sw.dll`, `shiboken6/Shiboken.pyd`, `shiboken6/shiboken6.abi3.dll`, plus the runtime DLLs listed below.
- `PySide6/QtSvg.pyd` is not in the candidate, although `SHIPPED-INVENTORY.md` listed it as expected. `Qt6Svg.dll` is present. The inventory was corrected. Qt SVG has no separate third-party attribution entries.
- PE versions: `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`, `Qt6Network.dll`, and `Qt6Svg.dll` report `6.12.0.0`. `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report `6.140.0.0` (FileVersion and ProductVersion), which matches Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (Chromium 140.0.7339.264) and the `PySide6_Pdf==6.12.0.140` pin. This is not a version discrepancy (resolved 2026-12-29, F-02).
- **Resolved 2026-12-29 (F-02):** the earlier Qt PDF/opengl32sw notice caveats are closed. Qt PDF now has 11 notices from exact `qt/qtwebengine` tag `v6.140.0` / `qtwebengine-chromium` commit `e2b413ea...` source files (including libpng 1.6.59 from Qt PDF and full IJG `README.ijg` for libjpeg-turbo 3.1.0; Anti-Grain Geometry 2.3 and Little CMS 2.15 added); `opengl32sw.dll` is recorded as Mesa llvmpipe 11.2.2 with LLVM 3.6.2 (6.12.0 installer package and binary strings); two official Qt 6.12.0 CycloneDX SBOMs are included. The candidate's frozen snapshot retains the earlier 55 Qt attribution files and 319 `ThirdPartyLicenses/` files.

### mtdxpdf / dxpdf native extension (F-03 technical update)

- `dxpdf/_native.pyd` SHA-256 `aa66e2dc75d17b2655bbc649c3073fe0c9577323e6901440b71d7ddd20feb6cf` matches the locked wheel.
- The published rust-skia 0.93.1 Windows prebuilt archive key `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout` (SHA-256 `a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3`) was identified from public rust-skia source; its `icudtl.dat` (10,468,208 bytes, SHA-256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`) is embedded byte-for-byte in the candidate's `_native.pyd` at offset `0x1bee448`. Prebuilt libs contain only Skia modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1.
- rust-skia strips `embed-freetype` on Windows MSVC (`skia_use_freetype=false`); the prebuilt archive and binary contain no FreeType code (the FTL notice is retained conservatively). WOFF2 C++ comes from `woofwoof` 1.0.2 (Google WOFF2), not Skia, and its license was added to the current source after the candidate was built. Technical notice/composition work is complete; legal review remains open.

### cryptography native extension (F-04 technical update)

- `cryptography/hazmat/bindings/_rust.pyd` SHA-256 `2ae1a27cbab160132751b03aea62b83a397ba1c050e17e786204c1061dc3468b` (10,275,328 bytes) matches the locked wheel and the candidate copy; it contains `OpenSSL 4.1.1 1 Dec 2026` and no external OpenSSL DLL name strings.
- The published `openssl-4.1.1.tar.gz` source archive (55,863,916 bytes; SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`; 6,387 entries) has no `NOTICE` file. `openssl/LICENSE.txt` (10,175 bytes; SHA-256 `7d5450cb...`), `openssl/AUTHORS.md` (1,022 bytes; SHA-256 `b9f638df...`), and `openssl/ACKNOWLEDGEMENTS.md` (159 bytes; SHA-256 `58dee457...`) are in the current source; `external/perl/Text-Template-1.56` is build-time only and not compiled into `_rust.pyd`.
- All 33 published crate archives were checked: no crate has a `NOTICE` file; `pyo3-ffi` 0.30.1 has `ACKNOWLEDGEMENTS` (source 259 bytes; SHA-256 `417ebd38...`), which was added; `openssl` 0.10.82's 618-byte `LICENSE` is a short notice, so full Apache-2.0 text was added as `LICENSE-APACHE`; `vcpkg` 0.2.15 `LICENSE-MIT` and `target-lexicon` 0.13.6 `LICENSE` copies were corrected. The 40 Rust component sets now contain 43 license/notice files. The seven `cryptography-*` 0.51.1 workspace crates were checked in tag `51.0.1` source (archive SHA-256 `3fe39579...`); no separate crate notice files exist.
- The installed `_rust.pyd` contains cargo registry paths for 9 published crate versions (`asn1` 0.25.1, `base64` 0.23.1, `itoa` 1.0.19, `once_cell` 1.21.4, `openssl-sys` 0.9.118, `openssl` 0.10.82, `pem` 4.0.0, `pyo3-ffi` 0.30.1, `pyo3` 0.30.1) and source paths for all 7 workspace crates. The 40-component set is a conservative superset; this is not a full reproducible-build proof. Technical notice/composition work is complete; legal review remains open. Candidate-001's frozen snapshot contains the earlier cryptography set (41 Rust files and `openssl/LICENSE.txt`) and predates the four new F-04 files.

### Microsoft Visual C++ runtime DLLs

The candidate contains 10 of the 22 runtime DLLs listed in `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`. All 10 present files have the recorded version and SHA-256 and a `Valid` Authenticode signature. Eight are Microsoft-signed and two are Qt-signed.

| Archive path | Version | SHA-256 | Signer | Signature |
| --- | --- | --- | --- | --- |
| `PySide6/MSVCP140.dll` | 14.44.35211.0 | `f6f1d55bfd64027820ddce48f9cd8cf46d53bfa34047e6acf4ef348d492a05cb` | Microsoft | Valid |
| `PySide6/MSVCP140_1.dll` | 14.44.35211.0 | `2be87527c41e1ba8aff48e326e0adcd4743516e0bbcc9304986c726e27de6aca` | Qt Company Oy | Valid |
| `PySide6/MSVCP140_2.dll` | 14.44.35211.0 | `6a72ed8a87eae1671640bd1ca98eccb989f1772ae46ab84594e385bf6d4ac4fb` | Qt Company Oy | Valid |
| `PySide6/VCRUNTIME140.dll` | 14.44.35211.0 | `a36e0cb185eb89533ed96d4568138f86a1315756a8b2644c5963a8ce23e32101` | Microsoft | Valid |
| `PySide6/VCRUNTIME140_1.dll` | 14.44.35211.0 | `302b1e160e858602490a55e32ae2e29ddfc0bec2a188e19550cb655cdaa58f9c` | Microsoft | Valid |
| `shiboken6/MSVCP140.dll` | 14.44.35211.0 | `1ba4d7c0a95d375da138a057a57593b33510ad5bda6c5e2686afd68faa5b4231` | Microsoft | Valid |
| `shiboken6/VCRUNTIME140.dll` | 14.44.35211.0 | `e7be9112ee9a5b9f44b44bff24cb761cca9b1ed7550b612f77b70edfcf5fdabf` | Microsoft | Valid |
| `shiboken6/VCRUNTIME140_1.dll` | 14.44.35211.0 | `f02cd4a862b85a9a3153d27e15e5a213f5df8e3d77004ed2e87b8a7e8873d97c` | Microsoft | Valid |
| `VCRUNTIME140.dll` | 14.51.36247.0 | `d1f4225df2cd877dbf130d5668a021dce3f94118455ff5ec952061c30afc9ce7` | Microsoft | Valid |
| `VCRUNTIME140_1.dll` | 14.51.36247.0 | `a7146c08f89fe5b04541ab507cdb59ff7b44534d4ba3c668a426c6450a03434e` | Microsoft | Valid |

The 12 expected files that are not bundled are `PySide6/{concrt140,msvcp140_codecvt_ids,vcamp140,vccorlib140,vcomp140}.dll` and `shiboken6/{concrt140,msvcp140_1,msvcp140_2,msvcp140_codecvt_ids,vcamp140,vccorlib140,vcomp140}.dll`. PyInstaller resolved only the DLLs needed by its binary analysis. The record distinguishes the 22 installed inputs from the 10 bundled files. Technical work is complete: all 8 bundled wheel DLLs match the official Microsoft 14.44.35211.0 PE payloads after removing the signature block (the 2 bundled Qt-signed files differ only in signature); all 76 bundled PE entries were scanned and none imports an omitted DLL (normal or delay-load); the packaged `--release-smoke` passed 15/15 on the build machine (report SHA-256 `8dc6d886...`); the candidate hash was unchanged. Remaining: entitlement (D-5) and legal review of the two bundled Qt-signed copies; clean-machine smoke remains F-08.

### Other runtime libraries

- CPython and its extension modules match the installed CPython 3.15.2 x64 files: `python315.dll` (`9862572f...`, version 3.15.2), `python3.dll`, `_sqlite3.pyd`, `_hashlib.pyd`, `_ssl.pyd`, `pyexpat.pyd`, and the other bundled `.pyd` files. `python315.dll`, `libcrypto-3.dll`, `libssl-3.dll`, `sqlite3.dll`, and `python3.dll` have Valid Python Software Foundation signatures.
- `sqlite3.dll` is version 3.53.4.0 and matches the base Python runtime (`73530e8f...`). `libffi-8.dll` matches the base Python file (`eff52743...`).
- `libcrypto-3.dll` (`75495fe0...`) and `libssl-3.dll` (`8957182a...`) match the CPython 3.15.2 runtime files and report version 3.5.9; the `libcrypto-3.dll` blob contains `OpenSSL 3.5.9`. This confirms the artifact copy matches the installed CPython runtime. The OpenSSL 3.5.9 NOTICE/provenance review (F-09) remains open.
- **Discrepancy:** the archive also contains `libcrypto-3-x64.dll` (`f8839fd7d5b5e7b1763c88705538c5762a2f97df17f37092e37de3c663f30b1e`, version 3.5.9) and `libssl-3-x64.dll` (`6af55a4d522e2cc29ff0833cad4f6f7560f8ba2d107b97990d9415c590a4224a`, version 3.5.9). Both are **NotSigned** and both came from `C:\Users\mmatt\AppData\Local\Programs\@codebufffreebuff-desktop\resources\git\ucrt64\bin`, outside the locked build inputs, as recorded in the PyInstaller `Analysis-00.toc`. They do not match the PythonCore OpenSSL copies. No archive binary imports `libssl-3-x64.dll` directly in the static import scan. These files are unrecorded in the licence inventory and must be removed or given a locked, documented source before a release candidate is accepted.

## Notice package inspection

- `packaging/notice_package.py --verify` (via `build_release.verify_notice_package`) returned `status: ok`: 255 components, 321 listed files, 319 mirrored licence files. The current source inventory adds the completed F-02 Qt set (59 Qt attributions and 2 official Qt 6.12.0 SBOMs), F-03 WOFF2 license/Skia evidence, F-04 cryptography/OpenSSL notice additions, and the F-06 URV LICENSE, and verifies with 259 components, 333 files, and 330 licence files; this candidate's frozen snapshot is unchanged (255 components, 321 files, 319 licence files).
- All 321 listed files match their manifest byte counts and SHA-256 hashes; there are no missing or extra files. Component records: 13 runtime packages, 8 runtime/infrastructure, 55 Qt third-party, 130 mtdxpdf Rust, 9 Skia, and 40 cryptography Rust. All 13 runtime package versions match `requirements-win.lock` and the build's `components.json`; no build-only package (pip, setuptools, altgraph, packaging, pefile, pyflakes, pywin32-ctypes) is recorded as a runtime package. The eight excluded component names are listed and none appears in the package.
- The notice package contains the same 319 `licenses/` files as the source `ThirdPartyLicenses/` inventory and the executable's embedded copy.
- The manifest's unresolved list contains seven findings: F-01, F-07, F-02, F-03, F-04, F-05, and F-06. It does not contain F-08 because the candidate was generated before this inspection record and before `notice_package.py` was updated for the candidate build.
- The candidate's generated `README.md` still contains pre-build wording such as "No executable has been built in this workspace", "built-artifact matching is pending", and "after the first isolated build". The candidate files and manifest are retained unchanged as the build-time snapshot. New builds will use the updated notice template.
- The candidate `THIRD-PARTY-NOTICES/` folder does not contain a root `LICENSE` file; `README.md` points to the repository root instead. See the GPL text finding above. The current source package adds `LICENSE` at the notice-package root and verifies it byte-for-byte against repository root `LICENSE`; the frozen candidate folder is unchanged.

## Open F-08 checks

1. **Clean rebuild:** remove the Freebuff Desktop Git `ucrt64\bin` directory from the build `PATH`, or lock and document the source of `libcrypto-3-x64.dll` and `libssl-3-x64.dll`; rebuild into a new output root and record the new hash, inventory, and notice comparison. Add both DLLs to the licence/provenance records if they remain. The current candidate contains unsigned OpenSSL DLLs from outside the locked inputs.
The Qt PDF version/notice check (formerly item 2) was resolved on 2026-12-29 (F-02 technical notices complete; D-4 counsel review of the MPL-2.0 source statement remains open). Open checks:

1. **Clean rebuild:** remove the Freebuff Desktop Git `ucrt64\bin` directory from the build `PATH`, or lock and document the source of `libcrypto-3-x64.dll` and `libssl-3-x64.dll`; rebuild into a new output root and record the new hash, inventory, and notice comparison. Add both DLLs to the licence/provenance records if they remain. The current candidate contains unsigned OpenSSL DLLs from outside the locked inputs.
2. **MSVC record and runtime check (completed 2026-12-29, F-05):** vendor record updated for the 10 bundled and 12 omitted inputs; import scan of all 76 bundled PE entries found no import of the omitted DLL names; packaged `--release-smoke` passed 15/15 on the build machine. Retain the open entitlement (D-5) and legal review of the two bundled Qt-signed copies (F-05); clean-machine smoke remains item 5.
3. **Notice package refresh (source-side URV licence completed 2026-12-29, F-06):** the source notice package now copies URV's GPL-3.0-or-later `LICENSE` unchanged to `THIRD-PARTY-NOTICES/LICENSE` and verifies it (current source 259 components / 333 files / 330 licence files; includes the completed 59-attribution Qt set, 2 Qt SBOMs, the F-03 WOFF2 license, the F-04 OpenSSL/Rust notice additions, and URV `LICENSE`). Regenerate the notice package for the next candidate and verify its manifest, hashes, and unresolved list; candidate-001's frozen 255/321/319 snapshot lacks the URV licence (F-06 remains only for this rebuild under F-08).
4. **Signing:** sign and timestamp `URV.exe` with an authorized trusted code-signing certificate; verify Authenticode is `Valid`; recompute `URV.exe.sha256` and `signature-status.txt` after signing; record the post-signing hash. Do not overwrite an existing signed candidate.
5. **Packaged smoke test:** run `URV.exe --release-smoke <new-report.json>` from a non-project directory on a clean Windows machine without Python, mtdxpdf, or a system VC++ runtime; retain the report and inspect all 15 checks, including `docx_viewing` through the rendered PDF path. The same command passed 15/15 on the build machine on 2026-12-29 (F-05).
6. **Manual clean-machine checks:** complete the release checklist in `docs/RELEASE_BUILD.md`: normal launch, startup notice/icon/layout, viewers, eCTD v3/v4, DOCX, reports, combined PDF, settings recovery, unavailable/unwritable paths, application-control policy, worker timeouts, and cleanup.
7. **Security and final inventory:** run approved security/AV/CVE scans on the final signed artifact; compare the final bundled resource/native file list with the notice manifest and `ThirdPartyLicenses/README.txt`; retain the final archive and post-signing checksums.

Related open items outside F-08 remain: F-01 Qt/PySide6 source and relinking package; F-03 legal review of the mtdxpdf/Skia/WOFF2 notices (technical work complete); F-04/D-7 legal review of the cryptography/OpenSSL/Rust notices (technical work complete); F-05/D-5 Microsoft entitlement and Qt-signed-copy legal review (technical work complete); F-06 recipient notice package (technical work complete; candidate refresh under F-08); F-07 technical licence-compatibility inventory and publication readiness complete and public source publication complete (GitHub repository public at 1130ed6), remaining open only for D-3 counsel review; F-09/F-10 runtime provenance/NOTICE checks. Automated checks and this inspection are not legal approval.
