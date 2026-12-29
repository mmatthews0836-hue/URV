"""Fast, stdlib-only static checks for URV.

Run from the dev directory with the runtime virtual environment:

    .venv/Scripts/python.exe -B static_checks.py

Checks Python syntax, undefined global names, missing imports (separating
build-only and POSIX-only imports from production defects), worker flag
consistency between desktop_app.py and worker_stdio.py, and importability of
the required production modules listed by the Windows packaging verifier.
Exit code 0 means no defects were found; 1 means at least one defect.
"""

import ast
import builtins
import importlib
import importlib.util
from pathlib import Path
import re
import symtable
import sys


ROOT = Path(__file__).resolve().parent
ALLOWED_MISSING_IMPORTS = {
    "PyInstaller": {"packaging/build_release.py", "test_release_build.py"},
    "notice_package": {"packaging/build_release.py"},
    "pefile": {"packaging/build_release.py"},
    "resource": {"worker_security.py"},
}
ALLOWED_SYMTABLE_NAMES = {"__conditional_annotations__"}
BUILTIN_NAMES = set(dir(builtins)) | {
    "__annotations__", "__builtins__", "__class__", "__doc__", "__file__",
    "__loader__", "__name__", "__package__", "__spec__",
}


def project_files():
    return sorted(ROOT.glob("*.py")) + sorted((ROOT / "packaging").glob("*.py"))


def relative_path(path):
    return path.relative_to(ROOT).as_posix()


def check_syntax(files):
    errors = []
    trees = {}
    for path in files:
        try:
            source = path.read_text(encoding="utf-8-sig")
            trees[path] = (source, ast.parse(source, filename=str(path)))
        except (OSError, UnicodeError, SyntaxError) as error:
            errors.append("{}: {}".format(relative_path(path), error))
    return trees, errors


def check_undefined_names(files):
    errors = []
    for path in files:
        try:
            source = path.read_text(encoding="utf-8-sig")
            table = symtable.symtable(source, str(path), "exec")
        except (OSError, UnicodeError, SyntaxError):
            continue
        module_names = {
            symbol.get_name() for symbol in table.get_symbols()
            if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace()
        }

        def visit(current, found):
            for symbol in current.get_symbols():
                name = symbol.get_name()
                if (symbol.is_referenced() and not symbol.is_local()
                        and not symbol.is_free() and name not in module_names
                        and name not in BUILTIN_NAMES
                        and name not in ALLOWED_SYMTABLE_NAMES):
                    found.setdefault(name, set()).add(current.get_name())
            for child in current.get_children():
                visit(child, found)

        undefined = {}
        visit(table, undefined)
        if undefined:
            details = ", ".join(
                "{} (in {})".format(name, "/".join(sorted(scopes)))
                for name, scopes in sorted(undefined.items())
            )
            errors.append("{}: undefined global name(s): {}".format(relative_path(path), details))
    return errors


def check_missing_imports(trees):
    errors = []
    allowed = {}
    for path, (_source, tree) in trees.items():
        relative = relative_path(path)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                if name in sys.builtin_module_names or importlib.util.find_spec(name) is not None:
                    continue
                if relative in ALLOWED_MISSING_IMPORTS.get(name, set()):
                    allowed.setdefault(name, set()).add(relative)
                else:
                    errors.append("{}: missing import {} (not an allowed build/POSIX import)".format(
                        relative, name))
    return errors, allowed


def check_worker_flags(trees):
    errors = []
    worker_flags = set()
    desktop_flags = set()
    worker_path = ROOT / "worker_stdio.py"
    desktop_path = ROOT / "desktop_app.py"
    if worker_path in trees:
        _source, tree = trees[worker_path]
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.startswith("--") and node.value.endswith("-worker"):
                    worker_flags.add(node.value)
    else:
        errors.append("worker_stdio.py: missing")
    if desktop_path in trees:
        _source, tree = trees[desktop_path]
        for node in tree.body:
            if isinstance(node, ast.If) and "__main__" in ast.unparse(node.test):
                for inner in ast.walk(node):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        if inner.value.startswith("--") and inner.value.endswith("-worker"):
                            desktop_flags.add(inner.value)
    else:
        errors.append("desktop_app.py: missing")
    if worker_flags != desktop_flags:
        missing = sorted(worker_flags - desktop_flags)
        extra = sorted(desktop_flags - worker_flags)
        errors.append("worker flags differ: only in worker_stdio={}, only in desktop_app __main__={}".format(
            missing, extra))
    return errors, sorted(worker_flags)


