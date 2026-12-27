#!/usr/bin/env python3
"""Fast, read-only pre-test validation for the URV Python sources.

Checks:
1. Syntax of Python files in dev/, dev/form_extractors/ and dev/packaging/.
2. Undefined names reported by Pyflakes for Python files in dev/ and its
   production subfolders. Unused-import and style diagnostics are ignored.
3. Import failures for production modules in dev/ in an isolated subprocess
   with QT_QPA_PLATFORM=offscreen. Test-only helpers and special runtime-context
   modules are skipped with an explicit reason (see the constants below).

Known unresolved issues are listed in validation_baseline.json. New failures
return a nonzero exit code. Use --strict to fail on known issues as well.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tokenize


ROOT = Path(__file__).resolve().parent
DEFAULT_BASELINE = ROOT / "validation_baseline.json"

# Test-only helpers: not production modules and not safe/meaningful to import
# as part of the application module check.
TEST_SUPPORT_MODULES = {
    "mock_paths": "test helper that locates external mock/reference data",
    "pdf_test_fixtures": "test-only PDF fixture builder",
}

# Production modules that cannot safely be imported independently belong here
# with a reason. They are reported but not counted as import failures. None are
# currently required: Qt modules import under QT_QPA_PLATFORM=offscreen and all
# other production modules are safe to import without creating a QApplication.
IMPORT_CONTEXT_ONLY: dict[str, str] = {}

IMPORT_TIMEOUT_SECONDS = 180
PYFLAKES_MISSING_MESSAGE = (
    "Pyflakes is required for undefined-name validation. Install it with "
    "'python -m pip install -r requirements.txt' (or 'python -m pip install pyflakes==4.1.0')."
)

_IMPORT_DRIVER = r"""
import importlib
import json
import sys
import traceback
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
modules = json.loads(sys.argv[2])
marker = "@@URV_VALIDATE@@"
for name in modules:
    print(marker + json.dumps({"start": name}), flush=True)
    try:
        importlib.import_module(name)
    except BaseException as error:
        frames = traceback.extract_tb(error.__traceback__)
        project = [frame for frame in frames
                   if Path(frame.filename).resolve().is_relative_to(root)]
        frame = project[-1] if project else (frames[-1] if frames else None)
        file_name = ""
        if frame is not None:
            try:
                file_name = Path(frame.filename).resolve().relative_to(root).as_posix()
            except ValueError:
                file_name = str(frame.filename)
        print(marker + json.dumps({
            "module": name,
            "status": "error",
            "error_type": type(error).__name__,
            "message": str(error),
            "name": getattr(error, "name", "") or "",
            "file": file_name,
            "line": (frame.lineno or 0) if frame is not None else 0,
        }), flush=True)
    else:
        print(marker + json.dumps({"module": name, "status": "ok"}), flush=True)
