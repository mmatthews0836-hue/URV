# ScanCode Reconciliation Record

## 1. Scope and evidence

This record reconciles the 2026-12-30 ScanCode Toolkit 33.0.0 reports with the candidate-003 component inventory and notice manifest. The four JSON reports and command log are archived outside Git at `%USERPROFILE%\OneDrive\URV development\license_review_evidence\scancode-2026-12-30`. `SCANCODE_REVIEW_GUIDE.md` records the report SHA-256 values, commands, and raw counts.

Authorities used for this reconciliation:

- `distribution_inventory/distribution_components.json` and `COMPONENT_INVENTORY.md`: 259 notice components.
- `snapshots/release_artifacts/candidate-003/notice_package/manifest.json`: 259 components and 335 listed files (332 licence files) with SHA-256 values.
- `distribution_inventory/release_artifacts.json` and `snapshots/release_artifacts/candidate-003/artifact_summary.json`: candidate-003 executable and notice package observation.
- `source_inventory/source_manifest.json`: 634 tracked source files.

Method:

1. Match each candidate notice report path and SHA-256 value to the manifest.
2. Resolve every component `notices` entry to report files.
3. Compare detected licence expressions with component licence fields by keyword. Keep `declared_license` versus selected `license` differences under the existing selection rule.
4. Separate licence texts, generated metadata, source files, binary findings, and copyright strings.
5. Compare independent reports of identical files to test run consistency.
6. Classify each result as a confirmed finding, a tool limit, or a review question.

This record is technical evidence. It is not a legal opinion and does not claim legal compliance. Open legal and release items remain open.

## 2. Notice manifest and component coverage

### 2.1 File and hash integrity

- The candidate notice report has 336 files: all 335 manifest-listed files plus `manifest.json`.
- All 335 manifest-listed files are present. Their SHA-256 values match the manifest. The only extra file is `manifest.json`.
- All 259 components have at least one notice. Their 314 notice references resolve to 292 unique manifest files. All referenced files are present.
- The other 43 manifest-listed files are supporting documents, SBOM metadata, or attribution records. They are not absent notices.

### 2.2 Detection volume

The candidate report has 1,908 licence detections in 328 of 336 files. It also has 1,408 copyright strings in 250 files.

- `manifest.json` alone has 455 licence detections.
- Excluding `manifest.json`, the 335 manifest files have 1,453 licence detections. Of these files, 327 have at least one detection and 8 have none.
- Nine JSON files account for 1,335 of the 1,908 detections (about 70%). The largest sources are `manifest.json` (455), `licenses/Qt/third-party/sboms/qtbase-6.12.0.cdx.json` (275), `licenses/mtdxpdf/third-party/components.json` (270), `licenses/mtdxpdf/sboms/dxpdf.cyclonedx.json` (116), `licenses/cryptography/third-party/components.json` (88), and `licenses/Qt/third-party/components.json` (71).

Raw detection totals therefore reflect licence text and metadata volume. They do not count distinct components.

### 2.3 Manifest files with no licence detection

| Manifest file | Content | Reconciliation |
| --- | --- | --- |
| `licenses/Microsoft/MSVC-RUNTIME.md` | Microsoft runtime provenance and terms record; no standard licence text copied. | No standard licence match is expected. This ties to `runtime:msvc`. D-5 entitlement and legal review remain open. |
| `licenses/Qt/third-party/attribution/qtgui-icc-srgb-color-profile.txt` | ICC sRGB profile attribution. It contains the ICC copyright and permission text. | ScanCode reports 2 ICC copyrights and no licence match. The notice text is present; wording review is open. |
| `licenses/cryptography/sboms/sbom.json` | SBOM metadata. | No licence text is expected. Companion notice files have detections. |
| `licenses/cryptography/third-party/licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS` | Acknowledgement list. | Supporting attribution only. |
| `licenses/cryptography/third-party/openssl/ACKNOWLEDGEMENTS.md` | Acknowledgement list. | Supporting attribution only. |
| `licenses/cryptography/third-party/openssl/AUTHORS.md` | Author list. | Supporting attribution only. |
| `licenses/et_xmlfile/AUTHORS.txt` | Author list. | Supporting attribution only. |
| `licenses/mtdxpdf/fonts/README.md` | Font directory notice policy. It states that no general document fonts are bundled yet. | No licence text is expected. |

