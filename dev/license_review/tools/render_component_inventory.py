#!/usr/bin/env python3
"""Render COMPONENT_INVENTORY.md from the generated snapshot JSON files."""

from __future__ import annotations

import json
from pathlib import Path
import sys


REVIEW_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = REVIEW_ROOT.parents[1]


def load(relative: str):
    return json.loads((REVIEW_ROOT / relative).read_text(encoding="utf-8"))


def cell(value) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    return text if text else "-"


def table(headers: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(cell(value) for value in row) + " |")
    lines.append("")
    return lines


def evidence_list(notices: list[str]) -> str:
    if not notices:
        return "-"
    shown = ", ".join("`" + item + "`" for item in notices[:2])
    if len(notices) > 2:
        shown += f" (+{len(notices) - 2} more)"
    return shown


def main() -> int:
    source = load("source_inventory/source_manifest.json")
    artifacts = load("distribution_inventory/release_artifacts.json")
    dist = load("distribution_inventory/distribution_components.json")
    binaries = load("distribution_inventory/bundled_binaries.json")
    bundled_files = load("distribution_inventory/bundled_files.json")
    graph = load("dependency_inventory/dependency_graph.json")
    primary = artifacts["primary_candidate"]
    manifest = json.loads(
        (REVIEW_ROOT / "snapshots/release_artifacts/candidate-003/notice_package/manifest.json")
        .read_text(encoding="utf-8-sig")
    )
    components = manifest["components"]
    by_scope = {}
    for item in components:
        by_scope.setdefault(item.get("scope"), []).append(item)

    lock_packages = load("dependency_inventory/lockfile_pins.json")["files"]["requirements-win.lock"]["packages"]
    runtime_lock_count = sum(1 for item in lock_packages if item["normalized_name"] != "pyflakes")
    tracked = source["files"]
    prod_py = [item for item in tracked if item["path"].startswith("dev/") and "/" not in item["path"][4:] and item["path"].endswith(".py") and not Path(item["path"]).name.startswith("test_")]
    tests_py = [item for item in tracked if item["path"].startswith("dev/test_") and item["path"].endswith(".py")]

    lines: list[str] = []
    lines.append("# URV Component Inventory\n")
    lines.append("This file lists the software components found in the URV repository and in the candidate-003 evaluation build. It is an inventory for independent review. It does not decide license compliance.\n")
    lines.append("## Snapshot basis\n")
    lines.append(f"- Repository: local URV development clone, branch `{source['repository']['branch']}`, commit `{source['repository']['commit']}`.")
    lines.append(f"- Working tree status at snapshot time: `{source['repository']['uncommitted_changes_status']}` with {len(source['repository']['changed_tracked_files'])} pre-existing modified tracked files. The review package itself is untracked and omitted from the source manifest.")
    lines.append(f"- Source manifest: {source['tracked_file_count']} Git-tracked files, {source['total_bytes']:,} bytes. See `source_inventory/source_manifest.json` and `source_inventory/source_files.sha256`.")
    lines.append("- Human-readable labels used below: **Included** means present in the candidate-003 build metadata or recipient notice manifest. **SBOM superset** means listed in a wheel SBOM but not proven to be linked or embedded in full. **Not bundled** means present in the repository or build environment but not shipped in `URV.exe`. **Unresolved** means a coverage or legal question remains open.")
    lines.append("- Candidate-003 artifact observed: `URV.exe`, 75,883,952 bytes, SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`, Authenticode `Valid` with signer `CN=Michael Matthews` and an SSL.com timestamp. The build-time `URV.exe.sha256` still records the earlier unsigned hash `7a3c37a4...`; this mismatch is recorded in `COVERAGE_GAPS.md`.")
    lines.append("")

    lines += table(
        ["Metric", "Observed value"],
        [
            ["Git-tracked source files", source["tracked_file_count"]],
            ["Top-level production Python files under dev/", len(prod_py)],
            ["Top-level test Python files under dev/", len(tests_py)],
            ["Installed distributions in dev/.venv", load("dependency_inventory/installed_packages.json")["package_count"]],
            ["Runtime Python packages in requirements-win.lock (excluding pyflakes)", runtime_lock_count],
            ["Recipient notice components (candidate-003 manifest)", len(components)],
            ["Recipient notice files (manifest entries / actual including manifest)", f"{len(manifest['files'])} / {primary['notice_package']['actual_file_count_including_manifest']}"],
            ["Bundled native binary entries", binaries["count"]],
            ["Pinned entries in requirements-win.lock (including pyflakes)", len(lock_packages)],
            ["Bundled resource / data / module entries", f"{len(bundled_files['resources'])} / {len(bundled_files['data'])} / {len(bundled_files['modules'])}"],
        ],
    )

    lines.append("## 1. Distributed Python runtime packages\n")
    lines.append("These thirteen packages are pinned in `dev/requirements-win.lock`, present in the candidate-003 notice manifest, and included in the executable's Python archive. `pyflakes` is not in this table because it is development/build-only.\n")
    rows = []
    for item in sorted(by_scope.get("python-package", []), key=lambda x: x["name"].lower()):
        rows.append([
            item["name"], item["version"], item.get("license", "-"),
            "Included in candidate-003",
            f"URV.exe Python archive; notices: {evidence_list(item.get('notices', []))}",
        ])
    lines += table(["Package", "Version", "License basis in notice manifest", "Candidate-003 status", "Location / evidence"], rows)

    lines.append("## 2. Runtime and infrastructure components\n")
    lines.append("These components are recorded by the notice-package builder separately from Python distributions. They are included in or linked into candidate-003 according to the existing evidence; open legal or provenance items are noted in `COVERAGE_GAPS.md`.\n")
    rows = []
    for item in sorted(by_scope.get("runtime", []), key=lambda x: x["name"].lower()):
        status = item.get("status", "included")
        if item["id"] == "runtime:openssl-cpython":
            status += "; exact build/NOTICE verification open (F-09)"
        elif item["id"] == "runtime:cpython":
            status += "; incorporated-library provenance partly open (F-10)"
        rows.append([
            item["name"], item["version"], item.get("license", "-"), status,
            evidence_list(item.get("notices", [])),
        ])
    lines += table(["Component", "Version", "License basis", "Status / location", "Evidence"], rows)

    lines.append("## 3. Qt / PySide6 / shiboken6 third-party components\n")
    lines.append(f"{len(by_scope.get('qt-third-party', []))} attribution entries cover Qt Core, GUI, Network, Image Formats, Qt PDF 6.140.0, and the `opengl32sw.dll` fallback. Versions come from the existing Qt 6.12.0 source-tag and SBOM records. Every row is included in the candidate-003 notice package; the legal questions D-3 and D-4 remain open.\n")
    rows = []
    for item in sorted(by_scope.get("qt-third-party", []), key=lambda x: (x.get("module", ""), x["name"].lower(), x["version"])):
        status = "Included in Qt notice set"
        if "LLVM" in item["name"]:
            status = "Included in opengl32sw.dll fallback"
        elif "llvmpipe" in item["name"].lower():
            status = "Included in opengl32sw.dll fallback"
        rows.append([
            item["name"], item.get("module", "-"), item["version"],
            item.get("license", "-"), status, evidence_list(item.get("notices", [])),
        ])
    lines += table(["Component", "Module", "Version", "License basis", "Candidate-003 status", "Evidence"], rows)

    lines.append("## 4. mtdxpdf 0.4.0 Rust crate SBOM components\n")
    lines.append("The mtdxpdf wheel CycloneDX SBOM lists 130 components for all targets and build dependencies. The notice package records all 130 as a conservative superset. Existing binary evidence confirms only a subset of linked crate paths; do not treat the full list as proof that every crate is embedded.\n")
    rows = []
    for item in sorted(by_scope.get("mtdxpdf-rust", []), key=lambda x: (x["name"].lower(), x["version"])):
        rows.append([
            item["name"], item["version"], item.get("declared_license", "-"),
            item.get("license", "-"), "SBOM superset (linked subset not proven)",
            evidence_list(item.get("notices", [])),
        ])
    lines += table(["Crate", "Version", "Declared license", "Selected license basis", "Candidate-003 status", "Evidence"], rows)

    lines.append("## 5. Skia C++ components in the mtdxpdf native engine\n")
    rows = []
    for item in sorted(by_scope.get("skia", []), key=lambda x: x["name"].lower()):
        status = "Included in Windows Skia prebuilt archive / native engine"
        if item["name"].casefold() == "freetype":
            status = "Not linked on Windows MSVC; notice retained conservatively"
        rows.append([
            item["name"], item["version"], item.get("license", "-"), status,
            evidence_list(item.get("notices", [])),
        ])
    lines += table(["Component", "Version", "License basis", "Candidate-003 status", "Evidence"], rows)

    lines.append("## 6. cryptography 51.0.1 Rust crate SBOM components\n")
    lines.append("The cryptography wheel SBOMs list 40 Rust crates. Existing evidence found cargo paths for 9 published crate versions and all 7 cryptography workspace crates in `_rust.pyd`; the 40-row set remains a conservative target/build superset. OpenSSL 4.1.1 is statically linked in `_rust.pyd` and is recorded in section 2. OpenSSL 3.5.9 in the CPython runtime is a separate copy.\n")
    rows = []
    for item in sorted(by_scope.get("cryptography-rust", []), key=lambda x: (x["name"].lower(), x["version"])):
        status = "SBOM superset (linked subset not proven in full)"
        if item["name"].startswith("cryptography-"):
            status = "Workspace crate in SBOM; source paths seen in binary evidence"
        rows.append([
            item["name"], item["version"], item.get("declared_license", "-"),
            item.get("license", "-"), status, evidence_list(item.get("notices", [])),
        ])
    lines += table(["Crate", "Version", "Declared license", "Selected license basis", "Candidate-003 status", "Evidence"], rows)

    lines.append("## 7. Build, development, and environment-only components\n")
    lines.append("These items are present in the development environment, lockfiles, or repository but are not shipped as ordinary Python packages. PyInstaller bootloader and hooks-contrib runtime code exceptions are recorded in the runtime section.\n")
    rows = []
    for item in dist["not_distributed_or_build_only"]:
        rows.append([item["name"], item["version"], item["distribution_status"], item["location"]])
    lines += table(["Component", "Version", "Distribution status", "Location / evidence"], rows)

    lines.append("## 8. Bundled native binaries and DLLs in candidate-003\n")
    lines.append("The list comes from candidate-003 `build/release/bundled-resources.json` (74 binary entries). Component mapping and versions use the existing compliance records. Mapping a binary to a component here is inventory evidence, not a legal conclusion.\n")
    rows = []
    for item in binaries["binaries"]:
        rows.append([
            "`" + item["archive_path"] + "`", item["component"], item["version"],
            item["license_status"], item["evidence"],
        ])
    lines += table(["Archive path inside URV.exe", "Mapped component", "Version", "License / open status", "Evidence"], rows)

    lines.append("## 9. Other bundled content and repository-only components\n")
    app_rows = [["`" + item["name"] + "`", "Bundled in candidate-003", "Application asset, configuration, or DMS mock/schema resource"] for item in dist["application_resources"]]
    lines += table(["Bundled application resource", "Status", "Notes"], app_rows)
    lines.append("Additional bundled content:\n")
    lines.append(f"- {dist['embedded_third_party_resource_count']} files under `ThirdPartyLicenses/` are embedded from the source notice inventory (candidate-003 inspection matched all 332).")
    lines.append(f"- {dist['embedded_wheel_license_resource_count']} wheel license files are embedded under `licenses/` from installed distributions.")
    lines.append(f"- Candidate-003 also contains {len(bundled_files['data'])} data entries (including 99 Qt translations and package metadata) and {len(bundled_files['modules'])} Python modules. The full lists are in `distribution_inventory/bundled_files.json`.")
    lines.append("- `assets/logo.png` is bundled by the `assets/` allowlist, is not referenced by production code, and has unverified provenance (F-13, open).")
    lines.append("- `config/ectd_v4_contexts.json` is bundled and its label origin is not documented (F-17, open).")
    lines.append("- `dev/web-demo/` contains custom HTML, CSS, and JavaScript with fictional data and no third-party library. It is not included in `URV.exe`.")
    lines.append("- Top-level test files, `dev/docs/`, `dev/Code clean up files/`, `dev/ThirdPartyLicenses/_Tracker.xlsx`, and this `dev/license_review/` folder are not bundled in `URV.exe`. The tracker is internal and excluded by `urv.spec`.")
    lines.append("")

    lines.append("## 10. Machine-readable inventory files\n")
    lines.append("- `source_inventory/source_manifest.json` - every tracked source file with size, SHA-256, and Git status.")
    lines.append("- `dependency_inventory/direct_dependencies.json` - direct requirements and scope.")
    lines.append("- `dependency_inventory/installed_packages.json` - all 15 packages installed in `dev/.venv`, with metadata.")
    lines.append("- `dependency_inventory/candidate_build_environment.json` - 22 package versions recorded by the candidate-003 build.")
    lines.append("- `dependency_inventory/dependency_graph.json` - dependency relationships from installed `Requires-Dist` metadata.")
    lines.append("- `dependency_inventory/lockfile_pins.json` - pinned versions and hashes from all four requirements files.")
    lines.append("- `distribution_inventory/distribution_components.json` - 259 notice components plus application resources and build-only items.")
    lines.append("- `distribution_inventory/bundled_binaries.json` - the 74 native binaries with component mapping.")
    lines.append("- `distribution_inventory/bundled_files.json` - all 397 resources, 516 data entries, and 632 modules.")
    lines.append("- `distribution_inventory/release_artifacts.json` - artifact hashes, signature observation, and notice integrity.")
    lines.append("")
    output = REVIEW_ROOT / "COMPONENT_INVENTORY.md"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("Wrote", output, "with", len(components), "manifest components")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