def string_sequence(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            if isinstance(node.value, (ast.Tuple, ast.List)):
                return [
                    item.value for item in node.value.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, str)
                ]
    return None


def check_version_and_packaging_metadata(trees):
    errors = []
    details = {"display": None, "numeric": None, "licenses": 0, "hooks": 0}
    versions = {}
    for filename in ("desktop_app.py", "combined_pdf.py"):
        path = ROOT / filename
        if path not in trees:
            errors.append("{}: missing version module".format(filename))
            continue
        _source, tree = trees[path]
        value = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "URV_VERSION"
                for target in node.targets
            ):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    value = node.value.value
        if value is None:
            errors.append("{}: URV_VERSION is missing".format(filename))
        versions[filename] = value
    display = versions.get("desktop_app.py")
    details["display"] = display
    if versions.get("combined_pdf.py") != display:
        errors.append("URV_VERSION differs between desktop_app.py and combined_pdf.py")
    if display != "0.4.2":
        errors.append("URV_VERSION is not 0.4.2 for Beta 0.4.2")
    metadata_path = ROOT / "packaging" / "version_info.txt"
    expected_tuple = None
    try:
        metadata = ast.parse(metadata_path.read_text(encoding="utf-8-sig"))
        root_call = metadata.body[0].value
        fixed = next(keyword.value for keyword in root_call.keywords if keyword.arg == "ffi")
        fixed_values = {
            keyword.arg: ast.literal_eval(keyword.value) for keyword in fixed.keywords
        }
        strings = {}
        for node in ast.walk(root_call):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "StringStruct"):
                strings[ast.literal_eval(node.args[0])] = ast.literal_eval(node.args[1])
        details["numeric"] = strings.get("FileVersion")
        if display and "." in display:
            parts = display.split(".")
            major = int(parts[0])
            minor = int(parts[1])
            patch = int(parts[2]) if len(parts) > 2 else 0
            expected_tuple = (major, minor, patch, 0)
            expected_string = "{}.{}.{}".format(major, minor, patch)
            if fixed_values.get("filevers") != expected_tuple:
                errors.append("version_info.txt filevers does not match display version")
            if fixed_values.get("prodvers") != expected_tuple:
                errors.append("version_info.txt prodvers does not match display version")
            if strings.get("FileVersion") != expected_string:
                errors.append("version_info.txt FileVersion is not " + expected_string)
            if strings.get("ProductVersion") != expected_string:
                errors.append("version_info.txt ProductVersion is not " + expected_string)
        if expected_tuple is None or expected_tuple != (0, 4, 2, 0):
            errors.append("Windows metadata does not specify 0.4.2.0")
    except Exception as error:
        errors.append("packaging/version_info.txt: {}".format(error))

    build_path = ROOT / "packaging" / "build_release.py"
    spec_path = ROOT / "urv.spec"
    if build_path not in trees:
        errors.append("packaging/build_release.py: missing")
        return errors, details
    try:
        build_spec = importlib.util.spec_from_file_location("urv_build_release_static", build_path)
        build_module = importlib.util.module_from_spec(build_spec)
        build_spec.loader.exec_module(build_module)
        third_party = list(build_module.REQUIRED_THIRD_PARTY_LICENSES)
        resources = list(build_module.REQUIRED_RESOURCES)
    except Exception as error:
        errors.append("packaging/build_release.py constants: {}: {}".format(
            type(error).__name__, error))
        return errors, details
    if not third_party:
        errors.append("packaging/build_release.py: REQUIRED_THIRD_PARTY_LICENSES is missing")
    license_root = ROOT / "ThirdPartyLicenses"
    for relative in third_party:
        source = license_root / relative
        if not source.is_file() or source.is_symlink():
            errors.append("ThirdPartyLicenses/{}: missing required license material".format(relative))
        required_resource = "thirdpartylicenses/" + relative.casefold()
        if required_resource not in resources:
            errors.append("packaging/build_release.py: REQUIRED_RESOURCES is missing " + required_resource)
        details["licenses"] += 1
    if not spec_path.is_file():
        errors.append("urv.spec: missing")
    else:
        spec = spec_path.read_text(encoding="utf-8-sig")
        for token, label in (
            ("ThirdPartyLicenses", "ThirdPartyLicenses collection"),
            ("_Tracker.xlsx", "internal tracker exclusion"),
            ("rthook_worker_stdio.py", "worker stdio runtime hook"),
            ("version_info.txt", "Windows version metadata"),
        ):
            if token not in spec:
                errors.append("urv.spec: missing {}".format(label))
        hook = ROOT / "packaging" / "rthook_worker_stdio.py"
        if hook.is_file():
            details["hooks"] += 1
        else:
            errors.append("packaging/rthook_worker_stdio.py: missing")
        for resource in ("pypdfium2_raw/pdfium.dll", "dxpdf/_native.pyd"):
            if resource not in resources:
                errors.append("packaging/build_release.py: REQUIRED_RESOURCES is missing " + resource)
    legacy_pattern = re.compile(r"\b(fitz|pymupdf)\b", re.IGNORECASE)
    for filename in (
        "urv.spec", "urv_macos.spec", "packaging/build_release.py",
        "packaging/build_macos.py", "requirements.txt", "requirements-win.lock",
        "requirements-build-win.lock",
    ):
        path = ROOT / filename
        if not path.is_file():
            continue
        if legacy_pattern.search(path.read_text(encoding="utf-8-sig")):
            errors.append("{}: legacy PyMuPDF reference remains in packaging/dependencies".format(filename))
    return errors, details


