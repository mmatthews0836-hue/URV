URV Beta 0.4.2 - Third-Party License and Notice Inventory
========================================================

Status: source-side inventory updated for the unsigned Beta 0.4.2 evaluation
candidate built and statically inspected on 2026-12-29 (F-08 partially
resolved). The candidate is NOT signed, released, or distributed. This
inventory does not by itself establish license compliance. The unresolved items
at the end of this file are release blockers/questions that require review
before distribution. See docs/CANDIDATE_001_ARTIFACT_INSPECTION.md.

This folder is the recipient-accessible license inventory for the proposed
Windows Beta 0.4.2 distribution. The Windows packaging configuration selects the
files in this folder, excluding internal files such as this project's working
tracker workbook and placeholder .gitkeep files. Internal working records are
not part of the recipient inventory.

The release build also assembles a recipient-facing THIRD-PARTY-NOTICES folder
next to URV.exe (LICENSE, README.md, THIRD-PARTY-LICENSES.md, licenses/,
manifest.json) from this folder and the repository root LICENSE with
packaging/notice_package.py. The current source package verifies with 259
components, 335 files, and 332 licence files, including URV's own
GPL-3.0-or-later LICENSE copied unchanged from the repository root. On
2026-12-31 the owner added a separate commercial licence option (root
COMMERCIAL-LICENSING.md and CONTRIBUTING.md); the public source and this
LICENSE stay GPL-3.0-or-later. A new candidate build is needed to carry the
new notice wording. See docs/RELEASE_BUILD.md.
The unsigned Beta 0.4.2 candidate was built from commit 149e692 at
C:\URV-builds\candidate-001\dist\URV.exe (78,268,468 bytes; SHA-256
2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea; FileVersion/
ProductVersion 0.4.2; signature NotSigned). Its notice package verified with 255
components, 321 files, and 319 licence files, and embedded and recipient
licence files matched source hashes. Open F-08 checks and discrepancies are
listed below and in docs/CANDIDATE_001_ARTIFACT_INSPECTION.md.

How to read this inventory
--------------------------
Each component folder holds authentic license files copied from the installed
locked package metadata or fetched from the named official upstream tag. File
names are kept from those sources where practical; a few distribution paths
were simplified for readability (for example, the pypdfium2 wheel's
dist-info/licenses prefix was removed). No license text was authored for this
inventory. SQLite/NOTICE.txt is a factual provenance note, not license text.

Components and evidence
-----------------------

1. Python runtime (CPython 3.15.2)
   Files: Python/LICENSE.txt
   License: PSF-2.0 for CPython; LICENSE.txt also contains notices for software
   incorporated into the Python runtime.
   Evidence: installed CPython LICENSE.txt at the interpreter base prefix
   (Windows CPython 3.15.2 x64 used for the build assessment).
   Status: authentic runtime license and incorporated-software notice file
   available. Before release, verify the exact Python build and incorporated
   library versions listed in the runtime provenance review. Candidate-001
   inspection confirmed python315.dll, libcrypto-3.dll, libssl-3.dll,
   sqlite3.dll, and extension modules match the installed CPython 3.15.2 x64
   files.

