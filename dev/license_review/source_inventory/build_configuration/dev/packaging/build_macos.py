"""Build a dependency-locked macOS development bundle, not a production release."""

import argparse
import json
import platform
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import venv


ROOT = Path(__file__).resolve().parent.parent
REQUIRED_MODULES = (
    "worker_stdio", "docx_renderer", "dxpdf", "dxpdf._paths", "dxpdf._native",
    "ectd_v4", "spl_reader", "spl_viewer", "xport_reader", "dataset_summary",
    "dataset_ui", "excel_viewer", "record_links", "record_link_ui",
    "product_relevance", "product_relevance_ui", "application_summary", "application_snapshot",
    "submission_model", "reports", "report_export", "user_data_report",
    "user_data_report_ui", "combined_pdf", "combined_pdf_ui", "pdf_comparison",
    "pdf_comparison_ui", "pdf_form_fields", "estar", "leafy_assistant", "form_extractors",
    "form_extractors.base_extractor", "form_extractors.xfa_extractor",
    "form_extractors.xfa_template", "extracted_form_viewer", "openpyxl",
    "defusedxml", "olefile", "email_records", "container_records",
    "pypdfium2", "pypdfium2.raw", "pypdfium2_raw",
    "sqlite3", "release_smoke", "published_output_check", "pypdf",
    "dms_connector", "universal_dms_connector", "dms_integration_ui",
)
REQUIRED_DMS_RESOURCES = (
    "docs/DMS_PROFILE_SCHEMA_1.0.json",
    "docs/DMS_PROFILE_MASTERCONTROL_MOCK.json",
    "docs/DMS_PROFILE_VAULT_MOCK.json",
    "docs/DMS_PROFILE_ZENQMS_MOCK.json",
)
REQUIRED_PACKAGES = (
    "pyside6_essentials", "pyside6_pdf", "shiboken6", "pypdfium2",
    "openpyxl", "et-xmlfile", "defusedxml", "olefile", "mtdxpdf",
)
# TODO: Resolve Qt licensing validation before any public distribution.
PROTOTYPE_QT_LICENSE_EXCEPTIONS = frozenset(("pyside6_essentials", "pyside6_pdf", "shiboken6"))


def verify_inventory(inventory: dict, *, prototype_qt_license_exception: bool = False) -> None:
    if prototype_qt_license_exception and sys.platform != "darwin":
        raise ValueError("The Qt license exception is limited to macOS prototype builds.")
    resources = {name.replace("\\", "/").casefold() for name in inventory["resources"]}
    modules = {name.casefold() for name in inventory["modules"]}
    binaries = {name.replace("\\", "/").casefold() for name in inventory["binaries"]}
    for required in (
        "assets/urv.ico", "config/ectd_v4_contexts.json", *REQUIRED_DMS_RESOURCES,
    ):
        if required.casefold() not in resources:
            raise ValueError("Required bundled resource is missing: " + required)
    for required in REQUIRED_MODULES:
        # Native Python modules are reported as binaries by PyInstaller.
        if required not in modules and not any(
                name.startswith(required.replace(".", "/") + ".") for name in binaries):
            raise ValueError("Required bundled module is missing: " + required)
    for package in REQUIRED_PACKAGES:
        if not any(name.startswith("licenses/" + package + "/") for name in resources):
            if prototype_qt_license_exception and package in PROTOTYPE_QT_LICENSE_EXCEPTIONS:
                continue
            raise ValueError("Required license collection is missing: " + package)
    if not any(name.endswith("/platforms/libqcocoa.dylib") for name in binaries):
        raise ValueError("The Qt Cocoa platform plugin is missing.")
    for fragment in (
        "pyside6/qtcore.", "pyside6/qtgui.", "pyside6/qtwidgets.",
        "pyside6/qtpdf.", "pyside6/qtpdfwidgets.",
        "dxpdf/_native",
        "pypdfium2_raw/libpdfium.dylib",
    ):
        if not any(fragment in name for name in binaries):
            raise ValueError("Required native component is missing: " + fragment)


def build(output_root: Path) -> None:
    if sys.platform != "darwin" or sys.version_info[:2] != (3, 15) or struct.calcsize("P") != 8:
        raise ValueError("The development build requires macOS and 64-bit CPython 3.15.")
    architecture = platform.machine().lower()
    if architecture not in {"arm64", "x86_64"}:
        raise ValueError("Unsupported macOS architecture: " + architecture)
    print(
        "\n*** WARNING: INTERNAL macOS PROTOTYPE ONLY - DO NOT DISTRIBUTE ***\n"
        "Temporary exception: Qt license inventory checks are bypassed for "
        "PySide6_Essentials, PySide6_Pdf and shiboken6 when missing.\n"
        "Licensing review remains unresolved and is required before public distribution.\n",
        file=sys.stderr, flush=True,
    )
    output_root = output_root.resolve()
    dist = output_root / "dist"
    work = output_root / "build" / "pyinstaller"
    metadata = output_root / "build" / "macos-development"
    for path in (dist / "URV.app", dist / "URV", work, metadata):
        if path.exists() or path.is_symlink():
            raise FileExistsError("Build output already exists: " + str(path))
    metadata.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="urv-macos-build-") as directory:
        environment = Path(directory)
        python = environment / "bin" / "python"
        venv.EnvBuilder(with_pip=True).create(environment)
        subprocess.run([
            str(python), "-m", "pip", "--disable-pip-version-check", "install",
            "--require-hashes", "--only-binary=:all:", "-r", str(ROOT / "requirements-build-macos.lock"),
        ], cwd=ROOT, check=True)
        subprocess.run([str(python), "-m", "pip", "check"], cwd=ROOT, check=True)
        subprocess.run([str(python), str(ROOT / "validate_code.py")], cwd=ROOT, check=True)
        subprocess.run([
            str(python), "-m", "PyInstaller", "--clean",
            "--distpath", str(dist), "--workpath", str(work), str(ROOT / "urv_macos.spec"),
        ], cwd=ROOT, check=True)
        packages = subprocess.check_output(
            [str(python), "-m", "pip", "--disable-pip-version-check", "list", "--format=json"],
            cwd=ROOT, text=True, encoding="utf-8",
        )
    inventory_path = work / "urv_macos" / "bundled-resources.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    verify_inventory(inventory, prototype_qt_license_exception=True)
    app = dist / "URV.app"
    for path in (app / "Contents" / "MacOS" / "URV", app / "Contents" / "Info.plist",
                 app / "Contents" / "Resources" / "assets" / "urv.ico",
                 app / "Contents" / "Resources" / "config" / "ectd_v4_contexts.json",
                 *(app / "Contents" / "Resources" / Path(resource) for resource in REQUIRED_DMS_RESOURCES)):
        if not path.is_file():
            raise ValueError("Required app bundle file is missing: " + str(path))
    (metadata / "components.json").write_text(json.dumps(json.loads(packages), indent=2), encoding="utf-8")
    (metadata / "architecture.txt").write_text(architecture + "\n", encoding="ascii")
    shutil.copyfile(inventory_path, metadata / "bundled-resources.json")
    print("Development-only bundle (not a signed/notarized release): " + str(app))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT / "build" / "macos-candidate")
    args = parser.parse_args()
    try:
        build(args.output_root)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print("macOS development build failed: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