None of these 8 files is an absent primary third-party licence file. Two need manual review: the ICC attribution wording and the Microsoft terms (already tracked under D-5). The other six are metadata or attribution records.

### 2.4 Component coverage

| Scope | Components | With at least one licence detection | No detection | Comment |
| --- | ---: | ---: | ---: | --- |
| `python-package` | 13 | 13 | 0 | All runtime Python packages have notice detections. |
| `runtime` | 8 | 7 | 1 | `runtime:msvc` has no standard licence detection. |
| `qt-third-party` | 59 | 58 | 1 | `qt:qtgui:icc-srgb-color-profile` has no licence detection. |
| `mtdxpdf-rust` | 130 | 130 | 0 | All crate notice sets have detections. |
| `skia` | 9 | 9 | 0 | All Skia notice sets have detections. |
| `cryptography-rust` | 40 | 40 | 0 | All crate notice sets have detections. |
| **Total** | **259** | **257** | **2** | |

Runtime package examples are consistent with the notice families: `cffi` detects `mit-0`, `defusedxml` detects `psf-2.0`, `openpyxl` detects `mit`, and `pypdfium2` detects `apache-2.0`, `bsd-new`, and `cc-by-4.0`. The composite notices for `cryptography`, `PySide6_Essentials`, and `shiboken6` contain several licence families. These matches show notice text is present. They do not prove which code is linked.

An automated keyword check matched 256 of 259 components to an expected licence family. The three exceptions are the two zero-detection components above and `qt:qtgui:xsvg`:

- `qt:qtgui:xsvg` declares "Historical Permission Notice and Disclaimer - sell variant" in the manifest. The notice contains the full permission text, and ScanCode reports `x11-keith-packard`. This is a licence-label difference for manual confirmation.

The manifest records 143 components where `declared_license` differs from the selected `license`: 109 `mtdxpdf-rust` components and 34 `cryptography-rust` components. This is governed by the existing manifest licence selection rule. It is an existing dual-licence review item, not a new ScanCode mismatch.

## 3. Repository notices versus the candidate notice package

- The repository notice report has 343 files. The candidate notice report has 336 files.
- The candidate `licenses/` tree has 332 files. All 332 files also exist in `dev/ThirdPartyLicenses/`.
- The repository has 11 other files: 10 `.gitkeep` files and `_Tracker.xlsx`. They have no licence detections. The internal tracker is excluded from the candidate package.
- Of the 332 mirrored files, 328 are byte-identical. Four text files changed after the candidate build: `licenses/Qt/SOURCE-OFFER.md`, `licenses/Qt/third-party/LGPL-OBLIGATIONS.md`, `licenses/Qt/third-party/README.md`, and `licenses/README.txt`. The candidate snapshot remains the authority for candidate-003. The current repository copies differ as recorded in `COVERAGE_GAPS.md`.
- Independent runs show expression-grouping differences on seven files with identical bytes. The candidate report and artifact notice report differ on these files. The Source report and repository notice report show the same seven-file difference on the current tree. Candidate and artifact detection counts per file match, and copyright results match. The files are:
  - `licenses/README.txt`
  - `licenses/Qt/third-party/README.md`
  - `licenses/Qt/third-party/components.json`
  - `licenses/cryptography/third-party/components.json`
  - `licenses/et_xmlfile/LICENCE.python`
  - `licenses/mtdxpdf/third-party/README.md`
  - `licenses/mtdxpdf/third-party/components.json`
- Five of the 328 byte-identical mirrored files show detection-expression differences between the candidate and repository reports. This is consistent with the same run variance, not byte drift.

