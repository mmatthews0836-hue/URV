# FOSSA Review Guide

This guide records the FOSSA CLI preparation and local-only review for URV. It does not upload data, create credentials, or claim a FOSSA server-side report. FOSSA CLI 3.24.1 ran locally in output-only mode on 2026-12-30. The run and its limits are recorded under "Local-only run results" below.

## Project root and dependency manifests

- **Recommended FOSSA project root:** the repository root, the folder that contains `README.md`, `LICENSE`, and `dev/`. Run FOSSA from this folder so the scan can see the root licence and the complete tree.
- **Primary runtime manifest:** `dev/requirements-win.lock`. It is the hash-pinned Windows x64 runtime closure used by the release build. It contains 13 runtime packages plus `pyflakes` (development/build validation only).
- **Direct requirement file:** `dev/requirements.txt`. It lists the nine direct runtime packages and `pyflakes`. `pypdf[crypto]` is satisfied by `cryptography`.
- **Build toolchain manifest:** `dev/requirements-build-win.lock`. It includes the runtime lock and seven build-only packages (PyInstaller, altgraph, packaging, pefile, pyinstaller-hooks-contrib, pywin32-ctypes, setuptools). These are build tools, not ordinary distributed Python packages.
- **macOS-only build lock:** `dev/requirements-build-macos.lock`. It is not used for the Windows candidate.
- **No project-level Python packaging metadata:** there is no `pyproject.toml`, `setup.py`, or Poetry/Pipenv manifest. URV is a PyInstaller application assembled from `urv.spec` and the requirements locks.

The tested `.fossa.yml` for FOSSA CLI 3.24.1 is in `fossa/.fossa.yml`:

```yaml
version: 3
targets:
  only:
    - type: setuptools
      path: dev/license_review/fossa
```

FOSSA CLI 3.24.1 lists requirements files as a `setuptools` target, not a `pip` target. It did not detect `dev/requirements-win.lock` by that filename. It did detect `fossa/requirements-win.txt`, a byte-identical copy of the lock. The `targets.only` block limits analysis to the `dev/license_review/fossa` directory. In the local run, FOSSA selected that target and skipped the other three discovered targets. Build tools and the rest of the review package are therefore outside the selected target. Keep `requirements-win.txt` in sync with `dev/requirements-win.lock` when the lock changes.

To review build tools separately, use a separate FOSSA project or a separate config with a target copy of `dev/requirements-build-win.lock`; do not merge those results into the runtime component list without marking the scope. The snapshot includes the build-only versions in `COMPONENT_INVENTORY.md` and `dependency_inventory/candidate_build_environment.json`.

## Required tools and environment

- Windows PowerShell 5.1 or PowerShell 7 on Windows.
- FOSSA CLI installed separately and available as `fossa` on `PATH`, or pass `-FossaExe <path>` to the script. For the 2026-12-30 local run, FOSSA CLI 3.24.1 was installed at `%TEMP%\urv-license-review\fossa-tools\fossa.exe`; the release zip matched its published SHA-256 (`b870c5d8be8c2268079c26d3175d944bf8eb21035d74025f356d5fc173034de2`).
- No Python, Node.js, or other package manager is required by the preparation script.
- For any upload, a FOSSA account/API key that you already control is needed. This package does not create, request, store, or print API credentials. Do not put keys in the repository or in `dev/license_review/`.
- The script writes its log to the system temp folder by default (`urv-license-review\fossa`), or to `-OutputDirectory` if supplied.

## Reproducible Windows preparation

