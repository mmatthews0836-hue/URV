#!/usr/bin/env python3
"""Build the read-only URV licence-review snapshot.

This script writes only under dev/license_review/. It does not change
production code, dependencies, packaging configuration, or existing records.
Run it with the URV development environment:

    .venv\\Scripts\\python.exe -B license_review\\tools\\build_snapshot.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlparse


SCHEMA_VERSION = "urv-license-review-snapshot/1"
TOOL_ROOT = "dev/license_review"
NORMALIZE_RE = re.compile(r"[-_.]+")

COPY_BUILD_CONFIG = (
    ".gitignore",
    "dev/.gitattributes",
    "dev/requirements.txt",
    "dev/requirements-win.lock",
    "dev/requirements-build-win.lock",
    "dev/requirements-build-macos.lock",
    "dev/urv.spec",
    "dev/urv_macos.spec",
    "dev/build_release.bat",
    "dev/build_release.ps1",
    "dev/packaging/build_release.py",
    "dev/packaging/notice_package.py",
    "dev/packaging/build_macos.py",
    "dev/packaging/rthook_worker_stdio.py",
    "dev/packaging/version_info.txt",
    "dev/packaging/generate_icon.py",
    "dev/static_checks.py",
    "dev/validate_code.py",
    "dev/run_tests.py",
    "dev/validation_baseline.json",
)

COMPLIANCE_COPY = (
    "README.md",
    "LICENSE",
    "dev/docs/DECISIONS.md",
    "dev/docs/RELEASE_BUILD.md",
    "dev/docs/CANDIDATE_001_ARTIFACT_INSPECTION.md",
    "dev/docs/LICENSE_AUDIT_SUMMARY.md",
    "dev/docs/LICENSE_COMPLIANCE_GAPS.md",
    "dev/docs/LICENSE_REMEDIATION_PLAN.md",
    "dev/docs/THIRD_PARTY_LICENSE_AUDIT.md",
    "dev/ThirdPartyLicenses/README.txt",
    "dev/ThirdPartyLicenses/Qt/SOURCE-OFFER.md",
    "dev/ThirdPartyLicenses/Qt/BUILD-AND-RELINK.md",
    "dev/ThirdPartyLicenses/Qt/third-party/README.md",
    "dev/ThirdPartyLicenses/Qt/third-party/MPL-2.0-SOURCE-STATEMENT.md",
    "dev/ThirdPartyLicenses/Qt/third-party/LGPL-OBLIGATIONS.md",
    "dev/ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
    "dev/ThirdPartyLicenses/Qt/third-party/components.json",
    "dev/ThirdPartyLicenses/mtdxpdf/third-party/components.json",
    "dev/ThirdPartyLicenses/cryptography/third-party/components.json",
    "dev/ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md",
)

SBOM_COPY = (
    "dev/ThirdPartyLicenses/Qt/third-party/sboms/qtbase-6.12.0.cdx.json",
    "dev/ThirdPartyLicenses/Qt/third-party/sboms/qtimageformats-6.12.0.cdx.json",
    "dev/ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json",
    "dev/ThirdPartyLicenses/cryptography/sboms/sbom.json",
    "dev/ThirdPartyLicenses/cryptography/sboms/cryptography-rust.cyclonedx.json",
)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def copy_file(source: Path, destination: Path) -> dict:
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.is_symlink():
        raise ValueError("Refusing to copy symbolic link: " + str(source))
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return {
        "source": source.as_posix(),
        "copy": destination.as_posix(),
        "bytes": destination.stat().st_size,
        "sha256": sha256_file(destination),
    }


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=repo, check=check, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


def normalize_name(name: str) -> str:
    return NORMALIZE_RE.sub("-", name).strip().lower()


def display_path(path: Path, repo: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(repo.resolve()).as_posix()
    except ValueError:
        home = Path.home().resolve()
        try:
            return "%USERPROFILE%/" + resolved.relative_to(home).as_posix()
        except ValueError:
            return "external/" + resolved.name


def parse_requirement_line(line: str) -> str | None:
    text = line.strip()
    if not text or text.startswith("#") or text.startswith("--"):
        return None
    if text.endswith("\\"):
        text = text[:-1].strip()
    if "==" not in text:
        return None
    name = text.split("==", 1)[0].split("[", 1)[0].strip()
    return name or None


def parse_requirements(path: Path) -> list[dict]:
    items = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        name = parse_requirement_line(raw)
        if not name:
            continue
        text = raw.strip().rstrip("\\").strip()
        version = text.split("==", 1)[1].split(";", 1)[0].split()[0].strip()
        extras = ""
        if "[" in text.split("==", 1)[0]:
            extras = text.split("[", 1)[1].split("]", 1)[0]
        current_hashes = []
        # A requirement can span several lines with --hash entries. Walk forward.
        index = line_number
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        while True:
            for match in re.finditer(r"--hash=sha256:([0-9a-fA-F]{64})", lines[index - 1]):
                current_hashes.append(match.group(1).lower())
            if not lines[index - 1].rstrip().endswith("\\") or index >= len(lines):
                break
            index += 1
        items.append({
            "name": name,
            "normalized_name": normalize_name(name),
            "version": version,
            "extras": extras,
            "hashes": current_hashes,
            "line": line_number,
        })
    return items


def parse_requirement_spec(spec: str) -> dict | None:
    text = spec.strip()
    if not text:
        return None
    marker = ""
    if ";" in text:
        text, marker = text.split(";", 1)
        marker = marker.strip()
    match = re.match(r"^\s*([A-Za-z0-9_.-]+)", text)
    if not match:
        return None
    name = match.group(1)
    extras = []
    extra_match = re.search(r"\[([^\]]+)\]", text)
    if extra_match:
        extras = [part.strip() for part in extra_match.group(1).split(",") if part.strip()]
    rest = text[match.end():].strip()
    return {
        "name": name,
        "normalized_name": normalize_name(name),
        "specifier": rest,
        "marker": marker,
        "extras": extras,
        "is_extra": "extra ==" in marker,
    }


def build_repository_and_source(repo: Path, out: Path) -> dict:
    source_dir = out / "source_inventory"
    source_dir.mkdir(parents=True, exist_ok=True)
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    branch = git(repo, "branch", "--show-current").stdout.strip()
    upstream = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}", check=False)
    upstream_text = upstream.stdout.strip() if upstream.returncode == 0 else ""
    all_status = git(repo, "status", "--porcelain=v1", "--untracked-files=all").stdout.splitlines()
    status = []
    review_package_entries = []
    for line in all_status:
        path_text = line[3:].strip().strip('"') if len(line) >= 4 else ""
        if path_text == TOOL_ROOT or path_text.startswith(TOOL_ROOT + "/"):
            review_package_entries.append(line)
        else:
            status.append(line)
    tracked = [item for item in git(repo, "ls-files", "-z").stdout.split("\0") if item]
    status_codes = {}
    for line in status:
        if len(line) >= 4:
            status_codes[line[3:].strip()] = line[:2].strip()
    files = []
    missing = []
    total_bytes = 0
    sha_lines = []
    for relative in sorted(tracked):
        path = repo / relative
        if not path.is_file():
            missing.append(relative)
            continue
        digest = sha256_file(path)
        size = path.stat().st_size
        total_bytes += size
        files.append({
            "path": relative,
            "bytes": size,
            "sha256": digest,
            "git_status": "modified" if relative in status_codes else "clean",
        })
        sha_lines.append(f"{digest}  {relative}")
    (source_dir / "source_files.sha256").write_text("\n".join(sha_lines) + "\n", encoding="utf-8", newline="\n")
    manifest = {
        "schema": SCHEMA_VERSION,
        "generated_at_utc": utc_now(),
        "repository": {
            "root_label": "URV development repository (local clone)",
            "commit": commit,
            "commit_short": commit[:7],
            "branch": branch,
            "upstream": upstream_text or None,
            "remote_main_publication": "https://github.com/mmatthews0836-hue/URV",
            "uncommitted_changes_status": "dirty" if status else "clean",
            "status_porcelain_lines": status,
            "changed_tracked_files": sorted(status_codes),
            "pre_existing_untracked_files": sorted(
                path for path, code in status_codes.items() if code == "??"
            ),
            "review_package_untracked_entries_omitted": len(review_package_entries),
            "missing_tracked_files": missing,
        },
        "scope": {
            "included": "All Git-tracked files in the working tree, hashed at current content.",
            "excluded": [
                ".git/ (Git internals)",
                "dev/.venv/ (virtual environment)",
                "__pycache__/ and *.pyc (generated caches)",
                ".freebuff/ (local tool state)",
                "dev/license_review/ (this review package; see PACKAGE_MANIFEST.json)",
            ],
        },
        "tracked_file_count": len(files),
        "total_bytes": total_bytes,
        "files": files,
    }
    write_json(source_dir / "source_manifest.json", manifest)

    build_index = []
    build_dest_root = source_dir / "build_configuration"
    for relative in COPY_BUILD_CONFIG:
        source = repo / relative
        destination = build_dest_root / relative
        entry = copy_file(source, destination)
        entry["source"] = relative
        entry["copy"] = destination.relative_to(out).as_posix()
        build_index.append(entry)
    write_json(source_dir / "build_configuration_index.json", {
        "schema": SCHEMA_VERSION,
        "description": "Exact copies of build, packaging, validation, and lock configuration files.",
        "files": build_index,
    })
    return manifest


def collect_distributions(out: Path, repo: Path) -> None:
    dep_dir = out / "dependency_inventory"
    meta_root = dep_dir / "package_metadata"
    lock_root = dep_dir / "lockfiles"
    lock_root.mkdir(parents=True, exist_ok=True)
    dev = repo / "dev"

    direct_path = dev / "requirements.txt"
    win_lock = dev / "requirements-win.lock"
    build_lock = dev / "requirements-build-win.lock"
    mac_lock = dev / "requirements-build-macos.lock"

    direct_items = parse_requirements(direct_path)
    lock_items = parse_requirements(win_lock)
    build_items = parse_requirements(build_lock)
    mac_items = parse_requirements(mac_lock)

    for source in (direct_path, win_lock, build_lock, mac_lock):
        destination = lock_root / source.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    direct_names = {item["normalized_name"] for item in direct_items}
    runtime_names = {item["normalized_name"] for item in lock_items}
    build_added_names = {item["normalized_name"] for item in build_items} - runtime_names
    dev_only_names = {"pyflakes"}

    direct = []
    for item in direct_items:
        name = item["normalized_name"]
        if name in dev_only_names:
            scope = "development/build validation only"
        else:
            scope = "direct runtime dependency"
        direct.append({
            **item,
            "scope": scope,
            "source": "dev/requirements.txt",
            "declared_direct": True,
        })
    direct_file = {
        "schema": SCHEMA_VERSION,
        "source": "dev/requirements.txt",
        "requirements": direct,
        "notes": {
            "runtime_direct_count": sum(1 for x in direct if x["scope"] == "direct runtime dependency"),
            "development_direct_count": sum(1 for x in direct if x["scope"] != "direct runtime dependency"),
            "pypdf_extras_note": "requirements.txt uses pypdf[crypto]; the extra is satisfied by cryptography.",
            "pyflakes_note": "pyflakes==4.1.0 is a development/build validation tool and is excluded from the bundled runtime.",
        },
    }
    write_json(dep_dir / "direct_dependencies.json", direct_file)

    lockfile_pins = {
        "schema": SCHEMA_VERSION,
        "files": {
            "requirements-win.lock": {
                "purpose": "Windows x64 runtime and validation closure used for the release build",
                "packages": lock_items,
            },
            "requirements-build-win.lock": {
                "purpose": "Windows build and packaging toolchain; includes requirements-win.lock via -r",
                "packages": build_items,
                "additional_build_only_packages": sorted(build_added_names),
            },
            "requirements-build-macos.lock": {
                "purpose": "Development-only macOS build lock; not used for the Windows release",
                "packages": mac_items,
            },
        },
    }
    write_json(dep_dir / "lockfile_pins.json", lockfile_pins)

    try:
        pip_check = subprocess.run(
            [sys.executable, "-B", "-m", "pip", "check"],
            cwd=dev, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        pip_text = pip_check.stdout + pip_check.stderr
        pip_status = {"returncode": pip_check.returncode, "output": pip_text.strip()}
    except OSError as error:
        pip_status = {"returncode": None, "output": "pip check could not run: " + str(error)}
    (dep_dir / "pip_check.txt").write_text(
        f"returncode: {pip_status['returncode']}\n{pip_status['output']}\n",
        encoding="utf-8", newline="\n",
    )

    installed = []
    for dist in sorted(metadata.distributions(), key=lambda item: item.metadata.get("Name", "").lower()):
        name = dist.metadata.get("Name", "")
        normalized = normalize_name(name)
        dist_path = Path(getattr(dist, "_path", dist.locate_file("")))
        metadata_destination = meta_root / normalized
        metadata_destination.mkdir(parents=True, exist_ok=True)
        copied = []
        for filename in ("METADATA", "WHEEL", "INSTALLER", "direct_url.json"):
            candidate = dist_path / filename
            if candidate.is_file():
                target = metadata_destination / filename
                shutil.copy2(candidate, target)
                copied.append({
                    "file": target.relative_to(out).as_posix(),
                    "bytes": target.stat().st_size,
                    "sha256": sha256_file(target),
                })
        license_files = []
        if dist.files:
            for item in dist.files:
                parts = item.parts
                if any(part.casefold() in {"license", "licenses", "licence", "licences"} for part in parts) or item.name.casefold().startswith(("license", "licence", "copying", "notice")):
                    license_files.append(item.as_posix())
        if normalized in runtime_names and normalized not in dev_only_names:
            distribution_scope = "runtime - bundled in candidate-003"
            distributed = True
        elif normalized == "pyflakes":
            distribution_scope = "development/build validation only - not bundled"
            distributed = False
        elif normalized == "pip":
            distribution_scope = "environment tooling - not bundled"
            distributed = False
        elif normalized in build_added_names:
            distribution_scope = "build tooling - not bundled as a Python package"
            distributed = False
        else:
            distribution_scope = "installed but not in runtime manifest"
            distributed = False
        installed.append({
            "name": name,
            "normalized_name": normalized,
            "version": dist.version,
            "scope": distribution_scope,
            "distributed_in_candidate_003": distributed,
            "direct_requirement": normalized in direct_names and normalized not in dev_only_names,
            "development_only": normalized in dev_only_names,
            "in_runtime_lock": normalized in runtime_names,
            "in_windows_build_lock": normalized in ({x["normalized_name"] for x in build_items}),
            "in_macos_build_lock": normalized in ({x["normalized_name"] for x in mac_items}),
            "metadata": {
                "license_expression": dist.metadata.get("License-Expression"),
                "license_field": dist.metadata.get("License"),
                "license_classifiers": [
                    value for value in dist.metadata.get_all("Classifier", [])
                    if value.startswith("License")
                ],
                "requires_dist": list(dist.requires or []),
                "requires_python": dist.metadata.get("Requires-Python"),
                "home_page": dist.metadata.get("Home-page"),
                "project_urls": list(dist.metadata.get_all("Project-URL") or []),
                "declared_license_files": list(dist.metadata.get_all("License-File") or []),
                "installer": (dist.read_text("INSTALLER") or "").strip() or None,
                "dist_info_directory": dist_path.name,
                "installed_files_count": len(dist.files or []),
                "candidate_license_files": sorted(set(license_files)),
            },
            "copied_metadata": copied,
        })
    write_json(dep_dir / "installed_packages.json", {
        "schema": SCHEMA_VERSION,
        "interpreted_with": sys.executable,
        "python_version": sys.version.split()[0],
        "environment_note": "Read-only inspection of dev/.venv. Absolute interpreter path is omitted.",
        "pip_check": pip_status,
        "packages": installed,
        "package_count": len(installed),
    })

    candidate_build_components = None
    candidate_root = find_candidate_root(repo)
    if candidate_root and (candidate_root / "build" / "release" / "components.json").is_file():
        candidate_build_components = json.loads(
            (candidate_root / "build" / "release" / "components.json").read_text(encoding="utf-8-sig")
        )
    if candidate_build_components is not None:
        build_environment = []
        for item in candidate_build_components:
            normalized = normalize_name(item["name"])
            build_environment.append({
                "name": item["name"],
                "normalized_name": normalized,
                "version": item["version"],
                "runtime_package_in_requirements_win_lock": normalized in runtime_names,
                "dev_validation_only": normalized == "pyflakes",
                "build_tooling": normalized not in runtime_names and normalized != "pyflakes",
                "evidence": "candidate-003 build/release/components.json",
            })
        write_json(dep_dir / "candidate_build_environment.json", {
            "schema": SCHEMA_VERSION,
            "source": "candidate-003 build/release/components.json",
            "note": "Build-environment inventory; not all listed packages are shipped as Python packages.",
            "packages": build_environment,
        })

    graph_nodes = {}
    for item in installed:
        graph_nodes[item["normalized_name"]] = {
            "name": item["name"],
            "version": item["version"],
            "scope": item["scope"],
            "installed_in_dev_venv": True,
            "distributed_in_candidate_003": item["distributed_in_candidate_003"],
        }
    build_versions = {normalize_name(item["name"]): item["version"] for item in (candidate_build_components or [])}
    for normalized in sorted(build_added_names):
        graph_nodes.setdefault(normalized, {
            "name": normalized,
            "version": build_versions.get(normalized, "version in requirements-build-win.lock"),
            "scope": "build tooling - not bundled as a Python package",
            "installed_in_dev_venv": False,
            "distributed_in_candidate_003": False,
        })
    if "pip" not in graph_nodes:
        graph_nodes["pip"] = {
            "name": "pip", "version": build_versions.get("pip", "see build environment"),
            "scope": "environment tooling - not bundled",
            "installed_in_dev_venv": True, "distributed_in_candidate_003": False,
        }
    edges = []
    for item in installed:
        for spec in item["metadata"]["requires_dist"]:
            parsed = parse_requirement_spec(spec)
            if not parsed:
                continue
            target = parsed["normalized_name"]
            edges.append({
                "from": item["normalized_name"],
                "to": target,
                "requirement": spec,
                "specifier": parsed["specifier"],
                "marker": parsed["marker"],
                "extras": parsed["extras"],
                "optional_extra": parsed["is_extra"],
                "target_installed_in_dev_venv": target in graph_nodes and graph_nodes[target]["installed_in_dev_venv"],
            })
    write_json(dep_dir / "dependency_graph.json", {
        "schema": SCHEMA_VERSION,
        "note": "Edges come from installed distribution Requires-Dist metadata. Build-only packages that are not installed in dev/.venv have no locally determinable edges; their versions come from the lockfile or candidate build metadata.",
        "nodes": graph_nodes,
        "edges": edges,
        "runtime_roots": sorted(direct_names - dev_only_names),
        "development_roots": sorted(dev_only_names),
        "build_only_locked_packages": sorted(build_added_names),
    })


def find_candidate_root(repo: Path) -> Path | None:
    candidates = []
    env_value = os.environ.get("URV_CANDIDATE_ROOT")
    if env_value:
        candidates.append(Path(env_value))
    candidates.extend([
        Path.home() / "OneDrive" / "URV development" / "builds" / "candidate-003",
        repo.parent / "URV-builds" / "candidate-003",
    ])
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def reason_for_binary(name: str) -> dict:
    lower = name.casefold()
    base = lower.rsplit("/", 1)[-1]
    parts = lower.split("/")
    if lower.startswith("pyside6/"):
        if base in {"msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll"}:
            return {
                "component": "Microsoft Visual C++ runtime (wheel copy)",
                "version": "14.44.35211.0",
                "evidence": "ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md; F-05 technical record",
                "license_status": "Microsoft Software License Terms; D-5 open",
            }
        if base == "opengl32sw.dll":
            return {
                "component": "Qt graphics fallback: Mesa llvmpipe / LLVM",
                "version": "Mesa 11.2.2 / LLVM 3.6.2",
                "evidence": "ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
                "license_status": "Notices present; F-02 technical record",
            }
        if base in {"qt6pdf.dll", "qt6pdfwidgets.dll", "qtpdf.pyd", "qtpdfwidgets.pyd"}:
            return {
                "component": "Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140)",
                "version": "6.140.0",
                "evidence": "ThirdPartyLicenses/Qt/third-party/README.md; candidate inspection record",
                "license_status": "LGPL-3.0 option plus Qt PDF third-party notices; D-3/D-4 open",
            }
        if base.startswith("qt6") or base.startswith("qt") and base.endswith(".pyd"):
            return {
                "component": "Qt / PySide6 (Essentials 6.12.0)",
                "version": "6.12.0",
                "evidence": "ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
                "license_status": "LGPL-3.0 option plus Qt third-party notices; D-3/D-4 open",
            }
        if base == "pyside6.abi3.dll":
            return {
                "component": "PySide6 bindings support library",
                "version": "6.12.0",
                "evidence": "ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
                "license_status": "LGPL-3.0 option; D-3 open",
            }
        if base.startswith("q") and base.endswith(".dll"):
            plugin_name = base
            if plugin_name == "qjpeg.dll":
                component = "Qt imageformat plugin (qjpeg; libjpeg-turbo)"
            elif plugin_name == "qtiff.dll":
                component = "Qt imageformat plugin (qtiff; libtiff)"
            elif plugin_name == "qwebp.dll":
                component = "Qt imageformat plugin (qwebp; libwebp)"
            else:
                component = "Qt plugin: " + plugin_name
            return {
                "component": component,
                "version": "Qt 6.12.0",
                "evidence": "ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
                "license_status": "Covered by Qt notice set; D-3/D-4 open",
            }
        return {
            "component": "PySide6 bundled binary",
            "version": "6.12.0 package",
            "evidence": "candidate-003 build metadata",
            "license_status": "See Qt/PySide6 records",
        }
    if lower.startswith("shiboken6/"):
        if base in {"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"}:
            return {
                "component": "Microsoft Visual C++ runtime (wheel copy)",
                "version": "14.44.35211.0",
                "evidence": "ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md",
                "license_status": "Microsoft Software License Terms; D-5 open",
            }
        return {
            "component": "shiboken6 / Qt bindings support",
            "version": "6.12.0",
            "evidence": "ThirdPartyLicenses/Qt/third-party/SHIPPED-INVENTORY.md",
            "license_status": "LGPL-3.0 option; D-3 open",
        }
    if lower == "pypdfium2_raw/pdfium.dll":
        return {
            "component": "PDFium (via pypdfium2)",
            "version": "pypdfium2 5.16.0",
            "evidence": "ThirdPartyLicenses/pypdfium2/",
            "license_status": "BSD-3-Clause and bundled component notices; F-12 open",
        }
    if lower == "dxpdf/_native.pyd":
        return {
            "component": "mtdxpdf / dxpdf native engine (Rust + Skia)",
            "version": "mtdxpdf 0.4.0",
            "evidence": "ThirdPartyLicenses/mtdxpdf/",
            "license_status": "MIT plus SBOM/Skia notices; legal review open (F-03)",
        }
    if lower == "cryptography/hazmat/bindings/_rust.pyd":
        return {
            "component": "cryptography native extension (OpenSSL 4.1.1 + Rust crates)",
            "version": "cryptography 51.0.1",
            "evidence": "ThirdPartyLicenses/cryptography/",
            "license_status": "Apache-2.0 OR BSD-3-Clause plus notices; legal review open (F-04/D-7)",
        }
    if base.startswith("_cffi_backend"):
        return {
            "component": "cffi native extension",
            "version": "cffi 2.1.1",
            "evidence": "ThirdPartyLicenses/cffi/",
            "license_status": "MIT-0",
        }
    if base in {"libcrypto-3.dll", "libssl-3.dll"}:
        return {
            "component": "OpenSSL (CPython runtime copy)",
            "version": "3.5.9",
            "evidence": "ThirdPartyLicenses/OpenSSL/LICENSE.txt; F-09 open",
            "license_status": "Apache-2.0; exact build/NOTICE verification open (F-09)",
        }
    if base == "sqlite3.dll":
        return {
            "component": "SQLite (CPython runtime)",
            "version": "3.53.4",
            "evidence": "ThirdPartyLicenses/SQLite/NOTICE.txt",
            "license_status": "Public domain",
        }
    if base in {"libffi-8.dll", "python315.dll", "python3.dll"} or base.endswith(".pyd"):
        return {
            "component": "CPython runtime or standard-library extension",
            "version": "CPython 3.15.2 (individual incorporated library versions partly open under F-10)",
            "evidence": "ThirdPartyLicenses/Python/LICENSE.txt",
            "license_status": "PSF-2.0 plus incorporated notices; F-10 open",
        }
    if base in {"vcruntime140.dll", "vcruntime140_1.dll"}:
        return {
            "component": "Microsoft Visual C++ runtime (PythonCore copy)",
            "version": "14.51.36247.0",
            "evidence": "ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md",
            "license_status": "Microsoft Software License Terms; D-5 open",
        }
    return {
        "component": "Unclassified bundled binary",
        "version": "not recorded",
        "evidence": "candidate-003 build metadata",
        "license_status": "Review required",
    }


def get_powershell_artifact_info(path: Path) -> dict | None:
    if os.name != "nt":
        return None
    script = (
        "$v = (Get-Item -LiteralPath $env:URV_TARGET).VersionInfo; "
        "$s = Get-AuthenticodeSignature -LiteralPath $env:URV_TARGET; "
        "[pscustomobject]@{"
        "FileVersion=[string]$v.FileVersion; ProductVersion=[string]$v.ProductVersion; "
        "FileDescription=[string]$v.FileDescription; CompanyName=[string]$v.CompanyName; "
        "LegalCopyright=[string]$v.LegalCopyright; Status=[string]$s.Status; "
        "StatusMessage=[string]$s.StatusMessage; SignatureType=[string]$s.SignatureType; "
        "Signer=[string]$s.SignerCertificate.Subject; Issuer=[string]$s.SignerCertificate.Issuer; "
        "NotAfter=[string]$s.SignerCertificate.NotAfter; "
        "TimeStamper=[string]$s.TimeStamperCertificate.Subject"
        "} | ConvertTo-Json -Compress"
    )
    env = os.environ.copy()
    env["URV_TARGET"] = str(path)
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        raw = result.stdout.strip()
        return json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return None


def collect_distribution(repo: Path, out: Path, candidate_root: Path) -> None:
    dist_dir = out / "distribution_inventory"
    dist_dir.mkdir(parents=True, exist_ok=True)
    snapshot_root = out / "snapshots" / "release_artifacts" / "candidate-003"
    build_source = candidate_root / "build" / "release"
    notice_source = candidate_root / "dist" / "THIRD-PARTY-NOTICES"
    exe_source = candidate_root / "dist" / "URV.exe"

    snapshot_copies = []
    for name in ("URV.exe.sha256", "signature-status.txt", "components.json", "bundled-resources.json"):
        entry = copy_file(build_source / name, snapshot_root / "build_release" / name)
        entry["source"] = "candidate-003/build/release/" + name
        entry["copy"] = (snapshot_root / "build_release" / name).relative_to(out).as_posix()
        snapshot_copies.append(entry)
    for name in ("LICENSE", "README.md", "THIRD-PARTY-LICENSES.md", "manifest.json"):
        entry = copy_file(notice_source / name, snapshot_root / "notice_package" / name)
        entry["source"] = "candidate-003/dist/THIRD-PARTY-NOTICES/" + name
        entry["copy"] = (snapshot_root / "notice_package" / name).relative_to(out).as_posix()
        snapshot_copies.append(entry)

    recorded_hash_text = (build_source / "URV.exe.sha256").read_text(encoding="utf-8-sig").strip()
    recorded_hash = recorded_hash_text.split()[0]
    recorded_status = (build_source / "signature-status.txt").read_text(encoding="utf-8-sig").strip()
    observed_hash = sha256_file(exe_source)
    observed_size = exe_source.stat().st_size
    artifact_info = get_powershell_artifact_info(exe_source)

    manifest = json.loads((notice_source / "manifest.json").read_text(encoding="utf-8-sig"))
    notice_files_actual = sorted(
        path.relative_to(notice_source).as_posix()
        for path in notice_source.rglob("*") if path.is_file()
    )
    manifest_files = {item["path"]: item for item in manifest.get("files", [])}
    hash_mismatches = []
    missing_listed = []
    for relative, item in manifest_files.items():
        target = notice_source / relative
        if not target.is_file():
            missing_listed.append(relative)
        elif sha256_file(target) != item["sha256"]:
            hash_mismatches.append(relative)
    extra_files = sorted(set(notice_files_actual) - set(manifest_files) - {"manifest.json"})

    from collections import Counter
    scope_counts = Counter(item.get("scope") for item in manifest.get("components", []))
    license_dir = notice_source / "licenses"
    actual_license_files = sum(1 for path in license_dir.rglob("*") if path.is_file())
    root_license = repo / "LICENSE"
    notice_license = notice_source / "LICENSE"
    license_match = (
        root_license.is_file() and notice_license.is_file()
        and sha256_file(root_license) == sha256_file(notice_license)
    )

    notice_package = {
        "path_label": display_path(notice_source, repo),
        "top_level_entries": sorted(path.name for path in notice_source.iterdir()),
        "manifest_schema": manifest.get("schema"),
        "application": manifest.get("application"),
        "component_count": len(manifest.get("components", [])),
        "component_scopes": dict(sorted(scope_counts.items())),
        "manifest_file_count": len(manifest.get("files", [])),
        "actual_file_count_including_manifest": len(notice_files_actual),
        "actual_license_directory_file_count": actual_license_files,
        "manifest_hash_mismatches": hash_mismatches,
        "manifest_missing_files": missing_listed,
        "extra_files_not_in_manifest": extra_files,
        "manifest_unresolved_ids": [item.get("id") for item in manifest.get("unresolved", [])],
        "root_license_matches_repo_license": license_match,
        "root_license_sha256": sha256_file(notice_license) if notice_license.is_file() else None,
        "manifest_integrity_ok": not hash_mismatches and not missing_listed and not extra_files,
    }

    components = []
    for item in manifest.get("components", []):
        entry = dict(item)
        entry["distribution_status"] = item.get("status", "included")
        entry["location"] = "candidate-003: " + ", ".join(item.get("notices", [])[:3])
        if len(item.get("notices", [])) > 3:
            entry["location"] += " (+{} more)".format(len(item["notices"]) - 3)
        components.append(entry)

    bundled = json.loads((build_source / "bundled-resources.json").read_text(encoding="utf-8-sig"))
    classified_binaries = []
    for name in bundled["binaries"]:
        info = reason_for_binary(name.replace("\\", "/"))
        classified_binaries.append({
            "archive_path": name.replace("\\", "/"),
            "distribution_status": "Bundled in URV.exe",
            **info,
        })
    write_json(dist_dir / "bundled_binaries.json", {
        "schema": SCHEMA_VERSION,
        "candidate": "candidate-003",
        "source": "candidate-003 build/release/bundled-resources.json",
        "count": len(classified_binaries),
        "binaries": classified_binaries,
    })

    write_json(dist_dir / "bundled_files.json", {
        "schema": SCHEMA_VERSION,
        "candidate": "candidate-003",
        "source": "candidate-003 build/release/bundled-resources.json",
        "counts": {key: len(value) for key, value in bundled.items()},
        "resources": bundled["resources"],
        "data": bundled["data"],
        "modules": bundled["modules"],
    })

    runtime_packages = [
        item for item in manifest["components"] if item.get("scope") == "python-package"
    ]
    runtime_infrastructure = [
        item for item in manifest["components"] if item.get("scope") == "runtime"
    ]
    normalized_resources = [name.replace("\\", "/") for name in bundled["resources"]]
    app_resources = [
        {"location": "URV.exe resource", "name": name, "distribution_status": "Bundled in URV.exe"}
        for name in normalized_resources
        if not name.casefold().startswith(("thirdpartylicenses/", "licenses/"))
    ]
    wheel_license_resources = [
        name for name in normalized_resources if name.casefold().startswith("licenses/")
    ]
    embedded_third_party_resources = [
        name for name in normalized_resources if name.casefold().startswith("thirdpartylicenses/")
    ]
    non_distributed_components = [
        {"name": "pyflakes", "version": "4.1.0", "distribution_status": "Development/build validation only - not bundled", "location": "dev/requirements.txt; dev/.venv"},
        {"name": "pip", "version": "26.2.2 (observed in dev/.venv and candidate build components)", "distribution_status": "Environment tooling - not bundled", "location": "dev/.venv; candidate build environment"},
        {"name": "PyInstaller", "version": "6.22.3", "distribution_status": "Build tool only; bootloader code is embedded", "location": "requirements-build-win.lock"},
        {"name": "altgraph", "version": "0.17.5", "distribution_status": "Build tooling only - not bundled", "location": "requirements-build-win.lock"},
        {"name": "packaging", "version": "26.3", "distribution_status": "Build tooling only - not bundled", "location": "requirements-build-win.lock"},
        {"name": "pefile", "version": "2024.8.26", "distribution_status": "Build tooling only - not bundled", "location": "requirements-build-win.lock"},
        {"name": "pyinstaller-hooks-contrib", "version": "2026.9", "distribution_status": "Build dependency; runtime hook code may be embedded", "location": "requirements-build-win.lock"},
        {"name": "pywin32-ctypes", "version": "0.2.3", "distribution_status": "Build tooling only (Windows) - not bundled", "location": "requirements-build-win.lock"},
        {"name": "setuptools", "version": "84.2.1", "distribution_status": "Build tooling only - not bundled", "location": "requirements-build-win.lock"},
        {"name": "macholib", "version": "1.16.4", "distribution_status": "macOS build only - not used for Windows release", "location": "requirements-build-macos.lock"},
        {"name": "web-demo JavaScript/CSS/HTML", "version": "repository files", "distribution_status": "Repository demo source - not bundled in URV.exe", "location": "dev/web-demo/"},
    ]
    write_json(dist_dir / "distribution_components.json", {
        "schema": SCHEMA_VERSION,
        "candidate": "candidate-003",
        "runtime_python_packages": runtime_packages,
        "runtime_infrastructure": runtime_infrastructure,
        "notice_component_total": len(components),
        "notice_components": components,
        "application_resources": app_resources,
        "embedded_third_party_resource_count": len(embedded_third_party_resources),
        "embedded_wheel_license_resource_count": len(wheel_license_resources),
        "not_distributed_or_build_only": non_distributed_components,
    })

    artifact = {
        "label": "candidate-003",
        "path_label": display_path(candidate_root, repo),
        "executable_path_label": display_path(exe_source, repo),
        "source_commit_recorded": "126a65f",
        "observed_at_utc": utc_now(),
        "executable": {
            "name": "URV.exe",
            "bytes": observed_size,
            "sha256": observed_hash,
            "build_time_sha256_file": recorded_hash,
            "build_time_sha256_matches_observed": recorded_hash == observed_hash,
            "build_time_documented_unsigned_bytes": 75872894,
            "build_time_documented_unsigned_sha256": "7a3c37a4d0dba6ae1c8da151c70084ee3b45c7295eb6e9264e417a84ac5a4194",
            "signature_status_file": recorded_status,
            "artifact_observation_note": (
                "The current executable differs in size and SHA-256 from the build-time hash file "
                "and is now Authenticode-signed. The build-time hash/status records were not updated."
            ),
        },
        "observed_pe_and_signature": artifact_info,
        "notice_package": notice_package,
        "snapshot_copies": snapshot_copies,
    }
    write_json(dist_dir / "release_artifacts.json", {
        "schema": SCHEMA_VERSION,
        "primary_candidate": artifact,
        "other_candidates": [
            {
                "label": "candidate-001",
                "path_label": "C:/URV-builds/candidate-001",
                "distribution_status": "Older unsigned evaluation candidate; not the review target",
                "recorded_executable_bytes": 78268468,
                "recorded_executable_sha256": "2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea",
                "recorded_signature_status": "NotSigned",
                "exists": Path("C:/URV-builds/candidate-001").is_dir(),
            },
            {
                "label": "candidate-002",
                "path_label": "C:/URV-builds/candidate-002",
                "distribution_status": "Older unsigned evaluation candidate; not the review target",
                "recorded_executable_bytes": 75870983,
                "recorded_executable_sha256": "2159b2d91f305e4f6b8ac5ab7977e8e1c8d6dee71ae7ead597bcc47720410ac8",
                "recorded_signature_status": "NotSigned",
                "exists": Path("C:/URV-builds/candidate-002").is_dir(),
            },
        ],
    })
    write_json(snapshot_root / "artifact_summary.json", artifact)


def collect_compliance(repo: Path, out: Path) -> None:
    compliance_root = out / "existing_compliance_materials"
    docs_root = compliance_root / "documents"
    sbom_root = compliance_root / "sboms"
    entries = []
    for relative in COMPLIANCE_COPY:
        source = repo / relative
        destination = docs_root / relative
        entry = copy_file(source, destination)
        entry["source"] = relative
        entry["copy"] = destination.relative_to(out).as_posix()
        entries.append(entry)
    for relative in SBOM_COPY:
        source = repo / relative
        destination = sbom_root / relative.removeprefix("dev/ThirdPartyLicenses/")
        entry = copy_file(source, destination)
        entry["source"] = relative
        entry["copy"] = destination.relative_to(out).as_posix()
        entries.append(entry)
    write_json(compliance_root / "COMPLIANCE_MATERIALS_INDEX.json", {
        "schema": SCHEMA_VERSION,
        "description": "Byte-for-byte copies of existing URV licensing records, decisions, plans, SBOMs, and notice package sources. Original repository files were not changed.",
        "source_commit": git(repo, "rev-parse", "HEAD").stdout.strip(),
        "files": entries,
        "not_copied_but_referenced": [
            "dev/ThirdPartyLicenses/_Tracker.xlsx (internal workbook; stale rows; excluded from packaging; not copied)",
            "dev/ThirdPartyLicenses/**/*.txt and other license texts (existing originals remain in place; source manifest hashes cover every tracked file)",
            "dev/license_review/** (this review package; see PACKAGE_MANIFEST.json)",
        ],
    })


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--candidate-root", type=Path, default=None)
    args = parser.parse_args()
    repo = (args.repo_root or Path(__file__).resolve().parents[3]).resolve()
    out = Path(__file__).resolve().parents[1].resolve()
    if out != repo / TOOL_ROOT:
        raise SystemExit("Unexpected review package location: " + str(out))
    candidate = (args.candidate_root or find_candidate_root(repo))
    if candidate is None or not candidate.is_dir():
        raise SystemExit(
            "Candidate-003 folder not found. Set URV_CANDIDATE_ROOT or pass --candidate-root."
        )
    candidate = candidate.resolve()
    os.environ["URV_CANDIDATE_ROOT"] = str(candidate)
    build_repository_and_source(repo, out)
    collect_distributions(out, repo)
    collect_distribution(repo, out, candidate)
    collect_compliance(repo, out)
    print("Snapshot generated under", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
