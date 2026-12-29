URV Beta 0.4.2 - Third-Party License and Notice Inventory
========================================================

Status: prepared for source-side packaging validation; Beta 0.4.2 has NOT been
built, signed, released, or distributed. This inventory does not by itself
establish license compliance. The unresolved items at the end of this file are
release blockers/questions that require review before distribution.

This folder is the recipient-accessible license inventory for the proposed
Windows Beta 0.4.2 distribution. The Windows packaging configuration selects the
files in this folder, excluding internal files such as this project's working
tracker workbook and placeholder .gitkeep files. Internal working records are
not part of the recipient inventory.

The release build also assembles a recipient-facing THIRD-PARTY-NOTICES folder
next to URV.exe (README.md, THIRD-PARTY-LICENSES.md, licenses/, manifest.json)
from this folder with packaging/notice_package.py. See docs/RELEASE_BUILD.md.
The release manifest and verification are in place, but no executable has been
built, so end-to-end release assembly is not yet verified.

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
   library versions listed in the runtime provenance review.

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
   - Qt/third-party/attribution/*.txt  (55 attribution files: 44 Qt 6.12.0
     source-tag entries for Qt Core/GUI/Network/Image Formats, 9 Qt PDF
     entries, and 2 opengl32sw/Mesa llvmpipe/LLVM entries)
   - Qt/third-party/components.json  (sources, raw URLs/tags, SHA-256)
   - Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md  (Public Suffix List/libpsl)
   - Qt/third-party/LGPL-OBLIGATIONS.md  (separate LGPLv3 obligation list)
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
   Third-party notices (2026-12-28): Qt Core/GUI/Network/Image Formats entries
   were generated from the exact Qt 6.12.0 source tags (qtbase, qtimageformats)
   because the online Qt 6.12.1 documentation lists newer versions (for example
   libpng 1.6.59 vs 1.6.58, libjpeg-turbo 3.2.1 vs 3.2.0, FreeType 2.15.0 vs
   2.14.3, HarfBuzz 15.1.0 vs 14.5.0, PCRE2 10.49 vs 10.48, zlib 1.4 vs 1.3.2,
   TinyCBOR 7.1 vs 7.0, MD4C 0.6.0 vs 0.5.3). Qt PDF, Mesa llvmpipe, and LLVM
   entries use the Qt 6.12 online attribution pages (site label 6.12.1) because
   the PySide6 6.12.0 wheels have no SBOM and no v6.12.0-tagged Qt PDF
   attribution JSON was found in the public qtwebengine mirror. The Qt PDF
   libpng page did not resolve (HTTP 404); the qtbase v6.12.0 libpng notice is
   included as a substitute. Non-Windows Qt components (android-native-style,
   forkfd, android-gradle-wrapper, dejayvu, xcb-xinput, qeventdispatcher_cf)
   and Qt modules not shipped by URV are excluded with reasons in README.md.
   Status: third-party attribution content is assembled (F-02 partially
   resolved). UNRESOLVED: exact Qt 6.12.0 Qt PDF/opengl32sw versions need an
   authoritative SBOM from a Qt Online Installer kit or configured build; the
   actual built-binary Qt file list must be matched to the notice inventory;
   Qt/PySide6 LGPLv3/open-source obligations and commercial entitlement remain
   open (F-01). F-07 owner decision (2026-12-29): URV uses GPL-3.0-or-later
   (root LICENSE); compatibility review and source publication remain pending.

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
   Status: complete installed-wheel set copied. Verify that the bundled
   pypdfium2_raw/pdfium.dll matches the locked wheel and that the build-license
   list corresponds to that binary; PDFium third-party attribution must remain
   available to recipients.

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
   - cryptography/third-party/licenses/<name>-<version>/  (40 component sets)
   License metadata: Apache-2.0 OR BSD-3-Clause. Evidence: installed
   cryptography-51.0.1.dist-info/licenses, including the wheel sboms folder.
   Native component: cryptography/hazmat/bindings/_rust.pyd is present.
   The OpenSSL SBOM records OpenSSL 4.1.1 (statically linked, win64, no-shared;
   source SHA-256 cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62).
   No NOTICE file exists in the openssl-4.1.1 tag (HTTP 404); LICENSE.txt is
   included. All 40 declared Rust components have a selected license text and
   author/copyright record (license selection rule in components.json).
   self_cell 1.3.0 declares Apache-2.0 OR GPL-2.0-only; Apache-2.0 is selected.
   Status: third-party notices assembled (F-04 partially resolved). UNRESOLVED:
   built-artifact verification of _rust.pyd and legal review remain; the
   seven cryptography-* workspace crates use the project LICENSE.APACHE because
   they are not published separately on docs.rs.

6. cffi
   Version: cffi 2.1.1
   File: cffi/LICENSE
   License: MIT-0. Evidence: installed cffi-2.1.1.dist-info/licenses/LICENSE.
   Native component: _cffi_backend.cp315-win_amd64.pyd. Status: available.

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
    - mtdxpdf/third-party/licenses/<name>-<version>/  (130 component sets)
    - mtdxpdf/third-party/skia/NOTICE.md, LICENSE.txt, licenses/* (10 files)
    License metadata: MIT. Native component: dxpdf/_native.pyd.
    Evidence: installed mtdxpdf-0.4.0.dist-info/licenses/LICENSE, installed
    dxpdf/fonts/licenses/README.md (states that no font files are bundled),
    installed mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json.
    The SBOM lists 130 components for all targets/build dependencies; all 130
    declared components are included as a conservative superset (not every
    crate is necessarily linked into the Windows extension). License texts were
    copied from the published crate archives via docs.rs for the exact SBOM
    versions; where a crate archive omitted a license file, the project
    repository text was used (recorded in components.json). Brotli-decompressor
    4.0.3 declares BSD-3-Clause OR MIT but its archive contains only the
    BSD-3-Clause text, so BSD-3-Clause is selected with a note.
    Skia C++ is not itemized in the SBOM. skia-bindings 0.93.1 metadata gives
    Skia m145-0.92.0 (rust-skia commit 319323662b1685a112f5459850463271d984b156,
    Skia branch m145); mtdxpdf 0.4.0 source (sdist; fork github.com/mtt-mtt/dxpdf-mt
    at commit 68fef23c0f564418c67805281ede7d3189f39bb4) enables skia features
    embed-freetype, textlayout, and svg, plus gl on Windows (defaults
    binary-cache, embed-icudtl, pdf). Skia BSD-3, FreeType, HarfBuzz, ICU,
    Expat, libjpeg-turbo, libpng, zlib, and Wuffs notices are included under
    mtdxpdf/third-party/skia with revisions from Skia's DEPS file; the
    installed _native.pyd contains corroborating library strings.
    Provenance: mtdxpdf 0.4.0 is published by PyPI user MtRick from
    github.com/mtt-mtt/dxpdf-mt; it is a fork of nerdy.pro's dxpdf (LICENSE
    retains Copyright (c) 2026 nerdy.pro). nerdy.pro replied 2026-12-29 that
    mtdxpdf is not theirs and looks like a fork of dxpdf; that inquiry did not
    reach the mtdxpdf publisher. The fork maintainer is the correct contact;
    no request has been sent to the fork maintainer yet.
    Status: notices assembled (F-03 partially resolved). UNRESOLVED RELEASE
    BLOCKER: fork-maintainer confirmation of the exact Skia build/prebuilt
    binary composition and any additional Skia third-party code is not
    available; request to the fork maintainer not yet sent. Exact linked Rust
    crate subset and Skia contents require built-artifact verification (F-08).

13. OpenSSL
    Version: OpenSSL 3.5.9 (as recorded in the runtime provenance review)
    File: OpenSSL/LICENSE.txt
    License: Apache-2.0. Evidence: official OpenSSL tag openssl-3.5.9
    LICENSE.txt:
    https://raw.githubusercontent.com/openssl/openssl/openssl-3.5.9/LICENSE.txt
    SHA-256: 7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a
    Status: official LICENSE.txt available. UNRESOLVED QUESTION: verify the
    exact OpenSSL copy shipped with the built CPython/PySide6 binaries and any
    third-party code notice obligations not covered by the project LICENSE.txt.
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
    eventual build. Status: available for source-side preparation; build-time
    application to a built artifact remains unverified because no executable
    was built.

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
    Status: inventory and documentation complete for the installed inputs (F-05
    partially resolved). UNRESOLVED: (a) owner confirmation that distribution
    is covered by a licensed Visual Studio user with redistribution rights;
    (b) legal review of the Qt-signed copies against the unmodified-file terms
    (no local Visual Studio VC\redist or redist.txt was available for a
    byte-for-byte comparison); (c) built-artifact verification of the actual
    bundled DLL set.

Additional bundled/compiled runtime components
----------------------------------------------
The CPython LICENSE.txt includes notices for incorporated libraries such as
libffi, bzip2, zlib/zlib-ng, liblzma, mpdecimal, Expat, and other components in
the installed Python build. Qt third-party attribution for the expected Qt
Core, GUI, Network, Image Formats, PDF, and opengl32sw components is now in
Qt/third-party/; this attribution still requires built-binary matching and
resolves only the attribution part of F-02. These items and the runtime
provenance review remain open where noted below. Do not treat this folder as a
complete legal clearance.

Unresolved release blockers/questions before Beta 0.4.2 distribution
-----------------------------------------------------------------
1. Qt/PySide6/shiboken6: LGPLv3/open-source compliance and source
   availability, and commercial/licensing entitlement (F-01). URV's own
   licence is GPL-3.0-or-later (owner decision, 2026-12-29; root LICENSE), but
   F-07 remains partially resolved until compatibility review and source
   publication are complete. Third-party attribution content is present under
   Qt/third-party/ (F-02 partially resolved); confirm the Qt 6.12.0 Qt PDF and
   opengl32sw component versions against an authoritative SBOM, and match the
   actual built-binary Qt file list to the notice inventory.
2. mtdxpdf: F-03 partially resolved. SBOM, 130 Rust component notices, and
   Skia third-party notices are present under mtdxpdf/third-party/. Open:
   fork-maintainer confirmation of the exact Skia build/prebuilt binary
   composition (upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork,
   not theirs; request to github.com/mtt-mtt/dxpdf-mt not yet sent),
   built-artifact verification of the linked crate subset and Skia contents,
   and legal review.
3. Microsoft Visual C++ runtime: F-05 partially resolved. Inventory and terms
   review are in Microsoft/MSVC-RUNTIME.md. Open: confirmation that
   distribution is covered by a licensed Visual Studio user with
   redistribution rights; review of the Qt-signed runtime copies against the
   unmodified-file redistribution terms; built-artifact DLL verification.
4. cryptography: F-04 partially resolved. Wheel SBOMs, OpenSSL 4.1.1 license
   and NOTICE check, and 40 Rust component notices are under
   cryptography/third-party/. Open: built-artifact verification of _rust.pyd
   and legal review.
5. Exact runtime provenance of OpenSSL, SQLite, and incorporated CPython/Qt
   libraries against the eventual built executable; build-artifact inspection
   is still required.
6. Release notice package and build-time verification: packaging/notice_package.py
   assembles THIRD-PARTY-NOTICES/ (README.md, THIRD-PARTY-LICENSES.md,
   licenses/, manifest.json) during the release build and verifies required
   files, manifest hashes, component pins, exclusions, and mandatory notices.
   No executable has been built or inspected, so release assembly and
   artifact inspection have not been run end-to-end (F-06 partially resolved).

Evidence conventions
--------------------
- Installed package evidence comes from the locked Python 3.15.2 x64 virtual
  environment used for the Beta 0.4.2 build assessment.
- Upstream files are from the official tags/releases named above on 2026-12-26.
- SHA-256 values are recorded for fetched upstream texts to make the copies
  traceable. Installed package copies are verified by their source paths and
  package metadata.
- F-02 to F-06 additions on 2026-12-28: Qt 6.12.0 source tags (qtbase,
  qtimageformats) for exact-version Qt attributions; Qt 6.12 online attribution
  pages for Qt PDF and opengl32sw (llvmpipe, LLVM); OpenSSL openssl-4.1.1 tag
  for LICENSE.txt (NOTICE returned HTTP 404); published crate archives through
  the docs.rs source viewer for exact SBOM versions; project repository texts
  where a crate archive omitted a license file; Skia DEPS-pinned files for the
  Skia third-party notices. SBOM copies and their SHA-256 hashes are recorded in
  mtdxpdf/third-party/components.json and cryptography/third-party/components.json.