This variance is a tool reproducibility limit. It does not change file hashes, notice presence, or copyright results for these files. Use the candidate notice folder and manifest for candidate-003.

## 4. Source report

- The Source report covers 632 files. It has 1,687 licence detections in 344 files and 1,435 copyright strings in 261 files.
- `dev/ThirdPartyLicenses/` accounts for 343 files, 1,438 licence detections in 324 files, and 1,403 copyright strings in 247 files.
- Outside that notice folder, 20 files have 249 licence detections: 11 docs files (183), 2 packaging files (39), 4 dev root files (10), 1 `Code clean up files` document (14), and 2 repository root files (3).
- ScanCode skipped `.gitignore` and `dev/.gitattributes` through its default VCS ignore. Neither is a product-code licence signal.

### 4.1 URV Python source

There are 208 Python files under `dev/`. ScanCode finds licence text in only 6:

- `desktop_app.py`
- `test_document_viewer_dock.py`
- `test_macos_build.py`
- `test_release_build.py`
- `packaging/build_release.py`
- `packaging/notice_package.py`

The other 202 Python files have no licence detection. `desktop_app.py` contains GPL/LGPL notice text. The test and packaging files contain fixture, notice-catalogue, or attribution strings.

The repository root `LICENSE` detects `gpl-3.0`. `README.md` detects `gpl-3.0-plus` and `lgpl-3.0`. Repository-level GPL notice evidence therefore exists. ScanCode does not find per-file licence text in 202 development Python files. This is a documentation review question. It is not proof of missing third-party notices or a confirmed violation.

### 4.2 Source package detection

The Source report contains three package records:

- `requirements.txt` as an unnamed `pypi` package with 10 dependency entries: 9 direct runtime packages and `pyflakes`. All entries are marked runtime and direct. `pyflakes` is build-only.
- `urv.spec` and `urv_macos.spec` as `rpm` packages. These are PyInstaller spec files, so these are false positives.

The requirement extraction misses the lockfile transitive runtime packages `shiboken6`, `cffi`, `pycparser`, and `et_xmlfile`. No top-level source packages are found. Use `dependency_inventory/` and `distribution_inventory/` as the authorities for package scope.

## 5. Artifact report

- The Artifact report has 337 files: `dist/URV.exe` and 336 notice files. All notice file SHA-256 values match the candidate notice report.
- ScanCode records `dist/URV.exe` as 75,883,952 bytes with SHA-256 `2f4a741d48a6efd89e8db6629f438dc1af55b79d31c9200a17f01f61bd7510ee`. This matches the signed candidate-003 executable in `release_artifacts.json`.
- Package metadata identifies `winexe`, name `Universal Regulatory Viewer`, and version `0.4.2`. The manifest application record has the same name and version. The manifest declares `GPL-3.0-or-later` with `LICENSE`. ScanCode extracts no package licence expression for `URV.exe`, so the artifact report does not confirm or contradict that declared licence.
- `URV.exe` has 19 licence detection groups and 2 copyright findings. All licence matches are short fragments of 2 to 5 tokens. The expressions include known families: Microsoft, OpenSSL, GPL/LGPL, commercial, MPL, Apache, BSD, MIT, X11, libpng, zlib, boost, Unicode, Python, and CC-BY-4.0.
- Some detection labels have no matching component or notice name: `ace-tao`, `fastcgi-devkit`, and `x11-tiff`. A text search of `ThirdPartyLicenses/` finds none of these names. `unknown-license-reference` is also present and is not a licence name. These labels are low-specificity fragment matches. They are not evidence of a new component.
- The copyright findings are `Copyright 1995-2026 Mark Adler` and `Copyright 2026 Michael Matthews`. `Mark Adler` appears in seven zlib-related notice files. The Michael Matthews line is the URV copyright notice. No new copyright holder is identified.
- ScanCode does not unpack the PyInstaller one-file archive. The Artifact report cannot enumerate modules, Qt plugins, Rust crates, Skia code, or OpenSSL internals. It adds no confirmed component and does not replace the binary composition records.

