import hashlib
import importlib.util
import io
import json
import os
import shutil
from email.message import Message
from importlib.metadata import PackagePath
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from worker_stdio import configure_windowed_stdio


ROOT = Path(__file__).resolve().parent
HAS_PYINSTALLER = importlib.util.find_spec("PyInstaller") is not None
HAS_PEFILE = importlib.util.find_spec("pefile") is not None
HAS_WINDOWS_BUILD_TOOLS = HAS_PYINSTALLER and HAS_PEFILE


def run_spec_with_distributions(root, distributions):
    (root / "assets").mkdir(exist_ok=True)
    (root / "assets" / "urv.ico").touch()
    (root / "docs").mkdir(exist_ok=True)
    (root / "ThirdPartyLicenses").mkdir(exist_ok=True)
    if not (root / "ThirdPartyLicenses" / "README.txt").exists():
        (root / "ThirdPartyLicenses" / "README.txt").write_text("fixture", encoding="utf-8")
    for filename in (
        "DMS_PROFILE_SCHEMA_1.0.json",
        "DMS_PROFILE_MASTERCONTROL_MOCK.json",
        "DMS_PROFILE_VAULT_MOCK.json",
        "DMS_PROFILE_ZENQMS_MOCK.json",
    ):
        (root / "docs" / filename).write_text("fixture", encoding="utf-8")
    captured = {}

    def analysis(scripts, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            pure=[], binaries=[], datas=[], scripts=scripts,
        )

    empty = SimpleNamespace(files=[], metadata=Message())
    environment = dict(
        SPECPATH=str(root), Analysis=analysis, PYZ=lambda value: value,
        EXE=lambda *args, **kwargs: None,
    )
    config = SimpleNamespace(CONF={"workpath": str(root)})
    with patch.dict(sys.modules, {"PyInstaller.config": config}), \
         patch("importlib.metadata.distribution", side_effect=lambda name: distributions.get(name, empty)):
        exec(compile((ROOT / "urv.spec").read_text(), "urv.spec", "exec"), environment)
    return captured["datas"]


