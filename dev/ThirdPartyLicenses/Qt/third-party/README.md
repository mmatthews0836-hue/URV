# Qt 6.12.0 third-party notices

This folder contains third-party copyright notices and license texts for the Qt 6.12.0 libraries, PySide6 bindings, plugins, and graphics fallback shipped with URV.

## Installed versions

- PySide6_Essentials 6.12.0
- PySide6_Pdf 6.12.0.140
- shiboken6 6.12.0
- Qt native binaries: 6.12.0 (PE file version 6.12.0.0 recorded in the runtime provenance review)

## Scope and method

- Included modules: Qt Core, Qt GUI, Qt Network (from qtbase), Qt Image Formats (qtimageformats), Qt PDF, and the `opengl32sw.dll` fallback (Mesa llvmpipe / LLVM). Qt Widgets, Qt PDF Widgets, and Qt Svg have no third-party entries in the official Qt 6.12 third-party list.
- Qt Core, Qt GUI, Qt Network, and Qt Image Formats entries were generated from the exact Qt 6.12.0 source tags (`qt/qtbase@v6.12.0`, `qt/qtimageformats@v6.12.0`): each `qt_attribution.json` file plus the license and copyright files it names, with `LICENSES/<LicenseId>.txt` used where no dedicated license file is named. The tag data gives versions that differ from the current online Qt 6.12.1 documentation (for example libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2, TinyCBOR 7.0, and MD4C 0.5.3). The 6.12.0 tag data is used because the installed wheels contain Qt 6.12.0.
- Qt PDF entries come from the official Qt PDF 6.12 online attribution pages (the site currently labels them 6.12.1). The PySide6 6.12.0 wheel includes no SBOM, and no v6.12.0-tagged Qt PDF attribution JSON was found in the public Qt WebEngine mirror. The Qt PDF libpng attribution URL did not resolve, so the qtbase v6.12.0 libpng notice is included as a substitute. Confirm these against a Qt 6.12.0 SBOM from a Qt Online Installer installation or configured source build before release.
- `opengl32sw.dll` entries (Mesa llvmpipe, LLVM attribution) come from the Qt 6.12 online attribution pages; those pages do not state a component version.
- The PySide6/Qt wheels contain only the 470-byte commercial-reference notice (`LicenseRef-Qt-Commercial.txt`) and no third-party notices or SBOM. The GNU license texts in the parent folder were fetched from Qt v6.12.0.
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

Also not included: Qt modules not shipped by URV (QML, Quick, WebEngine, VirtualKeyboard, SQL, Wayland Compositor, and others), and Qt Svg, Qt Widgets, and Qt PDF Widgets (no third-party entries in the official Qt 6.12 list).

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
| qtgui | Wintab API | - | LCS-Telegraphics License | `attribution/qtgui-wintab.txt` |
| qtgui | X Server helper | - | X11 License and Historical Permission Notice and Disclaimer | `attribution/qtgui-xserverhelper.txt` |
| qtimageformats | TIFF Software Distribution (libtiff) | 4.7.2 | libtiff License | `attribution/qtimageformats-libtiff.txt` |
| qtimageformats | WebP (libwebp) | 1.6.0 | BSD 3-clause "New" or "Revised" License | `attribution/qtimageformats-libwebp.txt` |
| qtnetwork | libpsl - C library to handle the Public Suffix List | commit 664f3dc85259ec65e30248a61fa1c45b7b0e4c3f | BSD 3-clause "New" or "Revised" License | `attribution/qtnetwork-libpsl.txt` |
| qtnetwork | The Public Suffix List | 2026-05-14_08-35-31_UTC | Mozilla Public License 2.0 | `attribution/qtnetwork-psl-data.txt` |
| Qt PDF | Abseil | - | Apache-2.0 | `attribution/qtpdf-abseil.txt` |
| Qt PDF | The Chromium Project | - | BSD-3-Clause | `attribution/qtpdf-chromium.txt` |
| Qt PDF | fast_float | - | MIT | `attribution/qtpdf-fast-float.txt` |
| Qt PDF | FreeType | - | FTL | `attribution/qtpdf-freetype.txt` |
| Qt PDF | ICU | - | MIT (Qt listing); Unicode License v3 text included | `attribution/qtpdf-icu.txt` |
| Qt PDF | libjpeg-turbo | - | IJG, BSD-3-Clause, Zlib | `attribution/qtpdf-libjpeg-turbo.txt` |
| Qt PDF | libpng | - | libpng / libpng-2.0 | `attribution/qtpdf-libpng.txt` |
| Qt PDF | PDFium | - | BSD-3-Clause | `attribution/qtpdf-pdfium.txt` |
| Qt PDF | zlib | - | Zlib | `attribution/qtpdf-zlib.txt` |
| Additional | Mesa llvmpipe | - | MIT and BSL-1.0 | `attribution/additional-llvmpipe.txt` |
| Additional | LLVM Attribution | - | NCSA and BSD | `attribution/additional-llvm.txt` |

## Related documents

- [MPL-2.0-SOURCE-STATEMENT.md](MPL-2.0-SOURCE-STATEMENT.md) - Public Suffix List / MPL-2.0 source information (counsel review pending).
- [LGPL-OBLIGATIONS.md](LGPL-OBLIGATIONS.md) - separate list of Qt LGPLv3/open-source obligations and open items (F-01).
- [SHIPPED-INVENTORY.md](SHIPPED-INVENTORY.md) - expected Qt files/plugins in the Windows bundle and how they map to these notices.
- `components.json` - machine-readable component, source, and hash evidence.

## Status and limitations

This folder resolves the Qt third-party attribution content part of F-02. It does not establish LGPLv3/open-source compliance for Qt/PySide6/shiboken6 (F-01 remains open and out of scope) and does not replace checking the actual built executable (no executable exists in the workspace; see F-08). The owner selected the open-source route on 2026-12-29: URV is licensed under GPL-3.0-or-later (repository root LICENSE). F-07 remains partially resolved until compatibility review and source publication are complete.

Unresolved items recorded for follow-up:
- Qt PDF attribution pages are from Qt 6.12 online documentation (labeled 6.12.1); the PySide6 6.12.0 wheels contain no SBOM and no v6.12.0-tagged Qt PDF attribution JSON was found in the public qtwebengine mirror.
- Qt PDF libpng attribution page did not resolve; qtbase v6.12.0 libpng notice used as a substitute.
- Actual built-bundle Qt file list must be matched against this notice inventory after the first isolated build (F-08).
- LGPLv3/open-source obligations for Qt/PySide6/shiboken6 remain open under F-01; the F-07 owner decision is GPL-3.0-or-later, with compatibility review and source publication pending.

