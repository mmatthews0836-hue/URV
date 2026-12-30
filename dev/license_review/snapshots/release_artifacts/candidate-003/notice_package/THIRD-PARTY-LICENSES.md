# URV third-party license index

Generated component index for the URV third-party notice package. Full license texts and attribution files are under `licenses/`. Machine-readable records with SHA-256 hashes are in `manifest.json`.

## URV licence

URV is licensed under GPL-3.0-or-later (SPDX identifier `GPL-3.0-or-later`), Copyright (C) 2026 Michael Matthews. The full, unchanged licence text is in `LICENSE` at the root of this notice package, copied from the repository root `LICENSE`. Candidate-001's frozen snapshot omitted it; candidate-002 regenerated the package with it on 2026-12-30. Public source publication is complete (GitHub repository public at 1130ed6); counsel review of licence compatibility remains open (F-07).

## Qt/PySide6/shiboken6 LGPLv3 notice

URV uses Qt 6.12.0 (PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0) under the GNU Lesser General Public License version 3 (LGPL-3.0). Qt is Copyright (C) The Qt Company Ltd. and other contributors. The LGPL-3.0 and GPL-3.0 licence texts are in `licenses/Qt/`; Qt third-party notices are in `licenses/Qt/third-party/`; the written source offer and rebuild/relinking instructions are in `licenses/Qt/SOURCE-OFFER.md` and `licenses/Qt/BUILD-AND-RELINK.md`. Counsel review of the Qt licence option and combined-work structure (D-3) remains open (F-01 partially resolved).

## Python runtime packages

| Package | Version | License | Key license materials |
| --- | --- | --- | --- |
| cffi | 2.1.1 | MIT-0 | `licenses/cffi/LICENSE` |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | `licenses/cryptography/LICENSE`, `licenses/cryptography/LICENSE.APACHE`, `licenses/cryptography/LICENSE.BSD` (+7 more) |
| defusedxml | 0.7.1 | PSF-2.0 | `licenses/defusedxml/LICENSE` |
| et-xmlfile | 2.0.0 | MIT | `licenses/et_xmlfile/LICENCE.rst`, `licenses/et_xmlfile/LICENCE.python`, `licenses/et_xmlfile/AUTHORS.txt` |
| mtdxpdf | 0.4.0 | MIT (plus bundled third-party notices) | `licenses/mtdxpdf/LICENSE`, `licenses/mtdxpdf/fonts/README.md`, `licenses/mtdxpdf/third-party/README.md` (+4 more) |
| olefile | 0.47 | BSD (package metadata) | `licenses/olefile/olefile-0.47.dist-info/LICENSE.txt`, `licenses/olefile/olefile/LICENSE.txt`, `licenses/olefile/olefile/doc/License.html` (+1 more) |
| openpyxl | 3.1.5 | MIT | `licenses/openpyxl/LICENCE.rst` |
| pycparser | 3.12 | BSD-3-Clause | `licenses/pycparser/LICENSE` |
| pypdf | 7.3.1 | BSD-3-Clause | `licenses/pypdf/LICENSE` |
| pypdfium2 | 5.16.0 | BSD-3-Clause AND Apache-2.0 AND CC-BY-4.0 AND bundled component licenses | `licenses/pypdfium2/LICENSES/BSD-3-Clause.txt`, `licenses/pypdfium2/LICENSES/Apache-2.0.txt`, `licenses/pypdfium2/LICENSES/CC-BY-4.0.txt` (+1 more) |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt`, `licenses/Qt/GPL-3.0-only.txt` (+4 more) |
| PySide6_Pdf | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (plus Qt PDF third-party components) | `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt`, `licenses/Qt/GPL-3.0-only.txt` (+4 more) |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt`, `licenses/Qt/GPL-3.0-only.txt` (+3 more) |

## Runtime, Qt/PySide6, OpenSSL, SQLite, PyInstaller, and Microsoft components

| Component | Version | License | Status | License materials |
| --- | --- | --- | --- | --- |
| CPython | 3.15.2 | PSF-2.0 plus incorporated-component notices in licenses/Python/LICENSE.txt | included | `licenses/Python/LICENSE.txt` |
| Microsoft Visual C++ Runtime | 14.44.35211.0 (bundled wheel DLLs; vcamp140/vcomp140 wheel copies 14.24.28127.4 are not bundled); 14.51.36247.0 (PythonCore) | Microsoft Software License Terms (redistribution limited to licensed Visual Studio users) | open: D-5 entitlement and legal review of Qt-signed copies (F-05 technical work complete) | `licenses/Microsoft/MSVC-RUNTIME.md` |
| OpenSSL (CPython runtime copy) | 3.5.9 | Apache-2.0 | included | `licenses/OpenSSL/LICENSE.txt` |
| OpenSSL (cryptography native extension copy) | 4.1.1 | Apache-2.0 | included | `licenses/cryptography/third-party/openssl/LICENSE.txt`, `licenses/cryptography/third-party/openssl/AUTHORS.md`, `licenses/cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md` (+1 more) |
| PyInstaller (bootloader) | 6.22.3 | GPL-2.0-or-later with bootloader exception | included | `licenses/PyInstaller/COPYING.txt` |
| PyInstaller Community Hooks | 2026.9 | GPL-2.0-or-later (standard hooks); Apache-2.0 (runtime hooks) | included | `licenses/PyInstaller/hooks-contrib-LICENSE.txt` |
| Qt / PySide6 / shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (commercial alternative; entitlement not evidenced) | open: LGPLv3 obligations under F-01 | `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt`, `licenses/Qt/GPL-3.0-only.txt` (+2 more) |
| SQLite | 3.53.4 | Public domain | included | `licenses/SQLite/NOTICE.txt` |

## Qt 6.12.0 third-party components (F-02)

