"""Assemble and verify the recipient-facing THIRD-PARTY-NOTICES package.

Standard library only so it can run in the release build's host Python before
or after the isolated build environment is created. The package is
deterministic: it contains no timestamps, and files are written in sorted
order with SHA-256 hashes recorded in manifest.json.
"""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys


ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "urv-third-party-notices/1"
APP_NAME = "Universal Regulatory Viewer"
URV_LICENSE_FILE = "LICENSE"
REQUIRED_FILES = ("README.md", "THIRD-PARTY-LICENSES.md", URV_LICENSE_FILE, "manifest.json")
MANIFEST_NAME = "manifest.json"
LICENSES_DIR = "licenses"
INTERNAL_NAMES = {"_tracker.xlsx", ".gitkeep"}
DEV_PACKAGES = {"pyflakes"}
LICENSE_SELECTION_RULE = (
    "For OR expressions, select one option in this preference order: MIT, Apache-2.0, "
    "BSD-3-Clause, BSD-2-Clause, ISC, Zlib, Unlicense, 0BSD, BSL-1.0, Unicode-3.0, then other. "
    "For AND expressions, include every required part. A WITH exception stays with its base license."
)

EXCLUDED_COMPONENTS = (
    {"name": "PyMuPDF", "reason": "Removed from the current PDF stack; excluded by urv.spec and the release verifier."},
    {"name": "MuPDF", "reason": "Removed with PyMuPDF; no MuPDF library or license folder is distributed."},
    {"name": "ReadStat", "reason": "Excluded by urv.spec and the release verifier; XPORT viewing is pure Python."},
    {"name": "PyQt5", "reason": "Not used; URV is a PySide6-only build and PyQt is excluded by urv.spec."},
    {"name": "PyQt6", "reason": "Not used; URV is a PySide6-only build and PyQt is excluded by urv.spec."},
    {"name": "PySide2", "reason": "Not used; Qt 6 / PySide6 only."},
    {"name": "NumPy", "reason": "Not used; excluded by urv.spec."},
    {"name": "Narwhals", "reason": "Not used; excluded by urv.spec."},
)

UNRESOLVED = (
    {
        "id": "F-01",
        "finding": "Qt/PySide6/shiboken6 LGPLv3 compliance",
        "status": "partially resolved",
        "summary": "Technical Qt compliance package complete: About and Third-Party Software dialogs state that Qt/PySide6/shiboken6 are used under LGPL-3.0 and give the Qt copyright and notice location; the LGPL-3.0/GPL-3.0 texts, 59 Qt third-party attributions, written source offer (licenses/Qt/SOURCE-OFFER.md), build/relinking instructions (licenses/Qt/BUILD-AND-RELINK.md), and notices are included. Next-candidate build/artifact verification was completed by candidate-003 on 2026-12-30 (332 embedded/recipient source files and URV LICENSE verified). Remaining: counsel review of the Qt licence option and combined-work/relinking wording (D-3) and counsel review of the MPL-2.0 source statement (D-4). See licenses/Qt/third-party/LGPL-OBLIGATIONS.md.",
    },
    {
        "id": "F-07",
        "finding": "URV licensing model and Qt route",
        "status": "partially resolved",
        "summary": "The owner selected open source on 2026-12-29: URV is licensed under GPL-3.0-or-later (repository root LICENSE). The source notice package now includes URV's own LICENSE (F-06); candidate-001's frozen snapshot omitted it. Technical license inventory and publication-readiness review completed 2026-12-29: all locked runtime components have permissive, LGPL/GPLv3-option, or bootloader-exception license terms (Microsoft VC++ runtime remains under Microsoft terms, D-5), and candidate-001 contains no GPL-only Qt modules (QML, Quick, WebEngine, VirtualKeyboard, QtTest, QtSQL, QtDBus and other non-Essentials modules are absent). Public source publication is complete: the GitHub repository is public and main is at 1130ed6 with the source, LICENSE, README licence text, DECISIONS, build instructions, and F-02 to F-07 compliance records. Remaining: counsel review of GPL/LGPL compatibility and combined-work structure (D-3). Candidate-003 completed F-01 next-candidate build/artifact verification on 2026-12-30; F-01 is partially resolved only for D-3/D-4 counsel review. On 2026-12-31 the owner added a commercial dual-licence option: the public source stays under GPL-3.0-or-later and existing GPL copies are unchanged; the copyright holder may also offer a separate paid commercial licence (see COMMERCIAL-LICENSING.md and CONTRIBUTING.md). Remaining counsel review now also covers the commercial/proprietary route (F-07).",
    },
    {
        "id": "F-02",
        "finding": "Qt third-party attribution",
        "status": "partially resolved",
        "summary": "59 Qt third-party attribution files and two official Qt 6.12.0 CycloneDX SBOMs (qtbase, qtimageformats) are included. Qt Core, GUI, Network, and Image Formats entries come from the exact Qt 6.12.0 source tags (including WebGradients and XSVG); 11 Qt PDF 6.140.0 entries come from qtwebengine v6.140.0 / qtwebengine-chromium commit e2b413ea... (Chromium 140.0.7339.264; PDFium, Abseil, AGG, Chromium, fast_float, FreeType, ICU, libjpeg-turbo with IJG README.ijg, libpng 1.6.59, Little CMS, zlib); opengl32sw.dll is recorded as Mesa 11.2.2 with LLVM 3.6.2. Candidate-001 inspection matched 145 Qt entries; Qt6Pdf.dll/Qt6PdfWidgets.dll 6.140.0.0 match Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140), not a discrepancy. All technical notice, version, and provenance items are complete; counsel review of the MPL-2.0 source statement (D-4) remains open.",
    },
    {
        "id": "F-03",
        "finding": "mtdxpdf Rust/Skia notices",
        "status": "partially resolved",
        "summary": "SBOM, notices for all 130 declared Rust components (including the Google WOFF2 license bundled in woofwoof 1.0.2), and Skia third-party notices are included. The Windows Skia composition was verified from rust-skia source, the published 0.93.1 prebuilt archive key 319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout (SHA-256 a67adec6...), and the installed binary: the archive icudtl.dat (SHA-256 9ae98c06...) is embedded byte-for-byte in dxpdf/_native.pyd at offset 0x1bee448; the prebuilt archive contains only Skia modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1; FreeType is stripped on Windows MSVC and absent from the archive/binary. Candidate-001 inspection matched dxpdf/_native.pyd SHA-256 aa66e2dc... and embedded SBOM hash 8cba4249... to locked inputs; its frozen snapshot predates the WOFF2 license and completed F-02 Qt set. Technical notice/composition work is complete; legal review remains open (F-03 partially resolved only for legal review).",
    },
    {
        "id": "F-04",
        "finding": "cryptography native notices",
        "status": "partially resolved",
        "summary": "Wheel SBOMs, OpenSSL 4.1.1 license/AUTHORS/ACKNOWLEDGEMENTS, notices for all 40 declared Rust components (43 files, including the full Apache-2.0 text for openssl 0.10.82 and pyo3-ffi 0.30.1 ACKNOWLEDGEMENTS) are included. The OpenSSL 4.1.1 source archive was verified (SHA-256 cb6a1080...; 6,387 entries; no NOTICE file; AUTHORS.md and ACKNOWLEDGEMENTS.md included; external/perl/Text-Template is build-time only). All 33 published crate archives were checked for NOTICE/acknowledgement files; only pyo3-ffi has ACKNOWLEDGEMENTS (included); vcpkg and target-lexicon copies were corrected. The cryptography 51.0.1 source tag was checked for the seven workspace crates. Installed _rust.pyd SHA-256 2ae1a27c... contains OpenSSL 4.1.1 1 Dec 2026 and cargo paths for 9 published crates plus all 7 workspace crates; candidate-001 matched _rust.pyd and embedded SBOM/licence hashes (07209067..., 7d5450cb...). Its frozen snapshot predates the four new F-04 files. Technical notice/composition work is complete; legal review remains open (F-04 partially resolved only for legal review).",
    },
    {
        "id": "F-05",
        "finding": "Microsoft Visual C++ runtime",
        "status": "partially resolved",
        "summary": "DLL inventory, Microsoft terms review, official Microsoft 14.44.35211.0 payload comparison, import scan, and build-machine runtime confirmation are documented in licenses/Microsoft/MSVC-RUNTIME.md. All 8 bundled wheel DLLs, including the two bundled Qt-signed files PySide6/MSVCP140_1.dll and MSVCP140_2.dll, have PE payloads byte-identical to the official Microsoft 14.44.35211.0 files (only the signature block differs); the 2 root VCRUNTIME140 files are 14.51.36247.0 from official PythonCore with Valid Microsoft signatures. Candidate-001 bundles 10 of 22 inventoried DLLs (5 PySide6, 3 shiboken6, 2 root; all present hashes, versions, and signatures match; 8 Microsoft-signed, 2 Qt-signed); 12 are omitted. A scan of all 76 bundled PE entries found no import (normal or delay-load) of the 12 omitted DLLs, and packaged --release-smoke passed 15/15 on the build machine. Technical work is complete; owner confirmation of licensed Visual Studio entitlement and legal review of the two bundled Qt-signed copies against unmodified-file terms remain open (F-05/D-5).",
    },
    {
        "id": "F-06",
        "finding": "Recipient notice package",
        "status": "partially resolved",
        "summary": "Technical implementation complete. Assembly and verification include URV's own GPL-3.0-or-later LICENSE (an unchanged copy of repository root LICENSE, labelled in README.md, THIRD-PARTY-LICENSES.md, and manifest.json). Source verification: 259 components, 335 files, and 332 licence files. Candidate-001 verified with 255 components, 321 files, and 319 licence files, but its frozen snapshot predates F-08, lacks the root URV LICENSE, lists F-01 to F-07, and uses pre-build wording. Candidate-002 regenerated and verified the notice package on 2026-12-30 with 259 components, 335 files, and 332 licence files, including URV LICENSE and the F-01 Qt documents; candidate-003 verified the same package with all 332 embedded files matching the recipient mirror and source byte for byte on 2026-12-30. The F-06 candidate refresh and verification are complete; final signed-artifact verification remains under F-08. Candidate-001's frozen snapshot is unchanged.",
    },
    {
        "id": "F-08",
        "finding": "Built-artifact verification",
        "status": "partially resolved",
        "summary": "Unsigned Beta 0.4.2 candidate built and statically inspected on 2026-12-29 (C:/URV-builds/candidate-001/dist/URV.exe; SHA-256 2a41efda...; NotSigned; headless packaged --release-smoke passed 15/15 on the build machine). Passed: PE metadata, archive/module/resource presence, prohibited-content checks, embedded/recipient licence matching, native hash matching, and CPython/SQLite/OpenSSL runtime matching. The Qt PDF 6.140.0 version/notice evidence was resolved on 2026-12-29 (F-02); F-03 technical notice and Windows Skia composition work was completed on 2026-12-29 (including the bundled WOFF2 license); F-04 technical cryptography/OpenSSL notice and source/binary composition work was completed on 2026-12-29 (including full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, crate archive checks); F-05 technical Microsoft runtime payload-comparison and import work was completed on 2026-12-29 (all 8 bundled wheel DLLs match official 14.44.35211.0 payloads after signature removal; 12 omitted DLLs are not imported; packaged smoke 15/15); F-06 technical notice-package work was completed on 2026-12-29 (URV LICENSE added at THIRD-PARTY-NOTICES/LICENSE; source package 259 components, 335 files, 332 licence files). Candidate-002 clean rebuild on 2026-12-30 (C:/URV-builds/candidate-002/dist/URV.exe; 75,870,983 bytes; SHA-256 2159b2d9...; NotSigned) contains no libcrypto-3-x64.dll/libssl-3-x64.dll and verifies its refreshed notice package (259 components, 335 files, 332 licence files; includes URV LICENSE and the F-01 Qt documents). Candidate-003 (2026-12-30; C:/URV-builds/candidate-003/dist/URV.exe; 75,872,894 bytes; SHA-256 7a3c37a4...; NotSigned) was built from commit 126a65f and passed an independent 20-check inspection: 603 archive entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present; 332 embedded ThirdPartyLicenses/ files match the recipient mirror and source byte for byte; 57 wheel licence files match; native, Qt, and MSVC hashes match; no binary came from outside locked inputs; no unsourced OpenSSL x64 DLLs; URV LICENSE and the F-01 Qt SOURCE-OFFER.md/BUILD-AND-RELINK.md documents are present in the notice package; no pre-build wording. Open: (1) clean rebuild completed 2026-12-30 by candidate-002 and candidate-003 (build-input PATH cleanup and DLL rejection); (2) MSVC record and omitted-DLL confirmation completed 2026-12-29 (F-05 technical work complete; D-5 entitlement and legal review remain); (3) URV licence and recipient notice package refresh and verification completed by candidate-002 and candidate-003 (F-06 candidate refresh complete; candidate-001's frozen snapshot unchanged); (4) sign/timestamp, verify Valid, recompute hash/status; (5) run packaged --release-smoke on a clean Windows machine and inspect all 15 checks (build-machine 15/15 pass recorded 2026-12-29); (6) complete manual clean-machine checklist; (7) run final security scans and retain final signed archive/inventory. Not cleared for public distribution.",
    },
)