print(marker + json.dumps({"done": True}), flush=True)
"""


class ToolError(RuntimeError):
    """The validator could not run a required check."""


def syntax_files(root: Path) -> list[Path]:
    files = sorted(root.glob("*.py"))
    for folder in ("form_extractors", "packaging"):
        directory = root / folder
        if directory.is_dir():
            files.extend(sorted(directory.glob("*.py")))
    return sorted(dict.fromkeys(files))


def production_modules(root: Path) -> list[str]:
    modules = []
    for path in sorted(root.glob("*.py")):
        if path.name.startswith("test_") or path.stem in TEST_SUPPORT_MODULES:
            continue
        modules.append(path.stem)
    package = root / "form_extractors"
    if (package / "__init__.py").is_file():
        modules.append("form_extractors")
        for path in sorted(package.glob("*.py")):
            if path.name != "__init__.py":
                modules.append("form_extractors." + path.stem)
    return sorted(dict.fromkeys(modules))


def check_syntax(root: Path, files: list[Path]) -> list[dict]:
    issues = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        try:
            with tokenize.open(path) as source:
                text = source.read()
            compile(text, relative, "exec", ast.PyCF_ONLY_AST)
        except SyntaxError as error:
            line = error.lineno or 1
            detail = error.msg or "invalid syntax"
            issues.append({
                "key": "syntax:" + relative, "file": relative, "line": line,
                "column": error.offset or 0, "message": detail,
                "display": "{}:{}: {}".format(relative, line, detail),
            })
        except (OSError, UnicodeError, LookupError) as error:
            issues.append({
                "key": "read:" + relative, "file": relative, "line": 1,
                "column": 0, "message": str(error),
                "display": "{}:1: unable to read source: {}".format(relative, error),
            })
    return issues


def check_undefined_names(root: Path, files: list[Path]) -> list[dict]:
    if importlib.util.find_spec("pyflakes") is None:
        raise ToolError(PYFLAKES_MISSING_MESSAGE)
    paths = [path.relative_to(root).as_posix() for path in files]
    try:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "pyflakes", *paths],
            cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ToolError("Unable to run Pyflakes: {}".format(error)) from error
    if "No module named pyflakes" in (result.stderr or ""):
        raise ToolError(PYFLAKES_MISSING_MESSAGE)
    if result.returncode not in (0, 1):
        raise ToolError("Pyflakes failed: {}".format((result.stderr or result.stdout).strip()))
    issues = []
    pattern = re.compile(r"^(.+?):(\d+):(\d+): (.*)$")
    for line in result.stdout.splitlines():
        match = pattern.match(line)
        if match is None:
            continue
        file_name, line_number, column, message = match.groups()
        if not message.startswith("undefined name "):
            continue
        name_match = re.match(r"undefined name '([^']+)'", message)
        name = name_match.group(1) if name_match else message
        relative = Path(file_name).as_posix()
        issues.append({
            "key": "undefined:{}:{}".format(relative, name),
            "file": relative, "line": int(line_number), "column": int(column),
            "message": message, "name": name,
            "display": "{}:{}: {}".format(relative, line_number, message),
        })
    return issues


def check_imports(root: Path, modules: list[str]) -> dict:
    skipped = {name: IMPORT_CONTEXT_ONLY[name] for name in modules if name in IMPORT_CONTEXT_ONLY}
    to_check = [name for name in modules if name not in skipped]
    project_names = {path.stem for path in root.glob("*.py")} | {"form_extractors"}
    environment = os.environ.copy()
    environment["QT_QPA_PLATFORM"] = "offscreen"
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    failures = []
    marker = "@@URV_VALIDATE@@"
    started = None
    completed = False
    with tempfile.TemporaryDirectory(prefix="urv-validate-") as runtime:
        environment["XDG_RUNTIME_DIR"] = runtime
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-c", _IMPORT_DRIVER, str(root), json.dumps(to_check)],
                cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=IMPORT_TIMEOUT_SECONDS, env=environment,
            )
        except subprocess.TimeoutExpired:
            failures.append({
                "key": "import-probe:timeout", "module": started or "",
                "category": "import-probe", "file": "", "line": 0,
                "display": "Import check timed out after {} seconds (last module: {}).".format(
                    IMPORT_TIMEOUT_SECONDS, started or "unknown"),
            })
            return {"checked": len(to_check), "skipped": skipped, "failures": failures}
        except OSError as error:
            raise ToolError("Unable to start the import check subprocess: {}".format(error)) from error
    messages = []
    for line in result.stdout.splitlines():
        if line.startswith(marker):
            try:
                messages.append(json.loads(line[len(marker):]))
            except json.JSONDecodeError:
                pass
    for message in messages:
        if "start" in message:
            started = message["start"]
        elif message.get("done"):
            completed = True
        elif message.get("status") == "error":
            module = message["module"]
            error_type = message.get("error_type", "")
            raw_message = message.get("message", "")
            normalized_message = raw_message.replace(str(root), "<root>")
            file_name = message.get("file", "")
            line_number = int(message.get("line") or 0)
            imported_name = ""
            import_source = ""
            symbol_match = re.search(r"cannot import name '([^']+)' from '([^']+)'", raw_message)
            if error_type == "ImportError" and symbol_match:
                imported_name, import_source = symbol_match.groups()
                category = "broken-import"
                key = "import:{}:{}:{}".format(module, imported_name, import_source)
                display = "{}:{}: cannot import name '{}' from '{}'".format(
                    file_name or module + ".py", line_number, imported_name, import_source)
            elif error_type == "ModuleNotFoundError":
                missing = message.get("name") or raw_message
                top_level = str(missing).split(".")[0]
                if top_level in project_names:
                    category = "broken-import"
                    key = "import:{}:missing-module:{}".format(module, missing)
                    display = "{}:{}: missing project module '{}'".format(file_name or module + ".py", line_number, missing)
                else:
                    category = "dependency"
                    key = "dependency:{}:missing-module:{}".format(module, top_level)
                    display = "{}:{}: missing dependency '{}'".format(file_name or module + ".py", line_number, top_level)
            else:
                category = "broken-import"
                key = "import:{}:{}:{}".format(module, error_type, normalized_message.splitlines()[0][:160])
                display = "{}:{}: {}: {}".format(
                    file_name or module + ".py", line_number, error_type or "ImportError", normalized_message)
            failures.append({
                "key": key, "module": module, "category": category, "file": file_name,
                "line": line_number, "message": normalized_message, "display": display,
            })
    if not completed:
        detail = "exit code {}".format(result.returncode)
        stderr_text = (result.stderr or "").strip().splitlines()
        if stderr_text:
            detail += ": " + stderr_text[-1]
        failures.append({
            "key": "import-probe:crash", "module": started or "", "category": "import-probe",
            "file": "", "line": 0,
            "display": "Import check did not complete while importing '{}' ({}).".format(
                started or "unknown", detail),
        })
    return {"checked": len(to_check), "skipped": skipped, "failures": failures}


def load_baseline(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ToolError("Unable to read validation baseline {}: {}".format(path, error)) from error
    issues = data.get("issues", {}) if isinstance(data, dict) else None
    if not isinstance(issues, dict) or any(
            not isinstance(key, str) or not isinstance(value, str) for key, value in issues.items()):
        raise ToolError("Invalid validation baseline file: {}".format(path))
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--strict", action="store_true", help="fail when only known baseline issues remain")
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root = ROOT
    baseline_path = args.baseline
    try:
        baseline = load_baseline(baseline_path)
        files = syntax_files(root)
        syntax_issues = check_syntax(root, files)
        undefined_issues = check_undefined_names(root, files)
        modules = production_modules(root)
        imports = check_imports(root, modules)
    except ToolError as error:
        if args.json:
            print(json.dumps({"passed": False, "tool_error": str(error)}))
        else:
            print("URV pre-test validation could not run: {}".format(error), file=sys.stderr)
        return 2

    findings = list(syntax_issues) + list(undefined_issues) + list(imports["failures"])
    observed = set()
    known = []
    new = []
    for finding in findings:
        key = finding["key"]
        if key in baseline:
            observed.add(key)
            finding = dict(finding, baseline_reason=baseline[key])
            known.append(finding)
        else:
            new.append(finding)
    resolved_baseline = sorted(set(baseline) - observed)
    passed = not new and (not args.strict or not known)
    report = {
        "root": str(root), "baseline": str(baseline_path), "passed": passed,
        "strict": args.strict, "syntax_checked": len(files), "syntax_errors": syntax_issues,
        "undefined_checked": len(files), "undefined_names": undefined_issues,
        "imports_checked": imports["checked"], "imports_skipped": imports["skipped"],
        "import_failures": imports["failures"],
        "known_issues": known, "new_failures": new, "resolved_baseline": resolved_baseline,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("URV pre-test validation")
        print("Syntax: {} file(s) checked, {} error(s)".format(len(files), len(syntax_issues)))
        undefined_known = sum(1 for item in known if item["key"].startswith("undefined:"))
        print("Undefined names: {} found, {} known unresolved".format(
            len(undefined_issues), undefined_known))
        import_known = sum(1 for item in known if item["key"].startswith("import:"))
        print("Imports: {} module(s) checked, {} failure(s), {} known unresolved".format(
            imports["checked"], len(imports["failures"]), import_known))
        if imports["skipped"]:
            for name, reason in sorted(imports["skipped"].items()):
                print("  skipped {}: {}".format(name, reason))
        if known:
            print("Known unresolved issues (validation_baseline.json):")
            for finding in known:
                print("  {} [{}]".format(finding["display"], finding["baseline_reason"]))
        if new:
            print("New failures:")
            for finding in new:
                print("  {}: {}".format(finding.get("category", finding["key"].split(":", 1)[0]), finding["display"]))
        for key in resolved_baseline:
            print("Resolved baseline issue (remove from baseline): {}".format(key))
        if new:
            print("FAILED: {} new validation failure(s).".format(len(new)))
        elif args.strict and known:
            print("FAILED: {} known unresolved issue(s) (strict mode).".format(len(known)))
        elif known:
            print("PASSED with {} known unresolved issue(s).".format(len(known)))
        else:
            print("PASSED: no syntax, undefined-name, or import failures.")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
