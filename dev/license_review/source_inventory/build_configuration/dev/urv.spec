# Windows x64, CPython 3.15; use build_release.bat for the locked environment.
import json
from importlib.metadata import distribution
from pathlib import Path

from PyInstaller.config import CONF

root = Path(SPECPATH)
icon = root / "assets" / "urv.ico"
if not icon.is_file():
    raise SystemExit("Missing assets\\urv.ico. Run python packaging\\generate_icon.py.")

datas = []
resource_types = {
    ".ico", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".bmp",
    ".ttf", ".otf", ".woff", ".woff2", ".pdf",
    ".qss", ".ui", ".qm", ".rcc", ".html", ".htm", ".css",
    ".txt", ".xml", ".xsl", ".xslt", ".xsd", ".json", ".ini",
    ".yaml", ".yml", ".toml", ".csv", ".j2", ".jinja2", ".xlsx", ".docx",
}
for directory in ("assets", "templates", "config"):
    folder = root / directory
    if not folder.exists():
        continue
    if folder.is_symlink() or folder.resolve().parent != root.resolve():
        raise SystemExit("Bundled resource directories must be inside the project.")
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(root)
        if any(part.startswith((".", "test_")) or part in {"__pycache__", "tests"} for part in relative.parts):
            continue
        if path.is_file() and path.suffix.casefold() in resource_types:
            if not path.resolve().is_relative_to(folder.resolve()):
                raise SystemExit("Bundled resources must not link outside their resource directory.")
            datas.append((str(path), str(relative.parent)))

for filename in (
    "DMS_PROFILE_SCHEMA_1.0.json",
    "DMS_PROFILE_MASTERCONTROL_MOCK.json",
    "DMS_PROFILE_VAULT_MOCK.json",
    "DMS_PROFILE_ZENQMS_MOCK.json",
):
    source = root / "docs" / filename
    if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
        raise SystemExit("Missing or unsafe approved DMS resource: docs\\" + filename)
    datas.append((str(source), "docs"))

third_party_root = root / "ThirdPartyLicenses"
if (
    not third_party_root.is_dir()
    or third_party_root.is_symlink()
    or not third_party_root.resolve().is_relative_to(root.resolve())
):
    raise SystemExit("Missing or unsafe ThirdPartyLicenses directory.")
third_party_count = 0
for path in sorted(third_party_root.rglob("*")):
    relative = path.relative_to(third_party_root)
    if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
        continue
    if path.name == "_Tracker.xlsx" or path.name.startswith("~$"):
        continue
    if not path.is_file():
        continue
    if not path.resolve().is_relative_to(third_party_root.resolve()):
        raise SystemExit("Bundled license materials must not link outside ThirdPartyLicenses.")
    datas.append((str(path), str(Path("ThirdPartyLicenses") / relative.parent)))
    third_party_count += 1
if third_party_count == 0 or not (third_party_root / "README.txt").is_file():
    raise SystemExit("ThirdPartyLicenses must contain recipient-facing license materials.")

license_destinations = set()
for package in (
    "PySide6_Essentials", "PySide6_Pdf", "shiboken6", "pypdfium2",
    "pypdf", "cryptography", "cffi", "pycparser",
    "openpyxl", "et-xmlfile", "defusedxml", "olefile", "mtdxpdf",
):
    installed = distribution(package)
    files = installed.files
    if files is None:
        raise SystemExit("Missing installed file inventory for " + package)

    declared = {
        value.replace("\\", "/").casefold()
        for value in installed.metadata.get_all("License-File", [])
    }
    found = set()
    for path in files:
        parts = path.parts
        dist_index = next(
            (i for i, part in enumerate(parts)
             if part.casefold().endswith(".dist-info")),
            None,
        )
        candidates = set()
        if dist_index is not None:
            relative = "/".join(parts[dist_index + 1:]).casefold()
            candidates.add(relative)
            if relative.startswith("licenses/"):
                candidates.add(relative[len("licenses/"):])

        matches = declared & candidates
        selected = (
            bool(matches)
            or any(
                part.casefold() in {"license", "licenses", "licence", "licences"}
                for part in parts
            )
            or path.name.casefold().startswith(
                ("license", "licence", "copying", "notice")
            )
        )
        if not selected:
            continue
        if path.is_absolute() or ".." in parts:
            raise SystemExit("Unsafe license path: " + str(path))

        source = Path(installed.locate_file(path))
        if not source.is_file():
            raise SystemExit("Missing license file: " + str(source))

        destination = Path("licenses") / package / Path(*parts)
        key = str(destination).casefold()
        if key in license_destinations:
            raise SystemExit("Duplicate license destination: " + str(destination))
        license_destinations.add(key)

        datas.append((str(source), str(destination.parent)))
        found.update(matches)

    missing = declared - found
    if missing:
        raise SystemExit(
            "Missing declared license files for "
            + package + ": " + ", ".join(sorted(missing))
        )

a = Analysis(
    [str(root / "desktop_app.py")],
    pathex=[str(root)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "worker_stdio", "docx_renderer", "dxpdf", "dxpdf._paths", "dxpdf._native",
        "pypdfium2.raw", "pypdfium2_raw",
    ],
    hookspath=[],
    runtime_hooks=[str(root / "packaging" / "rthook_worker_stdio.py")],
    excludes=[
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick", "PySide6.QtVirtualKeyboard",
        "PySide6.QtTest", "PyQt5", "PyQt6", "PySide2",
        "tkinter", "IPython", "matplotlib", "pandas", "scipy",
        "pyreadstat", "numpy", "narwhals",
        "pytest", "_pytest", "unittest", "doctest", "test",
        "pip", "setuptools", "wheel", "PyInstaller",
    ] + [path.stem for path in root.glob("test_*.py")],
)
# The optional keyboard plugin pulls excluded QML and Quick DLLs through Qt hooks.
excluded_qt_binaries = {
    "qtvirtualkeyboardplugin.dll", "qt6virtualkeyboard.dll", "qt6quick.dll",
    "qt6qml.dll", "qt6qmlmeta.dll", "qt6qmlmodels.dll", "qt6qmlworkerscript.dll",
}
a.binaries = [
    entry for entry in a.binaries
    if Path(entry[0]).name.casefold() not in excluded_qt_binaries
]
unexpected_openssl = {"libcrypto-3-x64.dll", "libssl-3-x64.dll"}
for name, source, kind in a.binaries:
    if Path(name).name.casefold() in unexpected_openssl:
        raise SystemExit(
            "Unexpected unbundled OpenSSL x64 DLL in bundle: " + name + " from " + source
        )
for entries in (a.pure, a.binaries, a.datas):
    for name, source, kind in entries:
        parts = name.replace("\\", "/").split("/")
        if any(part.casefold().startswith(("pyreadstat", "_readstat")) for part in parts):
            raise SystemExit("Unexpected ReadStat component in the bundle: " + name)
        if any(part in {"tests", "__pycache__"} or part.startswith("test_") for part in parts):
            raise SystemExit("Unexpected test/development file in the bundle: " + name)

inventory = {
    "resources": [str(Path(destination) / Path(source).name) for source, destination in datas],
    "binaries": [name for name, source, kind in a.binaries],
    "data": [name for name, source, kind in a.datas],
    "modules": [name for name, source, kind in a.pure],
}
Path(CONF["workpath"], "bundled-resources.json").write_text(
    json.dumps(inventory, indent=2), encoding="utf-8",
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="URV", icon=str(icon), version=str(root / "packaging" / "version_info.txt"),
    debug=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
    uac_admin=False,
)
