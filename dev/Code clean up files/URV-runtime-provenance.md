# URV runtime provenance and redistribution review

## Scope and conclusion

Primary artifact: `C:\Users\mmatt\Desktop\URV\dev\URV builds\URV-Alpha-0.1.0-2026Nov28.exe`

- SHA-256: `56b2c3ccafddeb70aa878b9c96ad8716170c3504bd38841c6e10fe76f66ad849`.

**Distribution is not cleared.** The executable contains PyMuPDF/MuPDF under an AGPL/commercial dual license, Qt under open-source/commercial options, and embedded third-party native code whose complete license inventory is not established. The archive's license entries are not a complete recipient-facing compliance package. Commercial rights, corresponding source availability, Qt relinkability, and third-party notices must be checked before release. This is technical evidence, not legal advice.

The separate `license-collection-evaluation-20261128\dist\URV.exe` is an unsigned evaluation candidate, SHA-256 `f494b2b10c942b10866cc607655746bdc85e963b7c6d53077410aa4cca4144f4`. The two archives have exactly the same 75 `.dll`/`.pyd` names and byte-identical contents for all 75. Their `PYZ.pyz` files are also byte-identical; `base_library.zip` differs, as do the collected license paths and files. Do not treat the evaluation license collection as present in the named Alpha executable. An older November 15 executable and an archived onedir build are different artifacts; this report does not certify their contents.

## Evidence and method

- Parsed both one-file PyInstaller archives without running either executable. Enumerated every `.dll` and `.pyd`, inspected PE version resources and imports, and compared native file bytes using SHA-256.
- Every root-level native binary in the Alpha matches the current `C:\Users\mmatt\AppData\Local\Python\pythoncore-3.15-64` installation byte for byte. The evaluation build's `build\pyinstaller\urv\Analysis-00.toc` records that same base interpreter location for Python, OpenSSL, SQLite, and libffi. The installation's `__install__.json` identifies the PythonCore Windows x64 distribution URL `https://www.python.org/ftp/python/3.15.2/python-3.15.2-amd64.zip` and recorded ZIP SHA-256 `d6da9c33a32cf111e1d52b91392c83ea6a808545b646e0557f66cb6d9ee76785`. The original downloaded ZIP itself was not independently hashed.
- The evaluation build records an isolated, hash-locked build in `verification-report.txt`; its `build\release\components.json`, `bundled-resources.json`, and PyInstaller TOC identify packages and paths. Its lock files are under `dev\requirements-win.lock` and `dev\requirements-build-win.lock`. The direct comparison with installed package files matched 32/32 PySide6 Essentials, 4/4 PySide6 PDF, 2/2 shiboken, 3/3 PyMuPDF, and 1/1 mtdxpdf native files that are listed in package metadata. Additional Microsoft DLL copies and `opengl32sw.dll` are assessed separately below.
- Installed runtime checks returned CPython 3.15.2, OpenSSL 3.5.9, SQLite 3.53.4, Expat 2.9.0, libmpdec 4.0.0, zlib-ng reporting `1.3.1.zlib-ng`, and PyMuPDF/MuPDF 1.28.2. These are associated with the byte-matching installed binaries; versions of every statically linked dependency were not independently determined.
- Names, not arbitrary file contents, were searched for licenses in the CArchive and nested `base_library.zip`. Absence by name is not proof that no text occurs anywhere in embedded resources. System DLLs imported from Windows are external dependencies, not counted as bundled files.

## Exhaustive bundled native-file inventory

Paths are archive member names. Multiple names in one row each belong to the same component group; all 75 are listed. `Unknown` means the file itself exposed no reliable version resource or its actual license/source could not be independently established. Package version is not a substitute for a component's own version.

