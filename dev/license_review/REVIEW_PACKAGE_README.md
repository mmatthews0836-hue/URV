# URV Third-Party Licensing Review Package

This package collects reproducible evidence for independent third-party license analysis of Universal Regulatory Viewer (URV) with FOSSA and ScanCode Toolkit. It prepares the review, records the ScanCode scans run on 2026-12-30, and records their reconciliation with the component inventory and notice manifest. It does not upload anything, settle open findings, or give legal advice.

## Snapshot identity

- Repository: local URV development clone, branch `main`, commit `126a65f9b4bf8167b1d601018e0726ad34331b5f`.
- Source state: `dirty` with 11 pre-existing modified tracked files. Those files are listed in `source_inventory/source_manifest.json`. The review package did not change them.
- Source manifest: 634 Git-tracked files, 9,823,385 bytes, with SHA-256 values in `source_inventory/source_files.sha256`. Generated caches, `dev/.venv/`, `.git/`, `.freebuff/`, and this review package are excluded from the source manifest and listed as exclusions.
- Installed environment inspected: `dev/.venv`, CPython 3.15.2 x64, 15 distributions, `pip check` passed. Thirteen are runtime packages; `pyflakes` and `pip` are not runtime packages.
- Review target artifact: candidate-003 evaluation build, built from commit `126a65f`. The folder was moved from `C:/URV-builds/candidate-003` to the OneDrive `URV development/builds/candidate-003` folder before this snapshot. Scripts find it through `-CandidateRoot` or `URV_CANDIDATE_ROOT`; the package records the path as `%USERPROFILE%/OneDrive/URV development/builds/candidate-003`.
- FOSSA CLI 3.24.1 ran locally on 2026-12-30 in output-only mode and found one project with 14 pinned packages from the runtime lock closure. No upload or server-side FOSSA report occurred because `FOSSA_API_KEY` is not set. See `FOSSA_REVIEW_GUIDE.md` for the run record. ScanCode Toolkit 33.0.0 was installed with permission in a temporary isolated Python 3.14 environment outside the project. Local Source, Notices, and Artifact scans ran on 2026-12-30 and wrote four JSON reports and a command log. The reports and log are archived outside Git at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`. No data was uploaded, no project dependency changed, and no credentials were created or requested. See `SCANCODE_REVIEW_GUIDE.md` for counts and SHA-256 values.
- ScanCode reconciliation: the archived reports match all 335 notified files. Licence detection covers 257 of 259 components. See `SCANCODE_RECONCILIATION.md` for the complete results, tool limits, and review questions.

## Candidate-003 observation

The executable in the moved candidate-003 folder changed after the move and is now Authenticode-signed:

| Item | Observed value |
| --- | --- |
| File | `dist/URV.exe` |
| Size | 75,883,952 bytes |
| SHA-256 | `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee` |
| Version metadata | FileVersion `0.4.2`, ProductVersion `0.4.2` |
| Signature | `Valid` Authenticode signature; signer `CN=Michael Matthews`; issuer `SSL.com Code Signing Intermediate CA RSA R1`; timestamp signer `SSL.com Timestamping Unit 2026 E1` |
| `URV.exe.sha256` | Now records the signed hash `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`; the pre-signing hash `7a3c37a4...` is kept in `URV.exe.pre-signing.sha256` (at snapshot time the hash file still held the unsigned hash) |
| `build/release/signature-status.txt` | `Signed` |
| Recipient notice package | Verifies by the project verifier: 259 components, 335 listed files, 332 licence files; all 335 listed files match the manifest; 336 actual files include `manifest.json`; `LICENSE` matches root `LICENSE` byte for byte |

The signature check and current hash are recorded in `distribution_inventory/release_artifacts.json`. **Status update (2026-12-30, after this snapshot):** the release records now record the signed hash, the `signature-status.txt` `Signed` state, and the OneDrive candidate path. A post-signing inspection of the signed executable was run (39/39 checks: archive entries, bundled resources, and the 332 embedded `ThirdPartyLicenses/` files equal to the recipient `licenses/` files and manifest hashes). The owner directed that the clean-machine test is finished. The final security scans (Windows Defender, OSV, VirusTotal) and the signed archive are complete. See `dev/docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md` and `dev/docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`. **Status update (2026-12-31):** the owner added a commercial dual-licence option (root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). The public source stays GPL-3.0-or-later; candidate-003 and its frozen notice package and archive are unchanged and still carry the earlier GPL-only wording. Source licence-wording files now differ from the frozen candidate; a new build and legal review of the commercial route (F-07, D-3) are open.

## Package contents

| Path | Purpose |
| --- | --- |
| `REVIEW_PACKAGE_README.md` | This guide. |
| `COMPONENT_INVENTORY.md` | Full component, version, location, and candidate-003 status inventory, including all 259 notice components, 74 bundled native binaries, and build-only items. |
| `FOSSA_REVIEW_GUIDE.md` | FOSSA project root, manifests, configuration, local-only preparation, explicit upload procedure, and discovery limits. |
| `SCANCODE_REVIEW_GUIDE.md` | ScanCode profiles, targets, exclusions, commands, 2026-12-30 results, report hashes, and limits. |
| `SCANCODE_RECONCILIATION.md` | Reconciliation of the 2026-12-30 ScanCode findings against the 259-component inventory and notice manifest, with confirmed findings, tool limits, and review questions. |
| `COVERAGE_GAPS.md` | Confirmed gaps and potential concerns separated for review. |
| `LICENSE_REVIEW_CHECKLIST.md` | Checklist for evaluating FOSSA and ScanCode results and reconciling them with the notice package. |
| `REVIEW_SUMMARY.md` | Package readiness, coverage achieved, outstanding work, and user actions. |
| `source_inventory/source_manifest.json` | Every tracked file with size, SHA-256, and Git modification state; commit, branch, and dirty status. |
| `source_inventory/source_files.sha256` | SHA-256 checksum list for all tracked source files. |
| `source_inventory/build_configuration/` | Exact copies of requirements, locks, spec files, packaging scripts, build scripts, static checks, and validation configuration. |
| `dependency_inventory/` | Direct dependencies, installed package metadata, lockfile pins, build-environment records, dependency graph, and `pip check` output. |
| `dependency_inventory/package_metadata/` | Exact copies of `METADATA`, `WHEEL`, `INSTALLER`, and any `direct_url.json` for the 15 installed distributions. |
| `distribution_inventory/` | Candidate-003 components, 74 classified native binaries, complete bundled resource/data/module lists, and artifact observations. |
| `existing_compliance_materials/` | Exact copies of existing URV compliance reports, decisions, remediation plan, Qt/source/MSVC records, SBOMs, component catalogues, root licence, and README. |
| `snapshots/release_artifacts/candidate-003/` | Frozen copies of candidate-003 build metadata and top-level recipient notice files, plus the observed artifact summary. |
| `fossa/.fossa.yml`, `fossa/Prepare-Fossa.ps1`, and `fossa/requirements-win.txt` | FOSSA configuration for the runtime lock, a PowerShell preparation script, and a byte-identical copy of `dev/requirements-win.lock` used as the detected requirements target. |
| `scancode/Invoke-ScanCode.ps1` | PowerShell ScanCode runner with Source, Notices, Artifact, and All profiles. |
| `tools/build_snapshot.py` | Standard-library builder for the source, dependency, distribution, and compliance snapshot files. |
| `tools/render_component_inventory.py` | Renders `COMPONENT_INVENTORY.md` from the snapshot JSON. |
| `tools/validate_package.py` | Checks package manifest hashes, JSON validity, required files, credential patterns, local-user-path patterns, and PowerShell syntax when available. |
| `PACKAGE_MANIFEST.json` | Size and SHA-256 for every file in this review package except the manifest itself. |

## How to use the package

1. Read `REVIEW_SUMMARY.md`, `SCANCODE_RECONCILIATION.md`, and `COVERAGE_GAPS.md` first to understand the scope, ScanCode results, and open items.
2. Install FOSSA CLI separately, with your own approved tool process. ScanCode Toolkit 33.0.0 is already installed only in the temporary environment used for the 2026-12-30 run. This package does not install tools or create credentials.
3. Run the FOSSA preparation script from any folder. It validates `fossa/.fossa.yml` and performs only local target discovery unless you supply `-AuthorizeUpload` and confirm interactively:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\fossa\Prepare-Fossa.ps1
   ```