Qt Core, GUI, Network, and Image Formats entries come from the exact Qt 6.12.0 source tags plus official Qt 6.12.0 CycloneDX SBOMs (`qtbase`, `qtimageformats`); Qt PDF 6.140.0 entries come from `qt/qtwebengine` tag v6.140.0 and `qtwebengine-chromium` commit e2b413ea... (Chromium 140.0.7339.264); `opengl32sw.dll` is recorded as Mesa 11.2.2 / LLVM 3.6.2. Candidate-001 inspection matched 145 Qt entries to the locked wheels (25 top-level files, 21 plugins, 99 translations; `QtSvg.pyd` absent); `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report 6.140.0.0, matching Qt PDF 6.140.0 and the `PySide6_Pdf==6.12.0.140` pin. All technical notices are included; counsel review of the MPL-2.0 source statement remains open (D-4). See `licenses/Qt/third-party/README.md`, `licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md`, and separate LGPLv3 obligations (`licenses/Qt/third-party/LGPL-OBLIGATIONS.md`; F-01 open).

| Component | Module | Version | License | Attribution file |
| --- | --- | --- | --- | --- |
| LLVM Attribution | Additional | LLVM 3.6.2 | NCSA and BSD | `licenses/Qt/third-party/attribution/additional-llvm.txt` |
| Mesa llvmpipe | Additional | Mesa 11.2.2 | MIT and BSL-1.0 | `licenses/Qt/third-party/attribution/additional-llvmpipe.txt` |
| Abseil | Qt PDF | revision 56945519b5d17dcec0982ac6cdf4b6420f03c9c3 | Apache-2.0 | `licenses/Qt/third-party/attribution/qtpdf-abseil.txt` |
| Anti-Grain Geometry | Qt PDF | 2.3 | MIT License | `licenses/Qt/third-party/attribution/qtpdf-anti-grain-geometry.txt` |
| The Chromium Project | Qt PDF | 140.0.7339.264 (patched up to 157.0.8103.50) | BSD-3-Clause | `licenses/Qt/third-party/attribution/qtpdf-chromium.txt` |
| fast_float | Qt PDF | 7.0.0 | MIT | `licenses/Qt/third-party/attribution/qtpdf-fast-float.txt` |
| FreeType | Qt PDF | VER-2-13-3-307-g27c1cb10a (CPE 2.13.3) | FTL | `licenses/Qt/third-party/attribution/qtpdf-freetype.txt` |
| ICU | Qt PDF | 74.2 (74-2) | MIT (Chromium README.chromium listing); full ICU LICENSE text included | `licenses/Qt/third-party/attribution/qtpdf-icu.txt` |
| libjpeg-turbo | Qt PDF | 3.1.0 | IJG, BSD-3-Clause, Zlib | `licenses/Qt/third-party/attribution/qtpdf-libjpeg-turbo.txt` |
| libpng | Qt PDF | 1.6.59 | libpng License and PNG Reference Library version 2 (Libpng AND libpng-2.0) | `licenses/Qt/third-party/attribution/qtpdf-libpng.txt` |
| Little CMS | Qt PDF | 2.15 | MIT License | `licenses/Qt/third-party/attribution/qtpdf-little-cms.txt` |
| PDFium | Qt PDF | Chromium 140 snapshot | BSD-3-Clause | `licenses/Qt/third-party/attribution/qtpdf-pdfium.txt` |
| zlib | Qt PDF | 1.3.1 | Zlib | `licenses/Qt/third-party/attribution/qtpdf-zlib.txt` |
| BLAKE2 (reference implementation) | qtcore | commit ed1974ea83433eba7b2d95c5dcd9ac33cb847913 | Creative Commons Zero v1.0 Universal or Apache License 2.0 | `licenses/Qt/third-party/attribution/qtcore-blake2.txt` |
| Efficient Binary-Decimal and Decimal-Binary Conversion Routines for IEEE Doubles | qtcore | 3.4.0 | BSD 3-clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtcore-doubleconversion.txt` |
| Easing Equations by Robert Penner | qtcore | not stated in attribution metadata | BSD 3-clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtcore-easing.txt` |
| MD4 | qtcore | not stated in attribution metadata | Public Domain | `licenses/Qt/third-party/attribution/qtcore-md4.txt` |
| MD5 | qtcore | not stated in attribution metadata | Public Domain | `licenses/Qt/third-party/attribution/qtcore-md5.txt` |
| PCRE2 | qtcore | 10.48 | BSD 3-clause "New" or "Revised" License with PCRE2 binary-like Packages Exception | `licenses/Qt/third-party/attribution/qtcore-pcre2.txt` |
| PCRE2 - Stack-less Just-In-Time Compiler | qtcore | 10.48 | BSD 2-clause "Simplified" License | `licenses/Qt/third-party/attribution/qtcore-pcre2-sljit.txt` |
| Secure Hash Algorithms SHA-384 and SHA-512 | qtcore | not stated in attribution metadata | BSD 3-clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtcore-rfc6234.txt` |
| Secure Hash Algorithm SHA-1 | qtcore | not stated in attribution metadata | Public Domain | `licenses/Qt/third-party/attribution/qtcore-sha1.txt` |
| Secure Hash Algorithm SHA-3 - brg_endian | qtcore | 1.0.0 | BSD 2-clause "Simplified" License | `licenses/Qt/third-party/attribution/qtcore-sha3-endian.txt` |
| Secure Hash Algorithm SHA-3 - Keccak | qtcore | 3.2 | Creative Commons Zero v1.0 Universal | `licenses/Qt/third-party/attribution/qtcore-sha3-keccak.txt` |
| SipHash Algorithm | qtcore | not stated in attribution metadata | Creative Commons Zero v1.0 Universal | `licenses/Qt/third-party/attribution/qtcore-siphash.txt` |
| Apache Tika MimeType Definitions | qtcore | commit c29724782854bb5a319f4a1940d0828a58ace3f9 | Apache License 2.0 | `licenses/Qt/third-party/attribution/qtcore-tika-mimetypes.txt` |
| TinyCBOR | qtcore | 7.0 | MIT License | `licenses/Qt/third-party/attribution/qtcore-tinycbor.txt` |
| tl::expected | qtcore | commit 41d3e1f48d682992a2230b2a715bca38b848b269 | Creative Commons Zero v1.0 Universal | `licenses/Qt/third-party/attribution/qtcore-tlexpected.txt` |
| Unicode Character Database (UCD) | qtcore | 36 | Unicode License Agreement - Data Files and Software (2016) | `licenses/Qt/third-party/attribution/qtcore-unicode-character-database.txt` |
| Unicode Common Locale Data Repository (CLDR) | qtcore | v48.2 | Unicode License v3 | `licenses/Qt/third-party/attribution/qtcore-unicode-cldr.txt` |
| Data Compression Library (zlib) | qtcore | 1.3.2 | zlib License | `licenses/Qt/third-party/attribution/qtcore-zlib.txt` |
| Adobe Glyph List For New Fonts | qtgui | 1.7 | BSD 3-Clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtgui-aglfn.txt` |
| D3D12 Memory Allocator | qtgui | v3.1.0 | MIT License | `licenses/Qt/third-party/attribution/qtgui-d3d12memoryallocator.txt` |
| Emoji Segmenter | qtgui | 0.4.0 | Apache License 2.0 | `licenses/Qt/third-party/attribution/qtgui-emoji-segmenter.txt` |
| Freetype 2 | qtgui | 2.14.3 | Freetype Project License or GNU General Public License v2.0 only | `licenses/Qt/third-party/attribution/qtgui-freetype.txt` |
| Freetype 2 - Bitmap Distribution Format (BDF) support | qtgui | not stated in attribution metadata | MIT License | `licenses/Qt/third-party/attribution/qtgui-freetype-bdf.txt` |
| Freetype 2 - Portable Compiled Format (PCF) support | qtgui | not stated in attribution metadata | MIT License and MIT Open Group variant | `licenses/Qt/third-party/attribution/qtgui-freetype-pcf.txt` |
| Freetype 2 - zlib | qtgui | not stated in attribution metadata | zlib License | `licenses/Qt/third-party/attribution/qtgui-freetype-zlib.txt` |
| Anti-aliasing rasterizer from FreeType 2 | qtgui | not stated in attribution metadata | Freetype Project License or GNU General Public License v2.0 only | `licenses/Qt/third-party/attribution/qtgui-grayraster.txt` |
| HarfBuzz-NG | qtgui | 14.5.0 | MIT License | `licenses/Qt/third-party/attribution/qtgui-harfbuzz-ng.txt` |
| sRGB color profile icc file | qtgui | not stated in attribution metadata | International Color Consortium License | `licenses/Qt/third-party/attribution/qtgui-icc-srgb-color-profile.txt` |
| LibJPEG-turbo | qtgui | 3.2.0 | Independent JPEG Group License and BSD 3-Clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtgui-libjpeg.txt` |
| LibPNG | qtgui | 1.6.58 | libpng License and PNG Reference Library version 2 | `licenses/Qt/third-party/attribution/qtgui-libpng.txt` |
| MD4C | qtgui | 0.5.3 | MIT License | `licenses/Qt/third-party/attribution/qtgui-md4c.txt` |
| OpenGL ES 2 Headers | qtgui | Revision 27673 | MIT License | `licenses/Qt/third-party/attribution/qtgui-opengl-es2-headers.txt` |
| OpenGL Headers | qtgui | Revision 27684 | MIT License | `licenses/Qt/third-party/attribution/qtgui-opengl-headers.txt` |
| Pixman | qtgui | 0.17.12 | MIT License | `licenses/Qt/third-party/attribution/qtgui-pixman.txt` |
| Mipmap generator for D3D12 | qtgui | commit 0aa79bad78992da0b6a8279ddb9002c1753cb849 | MIT License | `licenses/Qt/third-party/attribution/qtgui-rhi-miniengine-d3d12-mipmap.txt` |
| Smooth Scaling Algorithm | qtgui | not stated in attribution metadata | BSD 2-clause "Simplified" License and Imlib2 License | `licenses/Qt/third-party/attribution/qtgui-smooth-scaling-algorithm.txt` |
| Vulkan API Registry | qtgui | 1.4.308 | Apache License 2.0 or MIT License | `licenses/Qt/third-party/attribution/qtgui-vulkan-xml-spec.txt` |
| Vulkan Memory Allocator | qtgui | 3.3.0 | MIT License | `licenses/Qt/third-party/attribution/qtgui-vulkanmemoryallocator.txt` |
| WebGradients | qtgui | not stated in attribution metadata | MIT License | `licenses/Qt/third-party/attribution/qtgui-webgradients.txt` |
| Wintab API | qtgui | not stated in attribution metadata | LCS-Telegraphics License | `licenses/Qt/third-party/attribution/qtgui-wintab.txt` |
| X Server helper | qtgui | not stated in attribution metadata | X11 License and Historical Permission Notice and Disclaimer | `licenses/Qt/third-party/attribution/qtgui-xserverhelper.txt` |
| XSVG | qtgui | not stated in attribution metadata | Historical Permission Notice and Disclaimer - sell variant | `licenses/Qt/third-party/attribution/qtgui-xsvg.txt` |
| TIFF Software Distribution (libtiff) | qtimageformats | 4.7.2 | libtiff License | `licenses/Qt/third-party/attribution/qtimageformats-libtiff.txt` |
| WebP (libwebp) | qtimageformats | 1.6.0 | BSD 3-clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtimageformats-libwebp.txt` |
| libpsl - C library to handle the Public Suffix List | qtnetwork | commit 664f3dc85259ec65e30248a61fa1c45b7b0e4c3f | BSD 3-clause "New" or "Revised" License | `licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt` |
| The Public Suffix List | qtnetwork | 2026-05-14_08-35-31_UTC | Mozilla Public License 2.0 | `licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt` |

Non-Windows Qt components excluded from the Windows notice set: android-native-style (Android plugin), forkfd (Unix), android-gradle-wrapper (Android packaging), dejayvu (WebAssembly), xcb-xinput (XCB plugin), and qeventdispatcher_cf (macOS). Qt modules not shipped by URV are also excluded.

## mtdxpdf 0.4.0: Rust crates, Skia, and Skia third-party components (F-03)

The mtdxpdf SBOM lists 130 components for all targets and build dependencies; all 130 are documented here as a conservative superset, and `woofwoof` 1.0.2's bundled Google WOFF2 C++ license is included with its license set. The Windows Skia composition was verified on 2026-12-29 from rust-skia source, the published 0.93.1 Windows prebuilt archive (key `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout`, SHA-256 `a67adec6...`), and installed `dxpdf/_native.pyd`: the archive's `icudtl.dat` (`9ae98c06...`) is embedded byte-for-byte, prebuilt libraries contain only Skia modules plus Expat, HarfBuzz, ICU, libjpeg-turbo, libpng, Wuffs, and zlib, and FreeType is stripped on Windows MSVC. Candidate-001 inspection matched `_native.pyd` SHA-256 `aa66e2dc...` and embedded SBOM hash `8cba4249...` to locked inputs; its frozen snapshot predates the WOFF2 license and completed Qt set. Technical notice/composition work is complete; legal review remains open. See `licenses/mtdxpdf/third-party/README.md` and `licenses/mtdxpdf/third-party/skia/NOTICE.md`.

| Component | Version | Declared license | Selected license | License files |
| --- | --- | --- | --- | --- |
| adler2 | 2.0.1 | 0BSD OR MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/adler2-2.0.1/LICENSE-MIT` |
| aho-corasick | 1.1.4 | Unlicense OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/aho-corasick-1.1.4/LICENSE-MIT` |
| alloc-no-stdlib | 2.0.4 | BSD-3-Clause | BSD-3-Clause | `licenses/mtdxpdf/third-party/licenses/alloc-no-stdlib-2.0.4/LICENSE` |
| alloc-stdlib | 0.2.4 | BSD-3-Clause | BSD-3-Clause | `licenses/mtdxpdf/third-party/licenses/alloc-stdlib-0.2.4/LICENSE` |
| allocator-api2 | 0.2.21 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/allocator-api2-0.2.21/LICENSE-MIT` |
| anstream | 1.0.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/anstream-1.0.0/LICENSE-MIT` |
| anstyle-parse | 1.0.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/anstyle-parse-1.0.0/LICENSE-MIT` |
| anstyle-query | 1.1.5 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/anstyle-query-1.1.5/LICENSE-MIT` |
| anstyle-wincon | 3.0.11 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/anstyle-wincon-3.0.11/LICENSE-MIT` |
| anstyle | 1.0.14 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/anstyle-1.0.14/LICENSE-MIT` |
| arrayvec | 0.7.8 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/arrayvec-0.7.8/LICENSE-MIT` |
| autocfg | 1.5.1 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/autocfg-1.5.1/LICENSE-MIT` |
| base64 | 0.22.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/base64-0.22.1/LICENSE-MIT` |
| bindgen | 0.72.1 | BSD-3-Clause | BSD-3-Clause | `licenses/mtdxpdf/third-party/licenses/bindgen-0.72.1/LICENSE` |
| bitflags | 1.3.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/bitflags-1.3.2/LICENSE-MIT` |
| bitflags | 2.13.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/bitflags-2.13.1/LICENSE-MIT` |
| brotli-decompressor | 4.0.3 | BSD-3-Clause OR MIT | BSD-3-Clause | `licenses/mtdxpdf/third-party/licenses/brotli-decompressor-4.0.3/LICENSE` |
| brotli | 7.0.0 | BSD-3-Clause AND MIT | BSD-3-Clause AND MIT | `licenses/mtdxpdf/third-party/licenses/brotli-7.0.0/LICENSE.BSD-3-Clause`, `licenses/mtdxpdf/third-party/licenses/brotli-7.0.0/LICENSE.MIT` |
| bumpalo | 3.20.3 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/bumpalo-3.20.3/LICENSE-MIT` |
| bytemuck | 1.25.2 | Zlib OR Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/bytemuck-1.25.2/LICENSE-MIT` |
| bytemuck_derive | 1.11.0 | Zlib OR Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/bytemuck_derive-1.11.0/LICENSE-MIT` |
| cc | 1.4.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/cc-1.4.0/LICENSE-MIT` |
| cexpr | 0.6.0 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/cexpr-0.6.0/LICENSE-MIT` |
| cfg-if | 1.0.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/cfg-if-1.0.4/LICENSE-MIT` |
| clang-sys | 1.8.1 | Apache-2.0 | Apache-2.0 | `licenses/mtdxpdf/third-party/licenses/clang-sys-1.8.1/LICENSE.txt` |
| clap | 4.6.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/clap-4.6.4/LICENSE-MIT` |
| clap_builder | 4.6.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/clap_builder-4.6.2/LICENSE-MIT` |
| clap_derive | 4.6.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/clap_derive-4.6.4/LICENSE-MIT` |
| clap_lex | 1.1.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/clap_lex-1.1.0/LICENSE-MIT` |
| colorchoice | 1.0.5 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/colorchoice-1.0.5/LICENSE-MIT` |
| crc32fast | 1.5.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/crc32fast-1.5.0/LICENSE-MIT` |
| defmt-macros | 1.1.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/defmt-macros-1.1.1/LICENSE-MIT` |
| defmt-parser | 1.0.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/defmt-parser-1.0.0/LICENSE-MIT` |
| defmt | 1.1.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/defmt-1.1.1/LICENSE-MIT` |
| displaydoc | 0.2.6 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/displaydoc-0.2.6/LICENSE-MIT` |
| either | 1.17.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/either-1.17.0/LICENSE-MIT` |
| env_filter | 2.0.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/env_filter-2.0.0/LICENSE-MIT` |
| env_logger | 0.11.11 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/env_logger-0.11.11/LICENSE-MIT` |
| equivalent | 1.0.2 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/equivalent-1.0.2/LICENSE-MIT` |
| euclid | 0.22.14 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/euclid-0.22.14/LICENSE-MIT` |
| filetime | 0.2.29 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/filetime-0.2.29/LICENSE-MIT` |
| find-msvc-tools | 0.1.9 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/find-msvc-tools-0.1.9/LICENSE-MIT` |
| flate2 | 1.1.9 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/flate2-1.1.9/LICENSE-MIT` |
| fnv | 1.0.7 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/fnv-1.0.7/LICENSE-MIT` |
| foldhash | 0.1.5 | Zlib | Zlib | `licenses/mtdxpdf/third-party/licenses/foldhash-0.1.5/LICENSE` |
| fontcull-font-types | 0.10.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-font-types-0.10.2/LICENSE-MIT` |
| fontcull-klippa | 0.1.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-klippa-0.1.2/LICENSE` |
| fontcull-read-fonts | 0.38.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-read-fonts-0.38.0/LICENSE-MIT` |
| fontcull-skrifa | 0.39.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-skrifa-0.39.2/LICENSE-MIT` |
| fontcull-write-fonts | 0.44.3 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-write-fonts-0.44.3/LICENSE-MIT` |
| fontcull | 2.0.1 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/fontcull-2.0.1/LICENSE` |
| glob | 0.3.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/glob-0.3.4/LICENSE-MIT` |
| hashbrown | 0.15.5 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/hashbrown-0.15.5/LICENSE-MIT` |
| hashbrown | 0.17.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/hashbrown-0.17.1/LICENSE-MIT` |
| heck | 0.5.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/heck-0.5.0/LICENSE-MIT` |
| indexmap | 2.14.0 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/indexmap-2.14.0/LICENSE-MIT` |
| indoc | 2.0.7 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/indoc-2.0.7/LICENSE-MIT` |
| is_terminal_polyfill | 1.70.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/is_terminal_polyfill-1.70.2/LICENSE-MIT` |
| itertools | 0.13.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/itertools-0.13.0/LICENSE-MIT` |
| itoa | 1.0.18 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/itoa-1.0.18/LICENSE-MIT` |
| jiff-core | 0.1.0 | Unlicense OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/jiff-core-0.1.0/LICENSE-MIT` |
| jiff | 0.2.34 | Unlicense OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/jiff-0.2.34/LICENSE-MIT` |
| kurbo | 0.12.0 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/kurbo-0.12.0/LICENSE-MIT` |
| libc | 0.2.189 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/libc-0.2.189/LICENSE-MIT` |
| libloading | 0.8.9 | ISC | ISC | `licenses/mtdxpdf/third-party/licenses/libloading-0.8.9/LICENSE` |
| log | 0.4.33 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/log-0.4.33/LICENSE-MIT` |
| memchr | 2.8.3 | Unlicense OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/memchr-2.8.3/LICENSE-MIT` |
| memoffset | 0.9.1 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/memoffset-0.9.1/LICENSE` |
| minimal-lexical | 0.2.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/minimal-lexical-0.2.1/LICENSE-MIT` |
| miniz_oxide | 0.8.9 | MIT OR Zlib OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/miniz_oxide-0.8.9/LICENSE` |
| nom | 7.1.3 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/nom-7.1.3/LICENSE` |
| num-traits | 0.2.19 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/num-traits-0.2.19/LICENSE-MIT` |
| once_cell | 1.21.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/once_cell-1.21.4/LICENSE-MIT` |
| once_cell_polyfill | 1.70.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/once_cell_polyfill-1.70.2/LICENSE-MIT` |
| percent-encoding | 2.3.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/percent-encoding-2.3.2/LICENSE-MIT` |
| pkg-config | 0.3.33 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pkg-config-0.3.33/LICENSE-MIT` |
| prettyplease | 0.2.37 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/prettyplease-0.2.37/LICENSE-MIT` |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/proc-macro2-1.0.107/LICENSE-MIT` |
| pyo3-build-config | 0.24.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pyo3-build-config-0.24.2/LICENSE-MIT` |
| pyo3-ffi | 0.24.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pyo3-ffi-0.24.2/LICENSE-MIT` |
| pyo3-macros-backend | 0.24.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pyo3-macros-backend-0.24.2/LICENSE-MIT` |
| pyo3-macros | 0.24.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pyo3-macros-0.24.2/LICENSE-MIT` |
| pyo3 | 0.24.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/pyo3-0.24.2/LICENSE-MIT` |
| quick-xml | 0.39.4 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/quick-xml-0.39.4/LICENSE-MIT.md` |
| quote | 1.0.47 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/quote-1.0.47/LICENSE-MIT` |
| regex-automata | 0.4.16 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/regex-automata-0.4.16/LICENSE-MIT` |
| regex-syntax | 0.8.11 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/regex-syntax-0.8.11/LICENSE-MIT` |
| regex | 1.13.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/regex-1.13.1/LICENSE-MIT` |
| rustc-hash | 2.1.3 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/rustc-hash-2.1.3/LICENSE-MIT` |
| rustversion | 1.0.23 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/rustversion-1.0.23/LICENSE-MIT` |
| serde | 1.0.229 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/serde-1.0.229/LICENSE-MIT` |
| serde_core | 1.0.229 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/serde_core-1.0.229/LICENSE-MIT` |
| serde_derive | 1.0.229 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/serde_derive-1.0.229/LICENSE-MIT` |
| serde_json | 1.0.151 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/serde_json-1.0.151/LICENSE-MIT` |
| serde_spanned | 1.1.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/serde_spanned-1.1.1/LICENSE-MIT` |
| shlex | 1.3.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/shlex-1.3.0/LICENSE-MIT` |
| shlex | 2.0.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/shlex-2.0.1/LICENSE-MIT` |
| simd-adler32 | 0.3.10 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/simd-adler32-0.3.10/LICENSE.md` |
| skia-bindings | 0.93.1 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/skia-bindings-0.93.1/LICENSE` |
| skia-safe | 0.93.1 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/skia-safe-0.93.1/LICENSE` |
| skia-svg-macros | 0.1.0 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/skia-svg-macros-0.1.0/LICENSE` |
| smallvec | 1.15.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/smallvec-1.15.2/LICENSE-MIT` |
| strsim | 0.11.1 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/strsim-0.11.1/LICENSE` |
| syn | 2.0.119 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/syn-2.0.119/LICENSE-MIT` |
| syn | 3.0.3 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/syn-3.0.3/LICENSE-MIT` |
| tar | 0.4.46 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/tar-0.4.46/LICENSE-MIT` |
| target-lexicon | 0.13.5 | Apache-2.0 WITH LLVM-exception | Apache-2.0 WITH LLVM-exception | `licenses/mtdxpdf/third-party/licenses/target-lexicon-0.13.5/LICENSE` |
| thiserror-impl | 1.0.69 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/thiserror-impl-1.0.69/LICENSE-MIT` |
| thiserror-impl | 2.0.19 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/thiserror-impl-2.0.19/LICENSE-MIT` |
| thiserror | 1.0.69 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/thiserror-1.0.69/LICENSE-MIT` |
| thiserror | 2.0.19 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/thiserror-2.0.19/LICENSE-MIT` |
| tinyvec | 1.12.0 | Zlib OR Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/tinyvec-1.12.0/LICENSE-MIT.md` |
| tinyvec_macros | 0.1.1 | MIT OR Apache-2.0 OR Zlib | MIT | `licenses/mtdxpdf/third-party/licenses/tinyvec_macros-0.1.1/LICENSE-MIT.md` |
| toml | 1.1.3+spec-1.1.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/toml-1.1.3+spec-1.1.0/LICENSE-MIT` |
| toml_datetime | 1.1.1+spec-1.1.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/toml_datetime-1.1.1+spec-1.1.0/LICENSE-MIT` |
| toml_parser | 1.1.2+spec-1.1.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/toml_parser-1.1.2+spec-1.1.0/LICENSE-MIT` |
| toml_writer | 1.1.2+spec-1.1.0 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/toml_writer-1.1.2+spec-1.1.0/LICENSE-MIT` |
| unicode-ident | 1.0.24 | (MIT OR Apache-2.0) AND Unicode-3.0 | MIT AND Unicode-3.0 | `licenses/mtdxpdf/third-party/licenses/unicode-ident-1.0.24/LICENSE-MIT`, `licenses/mtdxpdf/third-party/licenses/unicode-ident-1.0.24/LICENSE-UNICODE` |
| unicode-normalization | 0.1.25 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/unicode-normalization-0.1.25/LICENSE-MIT` |
| unicode-properties | 0.1.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/unicode-properties-0.1.4/LICENSE-MIT` |
| unicode-segmentation | 1.13.3 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/unicode-segmentation-1.13.3/LICENSE-MIT` |
| unindent | 0.2.4 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/unindent-0.2.4/LICENSE-MIT` |
| utf8parse | 0.2.2 | Apache-2.0 OR MIT | MIT | `licenses/mtdxpdf/third-party/licenses/utf8parse-0.2.2/LICENSE-MIT` |
| windows-link | 0.2.1 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/windows-link-0.2.1/license-mit` |
| windows-sys | 0.61.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/windows-sys-0.61.2/license-mit` |
| winnow | 1.0.4 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/winnow-1.0.4/LICENSE-MIT` |
| woofwoof | 1.0.2 | MIT OR Apache-2.0 | MIT | `licenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/LICENSE-MIT`, `licenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt` |
| zip | 2.4.2 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/zip-2.4.2/LICENSE` |
| zmij | 1.0.23 | MIT | MIT | `licenses/mtdxpdf/third-party/licenses/zmij-1.0.23/LICENSE-MIT` |
| zopfli | 0.8.3 | Apache-2.0 | Apache-2.0 | `licenses/mtdxpdf/third-party/licenses/zopfli-0.8.3/COPYING` |

