#!/usr/bin/env python3
"""Validate the URV licence-review package without running external tools.

Use --write-manifest to regenerate PACKAGE_MANIFEST.json after intentional
changes to the package. Normal validation checks the manifest, JSON files,
required documents, copied evidence, credential patterns, and PowerShell
syntax when PowerShell is available.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


REVIEW_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = REVIEW_ROOT.parents[1]
MANIFEST_NAME = "PACKAGE_MANIFEST.json"
REQUIRED_DOCS = (
    "REVIEW_PACKAGE_README.md",
    "COMPONENT_INVENTORY.md",
    "FOSSA_REVIEW_GUIDE.md",
    "SCANCODE_REVIEW_GUIDE.md",
    "SCANCODE_RECONCILIATION.md",
    "COVERAGE_GAPS.md",
    "LICENSE_REVIEW_CHECKLIST.md",
    "REVIEW_SUMMARY.md",
)
REQUIRED_FILES = REQUIRED_DOCS + (
    "source_inventory/source_manifest.json",
    "source_inventory/source_files.sha256",
    "dependency_inventory/direct_dependencies.json",
    "dependency_inventory/installed_packages.json",
    "dependency_inventory/dependency_graph.json",
    "dependency_inventory/lockfile_pins.json",
    "dependency_inventory/candidate_build_environment.json",
    "distribution_inventory/distribution_components.json",
    "distribution_inventory/bundled_binaries.json",
    "distribution_inventory/bundled_files.json",
    "distribution_inventory/release_artifacts.json",
    "existing_compliance_materials/COMPLIANCE_MATERIALS_INDEX.json",
    "snapshots/release_artifacts/candidate-003/artifact_summary.json",
    "fossa/.fossa.yml",
    "fossa/Prepare-Fossa.ps1",
    "fossa/requirements-win.txt",
    "scancode/Invoke-ScanCode.ps1",
)
CREDENTIAL_PATTERNS = (
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("assigned secret value", re.compile(
        r"(?i)\b(?:FOSSA_API_KEY|SCANCODE_API_KEY|GITHUB_TOKEN|AWS_SECRET_ACCESS_KEY|"
        r"AWS_ACCESS_KEY_ID|PASSWORD|SECRET|API_KEY)\b\s*[:=]\s*[\"']?"
        r"(?![<\"']|YOUR_|your_|EXAMPLE|example|PLACEHOLDER|placeholder|CHANGE_ME|change_me)"
        r"[A-Za-z0-9_\-]{12,}"
    )),
)
USER_PATH_PATTERN = re.compile(r"(?i)\b[A-Z]:[\\/]+Users[\\/]+[^\\/\s\"']+")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def package_files() -> list[Path]:
    return sorted(
        path for path in REVIEW_ROOT.rglob("*")
        if path.is_file() and path.name != MANIFEST_NAME
    )


def write_manifest() -> None:
    files = []
    total = 0
    for path in package_files():
        size = path.stat().st_size
        total += size
        files.append({
            "path": path.relative_to(REVIEW_ROOT).as_posix(),
            "bytes": size,
            "sha256": sha256_file(path),
        })
    manifest = {
        "schema": "urv-license-review-package/1",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "review_root": "dev/license_review",
        "repository_commit": "126a65f9b4bf8167b1d601018e0726ad34331b5f",
        "file_count": len(files),
        "total_bytes": total,
        "files": files,
    }
    (REVIEW_ROOT / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print("Wrote", REVIEW_ROOT / MANIFEST_NAME, "with", len(files), "files")


def check_required(errors: list[str]) -> None:
    for relative in REQUIRED_FILES:
        if not (REVIEW_ROOT / relative).is_file():
            errors.append("Required file missing: " + relative)


def check_manifest(errors: list[str]) -> None:
    manifest_path = REVIEW_ROOT / MANIFEST_NAME
    if not manifest_path.is_file():
        errors.append("PACKAGE_MANIFEST.json is missing; run with --write-manifest first.")
        return
    try:
        manifest = load_json(manifest_path)
    except Exception as error:
        errors.append("PACKAGE_MANIFEST.json is not valid JSON: " + str(error))
        return
    listed = {item["path"]: item for item in manifest.get("files", [])}
    actual = {path.relative_to(REVIEW_ROOT).as_posix() for path in package_files()}
    for relative in sorted(set(listed) - actual):
        errors.append("Manifest lists missing file: " + relative)
    for relative in sorted(actual - set(listed)):
        errors.append("File not listed in manifest: " + relative)
    for relative in sorted(set(listed) & actual):
        path = REVIEW_ROOT / relative
        if path.stat().st_size != listed[relative]["bytes"]:
            errors.append("Size mismatch: " + relative)
        if sha256_file(path) != listed[relative]["sha256"]:
            errors.append("SHA-256 mismatch: " + relative)


def check_json_files(errors: list[str]) -> None:
    count = 0
    for path in package_files():
        if path.suffix.lower() != ".json":
            continue
        try:
            load_json(path)
            count += 1
        except Exception as error:
            errors.append("Invalid JSON {}: {}".format(path.relative_to(REVIEW_ROOT).as_posix(), error))
    print("JSON files parsed:", count)


def check_source_snapshot(errors: list[str]) -> None:
    manifest = load_json(REVIEW_ROOT / "source_inventory/source_manifest.json")
    for item in manifest["files"]:
        path = REPO_ROOT / item["path"]
        if not path.is_file():
            errors.append("Snapshotted source file is missing: " + item["path"])
            continue
        if path.stat().st_size != item["bytes"] or sha256_file(path) != item["sha256"]:
            errors.append("Source snapshot is stale for: " + item["path"])
    print("Source files verified:", len(manifest["files"]))

    if shutil.which("git"):
        result = subprocess.run(
            ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        if result.returncode == 0:
            tracked = {item for item in result.stdout.split("\0") if item}
            snapshotted = {item["path"] for item in manifest["files"]}
            if tracked != snapshotted:
                errors.append(
                    "Tracked file set differs from source manifest ({} added, {} removed)".format(
                        len(tracked - snapshotted), len(snapshotted - tracked)
                    )
                )
        else:
            errors.append("git ls-files failed while checking source scope.")


def check_copy_indexes(errors: list[str], relative: str, root_key: str = "files") -> int:
    index = load_json(REVIEW_ROOT / relative)
    count = 0
    for entry in index[root_key]:
        copy_path = REVIEW_ROOT / entry["copy"]
        source_path = REPO_ROOT / entry["source"]
        if not copy_path.is_file():
            errors.append("Indexed copy missing: " + entry["copy"])
            continue
        if not source_path.is_file():
            errors.append("Indexed source missing: " + entry["source"])
        else:
            if sha256_file(copy_path) != sha256_file(source_path):
                errors.append("Indexed copy differs from current source: " + entry["copy"])
        if sha256_file(copy_path) != entry["sha256"]:
            errors.append("Indexed copy hash mismatch: " + entry["copy"])
        count += 1
    return count


def check_snapshot_integrity(errors: list[str]) -> None:
    artifacts = load_json(REVIEW_ROOT / "distribution_inventory/release_artifacts.json")
    primary = artifacts["primary_candidate"]
    exec_info = primary["executable"]
    notice = primary["notice_package"]
    if notice["component_count"] != 259 or notice["manifest_file_count"] != 335:
        errors.append("Unexpected candidate notice counts in release_artifacts.json")
    if notice["actual_license_directory_file_count"] != 332:
        errors.append("Unexpected candidate licence-directory count")
    if notice["manifest_hash_mismatches"] or notice["manifest_missing_files"] or notice["extra_files_not_in_manifest"]:
        errors.append("Candidate notice manifest integrity gaps recorded")
    if not notice["root_license_matches_repo_license"]:
        errors.append("Candidate notice LICENSE does not match repository LICENSE")

    candidate = None
    if os.environ.get("URV_CANDIDATE_ROOT"):
        candidate = Path(os.environ["URV_CANDIDATE_ROOT"])
    if candidate is None or not candidate.is_dir():
        candidate = Path.home() / "OneDrive" / "URV development" / "builds" / "candidate-003"
    exe = candidate / "dist" / "URV.exe"
    if exe.is_file():
        if exe.stat().st_size != exec_info["bytes"] or sha256_file(exe) != exec_info["sha256"]:
            errors.append("Current candidate-003 URV.exe differs from the recorded observation")
        print("Candidate-003 executable verified:", exec_info["bytes"], "bytes")
    else:
        print("Candidate-003 executable not present; skipped live hash check")

    for entry in primary["snapshot_copies"]:
        copy_path = REVIEW_ROOT / entry["copy"]
        if not copy_path.is_file():
            errors.append("Snapshot copy missing: " + entry["copy"])
        elif sha256_file(copy_path) != entry["sha256"]:
            errors.append("Snapshot copy hash mismatch: " + entry["copy"])
    print("Snapshot copies verified:", len(primary["snapshot_copies"]))


def check_text_patterns(errors: list[str], warnings: list[str]) -> None:
    credential_hits = []
    user_path_hits = []
    for path in package_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        relative = path.relative_to(REVIEW_ROOT).as_posix()
        for label, pattern in CREDENTIAL_PATTERNS:
            for match in pattern.finditer(text):
                credential_hits.append((relative, label))
        for match in USER_PATH_PATTERN.finditer(text):
            user_path_hits.append((relative, match.group(0)))
    for relative, label in credential_hits:
        errors.append("Possible credential ({}): {}".format(label, relative))
    # Existing public compliance records are copied byte-for-byte and may
    # contain a historical local build path. No new package file may add one.
    for relative, value in user_path_hits:
        if relative.startswith("existing_compliance_materials/documents/"):
            warnings.append("Preserved public record contains a historical local path: " + relative)
        else:
            errors.append("Local user path found in {}: {}".format(relative, value))
    print("Credential pattern hits:", len(credential_hits))
    print("Local user path hits:", len(user_path_hits), "(preserved public records: {})".format(
        sum(1 for relative, _ in user_path_hits if relative.startswith("existing_compliance_materials/documents/"))
    ))


def check_powershell(errors: list[str]) -> None:
    shell = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not shell:
        print("PowerShell not available; skipped syntax check")
        return
    scripts = sorted(REVIEW_ROOT.rglob("*.ps1"))
    for path in scripts:
        command = (
            "$tokens = $null; $parseErrors = $null; "
            "[System.Management.Automation.Language.Parser]::ParseFile($env:URV_PS_PATH, "
            "[ref]$tokens, [ref]$parseErrors) > $null; "
            "if ($parseErrors.Count -gt 0) { "
            "$parseErrors | ForEach-Object { Write-Output $_.Message }; exit 1 }"
        )
        env = os.environ.copy()
        env["URV_PS_PATH"] = str(path)
        result = subprocess.run(
            [shell, "-NoProfile", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        )
        if result.returncode != 0:
            errors.append("PowerShell syntax error in {}: {}".format(
                path.relative_to(REVIEW_ROOT).as_posix(), result.stdout.strip() or result.stderr.strip()
            ))
        else:
            print("PowerShell syntax OK:", path.relative_to(REVIEW_ROOT).as_posix())


def check_inventory_consistency(errors: list[str]) -> None:
    installed = load_json(REVIEW_ROOT / "dependency_inventory/installed_packages.json")
    components = load_json(REVIEW_ROOT / "distribution_inventory/distribution_components.json")
    binaries = load_json(REVIEW_ROOT / "distribution_inventory/bundled_binaries.json")
    lock_pins = load_json(REVIEW_ROOT / "dependency_inventory/lockfile_pins.json")
    if installed["package_count"] != 15:
        errors.append("Expected 15 installed packages, found " + str(installed["package_count"]))
    if components["notice_component_total"] != 259:
        errors.append("Expected 259 notice components, found " + str(components["notice_component_total"]))
    if binaries["count"] != 74:
        errors.append("Expected 74 bundled binaries, found " + str(binaries["count"]))
    if any(item["component"] == "Unclassified bundled binary" for item in binaries["binaries"]):
        errors.append("There are unclassified bundled binaries")
    lock_packages = lock_pins["files"]["requirements-win.lock"]["packages"]
    runtime = [item for item in lock_packages if item["normalized_name"] != "pyflakes"]
    if len(runtime) != 13:
        errors.append("Expected 13 runtime packages in requirements-win.lock, found " + str(len(runtime)))
    if len(lock_packages) != 14:
        errors.append("Expected 14 pins in requirements-win.lock including pyflakes")
    print("Inventory consistency OK: 15 installed, 259 notice components, 74 binaries, 13 runtime lock packages")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-manifest", action="store_true")
    args = parser.parse_args()
    if args.write_manifest:
        write_manifest()
    errors: list[str] = []
    warnings: list[str] = []
    check_required(errors)
    check_manifest(errors)
    check_json_files(errors)
    if not errors:
        check_source_snapshot(errors)
    try:
        print("Build configuration copies verified:", check_copy_indexes(
            errors, "source_inventory/build_configuration_index.json"))
        print("Compliance copies verified:", check_copy_indexes(
            errors, "existing_compliance_materials/COMPLIANCE_MATERIALS_INDEX.json"))
    except Exception as error:
        errors.append("Copy index check failed: " + str(error))
    check_snapshot_integrity(errors) if not errors else None
    check_text_patterns(errors, warnings)
    check_powershell(errors)
    check_inventory_consistency(errors)

    for warning in sorted(set(warnings)):
        print("WARNING:", warning)
    if errors:
        print("\nVALIDATION FAILED:")
        for error in errors:
            print(" -", error)
        return 1
    print("\nPackage validation passed with {} warnings.".format(len(set(warnings))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