2. PySide6 / Qt / shiboken6
   Versions: PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0
   Files:
   - Qt/LGPL-3.0-only.txt        (official Qt v6.12.0 repository license text)
   - Qt/GPL-2.0-only.txt         (official Qt v6.12.0 repository license text)
   - Qt/GPL-3.0-only.txt         (official Qt v6.12.0 repository license text)
   - Qt/PySide6_Essentials/LicenseRef-Qt-Commercial.txt
   - Qt/PySide6_Pdf/LicenseRef-Qt-Commercial.txt
   - Qt/shiboken6/LicenseRef-Qt-Commercial.txt
   - Qt/third-party/README.md  (Qt third-party attribution catalogue)
   - Qt/third-party/attribution/*.txt  (59 attribution files: 46 Qt 6.12.0
     source-tag entries for Qt Core/GUI/Network/Image Formats, 11 Qt PDF
     6.140.0 entries, and 2 opengl32sw/Mesa llvmpipe/LLVM entries)
   - Qt/third-party/sboms/qtbase-6.12.0.cdx.json,
     Qt/third-party/sboms/qtimageformats-6.12.0.cdx.json  (official Qt 6.12.0
     CycloneDX SBOMs; SPDX variant hashes are in components.json)
   - Qt/third-party/components.json  (sources, raw URLs/tags, SHA-256)
   - Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md  (Public Suffix List/libpsl)
   - Qt/third-party/LGPL-OBLIGATIONS.md  (Qt LGPLv3 compliance status)
   - Qt/SOURCE-OFFER.md  (Qt LGPLv3 notice, written source offer, upstream source locations)
   - Qt/BUILD-AND-RELINK.md  (rebuild and relink with modified Qt/PySide6/shiboken6)
   - Qt/third-party/SHIPPED-INVENTORY.md  (expected files and notice mapping)
   License metadata: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only. The wheels
   contain only the 470-byte commercial-reference notice, not the full GNU
   texts. The GNU texts above were fetched from the official Qt repository at
   tag v6.12.0:
   https://raw.githubusercontent.com/qt/qtbase/v6.12.0/LICENSES/LGPL-3.0-only.txt
   https://raw.githubusercontent.com/qt/qtbase/v6.12.0/LICENSES/GPL-2.0-only.txt
   https://raw.githubusercontent.com/qt/qtbase/v6.12.0/LICENSES/GPL-3.0-only.txt
   SHA-256 (GNU texts as fetched):
   LGPL-3.0-only.txt da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768
   GPL-2.0-only.txt  8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643
   GPL-3.0-only.txt  8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903
   Third-party notices (updated 2026-12-29): Qt Core/GUI/Network/Image Formats
   entries were generated from the exact Qt 6.12.0 source tags (qtbase,
   qtimageformats) and include WebGradients and XSVG; official Qt 6.12.0
   CycloneDX SBOMs for qtbase and qtimageformats are copied under
   Qt/third-party/sboms/ (SPDX variant hashes are in components.json). Qt PDF
   entries (11: Abseil, Anti-Grain Geometry 2.3, Chromium 140.0.7339.264,
   fast_float 7.0.0, FreeType, ICU 74.2, libjpeg-turbo 3.1.0 with README.ijg,
   libpng 1.6.59, Little CMS 2.15, PDFium, zlib 1.3.1) come from qt/qtwebengine
   tag v6.140.0 and qtwebengine-chromium commit e2b413ea... (Qt PDF 6.140.0).
   The wheel contains no SBOM and the open-source Qt 6.12.0 installer has no
   Qt PDF/WebEngine package/SBOM; exact source-tree README.chromium/README.pdfium
   and license files are the evidence, with per-component versions/hashes in
   components.json. opengl32sw.dll is Mesa llvmpipe 11.2.2 with embedded LLVM
   3.6.2 (6.12.0 installer package filename plus binary strings; online pages
   are 6.12.1-labelled). Non-Windows Qt components (android-native-style,
   forkfd, android-gradle-wrapper, dejayvu, xcb-xinput, qeventdispatcher_cf)
   are excluded with reasons in README.md.
   Status: F-02 technical Qt third-party notice content is complete; F-02
   remains partially resolved only for counsel review of the MPL-2.0
   source-availability statement (D-4). Candidate-001 Qt files match the locked
   wheels (145 entries: 140 PySide6, 5 shiboken6; 25 top-level files, 21
   plugins, 99 translations); PySide6/QtSvg.pyd is absent and has no separate
   third-party entry. Qt6Pdf.dll and Qt6PdfWidgets.dll report 6.140.0.0, which
   matches Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (pin
   PySide6_Pdf==6.12.0.140). The candidate's frozen snapshot embeds 55 Qt
   attribution files and 319 ThirdPartyLicenses files; candidate-003
   embeds the complete set (59 attributions, 2 Qt SBOMs, the F-03 WOFF2
   license, the F-04 cryptography/OpenSSL notices, and URV's own LICENSE;
   notice package 259 components, 335 files, 332 licence files).
   F-01 technical Qt
   compliance package complete; candidate-003 completed next-candidate
   build/artifact verification on 2026-12-30; F-01 remains partially
   resolved only for D-3/D-4 counsel review. F-07 owner
   decision (2026-12-29): URV uses GPL-3.0-or-later (root LICENSE).
   Technical licence inventory, publication readiness, and public source
   publication are complete (2026-12-29; GitHub repository public at commit
   1130ed6); F-07 remains partially resolved only for D-3 counsel review.
   On 2026-12-31 the owner added a commercial dual-licence option (root
   COMMERCIAL-LICENSING.md, CONTRIBUTING.md): public source stays
   GPL-3.0-or-later, existing GPL copies are unchanged, and the
   commercial/proprietary route needs counsel review (F-07).

3. pypdfium2 / PDFium
   Version: pypdfium2 5.16.0
   Files:
   - pypdfium2/LICENSES/BSD-3-Clause.txt (pypdfium2)
   - pypdfium2/LICENSES/Apache-2.0.txt
   - pypdfium2/LICENSES/CC-BY-4.0.txt
   - pypdfium2/BUILD_LICENSES/** (34 files copied from installed wheel,
     including PDFium, pdfium-binaries, Abseil, AGG, LLVM libc, Android
     components, libgcc/libstdc++, Dragonbox, fast_float, FreeType, HarfBuzz,
     highway, ICU, lcms, libjpeg-turbo, libopenjpeg, libpng, libtiff, libyuv,
     Brotli, musl, simdutf, V8 XFA components, and zlib)
   License metadata: BSD-3-Clause, Apache-2.0, dependency licenses.
   Evidence: all license files copied from installed
   pypdfium2-5.16.0.dist-info/licenses in the locked runtime environment.
   Status: complete installed-wheel set copied. Candidate-001 confirmed bundled
   pypdfium2_raw/pdfium.dll SHA-256 8ce04d95... matches the locked wheel; the
   build-license list still needs confirmation for that binary, and PDFium
   third-party attribution must remain available to recipients.

4. pypdf
   Version: pypdf 7.3.1
   File: pypdf/LICENSE
   License: BSD-3-Clause (License-Expression metadata). Evidence: installed
   pypdf-7.3.1.dist-info/licenses/LICENSE. Status: available.

5. cryptography
   Version: cryptography 51.0.1
   Files: cryptography/LICENSE, cryptography/LICENSE.APACHE,
   cryptography/LICENSE.BSD,
   - cryptography/sboms/sbom.json (CycloneDX 1.5, OpenSSL 4.1.1 component)
   - cryptography/sboms/cryptography-rust.cyclonedx.json (CycloneDX 1.5,
     40 Rust components)
   - cryptography/third-party/README.md  (Rust + OpenSSL notice catalogue)
   - cryptography/third-party/components.json
   - cryptography/third-party/openssl/LICENSE.txt  (OpenSSL 4.1.1 Apache-2.0)
   - cryptography/third-party/openssl/AUTHORS.md,
     cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md
   - cryptography/third-party/licenses/<name>-<version>/  (40 component sets,
     43 license/notice files)
   License metadata: Apache-2.0 OR BSD-3-Clause. Evidence: installed
   cryptography-51.0.1.dist-info/licenses, including the wheel sboms folder.
   Native component: cryptography/hazmat/bindings/_rust.pyd is present.
   The OpenSSL SBOM records OpenSSL 4.1.1 (statically linked, win64, no-shared;
   source SHA-256 cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62).
   The published openssl-4.1.1.tar.gz source archive (55,863,916 bytes; 6,387
   entries) was verified: no NOTICE file exists. AUTHORS.md lists the OpenSSL
   copyright authors and ACKNOWLEDGEMENTS.md links to the OpenSSL thanks page;
   LICENSE.txt, AUTHORS.md, and ACKNOWLEDGEMENTS.md are included.
   external/perl/Text-Template-1.56 is a build-time Perl module used by
   Configure/dofile.pl and is not compiled into _rust.pyd. All 40 declared Rust
   components have a selected license/notice set and author/copyright record
   (license selection rule in components.json). The 33 published crate archives
   were checked for NOTICE/acknowledgement files: only pyo3-ffi 0.30.1 has
   ACKNOWLEDGEMENTS, which is included. The openssl 0.10.82 LICENSE-APACHE full
   Apache-2.0 text was added because its LICENSE is only a 618-byte notice.
   vcpkg 0.2.15 LICENSE-MIT and target-lexicon 0.13.6 LICENSE copies were
   corrected to match their crate archives. self_cell 1.3.0 declares
   Apache-2.0 OR GPL-2.0-only; Apache-2.0 is selected. The seven cryptography-*
   workspace crates were checked in the cryptography 51.0.1 source tag; no
   separate crate notice files exist and they use the project LICENSE.APACHE.
   Status: F-04 technical notice/composition work complete; F-04 remains
   partially resolved only for legal review. The installed _rust.pyd matches
   candidate-001 SHA-256 2ae1a27c..., contains OpenSSL 4.1.1, and shows cargo
   paths for 9 published crate versions plus all 7 workspace crates. Candidate
   embedded SBOM/licence hashes match (cryptography Rust 07209067...). Open:
   legal review of notices; candidate-001's frozen snapshot predates the four
   new F-04 files and the F-02/F-03 additions; F-08 rebuild to refresh notices.

6. cffi
   Version: cffi 2.1.1
   File: cffi/LICENSE
   License: MIT-0. Evidence: installed cffi-2.1.1.dist-info/licenses/LICENSE.
   Native component: _cffi_backend.cp315-win_amd64.pyd. Candidate-001 confirmed
   its SHA-256 41f528cd... matches the locked wheel. Status: available.

7. pycparser
   Version: pycparser 3.12
   File: pycparser/LICENSE
   License: BSD-3-Clause. Evidence: installed
   pycparser-3.12.dist-info/licenses/LICENSE. Pure Python. Status: available.

8. openpyxl
   Version: openpyxl 3.1.5
   File: openpyxl/LICENCE.rst
   License: MIT. Evidence: installed openpyxl-3.1.5.dist-info/LICENCE.rst.
   Status: available.

9. et_xmlfile
   Version: et_xmlfile 2.0.0
   Files: et_xmlfile/LICENCE.rst, et_xmlfile/LICENCE.python,
   et_xmlfile/AUTHORS.txt
   License: MIT; LICENCE.python is the Python license notice shipped by the
   package. Evidence: installed et_xmlfile-2.0.0.dist-info. Status: available.

10. defusedxml
    Version: defusedxml 0.7.1
    File: defusedxml/LICENSE
    License metadata: PSFL (Python Software Foundation License), matching the
    package's PSF license classifier. Evidence: installed
    defusedxml-0.7.1.dist-info/LICENSE (2409 bytes). Status: available.

11. olefile
    Version: olefile 0.47
    Files: olefile/olefile-0.47.dist-info/LICENSE.txt,
    olefile/olefile/LICENSE.txt, olefile/olefile/doc/License.html,
    olefile/olefile/doc/License.md
    License: BSD. Evidence: installed olefile-0.47.dist-info and olefile
    package files. Status: available.

12. mtdxpdf / dxpdf
    Version: mtdxpdf 0.4.0
    Files: mtdxpdf/LICENSE, mtdxpdf/fonts/README.md,
    - mtdxpdf/sboms/dxpdf.cyclonedx.json (CycloneDX 1.5, 130 components)
    - mtdxpdf/third-party/README.md  (Rust + Skia notice catalogue)
    - mtdxpdf/third-party/components.json
    - mtdxpdf/third-party/licenses/<name>-<version>/  (130 component sets;
      133 files, including woofwoof-1.0.2/WOFF2-LICENSE.txt)
    - mtdxpdf/third-party/skia/NOTICE.md, LICENSE.txt, licenses/*
      (11 files: LICENSE.txt, NOTICE.md, and 9 license files)
    License metadata: MIT. Native component: dxpdf/_native.pyd.
    Evidence: installed mtdxpdf-0.4.0.dist-info/licenses/LICENSE, installed
    dxpdf/fonts/licenses/README.md (states that no font files are bundled),
    installed mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json.
    The SBOM lists 130 components for all targets/build dependencies; all 130
    declared components are included as a conservative superset (not every
    crate is necessarily linked into the Windows extension). License texts were
    copied from the published crate archives (docs.rs or crates.io) for the
    exact SBOM versions; where a crate archive omitted a license file, the
    project repository text was used (recorded in components.json).
    Brotli-decompressor 4.0.3 declares BSD-3-Clause OR MIT but its archive
    contains only the BSD-3-Clause text, so BSD-3-Clause is selected with a
    note. woofwoof 1.0.2 (fontcull's default woff2 feature) bundles Google WOFF2
    C++ under vendor/woff2; its license is included as
    mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt (1,090 bytes,
    SHA-256 8cefe53dc80c1ac5ad0c3491da9999286433f1276044c85e3b4727f388d2619f).
    Skia C++ is not itemized in the SBOM. skia-bindings 0.93.1 metadata gives
    Skia m145-0.92.0 (rust-skia commit 319323662b1685a112f5459850463271d984b156,
    Skia branch m145); mtdxpdf 0.4.0 source (sdist; fork github.com/mtt-mtt/dxpdf-mt
    at commit 68fef23c0f564418c67805281ede7d3189f39bb4) enables skia features
    embed-freetype, textlayout, svg, and gl on Windows (defaults binary-cache,
    embed-icudtl, pdf). rust-skia strips embed-freetype on Windows MSVC
    (uses_freetype() returns false; skia_use_freetype=false), so Windows uses
    system DirectWrite font APIs. The exact Windows prebuilt archive key is
    319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout
    (rust-skia/skia-binaries release 0.93.1; SHA-256
    a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3; 14 entries).
    Its icudtl.dat (10,468,208 bytes; SHA-256 9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92)
    is embedded byte-for-byte in installed dxpdf/_native.pyd (SHA-256
    aa66e2dc...; 42,271,744 bytes) at offset 0x1bee448; 2,812 strings match
    prebuilt skia.lib. Prebuilt library members contain only Skia modules plus
    Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53,
    Wuffs 0.3.3, and zlib 1.3.0.1-motley; no FreeType, libwebp, ANGLE, Vulkan,
    D3D, EGL, X11, fontconfig, Brotli, WOFF2, DNG SDK, or XPS objects are in the
    Skia prebuilt archive, and no FreeType strings are in the binary. Skia
    BSD-3, Expat, HarfBuzz, ICU, libjpeg-turbo, libpng, zlib, and Wuffs notices
    are included under mtdxpdf/third-party/skia with DEPS revisions; the
    FreeType FTL notice is retained conservatively although Windows does not
    link FreeType.
    Provenance: mtdxpdf 0.4.0 is published by PyPI user MtRick from
    github.com/mtt-mtt/dxpdf-mt; it is a fork of nerdy.pro's dxpdf (LICENSE
    retains Copyright (c) 2026 nerdy.pro). nerdy.pro replied 2026-12-29 that
    mtdxpdf is not theirs and looks like a fork of dxpdf; that inquiry did not
    reach the mtdxpdf publisher. No request was sent to the fork maintainer;
    technical verification was completed from public source, the prebuilt
    archive, and the installed binary.
    Status: notices assembled and technical Skia/prebuilt-binary composition
    verified (F-03 partially resolved only for legal review). Candidate-001
    confirmed dxpdf/_native.pyd SHA-256 aa66e2dc... matches the locked wheel and
    embedded SBOM hash 8cba4249... matches; its frozen snapshot has 130 mtdxpdf
    Rust sets (132 files) and 11 Skia files, and predates the WOFF2 license and
    completed F-02 Qt set. The current source has 130 Rust sets (133 files) and
    11 Skia files. UNRESOLVED RELEASE BLOCKER: legal review of the notices
    remains; no fork-maintainer confirmation is pending.

13. OpenSSL
    Version: OpenSSL 3.5.9 (as recorded in the runtime provenance review)
    File: OpenSSL/LICENSE.txt
    License: Apache-2.0. Evidence: official OpenSSL tag openssl-3.5.9
    LICENSE.txt:
    https://raw.githubusercontent.com/openssl/openssl/openssl-3.5.9/LICENSE.txt
    SHA-256: 7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a
    Status: official LICENSE.txt available. Candidate-001 had two
    libcrypto/libssl families: libcrypto-3.dll and libssl-3.dll (3.5.9,
    PSF-signed) match the installed CPython 3.15.2 files; UNSOURCED
    DISCREPANCY: libcrypto-3-x64.dll (SHA-256 f8839fd7...) and
    libssl-3-x64.dll (6af55a4d...), both 3.5.9 and NotSigned, came from the
    Freebuff Desktop Git ucrt64in directory outside locked inputs.
    Candidate-002 and candidate-003 (2026-12-30) rebuilt with the build PATH
    cleanup and contain neither x64 DLL; only the CPython libcrypto-3.dll and
    libssl-3.dll remain. Check third-party notice obligations not covered
    by LICENSE.txt.
    Note: this CPython OpenSSL 3.5.9 copy is separate from the OpenSSL 4.1.1
    copy statically linked in cryptography's _rust.pyd, which is documented in
    item 5 and under cryptography/third-party/openssl/.

14. SQLite
    Version: SQLite 3.53.4 (as reported by the installed Python runtime)
    File: SQLite/NOTICE.txt (factual provenance note, not license text)
    License: public domain. SQLite's deliverable code requires no license text;
    source statement: https://www.sqlite.org/copyright.html. Status: note
    available; no license text required.

15. PyInstaller bootloader and PyInstaller Community Hooks
    Locked build versions: PyInstaller 6.22.3, pyinstaller-hooks-contrib 2026.9
    Files: PyInstaller/COPYING.txt, PyInstaller/hooks-contrib-LICENSE.txt
    - Before 2026-12-26, PyInstaller was NOT installed in the development
      virtual environment. Its license was fetched from the official v6.22.3
      tag:
      https://raw.githubusercontent.com/pyinstaller/pyinstaller/v6.22.3/COPYING.txt
      SHA-256: 0598064c7d2718e38d7914a7d08343b2fa008e3bea9ebba2aa7a6ffa5900dd64
    - Hooks license extracted from the locked PyPI wheel
      pyinstaller_hooks_contrib-2026.9-py3-none-any.whl (license file
      pyinstaller_hooks_contrib-2026.9.dist-info/licenses/LICENSE). It states
      GPL-2.0-or-later for standard hooks/files and Apache-2.0 for runtime
      hooks found in _pyinstaller_hooks_contrib/rthooks.
    Bootloader licensing note: PyInstaller COPYING includes the bootloader
    exception; review the exact runtime hooks and embedded files used by the
    eventual build. Candidate-001 ran build-time hook collection and embedded
    licence checks passed (including hooks-contrib licence text); manual review
    of the exact runtime hooks remains open.

16. Microsoft Visual C++ runtime DLLs
    File: Microsoft/MSVC-RUNTIME.md (inventory, hashes, signers, Microsoft
    redistribution terms review, and open items). No Microsoft license text is
    copied into this folder; Microsoft Software License Terms govern use.
    Inputs: 20 installed wheel DLLs (10 in PySide6 6.12.0 and 10 in shiboken6
    6.12.0; 14.44.35211.0 except vcamp140/vcomp140 14.24.28127.4; all
    Authenticode Valid; 3 per package Microsoft-signed and 7 Qt-signed) plus
    VCRUNTIME140.dll and VCRUNTIME140_1.dll 14.51.36247.0 from PythonCore
    3.15.2. No debug_nonredist files are present.
    Terms: the Visual Studio 2022 redistributable page permits copying and
    distributing unmodified files in the VC\redist folder and subfolders
    (except debug_nonredist); the C++ redistribution page states that
    distribution of the runtime package, merge modules, and individual binaries
    is limited to licensed Visual Studio users and subject to Microsoft
    Software License Terms.
    Status: inventory, Microsoft terms review, official Microsoft
    14.44.35211.0 payload comparison, and build-machine runtime confirmation
    are complete (F-05 partially resolved only for D-5 entitlement/legal
    review). Official VC_redist.x64.exe 14.44.35211.0 (25,635,768 bytes;
    SHA-256 cc0ff0eb...; Valid Microsoft Corporation) was downloaded and its
    x64 minimum runtime MSI payload extracted. All 8 bundled wheel DLLs match
    the official Microsoft 14.44.35211.0 PE payload after removing the
    checksum/security directory/signature table, including the two bundled
    Qt-signed files PySide6/MSVCP140_1.dll and MSVCP140_2.dll; only the
    signature block differs. Wheel copies of vcamp140.dll and vcomp140.dll
    are older 14.24.28127.4 files that differ from the official payload and
    are not bundled. The 2 root VCRUNTIME140 files are 14.51.36247.0 from
    official PythonCore 3.15.2 with Valid Microsoft signatures. Candidate-001
    bundles 10 of 22 inputs (5 PySide6, 3 shiboken6, 2 root); all hashes,
    versions, and signatures match (8 Microsoft-signed, 2 Qt-signed, all
    Valid). Omitted: PySide6/concrt140, msvcp140_codecvt_ids, vcamp140,
    vccorlib140, vcomp140; shiboken6/concrt140, msvcp140_1, msvcp140_2,
    msvcp140_codecvt_ids, vcamp140, vccorlib140, vcomp140. An import scan of
    all 76 bundled PE entries found no import (normal or delay-load) of the
    12 omitted DLL names; only msvcp140, msvcp140_1, msvcp140_2, vcruntime140,
    and vcruntime140_1 are imported. Packaged candidate --release-smoke passed
    15/15 from a non-project directory (exit 0; build machine). Open: (a)
    owner confirmation that distribution is covered by a licensed Visual
    Studio user with redistribution rights; (b) legal review of whether the
    two bundled Qt-signed re-signed copies qualify as permitted unmodified
    redistributables (D-5). Clean-machine smoke without a system VC++ runtime
    remains an F-08 check.

Additional bundled/compiled runtime components
----------------------------------------------
The CPython LICENSE.txt includes notices for incorporated libraries such as
libffi, bzip2, zlib/zlib-ng, liblzma, mpdecimal, Expat, and other components in
the installed Python build. Qt third-party attribution for the Qt Core, GUI, Network, Image Formats, Qt PDF 6.140.0, and opengl32sw
components is in Qt/third-party/ (59 attribution files and 2 official Qt 6.12.0 SBOMs).
Candidate-001 matched the Qt file set to the locked wheels; Qt6Pdf.dll/Qt6PdfWidgets.dll
6.140.0.0 match Qt PDF 6.140.0 (F-02 technical notices complete; candidate-003 embeds the updated set). These items and the runtime
provenance review remain open where noted below. Do not treat this folder as a
complete legal clearance.

Unresolved release blockers/questions before Beta 0.4.2 distribution
-----------------------------------------------------------------
1. Qt/PySide6/shiboken6: F-01 technical Qt compliance package is complete
   (About/Help LGPLv3 statement and Qt copyright; LGPL-3.0/GPL-3.0 texts;
   Qt/SOURCE-OFFER.md written source offer; Qt/BUILD-AND-RELINK.md
   rebuild/relinking instructions; 59 third-party notices). F-01 remains
   partially resolved only for counsel review of the Qt licence option and
   combined-work/relinking wording (D-3), counsel review of the MPL-2.0
   source statement (D-4). Candidate-003 completed next-candidate
   build/artifact verification on 2026-12-30. URV relies on the LGPL-3.0
   option and does not rely on a
   commercial Qt entitlement. A separate URV commercial licence option
   (added 2026-12-31; root COMMERCIAL-LICENSING.md) does not change Qt's
   LGPL-3.0 terms; a proprietary executable still needs LGPL-3.0 compliance
   or a commercial Qt licence. F-07 remains
   partially resolved only for D-3 counsel review: URV is GPL-3.0-or-later;
   all locked runtime components have permissive, LGPL/GPLv3-option, or
   bootloader-exception terms (Microsoft runtime under D-5); candidate-001
   has no GPL-only Qt modules; the GitHub repository is public and main is at
   1130ed6 (LICENSE, README licence text, DECISIONS, build instructions, and
   the F-02 to F-07 compliance records). Candidate-001 matched 145 Qt entries to the
   locked wheels, 21 plugins, and 99 translations; QtSvg.pyd is absent.
   F-02 technical Qt third-party notices are complete (59 attributions,
   2 official Qt 6.12.0 SBOMs; Qt PDF 6.140.0 matches 6.140.0.0); F-02
   remains partially resolved only for counsel review of the MPL-2.0
   source-availability statement (D-4). Candidate-001's frozen snapshot still
   embeds the earlier 55 Qt attributions and 319 files; rebuild to embed the
   complete set.
2. mtdxpdf: F-03 partially resolved only for legal review. Candidate-001
   matched _native.pyd (`aa66e2dc...`) and embedded SBOM (`8cba4249...`) to
   locked inputs. Technical notices and Windows Skia composition are complete:
   the published rust-skia 0.93.1 prebuilt archive key
   319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout
   (SHA-256 a67adec6...) matches embedded icudtl.dat (9ae98c06...) at offset
   0x1bee448; prebuilt libraries contain only Skia modules plus Expat 2.7.1,
   HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3,
   and zlib 1.3.0.1; FreeType is stripped on Windows MSVC. woofwoof 1.0.2's
   bundled Google WOFF2 C++ license is included in the current source
   (candidate-001's frozen snapshot predates it). Open: legal review; F-08
   rebuild to refresh the candidate notice snapshot.
3. Microsoft Visual C++ runtime: F-05 partially resolved only for legal
   review (D-5). Technical work is complete. Candidate-001 bundles 10 of 22
   inventoried DLLs (all present hashes, versions, and signatures match;
   8 Microsoft-signed, 2 Qt-signed) and the 12 omitted DLLs are not imported
   by any of the 76 bundled PE entries; packaged --release-smoke passed 15/15
   on the build machine. All 8 bundled wheel DLLs match official Microsoft
   14.44.35211.0 PE payloads after removing the signature block; the two
   bundled Qt-signed copies (PySide6/MSVCP140_1.dll, MSVCP140_2.dll) differ
   only in signature. Open: licensed Visual Studio entitlement confirmation;
   legal review of the re-signed copies against the unmodified-file terms.
   Clean-machine smoke without a system VC++ runtime remains an F-08 check.
4. cryptography: F-04 partially resolved only for legal review. Technical
   notice/composition work is complete: OpenSSL 4.1.1 source archive verified
   (no NOTICE; AUTHORS.md and ACKNOWLEDGEMENTS.md included); 33 published
   crate archives checked (no NOTICE; pyo3-ffi ACKNOWLEDGEMENTS added); full
   Apache-2.0 text added for openssl 0.10.82; cryptography 51.0.1 workspace
   source checked. Candidate-001 matched _rust.pyd (`2ae1a27c...`) and embedded
   SBOM/licence hashes to locked inputs; its frozen snapshot predates the four
   new F-04 files. Open: legal review of notices; F-08 rebuild to refresh
   notices.
5. OpenSSL x64 DLL discrepancy and runtime provenance: candidate-001 included
   unsigned libcrypto-3-x64.dll (`f8839fd7...`) and libssl-3-x64.dll
   (`6af55a4d...`) from the Freebuff Git ucrt64in directory outside
   locked inputs (F-08). Candidate-002 and candidate-003 (2026-12-30) rebuilt
   with the build PATH cleanup; their 74 bundled binaries contain neither
   DLL, and only the CPython libcrypto-3.dll and libssl-3.dll remain. Other
   runtime files (python315.dll, sqlite3.dll, extensions) matched installed
   CPython 3.15.2.
6. Release notice package: candidate-001 verified (255 components, 321 files,
   319 licence files) and embedded/recipient licence files matched source.
   F-06 technical notice-package work is complete. The source package now
   copies URV's own GPL-3.0-or-later LICENSE unchanged from the repository
   root to THIRD-PARTY-NOTICES/LICENSE (35,147 bytes; SHA-256 8ceb4b9e...),
   labels it in README.md, THIRD-PARTY-LICENSES.md, and manifest.json, and
   the verifier requires it to match root LICENSE byte-for-byte. The current
   source package (with the completed F-02 Qt set, F-03 WOFF2 license/Skia
   evidence, F-04 OpenSSL/Rust notice additions, URV LICENSE, and F-01 Qt
   source-offer/relinking documents) verifies
   with 259 components, 335 files, and 332 licence files. Candidate-001's
   frozen snapshot predates F-08, lacks the root URV LICENSE, lists F-01 to
   F-07, and uses pre-build wording. Candidate-002 (2026-12-30) regenerated
   and verified the notice package at 259 components, 335 files, 332 licence
   files, including URV LICENSE and the F-01 Qt documents; candidate-003
   (2026-12-30) verified the same package with all 332 embedded files matching
   the recipient mirror and source byte for byte. F-06 technical work and
   candidate verification are complete.

Candidate-001 artifact inspection (2026-12-29, F-08)
----------------------------------------------------
Artifact: C:@BS@URV-builds@BS@candidate-001@BS@dist@BS@URV.exe, 78,268,468 bytes,
SHA-256 2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea,
FileVersion/ProductVersion 0.4.2, NotSigned. Built from commit 149e692 with
the isolated hash-locked pipeline; pip check, validate_code.py, executable
verification, and notice verification passed. Full evidence is in
docs/CANDIDATE_001_ARTIFACT_INSPECTION.md. F-08 is PARTIALLY RESOLVED.
Passed checks: PE AMD64/GUI metadata; 592 archive entries; all 384 resources,
76 binaries, 503 data entries, and 632 modules present; prohibited content
absent; 319 embedded ThirdPartyLicenses files and 57 wheel licence files match;
native hashes match locked wheels; CPython/SQLite/OpenSSL runtime files match.
Discrepancies: unsourced OpenSSL x64 DLLs above; frozen candidate notice
folder lacks the source-added root URV LICENSE; stale manifest/README (F-01
to F-07 only). Qt PDF 6.140.0.0
is now matched to Qt PDF 6.140.0 (not a discrepancy). The MSVC runtime item is
resolved technically: the 10 bundled DLLs are the complete imported set, no
bundled PE imports the 12 omitted DLLs, and packaged --release-smoke passed
15/15 on the build machine (F-05 technical work complete; D-5 entitlement and
legal review remain).
Open F-08 checks: (1) clean rebuild completed 2026-12-30 by candidate-002
and candidate-003 (build PATH cleanup; no unsourced OpenSSL x64 DLLs);
(2) MSVC record and omitted-DLL runtime confirmation completed 2026-12-29
(F-05 technical work complete; D-5 remains); (3) notice package refresh
completed by candidate-002 and candidate-003 (259 components / 335 files /
332 licence files; includes URV LICENSE and F-01 Qt documents);
(4) sign/timestamp, verify Valid, and recompute hashes;
(5) run packaged --release-smoke on a clean Windows machine without a system
VC++ runtime and inspect all 15 checks (build-machine 15/15 pass recorded
2026-12-29); (6) complete the manual clean-machine checklist; (7) run final
security scans and retain the final signed archive/inventory.
The candidate is unsigned and NOT CLEARED for public distribution.
The candidate is unsigned and NOT CLEARED for public distribution.

Candidate-002 clean rebuild (2026-12-30, F-08)
-----------------------------------------------
Artifact: C:\URV-builds\candidate-002\dist\URV.exe, 75,870,983 bytes,
SHA-256 2159b2d91f305e4f6b8ac5ab7977e8e1c8d6dee71ae7ead597bcc47720410ac8,
NotSigned. Built from local main after fb06eda with the build-input fix
(build PATH cleanup and DLL rejection); the caller PATH still contained
Freebuff Git ucrt64\bin and the build script removed it. pip check,
validate_code.py, executable verification, and notice verification passed
(259 components, 335 files, 332 licence files; recipient mirror matches all
332 source files). The 74 bundled binaries contain no libcrypto-3-x64.dll or
libssl-3-x64.dll; CPython libcrypto-3.dll and libssl-3.dll remain.
Candidate-002 is unsigned and has not been smoke-tested or manually checked
on a clean machine. Candidate-001 is unchanged. F-08 remains PARTIALLY
RESOLVED for the UNKNOWN / not-tested manual items.

Candidate-003 build and notice verification (2026-12-30, F-08)
-------------------------------------------------------------
Artifact: C:\URV-builds\candidate-003\dist\URV.exe, 75,872,894 bytes,
SHA-256 7a3c37a4d0dba6ae1c8da151c70084ee3b45c7295eb6e9264e417a84ac5a4194,
FileVersion/ProductVersion 0.4.2, NotSigned. Built from commit 126a65f with
the isolated hash-locked pipeline. pip check, validate_code.py, executable
verification, and notice verification passed (259 components, 335 files,
332 licence files). THIRD-PARTY-NOTICES/LICENSE matches root LICENSE
(35,147 bytes; SHA-256 8ceb4b9e...), and licenses/Qt/SOURCE-OFFER.md and
licenses/Qt/BUILD-AND-RELINK.md are present and match the source files.
Independent inspection passed all 20 checks: PE AMD64/GUI with icon/version
resources; 603 archive entries; all 397 resources, 74 binaries, 516 data
entries, and 632 modules present; 332 embedded ThirdPartyLicenses files match
the recipient mirror and source byte for byte; 57 wheel licence files match;
native, Qt, and MSVC hashes match; no binary came from outside locked inputs;
no libcrypto-3-x64.dll or libssl-3-x64.dll; CPython libcrypto-3.dll and
libssl-3.dll remain; prohibited content absent; no pre-build wording. The
executable does not embed root LICENSE as its own file; the recipient folder
supplies it, and the GPL-3.0 text is embedded at
ThirdPartyLicenses/Qt/GPL-3.0-only.txt. The recorded pipeline build at
C:\URV-builds\candidate-003 is unsigned. A signed candidate-003 executable was
produced on 2026-12-30 at
C:\Users\mmatt\OneDrive\URV development\builds\candidate-003\dist\URV.exe
(75,883,952 bytes; SHA-256 2F4A741D48A6EFD89E8DB6629F438DC1AF55B79D31C9200A17F01F61BD7510EE;
FileVersion/ProductVersion 0.4.2; Authenticode Valid, SSL.com code-signing
certificate and timestamp). Its build/release/URV.exe.sha256 holds the signed hash
2F4A741D...; the pre-signing hash 7a3c37a4... is kept in
URV.exe.pre-signing.sha256; signature-status.txt reads Signed. The tester
reported a Windows Sandbox smoke test (9/9 passed) and manual checks on that
file: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and
settings recovery; UNKNOWN for error paths, worker timeouts, and cleanup (see
docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md). The owner directed on 2026-12-30 that the clean-machine test is finished; the automated
--release-smoke was not run and was accepted as not required; the UNKNOWN items and scans are
untested manual items remain open; the final artifact/notice comparison, security scans, and signed archive were completed on 2026-12-30 (docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md). Candidate-001 and candidate-002 are unchanged. F-01 next-candidate build/artifact verification
is complete; F-01 remains PARTIALLY RESOLVED only for D-3/D-4 counsel review.
F-08 remains PARTIALLY RESOLVED for the UNKNOWN / not-tested manual items.

Evidence conventions
--------------------
- Installed package evidence comes from the locked Python 3.15.2 x64 virtual
  environment used for the Beta 0.4.2 build assessment.
- Upstream files are from the official tags/releases named above on 2026-12-26.
- Candidate-001 evidence (2026-12-29) is from static inspection of the unsigned
  Beta 0.4.2 candidate and its notice package; see
  docs/CANDIDATE_001_ARTIFACT_INSPECTION.md.
- SHA-256 values are recorded for fetched upstream texts to make the copies
  traceable. Installed package copies are verified by their source paths and
  package metadata.
- F-02 completion update on 2026-12-29: official Qt 6.12.0 installer
  CycloneDX SBOMs copied to Qt/third-party/sboms/ (SPDX variant hashes in
  components.json); Qt PDF notices regenerated from qt/qtwebengine v6.140.0 and
  qtwebengine-chromium commit e2b413ea... (README.chromium/README.pdfium,
  LICENSE files, version.json, CHROMIUM_VERSION); opengl32sw.dll evidence from
  the 6.12.0 installer package filename and binary strings.
- F-03 completion update on 2026-12-29: added bundled Google WOFF2 C++ license
  for woofwoof 1.0.2 (fontcull's default woff2 feature); verified Windows Skia
  composition from rust-skia source, the published 0.93.1 prebuilt archive
  (SHA-256 a67adec6...), embedded icudtl.dat (9ae98c06...), and binary strings;
  FreeType is stripped on Windows MSVC and its FTL notice is conservative.
- F-04 completion update on 2026-12-29: verified the OpenSSL 4.1.1 source
  archive (SHA-256 cb6a1080...) and all 33 published crate archives; no NOTICE
  file exists; added OpenSSL AUTHORS.md and ACKNOWLEDGEMENTS.md, full
  Apache-2.0 text for the openssl 0.10.82 crate, and pyo3-ffi 0.30.1
  ACKNOWLEDGEMENTS; corrected vcpkg/target-lexicon license copies; verified
  cryptography 51.0.1 workspace source and installed _rust.pyd evidence.
- F-02 to F-06 additions on 2026-12-28: Qt 6.12.0 source tags (qtbase,
  qtimageformats) for exact-version Qt attributions; Qt 6.12 online attribution
  pages for Qt PDF and opengl32sw (llvmpipe, LLVM); OpenSSL openssl-4.1.1 tag
  for LICENSE.txt (NOTICE returned HTTP 404); published crate archives through
  the docs.rs source viewer for exact SBOM versions; project repository texts
  where a crate archive omitted a license file; Skia DEPS-pinned files for the
  Skia third-party notices. SBOM copies and their SHA-256 hashes are recorded in
  mtdxpdf/third-party/components.json and cryptography/third-party/components.json.
- F-05 completion update on 2026-12-29: downloaded the official Microsoft
  VC_redist.x64.exe 14.44.35211.0 (25,635,768 bytes; SHA-256 cc0ff0eb...;
  Valid Microsoft Corporation) and extracted the x64 minimum runtime payload.
  All 8 bundled wheel DLLs match the official Microsoft PE payload after
  removing the signature block, including bundled Qt-signed
  PySide6/MSVCP140_1.dll and MSVCP140_2.dll; vcamp140/vcomp140 wheel copies
  are older 14.24.28127.4 and are not bundled. Scanned all 76 bundled PE
  entries: none imports the 12 omitted DLLs (normal or delay-load). Packaged
  candidate --release-smoke passed 15/15 from a non-project directory; the
  candidate hash was unchanged (2a41efda...). Version decision: keep the
  locked 10-file set.
- F-06 completion update on 2026-12-29: added URV's own GPL-3.0-or-later
  licence as THIRD-PARTY-NOTICES/LICENSE, copied unchanged from repository
  root LICENSE (35,147 bytes; SHA-256 8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903),
  labelled in README.md, THIRD-PARTY-LICENSES.md, and manifest.json; the
  verifier requires it and checks byte equality with root LICENSE. Source
  notice package verifies with 259 components, 335 files, 332 licence files;
  candidate-001's frozen 255/321/319 snapshot is unchanged and lacks it.
  F-06 technical work is complete; next candidate refresh was completed by
  candidate-002 on 2026-12-30 and verified by candidate-003 with matching
  embedded notices on 2026-12-30.
- F-01 completion update on 2026-12-29: added Qt/SOURCE-OFFER.md (LGPLv3
  notice, written source offer through the public GitHub issue tracker, and
  upstream source locations) and Qt/BUILD-AND-RELINK.md (rebuild/relink
  procedure for a modified Qt/PySide6/shiboken6 build); About and
  Third-Party Software dialogs now state the LGPLv3 use, Qt copyright, and
  notice location. Source notice package verifies with 259 components,
  335 files, 332 licence files. Next-candidate build/artifact verification was
  completed by candidate-003 on 2026-12-30; counsel review (D-3/D-4) remains;
  no legal conclusion is given.
- Candidate-002 clean rebuild on 2026-12-30: added build PATH cleanup and
  DLL rejection in packaging/build_release.py and urv.spec; rebuilt to
  C:/URV-builds/candidate-002 (SHA-256 2159b2d9...), no libcrypto-3-x64.dll
  or libssl-3-x64.dll, notice package 259 components / 335 files / 332
  licence files. Candidate-001 is unchanged.
- Candidate-003 build and inspection on 2026-12-30: rebuilt from commit
  126a65f to C:/URV-builds/candidate-003 (SHA-256 7a3c37a4...); verified the
  259/335/332 notice package with URV LICENSE and F-01 Qt documents, and
  passed the 20-check artifact inspection (603 archive entries; all 332
  embedded ThirdPartyLicenses files match the recipient mirror and source;
  57 wheel licence files match; no unsourced OpenSSL x64 DLLs). A signed
  candidate-003 executable was produced on 2026-12-30 (SHA-256 2F4A741D...,
  Authenticode Valid); the tester reported a Windows Sandbox smoke test (9/9
  passed) and manual checks on that file: PASS for startup notice, DOCX, eCTD
  v3, reports and exports, eSTAR, settings recovery; UNKNOWN for error paths,
  worker timeouts, cleanup. The owner directed on 2026-12-30 that the clean-machine test is finished; the automated --release-smoke was not run and was accepted as not required; the UNKNOWN items,
  and manual items not tested remain open. The final artifact/notice comparison, security scans, and signed archive were completed on 2026-12-30 (docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md). Candidate-001 and
  candidate-002 are unchanged.
- Commercial licence option update on 2026-12-31: added root
  COMMERCIAL-LICENSING.md and CONTRIBUTING.md; updated the README licence
  section, About dialog, notice-package wording, and licence status records.
  Public source stays GPL-3.0-or-later; existing GPL copies, including
  candidate-003 and its frozen notice package/archive, are unchanged.
  Candidate-003 was built before this wording, so a new build is needed to
  carry it. No dependency, code, binary, or archive changed.