MANDATORY_NOTICES = (
    "licenses/README.txt",
    "licenses/Python/LICENSE.txt",
    "licenses/OpenSSL/LICENSE.txt",
    "licenses/SQLite/NOTICE.txt",
    "licenses/PyInstaller/COPYING.txt",
    "licenses/PyInstaller/hooks-contrib-LICENSE.txt",
    "licenses/Qt/LGPL-3.0-only.txt",
    "licenses/Qt/GPL-2.0-only.txt",
    "licenses/Qt/GPL-3.0-only.txt",
    "licenses/Qt/PySide6_Essentials/LicenseRef-Qt-Commercial.txt",
    "licenses/Qt/PySide6_Pdf/LicenseRef-Qt-Commercial.txt",
    "licenses/Qt/shiboken6/LicenseRef-Qt-Commercial.txt",
    "licenses/Qt/third-party/README.md",
    "licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md",
    "licenses/Qt/third-party/LGPL-OBLIGATIONS.md",
    "licenses/Qt/third-party/SHIPPED-INVENTORY.md",
    "licenses/Qt/third-party/components.json",
    "licenses/Qt/third-party/sboms/qtbase-6.12.0.cdx.json",
    "licenses/Qt/third-party/sboms/qtimageformats-6.12.0.cdx.json",
    "licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt",
    "licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt",
    "licenses/Qt/third-party/attribution/qtgui-libpng.txt",
    "licenses/Qt/third-party/attribution/qtgui-webgradients.txt",
    "licenses/Qt/third-party/attribution/qtgui-xsvg.txt",
    "licenses/Qt/third-party/attribution/qtpdf-anti-grain-geometry.txt",
    "licenses/Qt/third-party/attribution/qtpdf-libjpeg-turbo.txt",
    "licenses/Qt/third-party/attribution/qtpdf-libpng.txt",
    "licenses/Qt/third-party/attribution/qtpdf-little-cms.txt",
    "licenses/Qt/third-party/attribution/qtpdf-pdfium.txt",
    "licenses/Qt/third-party/attribution/additional-llvmpipe.txt",
    "licenses/pypdfium2/LICENSES/BSD-3-Clause.txt",
    "licenses/pypdfium2/LICENSES/Apache-2.0.txt",
    "licenses/pypdfium2/LICENSES/CC-BY-4.0.txt",
    "licenses/pypdfium2/BUILD_LICENSES/pdfium.txt",
    "licenses/pypdf/LICENSE",
    "licenses/cffi/LICENSE",
    "licenses/pycparser/LICENSE",
    "licenses/openpyxl/LICENCE.rst",
    "licenses/et_xmlfile/LICENCE.rst",
    "licenses/et_xmlfile/AUTHORS.txt",
    "licenses/defusedxml/LICENSE",
    "licenses/olefile/olefile-0.47.dist-info/LICENSE.txt",
    "licenses/mtdxpdf/LICENSE",
    "licenses/mtdxpdf/fonts/README.md",
    "licenses/mtdxpdf/sboms/dxpdf.cyclonedx.json",
    "licenses/mtdxpdf/third-party/README.md",
    "licenses/mtdxpdf/third-party/components.json",
    "licenses/mtdxpdf/third-party/skia/NOTICE.md",
    "licenses/mtdxpdf/third-party/skia/LICENSE.txt",
    "licenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt",
    "licenses/cryptography/LICENSE",
    "licenses/cryptography/LICENSE.APACHE",
    "licenses/cryptography/LICENSE.BSD",
    "licenses/cryptography/sboms/sbom.json",
    "licenses/cryptography/sboms/cryptography-rust.cyclonedx.json",
    "licenses/cryptography/third-party/README.md",
    "licenses/cryptography/third-party/components.json",
    "licenses/cryptography/third-party/openssl/LICENSE.txt",
    "licenses/cryptography/third-party/openssl/AUTHORS.md",
    "licenses/cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md",
    "licenses/cryptography/third-party/licenses/openssl-0.10.82/LICENSE-APACHE",
    "licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS",
    "licenses/Microsoft/MSVC-RUNTIME.md",
)
MANDATORY_INDEX_TERMS = (
    "Qt", "Public Suffix List", "mtdxpdf", "Skia", "cryptography",
    "OpenSSL", "Microsoft Visual C++", "PyMuPDF",
)