def check_required_modules(trees):
    errors = []
    build_path = ROOT / "packaging" / "build_release.py"
    required = []
    if build_path not in trees:
        return ["packaging/build_release.py: missing"], required
    _source, tree = trees[build_path]
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "REQUIRED_MODULES"
            for target in node.targets
        ):
            if isinstance(node.value, (ast.Tuple, ast.List)):
                required = [
                    item.value for item in node.value.elts
                    if isinstance(item, ast.Constant) and isinstance(item.value, str)
                ]
    for name in ("published_output_check", "pypdf", "release_smoke"):
        if name not in required:
            errors.append("packaging/build_release.py: REQUIRED_MODULES is missing {}".format(name))
    sys.path.insert(0, str(ROOT))
    for name in required:
        try:
            spec = importlib.util.find_spec(name)
            if spec is None:
                errors.append("required module {} has no import spec".format(name))
                continue
            importlib.import_module(name)
        except Exception as error:
            errors.append("required module {} failed to import: {}: {}".format(
                name, type(error).__name__, error))
    return errors, required


def main():
    files = project_files()
    trees, syntax_errors = check_syntax(files)
    undefined_errors = check_undefined_names(files)
    import_errors, allowed_missing = check_missing_imports(trees)
    worker_errors, worker_flags = check_worker_flags(trees)
    module_errors, required_modules = check_required_modules(trees)
    metadata_errors, metadata = check_version_and_packaging_metadata(trees)
    defects = (
        syntax_errors + undefined_errors + import_errors + worker_errors
        + module_errors + metadata_errors
    )
    print("URV static checks ({} Python files)".format(len(files)))
    print("  syntax errors: {}".format(len(syntax_errors)))
    print("  undefined global names: {}".format(len(undefined_errors)))
    print("  missing production imports: {}".format(len(import_errors)))
    if allowed_missing:
        print("  allowed build-only/POSIX imports: {}".format(
            ", ".join("{} ({})".format(name, ", ".join(sorted(paths)))
                      for name, paths in sorted(allowed_missing.items()))))
    print("  worker flags consistent: {} ({})".format(
        "yes" if not worker_errors else "no", ", ".join(worker_flags)))
    print("  required production modules imported: {}/{}".format(
        len(required_modules) - len(module_errors), len(required_modules)))
    print("  version metadata consistent: {} (display {}, file {})".format(
        "yes" if not any("version" in error or "URV_VERSION" in error or "metadata" in error for error in metadata_errors)
        else "no", metadata["display"], metadata["numeric"]))
    print("  third-party license materials present and required: {}".format(metadata["licenses"]))
    print("  packaging config/hooks/version-info verified (source-side): {}".format(
        "yes" if not metadata_errors else "no"))
    for error in defects:
        print("DEFECT: " + error)
    print("RESULT: {}".format("PASS" if not defects else "FAIL"))
    return 0 if not defects else 1


if __name__ == "__main__":
    raise SystemExit(main())