## 6. Classification of results

### Confirmed findings

1. The candidate notice manifest is complete against the scan report. All 335 listed files exist with matching SHA-256 values. All 259 components have notice files. The only extra file is `manifest.json`.
2. Licence text is detected for 257 of 259 components. All 13 runtime Python packages are covered. The two zero-detection components are the ICC sRGB profile and Microsoft runtime. None of the 8 manifest files without a licence detection is a missing primary licence file.
3. The Artifact report confirms the signed candidate-003 executable hash and metadata. Its notice file set and hashes match the candidate notice report. It identifies no new component or copyright holder.
4. The repository-level GPL notice is present. The third-party notice folder accounts for 1,438 of 1,687 Source licence detections. ScanCode finds no licence text in 202 development Python files.
5. The candidate and repository notice trees match for 328 of 332 mirrored files. Four changed text files and 11 repository-only files are explained. The candidate snapshot remains intact.

### Tool limits and observed tool behavior

- JSON metadata and SBOM files cause about 70% of notice report detections. Raw detection totals are not component counts.
- The detector is pattern based. It finds short binary fragments and reports licence labels that do not map to components. It also misses custom or proprietary wording.
- ScanCode does not unpack the one-file executable. It cannot prove embedded module, crate, or DLL contents.
- Independent runs changed licence expression grouping on seven notice files with identical bytes. File hashes, detection counts, and copyright results did not change in the candidate-to-artifact comparison.
- Source package parsing has false positives (`urv.spec` and `urv_macos.spec` as `rpm`) and misses lockfile transitive packages. It also marks `pyflakes` as runtime and direct.
- Default VCS ignores skip `.gitignore` and `dev/.gitattributes`. These files do not carry product licence text.
- Copyright extraction lists text strings. It does not validate authorship, ownership, or legal sufficiency.

### Review questions (not confirmed violations)

1. **ICC sRGB attribution:** `qt:qtgui:icc-srgb-color-profile` has the ICC copyright and permission text in its notice, but ScanCode finds no licence match. Confirm that the custom International Color Consortium License wording is sufficient.
2. **Microsoft runtime:** `runtime:msvc` has a terms and provenance record and no standard licence detection. D-5 entitlement and legal review of the Qt-signed DLL copies remain open under F-05.
3. **XSVG licence label:** `qt:qtgui:xsvg` declares the HPND-sell-variant wording, while ScanCode reports `x11-keith-packard`. The full permission text is present. Confirm the licence-label mapping for the review record.
4. **Per-file source notices:** 202 development Python files have no detectable licence text. The root `LICENSE` and `README.md` contain the repository-level GPL/LGPL statements. Confirm whether the independent reviewer expects per-file headers or accepts the repository-level statement.
5. **Artifact short labels:** `ace-tao`, `fastcgi-devkit`, and `x11-tiff` appear only as short fragment labels in `URV.exe`. No matching notice names exist. Treat them as false-positive candidates unless separate binary evidence shows otherwise.
6. **Dual-licence selections:** 143 Rust-scope components select a licence that differs from `declared_license`. Confirm the existing selection rule and attribution under the open D-7 review; do not change the recorded selections here.

Existing legal and release items remain unchanged. These include D-3, D-4, D-5, D-7, the F-08 UNKNOWN / not-tested manual items, F-09, and F-10. This reconciliation does not resolve them. (Since this scan, the F-08 post-signing inspection, clean-machine test decision, final security scans, and signed archive were recorded in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.)

## 7. Checklist effect

The reconciliation items in Section C of `LICENSE_REVIEW_CHECKLIST.md` are marked complete for this run. All four reports exist, the hashes are recorded, and the findings are reviewed above. Legal review, owner decisions, and FOSSA remain open; the F-08 final checks are recorded in `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.
