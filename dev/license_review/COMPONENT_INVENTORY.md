# URV Component Inventory

This file lists the software components found in the URV repository and in the candidate-003 evaluation build. It is an inventory for independent review. It does not decide license compliance.

## Snapshot basis

- Repository: local URV development clone, branch `main`, commit `126a65f9b4bf8167b1d601018e0726ad34331b5f`.
- Working tree status at snapshot time: `dirty` with 11 pre-existing modified tracked files. The review package itself is untracked and omitted from the source manifest.
- Source manifest: 634 Git-tracked files, 9,823,385 bytes. See `source_inventory/source_manifest.json` and `source_inventory/source_files.sha256`.
- Human-readable labels used below: **Included** means present in the candidate-003 build metadata or recipient notice manifest. **SBOM superset** means listed in a wheel SBOM but not proven to be linked or embedded in full. **Not bundled** means present in the repository or build environment but not shipped in `URV.exe`. **Unresolved** means a coverage or legal question remains open.
- Candidate-003 artifact observed: `URV.exe`, 75,883,952 bytes, SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`, Authenticode `Valid` with signer `CN=Michael Matthews` and an SSL.com timestamp. `URV.exe.sha256` now records the signed hash; the earlier unsigned hash `7a3c37a4...` is kept in `URV.exe.pre-signing.sha256`. The post-signing inspection, the owner's clean-machine decision, the final security scans, and the signed archive are recorded in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.

| Metric | Observed value |
| --- | --- |
| Git-tracked source files | 634 |
| Top-level production Python files under dev/ | 125 |
| Top-level test Python files under dev/ | 74 |
| Installed distributions in dev/.venv | 15 |
| Runtime Python packages in requirements-win.lock (excluding pyflakes) | 13 |
| Recipient notice components (candidate-003 manifest) | 259 |
| Recipient notice files (manifest entries / actual including manifest) | 335 / 336 |
| Bundled native binary entries | 74 |
| Pinned entries in requirements-win.lock (including pyflakes) | 14 |
| Bundled resource / data / module entries | 397 / 516 / 632 |

## 1. Distributed Python runtime packages

These thirteen packages are pinned in `dev/requirements-win.lock`, present in the candidate-003 notice manifest, and included in the executable's Python archive. `pyflakes` is not in this table because it is development/build-only.

| Package | Version | License basis in notice manifest | Candidate-003 status | Location / evidence |
| --- | --- | --- | --- | --- |
| cffi | 2.1.1 | MIT-0 | Included in candidate-003 | URV.exe Python archive; notices: `licenses/cffi/LICENSE` |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | Included in candidate-003 | URV.exe Python archive; notices: `licenses/cryptography/LICENSE`, `licenses/cryptography/LICENSE.APACHE` (+8 more) |
| defusedxml | 0.7.1 | PSF-2.0 | Included in candidate-003 | URV.exe Python archive; notices: `licenses/defusedxml/LICENSE` |
| et-xmlfile | 2.0.0 | MIT | Included in candidate-003 | URV.exe Python archive; notices: `licenses/et_xmlfile/LICENCE.rst`, `licenses/et_xmlfile/LICENCE.python` (+1 more) |
| mtdxpdf | 0.4.0 | MIT (plus bundled third-party notices) | Included in candidate-003 | URV.exe Python archive; notices: `licenses/mtdxpdf/LICENSE`, `licenses/mtdxpdf/fonts/README.md` (+5 more) |
| olefile | 0.47 | BSD (package metadata) | Included in candidate-003 | URV.exe Python archive; notices: `licenses/olefile/olefile-0.47.dist-info/LICENSE.txt`, `licenses/olefile/olefile/LICENSE.txt` (+2 more) |
| openpyxl | 3.1.5 | MIT | Included in candidate-003 | URV.exe Python archive; notices: `licenses/openpyxl/LICENCE.rst` |
| pycparser | 3.12 | BSD-3-Clause | Included in candidate-003 | URV.exe Python archive; notices: `licenses/pycparser/LICENSE` |
| pypdf | 7.3.1 | BSD-3-Clause | Included in candidate-003 | URV.exe Python archive; notices: `licenses/pypdf/LICENSE` |
| pypdfium2 | 5.16.0 | BSD-3-Clause AND Apache-2.0 AND CC-BY-4.0 AND bundled component licenses | Included in candidate-003 | URV.exe Python archive; notices: `licenses/pypdfium2/LICENSES/BSD-3-Clause.txt`, `licenses/pypdfium2/LICENSES/Apache-2.0.txt` (+2 more) |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Included in candidate-003 | URV.exe Python archive; notices: `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt` (+5 more) |
| PySide6_Pdf | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (plus Qt PDF third-party components) | Included in candidate-003 | URV.exe Python archive; notices: `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt` (+5 more) |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | Included in candidate-003 | URV.exe Python archive; notices: `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt` (+4 more) |

## 2. Runtime and infrastructure components

These components are recorded by the notice-package builder separately from Python distributions. They are included in or linked into candidate-003 according to the existing evidence; open legal or provenance items are noted in `COVERAGE_GAPS.md`.

| Component | Version | License basis | Status / location | Evidence |
| --- | --- | --- | --- | --- |
| CPython | 3.15.2 | PSF-2.0 plus incorporated-component notices in licenses/Python/LICENSE.txt | included; incorporated-library provenance partly open (F-10) | `licenses/Python/LICENSE.txt` |
| Microsoft Visual C++ Runtime | 14.44.35211.0 (bundled wheel DLLs; vcamp140/vcomp140 wheel copies 14.24.28127.4 are not bundled); 14.51.36247.0 (PythonCore) | Microsoft Software License Terms (redistribution limited to licensed Visual Studio users) | open: D-5 entitlement and legal review of Qt-signed copies (F-05 technical work complete) | `licenses/Microsoft/MSVC-RUNTIME.md` |
| OpenSSL (CPython runtime copy) | 3.5.9 | Apache-2.0 | included; exact build/NOTICE verification open (F-09) | `licenses/OpenSSL/LICENSE.txt` |
| OpenSSL (cryptography native extension copy) | 4.1.1 | Apache-2.0 | included | `licenses/cryptography/third-party/openssl/LICENSE.txt`, `licenses/cryptography/third-party/openssl/AUTHORS.md` (+2 more) |
| PyInstaller (bootloader) | 6.22.3 | GPL-2.0-or-later with bootloader exception | included | `licenses/PyInstaller/COPYING.txt` |
| PyInstaller Community Hooks | 2026.9 | GPL-2.0-or-later (standard hooks); Apache-2.0 (runtime hooks) | included | `licenses/PyInstaller/hooks-contrib-LICENSE.txt` |
| Qt / PySide6 / shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (commercial alternative; entitlement not evidenced) | open: LGPLv3 obligations under F-01 | `licenses/Qt/LGPL-3.0-only.txt`, `licenses/Qt/GPL-2.0-only.txt` (+3 more) |
| SQLite | 3.53.4 | Public domain | included | `licenses/SQLite/NOTICE.txt` |

## 3. Qt / PySide6 / shiboken6 third-party components

59 attribution entries cover Qt Core, GUI, Network, Image Formats, Qt PDF 6.140.0, and the `opengl32sw.dll` fallback. Versions come from the existing Qt 6.12.0 source-tag and SBOM records. Every row is included in the candidate-003 notice package; the legal questions D-3 and D-4 remain open.

| Component | Module | Version | License basis | Candidate-003 status | Evidence |
| --- | --- | --- | --- | --- | --- |
| LLVM Attribution | Additional | LLVM 3.6.2 | NCSA and BSD | Included in opengl32sw.dll fallback | `licenses/Qt/third-party/attribution/additional-llvm.txt` |
| Mesa llvmpipe | Additional | Mesa 11.2.2 | MIT and BSL-1.0 | Included in opengl32sw.dll fallback | `licenses/Qt/third-party/attribution/additional-llvmpipe.txt` |
| Abseil | Qt PDF | revision 56945519b5d17dcec0982ac6cdf4b6420f03c9c3 | Apache-2.0 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-abseil.txt` |
| Anti-Grain Geometry | Qt PDF | 2.3 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-anti-grain-geometry.txt` |
| fast_float | Qt PDF | 7.0.0 | MIT | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-fast-float.txt` |
| FreeType | Qt PDF | VER-2-13-3-307-g27c1cb10a (CPE 2.13.3) | FTL | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-freetype.txt` |
| ICU | Qt PDF | 74.2 (74-2) | MIT (Chromium README.chromium listing); full ICU LICENSE text included | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-icu.txt` |
| libjpeg-turbo | Qt PDF | 3.1.0 | IJG, BSD-3-Clause, Zlib | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-libjpeg-turbo.txt` |
| libpng | Qt PDF | 1.6.59 | libpng License and PNG Reference Library version 2 (Libpng AND libpng-2.0) | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-libpng.txt` |
| Little CMS | Qt PDF | 2.15 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-little-cms.txt` |
| PDFium | Qt PDF | Chromium 140 snapshot | BSD-3-Clause | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-pdfium.txt` |
| The Chromium Project | Qt PDF | 140.0.7339.264 (patched up to 157.0.8103.50) | BSD-3-Clause | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-chromium.txt` |
| zlib | Qt PDF | 1.3.1 | Zlib | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtpdf-zlib.txt` |
| Apache Tika MimeType Definitions | qtcore | commit c29724782854bb5a319f4a1940d0828a58ace3f9 | Apache License 2.0 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-tika-mimetypes.txt` |
| BLAKE2 (reference implementation) | qtcore | commit ed1974ea83433eba7b2d95c5dcd9ac33cb847913 | Creative Commons Zero v1.0 Universal or Apache License 2.0 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-blake2.txt` |
| Data Compression Library (zlib) | qtcore | 1.3.2 | zlib License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-zlib.txt` |
| Easing Equations by Robert Penner | qtcore | not stated in attribution metadata | BSD 3-clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-easing.txt` |
| Efficient Binary-Decimal and Decimal-Binary Conversion Routines for IEEE Doubles | qtcore | 3.4.0 | BSD 3-clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-doubleconversion.txt` |
| MD4 | qtcore | not stated in attribution metadata | Public Domain | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-md4.txt` |
| MD5 | qtcore | not stated in attribution metadata | Public Domain | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-md5.txt` |
| PCRE2 | qtcore | 10.48 | BSD 3-clause "New" or "Revised" License with PCRE2 binary-like Packages Exception | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-pcre2.txt` |
| PCRE2 - Stack-less Just-In-Time Compiler | qtcore | 10.48 | BSD 2-clause "Simplified" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-pcre2-sljit.txt` |
| Secure Hash Algorithm SHA-1 | qtcore | not stated in attribution metadata | Public Domain | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-sha1.txt` |
| Secure Hash Algorithm SHA-3 - brg_endian | qtcore | 1.0.0 | BSD 2-clause "Simplified" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-sha3-endian.txt` |
| Secure Hash Algorithm SHA-3 - Keccak | qtcore | 3.2 | Creative Commons Zero v1.0 Universal | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-sha3-keccak.txt` |
| Secure Hash Algorithms SHA-384 and SHA-512 | qtcore | not stated in attribution metadata | BSD 3-clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-rfc6234.txt` |
| SipHash Algorithm | qtcore | not stated in attribution metadata | Creative Commons Zero v1.0 Universal | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-siphash.txt` |
| TinyCBOR | qtcore | 7.0 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-tinycbor.txt` |
| tl::expected | qtcore | commit 41d3e1f48d682992a2230b2a715bca38b848b269 | Creative Commons Zero v1.0 Universal | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-tlexpected.txt` |
| Unicode Character Database (UCD) | qtcore | 36 | Unicode License Agreement - Data Files and Software (2016) | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-unicode-character-database.txt` |
| Unicode Common Locale Data Repository (CLDR) | qtcore | v48.2 | Unicode License v3 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtcore-unicode-cldr.txt` |
| Adobe Glyph List For New Fonts | qtgui | 1.7 | BSD 3-Clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-aglfn.txt` |
| Anti-aliasing rasterizer from FreeType 2 | qtgui | not stated in attribution metadata | Freetype Project License or GNU General Public License v2.0 only | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-grayraster.txt` |
| D3D12 Memory Allocator | qtgui | v3.1.0 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-d3d12memoryallocator.txt` |
| Emoji Segmenter | qtgui | 0.4.0 | Apache License 2.0 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-emoji-segmenter.txt` |
| Freetype 2 | qtgui | 2.14.3 | Freetype Project License or GNU General Public License v2.0 only | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-freetype.txt` |
| Freetype 2 - Bitmap Distribution Format (BDF) support | qtgui | not stated in attribution metadata | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-freetype-bdf.txt` |
| Freetype 2 - Portable Compiled Format (PCF) support | qtgui | not stated in attribution metadata | MIT License and MIT Open Group variant | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-freetype-pcf.txt` |
| Freetype 2 - zlib | qtgui | not stated in attribution metadata | zlib License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-freetype-zlib.txt` |
| HarfBuzz-NG | qtgui | 14.5.0 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-harfbuzz-ng.txt` |
| LibJPEG-turbo | qtgui | 3.2.0 | Independent JPEG Group License and BSD 3-Clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-libjpeg.txt` |
| LibPNG | qtgui | 1.6.58 | libpng License and PNG Reference Library version 2 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-libpng.txt` |
| MD4C | qtgui | 0.5.3 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-md4c.txt` |
| Mipmap generator for D3D12 | qtgui | commit 0aa79bad78992da0b6a8279ddb9002c1753cb849 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-rhi-miniengine-d3d12-mipmap.txt` |
| OpenGL ES 2 Headers | qtgui | Revision 27673 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-opengl-es2-headers.txt` |
| OpenGL Headers | qtgui | Revision 27684 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-opengl-headers.txt` |
| Pixman | qtgui | 0.17.12 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-pixman.txt` |
| Smooth Scaling Algorithm | qtgui | not stated in attribution metadata | BSD 2-clause "Simplified" License and Imlib2 License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-smooth-scaling-algorithm.txt` |
| sRGB color profile icc file | qtgui | not stated in attribution metadata | International Color Consortium License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-icc-srgb-color-profile.txt` |
| Vulkan API Registry | qtgui | 1.4.308 | Apache License 2.0 or MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-vulkan-xml-spec.txt` |
| Vulkan Memory Allocator | qtgui | 3.3.0 | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-vulkanmemoryallocator.txt` |
| WebGradients | qtgui | not stated in attribution metadata | MIT License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-webgradients.txt` |
| Wintab API | qtgui | not stated in attribution metadata | LCS-Telegraphics License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-wintab.txt` |
| X Server helper | qtgui | not stated in attribution metadata | X11 License and Historical Permission Notice and Disclaimer | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-xserverhelper.txt` |
| XSVG | qtgui | not stated in attribution metadata | Historical Permission Notice and Disclaimer - sell variant | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtgui-xsvg.txt` |
| TIFF Software Distribution (libtiff) | qtimageformats | 4.7.2 | libtiff License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtimageformats-libtiff.txt` |
| WebP (libwebp) | qtimageformats | 1.6.0 | BSD 3-clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtimageformats-libwebp.txt` |
| libpsl - C library to handle the Public Suffix List | qtnetwork | commit 664f3dc85259ec65e30248a61fa1c45b7b0e4c3f | BSD 3-clause "New" or "Revised" License | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt` |
| The Public Suffix List | qtnetwork | 2026-05-14_08-35-31_UTC | Mozilla Public License 2.0 | Included in Qt notice set | `licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt` |

## 4. mtdxpdf 0.4.0 Rust crate SBOM components

The mtdxpdf wheel CycloneDX SBOM lists 130 components for all targets and build dependencies. The notice package records all 130 as a conservative superset. Existing binary evidence confirms only a subset of linked crate paths; do not treat the full list as proof that every crate is embedded.

| Crate | Version | Declared license | Selected license basis | Candidate-003 status | Evidence |
| --- | --- | --- | --- | --- | --- |
| adler2 | 2.0.1 | 0BSD OR MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/adler2-2.0.1/LICENSE-MIT` |
| aho-corasick | 1.1.4 | Unlicense OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/aho-corasick-1.1.4/LICENSE-MIT` |
| alloc-no-stdlib | 2.0.4 | BSD-3-Clause | BSD-3-Clause | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/alloc-no-stdlib-2.0.4/LICENSE` |
| alloc-stdlib | 0.2.4 | BSD-3-Clause | BSD-3-Clause | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/alloc-stdlib-0.2.4/LICENSE` |
| allocator-api2 | 0.2.21 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/allocator-api2-0.2.21/LICENSE-MIT` |
| anstream | 1.0.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/anstream-1.0.0/LICENSE-MIT` |
| anstyle | 1.0.14 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/anstyle-1.0.14/LICENSE-MIT` |
| anstyle-parse | 1.0.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/anstyle-parse-1.0.0/LICENSE-MIT` |
| anstyle-query | 1.1.5 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/anstyle-query-1.1.5/LICENSE-MIT` |
| anstyle-wincon | 3.0.11 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/anstyle-wincon-3.0.11/LICENSE-MIT` |
| arrayvec | 0.7.8 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/arrayvec-0.7.8/LICENSE-MIT` |
| autocfg | 1.5.1 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/autocfg-1.5.1/LICENSE-MIT` |
| base64 | 0.22.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/base64-0.22.1/LICENSE-MIT` |
| bindgen | 0.72.1 | BSD-3-Clause | BSD-3-Clause | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bindgen-0.72.1/LICENSE` |
| bitflags | 1.3.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bitflags-1.3.2/LICENSE-MIT` |
| bitflags | 2.13.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bitflags-2.13.1/LICENSE-MIT` |
| brotli | 7.0.0 | BSD-3-Clause AND MIT | BSD-3-Clause AND MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/brotli-7.0.0/LICENSE.BSD-3-Clause`, `licenses/mtdxpdf/third-party/licenses/brotli-7.0.0/LICENSE.MIT` |
| brotli-decompressor | 4.0.3 | BSD-3-Clause OR MIT | BSD-3-Clause | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/brotli-decompressor-4.0.3/LICENSE` |
| bumpalo | 3.20.3 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bumpalo-3.20.3/LICENSE-MIT` |
| bytemuck | 1.25.2 | Zlib OR Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bytemuck-1.25.2/LICENSE-MIT` |
| bytemuck_derive | 1.11.0 | Zlib OR Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/bytemuck_derive-1.11.0/LICENSE-MIT` |
| cc | 1.4.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/cc-1.4.0/LICENSE-MIT` |
| cexpr | 0.6.0 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/cexpr-0.6.0/LICENSE-MIT` |
| cfg-if | 1.0.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/cfg-if-1.0.4/LICENSE-MIT` |
| clang-sys | 1.8.1 | Apache-2.0 | Apache-2.0 | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/clang-sys-1.8.1/LICENSE.txt` |
| clap | 4.6.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/clap-4.6.4/LICENSE-MIT` |
| clap_builder | 4.6.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/clap_builder-4.6.2/LICENSE-MIT` |
| clap_derive | 4.6.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/clap_derive-4.6.4/LICENSE-MIT` |
| clap_lex | 1.1.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/clap_lex-1.1.0/LICENSE-MIT` |
| colorchoice | 1.0.5 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/colorchoice-1.0.5/LICENSE-MIT` |
| crc32fast | 1.5.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/crc32fast-1.5.0/LICENSE-MIT` |
| defmt | 1.1.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/defmt-1.1.1/LICENSE-MIT` |
| defmt-macros | 1.1.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/defmt-macros-1.1.1/LICENSE-MIT` |
| defmt-parser | 1.0.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/defmt-parser-1.0.0/LICENSE-MIT` |
| displaydoc | 0.2.6 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/displaydoc-0.2.6/LICENSE-MIT` |
| either | 1.17.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/either-1.17.0/LICENSE-MIT` |
| env_filter | 2.0.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/env_filter-2.0.0/LICENSE-MIT` |
| env_logger | 0.11.11 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/env_logger-0.11.11/LICENSE-MIT` |
| equivalent | 1.0.2 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/equivalent-1.0.2/LICENSE-MIT` |
| euclid | 0.22.14 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/euclid-0.22.14/LICENSE-MIT` |
| filetime | 0.2.29 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/filetime-0.2.29/LICENSE-MIT` |
| find-msvc-tools | 0.1.9 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/find-msvc-tools-0.1.9/LICENSE-MIT` |
| flate2 | 1.1.9 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/flate2-1.1.9/LICENSE-MIT` |
| fnv | 1.0.7 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fnv-1.0.7/LICENSE-MIT` |
| foldhash | 0.1.5 | Zlib | Zlib | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/foldhash-0.1.5/LICENSE` |
| fontcull | 2.0.1 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-2.0.1/LICENSE` |
| fontcull-font-types | 0.10.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-font-types-0.10.2/LICENSE-MIT` |
| fontcull-klippa | 0.1.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-klippa-0.1.2/LICENSE` |
| fontcull-read-fonts | 0.38.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-read-fonts-0.38.0/LICENSE-MIT` |
| fontcull-skrifa | 0.39.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-skrifa-0.39.2/LICENSE-MIT` |
| fontcull-write-fonts | 0.44.3 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/fontcull-write-fonts-0.44.3/LICENSE-MIT` |
| glob | 0.3.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/glob-0.3.4/LICENSE-MIT` |
| hashbrown | 0.15.5 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/hashbrown-0.15.5/LICENSE-MIT` |
| hashbrown | 0.17.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/hashbrown-0.17.1/LICENSE-MIT` |
| heck | 0.5.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/heck-0.5.0/LICENSE-MIT` |
| indexmap | 2.14.0 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/indexmap-2.14.0/LICENSE-MIT` |
| indoc | 2.0.7 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/indoc-2.0.7/LICENSE-MIT` |
| is_terminal_polyfill | 1.70.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/is_terminal_polyfill-1.70.2/LICENSE-MIT` |
| itertools | 0.13.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/itertools-0.13.0/LICENSE-MIT` |
| itoa | 1.0.18 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/itoa-1.0.18/LICENSE-MIT` |
| jiff | 0.2.34 | Unlicense OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/jiff-0.2.34/LICENSE-MIT` |
| jiff-core | 0.1.0 | Unlicense OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/jiff-core-0.1.0/LICENSE-MIT` |
| kurbo | 0.12.0 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/kurbo-0.12.0/LICENSE-MIT` |
| libc | 0.2.189 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/libc-0.2.189/LICENSE-MIT` |
| libloading | 0.8.9 | ISC | ISC | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/libloading-0.8.9/LICENSE` |
| log | 0.4.33 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/log-0.4.33/LICENSE-MIT` |
| memchr | 2.8.3 | Unlicense OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/memchr-2.8.3/LICENSE-MIT` |
| memoffset | 0.9.1 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/memoffset-0.9.1/LICENSE` |
| minimal-lexical | 0.2.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/minimal-lexical-0.2.1/LICENSE-MIT` |
| miniz_oxide | 0.8.9 | MIT OR Zlib OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/miniz_oxide-0.8.9/LICENSE` |
| nom | 7.1.3 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/nom-7.1.3/LICENSE` |
| num-traits | 0.2.19 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/num-traits-0.2.19/LICENSE-MIT` |
| once_cell | 1.21.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/once_cell-1.21.4/LICENSE-MIT` |
| once_cell_polyfill | 1.70.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/once_cell_polyfill-1.70.2/LICENSE-MIT` |
| percent-encoding | 2.3.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/percent-encoding-2.3.2/LICENSE-MIT` |
| pkg-config | 0.3.33 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pkg-config-0.3.33/LICENSE-MIT` |
| prettyplease | 0.2.37 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/prettyplease-0.2.37/LICENSE-MIT` |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/proc-macro2-1.0.107/LICENSE-MIT` |
| pyo3 | 0.24.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pyo3-0.24.2/LICENSE-MIT` |
| pyo3-build-config | 0.24.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pyo3-build-config-0.24.2/LICENSE-MIT` |
| pyo3-ffi | 0.24.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pyo3-ffi-0.24.2/LICENSE-MIT` |
| pyo3-macros | 0.24.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pyo3-macros-0.24.2/LICENSE-MIT` |
| pyo3-macros-backend | 0.24.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/pyo3-macros-backend-0.24.2/LICENSE-MIT` |
| quick-xml | 0.39.4 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/quick-xml-0.39.4/LICENSE-MIT.md` |
| quote | 1.0.47 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/quote-1.0.47/LICENSE-MIT` |
| regex | 1.13.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/regex-1.13.1/LICENSE-MIT` |
| regex-automata | 0.4.16 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/regex-automata-0.4.16/LICENSE-MIT` |
| regex-syntax | 0.8.11 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/regex-syntax-0.8.11/LICENSE-MIT` |
| rustc-hash | 2.1.3 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/rustc-hash-2.1.3/LICENSE-MIT` |
| rustversion | 1.0.23 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/rustversion-1.0.23/LICENSE-MIT` |
| serde | 1.0.229 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/serde-1.0.229/LICENSE-MIT` |
| serde_core | 1.0.229 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/serde_core-1.0.229/LICENSE-MIT` |
| serde_derive | 1.0.229 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/serde_derive-1.0.229/LICENSE-MIT` |
| serde_json | 1.0.151 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/serde_json-1.0.151/LICENSE-MIT` |
| serde_spanned | 1.1.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/serde_spanned-1.1.1/LICENSE-MIT` |
| shlex | 1.3.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/shlex-1.3.0/LICENSE-MIT` |
| shlex | 2.0.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/shlex-2.0.1/LICENSE-MIT` |
| simd-adler32 | 0.3.10 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/simd-adler32-0.3.10/LICENSE.md` |
| skia-bindings | 0.93.1 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/skia-bindings-0.93.1/LICENSE` |
| skia-safe | 0.93.1 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/skia-safe-0.93.1/LICENSE` |
| skia-svg-macros | 0.1.0 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/skia-svg-macros-0.1.0/LICENSE` |
| smallvec | 1.15.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/smallvec-1.15.2/LICENSE-MIT` |
| strsim | 0.11.1 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/strsim-0.11.1/LICENSE` |
| syn | 2.0.119 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/syn-2.0.119/LICENSE-MIT` |
| syn | 3.0.3 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/syn-3.0.3/LICENSE-MIT` |
| tar | 0.4.46 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/tar-0.4.46/LICENSE-MIT` |
| target-lexicon | 0.13.5 | Apache-2.0 WITH LLVM-exception | Apache-2.0 WITH LLVM-exception | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/target-lexicon-0.13.5/LICENSE` |
| thiserror | 1.0.69 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/thiserror-1.0.69/LICENSE-MIT` |
| thiserror | 2.0.19 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/thiserror-2.0.19/LICENSE-MIT` |
| thiserror-impl | 1.0.69 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/thiserror-impl-1.0.69/LICENSE-MIT` |
| thiserror-impl | 2.0.19 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/thiserror-impl-2.0.19/LICENSE-MIT` |
| tinyvec | 1.12.0 | Zlib OR Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/tinyvec-1.12.0/LICENSE-MIT.md` |
| tinyvec_macros | 0.1.1 | MIT OR Apache-2.0 OR Zlib | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/tinyvec_macros-0.1.1/LICENSE-MIT.md` |
| toml | 1.1.3+spec-1.1.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/toml-1.1.3+spec-1.1.0/LICENSE-MIT` |
| toml_datetime | 1.1.1+spec-1.1.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/toml_datetime-1.1.1+spec-1.1.0/LICENSE-MIT` |
| toml_parser | 1.1.2+spec-1.1.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/toml_parser-1.1.2+spec-1.1.0/LICENSE-MIT` |
| toml_writer | 1.1.2+spec-1.1.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/toml_writer-1.1.2+spec-1.1.0/LICENSE-MIT` |
| unicode-ident | 1.0.24 | (MIT OR Apache-2.0) AND Unicode-3.0 | MIT AND Unicode-3.0 | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/unicode-ident-1.0.24/LICENSE-MIT`, `licenses/mtdxpdf/third-party/licenses/unicode-ident-1.0.24/LICENSE-UNICODE` |
| unicode-normalization | 0.1.25 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/unicode-normalization-0.1.25/LICENSE-MIT` |
| unicode-properties | 0.1.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/unicode-properties-0.1.4/LICENSE-MIT` |
| unicode-segmentation | 1.13.3 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/unicode-segmentation-1.13.3/LICENSE-MIT` |
| unindent | 0.2.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/unindent-0.2.4/LICENSE-MIT` |
| utf8parse | 0.2.2 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/utf8parse-0.2.2/LICENSE-MIT` |
| windows-link | 0.2.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/windows-link-0.2.1/license-mit` |
| windows-sys | 0.61.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/windows-sys-0.61.2/license-mit` |
| winnow | 1.0.4 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/winnow-1.0.4/LICENSE-MIT` |
| woofwoof | 1.0.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/LICENSE-MIT`, `licenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt` |
| zip | 2.4.2 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/zip-2.4.2/LICENSE` |
| zmij | 1.0.23 | MIT | MIT | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/zmij-1.0.23/LICENSE-MIT` |
| zopfli | 0.8.3 | Apache-2.0 | Apache-2.0 | SBOM superset (linked subset not proven) | `licenses/mtdxpdf/third-party/licenses/zopfli-0.8.3/COPYING` |

