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
REQUIRED_FILES = ("README.md", "THIRD-PARTY-LICENSES.md", "manifest.json")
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
        "status": "open",
        "summary": "LGPL relinking, source-availability mechanism, notice wording, and commercial entitlement are not established. See licenses/Qt/third-party/LGPL-OBLIGATIONS.md. F-01 is out of scope for this remediation.",
    },
    {
        "id": "F-07",
        "finding": "URV licensing model and Qt route",
        "status": "partially resolved",
        "summary": "The owner selected open source on 2026-12-29: URV is licensed under GPL-3.0-or-later (repository root LICENSE). Counsel review of licence compatibility and public source publication remain open; F-01 Qt compliance is still open.",
    },
    {
        "id": "F-02",
        "finding": "Qt third-party attribution",
        "status": "partially resolved",
        "summary": "55 Qt attribution files are included. Qt PDF and opengl32sw/Mesa/LLVM pages are from Qt 6.12 online documentation (site label 6.12.1) because the wheels contain no SBOM; Qt PDF libpng uses the qtbase v6.12.0 notice as a substitute; built-artifact matching is pending.",
    },
    {
        "id": "F-03",
        "finding": "mtdxpdf Rust/Skia notices",
        "status": "partially resolved",
        "summary": "SBOM, notices for all 130 declared Rust components, and Skia third-party notices are included. Fork-maintainer confirmation of the exact Skia build/prebuilt binary contents and built-artifact verification remain open (upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork, not theirs; request to mtt-mtt/dxpdf-mt not yet sent).",
    },
    {
        "id": "F-04",
        "finding": "cryptography native notices",
        "status": "partially resolved",
        "summary": "Wheel SBOMs, OpenSSL 4.1.1 license with NOTICE check, and notices for all 40 declared Rust components are included. Built-artifact verification and legal review remain open.",
    },
    {
        "id": "F-05",
        "finding": "Microsoft Visual C++ runtime",
        "status": "partially resolved",
        "summary": "DLL inventory and Microsoft terms review are documented in licenses/Microsoft/MSVC-RUNTIME.md. Licensed Visual Studio entitlement, review of Qt-signed copies against unmodified-file terms, and built-artifact verification remain open.",
    },
    {
        "id": "F-06",
        "finding": "Recipient notice package",
        "status": "partially resolved",
        "summary": "Assembly and verification are implemented and verified source-side. No executable has been built in this workspace, so generation of the package next to a real URV.exe and inspection of that artifact are not yet verified end-to-end.",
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
    "licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt",
    "licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt",
    "licenses/Qt/third-party/attribution/qtgui-libpng.txt",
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
    "licenses/cryptography/LICENSE",
    "licenses/cryptography/LICENSE.APACHE",
    "licenses/cryptography/LICENSE.BSD",
    "licenses/cryptography/sboms/sbom.json",
    "licenses/cryptography/sboms/cryptography-rust.cyclonedx.json",
    "licenses/cryptography/third-party/README.md",
    "licenses/cryptography/third-party/components.json",
    "licenses/cryptography/third-party/openssl/LICENSE.txt",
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
        "cryptography/third-party/openssl/LICENSE.txt", "cryptography/sboms/sbom.json",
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
        "notices": ["cryptography/third-party/openssl/LICENSE.txt", "cryptography/sboms/sbom.json"],
        "note": "No NOTICE file exists in the openssl-4.1.1 tag (HTTP 404).",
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
        "version": "14.44.35211.0 (wheels); 14.24.28127.4 (vcamp140/vcomp140); 14.51.36247.0 (PythonCore)",
        "license": "Microsoft Software License Terms (redistribution limited to licensed Visual Studio users)",
        "status": "open: entitlement and licensing review under F-05",
        "notices": ["Microsoft/MSVC-RUNTIME.md"],
    },
)