### Skia C++ components bundled with mtdxpdf

| Component | Version | License | License materials |
| --- | --- | --- | --- |
| Expat | 2.7.1 (Skia DEPS revision 8e49998f) | MIT | `licenses/mtdxpdf/third-party/skia/licenses/expat-COPYING.txt` |
| FreeType | not linked on Windows MSVC (embed-freetype stripped); Skia DEPS revision b91f75bd | FTL | `licenses/mtdxpdf/third-party/skia/licenses/freetype-FTL.txt` |
| HarfBuzz | 12.2.0 (Skia DEPS revision 31695252) | MIT | `licenses/mtdxpdf/third-party/skia/licenses/harfbuzz-COPYING.txt` |
| ICU | 74.2 (Skia DEPS revision 364118a1) | Unicode-3.0 | `licenses/mtdxpdf/third-party/skia/licenses/icu-LICENSE.txt` |
| libjpeg-turbo | 3.1.0 (Skia DEPS revision e14cbfaa) | IJG AND BSD-3-Clause AND Zlib | `licenses/mtdxpdf/third-party/skia/licenses/libjpeg-turbo-LICENSE.md`, `licenses/mtdxpdf/third-party/skia/licenses/libjpeg-turbo-README.ijg` |
| libpng | 1.6.53 (Skia DEPS revision 4e3f57d5) | libpng | `licenses/mtdxpdf/third-party/skia/licenses/libpng-LICENSE.txt` |
| Skia | m145-0.92.0 (upstream chrome/m145; rust-skia 0.93.1) | BSD-3-Clause | `licenses/mtdxpdf/third-party/skia/LICENSE.txt`, `licenses/mtdxpdf/third-party/skia/NOTICE.md` |
| Wuffs | 0.3.3 (Skia DEPS revision e3f919cc) | Apache-2.0 | `licenses/mtdxpdf/third-party/skia/licenses/wuffs-LICENSE.txt` |
| zlib | 1.3.0.1-motley (Skia DEPS revision 646b7f56) | Zlib | `licenses/mtdxpdf/third-party/skia/licenses/zlib-LICENSE.txt` |