PACKAGE_LICENSES = {
    "pyside6-essentials": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",
    "pyside6-pdf": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (plus Qt PDF third-party components)",
    "shiboken6": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",
    "pypdfium2": "BSD-3-Clause AND Apache-2.0 AND CC-BY-4.0 AND bundled component licenses",
    "pypdf": "BSD-3-Clause",
    "cryptography": "Apache-2.0 OR BSD-3-Clause",
    "cffi": "MIT-0",
    "pycparser": "BSD-3-Clause",
    "openpyxl": "MIT",
    "et-xmlfile": "MIT",
    "defusedxml": "PSF-2.0",
    "olefile": "BSD (package metadata)",
    "mtdxpdf": "MIT (plus bundled third-party notices)",
}

PACKAGE_NOTICES = {
    "pyside6-essentials": [
        "Qt/LGPL-3.0-only.txt", "Qt/GPL-2.0-only.txt", "Qt/GPL-3.0-only.txt",
        "Qt/PySide6_Essentials/LicenseRef-Qt-Commercial.txt",
        "Qt/third-party/README.md", "Qt/third-party/SHIPPED-INVENTORY.md",
        "Qt/third-party/LGPL-OBLIGATIONS.md",
    ],
    "pyside6-pdf": [
        "Qt/LGPL-3.0-only.txt", "Qt/GPL-2.0-only.txt", "Qt/GPL-3.0-only.txt",
        "Qt/PySide6_Pdf/LicenseRef-Qt-Commercial.txt",
        "Qt/third-party/README.md", "Qt/third-party/SHIPPED-INVENTORY.md",
        "Qt/third-party/LGPL-OBLIGATIONS.md",
    ],
    "shiboken6": [
        "Qt/LGPL-3.0-only.txt", "Qt/GPL-2.0-only.txt", "Qt/GPL-3.0-only.txt",
        "Qt/shiboken6/LicenseRef-Qt-Commercial.txt",
        "Qt/third-party/README.md", "Qt/third-party/LGPL-OBLIGATIONS.md",
    ],
    "pypdfium2": [
        "pypdfium2/LICENSES/BSD-3-Clause.txt", "pypdfium2/LICENSES/Apache-2.0.txt",
        "pypdfium2/LICENSES/CC-BY-4.0.txt", "pypdfium2/BUILD_LICENSES/pdfium.txt",
    ],
    "pypdf": ["pypdf/LICENSE"],
    "cryptography": [
        "cryptography/LICENSE", "cryptography/LICENSE.APACHE", "cryptography/LICENSE.BSD",
        "cryptography/third-party/README.md", "cryptography/third-party/components.json",
        "cryptography/third-party/openssl/LICENSE.txt", "cryptography/third-party/openssl/AUTHORS.md",
        "cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md", "cryptography/sboms/sbom.json",
        "cryptography/sboms/cryptography-rust.cyclonedx.json",
    ],
    "cffi": ["cffi/LICENSE"],
    "pycparser": ["pycparser/LICENSE"],
    "openpyxl": ["openpyxl/LICENCE.rst"],
    "et-xmlfile": ["et_xmlfile/LICENCE.rst", "et_xmlfile/LICENCE.python", "et_xmlfile/AUTHORS.txt"],
    "defusedxml": ["defusedxml/LICENSE"],
    "olefile": [
        "olefile/olefile-0.47.dist-info/LICENSE.txt", "olefile/olefile/LICENSE.txt",
        "olefile/olefile/doc/License.html", "olefile/olefile/doc/License.md",
    ],
    "mtdxpdf": [
        "mtdxpdf/LICENSE", "mtdxpdf/fonts/README.md",
        "mtdxpdf/third-party/README.md", "mtdxpdf/third-party/components.json",
        "mtdxpdf/third-party/skia/NOTICE.md", "mtdxpdf/third-party/skia/LICENSE.txt",
        "mtdxpdf/sboms/dxpdf.cyclonedx.json",
    ],
}

INFRASTRUCTURE_COMPONENTS = (
    {
        "id": "runtime:cpython", "scope": "runtime", "name": "CPython", "version": "3.15.2",
        "license": "PSF-2.0 plus incorporated-component notices in licenses/Python/LICENSE.txt",
        "notices": ["Python/LICENSE.txt"],
    },
    {
        "id": "runtime:openssl-cpython", "scope": "runtime", "name": "OpenSSL (CPython runtime copy)", "version": "3.5.9",
        "license": "Apache-2.0", "notices": ["OpenSSL/LICENSE.txt"],
        "note": "Separate from OpenSSL 4.1.1 statically linked in cryptography's _rust.pyd.",
    },
    {
        "id": "runtime:openssl-cryptography", "scope": "runtime", "name": "OpenSSL (cryptography native extension copy)", "version": "4.1.1",
        "license": "Apache-2.0",
        "notices": ["cryptography/third-party/openssl/LICENSE.txt", "cryptography/third-party/openssl/AUTHORS.md", "cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md", "cryptography/sboms/sbom.json"],
        "note": "No NOTICE file exists in the openssl-4.1.1 source archive; AUTHORS.md and ACKNOWLEDGEMENTS.md are included; external/perl/Text-Template is build-time only.",
    },
    {
        "id": "runtime:sqlite", "scope": "runtime", "name": "SQLite", "version": "3.53.4",
        "license": "Public domain", "notices": ["SQLite/NOTICE.txt"],
    },
    {
        "id": "runtime:pyinstaller", "scope": "runtime", "name": "PyInstaller (bootloader)", "version": "6.22.3",
        "license": "GPL-2.0-or-later with bootloader exception", "notices": ["PyInstaller/COPYING.txt"],
    },
    {
        "id": "runtime:pyinstaller-hooks-contrib", "scope": "runtime", "name": "PyInstaller Community Hooks", "version": "2026.9",
        "license": "GPL-2.0-or-later (standard hooks); Apache-2.0 (runtime hooks)",
        "notices": ["PyInstaller/hooks-contrib-LICENSE.txt"],
    },
    {
        "id": "runtime:qt-bindings", "scope": "runtime", "name": "Qt / PySide6 / shiboken6", "version": "6.12.0",
        "license": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (commercial alternative; entitlement not evidenced)",
        "status": "open: LGPLv3 obligations under F-01",
        "notices": [
            "Qt/LGPL-3.0-only.txt", "Qt/GPL-2.0-only.txt", "Qt/GPL-3.0-only.txt",
            "Qt/third-party/README.md", "Qt/third-party/LGPL-OBLIGATIONS.md",
        ],
    },
    {
        "id": "runtime:msvc", "scope": "runtime", "name": "Microsoft Visual C++ Runtime",
        "version": "14.44.35211.0 (bundled wheel DLLs; vcamp140/vcomp140 wheel copies 14.24.28127.4 are not bundled); 14.51.36247.0 (PythonCore)",
        "license": "Microsoft Software License Terms (redistribution limited to licensed Visual Studio users)",
        "status": "open: D-5 entitlement and legal review of Qt-signed copies (F-05 technical work complete)",
        "notices": ["Microsoft/MSVC-RUNTIME.md"],
    },
)

SKIA_COMPONENTS = (
    ("Skia", "m145-0.92.0 (upstream chrome/m145; rust-skia 0.93.1)", "BSD-3-Clause", ("skia/LICENSE.txt", "skia/NOTICE.md")),
    ("FreeType", "not linked on Windows MSVC (embed-freetype stripped); Skia DEPS revision b91f75bd", "FTL", ("skia/licenses/freetype-FTL.txt",)),
    ("HarfBuzz", "12.2.0 (Skia DEPS revision 31695252)", "MIT", ("skia/licenses/harfbuzz-COPYING.txt",)),
    ("ICU", "74.2 (Skia DEPS revision 364118a1)", "Unicode-3.0", ("skia/licenses/icu-LICENSE.txt",)),
    ("Expat", "2.7.1 (Skia DEPS revision 8e49998f)", "MIT", ("skia/licenses/expat-COPYING.txt",)),
    ("libjpeg-turbo", "3.1.0 (Skia DEPS revision e14cbfaa)", "IJG AND BSD-3-Clause AND Zlib",
     ("skia/licenses/libjpeg-turbo-LICENSE.md", "skia/licenses/libjpeg-turbo-README.ijg")),
    ("libpng", "1.6.53 (Skia DEPS revision 4e3f57d5)", "libpng", ("skia/licenses/libpng-LICENSE.txt",)),
    ("zlib", "1.3.0.1-motley (Skia DEPS revision 646b7f56)", "Zlib", ("skia/licenses/zlib-LICENSE.txt",)),
    ("Wuffs", "0.3.3 (Skia DEPS revision e3f919cc)", "Apache-2.0", ("skia/licenses/wuffs-LICENSE.txt",)),
)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_name(name):
    return re.sub(r"[-_.]+", "-", name).strip().lower()