SKIA_COMPONENTS = (
    ("Skia", "m145-0.92.0 (upstream chrome/m145)", "BSD-3-Clause", ("skia/LICENSE.txt", "skia/NOTICE.md")),
    ("FreeType", "Skia DEPS revision b91f75bd (unversioned)", "FTL", ("skia/licenses/freetype-FTL.txt",)),
    ("HarfBuzz", "Skia DEPS revision 31695252 (unversioned)", "MIT", ("skia/licenses/harfbuzz-COPYING.txt",)),
    ("ICU", "Skia DEPS revision 364118a1 (unversioned)", "Unicode-3.0", ("skia/licenses/icu-LICENSE.txt",)),
    ("Expat", "Skia DEPS revision 8e49998f (unversioned)", "MIT", ("skia/licenses/expat-COPYING.txt",)),
    ("libjpeg-turbo", "Skia DEPS revision e14cbfaa (unversioned)", "IJG AND BSD-3-Clause AND Zlib",
     ("skia/licenses/libjpeg-turbo-LICENSE.md", "skia/licenses/libjpeg-turbo-README.ijg")),
    ("libpng", "Skia DEPS revision 4e3f57d5 (unversioned)", "libpng", ("skia/licenses/libpng-LICENSE.txt",)),
    ("zlib", "Skia DEPS revision 646b7f56 (unversioned)", "Zlib", ("skia/licenses/zlib-LICENSE.txt",)),
    ("Wuffs", "Skia DEPS revision e3f919cc (unversioned)", "Apache-2.0", ("skia/licenses/wuffs-LICENSE.txt",)),
)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_name(name):
    return re.sub(r"[-_.]+", "-", name).strip().lower()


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
            "version": item.get("version") or "not stated in Qt documentation page",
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
            "status": "included; upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork (mtt-mtt/dxpdf-mt); fork-maintainer confirmation pending",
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
    lines.append("This folder (`THIRD-PARTY-NOTICES/`) contains third-party license texts, copyright notices, attribution statements, component records, and SBOM copies for Universal Regulatory Viewer (URV) Beta {} for Windows x64.\n".format(version))
    lines.append("## Contents\n")
    lines.append("- `README.md` - this file.")
    lines.append("- `THIRD-PARTY-LICENSES.md` - component index, included licenses, excluded components, and unresolved obligations.")
    lines.append("- `licenses/` - recipient-accessible copy of the source `ThirdPartyLicenses/` inventory ({} files: license texts, copyright notices, attribution files, SBOMs, and component records). The one-file executable also embeds wheel license files under an internal `licenses/<package>/` path.".format(source_file_count))
    lines.append("- `manifest.json` - machine-readable inventory of every component and file in this package, with byte sizes and SHA-256 hashes (schema `{}`).".format(SCHEMA))
    lines.append("")
    lines.append("## Included components\n")
    lines.append("- Python runtime packages pinned in `requirements-win.lock` ({} runtime packages): {}.".format(
        len(runtime_pins), ", ".join("{} {}".format(name, version) for name, version in runtime_pins.items())))
    lines.append("- Runtime components: CPython 3.15.2, OpenSSL 3.5.9 (CPython runtime), SQLite 3.53.4, PyInstaller 6.22.3 bootloader, PyInstaller Community Hooks 2026.9, OpenSSL 4.1.1 (cryptography native extension), and the Microsoft Visual C++ runtime DLLs.")
    lines.append("- Qt/PySide6/shiboken6 6.12.0: 55 third-party attribution files (Qt Core, GUI, Network, Image Formats, PDF, and `opengl32sw.dll` fallback components), the GNU license texts, and separate MPL-2.0 and LGPLv3 statements under `licenses/Qt/third-party/`.")
    lines.append("- mtdxpdf 0.4.0: SBOM, notices for all 130 declared Rust crates, and Skia plus FreeType, HarfBuzz, ICU, Expat, libjpeg-turbo, libpng, zlib, and Wuffs notices under `licenses/mtdxpdf/third-party/`.")
    lines.append("- cryptography 51.0.1: wheel SBOMs, OpenSSL 4.1.1 license, and notices for all 40 declared Rust crates under `licenses/cryptography/third-party/`.")
    lines.append("- Other locked packages and components: pypdfium2/PDFium (+34 build license files), pypdf, cffi, pycparser, openpyxl, et_xmlfile, defusedxml, olefile, Python license notices, OpenSSL 3.5.9, SQLite, PyInstaller, and the Microsoft runtime record (`licenses/Microsoft/MSVC-RUNTIME.md`).")
    lines.append("- Total component records in `manifest.json`: {}.".format(len(components)))
    lines.append("")
    lines.append("## Required source and modification notices\n")
    lines.append("- **MPL-2.0 (Public Suffix List embedded in Qt Network):** see `licenses/Qt/third-party/attribution/qtnetwork-psl-data.txt` (MPL-2.0 license text and copyright notice) and `licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md` (source location: Qt 6.12.0 `qtbase` tree `src/3rdparty/libpsl`, https://code.qt.io/cgit/qt/qtbase.git/tree/src/3rdparty/libpsl?h=v6.12.0). Whether that source pointer satisfies MPL-2.0 section 3.2 for the distribution method requires counsel review (F-01). `libpsl` itself is BSD-3-Clause and is in `licenses/Qt/third-party/attribution/qtnetwork-libpsl.txt`.")
    lines.append("- **URV licence:** URV is licensed under GPL-3.0-or-later (SPDX identifier `GPL-3.0-or-later`); the full licence text is in the repository root `LICENSE`. The owner selected the open-source route on 2026-12-29. Public source publication and counsel review of licence compatibility remain open (F-07 partially resolved).")
    lines.append("- **Qt/PySide6/shiboken6:** see `licenses/Qt/third-party/LGPL-OBLIGATIONS.md`. This package includes the GNU license texts and third-party attributions, but it does not implement the Qt source-availability and relinking package (F-01).")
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
    lines.append("- The package is assembled from the source-side license inventory and the runtime lock during the release build. The actual signed executable and the final distribution archive must still be matched against `bundled-resources.json`, `build/release/components.json`, and this package after the first isolated build (F-08).")
    lines.append("- This package is not legal advice. URV's own licence is GPL-3.0-or-later (repository root `LICENSE`). See `licenses/README.txt` for inventory notes and evidence conventions.")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_index(components, excluded, unresolved):
    by_scope = {}
    for item in components:
        by_scope.setdefault(item["scope"], []).append(item)

    lines = []
    lines.append("# URV third-party license index\n")
    lines.append("Generated component index for the URV third-party notice package. Full license texts and attribution files are under `licenses/`. Machine-readable records with SHA-256 hashes are in `manifest.json`.\n")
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
    lines.append("Qt Core, GUI, Network, and Image Formats entries come from the exact Qt 6.12.0 source tags; Qt PDF and `opengl32sw.dll` (`llvmpipe`, `LLVM`) entries come from Qt 6.12 online attribution pages (site label 6.12.1). See `licenses/Qt/third-party/README.md` for version caveats, the Public Suffix List MPL-2.0 source statement (`licenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md`), and separate LGPLv3 obligations (`licenses/Qt/third-party/LGPL-OBLIGATIONS.md`).\n")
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
    lines.append("The mtdxpdf SBOM lists 130 components for all targets and build dependencies; all 130 are documented here as a conservative superset. See `licenses/mtdxpdf/third-party/README.md` and `licenses/mtdxpdf/third-party/skia/NOTICE.md` for limitations and pending fork-maintainer confirmation of the exact Skia build contents (upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork, not theirs; request to mtt-mtt/dxpdf-mt not yet sent).\n")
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
    lines.append("OpenSSL 4.1.1 is statically linked in cryptography's `_rust.pyd`; it is separate from the OpenSSL 3.5.9 copy in the CPython runtime. No NOTICE file exists in the `openssl-4.1.1` tag (HTTP 404); `openssl/LICENSE.txt` is included. `self_cell` 1.3.0 declares `Apache-2.0 OR GPL-2.0-only`; Apache-2.0 is selected. See `licenses/cryptography/third-party/README.md`.\n")
    lines.append("| Component | Version | Declared license | Selected license | License files |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in by_scope.get("cryptography-rust", []):
        lines.append("| {} | {} | {} | {} | {} |".format(
            item["name"], item["version"], item.get("declared_license", "").replace("|", "\\|"),
            item["license"].replace("|", "\\|"), ", ".join("`{}`".format(path) for path in item["notices"])))
    lines.append("")
    lines.append("## Microsoft Visual C++ runtime (F-05)\n")
    lines.append("See `licenses/Microsoft/MSVC-RUNTIME.md` for the 22 expected runtime DLLs (10 in PySide6, 10 in shiboken6, 2 from PythonCore), versions, SHA-256 hashes, Authenticode signers, the Microsoft redistribution terms review, and open items: licensed Visual Studio entitlement, review of the Qt-signed copies against the unmodified-file terms, and built-artifact verification. No Microsoft license text is copied into this package.\n")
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
                "review_status": "counsel review pending (F-01)",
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
                          metadata_components=None):
    """Validate a THIRD-PARTY-NOTICES package. Raise ValueError with all failures."""
    package_root = Path(package_root)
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
    for relative in ("README.md", "THIRD-PARTY-LICENSES.md"):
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
                metadata_components=args.metadata_components,
            )
            result["assembled"] = summary
        else:
            result = verify_notice_package(
                args.verify, source_third_party=source, runtime_lock=lock,
                metadata_components=args.metadata_components,
            )
    except (OSError, ValueError) as error:
        print("Notice package failed: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