## cryptography 51.0.1: OpenSSL 4.1.1 and Rust crates (F-04)

OpenSSL 4.1.1 is statically linked in cryptography's `_rust.pyd`; it is separate from the OpenSSL 3.5.9 copy in the CPython runtime. The published `openssl-4.1.1.tar.gz` source archive (SHA-256 `cb6a1080...`; 6,387 entries) has no NOTICE file; `openssl/LICENSE.txt`, `openssl/AUTHORS.md`, and `openssl/ACKNOWLEDGEMENTS.md` are included. `external/perl/Text-Template-1.56` is a build-time Perl module, not compiled into `_rust.pyd`. All 33 published crate archives were checked: no crate NOTICE file exists; `pyo3-ffi` 0.30.1 `ACKNOWLEDGEMENTS` and full Apache-2.0 text for `openssl` 0.10.82 were added; `vcpkg` and `target-lexicon` copies were corrected; `self_cell` 1.3.0 selects Apache-2.0 from `Apache-2.0 OR GPL-2.0-only`. The seven `cryptography-*` workspace crates were checked in tag 51.0.1 source. Installed `_rust.pyd` SHA-256 `2ae1a27c...` contains `OpenSSL 4.1.1 1 Dec 2026`; candidate-001 matched `_rust.pyd` and embedded SBOM/licence hashes (`07209067...`, `7d5450cb...`), but its frozen snapshot predates the four new F-04 files. Technical notice/composition work is complete; legal review remains open (F-04). See `licenses/cryptography/third-party/README.md`.

