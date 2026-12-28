URV Beta 0.4.1 - Third-Party License and Notice Inventory
========================================================

Status: prepared for source-side packaging validation; Beta 0.4.1 has NOT been
built, signed, released, or distributed. This inventory does not by itself
establish license compliance. The unresolved items at the end of this file are
release blockers/questions that require review before distribution.

This folder is the recipient-accessible license inventory for the proposed
Windows Beta 0.4.1 distribution. The Windows packaging configuration selects the
files in this folder, excluding internal files such as this project's working
tracker workbook and placeholder .gitkeep files. Internal working records are
not part of the recipient inventory.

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
   Status: GNU texts and installed commercial-reference notices are available.
   UNRESOLVED RELEASE BLOCKER: full Qt module/plugin/third-party notices,
   relinking and source-availability obligations, and commercial/licensing
   entitlement are not established by these files. Qt includes additional
   components/plugins and possibly bundled runtime libraries whose notices
   must be reviewed against the exact built binary.

3. pypdfium2 / PDFium
   Version: pypdfium2 5.16.0
   Files:
   - pypdfium2/LICENSES/BSD-3-Clause.txt (pypdfium2)
   - pypdfium2/LICENSES/Apache-2.0.txt
   - pypdfium2/LICENSES/CC-BY-4.0.txt
   - pypdfium2/BUILD_LICENSES/** (40 files copied from installed wheel,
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
   cryptography/LICENSE.BSD
   License metadata: Apache-2.0 OR BSD-3-Clause. Evidence: installed
   cryptography-51.0.1.dist-info/licenses. Native component:
   cryptography/hazmat/bindings/_rust.pyd is present.
   Status: project license files available. UNRESOLVED QUESTION: the wheel does
   not provide a separate notice file enumerating statically linked Rust,
   OpenSSL, or other native dependencies embedded in _rust.pyd. Verify bundled
   native-component notices/source obligations before release.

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
    Files: mtdxpdf/LICENSE, mtdxpdf/fonts/README.md
    License metadata: MIT. Native component: dxpdf/_native.pyd.
    Evidence: installed mtdxpdf-0.4.0.dist-info/licenses/LICENSE and installed
    dxpdf/fonts/licenses/README.md (states that no font files are bundled).
    Status: project license and font-manifest notice available.
    UNRESOLVED RELEASE BLOCKER: the native Rust/Skia extension and any other
    statically incorporated third-party libraries require an SBOM and
    attribution/notice review; the existing provenance review marks this
    unresolved.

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
    No local license/redistribution file is available in this folder.
    UNRESOLVED RELEASE BLOCKER/QUESTION: confirm Microsoft Visual C++
    redistributable terms and entitlement for the exact runtime DLLs bundled by
    the Python/Qt/PySide6 toolchain before distributing an executable.

Additional bundled/compiled runtime components
----------------------------------------------
The CPython LICENSE.txt includes notices for incorporated libraries such as
libffi, bzip2, zlib/zlib-ng, liblzma, mpdecimal, Expat, and other components in
the installed Python build. The Qt/PySide6 binaries may also include Qt
plugins and bundled libraries (for example graphics/OpenGL software fallback or
network/SSL support) whose notices are not fully enumerated by the wheel
license files. These are covered by the unresolved Qt/native-component review
above and by the runtime provenance review. Do not treat this folder as a
complete legal clearance.

Unresolved release blockers/questions before Beta 0.4.1 distribution
-----------------------------------------------------------------
1. Qt/PySide6: full module/plugin/third-party notice dossier, LGPL relinking
   and source-availability obligations, and commercial/licensing entitlement.
2. mtdxpdf: native Rust/Skia SBOM and all statically linked third-party
   notices/source obligations.
3. Microsoft Visual C++ runtime redistributable terms and entitlement for the
   bundled DLLs.
4. cryptography: statically linked native dependency notices/source
   obligations for _rust.pyd.
5. Exact runtime provenance of OpenSSL, SQLite, and incorporated CPython/Qt
   libraries against the eventual built executable; build-artifact inspection
   is still required.
6. Build-time packaging verification: no executable has been built or
   inspected; source-side checks only confirm the proposed configuration.

Evidence conventions
--------------------
- Installed package evidence comes from the locked Python 3.15.2 x64 virtual
  environment used for the Beta 0.4.1 build assessment.
- Upstream files are from the official tags/releases named above on 2026-12-26.
- SHA-256 values are recorded for fetched upstream texts to make the copies
  traceable. Installed package copies are verified by their source paths and
  package metadata.