| File(s) | Component | Version | Source project / distribution | License | Redistribution concerns |
|---|---|---|---|---|---|
| `python315.dll`, `python3.dll` | CPython runtime and stable ABI | 3.15.2 | Python Software Foundation, PythonCore Windows x64 distribution | PSF License v2 plus applicable incorporated-code licenses | Retain Python license/copyright; include applicable third-party notices; record any modifications. |
| `_bz2.pyd`, `_ctypes.pyd`, `_decimal.pyd`, `_elementtree.pyd`, `_hashlib.pyd`, `_lzma.pyd`, `_multiprocessing.pyd`, `_queue.pyd`, `_socket.pyd`, `_sqlite3.pyd`, `_ssl.pyd`, `_uuid.pyd`, `_wmi.pyd`, `_zstd.pyd`, `pyexpat.pyd`, `select.pyd`, `unicodedata.pyd` | CPython native extensions | CPython 3.15.2 | Same PythonCore distribution | PSF License v2; embedded library terms also apply | Include matching notices for built-in libraries; see below. |
| `libcrypto-3.dll`, `libssl-3.dll` | OpenSSL | 3.5.9 | OpenSSL Project, distributed through matching PythonCore runtime | Apache-2.0 for OpenSSL 3.x | Give recipients Apache-2.0; identify applicable third-party and NOTICE content; mark modifications if any. |
| `sqlite3.dll` | SQLite | 3.53.4 | SQLite, distributed through matching PythonCore runtime | SQLite deliverable code is public domain | Normally no license purchase or attribution required for SQLite itself; check local legal policy and any changes. |
| `libffi-8.dll` | libffi | Unknown | libffi via PythonCore | MIT-style permission license in Python installation's `LICENSE.txt` | Include copyright and permission notice; establish exact library version/source. |
| `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` | Microsoft C/C++ runtime | 14.51.36247.0 | Microsoft, via PythonCore | Microsoft distributable-code terms | Verify actual redistribution rights and terms for this distribution. |
| `PySide6\MSVCP140.dll`, `PySide6\MSVCP140_1.dll`, `PySide6\MSVCP140_2.dll`, `PySide6\VCRUNTIME140.dll`, `PySide6\VCRUNTIME140_1.dll` | Microsoft C/C++ runtime | 14.44.35211.0 | Microsoft, included alongside PySide6 | Microsoft distributable-code terms | Verify redistribution rights and exact applicable terms; separate copies are not necessarily byte-identical. |
| `shiboken6\MSVCP140.dll`, `shiboken6\VCRUNTIME140.dll`, `shiboken6\VCRUNTIME140_1.dll` | Microsoft C/C++ runtime | 14.44.35211.0 | Microsoft, included alongside shiboken6 | Microsoft distributable-code terms | Verify redistribution rights and applicable terms. |
| `PySide6\Qt6Core.dll`, `PySide6\Qt6Gui.dll`, `PySide6\Qt6Network.dll`, `PySide6\Qt6Svg.dll`, `PySide6\Qt6Widgets.dll` | Qt libraries | PE 6.12.0.0 | The Qt Company / Qt Project, PySide6 Essentials | Qt component-specific open-source terms or commercial terms | Confirm exact module licenses, LGPL conditions and bundled third-party notices. |
| `PySide6\Qt6Pdf.dll`, `PySide6\Qt6PdfWidgets.dll` | Qt PDF libraries | PE 6.140.0.0; package 6.12.0.140 | Qt PDF / PySide6 PDF | Verify exact Qt PDF and incorporated-code licenses | PE version and distribution version differ; do not infer one from the other. Check PDFium and other incorporated notices and license options. |
| `PySide6\QtCore.pyd`, `PySide6\QtGui.pyd`, `PySide6\QtNetwork.pyd`, `PySide6\QtWidgets.pyd`, `PySide6\pyside6.abi3.dll` | Qt Python bindings | PySide6 Essentials package 6.12.0; file version unknown | Qt for Python | Package metadata: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial terms available separately | Preserve notices and satisfy chosen license, including applicable source/relinkability requirements; verify any commercial entitlement. |
| `PySide6\QtPdf.pyd`, `PySide6\QtPdfWidgets.pyd` | Qt PDF Python bindings | PySide6 PDF package 6.12.0.140; file version unknown | Qt for Python PDF | Same choices in package metadata; component-specific terms need verification | Same Qt obligations; determine exact PDF components and notices. |
| `shiboken6\Shiboken.pyd`, `shiboken6\shiboken6.abi3.dll` | Python binding runtime | Package 6.12.0; file version unknown | Qt for Python / shiboken | Package metadata: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial terms available separately | Same Qt obligations and entitlement verification. |
| `PySide6\plugins\generic\qtuiotouchplugin.dll`, `PySide6\plugins\iconengines\qsvgicon.dll` | Qt plugins | PE 6.12.0.0 | Qt / PySide6 Essentials | Verify each Qt plugin's terms and third-party notices | Include required terms and support applicable replacement/relinking. |
| `PySide6\plugins\imageformats\qgif.dll`, `PySide6\plugins\imageformats\qicns.dll`, `PySide6\plugins\imageformats\qico.dll`, `PySide6\plugins\imageformats\qjpeg.dll`, `PySide6\plugins\imageformats\qsvg.dll`, `PySide6\plugins\imageformats\qtga.dll`, `PySide6\plugins\imageformats\qtiff.dll`, `PySide6\plugins\imageformats\qwbmp.dll`, `PySide6\plugins\imageformats\qwebp.dll` | Qt image plugins | PE 6.12.0.0 | Qt / PySide6 Essentials | Qt plugin-specific and embedded codec terms require verification | Inventory JPEG, TIFF, WebP and other incorporated codecs rather than assuming a single Qt license. |
| `PySide6\plugins\imageformats\qpdf.dll` | Qt PDF image plugin | PE 6.140.0.0; PDF package 6.12.0.140 | Qt PDF / PySide6 PDF | Verify exact terms and incorporated dependencies | Same Qt PDF concerns. |
| `PySide6\plugins\networkinformation\qnetworklistmanager.dll`, `PySide6\plugins\platforms\qdirect2d.dll`, `PySide6\plugins\platforms\qminimal.dll`, `PySide6\plugins\platforms\qoffscreen.dll`, `PySide6\plugins\platforms\qwindows.dll`, `PySide6\plugins\styles\qmodernwindowsstyle.dll`, `PySide6\plugins\tls\qcertonlybackend.dll`, `PySide6\plugins\tls\qopensslbackend.dll`, `PySide6\plugins\tls\qschannelbackend.dll` | Qt platform, network, style and TLS plugins | PE 6.12.0.0 | Qt / PySide6 Essentials | Verify plugin-specific Qt and embedded-code terms | Applicable Qt compliance; OpenSSL backend may load OpenSSL separately. |
| `PySide6\opengl32sw.dll` | Software OpenGL renderer | Unknown | Distributed alongside PySide6; embedded strings include `llvmpipe`, suggesting Mesa | Exact build and licenses unverified | Obtain exact source/build and Mesa/LLVM and other applicable notices; strings alone do not prove complete contents. |
| `pymupdf\_extra.pyd`, `pymupdf\_mupdf.pyd`, `pymupdf\mupdfcpp64.dll` | PyMuPDF / MuPDF | 1.28.2 in byte-matching installed runtime | Artifex / PyMuPDF | AGPL-3.0 or Artifex commercial license; embedded dependencies require separate review | Decide and document license route; AGPL obligations may extend to the combined application and corresponding source. A commercial entitlement is not evidenced. |
| `dxpdf\_native.pyd` | mtdxpdf DOCX-to-PDF native engine | mtdxpdf package 0.4.0; native dependency versions unknown | mtdxpdf / dxpdf, Rust and Skia; package metadata identifies project | Package MIT; incorporated dependencies have separate terms | Preserve MIT copyright/license; obtain Rust/Skia dependency SBOM, source versions, and all applicable notices. Unicode copyright text was observed inside the binary. |

