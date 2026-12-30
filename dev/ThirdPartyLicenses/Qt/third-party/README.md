# Qt 6.12.0 third-party notices

This folder contains third-party copyright notices and license texts for the Qt 6.12.0 libraries, PySide6 bindings, plugins, and graphics fallback shipped with URV.

## Installed versions

- PySide6_Essentials 6.12.0
- PySide6_Pdf 6.12.0.140
- shiboken6 6.12.0
- Qt native binaries (candidate-001 inspection, 2026-12-29): `Qt6Core/Gui/Widgets/Network/Svg.dll` report 6.12.0.0; `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report **6.140.0.0**, which matches Qt PDF 6.140.0 (`PySide6_Pdf==6.12.0.140`; Qt WebEngine 6.140.0; Chromium 140.0.7339.264). Qt PDF uses separate 6.140.0 version numbering from Qt 6.12.0; this is not a version discrepancy.

## Scope and method

- Included modules: Qt Core (18 components), Qt GUI (24, including XSVG and WebGradients), Qt Network (2; from qtbase), Qt Image Formats (2; qtimageformats), Qt PDF 6.140.0 (11; from qtwebengine v6.140.0), and the `opengl32sw.dll` fallback (2; Mesa llvmpipe 11.2.2 and LLVM 3.6.2). Qt Widgets and Qt PDF Widgets have no third-party entries in the official Qt 6.12.0 SBOM. Qt Svg has no separate entries; its Qt GUI helper code (`qguisvg.cpp`, metadata QDocModule `qtsvg`) is covered by `qtgui-xsvg.txt` (SBOM target `Gui_Attribution_xsvg`).
- Qt Core, Qt GUI, Qt Network, and Qt Image Formats entries were generated from the exact Qt 6.12.0 source tags (`qt/qtbase@v6.12.0`, `qt/qtimageformats@v6.12.0`): each `qt_attribution.json` file plus the license and copyright files it names. This adds the two Qt GUI entries missing from the earlier set (`webgradients`, `xsvg`), both present in the official `qtbase-6.12.0.cdx.json` SBOM (`Gui_Attribution_webgradients`, `Gui_Attribution_xsvg`). The 6.12.0 tag data is used because the installed wheels contain Qt 6.12.0 (for example libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2, TinyCBOR 7.0, and MD4C 0.5.3).
- The official Qt 6.12.0 installer SBOMs `sboms/qtbase-6.12.0.cdx.json` and `sboms/qtimageformats-6.12.0.cdx.json` are copied into this folder. SHA-256 hashes for those two files and the four non-copied SPDX variants (`.spdx`, `.spdx.json`, `.source.spdx`) are recorded in `components.json` (`sboms`, `other_sbom_file_hashes`). The qtbase SBOM also lists Qt components not shipped by URV (for example SQLite, D-Bus, tools, and tests); the notice table covers the shipped bundle.
- Qt PDF entries (11: Abseil, Anti-Grain Geometry, Chromium, fast_float, FreeType, ICU, libjpeg-turbo, libpng, Little CMS, PDFium, zlib) were generated from the exact `qt/qtwebengine` tag `v6.140.0` and its `qtwebengine-chromium` submodule commit `e2b413ea3e2dc3c533335e12297abfda95b26cfa` (Qt PDF 6.140.0; Chromium 140.0.7339.264, patched up to 157.0.8103.50 per `CHROMIUM_VERSION`). The PySide6 wheel contains no SBOM and the open-source Qt 6.12.0 installer has no Qt PDF/WebEngine package or SBOM, so exact source-tree `README.chromium`/`README.pdfium`, license files, `version.json`, and `CHROMIUM_VERSION` metadata are the evidence. This adds Anti-Grain Geometry 2.3 and Little CMS 2.15, replaces the qtbase libpng substitute with the Qt PDF libpng 1.6.59 notice, and adds the full IJG `README.ijg` to the libjpeg-turbo 3.1.0 notice. The existing Qt PDF license texts were rechecked against the 6.140.0 source files; the ICU license text is from the 6.140.0 source `third_party/icu/LICENSE` (ICU 74.2). Version notes are recorded per component in `components.json`.
- `opengl32sw.dll` entries: Mesa llvmpipe is recorded as 11.2.2 (Qt 6.12.0 installer package `...opengl32sw-64-mesa_11_2_2-signed_sha256.7z` and `Mesa 11.2.2` binary strings) and LLVM as 3.6.2 (`LLVM 3.6.2` and `llvm-mc (based on LLVM 3.6.2)` binary strings). Both the Qt kit `opengl32sw.dll` (SHA-256 `b04de454...`) and the wheel copy (`18aedc7a...`) were checked; both have valid Qt Company signatures. The Qt 6.12 online attribution pages are labelled 6.12.1, but these versions are fixed by the 6.12.0 installer package and the binaries.
- The PySide6/Qt wheels contain only the 470-byte commercial-reference notice (`LicenseRef-Qt-Commercial.txt`) and no third-party notices or SBOM. The GNU license texts in the parent folder were fetched from Qt v6.12.0.
- Candidate-001 inspection (2026-12-29): 145 Qt/PySide6/shiboken6 entries (140 PySide6, 5 shiboken6) match the locked wheels: 25 top-level files, 21 plugins (all expected plugins), and 99 translations. `PySide6/QtSvg.pyd` is absent and has no separate third-party entry. `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` report 6.140.0.0, matching Qt PDF 6.140.0 in `PySide6_Pdf==6.12.0.140`. Evidence: `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`. The candidate's frozen snapshot embeds the earlier 55 attribution files; the next build will embed the complete 59-attribution and 2-SBOM set.
- File names are preserved where practical. Each attribution file includes the component name, version (when stated), Qt usage, license, copyright notice, full license text, and source tag/path evidence. `components.json` records SHA-256 hashes and sources.

## Excluded non-Windows components

| Component | Module | Reason for exclusion from the Windows notice set |
| --- | --- | --- |
| Native Style for Android (android-native-style) | qtgui | Android platform plugin only |
| forkfd (forkfd) | qtcore | Unix platforms only |
| Gradle wrapper (android-gradle-wrapper) | qtcore | Android packaging tool only |
| DejaVu Fonts (dejayvu) | qtgui | WebAssembly platform only |
| XCB-XInput (xcb-xinput) | qtgui | XCB (X11) platform plugin only |
| QEventDispatcher on macOS (qeventdispatcher_cf) | qtcore | macOS only |

Also not included: Qt modules not shipped by URV (QML, Quick, WebEngine, VirtualKeyboard, SQL, Wayland Compositor, and others), and Qt Widgets plus Qt PDF Widgets (no third-party entries in the official Qt 6.12.0 SBOM). Qt Svg has no separate third-party entries; the XSVG-derived code in Qt GUI (`qguisvg.cpp`, metadata QDocModule `qtsvg`) is covered by `qtgui-xsvg.txt` (SBOM target `Gui_Attribution_xsvg`).

## Components

| Module | Component | Version | License (Qt attribution) | Attribution file |
| --- | --- | --- | --- | --- |
| qtcore | BLAKE2 (reference implementation) | commit ed1974ea83433eba7b2d95c5dcd9ac33cb847913 | Creative Commons Zero v1.0 Universal or Apache License 2.0 | `attribution/qtcore-blake2.txt` |
| qtcore | Efficient Binary-Decimal and Decimal-Binary Conversion Routines for IEEE Doubles | 3.4.0 | BSD 3-clause "New" or "Revised" License | `attribution/qtcore-doubleconversion.txt` |
| qtcore | Easing Equations by Robert Penner | - | BSD 3-clause "New" or "Revised" License | `attribution/qtcore-easing.txt` |
| qtcore | MD4 | - | Public Domain | `attribution/qtcore-md4.txt` |
| qtcore | MD5 | - | Public Domain | `attribution/qtcore-md5.txt` |
| qtcore | PCRE2 | 10.48 | BSD 3-clause "New" or "Revised" License with PCRE2 binary-like Packages Exception | `attribution/qtcore-pcre2.txt` |
| qtcore | PCRE2 - Stack-less Just-In-Time Compiler | 10.48 | BSD 2-clause "Simplified" License | `attribution/qtcore-pcre2-sljit.txt` |
| qtcore | Secure Hash Algorithms SHA-384 and SHA-512 | - | BSD 3-clause "New" or "Revised" License | `attribution/qtcore-rfc6234.txt` |
| qtcore | Secure Hash Algorithm SHA-1 | - | Public Domain | `attribution/qtcore-sha1.txt` |
| qtcore | Secure Hash Algorithm SHA-3 - brg_endian | 1.0.0 | BSD 2-clause "Simplified" License | `attribution/qtcore-sha3-endian.txt` |
| qtcore | Secure Hash Algorithm SHA-3 - Keccak | 3.2 | Creative Commons Zero v1.0 Universal | `attribution/qtcore-sha3-keccak.txt` |
| qtcore | SipHash Algorithm | - | Creative Commons Zero v1.0 Universal | `attribution/qtcore-siphash.txt` |
| qtcore | Apache Tika MimeType Definitions | commit c29724782854bb5a319f4a1940d0828a58ace3f9 | Apache License 2.0 | `attribution/qtcore-tika-mimetypes.txt` |
| qtcore | TinyCBOR | 7.0 | MIT License | `attribution/qtcore-tinycbor.txt` |
| qtcore | tl::expected | commit 41d3e1f48d682992a2230b2a715bca38b848b269 | Creative Commons Zero v1.0 Universal | `attribution/qtcore-tlexpected.txt` |
| qtcore | Unicode Character Database (UCD) | 36 | Unicode License Agreement - Data Files and Software (2016) | `attribution/qtcore-unicode-character-database.txt` |
| qtcore | Unicode Common Locale Data Repository (CLDR) | v48.2 | Unicode License v3 | `attribution/qtcore-unicode-cldr.txt` |
| qtcore | Data Compression Library (zlib) | 1.3.2 | zlib License | `attribution/qtcore-zlib.txt` |
| qtgui | Adobe Glyph List For New Fonts | 1.7 | BSD 3-Clause "New" or "Revised" License | `attribution/qtgui-aglfn.txt` |
| qtgui | D3D12 Memory Allocator | v3.1.0 | MIT License | `attribution/qtgui-d3d12memoryallocator.txt` |
| qtgui | Emoji Segmenter | 0.4.0 | Apache License 2.0 | `attribution/qtgui-emoji-segmenter.txt` |
| qtgui | Freetype 2 | 2.14.3 | Freetype Project License or GNU General Public License v2.0 only | `attribution/qtgui-freetype.txt` |
| qtgui | Freetype 2 - Bitmap Distribution Format (BDF) support | - | MIT License | `attribution/qtgui-freetype-bdf.txt` |
| qtgui | Freetype 2 - Portable Compiled Format (PCF) support | - | MIT License and MIT Open Group variant | `attribution/qtgui-freetype-pcf.txt` |
| qtgui | Freetype 2 - zlib | - | zlib License | `attribution/qtgui-freetype-zlib.txt` |
| qtgui | Anti-aliasing rasterizer from FreeType 2 | - | Freetype Project License or GNU General Public License v2.0 only | `attribution/qtgui-grayraster.txt` |
| qtgui | HarfBuzz-NG | 14.5.0 | MIT License | `attribution/qtgui-harfbuzz-ng.txt` |
| qtgui | sRGB color profile icc file | - | International Color Consortium License | `attribution/qtgui-icc-srgb-color-profile.txt` |
| qtgui | LibJPEG-turbo | 3.2.0 | Independent JPEG Group License and BSD 3-Clause "New" or "Revised" License | `attribution/qtgui-libjpeg.txt` |
| qtgui | LibPNG | 1.6.58 | libpng License and PNG Reference Library version 2 | `attribution/qtgui-libpng.txt` |
| qtgui | MD4C | 0.5.3 | MIT License | `attribution/qtgui-md4c.txt` |
| qtgui | OpenGL ES 2 Headers | Revision 27673 | MIT License | `attribution/qtgui-opengl-es2-headers.txt` |
| qtgui | OpenGL Headers | Revision 27684 | MIT License | `attribution/qtgui-opengl-headers.txt` |
| qtgui | Pixman | 0.17.12 | MIT License | `attribution/qtgui-pixman.txt` |
| qtgui | Mipmap generator for D3D12 | commit 0aa79bad78992da0b6a8279ddb9002c1753cb849 | MIT License | `attribution/qtgui-rhi-miniengine-d3d12-mipmap.txt` |
| qtgui | Smooth Scaling Algorithm | - | BSD 2-clause "Simplified" License and Imlib2 License | `attribution/qtgui-smooth-scaling-algorithm.txt` |
| qtgui | Vulkan API Registry | 1.4.308 | Apache License 2.0 or MIT License | `attribution/qtgui-vulkan-xml-spec.txt` |
| qtgui | Vulkan Memory Allocator | 3.3.0 | MIT License | `attribution/qtgui-vulkanmemoryallocator.txt` |
| qtgui | WebGradients | - | MIT License | `attribution/qtgui-webgradients.txt` |
| qtgui | WebGradients | - | MIT License | `attribution/qtgui-webgradients.txt` |
| qtgui | WebGradients | - | MIT License | `attribution/qtgui-webgradients.txt` |
| qtgui | Wintab API | - | LCS-Telegraphics License | `attribution/qtgui-wintab.txt` |
| qtgui | X Server helper | - | X11 License and Historical Permission Notice and Disclaimer | `attribution/qtgui-xserverhelper.txt` |
| qtgui | XSVG | - | Historical Permission Notice and Disclaimer - sell variant | `attribution/qtgui-xsvg.txt` |
| qtgui | XSVG | - | Historical Permission Notice and Disclaimer - sell variant | `attribution/qtgui-xsvg.txt` |
| qtgui | XSVG | - | Historical Permission Notice and Disclaimer - sell variant | `attribution/qtgui-xsvg.txt` |
| qtimageformats | TIFF Software Distribution (libtiff) | 4.7.2 | libtiff License | `attribution/qtimageformats-libtiff.txt` |
| qtimageformats | WebP (libwebp) | 1.6.0 | BSD 3-clause "New" or "Revised" License | `attribution/qtimageformats-libwebp.txt` |
| qtnetwork | libpsl - C library to handle the Public Suffix List | commit 664f3dc85259ec65e30248a61fa1c45b7b0e4c3f | BSD 3-clause "New" or "Revised" License | `attribution/qtnetwork-libpsl.txt` |
| qtnetwork | The Public Suffix List | 2026-05-14_08-35-31_UTC | Mozilla Public License 2.0 | `attribution/qtnetwork-psl-data.txt` |
| Qt PDF | Abseil | revision 56945519b5d17dcec0982ac6cdf4b6420f03c9c3 | Apache-2.0 | `attribution/qtpdf-abseil.txt` |
| Qt PDF | Anti-Grain Geometry | 2.3 | MIT License | `attribution/qtpdf-anti-grain-geometry.txt` |
| Qt PDF | The Chromium Project | 140.0.7339.264 (patched up to 157.0.8103.50) | BSD-3-Clause | `attribution/qtpdf-chromium.txt` |
| Qt PDF | fast_float | 7.0.0 | MIT | `attribution/qtpdf-fast-float.txt` |
| Qt PDF | FreeType | VER-2-13-3-307-g27c1cb10a (CPE 2.13.3) | FTL | `attribution/qtpdf-freetype.txt` |
| Qt PDF | ICU | 74.2 (74-2) | MIT (Chromium README listing); full ICU LICENSE text included | `attribution/qtpdf-icu.txt` |
| Qt PDF | libjpeg-turbo | 3.1.0 | IJG, BSD-3-Clause, Zlib | `attribution/qtpdf-libjpeg-turbo.txt` |
| Qt PDF | libpng | 1.6.59 | libpng License and PNG Reference Library version 2 | `attribution/qtpdf-libpng.txt` |
| Qt PDF | Little CMS | 2.15 | MIT License | `attribution/qtpdf-little-cms.txt` |
| Qt PDF | PDFium | Chromium 140 snapshot | BSD-3-Clause | `attribution/qtpdf-pdfium.txt` |
| Qt PDF | zlib | 1.3.1 | Zlib | `attribution/qtpdf-zlib.txt` |
| Additional | Mesa llvmpipe | 11.2.2 | MIT and BSL-1.0 | `attribution/additional-llvmpipe.txt` |
| Additional | LLVM Attribution | 3.6.2 | NCSA and BSD | `attribution/additional-llvm.txt` |

## Related documents

- [MPL-2.0-SOURCE-STATEMENT.md](MPL-2.0-SOURCE-STATEMENT.md) - Public Suffix List / MPL-2.0 source information (counsel review pending).
- [LGPL-OBLIGATIONS.md](LGPL-OBLIGATIONS.md) - Qt LGPLv3 compliance status and open items (F-01).
- [SOURCE-OFFER.md](../SOURCE-OFFER.md) - Qt/PySide6/shiboken6 LGPLv3 notice, written source offer, and upstream source locations.
- [BUILD-AND-RELINK.md](../BUILD-AND-RELINK.md) - rebuild and relink URV with modified Qt/PySide6/shiboken6.
- [SHIPPED-INVENTORY.md](SHIPPED-INVENTORY.md) - inspected candidate-001 Qt files/plugins and how they map to these notices.
- `components.json` - machine-readable component, source, and hash evidence.

## Status and limitations

The Qt third-party attribution content for F-02 is complete: 59 components cover Qt Core, Qt GUI, Qt Network, Qt Image Formats, Qt PDF 6.140.0, and the `opengl32sw.dll` fallback, with two official Qt 6.12.0 CycloneDX SBOMs and full license/copyright texts. F-02 remains PARTIALLY RESOLVED only because counsel review of the MPL-2.0 source-availability statement (D-4) remains open; this folder does not give a legal conclusion on MPL-2.0 section 3.2. The technical F-01 package (LGPLv3 statement in the About/Help dialogs, source offer, build/relinking instructions, and notices) is implemented; next-candidate build/artifact verification was completed by candidate-003 on 2026-12-30. F-01 remains PARTIALLY RESOLVED only for counsel review of the Qt licence option and combined-work wording (D-3) and counsel review of the MPL-2.0 source statement (D-4). This folder does not replace checking the actual built executable.

The unsigned candidate-001 executable was statically inspected on 2026-12-29 (145 Qt entries matched the locked wheels; its frozen snapshot embeds 55 Qt attribution files and 319 `ThirdPartyLicenses/` files; see `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`). F-08 remains PARTIALLY RESOLVED for other open checks (MSVC record, signing, packaged smoke/clean-machine checks, final scans); candidate-002 and candidate-003 completed the clean rebuild and refreshed notice package on 2026-12-30; candidate-003 verified 332 embedded `ThirdPartyLicenses/` files matching the recipient mirror and source byte for byte, including the F-01 Qt documents; the Qt PDF version/notice item is resolved (see `SHIPPED-INVENTORY.md`). The owner selected the open-source route on 2026-12-29: URV is licensed under GPL-3.0-or-later (repository root LICENSE). F-07 remains partially resolved until compatibility review is complete; public source publication is complete (GitHub repository public at 1130ed6).

Open items recorded for follow-up:
- D-4: counsel review of whether the MPL-2.0 source-availability statement (`MPL-2.0-SOURCE-STATEMENT.md`) is sufficient remains open (F-02 technical notices complete).
- F-01: technical Qt compliance package complete; next-candidate build/artifact verification completed by candidate-003 on 2026-12-30; PARTIALLY RESOLVED only for D-3/D-4 counsel review.
- F-07: owner decision, technical licence-compatibility inventory/publication readiness, and public source publication complete (GitHub repository public at 1130ed6); D-3 counsel review remains pending.
- F-08: candidate-001's frozen snapshot predates the completed F-02 notice set; candidate-002 and candidate-003 (2026-12-30) completed the clean rebuild (no unsourced OpenSSL x64 DLLs) and regenerated/verified the notice package (259 components, 335 files, 332 licence files). Candidate-003 built from commit `126a65f` at `C:/URV-builds/candidate-003/dist/URV.exe` (75,872,894 bytes; SHA-256 `7a3c37a4...`; `NotSigned`) and passed independent 20-check artifact inspection, including matching embedded notices, the URV `LICENSE`, and the F-01 Qt documents. Remaining: signing, clean-machine smoke/manual checks, final scans.