4. Rerun ScanCode on the needed profiles when the tree or candidate changes. Pass `-CandidateRoot` if the default lookup does not find the moved candidate-003 folder:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Source
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Notices
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File dev\license_review\scancode\Invoke-ScanCode.ps1 -Profile Artifact -CandidateRoot "$env:USERPROFILE\OneDrive\URV development\builds\candidate-003"
   ```

5. Keep generated reports outside the source tree, or in a location you do not commit. Record tool versions, report paths, report SHA-256 values, and operator/date in `LICENSE_REVIEW_CHECKLIST.md` or your review record.
6. Read `SCANCODE_RECONCILIATION.md` for the completed review of the 2026-12-30 ScanCode findings. Compare future tool results with `COMPONENT_INVENTORY.md`, `existing_compliance_materials/`, and the candidate-003 notice manifest. Treat missing automated detections as gaps to investigate, not as proof of non-compliance.

## How to rebuild the snapshot

Run these from `dev` with the existing development environment. They write only under `dev/license_review/`:

```powershell
.venv\Scripts\python.exe -B license_review\tools\build_snapshot.py
.venv\Scripts\python.exe -B license_review\tools\render_component_inventory.py
```

The builder reads the current Git working tree, the installed `dev/.venv` metadata, and candidate-003. It records the source state at run time. Rebuilding after source edits or a new candidate overwrites the snapshot JSON and copies, so keep this first snapshot unchanged if it is needed as evidence.

## Boundaries and limitations

- No production code, dependency, packaging configuration, existing license decision, or existing compliance document was changed. No `URV.exe` was rebuilt or executed.
- The existing 11 modified tracked files are pre-existing uncommitted record updates from the candidate-003 work. They were captured as-is and not reverted.
- The package is an evidence snapshot and preparation aid. It is not a legal opinion, does not claim legal compliance, and does not state that any unresolved obligation is satisfied.
- Candidate-003 is an evaluation build. The certificate signature makes the file Authenticode-signed; the post-signing inspection, the owner's clean-machine decision, the final security scans, and the signed archive are recorded in `dev/docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`. The UNKNOWN / not-tested manual items and the legal reviews (D-3, D-4, D-5; F-01 to F-05) remain open.
- FOSSA and ScanCode coverage is limited by their parsers. The ScanCode reconciliation is technical evidence, not a legal conclusion or release approval. FOSSA ran in local-only mode without upload, so no server-side licence report or policy result exists. Native-binary contents, embedded Rust/Skia components, Qt's internal third-party components, CPython's incorporated libraries, and the Microsoft runtime need manual declarations or separate binary analysis. See `FOSSA_REVIEW_GUIDE.md`, `SCANCODE_REVIEW_GUIDE.md`, `SCANCODE_RECONCILIATION.md`, and `COVERAGE_GAPS.md`.
- No credentials or new local-user-profile paths were added. Two copied public compliance records contain a historical local build path; they are preserved byte-for-byte and the validator reports them as warnings.

## Validation status

`tools/validate_package.py` passed for this snapshot. It verified `PACKAGE_MANIFEST.json` (132 files excluding the manifest), 25 JSON files, 634 source files, 20 build-configuration copies, 25 compliance copies, the current candidate-003 executable hash, 8 snapshot copies, zero credential-pattern hits, and PowerShell syntax for the review scripts. The ScanCode findings are reconciled in `SCANCODE_RECONCILIATION.md`. FOSSA CLI 3.24.1 local-only analysis ran on 2026-12-30 and is recorded in `FOSSA_REVIEW_GUIDE.md`; no upload or server-side FOSSA report occurred because `FOSSA_API_KEY` is not set. ScanCode Toolkit 33.0.0 local scans ran on 2026-12-30 and are recorded in `SCANCODE_REVIEW_GUIDE.md`; their four JSON reports and command log are archived at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`, outside Git and not in `PACKAGE_MANIFEST.json`.