def project_license_path(project_root):
    """Return the repository root LICENSE (project_root may be the dev folder)."""
    project_root = Path(project_root)
    for candidate in (project_root / URV_LICENSE_FILE, project_root.parent / URV_LICENSE_FILE):
        if candidate.is_symlink():
            raise ValueError("Project LICENSE must not be a symbolic link: " + str(candidate))
        if candidate.is_file():
            return candidate
    raise ValueError("Project LICENSE is missing in " + str(project_root) + " or its parent")


def parse_runtime_lock(path):
    """Return {display name: version} for pinned requirements, ignoring dev packages."""
    path = Path(path)
    if not path.is_file():
        raise ValueError("Runtime lock is missing: " + str(path))
    pins = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("--"):
            continue
        if line.endswith("\\"):
            line = line[:-1].strip()
        if "==" not in line:
            continue
        name, version = line.split("==", 1)
        name = name.split("[", 1)[0].strip()
        version = version.split(";", 1)[0].split()[0].strip()
        if normalize_name(name) in DEV_PACKAGES:
            continue
        pins[name] = version
    if not pins:
        raise ValueError("Runtime lock has no pinned packages: " + str(path))
    return pins


def read_application_version(project_root):
    path = Path(project_root) / "desktop_app.py"
    if not path.is_file():
        return "0.4.2"
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "URV_VERSION"
            for target in node.targets
        ):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                return node.value.value
    return "0.4.2"


