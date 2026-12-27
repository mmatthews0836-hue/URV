import importlib.util
import io
import json
from collections import namedtuple
from contextlib import redirect_stderr
from email.message import Message
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import desktop_app
from PySide6.QtCore import QSettings


ROOT = Path(__file__).parent
spec = importlib.util.spec_from_file_location("build_macos", ROOT / "packaging" / "build_macos.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def inventory():
    return {
        "resources": [
            "assets/urv.ico", "config/ectd_v4_contexts.json",
            *builder.REQUIRED_DMS_RESOURCES,
        ] + [
            "licenses/" + package + "/LICENSE" for package in builder.REQUIRED_PACKAGES
        ],
        "modules": list(builder.REQUIRED_MODULES),
        "binaries": [
            "PySide6/Qt/plugins/platforms/libqcocoa.dylib",
            "PySide6/QtCore.abi3.so", "PySide6/QtGui.abi3.so",
            "PySide6/QtWidgets.abi3.so",
            "PySide6/QtPdf.abi3.so", "PySide6/QtPdfWidgets.abi3.so",
            "pypdfium2_raw/libpdfium.dylib",
            "dxpdf/_native.abi3.so",
        ],
    }


class MacBuildTests(unittest.TestCase):
    def test_spec_creates_onedir_bundle_with_required_resources_and_worker_hook(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            (root / "config").mkdir()
            (root / "docs").mkdir()
            (root / "assets" / "urv.ico").touch()
            (root / "config" / "ectd_v4_contexts.json").touch()
            for resource in builder.REQUIRED_DMS_RESOURCES:
                (root / resource).touch()
            captured = {}

            def analysis(scripts, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(pure=[], binaries=[], datas=[], scripts=scripts)

            def bundle(*args, **kwargs):
                captured["bundle"] = kwargs
                return None

            context = {
                "SPECPATH": str(root), "Analysis": analysis, "PYZ": lambda entries: entries,
                "EXE": lambda *args, **kwargs: None, "COLLECT": lambda *args, **kwargs: None,
                "BUNDLE": bundle,
            }
            config = SimpleNamespace(CONF={"workpath": str(root)})
            empty = SimpleNamespace(files=[], metadata=Message())
            with patch.dict(sys.modules, {"PyInstaller.config": config}), \
                 patch("importlib.metadata.distribution", return_value=empty):
                source = (ROOT / "urv_macos.spec").read_text(encoding="utf-8")
                exec(compile(source, "urv_macos.spec", "exec"), context)
            self.assertEqual(captured["bundle"]["name"], "URV.app")
            self.assertIn(str(root / "packaging" / "rthook_worker_stdio.py"), captured["runtime_hooks"])
            self.assertIn((str(root / "config" / "ectd_v4_contexts.json"), "config"), captured["datas"])
            for resource in builder.REQUIRED_DMS_RESOURCES:
                self.assertIn((str(root / resource), "docs"), captured["datas"])
            self.assertTrue((root / "bundled-resources.json").is_file())

    def test_spec_still_rejects_missing_declared_qt_license(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            (root / "docs").mkdir()
            (root / "assets" / "urv.ico").touch()
            for resource in builder.REQUIRED_DMS_RESOURCES:
                (root / resource).touch()
            metadata = Message()
            metadata.add_header("License-File", "LICENSE")
            package = SimpleNamespace(files=[], metadata=metadata)
            config = SimpleNamespace(CONF={"workpath": str(root)})
            source = (ROOT / "urv_macos.spec").read_text(encoding="utf-8")
            with patch.dict(sys.modules, {"PyInstaller.config": config}), \
                 patch("importlib.metadata.distribution", return_value=package), \
                 self.assertRaisesRegex(SystemExit, "Missing declared license files"):
                exec(compile(source, "urv_macos.spec", "exec"), {"SPECPATH": str(root)})

    def test_inventory_requires_resources_modules_licenses_and_native_plugins(self):
        complete = inventory()
        builder.verify_inventory(complete)
        for key, index in (("resources", 0), ("resources", 2), ("modules", 0), ("binaries", 0)):
            with self.subTest(key=key, index=index):
                broken = {name: list(entries) for name, entries in complete.items()}
                broken[key].pop(index)
                with self.assertRaises(ValueError):
                    builder.verify_inventory(broken)

    def test_prototype_exception_is_macos_only_and_preserves_other_checks(self):
        complete = inventory()
        missing_qt = {
            **complete,
            "resources": [
                name for name in complete["resources"]
                if not any(name.startswith("licenses/" + package + "/")
                           for package in builder.PROTOTYPE_QT_LICENSE_EXCEPTIONS)
            ],
        }
        with patch.object(builder.sys, "platform", "darwin"):
            with self.assertRaisesRegex(ValueError, "Required license collection"):
                builder.verify_inventory(missing_qt)
            builder.verify_inventory(missing_qt, prototype_qt_license_exception=True)
            for key, entry in (
                ("resources", "licenses/pypdfium2/LICENSE"),
                ("resources", "config/ectd_v4_contexts.json"),
                ("modules", "worker_stdio"),
                ("binaries", "PySide6/Qt/plugins/platforms/libqcocoa.dylib"),
                ("binaries", "pypdfium2_raw/libpdfium.dylib"),
            ):
                with self.subTest(entry=entry):
                    broken = {name: list(entries) for name, entries in missing_qt.items()}
                    broken[key].remove(entry)
                    with self.assertRaises(ValueError):
                        builder.verify_inventory(broken, prototype_qt_license_exception=True)
        with patch.object(builder.sys, "platform", "win32"), self.assertRaisesRegex(ValueError, "limited to macOS"):
            builder.verify_inventory(missing_qt, prototype_qt_license_exception=True)

    def test_build_warns_and_applies_prototype_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "candidate"
            work = output / "build" / "pyinstaller" / "urv_macos"
            app = output / "dist" / "URV.app" / "Contents"
            sample = inventory()
            sample["resources"] = [
                name for name in sample["resources"]
                if not any(name.startswith("licenses/" + package + "/")
                           for package in builder.PROTOTYPE_QT_LICENSE_EXCEPTIONS)
            ]

            commands = []

            def run(command, **kwargs):
                commands.append([str(part) for part in command])
                if "PyInstaller" in command:
                    work.mkdir(parents=True)
                    (work / "bundled-resources.json").write_text(json.dumps(sample), encoding="utf-8")
                    for relative in (
                        "MacOS/URV", "Info.plist", "Resources/assets/urv.ico",
                               "Resources/config/ectd_v4_contexts.json",
                               *("Resources/" + resource for resource in builder.REQUIRED_DMS_RESOURCES),
                    ):
                        path = app / relative
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.touch()

            version = namedtuple("Version", "major minor micro releaselevel serial")(3, 15, 0, "final", 0)
            warning = io.StringIO()
            with patch.object(builder.sys, "platform", "darwin"), \
                 patch.object(builder.sys, "version_info", version), \
                 patch.object(builder.platform, "machine", return_value="arm64"), \
                 patch.object(builder.venv, "EnvBuilder"), \
                 patch.object(builder.subprocess, "run", side_effect=run), \
                 patch.object(builder.subprocess, "check_output", return_value="[]"), \
                 redirect_stderr(warning):
                builder.build(output)
            self.assertIn("INTERNAL macOS PROTOTYPE ONLY - DO NOT DISTRIBUTE", warning.getvalue())
            self.assertIn("Licensing review remains unresolved", warning.getvalue())
            self.assertTrue((output / "build" / "macos-development" / "bundled-resources.json").is_file())
            validate_index = next(
                index for index, command in enumerate(commands)
                if any(part.endswith("validate_code.py") for part in command)
            )
            pyinstaller_index = next(
                index for index, command in enumerate(commands) if "PyInstaller" in command
            )
            self.assertLess(validate_index, pyinstaller_index)

    def test_non_macos_build_fails_before_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            with patch.object(builder.sys, "platform", "win32"), self.assertRaises(ValueError):
                builder.build(output)
            self.assertFalse(output.exists())

    def test_finder_and_explorer_reveal_preserve_argument_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory) / "file with spaces.pdf"
            document.touch()
            window = SimpleNamespace(_get_document_for_item=lambda item: (None, None, document))
            for platform, program, arguments in (
                ("darwin", "/usr/bin/open", ["-R", str(document)]),
                ("win32", "explorer.exe", ["/select,", str(document)]),
            ):
                with self.subTest(platform=platform), patch.object(desktop_app.sys, "platform", platform), \
                     patch.object(desktop_app, "QProcess") as process:
                    process.startDetached.return_value = (True, 123)
                    desktop_app.EctdWindow._reveal_document_in_explorer(window, object())
                    process.startDetached.assert_called_once_with(program, arguments)

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS native settings")
    def test_native_qsettings_persist_in_a_separate_process(self):
        import subprocess

        organization = "URV Test " + uuid4().hex
        app = "Settings Test"
        settings = QSettings(organization, app)
        settings.setFallbacksEnabled(False)
        try:
            settings.setValue("viewer/bookmarks_width", 243)
            settings.sync()
            self.assertEqual(settings.status(), QSettings.Status.NoError)
            code = (
                "import sys; from PySide6.QtCore import QSettings; "
                "s=QSettings(sys.argv[1], sys.argv[2]); s.setFallbacksEnabled(False); "
                "print(s.value('viewer/bookmarks_width'))"
            )
            result = subprocess.run(
                [sys.executable, "-c", code, organization, app],
                capture_output=True, text=True, timeout=30, check=True,
            )
            self.assertEqual(result.stdout.strip(), "243")
        finally:
            settings.clear()
            settings.sync()


if __name__ == "__main__":
    unittest.main()