class ReleaseBuildTests(unittest.TestCase):
    def test_version_constants_and_windows_metadata_are_consistent(self):
        import ast

        def module_version(path):
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "URV_VERSION"
                    for target in node.targets
                ):
                    return ast.literal_eval(node.value)
            self.fail("URV_VERSION is missing from " + path)

        display_version = module_version("desktop_app.py")
        self.assertEqual(display_version, "0.5")
        self.assertEqual(module_version("combined_pdf.py"), display_version)
        metadata = ast.parse((ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8"))
        root_call = metadata.body[0].value
        fixed = next(keyword.value for keyword in root_call.keywords if keyword.arg == "ffi")
        fixed_values = {
            keyword.arg: ast.literal_eval(keyword.value) for keyword in fixed.keywords
        }
        self.assertEqual(fixed_values["filevers"], (0, 5, 0, 0))
        self.assertEqual(fixed_values["prodvers"], (0, 5, 0, 0))
        string_values = {}
        for node in ast.walk(root_call):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "StringStruct":
                string_values[ast.literal_eval(node.args[0])] = ast.literal_eval(node.args[1])
        self.assertEqual(string_values["FileVersion"], "0.5.0")
        self.assertEqual(string_values["ProductVersion"], "0.5.0")
        version_parts = (display_version.split(".") + ["0", "0"])[:3]
        self.assertEqual(version_parts[0], str(fixed_values["filevers"][0]))
        self.assertEqual(version_parts[1], str(fixed_values["filevers"][1]))
        self.assertEqual(version_parts[2], str(fixed_values["filevers"][2]))

    @unittest.skipUnless(HAS_PYINSTALLER, "PyInstaller build dependency is not installed")
    def test_windows_version_resource_matches_release_metadata(self):
        from PyInstaller.utils.win32.versioninfo import load_version_info_from_text_file

        info = load_version_info_from_text_file(str(ROOT / "packaging" / "version_info.txt"))
        self.assertEqual((info.ffi.fileVersionMS, info.ffi.fileVersionLS), (5, 0))
        self.assertEqual((info.ffi.productVersionMS, info.ffi.productVersionLS), (5, 0))
        values = {entry.name: entry.val for entry in info.kids[0].kids[0].kids}
        self.assertEqual({name: values[name] for name in (
            "CompanyName", "ProductName", "FileDescription", "ProductVersion",
            "FileVersion", "LegalCopyright",
        )}, {
            "CompanyName": "Michael Matthews",
            "ProductName": "Unified Regulatory Viewer",
            "FileDescription": "Unified Regulatory Viewer (URV)",
            "ProductVersion": "0.5.0",
            "FileVersion": "0.5.0",
            "LegalCopyright": "Copyright © 2026 Michael Matthews",
        })

    def test_build_environment_removes_paths_with_unsourced_openssl_x64_dlls(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            clean = root / "clean"
            clean.mkdir()
            crypto = root / "crypto"
            crypto.mkdir()
            (crypto / "libcrypto-3-x64.dll").write_bytes(b"fixture")
            ssl = root / "ssl"
            ssl.mkdir()
            (ssl / "libssl-3-x64.dll").write_bytes(b"fixture")
            path_text = os.pathsep.join([str(crypto), str(clean), str(ssl)])
            self.assertEqual(builder.sanitized_build_path(path_text), str(clean))

    def test_windowed_spec_is_onefile_and_bundles_only_designated_resources(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for folder in ("assets", "config", "config/nested", "templates", "docs", "assets/tests", "ThirdPartyLicenses"):
                (root / folder).mkdir(parents=True, exist_ok=True)
            for resource in (
                "ThirdPartyLicenses/README.txt",
                "assets/urv.ico", "assets/urv.svg", "config/defaults.json", "config/nested/example.json",
                "templates/report.html", "docs/private.txt", "assets/tests/test.txt",
                "docs/DMS_PROFILE_SCHEMA_1.0.json",
                "docs/DMS_PROFILE_MASTERCONTROL_MOCK.json",
                "docs/DMS_PROFILE_VAULT_MOCK.json",
                "docs/DMS_PROFILE_ZENQMS_MOCK.json",
                "config/.env", "assets/test_fixture.txt", "config/development.py",
            ):
                (root / resource).write_text("fixture", encoding="utf-8")
            (root / "test_release_build.py").touch()
            captured = {}

            def analysis(scripts, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    pure=[], binaries=[
                        ("PySide6/Qt6Core.dll", "library", "BINARY"),
                        ("PySide6/Qt6Qml.dll", "library", "BINARY"),
                        ("PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll", "plugin", "BINARY"),
                    ],
                    datas=[(str(Path(dest) / Path(src).name), src, "DATA")
                           for src, dest in kwargs["datas"]],
                    scripts=scripts,
                )

            def executable(*args, **kwargs):
                captured["exe"] = kwargs
                captured["exe_args"] = args

            environment = dict(
                SPECPATH=str(root), Analysis=analysis, PYZ=lambda value: value, EXE=executable,
            )
            config = SimpleNamespace(CONF={"workpath": str(root)})
            with patch.dict(sys.modules, {"PyInstaller.config": config}), \
                 patch("importlib.metadata.distribution", return_value=SimpleNamespace(files=[], metadata=Message())):
                exec(compile((ROOT / "urv.spec").read_text(), "urv.spec", "exec"), environment)
            self.assertFalse(captured["exe"]["console"])
            self.assertFalse(captured["exe"]["disable_windowed_traceback"])
            self.assertFalse(captured["exe"]["upx"])
            self.assertNotIn("exclude_binaries", captured["exe"])
            self.assertNotIn("COLLECT", environment)
            self.assertTrue(captured["exe_args"][2])
            self.assertEqual(
                captured["exe_args"][2], [("PySide6/Qt6Core.dll", "library", "BINARY")]
            )
            self.assertTrue(captured["exe_args"][3])
            self.assertEqual(Path(captured["exe"]["icon"]), root / "assets" / "urv.ico")
            self.assertEqual(
                Path(captured["exe"]["version"]), root / "packaging" / "version_info.txt"
            )
            self.assertEqual(
                {str(Path(source).relative_to(root)) for source, _ in captured["datas"]},
                {str(Path(item)) for item in (
                    "assets/urv.ico", "assets/urv.svg", "config/defaults.json",
                    "config/nested/example.json", "templates/report.html",
                    "docs/DMS_PROFILE_SCHEMA_1.0.json",
                    "docs/DMS_PROFILE_MASTERCONTROL_MOCK.json",
                    "docs/DMS_PROFILE_VAULT_MOCK.json",
                    "docs/DMS_PROFILE_ZENQMS_MOCK.json",
                    "ThirdPartyLicenses/README.txt",
                )},
            )
            self.assertIn("test_release_build", captured["excludes"])
            self.assertIn("PySide6.QtWebEngineCore", captured["excludes"])
            self.assertIn("pyreadstat", captured["excludes"])
            self.assertIn("numpy", captured["excludes"])
            self.assertIn("narwhals", captured["excludes"])
            self.assertIn("worker_stdio", captured["hiddenimports"])
            self.assertEqual(len(captured["runtime_hooks"]), 1)
            self.assertTrue((root / "bundled-resources.json").is_file())

    def test_license_collection_preserves_spelling_metadata_and_distinct_paths(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            site = root / "site"
            paths = [
                "example-1.dist-info/LICENCE",
                "example-1.dist-info/LICENCE.rst",
                "example-1.dist-info/LICENCE.txt",
                "example-1.dist-info/AUTHORS.txt",
                "example-1.dist-info/licenses/DECLARED.md",
                "example/licences/terms.md",
                "example-1.dist-info/LICENSE.txt",
                "example/LICENSE.txt",
                "example/ignored.txt",
            ]
            for path in paths:
                file = site.joinpath(*PackagePath(path).parts)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(path, encoding="utf-8")
            metadata = Message()
            metadata.add_header("License-File", "AUTHORS.txt")
            metadata.add_header("License-File", "DECLARED.md")
            installed = SimpleNamespace(
                files=[PackagePath(path) for path in paths], metadata=metadata,
                locate_file=lambda path: site.joinpath(*path.parts),
            )
            datas = run_spec_with_distributions(root, {"olefile": installed})
            selected = {
                str(Path(destination) / Path(source).name): Path(source).read_text(encoding="utf-8")
                for source, destination in datas
                if Path(destination).parts[0] == "licenses"
            }
            expected = {
                str(Path("licenses") / "olefile" / Path(path)): path
                for path in paths[:-1]
            }
            self.assertEqual(selected, expected)

    def test_spec_collects_required_locked_license_files(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        required = {name for name in builder.REQUIRED_RESOURCES if name.startswith("licenses/")}
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            site = root / "site"
            distributions = {}
            packages = sorted({item.split("/")[1] for item in required})
            for package in packages:
                paths = [PackagePath(item.removeprefix("licenses/" + package + "/"))
                         for item in sorted(required) if item.startswith("licenses/" + package + "/")]
                self.assertTrue(paths, package)
                metadata = Message()
                for path in paths:
                    file = site.joinpath(*path.parts)
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text("fixture", encoding="utf-8")
                    if path.name.casefold() == "authors.txt":
                        metadata.add_header("License-File", path.name)
                distributions[package] = SimpleNamespace(
                    files=paths, metadata=metadata,
                    locate_file=lambda path: site.joinpath(*path.parts),
                )
            datas = run_spec_with_distributions(root, distributions)
            selected = {
                (Path(destination) / Path(source).name).as_posix().casefold()
                for source, destination in datas
            }
            self.assertTrue(required.issubset(selected), required - selected)

    def test_third_party_license_materials_are_present_and_selected(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        folder = ROOT / "ThirdPartyLicenses"
        for relative in builder.REQUIRED_THIRD_PARTY_LICENSES:
            with self.subTest(relative=relative):
                self.assertTrue((folder / relative).is_file(), relative)
                self.assertIn("thirdpartylicenses/" + relative.casefold(), builder.REQUIRED_RESOURCES)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            shutil.copytree(folder, root / "ThirdPartyLicenses")
            datas = run_spec_with_distributions(root, {})
            selected = {
                (Path(destination) / Path(source).name).as_posix().casefold()
                for source, destination in datas
                if (Path(destination) / Path(source).name).parts[0].casefold() == "thirdpartylicenses"
            }
            expected = {
                (Path("ThirdPartyLicenses") / path.relative_to(folder)).as_posix().casefold()
                for path in folder.rglob("*")
                if path.is_file()
                and path.name not in {".gitkeep", "_Tracker.xlsx"}
                and not any(part.startswith(".") for part in path.relative_to(folder).parts)
            }
            self.assertEqual(selected, expected)
            for internal in (".gitkeep", "_Tracker.xlsx"):
                self.assertFalse(any(item.endswith("/" + internal.casefold()) for item in selected))

    def test_spec_with_installed_distributions_selects_all_required_resources(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        captured = {}

        def analysis(scripts, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(pure=[], binaries=[], datas=[], scripts=scripts)

        env = dict(
            SPECPATH=str(ROOT), Analysis=analysis, PYZ=lambda value: value,
            EXE=lambda *args, **kwargs: None,
        )
        with tempfile.TemporaryDirectory() as name:
            config = SimpleNamespace(CONF={"workpath": name})
            with patch.dict(sys.modules, {"PyInstaller.config": config}):
                exec(compile((ROOT / "urv.spec").read_text(), "urv.spec", "exec"), env)
        selected = {
            (Path(destination) / Path(source).name).as_posix().casefold()
            for source, destination in captured["datas"]
        }
        resource_prefixes = ("assets/", "config/", "docs/", "licenses/", "thirdpartylicenses/")
        missing = [
            name for name in builder.REQUIRED_RESOURCES
            if name.startswith(resource_prefixes) and name not in selected
        ]
        self.assertEqual(missing, [])
        self.assertTrue(any(name.startswith("thirdpartylicenses/") for name in selected))

    def test_license_collection_fails_on_missing_or_duplicate_files(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            site = root / "site"
            site.mkdir()
            metadata = Message()
            installed = SimpleNamespace(
                files=None, metadata=metadata,
                locate_file=lambda path: site.joinpath(*path.parts),
            )
            with self.assertRaisesRegex(SystemExit, "Missing installed file inventory"):
                run_spec_with_distributions(root, {"olefile": installed})
            installed.files = []
            metadata.add_header("License-File", "AUTHORS.txt")
            with self.assertRaisesRegex(SystemExit, "Missing declared license files"):
                run_spec_with_distributions(root, {"olefile": installed})
            del metadata["License-File"]
            path = PackagePath("olefile-0.47.dist-info/LICENSE.txt")
            installed.files = [path]
            with self.assertRaisesRegex(SystemExit, "Missing license file"):
                run_spec_with_distributions(root, {"olefile": installed})
            file = site.joinpath(*path.parts)
            file.parent.mkdir()
            file.write_text("license", encoding="utf-8")
            installed.files = [path, path]
            with self.assertRaisesRegex(SystemExit, "Duplicate license destination"):
                run_spec_with_distributions(root, {"olefile": installed})
            installed.files = [PackagePath("../LICENSE.txt")]
            with self.assertRaisesRegex(SystemExit, "Unsafe license path"):
                run_spec_with_distributions(root, {"olefile": installed})

    def test_icon_has_small_and_high_dpi_images(self):
        data = (ROOT / "assets" / "urv.ico").read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = []
        for index in range(count):
            width, height, _, _, planes, bits, length, offset = struct.unpack_from(
                "<BBBBHHII", data, 6 + 16 * index,
            )
            self.assertEqual(width, height)
            self.assertEqual((planes, bits), (1, 32))
            self.assertTrue(data[offset:offset + length].startswith(b"\x89PNG\r\n\x1a\n"))
            sizes.append(width or 256)
        self.assertEqual(sizes, [16, 20, 24, 32, 48, 64, 128, 256])

    def test_gui_without_streams_does_not_create_console_or_log_files(self):
        with patch.object(sys, "argv", ["URV.exe"]), \
             patch.object(sys, "stdout", None), patch.object(sys, "stderr", None):
            configure_windowed_stdio()
            try:
                self.assertIsNotNone(sys.stdout)
                self.assertIsNotNone(sys.stderr)
                self.assertEqual(sys.stdout.name, os.devnull)
                self.assertEqual(sys.stderr.name, os.devnull)
            finally:
                sys.stdout.close()
                sys.stderr.close()

    def test_existing_streams_are_preserved(self):
        source, output, error = io.StringIO(), io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["URV.exe", "--search-worker"]), \
             patch.object(sys, "stdin", source), patch.object(sys, "stdout", output), \
             patch.object(sys, "stderr", error):
            configure_windowed_stdio()
            self.assertIs(sys.stdin, source)
            self.assertIs(sys.stdout, output)
            self.assertIs(sys.stderr, error)

    @unittest.skipUnless(os.name == "nt", "Windows inherited handles")
    def test_product_relevance_frozen_worker_restores_all_pipes(self):
        streams = [io.StringIO(), io.StringIO(), io.StringIO()]
        with patch.object(sys, "argv", ["URV.exe", "--product-relevance-worker"]), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "stdin", None), patch.object(sys, "stdout", None), \
             patch.object(sys, "stderr", None), \
             patch("worker_stdio._inherited_pipe", side_effect=streams) as inherited:
            configure_windowed_stdio()
            self.assertIs(sys.stdin, streams[0])
            self.assertIs(sys.stdout, streams[1])
            self.assertIs(sys.stderr, streams[2])
            self.assertEqual(inherited.call_count, 3)

    @unittest.skipUnless(os.name == "nt", "Windows inherited handles")
    def test_pdf_inspection_frozen_worker_restores_all_pipes(self):
        streams = [io.StringIO(), io.StringIO(), io.StringIO()]
        with patch.object(sys, "argv", ["URV.exe", "--indexed-pdf-inspection-worker"]), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "stdin", None), patch.object(sys, "stdout", None), \
             patch.object(sys, "stderr", None), \
             patch("worker_stdio._inherited_pipe", side_effect=streams) as inherited:
            configure_windowed_stdio()
            self.assertIs(sys.stdin, streams[0])
            self.assertIs(sys.stdout, streams[1])
            self.assertIs(sys.stderr, streams[2])
            self.assertEqual(inherited.call_count, 3)

    def test_product_relevance_worker_runs_with_source_interpreter(self):
        request = {"records": [], "names": ["Product"], "numbers": []}
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--product-relevance-worker"],
            cwd=ROOT, input=json.dumps(request), capture_output=True,
            text=True, encoding="utf-8", timeout=30, check=True,
        )
        self.assertEqual(json.loads(result.stdout), {"type": "complete"})

    def test_release_smoke_runs_requested_checks_from_another_working_directory(self):
        from release_smoke import CHECKS
        with tempfile.TemporaryDirectory() as name:
            output = Path(name) / "report.json"
            environment = dict(os.environ, QT_QPA_PLATFORM="offscreen")
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "desktop_app.py"), "--release-smoke", str(output)],
                cwd=name, capture_output=True, text=True, encoding="utf-8", env=environment, timeout=150,
            )
            self.assertTrue(output.is_file(), result.stderr)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result.returncode, 0, json.dumps(report, indent=2))
            self.assertTrue(report["passed"], report)
            self.assertEqual(set(report["checks"]), set(CHECKS))
            self.assertTrue(all(value["status"] == "pass" for value in report["checks"].values()))
            combined = report["checks"]["combined_pdf"].get("detail", "").casefold()
            self.assertIn("combined pdf worker created", combined)
            self.assertIn("bookmarks", combined)

    def test_release_smoke_does_not_overwrite_reports_and_records_setup_failures(self):
        import release_smoke
        with tempfile.TemporaryDirectory() as name:
            existing = Path(name) / "existing.json"
            existing.write_text("keep", encoding="utf-8")
            with patch.object(release_smoke, "run_smoke") as smoke:
                with self.assertRaises(FileExistsError):
                    release_smoke.main(str(existing))
                smoke.assert_not_called()
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep")
            output = Path(name) / "failed.json"
            with patch.object(release_smoke, "run_smoke", side_effect=OSError("temp unavailable")):
                self.assertEqual(release_smoke.main(str(output)), 1)
            self.assertIn("temp unavailable", json.loads(output.read_text(encoding="utf-8"))["error"])

    def test_release_smoke_records_failed_checks_and_exits_nonzero(self):
        import release_smoke
        with tempfile.TemporaryDirectory() as name:
            output = Path(name) / "failed-check.json"
            result = {
                "checks": {"application_launch": {"status": "fail", "error": "boom"}},
                "passed": False,
            }
            with patch.object(release_smoke, "run_smoke", return_value=result):
                self.assertEqual(release_smoke.main(str(output)), 1)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), result)

    @unittest.skipUnless(os.name == "nt", "Windows inherited handles")
    def test_worker_missing_pipes_fails_instead_of_discarding_results(self):
        with patch.object(sys, "argv", ["URV.exe", "--search-worker"]), \
             patch.object(sys, "stdout", None), \
             patch("worker_stdio._inherited_pipe", side_effect=OSError("Missing IPC pipe")):
            with self.assertRaisesRegex(OSError, "Missing IPC"):
                configure_windowed_stdio()

    @unittest.skipUnless(os.name == "nt", "Windows inherited handles")
    def test_worker_restores_real_pipes_without_a_console(self):
        code = (
            "import sys; sys.argv=['URV.exe','--search-worker']; "
            "sys.stdin=sys.stdout=sys.stderr=None; "
            "from worker_stdio import configure_windowed_stdio; configure_windowed_stdio(); "
            "print(sys.stdin.read(),flush=True); "
            "print('private-event-location-only',file=sys.stderr,flush=True)"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT, input="Caf\u00e9",
            capture_output=True, text=True, encoding="utf-8", timeout=15, check=True,
        )
        self.assertEqual(result.stdout, "Caf\u00e9\n")
        self.assertEqual(result.stderr, "private-event-location-only\n")

    @unittest.skipUnless(os.name == "nt", "Windows windowed Python")
    def test_pythonw_uses_worker_pipes_without_attaching_a_console(self):
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        self.assertTrue(pythonw.is_file())
        code = (
            "import ctypes,json,sys; sys.argv=['URV.exe','--search-worker']; "
            "from worker_stdio import configure_windowed_stdio; configure_windowed_stdio(); "
            "print(json.dumps({'input':sys.stdin.read(),"
            "'console':bool(ctypes.windll.kernel32.GetConsoleWindow())}),flush=True)"
        )
        result = subprocess.run(
            [str(pythonw), "-B", "-c", code], cwd=ROOT, input="worker payload",
            capture_output=True, text=True, encoding="utf-8", timeout=15, check=True,
        )
        self.assertEqual(json.loads(result.stdout), {"input": "worker payload", "console": False})

    @unittest.skipUnless(os.name == "nt", "Windows windowed Python")
    def test_application_workers_run_with_windowed_python(self):
        from application_summary import build_request
        from submission_model import DocumentNode, NodeMetadata, SubmissionModel, SubmissionSequence

        pythonw = Path(sys.executable).with_name("pythonw.exe")
        code = (
            "import runpy,sys; "
            "sys.argv=['desktop_app.py']+sys.argv[1:]; "
            "from worker_stdio import configure_windowed_stdio; configure_windowed_stdio(); "
            "runpy.run_path('desktop_app.py',run_name='__main__')"
        )
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            sequence = root / "repository" / "0000"
            sequence.mkdir(parents=True)
            source = sequence / "document.txt"
            source.write_text("needle content", encoding="utf-8")
            model = SubmissionModel(sequence.parent, "Smoke", "Smoke", [
                SubmissionSequence("0000", sequence, [
                    DocumentNode("Document", source, True, None, NodeMetadata()),
                ]),
            ])
            request = {
                "generation": 1, "mode": "Current Application", "query": "needle",
                "correspondence": [], "candidates": [{
                    "application_title": "Smoke", "application_path": str(sequence.parent),
                    "sequence_number": "0000", "sequence_title": "Sequence 0000",
                    "document_title": "Document", "document_path": str(source),
                }],
            }
            result = subprocess.run(
                [str(pythonw), "-B", "-c", code, "--search-worker"],
                cwd=ROOT, input=json.dumps(request), capture_output=True,
                text=True, encoding="utf-8", timeout=30, check=True,
            )
            messages = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertTrue(any(message["type"] == "hits" and message["hits"] for message in messages))
            self.assertEqual(messages[-1], {"type": "completed", "errors": []})
            result = subprocess.run(
                [str(pythonw), "-B", "-c", code, "--product-relevance-worker"],
                cwd=ROOT, input=json.dumps({"records": [], "names": ["Product"], "numbers": []}),
                capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
            )
            self.assertEqual(json.loads(result.stdout), {"type": "complete"})
            for flag, payload in (
                ("--summary-worker", build_request(model, None)),
            ):
                with self.subTest(worker=flag):
                    request_path, result_path = root / "request.json", root / "result.json"
                    request_path.write_text(json.dumps(payload), encoding="utf-8")
                    subprocess.run(
                        [str(pythonw), "-B", "-c", code, flag, str(request_path), str(result_path)],
                        cwd=ROOT, input="", capture_output=True, text=True,
                        encoding="utf-8", timeout=30, check=True,
                    )
                    self.assertTrue(json.loads(result_path.read_text(encoding="utf-8")))
                    result_path.unlink()
            self.assertEqual(source.read_text(encoding="utf-8"), "needle content")
            self.assertEqual(list(sequence.iterdir()), [source])

    def test_signature_check_handles_spaces_and_fails_on_empty_status(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        target = ROOT / "dist" / "URV.exe"
        with patch.object(builder.subprocess, "check_output", return_value="NotSigned\r\n") as check:
            self.assertEqual(builder.signature_status(target), "NotSigned")
            self.assertEqual(check.call_args.kwargs["env"]["URV_SIGNED_CANDIDATE"], str(target))
            self.assertNotIn(str(target), check.call_args.args[0])
        with patch.object(builder.subprocess, "check_output", return_value=""):
            with self.assertRaisesRegex(ValueError, "no status"):
                builder.signature_status(target)

    @unittest.skipUnless(HAS_WINDOWS_BUILD_TOOLS, "PyInstaller and pefile build dependencies are not installed")
    def test_executable_verifier_rejects_readstat_in_python_archive(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        executable = SimpleNamespace(
            OPTIONAL_HEADER=SimpleNamespace(Subsystem=2),
            DIRECTORY_ENTRY_RESOURCE=SimpleNamespace(
                entries=[SimpleNamespace(id=3), SimpleNamespace(id=14)]
            ),
        )
        archive = SimpleNamespace(
            toc={},
            open_embedded_archive=lambda name: SimpleNamespace(toc={"pyreadstat.pyreadstat": ()}),
        )
        with patch("pefile.PE") as pe, \
             patch("PyInstaller.archive.readers.CArchiveReader", return_value=archive):
            pe.return_value.__enter__.return_value = executable
            with self.assertRaisesRegex(ValueError, "ReadStat module"):
                builder.verify_executable(ROOT / "candidate.exe")

    @unittest.skipUnless(HAS_WINDOWS_BUILD_TOOLS, "PyInstaller and pefile build dependencies are not installed")
    def test_executable_verifier_rejects_unsourced_openssl_x64_dll(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        executable = SimpleNamespace(
            OPTIONAL_HEADER=SimpleNamespace(Subsystem=2),
            DIRECTORY_ENTRY_RESOURCE=SimpleNamespace(
                entries=[SimpleNamespace(id=3), SimpleNamespace(id=14)]
            ),
        )
        archive = SimpleNamespace(
            toc={"libcrypto-3-x64.dll": ()},
            open_embedded_archive=lambda name: SimpleNamespace(toc={}),
        )
        with patch("pefile.PE") as pe,              patch("PyInstaller.archive.readers.CArchiveReader", return_value=archive):
            pe.return_value.__enter__.return_value = executable
            with self.assertRaisesRegex(ValueError, "Unsourced OpenSSL x64 DLL"):
                builder.verify_executable(ROOT / "candidate.exe")

    @unittest.skipUnless(HAS_WINDOWS_BUILD_TOOLS, "PyInstaller and pefile build dependencies are not installed")
    def test_executable_verifier_requires_feature_modules_and_resources(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        executable = SimpleNamespace(
            OPTIONAL_HEADER=SimpleNamespace(Subsystem=2),
            DIRECTORY_ENTRY_RESOURCE=SimpleNamespace(
                entries=[SimpleNamespace(id=3), SimpleNamespace(id=14)]
            ),
        )
        archive = SimpleNamespace(
            toc={
                **{name: () for name in builder.REQUIRED_RESOURCES},
                "licenses/pypdfium2/LICENSE": (),
            },
            open_embedded_archive=lambda name: SimpleNamespace(toc=modules),
        )
        modules = {name: () for name in builder.REQUIRED_MODULES}
        with patch("pefile.PE") as pe, \
             patch("PyInstaller.archive.readers.CArchiveReader", return_value=archive):
            pe.return_value.__enter__.return_value = executable
            builder.verify_executable(ROOT / "candidate.exe")
            for name in builder.REQUIRED_RESOURCES:
                with self.subTest(resource=name):
                    del archive.toc[name]
                    with self.assertRaisesRegex(ValueError, "Required bundled resource is missing"):
                        builder.verify_executable(ROOT / "candidate.exe")
                    archive.toc[name] = ()
            del archive.toc["licenses/pypdfium2/LICENSE"]
            with self.assertRaisesRegex(ValueError, "PDFium third-party license notices"):
                builder.verify_executable(ROOT / "candidate.exe")
            archive.toc["licenses/pypdfium2/LICENSE"] = ()
            for name in builder.REQUIRED_MODULES:
                with self.subTest(module=name):
                    del modules[name]
                    with self.assertRaisesRegex(ValueError, "Required bundled module is missing"):
                        builder.verify_executable(ROOT / "candidate.exe")
                    modules[name] = ()

    def test_build_stops_before_pyinstaller_when_validation_fails(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path_class = type(root)
            commands = []

            def run(command, **kwargs):
                commands.append([str(part) for part in command])
                if any(part.endswith("validate_code.py") for part in command):
                    raise builder.subprocess.CalledProcessError(1, command)

            with patch.object(builder.os, "name", "nt"), \
                 patch.object(builder, "Path", path_class), \
                 patch.object(builder.sys, "version_info", (3, 15)), \
                 patch.object(builder.struct, "calcsize", return_value=8), \
                 patch.object(builder.venv, "EnvBuilder"), \
                 patch.object(builder.subprocess, "run", side_effect=run), \
                 patch.object(builder.subprocess, "check_output") as check_output:
                with self.assertRaises(builder.subprocess.CalledProcessError):
                    builder.build(root, True)
            self.assertTrue(any(
                any(part.endswith("validate_code.py") for part in command) for command in commands
            ))
            self.assertFalse(any("PyInstaller" in command for command in commands))
            check_output.assert_not_called()

    def test_build_helper_refuses_existing_executable(self):
        spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "dist").mkdir()
            existing = root / "dist" / "URV.exe"
            existing.write_bytes(b"existing release")
            with patch.object(builder.os, "name", "nt"), \
                 patch.object(builder.sys, "version_info", (3, 15)), \
                 patch.object(builder.struct, "calcsize", return_value=8):
                with self.assertRaises(FileExistsError):
                    builder.build(root, True)
            self.assertEqual(existing.read_bytes(), b"existing release")
            self.assertFalse((root / "build").exists())

    def test_notice_package_assembles_and_verifies_from_repository_inventory(self):
        notice = load_notice_package()
        with tempfile.TemporaryDirectory() as name:
            dest = Path(name) / "dist" / "THIRD-PARTY-NOTICES"
            summary = notice.assemble_notice_package(
                dest, source_third_party=ROOT / "ThirdPartyLicenses",
                runtime_lock=ROOT / "requirements-win.lock", project_root=ROOT,
            )
            result = notice.verify_notice_package(
                dest, source_third_party=ROOT / "ThirdPartyLicenses",
                runtime_lock=ROOT / "requirements-win.lock",
            )
            self.assertEqual(result["status"], "ok")
            self.assertEqual(summary["components"], result["components"])
            self.assertEqual(summary["components"], 259)
            self.assertEqual(result["licenses_files"], summary["licenses_files"])
            for relative in notice.REQUIRED_FILES:
                self.assertTrue((dest / relative).is_file(), relative)
            self.assertTrue((dest / "licenses" / "Qt" / "third-party" / "MPL-2.0-SOURCE-STATEMENT.md").is_file())
            self.assertTrue((dest / "licenses" / "Qt" / "SOURCE-OFFER.md").is_file())
            self.assertTrue((dest / "licenses" / "Qt" / "BUILD-AND-RELINK.md").is_file())
            self.assertIn("SOURCE-OFFER.md", (dest / "README.md").read_text(encoding="utf-8"))
            self.assertIn("BUILD-AND-RELINK.md", (dest / "README.md").read_text(encoding="utf-8"))
            self.assertTrue((dest / "licenses" / "mtdxpdf" / "third-party" / "licenses" / "woofwoof-1.0.2" / "WOFF2-LICENSE.txt").is_file())
            self.assertTrue((dest / "licenses" / "cryptography" / "third-party" / "openssl" / "AUTHORS.md").is_file())
            self.assertTrue((dest / "licenses" / "cryptography" / "third-party" / "openssl" / "ACKNOWLEDGEMENTS.md").is_file())
            self.assertTrue((dest / "licenses" / "cryptography" / "third-party" / "licenses" / "openssl-0.10.82" / "LICENSE-APACHE").is_file())
            self.assertTrue((dest / "licenses" / "cryptography" / "third-party" / "licenses" / "pyo3-ffi-0.30.1" / "ACKNOWLEDGEMENTS").is_file())
            self.assertTrue((dest / "licenses" / "Microsoft" / "MSVC-RUNTIME.md").is_file())
            self.assertTrue((dest / "LICENSE").is_file())
            self.assertEqual((dest / "LICENSE").read_bytes(), (ROOT.parent / "LICENSE").read_bytes())
            self.assertFalse((dest / "licenses" / "_Tracker.xlsx").exists())
            self.assertFalse(any(path.name == ".gitkeep" for path in dest.rglob("*")))
            manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema"], "urv-third-party-notices/1")
            self.assertEqual(manifest["application"]["executable"], "URV.exe")
            self.assertEqual(manifest["application"]["version"], "0.5")
            self.assertEqual(manifest["application"]["license"], "GPL-3.0-or-later")
            self.assertEqual(manifest["application"]["license_file"], "LICENSE")
            self.assertEqual(len(manifest["components"]), 259)
            self.assertEqual(len({item["id"] for item in manifest["components"]}), 259)
            pins = {
                notice.normalize_name(package): version
                for package, version in notice.parse_runtime_lock(ROOT / "requirements-win.lock").items()
            }
            manifest_packages = {
                notice.normalize_name(item["name"]): item["version"]
                for item in manifest["components"] if item["scope"] == "python-package"
            }
            self.assertEqual(manifest_packages, pins)
            self.assertEqual(len(pins), 13)
            self.assertNotIn("pyflakes", manifest_packages)
            names = {notice.normalize_name(item["name"]) for item in manifest["components"]}
            for excluded in ("PyMuPDF", "MuPDF", "ReadStat", "PyQt5", "PyQt6", "PySide2", "NumPy", "Narwhals"):
                self.assertNotIn(notice.normalize_name(excluded), names)
            index = (dest / "THIRD-PARTY-LICENSES.md").read_text(encoding="utf-8")
            for term in ("Qt", "Public Suffix List", "mtdxpdf", "Skia", "cryptography", "OpenSSL", "Microsoft Visual C++", "GPL-3.0-or-later"):
                self.assertIn(term, index)
            for entry in manifest["files"]:
                path = dest / entry["path"]
                self.assertEqual(path.stat().st_size, entry["bytes"], entry["path"])
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), entry["sha256"], entry["path"])
            second = Path(name) / "second" / "THIRD-PARTY-NOTICES"
            notice.assemble_notice_package(
                second, source_third_party=ROOT / "ThirdPartyLicenses",
                runtime_lock=ROOT / "requirements-win.lock", project_root=ROOT,
            )
            self.assertEqual((dest / "manifest.json").read_bytes(), (second / "manifest.json").read_bytes())
            self.assertEqual((dest / "README.md").read_bytes(), (second / "README.md").read_bytes())
            self.assertEqual((dest / "THIRD-PARTY-LICENSES.md").read_bytes(), (second / "THIRD-PARTY-LICENSES.md").read_bytes())

    def test_notice_package_rejects_missing_tampered_invalid_and_duplicate_content(self):
        notice = load_notice_package()
        with tempfile.TemporaryDirectory() as name:
            base = Path(name) / "THIRD-PARTY-NOTICES"
            notice.assemble_notice_package(
                base, source_third_party=ROOT / "ThirdPartyLicenses",
                runtime_lock=ROOT / "requirements-win.lock", project_root=ROOT,
            )
            lock = ROOT / "requirements-win.lock"

            def cloned(label):
                target = Path(name) / label
                shutil.copytree(base, target)
                return target

            tampered = cloned("tampered")
            target = tampered / "licenses" / "Microsoft" / "MSVC-RUNTIME.md"
            target.write_bytes(target.read_bytes() + b"X")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                notice.verify_notice_package(tampered, runtime_lock=lock)

            missing = cloned("missing")
            (missing / "licenses" / "Qt" / "third-party" / "attribution" / "qtnetwork-psl-data.txt").unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                notice.verify_notice_package(missing, runtime_lock=lock)

            bad_json = cloned("bad-json")
            (bad_json / "manifest.json").write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "manifest.json is invalid"):
                notice.verify_notice_package(bad_json, runtime_lock=lock)

            extra = cloned("extra")
            (extra / "licenses" / "extra-license.txt").write_text("extra", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not listed in manifest.json"):
                notice.verify_notice_package(extra, runtime_lock=lock)

            duplicate = cloned("duplicate")
            manifest_path = duplicate / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            first = dict(manifest["components"][0])
            manifest["components"].append(first)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate component id"):
                notice.verify_notice_package(duplicate, runtime_lock=lock)
            manifest["components"][-1]["id"] = first["id"] + ":copy"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate component entry"):
                notice.verify_notice_package(duplicate, runtime_lock=lock)

            excluded = cloned("excluded")
            manifest_path = excluded / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["components"].append({
                "id": "runtime:pymupdf", "scope": "runtime", "name": "PyMuPDF",
                "version": "1.28.2", "license": "AGPL-3.0", "notices": ["licenses/README.txt"],
            })
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Excluded component appears"):
                notice.verify_notice_package(excluded, runtime_lock=lock)

            missing_mandatory = cloned("missing-mandatory")
            (missing_mandatory / "licenses" / "Microsoft" / "MSVC-RUNTIME.md").unlink()
            with self.assertRaisesRegex(ValueError, "MSVC-RUNTIME.md"):
                notice.verify_notice_package(missing_mandatory, runtime_lock=lock)

            missing_own_license = cloned("missing-own-license")
            (missing_own_license / "LICENSE").unlink()
            with self.assertRaisesRegex(ValueError, "Required notice file is missing: LICENSE"):
                notice.verify_notice_package(missing_own_license, runtime_lock=lock)

            changed_own_license = cloned("changed-own-license")
            changed_path = changed_own_license / "LICENSE"
            changed_path.write_bytes(changed_path.read_bytes() + b"X")
            manifest_path = changed_own_license / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for entry in manifest["files"]:
                if entry["path"] == "LICENSE":
                    entry["bytes"] = changed_path.stat().st_size
                    entry["sha256"] = hashlib.sha256(changed_path.read_bytes()).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "URV LICENSE differs from repository root LICENSE"):
                notice.verify_notice_package(changed_own_license, runtime_lock=lock)

            with tempfile.TemporaryDirectory() as missing_root:
                with self.assertRaisesRegex(ValueError, "Project LICENSE is missing"):
                    notice.assemble_notice_package(
                        Path(missing_root) / "out", source_third_party=ROOT / "ThirdPartyLicenses",
                        runtime_lock=ROOT / "requirements-win.lock", project_root=Path(missing_root),
                    )

    def test_notice_package_detects_component_inventory_mismatches(self):
        notice = load_notice_package()
        with tempfile.TemporaryDirectory() as name:
            package = Path(name) / "THIRD-PARTY-NOTICES"
            notice.assemble_notice_package(
                package, source_third_party=ROOT / "ThirdPartyLicenses",
                runtime_lock=ROOT / "requirements-win.lock", project_root=ROOT,
            )
            lock_text = (ROOT / "requirements-win.lock").read_text(encoding="utf-8")

            def lock_without(package_name):
                lines = lock_text.splitlines(keepends=True)
                result, skip = [], False
                for line in lines:
                    if line.lower().startswith(package_name.lower() + "=="):
                        skip = True
                        continue
                    if skip and "--hash" in line:
                        continue
                    skip = False
                    result.append(line)
                path = Path(name) / ("lock-" + package_name + ".txt")
                path.write_text("".join(result), encoding="utf-8")
                return path

            missing = lock_without("mtdxpdf")
            with self.assertRaisesRegex(ValueError, "Notice manifest python package is not pinned in the runtime lock: mtdxpdf 0.4.0"):
                notice.verify_notice_package(package, runtime_lock=missing)

            changed = Path(name) / "lock-changed.txt"
            changed.write_text(lock_text.replace("pypdf[crypto]==7.3.1", "pypdf[crypto]==7.4.0"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "version mismatch for pypdf: manifest 7.3.1 vs lock 7.4.0"):
                notice.verify_notice_package(package, runtime_lock=changed)

            added = Path(name) / "lock-added.txt"
            added.write_text(lock_text.rstrip() + "\nnumpy==2.0.0 \\\n    --hash=sha256:" + "0" * 64 + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Runtime package is missing from notice manifest: numpy 2.0.0"):
                notice.verify_notice_package(package, runtime_lock=added)

            metadata = Path(name) / "components.json"
            pins = notice.parse_runtime_lock(ROOT / "requirements-win.lock")
            installed = [{"name": package_name, "version": version} for package_name, version in pins.items()]
            metadata.write_text(json.dumps(installed), encoding="utf-8")
            result = notice.verify_notice_package(
                package, runtime_lock=ROOT / "requirements-win.lock", metadata_components=metadata,
            )
            self.assertEqual(result["status"], "ok")
            metadata.write_text(json.dumps([
                item for item in installed if item["name"] != "cryptography"
            ] + [{"name": "cryptography", "version": "51.0.2"}]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Runtime package version mismatch for cryptography: build metadata 51.0.2 vs lock 51.0.1"):
                notice.verify_notice_package(
                    package, runtime_lock=ROOT / "requirements-win.lock", metadata_components=metadata,
                )

    def test_notice_package_cli_and_build_verifier_command(self):
        with tempfile.TemporaryDirectory() as name:
            dest = Path(name) / "THIRD-PARTY-NOTICES"
            assembled = subprocess.run(
                [sys.executable, "-B", str(ROOT / "packaging" / "notice_package.py"),
                 "--assemble", str(dest)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
            )
            self.assertEqual(assembled.returncode, 0, assembled.stderr)
            self.assertEqual(json.loads(assembled.stdout)["status"], "ok")
            verified = subprocess.run(
                [sys.executable, "-B", str(ROOT / "packaging" / "notice_package.py"),
                 "--verify", str(dest)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
            )
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertEqual(json.loads(verified.stdout)["files"], 335)
            spec = importlib.util.spec_from_file_location("urv_release_builder", ROOT / "packaging" / "build_release.py")
            builder = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(builder)
            with patch.object(sys, "argv", ["build_release.py", "--verify-notice-package", str(dest)]), \
                 patch("builtins.print"):
                self.assertEqual(builder.main(), 0)
            with patch.object(sys, "argv", ["build_release.py", "--verify-notice-package", str(Path(name) / "absent")]), \
                 patch("builtins.print"):
                self.assertEqual(builder.main(), 1)


def load_notice_package():
    packaging_dir = str(ROOT / "packaging")
    if packaging_dir not in sys.path:
        sys.path.insert(0, packaging_dir)
    spec = importlib.util.spec_from_file_location(
        "urv_notice_package_tests", ROOT / "packaging" / "notice_package.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