## Other incorporated and Python-level runtime components

The package versions below come from the evaluation component list and the matching `PYZ.pyz`, not from a fresh release build. PyInstaller bytecode identity does not by itself independently prove every upstream wheel's original provenance.

| File / module | Component | Version | Source project | License | Redistribution concerns |
|---|---|---|---|---|---|
| `URV.exe` bootloader | PyInstaller | Evaluation build records 6.22.3 | PyInstaller | GPL-2.0-or-later with bootloader exception, according to installed metadata | Preserve applicable PyInstaller notices and verify exception and modifications; exception does not override other components' licenses. |
| `pyi_rth_inspect`, `pyi_rth_pkgutil`, `pyi_rth_pyside6`, `pyi_rth_multiprocessing`, `PYZ.pyz` modules `_pyi_rth_utils`, `_pyi_rth_utils.qt` | PyInstaller runtime hooks and utility modules | Evaluation build records 6.22.3 | PyInstaller | Apache-2.0 per installed 6.22.3 license | Provide the Apache license and applicable notices; mark modified files. |
| `PYZ.pyz`: `openpyxl` | Spreadsheet library | 3.1.5 | openpyxl | MIT | Include copyright and permission notice. |
| `PYZ.pyz`: `et_xmlfile` | XML writer | 2.0.0 | et_xmlfile | MIT, with Python-derived material notices | Include both declared license files and authors where applicable. |
| `PYZ.pyz`: `defusedxml` | Safer XML parsing | 0.7.1 | defusedxml | PSF license | Retain applicable license and copyright notices. |
| `PYZ.pyz`: `olefile` | OLE parser | 0.47 | olefile | BSD-2-Clause-style | Reproduce copyright, conditions and disclaimer in documentation or other materials. |
| `PYZ.pyz`: `dxpdf`, `pymupdf`, `PySide6`, `shiboken6` | Bindings and Python-level modules | As in native table | Projects above | As above | Same obligations; native files are only part of each package. |
| `_bz2.pyd` | bzip2 | Exact linked version not established; Python license document labels its text 1.0.8 | bzip2 | bzip2 permissive license | Retain applicable terms; do not represent the license document's version as proof of the compiled version. |
| `_decimal.pyd` | libmpdec | 4.0.0 in matching runtime | mpdecimal | BSD-style; verify matching exact source text | Retain applicable notice; confirm full build provenance. |
| `pyexpat.pyd` | Expat | 2.9.0 in matching runtime | Expat | MIT-style; verify exact source notice | Include copyright and permission text. |
| `_zstd.pyd` | Zstandard | Unknown | Zstandard / Meta | BSD-3-Clause text present in Python installation | Reproduce copyright, conditions and disclaimer; verify exact version. |
| `_lzma.pyd` | liblzma / XZ | Unknown | XZ Utils | Component/version-specific; unverified | Obtain exact build and applicable licensing, including any non-public-domain portions. |
| `python315.dll` / Python zlib support | zlib-ng | Runtime reports `1.3.1.zlib-ng` | zlib-ng | Verify exact included source and notice | Determine exact build, bundled code and applicable notice. |
| `dxpdf\_native.pyd`, `pymupdf\mupdfcpp64.dll`, Qt PDF and image DLLs | Other statically linked libraries, fonts and codecs | Incomplete | Multiple upstream projects | Multiple; not established | Produce an upstream build-level SBOM and gather each applicable notice; filenames and PE imports cannot enumerate static code. |