| Component | Version | Declared license | Selected license | License files |
| --- | --- | --- | --- | --- |
| asn1 | 0.25.1 | BSD-3-Clause | BSD-3-Clause | `licenses/cryptography/third-party/licenses/asn1-0.25.1/LICENSE` |
| asn1_derive | 0.25.1 | BSD-3-Clause | BSD-3-Clause | `licenses/cryptography/third-party/licenses/asn1_derive-0.25.1/LICENSE` |
| base64 | 0.23.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/base64-0.23.1/LICENSE-MIT` |
| bitflags | 2.13.2 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/bitflags-2.13.2/LICENSE-MIT` |
| cc | 1.12.0 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/cc-1.12.0/LICENSE-MIT` |
| cfg-if | 1.0.5 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/cfg-if-1.0.5/LICENSE-MIT` |
| cryptography-cffi | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-cffi-0.51.1/LICENSE-APACHE` |
| cryptography-crypto | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-crypto-0.51.1/LICENSE-APACHE` |
| cryptography-keepalive | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-keepalive-0.51.1/LICENSE-APACHE` |
| cryptography-key-parsing | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-key-parsing-0.51.1/LICENSE-APACHE` |
| cryptography-openssl | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-openssl-0.51.1/LICENSE-APACHE` |
| cryptography-x509-verification | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-x509-verification-0.51.1/LICENSE-APACHE` |
| cryptography-x509 | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | `licenses/cryptography/third-party/licenses/cryptography-x509-0.51.1/LICENSE-APACHE` |
| find-msvc-tools | 0.1.16 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/find-msvc-tools-0.1.16/LICENSE-MIT` |
| foreign-types-shared | 0.1.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/foreign-types-shared-0.1.1/LICENSE-MIT` |
| foreign-types | 0.3.2 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/foreign-types-0.3.2/LICENSE-MIT` |
| heck | 0.5.0 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/heck-0.5.0/LICENSE-MIT` |
| itoa | 1.0.19 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/itoa-1.0.19/LICENSE-MIT` |
| libc | 0.2.191 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/libc-0.2.191/LICENSE-MIT` |
| once_cell | 1.21.4 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/once_cell-1.21.4/LICENSE-MIT` |
| openssl-macros | 0.1.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/openssl-macros-0.1.1/LICENSE-MIT` |
| openssl-sys | 0.9.118 | MIT | MIT | `licenses/cryptography/third-party/licenses/openssl-sys-0.9.118/LICENSE-MIT` |
| openssl | 0.10.82 | Apache-2.0 | Apache-2.0 | `licenses/cryptography/third-party/licenses/openssl-0.10.82/LICENSE`, `licenses/cryptography/third-party/licenses/openssl-0.10.82/LICENSE-APACHE` |
| pem | 4.0.0 | MIT | MIT | `licenses/cryptography/third-party/licenses/pem-4.0.0/LICENSE.md` |
| pkg-config | 0.3.34 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pkg-config-0.3.34/LICENSE-MIT` |
| portable-atomic | 1.15.0 | Apache-2.0 OR MIT | MIT | `licenses/cryptography/third-party/licenses/portable-atomic-1.15.0/LICENSE-MIT` |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/proc-macro2-1.0.107/LICENSE-MIT` |
| pyo3-build-config | 0.30.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pyo3-build-config-0.30.1/LICENSE-MIT` |
| pyo3-ffi | 0.30.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/LICENSE-MIT`, `licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS` |
| pyo3-macros-backend | 0.30.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pyo3-macros-backend-0.30.1/LICENSE-MIT` |
| pyo3-macros | 0.30.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pyo3-macros-0.30.1/LICENSE-MIT` |
| pyo3 | 0.30.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/pyo3-0.30.1/LICENSE-MIT` |
| quote | 1.0.47 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/quote-1.0.47/LICENSE-MIT` |
| self_cell | 1.3.0 | Apache-2.0 OR GPL-2.0-only | Apache-2.0 | `licenses/cryptography/third-party/licenses/self_cell-1.3.0/LICENSE-APACHE` |
| shlex | 2.0.1 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/shlex-2.0.1/LICENSE-MIT` |
| syn | 2.0.119 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/syn-2.0.119/LICENSE-MIT` |
| syn | 3.0.10 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/syn-3.0.10/LICENSE-MIT` |
| target-lexicon | 0.13.6 | Apache-2.0 WITH LLVM-exception | Apache-2.0 WITH LLVM-exception | `licenses/cryptography/third-party/licenses/target-lexicon-0.13.6/LICENSE` |
| unicode-ident | 1.0.27 | (MIT OR Apache-2.0) AND Unicode-3.0 | MIT AND Unicode-3.0 | `licenses/cryptography/third-party/licenses/unicode-ident-1.0.27/LICENSE-MIT`, `licenses/cryptography/third-party/licenses/unicode-ident-1.0.27/LICENSE-UNICODE` |
| vcpkg | 0.2.15 | MIT OR Apache-2.0 | MIT | `licenses/cryptography/third-party/licenses/vcpkg-0.2.15/LICENSE-MIT` |

## Microsoft Visual C++ runtime (F-05)

See `licenses/Microsoft/MSVC-RUNTIME.md` for the 22 expected runtime DLLs (10 in PySide6, 10 in shiboken6, 2 from PythonCore), versions, SHA-256 hashes, Authenticode signers, the Microsoft redistribution terms review, and the open items. Candidate-001 bundles 10 of 22 (5 PySide6, 3 shiboken6, 2 root); all present hashes, versions, and signatures match (8 Microsoft-signed, 2 Qt-signed). All 8 bundled wheel DLLs, including the bundled Qt-signed `PySide6/MSVCP140_1.dll` and `MSVCP140_2.dll`, have PE payloads byte-identical to the official Microsoft 14.44.35211.0 redistributable (only the signature block differs); the 2 root files are Microsoft-signed 14.51.36247.0 from PythonCore. A scan of all 76 bundled PE entries found no import (normal or delay-load) of the 12 omitted DLLs, and packaged `--release-smoke` passed 15/15 on the build machine. Technical work is complete; open: owner confirmation of licensed Visual Studio entitlement and legal review of the two bundled Qt-signed copies against unmodified-file terms (F-05/D-5). No Microsoft license text is copied into this package.

## Excluded components

| Component | Reason |
| --- | --- |
| PyMuPDF | Removed from the current PDF stack; excluded by urv.spec and the release verifier. |
| MuPDF | Removed with PyMuPDF; no MuPDF library or license folder is distributed. |
| ReadStat | Excluded by urv.spec and the release verifier; XPORT viewing is pure Python. |
| PyQt5 | Not used; URV is a PySide6-only build and PyQt is excluded by urv.spec. |
| PyQt6 | Not used; URV is a PySide6-only build and PyQt is excluded by urv.spec. |
| PySide2 | Not used; Qt 6 / PySide6 only. |
| NumPy | Not used; excluded by urv.spec. |
| Narwhals | Not used; excluded by urv.spec. |

## Unresolved obligations

| Finding | Subject | Status | Summary |
| --- | --- | --- | --- |
| F-01 | Qt/PySide6/shiboken6 LGPLv3 compliance | partially resolved | Technical Qt compliance package complete: About and Third-Party Software dialogs state that Qt/PySide6/shiboken6 are used under LGPL-3.0 and give the Qt copyright and notice location; the LGPL-3.0/GPL-3.0 texts, 59 Qt third-party attributions, written source offer (licenses/Qt/SOURCE-OFFER.md), build/relinking instructions (licenses/Qt/BUILD-AND-RELINK.md), and notices are included. Remaining: counsel review of the Qt licence option and combined-work/relinking wording (D-3), counsel review of the MPL-2.0 source statement (D-4), and next-candidate build/artifact verification under F-08. See licenses/Qt/third-party/LGPL-OBLIGATIONS.md. |
| F-07 | URV licensing model and Qt route | partially resolved | The owner selected open source on 2026-12-29: URV is licensed under GPL-3.0-or-later (repository root LICENSE). The source notice package now includes URV's own LICENSE (F-06); candidate-001's frozen snapshot omitted it. Technical license inventory and publication-readiness review completed 2026-12-29: all locked runtime components have permissive, LGPL/GPLv3-option, or bootloader-exception license terms (Microsoft VC++ runtime remains under Microsoft terms, D-5), and candidate-001 contains no GPL-only Qt modules (QML, Quick, WebEngine, VirtualKeyboard, QtTest, QtSQL, QtDBus and other non-Essentials modules are absent). Public source publication is complete: the GitHub repository is public and main is at 1130ed6 with the source, LICENSE, README licence text, DECISIONS, build instructions, and F-02 to F-07 compliance records. Remaining: counsel review of GPL/LGPL compatibility and combined-work structure (D-3). F-01 is partially resolved only for D-3/D-4 counsel review and next-candidate refresh under F-08. |
| F-02 | Qt third-party attribution | partially resolved | 59 Qt third-party attribution files and two official Qt 6.12.0 CycloneDX SBOMs (qtbase, qtimageformats) are included. Qt Core, GUI, Network, and Image Formats entries come from the exact Qt 6.12.0 source tags (including WebGradients and XSVG); 11 Qt PDF 6.140.0 entries come from qtwebengine v6.140.0 / qtwebengine-chromium commit e2b413ea... (Chromium 140.0.7339.264; PDFium, Abseil, AGG, Chromium, fast_float, FreeType, ICU, libjpeg-turbo with IJG README.ijg, libpng 1.6.59, Little CMS, zlib); opengl32sw.dll is recorded as Mesa 11.2.2 with LLVM 3.6.2. Candidate-001 inspection matched 145 Qt entries; Qt6Pdf.dll/Qt6PdfWidgets.dll 6.140.0.0 match Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140), not a discrepancy. All technical notice, version, and provenance items are complete; counsel review of the MPL-2.0 source statement (D-4) remains open. |
| F-03 | mtdxpdf Rust/Skia notices | partially resolved | SBOM, notices for all 130 declared Rust components (including the Google WOFF2 license bundled in woofwoof 1.0.2), and Skia third-party notices are included. The Windows Skia composition was verified from rust-skia source, the published 0.93.1 prebuilt archive key 319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout (SHA-256 a67adec6...), and the installed binary: the archive icudtl.dat (SHA-256 9ae98c06...) is embedded byte-for-byte in dxpdf/_native.pyd at offset 0x1bee448; the prebuilt archive contains only Skia modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1; FreeType is stripped on Windows MSVC and absent from the archive/binary. Candidate-001 inspection matched dxpdf/_native.pyd SHA-256 aa66e2dc... and embedded SBOM hash 8cba4249... to locked inputs; its frozen snapshot predates the WOFF2 license and completed F-02 Qt set. Technical notice/composition work is complete; legal review remains open (F-03 partially resolved only for legal review). |
| F-04 | cryptography native notices | partially resolved | Wheel SBOMs, OpenSSL 4.1.1 license/AUTHORS/ACKNOWLEDGEMENTS, notices for all 40 declared Rust components (43 files, including the full Apache-2.0 text for openssl 0.10.82 and pyo3-ffi 0.30.1 ACKNOWLEDGEMENTS) are included. The OpenSSL 4.1.1 source archive was verified (SHA-256 cb6a1080...; 6,387 entries; no NOTICE file; AUTHORS.md and ACKNOWLEDGEMENTS.md included; external/perl/Text-Template is build-time only). All 33 published crate archives were checked for NOTICE/acknowledgement files; only pyo3-ffi has ACKNOWLEDGEMENTS (included); vcpkg and target-lexicon copies were corrected. The cryptography 51.0.1 source tag was checked for the seven workspace crates. Installed _rust.pyd SHA-256 2ae1a27c... contains OpenSSL 4.1.1 1 Dec 2026 and cargo paths for 9 published crates plus all 7 workspace crates; candidate-001 matched _rust.pyd and embedded SBOM/licence hashes (07209067..., 7d5450cb...). Its frozen snapshot predates the four new F-04 files. Technical notice/composition work is complete; legal review remains open (F-04 partially resolved only for legal review). |
| F-05 | Microsoft Visual C++ runtime | partially resolved | DLL inventory, Microsoft terms review, official Microsoft 14.44.35211.0 payload comparison, import scan, and build-machine runtime confirmation are documented in licenses/Microsoft/MSVC-RUNTIME.md. All 8 bundled wheel DLLs, including the two bundled Qt-signed files PySide6/MSVCP140_1.dll and MSVCP140_2.dll, have PE payloads byte-identical to the official Microsoft 14.44.35211.0 files (only the signature block differs); the 2 root VCRUNTIME140 files are 14.51.36247.0 from official PythonCore with Valid Microsoft signatures. Candidate-001 bundles 10 of 22 inventoried DLLs (5 PySide6, 3 shiboken6, 2 root; all present hashes, versions, and signatures match; 8 Microsoft-signed, 2 Qt-signed); 12 are omitted. A scan of all 76 bundled PE entries found no import (normal or delay-load) of the 12 omitted DLLs, and packaged --release-smoke passed 15/15 on the build machine. Technical work is complete; owner confirmation of licensed Visual Studio entitlement and legal review of the two bundled Qt-signed copies against unmodified-file terms remain open (F-05/D-5). |
| F-06 | Recipient notice package | partially resolved | Technical implementation complete. Assembly and verification include URV's own GPL-3.0-or-later LICENSE (an unchanged copy of repository root LICENSE, labelled in README.md, THIRD-PARTY-LICENSES.md, and manifest.json). Source verification: 259 components, 335 files, and 332 licence files. Candidate-001 verified with 255 components, 321 files, and 319 licence files, but its frozen snapshot predates F-08, lacks the root URV LICENSE, lists F-01 to F-07, and uses pre-build wording. Candidate-002 regenerated and verified the notice package on 2026-12-30 with 259 components, 335 files, and 332 licence files, including URV LICENSE and the F-01 Qt documents; the F-06 candidate refresh is complete. Candidate-001's frozen snapshot is unchanged. |
| F-08 | Built-artifact verification | partially resolved | Unsigned Beta 0.4.2 candidate built and statically inspected on 2026-12-29 (C:/URV-builds/candidate-001/dist/URV.exe; SHA-256 2a41efda...; NotSigned; headless packaged --release-smoke passed 15/15 on the build machine). Passed: PE metadata, archive/module/resource presence, prohibited-content checks, embedded/recipient licence matching, native hash matching, and CPython/SQLite/OpenSSL runtime matching. The Qt PDF 6.140.0 version/notice evidence was resolved on 2026-12-29 (F-02); F-03 technical notice and Windows Skia composition work was completed on 2026-12-29 (including the bundled WOFF2 license); F-04 technical cryptography/OpenSSL notice and source/binary composition work was completed on 2026-12-29 (including full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, crate archive checks); F-05 technical Microsoft runtime payload-comparison and import work was completed on 2026-12-29 (all 8 bundled wheel DLLs match official 14.44.35211.0 payloads after signature removal; 12 omitted DLLs are not imported; packaged smoke 15/15); F-06 technical notice-package work was completed on 2026-12-29 (URV LICENSE added at THIRD-PARTY-NOTICES/LICENSE; source package 259 components, 335 files, 332 licence files). Candidate-002 clean rebuild on 2026-12-30 (C:/URV-builds/candidate-002/dist/URV.exe; 75,870,983 bytes; SHA-256 2159b2d9...; NotSigned) contains no libcrypto-3-x64.dll/libssl-3-x64.dll and verifies its refreshed notice package (259 components, 335 files, 332 licence files; includes URV LICENSE and the F-01 Qt documents). Open: (1) clean rebuild completed 2026-12-30 by candidate-002 (build-input PATH cleanup and DLL rejection); (2) MSVC record and omitted-DLL confirmation completed 2026-12-29 (F-05 technical work complete; D-5 entitlement and legal review remain); (3) URV licence and recipient notice package refresh completed by candidate-002 (F-06 candidate refresh complete; candidate-001's frozen snapshot unchanged); (4) sign/timestamp, verify Valid, recompute hash/status; (5) run packaged --release-smoke on a clean Windows machine and inspect all 15 checks (build-machine 15/15 pass recorded 2026-12-29); (6) complete manual clean-machine checklist; (7) run final security scans and retain final signed archive/inventory. Not cleared for public distribution. |

## Source inventory notes

The source inventory at `licenses/README.txt` records evidence conventions, authentic license file sources, and unresolved questions. The automated assembly and verification of this package are not legal approval; see the unresolved obligations above and in `licenses/README.txt`.