From the repository root or any folder:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\fossa\Prepare-Fossa.ps1
```

Default behavior (no upload):

1. Checks that `fossa/.fossa.yml` exists, declares `version: 3`, and points at an existing target path (file or directory).
2. Checks that the FOSSA CLI is already installed and records its version.
3. Runs local target discovery with `fossa list-targets --config <config>`. FOSSA CLI 3.24.1 does not apply target filters to `list-targets`; it prints a warning and lists all repository targets. The `analyze` command applies the configured filter.
4. Writes the version, discovery output, and planned command to the log.
5. Stops without calling `fossa analyze`. No source or dependency data is uploaded.

### Explicit external transmission

Only after you have decided that dependency metadata may be sent to FOSSA, use:

```powershell
$env:FOSSA_API_KEY = "<your existing key>"   # or set it in your own environment outside this package
powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\fossa\Prepare-Fossa.ps1 -AuthorizeUpload
```

This still requires the interactive confirmation word `UPLOAD`; anything else cancels. The script does not ask for or create a key. If the environment variable is missing, it stops. The upload step runs `fossa analyze --config dev\license_review\fossa\.fossa.yml` from the repository root. External transmission is never automatic.

Alternatively, after reviewing the log and receiving authorization, run the command manually from the repository root:

```powershell
fossa analyze --config dev\license_review\fossa\.fossa.yml
```

## Local-only run results (2026-12-30)

- **Tool:** FOSSA CLI 3.24.1 (revision db5d646cb199, ghc-9.8), Windows amd64. The official release zip matched its published SHA-256 `b870c5d8be8c2268079c26d3175d944bf8eb21035d74025f356d5fc173034de2`. It was installed only under `%TEMP%\urv-license-review\fossa-tools`.
- **Command:** `fossa analyze --config dev/license_review/fossa/.fossa.yml --output --json --with-telemetry-scope off`, run from the repository root with the CLI path passed to the command.
- **Result:** exit code 0. FOSSA scanned 4 projects: 1 succeeded and 3 were skipped by exclusion filters. The selected target was the `setuptools` project in `dev/license_review/fossa/`, with origin file `dev/license_review/fossa/requirements-win.txt`.
- **Dependency output:** 1 project and 14 `pip` dependencies. The 14 names and versions match `dependency_inventory/lockfile_pins.json` for `requirements-win.lock`: the 13 runtime packages plus `pyflakes` 4.1.0 (development/build only). The lock is a flat pin list, so FOSSA marks all 14 as direct and produces no dependency edges (`assocs` is empty).
- **Output files:** `%TEMP%\urv-license-review\fossa\fossa-local-analysis.json` (3,304 bytes, SHA-256 `e8b540c99ce0b1aecfdc3ebb792dd8d4de7b6e7b8543bf016cee62b3fd6d9a59`) and `%TEMP%\urv-license-review\fossa\fossa-local-analysis.stderr.txt` (2,948 bytes, SHA-256 `f5f8165fe0354e84335bccde0f62a7b9a858b4f2d24de07cde2d0ffe1f56e367`). The analysis JSON includes local absolute project paths.
- **Upload status:** no upload occurred. `--output` writes local analysis data instead of uploading, and telemetry was off. `FOSSA_API_KEY` was not set in the process, user, or machine environment. No FOSSA cloud project, report URL, licence policy result, or attribution report exists. The local output is a dependency graph payload, not a licence report.
- **Preparation script:** `Prepare-Fossa.ps1 -FossaExe <temp path>` exited 0 and confirmed the config, target directory, CLI version, and local target discovery. It wrote its log to `%TEMP%\urv-license-review\fossa\fossa-command-log.txt`. `fossa list-targets` listed repository targets outside the configured filter and printed its known warning; `fossa analyze` selected only the configured target.
- **Filename limit:** FOSSA CLI 3.24.1 did not detect `dev/requirements-win.lock` by that filename. The `.txt` copy is required for this CLI version.

## Dependency discovery limitations

FOSSA's Python analyzer will read the configured requirements lock, but it will not give a complete picture of URV by itself:

- **Only Python packages in the runtime lock are discovered.** Build-only packages (`PyInstaller`, `altgraph`, `packaging`, `pefile`, `pyinstaller-hooks-contrib`, `pywin32-ctypes`, `setuptools`), `pyflakes`, `pip`, and the macOS lock are outside the primary target. Some build components are not embedded at all; the PyInstaller bootloader and some hooks are embedded.
- **The lock is a flat pin list.** Dependency relationships for Python packages are in `dependency_inventory/dependency_graph.json` and in package metadata. The local-only FOSSA output marks all 14 pins as direct dependencies with no dependency edges. FOSSA may build a different graph from the lock or from the index.
- **No metadata exists for Qt's internal third-party components in the PySide6 wheels.** PySide6 wheels declare only `LicenseRef-Qt-Commercial.txt` and contain no Qt SBOM. FOSSA will not discover PDFium, FreeType, ICU, libjpeg-turbo, libpng, libtiff, libwebp, Abseil, Chromium code, libpsl/Public Suffix List, Mesa llvmpipe, or LLVM from the wheel metadata. The 59 Qt attribution entries and two Qt SBOMs in the notice package are the evidence source; declare or attach them manually.
- **Native extensions hide bundled third-party code.** `mtdxpdf` declares MIT but its `_native.pyd` contains Skia and Rust crates. `cryptography` declares `Apache-2.0 OR BSD-3-Clause` but its `_rust.pyd` statically links OpenSSL 4.1.1 and Rust crates. FOSSA may report only the outer Python package license.
- **SBOM supersets are not proof of linkage.** The mtdxpdf SBOM lists 130 Rust crates and the cryptography SBOM lists 40; existing evidence confirms only part of the linked subset. Treat those as declared components requiring confirmation, not as confirmed binary contents.
- **CPython's incorporated libraries and the Microsoft VC++ runtime are not Python distributions.** They need manual records. Existing evidence is in `existing_compliance_materials/documents/dev/ThirdPartyLicenses/Python/LICENSE.txt`, `.../Microsoft/MSVC-RUNTIME.md`, and `COVERAGE_GAPS.md` (F-09, F-10, F-05/D-5).
- **Vendored/third-party notice files are not code dependencies.** `dev/ThirdPartyLicenses/` contains licence texts, attribution files, and SBOMs. FOSSA should not be expected to turn those texts into discovered packages. Use `distribution_inventory/distribution_components.json` and `COMPONENT_INVENTORY.md` for manual declaration.
- **Binary artifacts are outside FOSSA's source analysis.** `URV.exe`, Qt DLLs/plugins, `pdfium.dll`, and MSVC runtime DLLs need the release inventory and manual entries. FOSSA does not unpack a PyInstaller one-file executable.
- **URLs and commit-pinned components.** FOSSA may not identify components identified only by source tags, commits, or attribution files (for example Qt source-tag components, Skia DEPS revisions, OpenSSL 4.1.1, or Public Suffix List data).

## Components requiring manual declaration or review

Use `COMPONENT_INVENTORY.md` as the declaration worksheet. At minimum, add or verify these groups manually in the FOSSA project or in the review record:

| Group | Why FOSSA alone is insufficient | Source evidence in this package |
| --- | --- | --- |
| Qt / PySide6 / shiboken6 modules and 59 third-party components | Wheels lack Qt third-party metadata and SBOMs; one-file executable hides native DLLs | `COMPONENT_INVENTORY.md` section 3; `existing_compliance_materials/documents/dev/ThirdPartyLicenses/Qt/` |
| PDF stack: PDFium, pypdfium2, pypdf, Qt PDF, mtdxpdf/Skia | Native and statically linked contents; PDFium notices are separate from pypdfium2 metadata | `COMPONENT_INVENTORY.md` sections 1, 2, 4, 5, 8; `distribution_inventory/bundled_binaries.json` |
| cryptography 51.0.1 / OpenSSL 4.1.1 / 40 Rust crates / OpenSSL 3.5.9 | Native `_rust.pyd` and CPython runtime copy are hidden from Python metadata | `COMPONENT_INVENTORY.md` sections 2, 6, 8; `existing_compliance_materials/sboms/cryptography/` |
| Microsoft VC++ runtime DLLs | Contract terms, not a package licence; toolkit ships app-local DLLs | `existing_compliance_materials/documents/dev/ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md` |
| CPython 3.15.2 and incorporated libraries | Runtime built into `python315.dll` and `.pyd` modules; some versions unverified (F-10) | `existing_compliance_materials/documents/dev/ThirdPartyLicenses/Python/LICENSE.txt`; `COVERAGE_GAPS.md` |
| PyInstaller bootloader and hooks-contrib runtime hook | Build tool, but bootloader code is embedded | `COMPONENT_INVENTORY.md` sections 2 and 7 |
| Application assets: `assets/logo.png`, `urv.ico`, `urv.svg`, `config/ectd_v4_contexts.json`, DMS profile JSONs | No package manifest entry; provenance questions F-13 and F-17 remain | `COMPONENT_INVENTORY.md` section 9; `COVERAGE_GAPS.md` |
| Build-only tools: pyflakes, pip, PyInstaller, altgraph, packaging, pefile, hooks-contrib, pywin32-ctypes, setuptools | Not runtime dependencies; exclude from the distributed component count | `dependency_inventory/installed_packages.json`; `COMPONENT_INVENTORY.md` section 7 |

## Expected outputs and record keeping

Record at least:

- FOSSA CLI version and machine/date.
- Config path and project root.
- `fossa list-targets` output (local).
- If upload is explicitly authorized: project/revision identifier, FOSSA report URL or exported report, and the date/time of transmission.
- Manual declarations made for Qt, PDF, cryptography/OpenSSL, Microsoft runtime, CPython, and build tools.
- A comparison against candidate-003's notice manifest (259 components) and `COMPONENT_INVENTORY.md`.

No upload was authorized or performed. The local-only run above produces a dependency graph only. Set `FOSSA_API_KEY` in your own environment and use the explicit upload procedure separately to get FOSSA server-side license findings, a report URL, or an attribution export. Do not claim FOSSA reviewed URV until that upload produces a report.