## 5. Skia C++ components in the mtdxpdf native engine

| Component | Version | License basis | Candidate-003 status | Evidence |
| --- | --- | --- | --- | --- |
| Expat | 2.7.1 (Skia DEPS revision 8e49998f) | MIT | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/expat-COPYING.txt` |
| FreeType | not linked on Windows MSVC (embed-freetype stripped); Skia DEPS revision b91f75bd | FTL | Not linked on Windows MSVC; notice retained conservatively | `licenses/mtdxpdf/third-party/skia/licenses/freetype-FTL.txt` |
| HarfBuzz | 12.2.0 (Skia DEPS revision 31695252) | MIT | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/harfbuzz-COPYING.txt` |
| ICU | 74.2 (Skia DEPS revision 364118a1) | Unicode-3.0 | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/icu-LICENSE.txt` |
| libjpeg-turbo | 3.1.0 (Skia DEPS revision e14cbfaa) | IJG AND BSD-3-Clause AND Zlib | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/libjpeg-turbo-LICENSE.md`, `licenses/mtdxpdf/third-party/skia/licenses/libjpeg-turbo-README.ijg` |
| libpng | 1.6.53 (Skia DEPS revision 4e3f57d5) | libpng | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/libpng-LICENSE.txt` |
| Skia | m145-0.92.0 (upstream chrome/m145; rust-skia 0.93.1) | BSD-3-Clause | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/LICENSE.txt`, `licenses/mtdxpdf/third-party/skia/NOTICE.md` |
| Wuffs | 0.3.3 (Skia DEPS revision e3f919cc) | Apache-2.0 | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/wuffs-LICENSE.txt` |
| zlib | 1.3.0.1-motley (Skia DEPS revision 646b7f56) | Zlib | Included in Windows Skia prebuilt archive / native engine | `licenses/mtdxpdf/third-party/skia/licenses/zlib-LICENSE.txt` |

## 6. cryptography 51.0.1 Rust crate SBOM components

The cryptography wheel SBOMs list 40 Rust crates. Existing evidence found cargo paths for 9 published crate versions and all 7 cryptography workspace crates in `_rust.pyd`; the 40-row set remains a conservative target/build superset. OpenSSL 4.1.1 is statically linked in `_rust.pyd` and is recorded in section 2. OpenSSL 3.5.9 in the CPython runtime is a separate copy.

| Crate | Version | Declared license | Selected license basis | Candidate-003 status | Evidence |
| --- | --- | --- | --- | --- | --- |
| asn1 | 0.25.1 | BSD-3-Clause | BSD-3-Clause | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/asn1-0.25.1/LICENSE` |
| asn1_derive | 0.25.1 | BSD-3-Clause | BSD-3-Clause | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/asn1_derive-0.25.1/LICENSE` |
| base64 | 0.23.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/base64-0.23.1/LICENSE-MIT` |
| bitflags | 2.13.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/bitflags-2.13.2/LICENSE-MIT` |
| cc | 1.12.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/cc-1.12.0/LICENSE-MIT` |
| cfg-if | 1.0.5 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/cfg-if-1.0.5/LICENSE-MIT` |
| cryptography-cffi | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-cffi-0.51.1/LICENSE-APACHE` |
| cryptography-crypto | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-crypto-0.51.1/LICENSE-APACHE` |
| cryptography-keepalive | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-keepalive-0.51.1/LICENSE-APACHE` |
| cryptography-key-parsing | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-key-parsing-0.51.1/LICENSE-APACHE` |
| cryptography-openssl | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-openssl-0.51.1/LICENSE-APACHE` |
| cryptography-x509 | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-x509-0.51.1/LICENSE-APACHE` |
| cryptography-x509-verification | 0.51.1 | Apache-2.0 OR BSD-3-Clause | Apache-2.0 | Workspace crate in SBOM; source paths seen in binary evidence | `licenses/cryptography/third-party/licenses/cryptography-x509-verification-0.51.1/LICENSE-APACHE` |
| find-msvc-tools | 0.1.16 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/find-msvc-tools-0.1.16/LICENSE-MIT` |
| foreign-types | 0.3.2 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/foreign-types-0.3.2/LICENSE-MIT` |
| foreign-types-shared | 0.1.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/foreign-types-shared-0.1.1/LICENSE-MIT` |
| heck | 0.5.0 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/heck-0.5.0/LICENSE-MIT` |
| itoa | 1.0.19 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/itoa-1.0.19/LICENSE-MIT` |
| libc | 0.2.191 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/libc-0.2.191/LICENSE-MIT` |
| once_cell | 1.21.4 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/once_cell-1.21.4/LICENSE-MIT` |
| openssl | 0.10.82 | Apache-2.0 | Apache-2.0 | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/openssl-0.10.82/LICENSE`, `licenses/cryptography/third-party/licenses/openssl-0.10.82/LICENSE-APACHE` |
| openssl-macros | 0.1.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/openssl-macros-0.1.1/LICENSE-MIT` |
| openssl-sys | 0.9.118 | MIT | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/openssl-sys-0.9.118/LICENSE-MIT` |
| pem | 4.0.0 | MIT | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pem-4.0.0/LICENSE.md` |
| pkg-config | 0.3.34 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pkg-config-0.3.34/LICENSE-MIT` |
| portable-atomic | 1.15.0 | Apache-2.0 OR MIT | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/portable-atomic-1.15.0/LICENSE-MIT` |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/proc-macro2-1.0.107/LICENSE-MIT` |
| pyo3 | 0.30.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pyo3-0.30.1/LICENSE-MIT` |
| pyo3-build-config | 0.30.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pyo3-build-config-0.30.1/LICENSE-MIT` |
| pyo3-ffi | 0.30.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/LICENSE-MIT`, `licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS` |
| pyo3-macros | 0.30.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pyo3-macros-0.30.1/LICENSE-MIT` |
| pyo3-macros-backend | 0.30.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/pyo3-macros-backend-0.30.1/LICENSE-MIT` |
| quote | 1.0.47 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/quote-1.0.47/LICENSE-MIT` |
| self_cell | 1.3.0 | Apache-2.0 OR GPL-2.0-only | Apache-2.0 | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/self_cell-1.3.0/LICENSE-APACHE` |
| shlex | 2.0.1 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/shlex-2.0.1/LICENSE-MIT` |
| syn | 2.0.119 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/syn-2.0.119/LICENSE-MIT` |
| syn | 3.0.10 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/syn-3.0.10/LICENSE-MIT` |
| target-lexicon | 0.13.6 | Apache-2.0 WITH LLVM-exception | Apache-2.0 WITH LLVM-exception | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/target-lexicon-0.13.6/LICENSE` |
| unicode-ident | 1.0.27 | (MIT OR Apache-2.0) AND Unicode-3.0 | MIT AND Unicode-3.0 | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/unicode-ident-1.0.27/LICENSE-MIT`, `licenses/cryptography/third-party/licenses/unicode-ident-1.0.27/LICENSE-UNICODE` |
| vcpkg | 0.2.15 | MIT OR Apache-2.0 | MIT | SBOM superset (linked subset not proven in full) | `licenses/cryptography/third-party/licenses/vcpkg-0.2.15/LICENSE-MIT` |

## 7. Build, development, and environment-only components

These items are present in the development environment, lockfiles, or repository but are not shipped as ordinary Python packages. PyInstaller bootloader and hooks-contrib runtime code exceptions are recorded in the runtime section.

| Component | Version | Distribution status | Location / evidence |
| --- | --- | --- | --- |
| pyflakes | 4.1.0 | Development/build validation only - not bundled | dev/requirements.txt; dev/.venv |
| pip | 26.2.2 (observed in dev/.venv and candidate build components) | Environment tooling - not bundled | dev/.venv; candidate build environment |
| PyInstaller | 6.22.3 | Build tool only; bootloader code is embedded | requirements-build-win.lock |
| altgraph | 0.17.5 | Build tooling only - not bundled | requirements-build-win.lock |
| packaging | 26.3 | Build tooling only - not bundled | requirements-build-win.lock |
| pefile | 2024.8.26 | Build tooling only - not bundled | requirements-build-win.lock |
| pyinstaller-hooks-contrib | 2026.9 | Build dependency; runtime hook code may be embedded | requirements-build-win.lock |
| pywin32-ctypes | 0.2.3 | Build tooling only (Windows) - not bundled | requirements-build-win.lock |
| setuptools | 84.2.1 | Build tooling only - not bundled | requirements-build-win.lock |
| macholib | 1.16.4 | macOS build only - not used for Windows release | requirements-build-macos.lock |
| web-demo JavaScript/CSS/HTML | repository files | Repository demo source - not bundled in URV.exe | dev/web-demo/ |

## 8. Bundled native binaries and DLLs in candidate-003

The list comes from candidate-003 `build/release/bundled-resources.json` (74 binary entries). Component mapping and versions use the existing compliance records. Mapping a binary to a component here is inventory evidence, not a legal conclusion.

| Archive path inside URV.exe | Mapped component | Version | License / open status | Evidence |
| --- | --- | --- | --- | --- |
| `pypdfium2_raw/pdfium.dll` | PDFium (via pypdfium2) | pypdfium2 5.16.0 | BSD-3-Clause and bundled component notices; F-12 open | ThirdPartyLicenses/pypdfium2/ |
| `python315.dll` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `PySide6/plugins/styles/qmodernwindowsstyle.dll` | Qt plugin: qmodernwindowsstyle.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/opengl32sw.dll` | Qt graphics fallback: Mesa llvmpipe / LLVM | Mesa 11.2.2 / LLVM 3.6.2 | Notices present; F-02 technical record | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/tls/qschannelbackend.dll` | Qt plugin: qschannelbackend.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/tls/qopensslbackend.dll` | Qt plugin: qopensslbackend.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/tls/qcertonlybackend.dll` | Qt plugin: qcertonlybackend.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/networkinformation/qnetworklistmanager.dll` | Qt plugin: qnetworklistmanager.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/platforms/qoffscreen.dll` | Qt plugin: qoffscreen.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qico.dll` | Qt plugin: qico.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/iconengines/qsvgicon.dll` | Qt plugin: qsvgicon.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qgif.dll` | Qt plugin: qgif.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qpdf.dll` | Qt plugin: qpdf.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qwbmp.dll` | Qt plugin: qwbmp.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/platforms/qminimal.dll` | Qt plugin: qminimal.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qjpeg.dll` | Qt imageformat plugin (qjpeg; libjpeg-turbo) | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/platforms/qwindows.dll` | Qt plugin: qwindows.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qicns.dll` | Qt plugin: qicns.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qwebp.dll` | Qt imageformat plugin (qwebp; libwebp) | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qtiff.dll` | Qt imageformat plugin (qtiff; libtiff) | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qtga.dll` | Qt plugin: qtga.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/generic/qtuiotouchplugin.dll` | Qt plugin: qtuiotouchplugin.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/imageformats/qsvg.dll` | Qt plugin: qsvg.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/plugins/platforms/qdirect2d.dll` | Qt plugin: qdirect2d.dll | Qt 6.12.0 | Covered by Qt notice set; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `select.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_socket.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_decimal.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_hashlib.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_zstd.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_ctypes.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_lzma.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_bz2.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_wmi.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_uuid.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `dxpdf/_native.pyd` | mtdxpdf / dxpdf native engine (Rust + Skia) | mtdxpdf 0.4.0 | MIT plus SBOM/Skia notices; legal review open (F-03) | ThirdPartyLicenses/mtdxpdf/ |
| `unicodedata.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_ssl.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `cryptography/hazmat/bindings/_rust.pyd` | cryptography native extension (OpenSSL 4.1.1 + Rust crates) | cryptography 51.0.1 | Apache-2.0 OR BSD-3-Clause plus notices; legal review open (F-04/D-7) | ThirdPartyLicenses/cryptography/ |
| `_cffi_backend.cp315-win_amd64.pyd` | cffi native extension | cffi 2.1.1 | MIT-0 | ThirdPartyLicenses/cffi/ |
| `_sqlite3.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `PySide6/QtWidgets.pyd` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `shiboken6/Shiboken.pyd` | shiboken6 / Qt bindings support | 6.12.0 | LGPL-3.0 option; D-3 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/QtNetwork.pyd` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/QtPdfWidgets.pyd` | Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140) | 6.140.0 | LGPL-3.0 option plus Qt PDF third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/README.md; candidate inspection record |
| `PySide6/QtPdf.pyd` | Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140) | 6.140.0 | LGPL-3.0 option plus Qt PDF third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/README.md; candidate inspection record |
| `PySide6/QtGui.pyd` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/QtCore.pyd` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `pyexpat.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_queue.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `_elementtree.pyd` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `VCRUNTIME140.dll` | Microsoft Visual C++ runtime (PythonCore copy) | 14.51.36247.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md |
| `PySide6/Qt6Core.dll` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `shiboken6/MSVCP140.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md |
| `PySide6/Qt6Widgets.dll` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/Qt6Gui.dll` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/Qt6Network.dll` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `VCRUNTIME140_1.dll` | Microsoft Visual C++ runtime (PythonCore copy) | 14.51.36247.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md |
| `PySide6/Qt6Svg.dll` | Qt / PySide6 (Essentials 6.12.0) | 6.12.0 | LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/Qt6Pdf.dll` | Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140) | 6.140.0 | LGPL-3.0 option plus Qt PDF third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/README.md; candidate inspection record |
| `libcrypto-3.dll` | OpenSSL (CPython runtime copy) | 3.5.9 | Apache-2.0; exact build/NOTICE verification open (F-09) | ThirdPartyLicenses/OpenSSL/LICENSE.txt; F-09 open |
| `libffi-8.dll` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `python3.dll` | CPython runtime or standard-library extension | CPython 3.15.2 (individual incorporated library versions partly open under F-10) | PSF-2.0 plus incorporated notices; F-10 open | ThirdPartyLicenses/Python/LICENSE.txt |
| `libssl-3.dll` | OpenSSL (CPython runtime copy) | 3.5.9 | Apache-2.0; exact build/NOTICE verification open (F-09) | ThirdPartyLicenses/OpenSSL/LICENSE.txt; F-09 open |
| `sqlite3.dll` | SQLite (CPython runtime) | 3.53.4 | Public domain | ThirdPartyLicenses/SQLite/NOTICE.txt |
| `PySide6/pyside6.abi3.dll` | PySide6 bindings support library | 6.12.0 | LGPL-3.0 option; D-3 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `PySide6/VCRUNTIME140_1.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record |
| `PySide6/MSVCP140.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record |
| `PySide6/VCRUNTIME140.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record |
| `shiboken6/shiboken6.abi3.dll` | shiboken6 / Qt bindings support | 6.12.0 | LGPL-3.0 option; D-3 open | ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md |
| `shiboken6/VCRUNTIME140_1.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md |
| `shiboken6/VCRUNTIME140.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md |
| `PySide6/Qt6PdfWidgets.dll` | Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140) | 6.140.0 | LGPL-3.0 option plus Qt PDF third-party notices; D-3/D-4 open | ThirdPartyLicenses/Qt/third-party/README.md; candidate inspection record |
| `PySide6/MSVCP140_2.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record |
| `PySide6/MSVCP140_1.dll` | Microsoft Visual C++ runtime (wheel copy) | 14.44.35211.0 | Microsoft Software License Terms; D-5 open | ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record |

## 9. Other bundled content and repository-only components

| Bundled application resource | Status | Notes |
| --- | --- | --- |
| `assets/logo.png` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `assets/urv.ico` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `assets/urv.svg` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `config/ectd_v4_contexts.json` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `docs/DMS_PROFILE_SCHEMA_1.0.json` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `docs/DMS_PROFILE_MASTERCONTROL_MOCK.json` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `docs/DMS_PROFILE_VAULT_MOCK.json` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |
| `docs/DMS_PROFILE_ZENQMS_MOCK.json` | Bundled in candidate-003 | Application asset, configuration, or DMS mock/schema resource |

Additional bundled content:

- 332 files under `ThirdPartyLicenses/` are embedded from the source notice inventory (candidate-003 inspection matched all 332).
- 57 wheel license files are embedded under `licenses/` from installed distributions.
- Candidate-003 also contains 516 data entries (including 99 Qt translations and package metadata) and 632 Python modules. The full lists are in `distribution_inventory/bundled_files.json`.
- `assets/logo.png` is bundled by the `assets/` allowlist, is not referenced by production code, and has unverified provenance (F-13, open).
- `config/ectd_v4_contexts.json` is bundled and its label origin is not documented (F-17, open).
- `dev/web-demo/` contains custom HTML, CSS, and JavaScript with fictional data and no third-party library. It is not included in `URV.exe`.
- Top-level test files, `dev/docs/`, `dev/Code clean up files/`, `dev/ThirdPartyLicenses/_Tracker.xlsx`, and this `dev/license_review/` folder are not bundled in `URV.exe`. The tracker is internal and excluded by `urv.spec`.

## 10. Machine-readable inventory files

- `source_inventory/source_manifest.json` - every tracked source file with size, SHA-256, and Git status.
- `dependency_inventory/direct_dependencies.json` - direct requirements and scope.
- `dependency_inventory/installed_packages.json` - all 15 packages installed in `dev/.venv`, with metadata.
- `dependency_inventory/candidate_build_environment.json` - 22 package versions recorded by the candidate-003 build.
- `dependency_inventory/dependency_graph.json` - dependency relationships from installed `Requires-Dist` metadata.
- `dependency_inventory/lockfile_pins.json` - pinned versions and hashes from all four requirements files.
- `distribution_inventory/distribution_components.json` - 259 notice components plus application resources and build-only items.
- `distribution_inventory/bundled_binaries.json` - the 74 native binaries with component mapping.
- `distribution_inventory/bundled_files.json` - all 397 resources, 516 data entries, and 632 modules.
- `distribution_inventory/release_artifacts.json` - artifact hashes, signature observation, and notice integrity.