def load_json(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Required notice source is missing: " + str(path))
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ValueError("Invalid JSON in {}: {}".format(path, error))


def recipient_source_files(source_root):
    """Yield (relative_posix, absolute_path) for recipient-visible source materials."""
    source_root = Path(source_root)
    if not source_root.is_dir():
        raise ValueError("ThirdPartyLicenses directory is missing: " + str(source_root))
    resolved_root = source_root.resolve()
    files = []
    for path in sorted(source_root.rglob("*")):
        relative = path.relative_to(source_root)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if path.name.casefold() in INTERNAL_NAMES or path.name.startswith("~$"):
            continue
        if path.is_symlink():
            raise ValueError("License materials must not be symbolic links: " + str(relative))
        if not path.is_file():
            continue
        if not path.resolve().is_relative_to(resolved_root):
            raise ValueError("License materials must stay inside ThirdPartyLicenses: " + str(relative))
        files.append((relative.as_posix(), path))
    return files


def build_components(source_root, runtime_pins):
    source_root = Path(source_root)
    components = []
    seen_ids = set()

    def add(component):
        if component["id"] in seen_ids:
            raise ValueError("Duplicate notice component id: " + component["id"])
        seen_ids.add(component["id"])
        components.append(component)

    for name, version in runtime_pins.items():
        normalized = normalize_name(name)
        components.append({
            "id": "package:" + normalized, "scope": "python-package",
            "name": name, "version": version,
            "license": PACKAGE_LICENSES.get(normalized, "See included license files"),
            "notices": ["licenses/" + item for item in PACKAGE_NOTICES.get(normalized, [])],
            "status": "included",
        })
    for item in INFRASTRUCTURE_COMPONENTS:
        entry = dict(item)
        entry["notices"] = ["licenses/" + path for path in item["notices"]]
        entry["status"] = entry.get("status", "included")
        add(entry)

    qt = load_json(source_root / "Qt" / "third-party" / "components.json")
    for item in qt.get("components", []):
        module = item.get("module", "")
        add({
            "id": "qt:{}:{}".format(normalize_name(module), item["id"]), "scope": "qt-third-party",
            "name": item["name"], "module": module,
            "version": item.get("version") or "not stated in attribution metadata",
            "license": item.get("license", ""), "status": "included",
            "notices": ["licenses/Qt/third-party/" + item["attribution_file"]],
            "source": item.get("source", ""),
        })

    mtd = load_json(source_root / "mtdxpdf" / "third-party" / "components.json")
    for item in mtd.get("components", []):
        add({
            "id": "mtdxpdf-crate:" + item["name"] + "@" + item["version"],
            "scope": "mtdxpdf-rust", "name": item["name"], "version": item["version"],
            "license": item["selected_license"], "declared_license": item["declared_license"],
            "status": "included (SBOM is a target-all superset)",
            "notices": ["licenses/mtdxpdf/third-party/" + path for path in item["license_files"]],
        })
    for name, version, license_name, files in SKIA_COMPONENTS:
        add({
            "id": "skia:" + normalize_name(name), "scope": "skia",
            "name": name, "version": version, "license": license_name,
            "status": "included; Windows prebuilt archive and embedded icudtl.dat verified; legal review open",
            "notices": ["licenses/mtdxpdf/third-party/" + path for path in files],
        })

    crypto = load_json(source_root / "cryptography" / "third-party" / "components.json")
    for item in crypto.get("components", []):
        add({
            "id": "cryptography-crate:" + item["name"] + "@" + item["version"],
            "scope": "cryptography-rust", "name": item["name"], "version": item["version"],
            "license": item["selected_license"], "declared_license": item["declared_license"],
            "status": "included",
            "notices": ["licenses/cryptography/third-party/" + path for path in item["license_files"]],
        })

    # Validate every component notice points at a real source material.
    available = {relative for relative, _path in recipient_source_files(source_root)}
    for component in components:
        if not component["notices"]:
            raise ValueError("Component has no notices: " + component["id"])
        for notice in component["notices"]:
            if not notice.startswith("licenses/"):
                raise ValueError("Notice path must be under licenses/: " + notice)
            if notice[len("licenses/"):] not in available:
                raise ValueError("Notice file missing for {}: {}".format(component["id"], notice))
    components.sort(key=lambda item: item["id"])
    return components


def render_readme(version, components, runtime_pins, source_file_count):
    lines = []
    lines.append("# URV third-party notices\n")
    lines.append("This folder (`THIRD-PARTY-NOTICES/`) contains URV's own licence (`LICENSE`) and the third-party license texts, copyright notices, attribution statements, component records, and SBOM copies for Universal Regulatory Viewer (URV) Beta {} for Windows x64.\n".format(version))
    lines.append("## Contents\n")
    lines.append("- `README.md` - this file.")
    lines.append("- `LICENSE` - URV's own licence, GNU GPL v3 or later (SPDX `GPL-3.0-or-later`), an unchanged copy of the repository root `LICENSE` (Copyright (C) 2026 Michael Matthews). URV is also offered under a separate commercial licence option from the copyright holder; this package does not grant it.")
    lines.append("- `THIRD-PARTY-LICENSES.md` - component index, included licenses, excluded components, and unresolved obligations.")
    lines.append("- `licenses/` - recipient-accessible copy of the source `ThirdPartyLicenses/` inventory ({} files: license texts, copyright notices, attribution files, SBOMs, and component records). The one-file executable also embeds wheel license files under an internal `licenses/<package>/` path.".format(source_file_count))
    lines.append("- `manifest.json` - machine-readable inventory of every component and file in this package, with byte sizes and SHA-256 hashes (schema `{}`).".format(SCHEMA))
    lines.append("")
    lines.append("## Included components\n")
    lines.append("- Python runtime packages pinned in `requirements-win.lock` ({} runtime packages): {}.".format(
        len(runtime_pins), ", ".join("{} {}".format(name, version) for name, version in runtime_pins.items())))
    lines.append("- Runtime components: CPython 3.15.2, OpenSSL 3.5.9 (CPython runtime), SQLite 3.53.4, PyInstaller 6.22.3 bootloader, PyInstaller Community Hooks 2026.9, OpenSSL 4.1.1 (cryptography native extension), and the Microsoft Visual C++ runtime DLLs.")
    lines.append("- Qt/PySide6/shiboken6 6.12.0: 59 third-party attribution files and two official Qt 6.12.0 CycloneDX SBOMs (Qt Core, GUI, Network, Image Formats, Qt PDF 6.140.0, and `opengl32sw.dll` Mesa 11.2.2 / LLVM 3.6.2 components), the GNU license texts, separate MPL-2.0 and LGPLv3 statements under `licenses/Qt/third-party/`, the written Qt source offer (`licenses/Qt/SOURCE-OFFER.md`), and rebuild/relinking instructions (`licenses/Qt/BUILD-AND-RELINK.md`).")
    lines.append("- mtdxpdf 0.4.0: SBOM, notices for all 130 declared Rust crates (including the Google WOFF2 license bundled in woofwoof 1.0.2), and Skia plus Expat, HarfBuzz, ICU, libjpeg-turbo, libpng, zlib, and Wuffs notices under `licenses/mtdxpdf/third-party/`. The FreeType FTL notice is retained conservatively; the Windows Skia prebuilt archive and binary contain no FreeType code.")
    lines.append("- cryptography 51.0.1: wheel SBOMs, OpenSSL 4.1.1 license/AUTHORS/ACKNOWLEDGEMENTS, and notices for all 40 declared Rust crates (including full Apache-2.0 text for the openssl 0.10.82 crate and pyo3-ffi 0.30.1 ACKNOWLEDGEMENTS) under `licenses/cryptography/third-party/`. The OpenSSL 4.1.1 source archive has no NOTICE file; external/perl/Text-Template is build-time only. Technical notice work is complete; legal review remains open (F-04).")
    lines.append("- Other locked packages and components: pypdfium2/PDFium (+34 build license files), pypdf, cffi, pycparser, openpyxl, et_xmlfile, defusedxml, olefile, Python license notices, OpenSSL 3.5.9, SQLite, PyInstaller, and the Microsoft runtime record (`licenses/Microsoft/MSVC-RUNTIME.md`).")
    lines.append("- Total component records in `manifest.json`: {}.".format(len(components)))
    lines.append("")
    lines.append("## Required source and modification notices\n")
    lines.append("- **MPL-2.0 (Public Suffix List embedded in Qt Network):** see `licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt` (MPL-2.0 license text and copyright notice) and `licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md` (source location: Qt 6.12.0 `qtbase` tree `src/3rdparty/libpsl`, https://code.qt.io/cgit/qt/qtbase.git/tree/src/3rdparty/libpsl?h=v6.12.0). Whether that source pointer satisfies MPL-2.0 section 3.2 for the distribution method requires counsel review (D-4; F-02/F-01). `libpsl` itself is BSD-3-Clause and is in `licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt`.")
    lines.append("- **URV licence:** URV is licensed under GPL-3.0-or-later (SPDX identifier `GPL-3.0-or-later`) by Michael Matthews; the full licence text is included unchanged at `LICENSE` in this notice package, copied from the repository root `LICENSE`. Candidate-001's frozen notice folder omitted this file; candidate-002 regenerated and verified the package with it on 2026-12-30. Public source publication is complete (GitHub repository public at 1130ed6); counsel review of licence compatibility remains open (F-07 partially resolved). On 2026-12-31 the owner added a commercial dual-licence option: the public source and this copy stay under GPL-3.0-or-later, and the copyright holder may offer a separate paid commercial licence (see COMMERCIAL-LICENSING.md in the URV repository).")
    lines.append("- **Qt/PySide6/shiboken6:** used under the GNU LGPL v3.0 (LGPL-3.0); Qt is Copyright (C) The Qt Company Ltd. and other contributors. Copies of the LGPL-3.0 and GPL-3.0 licence texts are in `licenses/Qt/`; Qt third-party notices are in `licenses/Qt/third-party/`; the written source offer is in `licenses/Qt/SOURCE-OFFER.md` and rebuild/relinking instructions are in `licenses/Qt/BUILD-AND-RELINK.md`. See `licenses/Qt/third-party/LGPL-OBLIGATIONS.md`. Counsel review of the Qt licence option and combined-work structure (D-3) remains open (F-01 partially resolved).")
    lines.append("- No modification notices were authored by URV for third-party source files in this package. No third-party source code was modified by this remediation.")
    lines.append("")
    lines.append("## Unresolved obligations (not satisfied)\n")
    lines.append("The following obligations are open. Do not treat this notice package or its automated verification as legal approval or as evidence that these items are closed.\n")
    lines.append("| Finding | Subject | Status | Summary |")
    lines.append("| --- | --- | --- | --- |")
    for item in UNRESOLVED:
        lines.append("| {} | {} | {} | {} |".format(
            item["id"], item["finding"].replace("|", "\\|"), item["status"], item["summary"].replace("|", "\\|")))
    lines.append("")
    lines.append("## Use and limitations\n")
    lines.append("- Keep this folder next to `URV.exe` when redistributing URV.")
    lines.append("- `manifest.json` lists SHA-256 hashes for every file in this folder (except `manifest.json` itself). Use the verification tool in the source repository (`python packaging/notice_package.py --verify <folder>`) to check the package.")
    lines.append("- The package is assembled from the source-side license inventory and the runtime lock during the release build. Candidate-001 was built and statically inspected on 2026-12-29 (255 components, 321 files, 319 licence files; see `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`); it was not signed or executed, and its frozen snapshot predates the F-08 update and the F-06 URV licence addition. The current source inventory adds the URV `LICENSE`, the F-01 Qt `SOURCE-OFFER.md`/`BUILD-AND-RELINK.md` documents, F-02 Qt notices, F-03 WOFF2 license/Skia evidence, and F-04 cryptography/OpenSSL notice additions (259 total components, 335 files, 332 licence files). Candidate-002 regenerated and verified this package on 2026-12-30 (no unsourced OpenSSL x64 DLLs), and candidate-003 verified the same package and its 332 embedded copies matching the recipient mirror and source byte for byte on 2026-12-30; final signing, clean-machine smoke/manual checks, and final scans remain open under F-08.")
    lines.append("- This package is not legal advice. URV's own licence is GPL-3.0-or-later, copied unchanged at `LICENSE` from the repository root `LICENSE`. The public source stays under GPL-3.0-or-later; the copyright holder may also offer a separate commercial licence (see COMMERCIAL-LICENSING.md in the URV repository). See `licenses/README.txt` for inventory notes and evidence conventions.")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_index(components, excluded, unresolved):
    by_scope = {}
    for item in components:
        by_scope.setdefault(item["scope"], []).append(item)

    lines = []
    lines.append("# URV third-party license index\n")
    lines.append("Generated component index for the URV third-party notice package. Full license texts and attribution files are under `licenses/`. Machine-readable records with SHA-256 hashes are in `manifest.json`.\n")
    lines.append("## URV licence\n")
    lines.append("URV is licensed under GPL-3.0-or-later (SPDX identifier `GPL-3.0-or-later`), Copyright (C) 2026 Michael Matthews. The full, unchanged licence text is in `LICENSE` at the root of this notice package, copied from the repository root `LICENSE`. Candidate-001's frozen snapshot omitted it; candidate-002 regenerated the package with it on 2026-12-30, and candidate-003 verified the package and embedded copies on 2026-12-30. Public source publication is complete (GitHub repository public at 1130ed6); counsel review of licence compatibility remains open (F-07). A separate commercial licence may be available from the copyright holder; the GPL terms of this package are unchanged.\n")
    lines.append("## Qt/PySide6/shiboken6 LGPLv3 notice\n")
    lines.append("URV uses Qt 6.12.0 (PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0) under the GNU Lesser General Public License version 3 (LGPL-3.0). Qt is Copyright (C) The Qt Company Ltd. and other contributors. The LGPL-3.0 and GPL-3.0 licence texts are in `licenses/Qt/`; Qt third-party notices are in `licenses/Qt/third-party/`; the written source offer and rebuild/relinking instructions are in `licenses/Qt/SOURCE-OFFER.md` and `licenses/Qt/BUILD-AND-RELINK.md`. Counsel review of the Qt licence option and combined-work structure (D-3) remains open (F-01 partially resolved).\n")
    lines.append("## Python runtime packages\n")
    lines.append("| Package | Version | License | Key license materials |")
    lines.append("| --- | --- | --- | --- |")
    for item in by_scope.get("python-package", []):
        notices = ", ".join("`{}`".format(path) for path in item["notices"][:3])
        if len(item["notices"]) > 3:
            notices += " (+{} more)".format(len(item["notices"]) - 3)
        lines.append("| {} | {} | {} | {} |".format(
            item["name"], item["version"], item["license"].replace("|", "\\|"), notices))
    lines.append("")
    lines.append("## Runtime, Qt/PySide6, OpenSSL, SQLite, PyInstaller, and Microsoft components\n")
    lines.append("| Component | Version | License | Status | License materials |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in by_scope.get("runtime", []):
        notices = ", ".join("`{}`".format(path) for path in item["notices"][:3])
        if len(item["notices"]) > 3:
            notices += " (+{} more)".format(len(item["notices"]) - 3)
        lines.append("| {} | {} | {} | {} | {} |".format(
            item["name"].replace("|", "\\|"), item["version"].replace("|", "\\|"),
            item["license"].replace("|", "\\|"), item.get("status", "included").replace("|", "\\|"), notices))
    lines.append("")
    lines.append("## Qt 6.12.0 third-party components (F-02)\n")
    lines.append("Qt Core, GUI, Network, and Image Formats entries come from the exact Qt 6.12.0 source tags plus official Qt 6.12.0 CycloneDX SBOMs (`qtbase`, `qtimageformats`); Qt PDF 6.140.0 entries come from `qt/qtwebengine` tag v6.140.0 and `qtwebengine-chromium` commit e2b413ea... (Chromium 140.0.7339.264); `opengl32sw.dll` is recorded as Mesa 11.2.2 / LLVM 3.6.2. Candidate-001 inspection matched 145 Qt entries to the locked wheels (25 top-level files, 21 plugins, 99 translations; `QtSvg.pyd` absent); `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report 6.140.0.0, matching Qt PDF 6.140.0 and the `PySide6_Pdf==6.12.0.140` pin. All technical notices are included; counsel review of the MPL-2.0 source statement remains open (D-4). See `licenses/Qt/third-party/README.md`, `licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md`, and separate LGPLv3 obligations (`licenses/Qt/third-party/LGPL-OBLIGATIONS.md`; F-01 open).\n")
    lines.append("| Component | Module | Version | License | Attribution file |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in by_scope.get("qt-third-party", []):
        lines.append("| {} | {} | {} | {} | `{}` |".format(
            item["name"].replace("|", "\\|"), item.get("module", "").replace("|", "\\|"),
            item["version"].replace("|", "\\|"), item["license"].replace("|", "\\|"),
            item["notices"][0]))
    lines.append("")
    lines.append("Non-Windows Qt components excluded from the Windows notice set: android-native-style (Android plugin), forkfd (Unix), android-gradle-wrapper (Android packaging), dejayvu (WebAssembly), xcb-xinput (XCB plugin), and qeventdispatcher_cf (macOS). Qt modules not shipped by URV are also excluded.\n")
    lines.append("## mtdxpdf 0.4.0: Rust crates, Skia, and Skia third-party components (F-03)\n")
    lines.append("The mtdxpdf SBOM lists 130 components for all targets and build dependencies; all 130 are documented here as a conservative superset, and `woofwoof` 1.0.2's bundled Google WOFF2 C++ license is included with its license set. The Windows Skia composition was verified on 2026-12-29 from rust-skia source, the published 0.93.1 Windows prebuilt archive (key `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout`, SHA-256 `a67adec6...`), and installed `dxpdf/_native.pyd`: the archive's `icudtl.dat` (`9ae98c06...`) is embedded byte-for-byte, prebuilt libraries contain only Skia modules plus Expat, HarfBuzz, ICU, libjpeg-turbo, libpng, Wuffs, and zlib, and FreeType is stripped on Windows MSVC. Candidate-001 inspection matched `_native.pyd` SHA-256 `aa66e2dc...` and embedded SBOM hash `8cba4249...` to locked inputs; its frozen snapshot predates the WOFF2 license and completed Qt set. Technical notice/composition work is complete; legal review remains open. See `licenses/mtdxpdf/third-party/README.md` and `licenses/mtdxpdf/third-party/skia/NOTICE.md`.\n")
    lines.append("| Component | Version | Declared license | Selected license | License files |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in by_scope.get("mtdxpdf-rust", []):
        lines.append("| {} | {} | {} | {} | {} |".format(
            item["name"], item["version"], item.get("declared_license", "").replace("|", "\\|"),
            item["license"].replace("|", "\\|"), ", ".join("`{}`".format(path) for path in item["notices"])))
    lines.append("")
    lines.append("### Skia C++ components bundled with mtdxpdf\n")
    lines.append("| Component | Version | License | License materials |")
    lines.append("| --- | --- | --- | --- |")
    for item in by_scope.get("skia", []):
        lines.append("| {} | {} | {} | {} |".format(
            item["name"], item["version"], item["license"],
            ", ".join("`{}`".format(path) for path in item["notices"])))
    lines.append("")
    lines.append("## cryptography 51.0.1: OpenSSL 4.1.1 and Rust crates (F-04)\n")
    lines.append("OpenSSL 4.1.1 is statically linked in cryptography's `_rust.pyd`; it is separate from the OpenSSL 3.5.9 copy in the CPython runtime. The published `openssl-4.1.1.tar.gz` source archive (SHA-256 `cb6a1080...`; 6,387 entries) has no NOTICE file; `openssl/LICENSE.txt`, `openssl/AUTHORS.md`, and `openssl/ACKNOWLEDGEMENTS.md` are included. `external/perl/Text-Template-1.56` is a build-time Perl module, not compiled into `_rust.pyd`. All 33 published crate archives were checked: no crate NOTICE file exists; `pyo3-ffi` 0.30.1 `ACKNOWLEDGEMENTS` and full Apache-2.0 text for `openssl` 0.10.82 were added; `vcpkg` and `target-lexicon` copies were corrected; `self_cell` 1.3.0 selects Apache-2.0 from `Apache-2.0 OR GPL-2.0-only`. The seven `cryptography-*` workspace crates were checked in tag 51.0.1 source. Installed `_rust.pyd` SHA-256 `2ae1a27c...` contains `OpenSSL 4.1.1 1 Dec 2026`; candidate-001 matched `_rust.pyd` and embedded SBOM/licence hashes (`07209067...`, `7d5450cb...`), but its frozen snapshot predates the four new F-04 files. Technical notice/composition work is complete; legal review remains open (F-04). See `licenses/cryptography/third-party/README.md`.\n")
    lines.append("| Component | Version | Declared license | Selected license | License files |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in by_scope.get("cryptography-rust", []):
        lines.append("| {} | {} | {} | {} | {} |".format(
            item["name"], item["version"], item.get("declared_license", "").replace("|", "\\|"),
            item["license"].replace("|", "\\|"), ", ".join("`{}`".format(path) for path in item["notices"])))
    lines.append("")
    lines.append("## Microsoft Visual C++ runtime (F-05)\n")
    lines.append("See `licenses/Microsoft/MSVC-RUNTIME.md` for the 22 expected runtime DLLs (10 in PySide6, 10 in shiboken6, 2 from PythonCore), versions, SHA-256 hashes, Authenticode signers, the Microsoft redistribution terms review, and the open items. Candidate-001 bundles 10 of 22 (5 PySide6, 3 shiboken6, 2 root); all present hashes, versions, and signatures match (8 Microsoft-signed, 2 Qt-signed). All 8 bundled wheel DLLs, including the bundled Qt-signed `PySide6/MSVCP140_1.dll` and `MSVCP140_2.dll`, have PE payloads byte-identical to the official Microsoft 14.44.35211.0 redistributable (only the signature block differs); the 2 root files are Microsoft-signed 14.51.36247.0 from PythonCore. A scan of all 76 bundled PE entries found no import (normal or delay-load) of the 12 omitted DLLs, and packaged `--release-smoke` passed 15/15 on the build machine. Technical work is complete; open: owner confirmation of licensed Visual Studio entitlement and legal review of the two bundled Qt-signed copies against unmodified-file terms (F-05/D-5). No Microsoft license text is copied into this package.\n")
    lines.append("## Excluded components\n")
    lines.append("| Component | Reason |")
    lines.append("| --- | --- |")
    for item in excluded:
        lines.append("| {} | {} |".format(item["name"], item["reason"].replace("|", "\\|")))
    lines.append("")
    lines.append("## Unresolved obligations\n")
    lines.append("| Finding | Subject | Status | Summary |")
    lines.append("| --- | --- | --- | --- |")
    for item in unresolved:
        lines.append("| {} | {} | {} | {} |".format(
            item["id"], item["finding"].replace("|", "\\|"), item["status"], item["summary"].replace("|", "\\|")))
    lines.append("")
    lines.append("## Source inventory notes\n")
    lines.append("The source inventory at `licenses/README.txt` records evidence conventions, authentic license file sources, and unresolved questions. The automated assembly and verification of this package are not legal approval; see the unresolved obligations above and in `licenses/README.txt`.\n")
    return "\n".join(lines) + "\n"


def assemble_notice_package(destination, source_third_party=None, runtime_lock=None,
                            metadata_components=None, project_root=None, version=None):
    """Create THIRD-PARTY-NOTICES at destination from the source license inventory."""
    project_root = Path(project_root) if project_root is not None else ROOT
    source_root = Path(source_third_party) if source_third_party is not None else project_root / "ThirdPartyLicenses"
    lock_path = Path(runtime_lock) if runtime_lock is not None else project_root / "requirements-win.lock"
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("Notice package destination already exists: " + str(destination))
    if version is None:
        version = read_application_version(project_root)
    runtime_pins = parse_runtime_lock(lock_path)
    source_files = recipient_source_files(source_root)
    own_license = project_license_path(project_root)
    components = build_components(source_root, runtime_pins)
    if metadata_components is not None and not Path(metadata_components).is_file():
        raise ValueError("Build components metadata is missing: " + str(metadata_components))

    destination.mkdir(parents=True)
    try:
        licenses_root = destination / LICENSES_DIR
        licenses_root.mkdir()
        for relative, source in source_files:
            target = licenses_root.joinpath(*relative.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        shutil.copyfile(own_license, destination / URV_LICENSE_FILE)
        readme = render_readme(version, components, runtime_pins, len(source_files))
        index = render_index(components, EXCLUDED_COMPONENTS, UNRESOLVED)
        (destination / "README.md").write_text(readme, encoding="utf-8")
        (destination / "THIRD-PARTY-LICENSES.md").write_text(index, encoding="utf-8")
        file_entries = []
        for path in sorted(destination.rglob("*")):
            if not path.is_file() or path.name == MANIFEST_NAME and path.parent == destination:
                continue
            relative = path.relative_to(destination).as_posix()
            file_entries.append({
                "path": relative, "bytes": path.stat().st_size, "sha256": sha256_file(path),
            })
        manifest = {
            "schema": SCHEMA,
            "application": {
                "name": APP_NAME, "executable": "URV.exe",
                "version": version, "platform": "Windows x64",
                "license": "GPL-3.0-or-later",
                "license_file": URV_LICENSE_FILE,
                "commercial_license": "available from the copyright holder under a separate written agreement; not granted by this package",
            },
            "notice_package": {
                "root": "THIRD-PARTY-NOTICES", "readme": "README.md",
                "component_index": "THIRD-PARTY-LICENSES.md",
                "licenses_directory": LICENSES_DIR, "manifest": MANIFEST_NAME,
            },
            "generated_from": {
                "runtime_lock": lock_path.name,
                "third_party_inventory": "ThirdPartyLicenses/",
            },
            "license_selection_rule": LICENSE_SELECTION_RULE,
            "components": components,
            "excluded_components": list(EXCLUDED_COMPONENTS),
            "source_availability": [{
                "component": "The Public Suffix List (MPL-2.0, embedded in Qt Network)",
                "statement": "licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md",
                "source": "https://code.qt.io/cgit/qt/qtbase.git/tree/src/3rdparty/libpsl?h=v6.12.0",
                "review_status": "counsel review pending (D-4; F-02/F-01)",
            }, {
                "component": "Qt 6.12.0 / PySide6 6.12.0 / shiboken6 6.12.0 (LGPL-3.0 option) and URV GPL-3.0-or-later source",
                "statement": "licenses/Qt/SOURCE-OFFER.md",
                "source": "https://github.com/mmatthews0836-hue/URV",
                "review_status": "technical source offer and build/relinking instructions present; counsel review pending (D-3/D-4; F-01 partially resolved)",
            }],
            "unresolved": list(UNRESOLVED),
            "files": file_entries,
        }
        (destination / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    return {
        "destination": str(destination), "components": len(components),
        "files": len(file_entries), "licenses_files": len(source_files),
    }


def verify_notice_package(package_root, source_third_party=None, runtime_lock=None,
                          metadata_components=None, project_root=None):
    """Validate a THIRD-PARTY-NOTICES package. Raise ValueError with all failures."""
    package_root = Path(package_root)
    project_root = Path(project_root) if project_root is not None else ROOT
    if not package_root.is_dir():
        raise ValueError("Notice package directory is missing: " + str(package_root))
    errors = []

    def fail(message):
        errors.append(message)

    for name in REQUIRED_FILES:
        path = package_root / name
        if not path.is_file():
            fail("Required notice file is missing: " + name)
        elif path.stat().st_size == 0:
            fail("Required notice file is empty: " + name)
    if any(error.startswith("Required notice file") for error in errors):
        raise ValueError("Notice package verification failed:\n- " + "\n- ".join(errors))

    try:
        manifest = json.loads((package_root / MANIFEST_NAME).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Notice package verification failed:\n- manifest.json is invalid: " + str(error))
    if not isinstance(manifest, dict):
        raise ValueError("Notice package verification failed:\n- manifest.json must be a JSON object")
    if manifest.get("schema") != SCHEMA:
        fail("manifest.json schema is not " + SCHEMA)
    for key in ("application", "notice_package", "components", "excluded_components", "unresolved", "files"):
        if key not in manifest:
            fail("manifest.json is missing key: " + key)
    if errors:
        raise ValueError("Notice package verification failed:\n- " + "\n- ".join(errors))

    application = manifest["application"]
    if not isinstance(application, dict) or application.get("executable") != "URV.exe":
        fail("manifest.json application.executable must be URV.exe")
    if isinstance(application, dict):
        if application.get("license") != "GPL-3.0-or-later":
            fail("manifest.json application.license must be GPL-3.0-or-later")
        if application.get("license_file") != URV_LICENSE_FILE:
            fail("manifest.json application.license_file must be " + URV_LICENSE_FILE)

    # File list and hashes.
    listed_files = {}
    file_entries = manifest["files"]
    if not isinstance(file_entries, list) or not file_entries:
        fail("manifest.json files must be a non-empty list")
        file_entries = []
    resolved_root = package_root.resolve()
    for entry in file_entries:
        if not isinstance(entry, dict) or not all(key in entry for key in ("path", "bytes", "sha256")):
            fail("manifest.json has an invalid file entry")
            continue
        relative = entry["path"]
        if (not isinstance(relative, str) or relative.startswith("/") or "\\" in relative
                or ".." in relative.split("/") or ":" in relative):
            fail("manifest.json has an unsafe file path: " + repr(relative))
            continue
        if relative in listed_files:
            fail("manifest.json has a duplicate file entry: " + relative)
            continue
        listed_files[relative] = entry
        target = package_root.joinpath(*relative.split("/"))
        if not target.is_file() or target.is_symlink():
            fail("manifest.json file is missing: " + relative)
            continue
        if not target.resolve().is_relative_to(resolved_root):
            fail("manifest.json file escapes the notice package: " + relative)
            continue
        if target.stat().st_size != entry["bytes"]:
            fail("Notice file size mismatch: " + relative)
        if sha256_file(target) != entry["sha256"]:
            fail("Notice file SHA-256 mismatch: " + relative)
    actual_files = set()
    for path in package_root.rglob("*"):
        if path.is_symlink():
            fail("Notice package must not contain symbolic links: " + str(path.relative_to(package_root)))
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(package_root).as_posix()
        if relative == MANIFEST_NAME:
            continue
        actual_files.add(relative)
        if relative not in listed_files:
            fail("Notice package has a file not listed in manifest.json: " + relative)
        parts = relative.split("/")
        if any(part.startswith(".") or part == "__pycache__" for part in parts):
            fail("Notice package contains an internal/hidden file: " + relative)
        if path.name.casefold() in INTERNAL_NAMES or path.name.startswith("~$"):
            fail("Notice package contains an internal inventory file: " + relative)
    for relative in listed_files:
        if relative not in actual_files:
            fail("manifest.json lists a file that is not on disk: " + relative)

    # Mandatory files and content.
    for relative in ("README.md", "THIRD-PARTY-LICENSES.md", URV_LICENSE_FILE):
        if relative not in listed_files:
            fail("Required notice file is not listed in manifest.json: " + relative)
    licenses_root = package_root / LICENSES_DIR
    if not licenses_root.is_dir():
        fail("Required notice directory is missing: " + LICENSES_DIR)
    for relative in MANDATORY_NOTICES:
        if relative not in listed_files:
            fail("Mandatory notice is missing from the package/manifest: " + relative)
            continue
        target = package_root.joinpath(*relative.split("/"))
        minimum = 1 if relative.endswith("AUTHORS.txt") else 100
        if not target.is_file() or target.stat().st_size < minimum:
            fail("Mandatory notice is empty or too small: " + relative)
    index_text = (package_root / "THIRD-PARTY-LICENSES.md").read_text(encoding="utf-8", errors="replace")
    readme_text = (package_root / "README.md").read_text(encoding="utf-8", errors="replace")
    for term in MANDATORY_INDEX_TERMS:
        if term not in index_text:
            fail("THIRD-PARTY-LICENSES.md does not identify mandatory component: " + term)
    for term in ("THIRD-PARTY-NOTICES", "manifest.json", "licenses/"):
        if term not in readme_text:
            fail("README.md does not describe required structure item: " + term)
    if "not legal advice" not in readme_text.lower():
        fail("README.md must state that the package is not legal advice")
    for label, content in (("THIRD-PARTY-LICENSES.md", index_text), ("README.md", readme_text)):
        for term in (URV_LICENSE_FILE, "GPL-3.0-or-later"):
            if term not in content:
                fail(label + " does not identify the URV licence: " + term)
    own_license_path = package_root / URV_LICENSE_FILE
    if own_license_path.is_file():
        own_license_text = own_license_path.read_text(encoding="utf-8", errors="replace")
        for term in ("GNU GENERAL PUBLIC LICENSE", "Version 3"):
            if term not in own_license_text:
                fail("URV LICENSE does not contain the GPLv3 text")
        try:
            repository_license = project_license_path(project_root)
        except ValueError as error:
            fail(str(error))
        else:
            if sha256_file(own_license_path) != sha256_file(repository_license):
                fail("URV LICENSE differs from repository root LICENSE")

    # Components.
    components = manifest["components"]
    if not isinstance(components, list) or not components:
        fail("manifest.json components must be a non-empty list")
        components = []
    seen_ids = set()
    seen_keys = set()
    package_components = {}
    for component in components:
        if not isinstance(component, dict):
            fail("manifest.json has an invalid component entry")
            continue
        missing = [key for key in ("id", "scope", "name", "version", "license", "notices") if key not in component]
        if missing:
            fail("manifest.json component is missing keys {}: {}".format(missing, component.get("id", "?")))
            continue
        if component["id"] in seen_ids:
            fail("Duplicate component id in manifest.json: " + str(component["id"]))
        seen_ids.add(component["id"])
        key = (component["scope"], str(component.get("module", "")),
               normalize_name(str(component["name"])), str(component["version"]))
        if key in seen_keys:
            fail("Duplicate component entry in manifest.json: {} {} {} {}".format(*key))
        seen_keys.add(key)
        notices = component["notices"]
        if not isinstance(notices, list) or not notices:
            fail("Component has no notice files: " + str(component["id"]))
            continue
        for notice in notices:
            if not isinstance(notice, str) or not notice.startswith("licenses/"):
                fail("Component notice path must be under licenses/: {} ({})".format(notice, component["id"]))
                continue
            if notice not in listed_files:
                fail("Component notice is not in the manifest file list: {} ({})".format(notice, component["id"]))
            target = package_root.joinpath(*notice.split("/"))
            if not target.is_file() or target.stat().st_size == 0:
                fail("Component notice file is missing or empty: {} ({})".format(notice, component["id"]))
        if component["scope"] == "python-package":
            package_components[normalize_name(str(component["name"]))] = component

    # Runtime lock / distribution inventory mapping.
    if runtime_lock is None:
        default_lock = ROOT / "requirements-win.lock"
        runtime_lock = default_lock if default_lock.is_file() else None
    if runtime_lock is not None:
        try:
            pins = parse_runtime_lock(runtime_lock)
        except ValueError as error:
            fail(str(error))
            pins = {}
        expected = {normalize_name(name): (name, version) for name, version in pins.items()}
        for normalized, (name, version) in expected.items():
            component = package_components.get(normalized)
            if component is None:
                fail("Runtime package is missing from notice manifest: {} {}".format(name, version))
            elif str(component["version"]) != version:
                fail("Runtime package version mismatch for {}: manifest {} vs lock {}".format(
                    name, component["version"], version))
        for normalized, component in package_components.items():
            if normalized in DEV_PACKAGES:
                fail("Development-only package appears in distribution notice manifest: " + normalized)
            elif normalized not in expected:
                fail("Notice manifest python package is not pinned in the runtime lock: {} {}".format(
                    component["name"], component["version"]))
        if metadata_components is not None:
            metadata_path = Path(metadata_components)
            if not metadata_path.is_file():
                fail("Build components metadata is missing: " + str(metadata_path))
            else:
                try:
                    installed = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
                    installed_pins = {normalize_name(item["name"]): item["version"] for item in installed}
                except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError) as error:
                    fail("Build components metadata is invalid: " + str(error))
                    installed_pins = {}
                for normalized, (name, version) in expected.items():
                    if normalized not in installed_pins:
                        fail("Runtime package is missing from build components metadata: {} {}".format(name, version))
                    elif installed_pins[normalized] != version:
                        fail("Runtime package version mismatch for {}: build metadata {} vs lock {}".format(
                            name, installed_pins[normalized], version))

    # Excluded components.
    excluded_names = {normalize_name(item["name"]) for item in EXCLUDED_COMPONENTS}
    manifest_excluded = manifest.get("excluded_components")
    if isinstance(manifest_excluded, list):
        manifest_excluded_names = {normalize_name(str(item.get("name", ""))) for item in manifest_excluded if isinstance(item, dict)}
        if not excluded_names.issubset(manifest_excluded_names):
            fail("manifest.json excluded_components does not list all required exclusions")
    for component in components:
        if isinstance(component, dict) and normalize_name(str(component.get("name", ""))) in excluded_names:
            fail("Excluded component appears in notice manifest: " + str(component.get("name")))
    if licenses_root.is_dir():
        top_level_names = {normalize_name(path.name) for path in licenses_root.iterdir()}
        for excluded in sorted(excluded_names & top_level_names):
            fail("Excluded component has a license folder in the notice package: " + excluded)

    # Mirror equality against the source inventory.
    if source_third_party is not None:
        try:
            source_files = recipient_source_files(source_third_party)
        except ValueError as error:
            fail(str(error))
            source_files = []
        expected_mirror = {relative: sha256_file(path) for relative, path in source_files}
        actual_mirror = {}
        if licenses_root.is_dir():
            for path in sorted(licenses_root.rglob("*")):
                if path.is_file():
                    actual_mirror[path.relative_to(licenses_root).as_posix()] = sha256_file(path)
        for relative, digest in expected_mirror.items():
            if relative not in actual_mirror:
                fail("Source license material is missing from the notice package: licenses/" + relative)
            elif actual_mirror[relative] != digest:
                fail("Source license material differs in the notice package: licenses/" + relative)
        for relative in actual_mirror:
            if relative not in expected_mirror:
                fail("Notice package has license material not in ThirdPartyLicenses: licenses/" + relative)

    if errors:
        raise ValueError("Notice package verification failed:\n- " + "\n- ".join(errors))
    return {
        "status": "ok", "components": len(components), "files": len(listed_files),
        "licenses_files": sum(1 for path in licenses_root.rglob("*") if path.is_file()) if licenses_root.is_dir() else 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--assemble", type=Path, metavar="DEST", help="Create THIRD-PARTY-NOTICES at DEST and verify it.")
    action.add_argument("--verify", type=Path, metavar="PACKAGE", help="Verify an existing THIRD-PARTY-NOTICES folder.")
    parser.add_argument("--source-third-party", type=Path, default=None, help="Source ThirdPartyLicenses folder.")
    parser.add_argument("--runtime-lock", type=Path, default=None, help="Runtime lock file (default: requirements-win.lock).")
    parser.add_argument("--metadata-components", type=Path, default=None, help="Build components.json (pip list JSON) to cross-check.")
    parser.add_argument("--project-root", type=Path, default=None, help="Project root (default: parent of packaging).")
    args = parser.parse_args(argv)
    project_root = args.project_root if args.project_root is not None else ROOT
    source = args.source_third_party if args.source_third_party is not None else project_root / "ThirdPartyLicenses"
    lock = args.runtime_lock if args.runtime_lock is not None else project_root / "requirements-win.lock"
    try:
        if args.assemble is not None:
            summary = assemble_notice_package(
                args.assemble, source_third_party=source, runtime_lock=lock,
                metadata_components=args.metadata_components, project_root=project_root,
            )
            result = verify_notice_package(
                args.assemble, source_third_party=source, runtime_lock=lock,
                metadata_components=args.metadata_components, project_root=project_root,
            )
            result["assembled"] = summary
        else:
            result = verify_notice_package(
                args.verify, source_third_party=source, runtime_lock=lock,
                metadata_components=args.metadata_components, project_root=project_root,
            )
    except (OSError, ValueError) as error:
        print("Notice package failed: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
