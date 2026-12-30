"""Build a dependency-locked Windows one-file candidate without policy changes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import venv

UNSOURCED_OPENSSL_DLLS = ("libcrypto-3-x64.dll", "libssl-3-x64.dll")


def sanitized_build_path(path_text: str) -> str:
    kept = []
    for entry in path_text.split(os.pathsep):
        if not entry:
            continue
        folder = Path(entry.strip('"'))
        if any((folder / name).is_file() for name in UNSOURCED_OPENSSL_DLLS):
            continue
        kept.append(entry)
    return os.pathsep.join(kept)


def build_process_environment() -> dict:
    environment = os.environ.copy()
    environment["PATH"] = sanitized_build_path(environment.get("PATH", ""))
    return environment


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import notice_package  # noqa: E402  (local packaging helper, standard library only)

# Recipient-accessible license materials selected by urv.spec from this folder.
REQUIRED_THIRD_PARTY_LICENSES = (
    "README.txt",
    "Python/LICENSE.txt",
    "OpenSSL/LICENSE.txt",
    "SQLite/NOTICE.txt",
    "PyInstaller/COPYING.txt",
    "PyInstaller/hooks-contrib-LICENSE.txt",
    "Qt/LGPL-3.0-only.txt",
    "Qt/GPL-2.0-only.txt",
    "Qt/GPL-3.0-only.txt",
    "Qt/SOURCE-OFFER.md",
    "Qt/BUILD-AND-RELINK.md",
    "Qt/PySide6_Essentials/LicenseRef-Qt-Commercial.txt",
    "Qt/PySide6_Pdf/LicenseRef-Qt-Commercial.txt",
    "Qt/shiboken6/LicenseRef-Qt-Commercial.txt",
    "pypdfium2/LICENSES/BSD-3-Clause.txt",
    "pypdfium2/LICENSES/Apache-2.0.txt",
    "pypdfium2/LICENSES/CC-BY-4.0.txt",
    "pypdfium2/BUILD_LICENSES/pdfium.txt",
    "pypdf/LICENSE",
    "cryptography/LICENSE",
    "cryptography/LICENSE.APACHE",
    "cryptography/LICENSE.BSD",
    "cffi/LICENSE",
    "pycparser/LICENSE",
    "openpyxl/LICENCE.rst",
    "et_xmlfile/LICENCE.rst",
    "et_xmlfile/LICENCE.python",
    "et_xmlfile/AUTHORS.txt",
    "defusedxml/LICENSE",
    "olefile/olefile-0.47.dist-info/LICENSE.txt",
    "olefile/olefile/LICENSE.txt",
    "olefile/olefile/doc/License.html",
    "olefile/olefile/doc/License.md",
    "mtdxpdf/LICENSE",
    "mtdxpdf/fonts/README.md",
    "Qt/third-party/README.md",
    "Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md",
    "Qt/third-party/LGPL-OBLIGATIONS.md",
    "Qt/third-party/SHIPPED-INVENTORY.md",
    "Qt/third-party/components.json",
    "Qt/third-party/sboms/qtbase-6.12.0.cdx.json",
    "Qt/third-party/sboms/qtimageformats-6.12.0.cdx.json",
    "Qt/third-party/attribution/qtnetwork-psl-data.txt",
    "Qt/third-party/attribution/qtnetwork-libpsl.txt",
    "Qt/third-party/attribution/qtgui-libpng.txt",
    "Qt/third-party/attribution/qtgui-webgradients.txt",
    "Qt/third-party/attribution/qtgui-xsvg.txt",
    "Qt/third-party/attribution/qtpdf-anti-grain-geometry.txt",
    "Qt/third-party/attribution/qtpdf-libjpeg-turbo.txt",
    "Qt/third-party/attribution/qtpdf-libpng.txt",
    "Qt/third-party/attribution/qtpdf-little-cms.txt",
    "Qt/third-party/attribution/qtpdf-pdfium.txt",
    "Qt/third-party/attribution/additional-llvmpipe.txt",
    "mtdxpdf/sboms/dxpdf.cyclonedx.json",
    "mtdxpdf/third-party/README.md",
    "mtdxpdf/third-party/components.json",
    "mtdxpdf/third-party/skia/NOTICE.md",
    "mtdxpdf/third-party/skia/LICENSE.txt",
    "mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt",
    "cryptography/sboms/sbom.json",
    "cryptography/sboms/cryptography-rust.cyclonedx.json",
    "cryptography/third-party/README.md",
    "cryptography/third-party/components.json",
    "cryptography/third-party/openssl/LICENSE.txt",
    "cryptography/third-party/openssl/AUTHORS.md",
    "cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md",
    "cryptography/third-party/licenses/openssl-0.10.82/LICENSE-APACHE",
    "cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS",
    "Microsoft/MSVC-RUNTIME.md",
)

REQUIRED_LICENSE_RESOURCES = (
    "licenses/pypdfium2/pypdfium2-5.16.0.dist-info/licenses/licenses/bsd-3-clause.txt",
    "licenses/pypdfium2/pypdfium2-5.16.0.dist-info/licenses/licenses/apache-2.0.txt",
    "licenses/pypdfium2/pypdfium2-5.16.0.dist-info/licenses/licenses/cc-by-4.0.txt",
    "licenses/pypdfium2/pypdfium2-5.16.0.dist-info/licenses/build_licenses/pdfium.txt",
    "licenses/pypdf/pypdf-7.3.1.dist-info/licenses/license",
    "licenses/cryptography/cryptography-51.0.1.dist-info/licenses/license",
    "licenses/cryptography/cryptography-51.0.1.dist-info/licenses/license.apache",
    "licenses/cryptography/cryptography-51.0.1.dist-info/licenses/license.bsd",
    "licenses/cffi/cffi-2.1.1.dist-info/licenses/license",
    "licenses/pycparser/pycparser-3.12.dist-info/licenses/license",
    "licenses/defusedxml/defusedxml-0.7.1.dist-info/license",
    "licenses/mtdxpdf/mtdxpdf-0.4.0.dist-info/licenses/license",
    "licenses/mtdxpdf/dxpdf/fonts/licenses/readme.md",
)

REQUIRED_RESOURCES = (
    "assets/urv.ico", "config/ectd_v4_contexts.json",
    "docs/dms_profile_schema_1.0.json",
    "docs/dms_profile_mastercontrol_mock.json",
    "docs/dms_profile_vault_mock.json",
    "docs/dms_profile_zenqms_mock.json",
    "pyside6/qtcore.pyd", "pyside6/qtgui.pyd", "pyside6/qtwidgets.pyd",
    "pyside6/qtpdf.pyd", "pyside6/qtpdfwidgets.pyd",
    "pyside6/qt6core.dll", "pyside6/qt6gui.dll", "pyside6/qt6widgets.dll",
    "pyside6/qt6pdf.dll", "pyside6/qt6pdfwidgets.dll", "pyside6/qt6network.dll",
    "pyside6/plugins/platforms/qwindows.dll", "pyside6/plugins/imageformats/qico.dll",
    "pypdfium2_raw/pdfium.dll",
    "dxpdf/_native.pyd",
    "licenses/openpyxl/openpyxl-3.1.5.dist-info/licence.rst",
    "licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/licence.rst",
    "licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/licence.python",
    "licenses/et-xmlfile/et_xmlfile-2.0.0.dist-info/authors.txt",
    "licenses/olefile/olefile-0.47.dist-info/license.txt",
    "licenses/olefile/olefile/license.txt",
    *REQUIRED_LICENSE_RESOURCES,
    *("thirdpartylicenses/" + path.casefold() for path in REQUIRED_THIRD_PARTY_LICENSES),
)

REQUIRED_MODULES = (
    "worker_stdio", "ectd_v4", "spl_reader", "spl_viewer", "xport_reader",
    "dataset_summary", "dataset_ui", "excel_viewer", "record_links", "record_link_ui",
    "product_relevance", "product_relevance_ui", "application_summary", "application_snapshot",
    "submission_model", "reports", "report_export", "user_data_report", "user_data_report_ui",
    "combined_pdf", "combined_pdf_ui",
    "pdf_comparison", "pdf_comparison_ui", "pdf_form_fields", "estar", "leafy_assistant",
    "form_extractors", "form_extractors.base_extractor", "form_extractors.xfa_extractor",
    "form_extractors.xfa_template",
    "extracted_form_viewer",
    "openpyxl", "defusedxml", "olefile", "email_records",
    "pypdfium2", "pypdfium2.raw", "pypdfium2_raw",
    "container_records", "docx_renderer", "dxpdf", "dxpdf._paths", "sqlite3", "release_smoke",
    "published_output_check", "pypdf",
    "dms_connector", "universal_dms_connector", "dms_integration_ui",
)


def verify_executable(path: Path) -> None:
    import pefile
    from PyInstaller.archive.readers import CArchiveReader

    with pefile.PE(str(path)) as executable:
        if executable.OPTIONAL_HEADER.Subsystem != 2:
            raise ValueError("The executable is not a Windows GUI application.")
        resources = {
            entry.id for entry in executable.DIRECTORY_ENTRY_RESOURCE.entries
        } if hasattr(executable, "DIRECTORY_ENTRY_RESOURCE") else set()
        if not {3, 14}.issubset(resources):
            raise ValueError("The executable is missing its application icon.")
    archive = CArchiveReader(str(path))
    names = {name.replace("\\", "/").casefold() for name in archive.toc}
    unsourced_openssl = {item.casefold() for item in UNSOURCED_OPENSSL_DLLS}
    for name in names:
        if name.rsplit("/", 1)[-1] in unsourced_openssl:
            raise ValueError("Unsourced OpenSSL x64 DLL was bundled: " + name)
    if any(any(part.startswith(("pyreadstat", "_readstat")) for part in name.split("/"))
           for name in names):
        raise ValueError("Unexpected ReadStat component in the bundle.")
    modules = archive.open_embedded_archive("PYZ.pyz").toc
    if any(name.casefold().startswith(("pyreadstat", "_readstat")) for name in modules):
        raise ValueError("Unexpected ReadStat module in the Python archive.")
    for required in REQUIRED_RESOURCES:
        if required not in names:
            raise ValueError("Required bundled resource is missing: " + required)
    if not any(name.startswith("licenses/pypdfium2/") for name in names):
        raise ValueError("Required PDFium third-party license notices are missing.")
    module_names = {name.casefold() for name in modules}
    for required in REQUIRED_MODULES:
        if required.casefold() not in module_names:
            raise ValueError("Required bundled module is missing: " + required)
    if any(any(fragment in name for fragment in (
        "qt6qml", "qt6quick", "qt6webengine", "qt6virtualkeyboard", "qtwebengineprocess",
        "qtvirtualkeyboardplugin",
    )) for name in names):
        raise ValueError("Unexpected QML, Quick, WebEngine, or VirtualKeyboard library.")
    for name in names:
        if any(part in {"tests", "__pycache__"} or part.startswith("test_")
               for part in name.split("/")):
            raise ValueError("Test/development data was bundled: " + name)


def signature_status(path: Path) -> str:
    environment = dict(os.environ, URV_SIGNED_CANDIDATE=str(path))
    status = subprocess.check_output([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "$ErrorActionPreference='Stop'; "
        "(Get-AuthenticodeSignature -LiteralPath $env:URV_SIGNED_CANDIDATE).Status.ToString()",
    ], text=True, env=environment).strip()
    if not status:
        raise ValueError("Authenticode verification returned no status.")
    return status


def build(output_root: Path, allow_unsigned: bool) -> None:
    if os.name != "nt" or sys.version_info[:2] != (3, 15) or struct.calcsize("P") != 8:
        raise ValueError("The locked release build requires Windows x64 CPython 3.15.")
    output_root = output_root.resolve()
    executable = output_root / "dist" / "URV.exe"
    if executable.exists():
        raise FileExistsError("URV.exe already exists; archive it or choose a new --output-root.")
    metadata = output_root / "build" / "release"
    if metadata.exists():
        raise FileExistsError("Build metadata already exists; archive it or choose a new --output-root.")
    metadata.mkdir(parents=True)
    build_environment = build_process_environment()
    work = output_root / "build" / "pyinstaller"
    with tempfile.TemporaryDirectory(prefix="urv-build-") as directory:
        environment = Path(directory)
        python = environment / "Scripts" / "python.exe"
        venv.EnvBuilder(with_pip=True).create(environment)
        subprocess.run([
            str(python), "-m", "pip", "--disable-pip-version-check", "install",
            "--require-hashes", "--only-binary=:all:", "-r", str(ROOT / "requirements-build-win.lock"),
        ], cwd=ROOT, check=True, env=build_environment)
        subprocess.run([str(python), "-m", "pip", "check"], cwd=ROOT, check=True, env=build_environment)
        subprocess.run([str(python), str(ROOT / "validate_code.py")], cwd=ROOT, check=True, env=build_environment)
        subprocess.run([
            str(python), "-m", "PyInstaller", "--clean", "--noconfirm",
            "--distpath", str(executable.parent), "--workpath", str(work), str(ROOT / "urv.spec"),
        ], cwd=ROOT, check=True, env=build_environment)
        packages = subprocess.check_output(
            [str(python), "-m", "pip", "--disable-pip-version-check", "list", "--format=json"],
            cwd=ROOT, text=True, encoding="utf-8", env=build_environment,
        )
        (metadata / "components.json").write_text(
            json.dumps(json.loads(packages), indent=2), encoding="utf-8",
        )
        shutil.copyfile(work / "urv" / "bundled-resources.json", metadata / "bundled-resources.json")
        # Inspect without executing an unsigned artifact or changing Application Control.
        subprocess.run([
            str(python), str(Path(__file__)), "--verify-executable", str(executable),
        ], cwd=ROOT, check=True, env=build_environment)
    with executable.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    (metadata / "URV.exe.sha256").write_text(digest + "  URV.exe\n", encoding="ascii")
    signature = signature_status(executable)
    (metadata / "signature-status.txt").write_text(signature + "\n", encoding="utf-8")
    notice_root = executable.parent / "THIRD-PARTY-NOTICES"
    notice_summary = notice_package.assemble_notice_package(
        notice_root,
        source_third_party=ROOT / "ThirdPartyLicenses",
        runtime_lock=ROOT / "requirements-win.lock",
        metadata_components=metadata / "components.json",
        project_root=ROOT,
    )
    notice_package.verify_notice_package(
        notice_root,
        source_third_party=ROOT / "ThirdPartyLicenses",
        runtime_lock=ROOT / "requirements-win.lock",
        metadata_components=metadata / "components.json",
        project_root=ROOT,
    )
    print("Notices: {} ({} components, {} files)".format(
        notice_root, notice_summary["components"], notice_summary["files"]))
    if signature != "Valid":
        if not allow_unsigned:
            raise ValueError(
                "Candidate built, but release is BLOCKED: sign and timestamp dist\\URV.exe "
                "with an authorized certificate and reverify it. "
                "--allow-unsigned-candidate is for evaluation builds only."
            )
        print("WARNING: unsigned evaluation candidate only; not approved for production.")
    print("Built: " + str(executable))
    print("Inventory: " + str(metadata))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    parser.add_argument("--allow-unsigned-candidate", action="store_true")
    parser.add_argument("--verify-executable", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--verify-notice-package", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.verify_notice_package is not None:
            source = ROOT / "ThirdPartyLicenses"
            result = notice_package.verify_notice_package(
                args.verify_notice_package,
                source_third_party=source if source.is_dir() else None,
                runtime_lock=ROOT / "requirements-win.lock",
                project_root=ROOT,
            )
            print(json.dumps(result, indent=2))
        elif args.verify_executable is not None:
            verify_executable(args.verify_executable)
        else:
            build(args.output_root, args.allow_unsigned_candidate)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("Release build failed: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