## OpenSSL and SQLite

`_ssl.pyd` imports `libcrypto-3.dll` and `libssl-3.dll`; `_sqlite3.pyd` imports `sqlite3.dll`. Their bytes match the PythonCore installation, and the evaluation TOC records the installation as the source. PE metadata says OpenSSL **3.5.9** and SQLite **3.53.4**; matching installed runtime APIs confirm both.

OpenSSL 3.x uses [Apache-2.0](https://raw.githubusercontent.com/openssl/openssl/openssl-3.5/LICENSE.txt). Give recipients the license; mark modified files, preserve applicable notices, and carry forward relevant NOTICE content if the particular source distribution includes it and the license requires it. Confirm the exact 3.5.9 source package's notices and third-party material. The named Alpha archive has no separately named OpenSSL license entry; that filename check does not establish whether an equivalent notice is in another resource.

[SQLite states](https://www.sqlite.org/copyright.html) that its deliverable code is public domain and may be redistributed commercially or non-commercially. Its optional warranty of title is not a mandatory commercial license.

## License collection and release actions

The Alpha archive contains a short PyMuPDF dual-license statement, not the full AGPL text. Its three Qt entries named `LicenseRef-Qt-Commercial.txt` describe commercial terms but do **not** establish that URV has a commercial license, nor do they supply the LGPL/GPL license texts. It includes the mtdxpdf MIT license, defusedxml license, and olefile license. No separately named `openpyxl` or `et_xmlfile` license, Python runtime license, OpenSSL license, libffi license, or Zstandard notice was found in the Alpha archive or by name in `base_library.zip`.

The evaluation archive additionally contains the openpyxl and et_xmlfile license files and more olefile files; its verification report documents byte comparisons and RECORD checks for those files. That is useful evidence but does not establish complete distribution compliance or accessible recipient-facing notices.

Before any distribution:

1. Decide and document the PyMuPDF/MuPDF AGPL or commercial licensing route; obtain legal review of combined-work and source-distribution obligations. The presence of a commercial option is not a license grant.
2. Verify each Qt module/plugin's exact open-source or commercial terms; supply required LGPL/GPL texts, notices, corresponding source access and a practical replacement/relinking mechanism as applicable. A PyInstaller one-file archive does not by itself prove those obligations are met.
3. Package an accessible third-party notices and licenses bundle for the **exact executable**, including Python, OpenSSL, libffi, Zstandard, applicable codecs, mtdxpdf and other verified components; include the full applicable license texts and copyright notices. Validate whether a separate or displayed notice is required for each license.
4. Obtain exact source archives, build manifests, patches and dependency SBOMs for PythonCore, Qt/PDFium/codecs, Mesa/LLVM, MuPDF, and mtdxpdf/Skia/Rust dependencies. Record hashes, versions and license evidence, including embedded fonts and code. Resolve unknowns instead of assuming package-level licenses cover everything.
5. Verify Microsoft's redistributable terms and entitlement for each shipped runtime. Rebuild and compare the final archive and notice package against its own hash; independently review source access, commercial agreements, signatures and release acceptance.

References: [Python licensing and incorporated software](https://docs.python.org/3/license.html), [Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations), [PyMuPDF licensing](https://pymupdf.io/licensing), [Microsoft redistribution guidance](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files), [Apache-2.0 redistribution terms](https://www.apache.org/licenses/LICENSE-2.0), and the [SQLite public-domain statement](https://www.sqlite.org/copyright.html).
