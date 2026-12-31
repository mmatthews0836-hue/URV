# URV Third-Party License Audit — Executive Summary

Audit date: 2026-12-28
Project: Universal Regulatory Viewer (URV), Beta 0.4.2 source (0.4.2 / 0.4.2.0)
Repository: `local-urv-dev`, commit `13bcadd`, branch `main`
Reports: [THIRD_PARTY_LICENSE_AUDIT.md](THIRD_PARTY_LICENSE_AUDIT.md) | [LICENSE_COMPLIANCE_GAPS.md](LICENSE_COMPLIANCE_GAPS.md) | [LICENSE_REMEDIATION_PLAN.md](LICENSE_REMEDIATION_PLAN.md)
Status: Audit completed 2026-12-28. A later same-day source-side remediation pass implemented F-02 to F-06 corrective work; all five are PARTIALLY RESOLVED. On 2026-12-29 the owner selected open source and GPL-3.0-or-later; section 10 records the F-07 owner decision, and section 17 records technical completion and public source publication; F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; public source publication is complete (GitHub repository public at `1130ed6`). On 2026-12-29 an unsigned Beta 0.4.2 candidate was built and inspected; section 11 records F-08 as PARTIALLY RESOLVED and lists the open F-08 checks. On 2026-12-29 F-02 technical Qt notice work was completed (59 Qt components, 2 official Qt 6.12.0 CycloneDX SBOMs); section 12 records F-02 as PARTIALLY RESOLVED only for counsel review of the MPL-2.0 source statement (D-4). Section 13 records the 2026-12-29 F-03 technical completion (bundled WOFF2 notice; Windows prebuilt Skia archive/binary evidence); F-03 remains PARTIALLY RESOLVED only for legal review. Section 14 records the 2026-12-29 F-04 technical completion (full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, source/archive/binary verification); F-04 remains PARTIALLY RESOLVED only for legal review. Section 18 records the 2026-12-29 F-01 technical completion (LGPLv3 dialog notices, Qt/SOURCE-OFFER.md, Qt/BUILD-AND-RELINK.md; required materials 67 to 69); candidate-003 completed next-candidate build/artifact verification on 2026-12-30; F-01 remains PARTIALLY RESOLVED only for D-3/D-4 counsel review. See sections 9 to 18. Section 15 records the 2026-12-29 F-05 technical completion (official Microsoft 14.44.35211.0 payload comparison, import scan, build-machine packaged smoke 15/15); F-05 remains PARTIALLY RESOLVED only for D-5 entitlement/legal review. Section 16 records the 2026-12-29 F-06 technical completion (URV GPL-3.0-or-later LICENSE copied unchanged into the recipient notice package; source package 259 components, 335 files, 332 licence files); Section 17 records the 2026-12-29 F-07 technical completion (licence-compatibility inventory, source-publication readiness, and public source publication); F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; public source publication is complete (GitHub repository public at `1130ed6`). Candidate-003 (2026-12-30) built from commit `126a65f` and passed notice-package verification (259 components, 335 files, 332 licence files) and independent 20-check artifact inspection; F-08 remains PARTIALLY RESOLVED for signing, clean-machine smoke/manual checks, and final scans. On 2026-12-31 the owner added a commercial dual-licence option (GPL-3.0-or-later for the public source and existing copies, plus a separate paid commercial licence from the copyright holder; root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). F-07 remains PARTIALLY RESOLVED, and counsel review now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 or a commercial Qt licence; D-3, D-4, D-5). This is a technical assessment, not legal advice.

---

## 1. Overall compliance assessment

**The evidence does not support public distribution of URV from a third-party licensing perspective today.**

URV's dependency set is fundamentally redistributable. The runtime stack is permissive or LGPLv3 (with a commercial Qt option): Python (PSF-2.0), Qt/PySide6/shiboken6 (LGPLv3/GPLv2/GPLv3 or commercial), pypdfium2/PDFium (BSD-3-Clause/Apache-2.0 plus permissive PDFium dependencies), pypdf (BSD-3-Clause), cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT-0), pycparser (BSD-3-Clause), openpyxl/et_xmlfile (MIT), defusedxml (PSF-2.0), olefile (BSD-2-Clause), and mtdxpdf (MIT plus native third-party code). PyMuPDF/MuPDF (AGPL/commercial) is **not** active: it is absent from current dependencies, imports, build configs, and installed packages. No distribution artifact exists to contradict that.

The blockers are notice, source-availability/relinking, provenance, and packaging gaps, not a defective core library:

1. **Qt/PySide6 LGPLv3 compliance is incomplete.** The repo has the LGPLv3/GPLv2/GPLv3 texts and commercial-reference notices, but no Qt source offer or corresponding source, no relinking/library-replacement mechanism, no commercial license evidence, and no full Qt third-party notices. The planned one-file executable hides Qt DLLs inside the exe, making library replacement impractical. This is the top blocker.
2. **Bundled native third-party notices are missing.** Qt contains its own copies of PDFium, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, Chromium code, libpsl/Public Suffix List (MPL-2.0), Mesa llvmpipe, DejaVu fonts, and others. mtdxpdf's `_native.pyd` contains Skia and about 130 Rust crates. cryptography's `_rust.pyd` contains OpenSSL 4.1.1 and 40 Rust crates. The repository does not ship the required copyright notices/license texts for these embedded components. The mtdxpdf and cryptography wheels include SBOMs that were not copied into the notice package.
3. **No recipient-facing notice package is produced.** The build creates `dist/URV.exe` and build metadata only. The recommended `THIRD-PARTY-NOTICES/` release folder from `docs/RELEASE_BUILD.md` is not generated; license files are only embedded inside the one-file exe.
4. **Microsoft VC++ runtime terms/entitlement are undocumented.** No local evidence exists for the redistributable DLLs expected in the bundle.
5. **No built artifact exists (audit snapshot; superseded by section 11).** At audit time all packaging evidence was source-side. An unsigned Beta 0.4.2 candidate was later built and statically inspected on 2026-12-29; it is not signed or released, and the open F-08 checks remain.
6. **URV has no own license and the distribution model is undecided.** The README says to add a license before sharing; the internal tracker says "URV will be open source on GitHub" but this is unconfirmed. The model determines the Qt path.

---

## 2. Confirmed issues (highest severity first)

| ID | Severity | Confirmed issue |
| --- | --- | --- |
| F-01 | CRITICAL | Qt/PySide6 one-file distribution lacks LGPLv3 source offer/delivery, relinking mechanism, full notices, or commercial license evidence |
| F-02 | HIGH | Qt embedded third-party notices/license texts missing (including PDFium snapshot, codecs, ICU, FreeType, libpsl/PSL MPL-2.0, Mesa llvmpipe) |
| F-03 | HIGH | mtdxpdf native Rust/Skia third-party notices missing; wheel SBOM not collected |
| F-04 | HIGH | cryptography `_rust.pyd` OpenSSL 4.1.1 and 40 Rust crate notices missing; wheel SBOMs not collected |
| F-05 | HIGH | Microsoft VC++ runtime redistribution terms/entitlement not documented; tracker contradicts README |
| F-06 | HIGH | No release-level `THIRD-PARTY-NOTICES` file/folder generated; notices only inside one-file exe; UI dialog lists names only |
| F-07 | HIGH | No URV license file; distribution model unresolved |
| F-08 | MEDIUM | No built artifact at audit; superseded by section 11: unsigned candidate built and statically inspected 2026-12-29, F-08 PARTIALLY RESOLVED (open checks remain) |
| F-11 | MEDIUM | `ThirdPartyLicenses/README.txt` inaccuracies (e.g., "40 files" vs actual 34 `BUILD_LICENSES`; mtdxpdf SBOM status) |
| F-09 | MEDIUM | OpenSSL 3.5.9 exact build/NOTICE verification pending |
| F-10 | MEDIUM | CPython incorporated library versions/provenance not verified for final artifact |
| F-12 | LOW | pypdfium2 BSD text has placeholder copyright; no pypdfium2 author notice |
| F-13 | LOW | `assets/logo.png` unreferenced with unverified provenance; bundled by assets scan |
| F-14 | LOW | macOS prototype build bypasses Qt license inventory check (internal, "DO NOT DISTRIBUTE") |
| F-15 | LOW | Internal `_Tracker.xlsx` has stale/contradictory rows (excluded from packaging) |

---

## 3. Potential issues and legal interpretation items

- **LGPLv3 combined-work sufficiency for a one-file exe:** Whether source delivery/written offer plus build instructions meets §4(d), or whether a one-folder layout is needed, requires legal review.
- **MPL-2.0 source availability** for Public Suffix List data inside Qt Network.
- **mtdxpdf/Skia coverage:** The wheel SBOM lists 130 Rust components but may not fully cover Skia's C++ third-party contents; fork-maintainer confirmation or build inspection is needed.
- **OpenSSL 4.1.1 and Rust NOTICE files:** Verify whether any upstream NOTICE content requires reproduction.
- **Microsoft VC++ redistributable entitlement:** Verify against Microsoft's current terms for the exact DLL versions.
- **ICH eCTD v4 label reuse** in `config/ectd_v4_contexts.json` (unverified origin).
- **Adobe PDF trademark usage** per Qt's PDF licensing notes (no Adobe marks found; review product text).
- **`self_cell` 1.3.0** in cryptography's SBOM is `Apache-2.0 OR GPL-2.0-only`; the Apache-2.0 option is available, so no copyleft is required if documented.

---

## 4. Missing information

- A built Beta 0.4.2 executable or release archive; actual bundled file list, native binary versions/hashes, and whether all notice files are embedded.
- Evidence of a commercial Qt license (none found).
- URV's own license choice and distribution model.
- Qt 6.12 third-party notice/license texts and SBOM for the exact shipped Qt modules/plugins.
- Skia C++ third-party license inventory for `skia-bindings` 0.93.1 inside `dxpdf/_native.pyd`.
- Microsoft Visual C++ redistributable terms/entitlement evidence for the shipped DLL versions.
- OpenSSL 3.5.9 and 4.1.1 NOTICE content and exact built copies; exact CPython incorporated library versions/provenance.
- Provenance for `assets/logo.png` and `config/ectd_v4_contexts.json`.
- Any NOTICE files for Rust crates compiled into `cryptography/_rust.pyd`.

---

## 5. Highest-priority corrective actions

1. **Decide the distribution model and URV license.** (Minimum: free proprietary with LGPL route, commercial proprietary with LGPL or commercial Qt license, or open source under a GPLv3-compatible license.)
2. **Close the Qt/PySide6 LGPLv3 package.** Add the full Qt third-party notices, LGPLv3+GPLv3 texts, Qt copyright/prominent LGPLv3 statement, and either publish URV source with Qt source/build instructions (open-source route) or provide a written Qt source offer under URV control plus a practical relinking/replacement mechanism (proprietary route; evaluate onedir packaging), or document a commercial Qt license.
3. **Add notices for embedded native components:** Qt third-party code (including Qt PDF's PDFium snapshot and PSL MPL-2.0), mtdxpdf's Skia/Rust components (use its wheel SBOM), and cryptography's OpenSSL 4.1.1/Rust components (use its wheel SBOM). Include license texts and copyright notices, not only SBOMs.
4. **Create a release-level `THIRD-PARTY-NOTICES/` folder or combined notice file** beside `URV.exe` in the release archive, and reference it from the About/Help dialogs. Update the existing embedded license collection to include the new materials.
5. **Verify Microsoft VC++ runtime redistribution terms/entitlement** and document them; fix the contradicting tracker/README status.
6. **Build and inspect the artifact:** confirm required license files and modules, no PyMuPDF/ReadStat/QML/Quick/WebEngine/VirtualKeyboard, version metadata, and native hashes/versions; run packaged smoke checks.
7. **Fix smaller items:** README file-count/status accuracy, pypdfium2 attribution, `logo.png` provenance/exclusion, tracker cleanup, macOS prototype exception.

---

## 6. Recommended next steps

1. Treat Beta 0.4.2 as **not ready for public distribution** until the required actions in `LICENSE_REMEDIATION_PLAN.md` section A are complete.
2. Have the owner decide the distribution model/license (action A-1). Do not publish source or executables until that decision is recorded.
3. Assign a license/compliance owner to assemble the Qt third-party notice set from Qt's official attribution/SBOM data and to compile the mtdxpdf and cryptography SBOM-based notices (actions A-3 to A-5). These are documentation tasks, not code rewrites.
4. Have counsel review the LGPLv3 relinking/source-offer design (and any commercial Qt option), the MPL-2.0 question, Microsoft runtime redistribution, and mtdxpdf/Skia coverage (section D of the remediation plan).
5. After those inputs, implement the release notice folder and verifier/test updates, then run the isolated hash-locked build and inspect the artifact (actions A-7 to A-10).
6. Keep PyMuPDF excluded; retain the `static_checks.py` guard and verify its absence in the built exe.
7. Do not distribute historical Alpha executables (the earlier Alpha contained PyMuPDF/MuPDF under AGPL/commercial terms and is outside the current compliant stack).

---

## 7. Does the evidence support public distribution from a third-party licensing perspective?

**No.** The current source-side evidence does not support public distribution of a URV executable. The core dependency licenses are compatible with distribution, and PyMuPDF is not active, but required Qt LGPLv3 compliance materials (source offer/relinking/full notices), embedded native-component notices (Qt third-party code, mtdxpdf/Skia, cryptography/OpenSSL), recipient-facing notice packaging, Microsoft runtime entitlement documentation, and built-artifact verification are incomplete. The repository's own `ThirdPartyLicenses/README.txt` and R8 report already flag these blockers. This summary does not declare compliance merely because no automated scan found a defect; it records the specific missing obligations and unresolved questions.

---

## 8. Limitations of this summary

- No executable, release archive, or distribution directory existed to inspect. All bundle content statements are based on source manifests, packaging configuration, installed wheels, the `.venv`, and historical provenance records.
- License terms were checked against installed package metadata, included license files, and official Qt/PyPI/PyInstaller/cryptography pages available on 2026-12-28. This is not a legal opinion and does not substitute for counsel review.
- The audit was read-only; no dependencies, source files, packaging files, or license materials were changed. (Later same-day remediation work is recorded in section 9.)

---

## 9. Remediation implementation update (2026-12-28, F-02 to F-06)

This section records the authorized source-side implementation pass. It updates the audit status for F-02 to F-06 only. No dependencies, requirements locks, `urv.spec`, application functionality, or URV licensing model were changed; no commit or push was made. No `URV.exe` exists in the workspace, so artifact-level verification is still outstanding and public distribution is still not supported.

| Finding | Subject | Final status |
| --- | --- | --- |
| F-02 | Qt third-party notices | PARTIALLY RESOLVED |
| F-03 | mtdxpdf Rust/Skia notices | PARTIALLY RESOLVED |
| F-04 | cryptography/OpenSSL/Rust notices | PARTIALLY RESOLVED |
| F-05 | Microsoft VC++ runtime | PARTIALLY RESOLVED |
| F-06 | Recipient notice package | PARTIALLY RESOLVED |

### F-02 — Qt third-party licensing: PARTIALLY RESOLVED

- **Original issue:** Qt 6.12.0 third-party copyright notices, license texts, and MPL-2.0/PSL source information were missing; PySide6 wheels contain only `LicenseRef-Qt-Commercial.txt` and no SBOM.
- **Corrective action taken:** Built a Qt third-party catalogue scoped to the shipped Windows modules. Qt Core/GUI/Network/Image Formats entries (44) come from exact Qt 6.12.0 source tags (`qtbase@v6.12.0`, `qtimageformats@v6.12.0`); Qt PDF (9 entries), Mesa llvmpipe, and LLVM (2 entries) come from Qt 6.12 online attribution pages (site label 6.12.1). Excluded six non-Windows components with reasons. Added MPL-2.0 source statement, LGPL obligations list, expected bundle inventory, and component/hash record.
- **Files created or modified:** `ThirdPartyLicenses/Qt/third-party/{README.md,components.json,MPL-2.0-SOURCE-STATEMENT.md,LGPL-OBLIGATIONS.md,SHIPPED-INVENTORY.md}`, `ThirdPartyLicenses/Qt/third-party/attribution/*.txt` (55 files); `ThirdPartyLicenses/README.txt` (item 2); `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** 55 attribution files with full copyright/license text and sources; exact-version differences against 6.12.1 docs confirmed and avoided where 6.12.0 tag data exists (for example libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2); Qt PDF libpng page 404 handled with qtbase v6.12.0 notice plus note; `components.json` records SHA-256 and source URLs/tags.
- **Tests performed:** `static_checks.py` PASS; third-party material and spec selection tests pass; notice-package assembly/verification pass; no built Qt artifact to inspect.
- **Remaining obligations:** Exact Qt 6.12.0 SBOM for Qt PDF and `opengl32sw.dll` (Qt Online Installer kit or configured build) to close the 6.12.1-labeled page and libpng-substitution caveats; match actual built Qt file list to notices (F-08); LGPLv3 compliance (F-01); licensing-model/Qt route (F-07); counsel review of MPL-2.0 source statement (D-4).
- **Final status:** PARTIALLY RESOLVED.

### F-03 — mtdxpdf native third-party notices: PARTIALLY RESOLVED

- **Original issue:** mtdxpdf 0.4.0 SBOM was not preserved; notices/texts for Skia and about 130 Rust crates were missing.
- **Corrective action taken:** Preserved the wheel SBOM; mapped all 130 declared components to selected license texts and author/copyright lines (license texts from published crate archives via docs.rs; project repository texts where an archive omitted a license file); applied and documented the license selection rule; included Skia BSD-3 license and third-party notices for FreeType, HarfBuzz, ICU, Expat, libjpeg-turbo, libpng, zlib, and Wuffs using Skia DEPS-pinned revisions and rust-skia metadata.
- **Files created or modified:** `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`; `ThirdPartyLicenses/mtdxpdf/third-party/{README.md,components.json}`; `licenses/<name>-<version>/` (130 component sets, 132 license files); `skia/NOTICE.md`, `skia/LICENSE.txt`, `skia/licenses/*` (9 files); `ThirdPartyLicenses/README.txt` (item 12); `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `ThirdPartyLicenses/_Tracker.xlsx`.
- **Supporting evidence:** SBOM SHA-256 `8cba424927a72ca8120804be428ad5f0d405d7f27824206dade5adacd2850e7b`, 130 components; selected licenses 119 MIT, 4 BSD-3-Clause, 2 Apache-2.0, 1 BSD-3-Clause AND MIT, 1 Zlib, 1 ISC, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0; `skia-bindings` 0.93.1 metadata `m145-0.92.0`, rust-skia commit `319323662b1685a112f5459850463271d984b156`; dxpdf features `embed-freetype`, `textlayout` (plus defaults `binary-cache`, `embed-icudtl`, `pdf`); `_native.pyd` strings corroborate libraries; `skia/NOTICE.md` records limitations.
- **Tests performed:** Notice package includes all 130 Rust components and 9 Skia components with non-empty notices; static checks and release tests pass; no built artifact to inspect.
- **Remaining obligations:** Fork-maintainer confirmation (github.com/mtt-mtt/dxpdf-mt; PyPI owner MtRick) of exact Skia build/prebuilt binary composition and any additional Skia third-party code. Upstream nerdy.pro replied on 2026-12-29 that mtdxpdf is not theirs and looks like a fork of dxpdf; that inquiry did not reach the mtdxpdf publisher, and no request has been sent to the fork maintainer yet. Public mtdxpdf source at commit 68fef23c0f564418c67805281ede7d3189f39bb4 (sdist SHA-256 961878866e6c1b905d896903200b77fb1c5fee25e749f925768949ca9f496068) shows skia-safe features embed-freetype, textlayout, and svg, plus gl on Windows; the Skia notice records these flags. Built-artifact verification of linked crate subset and Skia contents (F-08); legal review. mtdxpdf and DOCX/PDF functionality were not changed.
- **Final status:** PARTIALLY RESOLVED.

### F-04 — cryptography native dependency notices: PARTIALLY RESOLVED

- **Original issue:** cryptography 51.0.1 wheel SBOMs were not collected; notices for statically linked OpenSSL 4.1.1 and 40 Rust crates were missing; OpenSSL provenance/NOTICE status was unrecorded.
- **Corrective action taken:** Copied both wheel SBOMs; recorded OpenSSL 4.1.1 source URL, SHA-256, build flags, and win64 target; included OpenSSL 4.1.1 `LICENSE.txt` and recorded that no `NOTICE` file exists in the tag (HTTP 404); mapped all 40 components to license texts and copyright/author records; documented `self_cell` 1.3.0 selecting Apache-2.0 from `Apache-2.0 OR GPL-2.0-only`; noted seven `cryptography-*` workspace crates use the wheel/project `LICENSE.APACHE`.
- **Files created or modified:** `ThirdPartyLicenses/cryptography/sboms/{sbom.json,cryptography-rust.cyclonedx.json}`; `ThirdPartyLicenses/cryptography/third-party/{README.md,components.json,openssl/LICENSE.txt}`; `licenses/<name>-<version>/` (40 component sets, 41 license files); `ThirdPartyLicenses/README.txt` (items 5, 13); `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** OpenSSL 4.1.1 source SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`, flags `no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit`; `cryptography-rust.cyclonedx.json` SHA-256 `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079`, 40 components; OpenSSL LICENSE.txt 10,175 bytes SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`; selected licenses 27 MIT, 9 Apache-2.0, 2 BSD-3-Clause, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0.
- **Tests performed:** Notice package includes both SBOMs, OpenSSL license, and 40 Rust components; static checks and release tests pass; no built artifact to inspect.
- **Remaining obligations:** Built-artifact verification of `_rust.pyd` (F-08); legal review of notices and any crate/OpenSSL NOTICE obligations (D-7). Cryptography functionality and dependencies were not changed.
- **Final status:** PARTIALLY RESOLVED.

### F-05 — Microsoft Visual C++ runtime: PARTIALLY RESOLVED

- **Original issue:** Runtime DLLs lacked a local inventory, Microsoft terms review, and entitlement record; tracker and recipient README contradicted each other.
- **Corrective action taken:** Inventoried the 20 runtime DLLs in PySide6/shiboken6 6.12.0 (10 each) with file version, Authenticode status, signer, and SHA-256, and recorded the 2 PythonCore DLLs (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` 14.51.36247.0) from the runtime provenance review. Reviewed the Visual Studio 2022 distributable-code page and the C++ redistributing page; documented permitted unmodified `VC\redist` files (excluding `debug_nonredist`), the licensed-Visual-Studio-user limitation, app-local vs. central deployment, the Microsoft/Qt signing split, and missing exact REDIST folder comparison. Updated README item 16 and the tracker row.
- **Files created or modified:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt` (item 16 and unresolved list); `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/build_release.py`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** `MSVC-RUNTIME.md` contains 20 hashed wheel DLL rows (14.44.35211.0 except `vcamp140`/`vcomp140` 14.24.28127.4) plus 2 PythonCore rows, Microsoft URL citations and quoted terms, comparison table, and open items. No `debug_nonredist` files are present.
- **Tests performed:** Static checks and release tests confirm presence, required-path inclusion, and notice-package inclusion; no built executable to confirm the bundled DLL set.
- **Remaining obligations:** Confirm distribution is covered by a licensed Visual Studio user with redistribution rights (D-5); legal review of whether the 7 Qt-signed copies per wheel qualify as permitted unmodified redistributables; verify built-artifact DLL set/versions (F-08). DLLs were not removed or replaced.
- **Final status:** PARTIALLY RESOLVED.

### F-06 — Recipient notice package: PARTIALLY RESOLVED

- **Original issue:** No `THIRD-PARTY-NOTICES/` folder or index was generated; license materials existed only inside the one-file executable; About/Help had no concrete location.
- **Corrective action taken:** Added the standard-library-only `packaging/notice_package.py` to assemble `THIRD-PARTY-NOTICES/{README.md,THIRD-PARTY-LICENSES.md,licenses/,manifest.json}` deterministically and to verify it. Integrated assembly and verification into `packaging/build_release.py` `build()` next to `dist/URV.exe`, added `--verify-notice-package`, extended required third-party notice paths, and updated About/Help dialogs and tests.
- **Files created or modified:** `packaging/notice_package.py` (new); `packaging/build_release.py`, `desktop_app.py`, `test_document_viewer_dock.py`, `test_release_build.py`, `static_checks.py`, `docs/RELEASE_BUILD.md`, `ThirdPartyLicenses/README.txt`.
- **Supporting evidence:** Manifest schema `urv-third-party-notices/1`; 255 component records (13 runtime packages, 8 runtime/infrastructure, 55 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust); 321 files hashed; 319 mirrored license files; deterministic re-assembly byte-identical; verification checks manifest/files/hashes, component uniqueness, notice existence, runtime-lock and build-metadata match, exclusions, mandatory notices, and mirror equality.
- **Tests performed:** `static_checks.py` PASS (204 Python files, 0 defects, 54 required materials); four new notice-package tests plus existing spec/license-helper tests pass; About/Help tests pass; source-side `release_smoke` passes (15 checks, including Qt startup, PDF viewing, DOCX conversion). No isolated executable build was possible (PyInstaller/pefile absent from dev venv; release build needs isolated Windows x64 CPython 3.15), so build-time assembly was not executed against a real executable.
- **Remaining obligations:** Run isolated build; confirm `dist/THIRD-PARTY-NOTICES/` is produced and verified next to real `URV.exe`; compare `bundled-resources.json` and executable file list to the manifest; record signed-artifact evidence (F-08); add recipient release README if an archive is assembled. Automated verification is not legal approval.
- **Final status:** PARTIALLY RESOLVED.

### Updated answer to section 7

**No, the evidence still does not support public distribution.** The notice/attribution gaps F-02 to F-06 are reduced to outstanding verification, supplier/entitlement, and legal-review items, but F-01 (Qt LGPLv3 compliance), F-07 (URV licensing model), and F-08 (built-artifact inspection) remain open. This update does not change URV's licensing model and is not legal advice.

---

## 10. Owner licensing decision update (2026-12-29, F-07)

The owner decided to make URV open source under GPL-3.0-or-later. Root `LICENSE`, root `README.md`, and `docs/DECISIONS.md` now record that decision; the internal tracker, `ThirdPartyLicenses/README.txt`, the Qt licence catalogue, and the notice package status were updated to match.

**F-07 — URV licence and distribution model: PARTIALLY RESOLVED.** The licence choice is made and documented. Section 17 records technical completion and public source publication on 2026-12-29 (GitHub repository public at `1130ed6`). F-07 is not marked RESOLVED because counsel has not confirmed GPL-3.0-or-later compatibility with Qt/PySide6 and all bundled components (D-3).

**Effect on F-01:** The open-source route is selected. F-01 remains open: prominent Qt licence statements, published Qt source/build materials, and the relinking/source-availability approach for the one-file executable still require completion and counsel review. F-08 and the remaining F-02 to F-06 obligations are unchanged.

**Distribution status:** URV is still NOT CLEARED for public distribution. An open-source licence does not by itself satisfy or close F-01, F-08, fork-maintainer confirmation, Microsoft entitlement, or the remaining notice and verification items. This is a technical record, not legal advice.

---

## 11. Unsigned candidate build and artifact inspection update (2026-12-29, F-08)

An unsigned Beta 0.4.2 evaluation candidate was built from commit `149e692` with the isolated hash-locked pipeline: `C:\URV-builds\candidate-001\dist\URV.exe` (78,268,468 bytes, SHA-256 `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`, FileVersion/ProductVersion `0.4.2`, signature `NotSigned`). The build passed `pip check`, `validate_code.py`, PyInstaller packaging, the executable verifier, and notice-package verification (255 components, 321 files, 319 mirrored licence files). Full evidence is in [CANDIDATE_001_ARTIFACT_INSPECTION.md](CANDIDATE_001_ARTIFACT_INSPECTION.md).

**F-08 — built-artifact verification: PARTIALLY RESOLVED.** The archive, PE metadata, application modules, licence resources, and notice package were inspected without executing the executable.

- **Passed:** PE AMD64/GUI subsystem and icon/version resources; all 384 resources, 76 binaries, 503 data entries, and 632 modules present; no PyMuPDF/MuPDF, ReadStat, PyQt/PySide2, QML/Quick/WebEngine/VirtualKeyboard/QtTest, test/development files, or `debug_nonredist`; 319 embedded `ThirdPartyLicenses/` files match the source and notice mirror byte for byte; 57 embedded wheel licence files match the locked packages; manifest hashes and runtime pins match; native `_native.pyd`, `_rust.pyd`, `pdfium.dll`, and `_cffi_backend` hashes match the locked wheel inputs; CPython/SQLite/OpenSSL runtime DLLs match the installed CPython 3.15.2 files.
- **Discrepancies found:** the candidate bundles unsigned `libcrypto-3-x64.dll` and `libssl-3-x64.dll` (version 3.5.9) from the Freebuff Desktop Git `ucrt64\bin` directory, outside the locked inputs; `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` report version `6.140.0.0` while the package pin is `PySide6_Pdf==6.12.0.140` and the records assume Qt 6.12.0; only 10 of the 22 inventoried MSVC runtime DLLs are bundled (all present hashes/versions/signatures match; 2 are Qt-signed); the candidate notice folder has no root `LICENSE` file (the GPLv3 text is present under `licenses/Qt/GPL-3.0-only.txt` with an equivalent LF-normalized hash); and the build-time manifest/README still say no executable was built and omit F-08.
- **Candidate-003 (2026-12-30, F-08):** built from commit `126a65f` at `C:\URV-builds\candidate-003\dist\URV.exe` (75,872,894 bytes, SHA-256 `7a3c37a4d0dba6ae1c8da151c70084ee3b45c7295eb6e9264e417a84ac5a4194`, `NotSigned`). The notice package verifies at 259 components / 335 files / 332 licence files and includes URV `LICENSE` and the F-01 Qt `SOURCE-OFFER.md`/`BUILD-AND-RELINK.md` documents. Independent inspection passed all 20 checks: 603 archive entries; all 397 resources, 74 binaries, 516 data entries, and 632 modules present; 332 embedded `ThirdPartyLicenses/` files match the recipient mirror and source byte for byte; 57 wheel licence files match; native, Qt, and MSVC hashes match; no binary came from outside locked inputs; no unsourced OpenSSL x64 DLLs; no pre-build wording. A signed candidate-003 executable was produced on 2026-12-30 (SHA-256 `2F4A741D…`, Authenticode `Valid`). The tester reported a Windows Sandbox smoke test (9/9 passed) and manual checks on that file: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, settings recovery; UNKNOWN for error paths, worker timeouts, cleanup (`docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`). The owner directed on 2026-12-30 that the clean-machine test is finished (the automated `--release-smoke` was not run and was accepted as not required). The UNKNOWN items remain open; the final artifact/notice comparison, security scans, and signed archive were completed on 2026-12-30 (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`).
- **Open F-08 checks:** (1) clean rebuild completed 2026-12-30 by candidate-002 and candidate-003 (build PATH cleanup and DLL rejection; no unsourced OpenSSL x64 DLLs; refreshed notice package 259 components / 335 files / 332 licence files); (2) resolve the Qt PDF version difference and exact notice/SBOM evidence; (3) update the MSVC record, confirm the omitted DLLs are not needed at runtime, and complete entitlement/Qt-signed-copy review; (4) URV root licence and refreshed recipient notice package completed by candidate-002 and candidate-003 on 2026-12-30; (5) sign and timestamp the executable, verify `Valid`, and recompute hashes; (6) packaged `--release-smoke` was not run; the owner accepted it as not required on 2026-12-30 (clean-machine test finished); (7) complete the manual clean-machine checklist; (8) completed 2026-12-30: final artifact/notice comparison (39/39 checks), Windows Defender scan (no threats), OSV scan of 20 locked pins (0 hits), and the signed archive with checksums (`docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`).

**Effect on F-02 to F-07:** All six remain PARTIALLY RESOLVED. The candidate gives first artifact evidence for built-file matching, but F-02's Qt PDF version/SBOM question, F-03's fork-maintainer confirmation, F-04's legal review, F-05's entitlement and Qt-signed-copy review, F-06's refreshed notice package, and F-07's licence distribution and compatibility/publication items remain open. F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. **Distribution status:** the candidate is unsigned and **NOT CLEARED for public distribution**.
---

## 12. F-02 technical completion update (2026-12-29, F-02)

Qt technical notice work is complete: 59 attribution files (46 Qt 6.12.0 source-tag entries, 11 Qt PDF 6.140.0 entries from `qt/qtwebengine` v6.140.0 / `qtwebengine-chromium` commit `e2b413ea...`, and 2 Mesa llvmpipe 11.2.2 / LLVM 3.6.2 entries) and two official Qt 6.12.0 CycloneDX SBOMs (`qtbase`, `qtimageformats`) are included under `ThirdPartyLicenses/Qt/third-party/`. Candidate-001's 145 Qt entries match the locked wheels; `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` 6.140.0.0 match Qt PDF 6.140.0 (`PySide6_Pdf==6.12.0.140`). F-02 remains PARTIALLY RESOLVED only for counsel review of the MPL-2.0 source-availability statement (D-4). F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 13. F-03 technical completion update (2026-12-29, F-03)

Technical notice and Windows Skia composition work for mtdxpdf 0.4.0 is complete for the current source inventory; F-03 remains PARTIALLY RESOLVED only for legal review. No fork-maintainer confirmation is pending (no request was sent; public source, prebuilt archive, and binary evidence close the technical gap).

- `woofwoof` 1.0.2 (pulled by `fontcull`'s default `woff2` feature) compiles Google WOFF2 C++ in `vendor/woff2`; its license is included as `ThirdPartyLicenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt` (1,090 bytes; SHA-256 `8cefe53dc80c1ac5ad0c3491da9999286433f1276044c85e3b4727f388d2619f`). The 130 mapped Rust components now have 133 license files.
- rust-skia `platform/windows.rs` strips `embed-freetype` on Windows MSVC (`skia_use_freetype=false`). The exact published 0.93.1 Windows prebuilt archive key is `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout` (SHA-256 `a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3`; 23,635,629 bytes; 14 entries). Its `icudtl.dat` (10,468,208 bytes; SHA-256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`) is embedded byte-for-byte in `dxpdf/_native.pyd` (`aa66e2dc...`) at offset `0x1bee448`; 2,812 strings match prebuilt `skia.lib`.
- Prebuilt Skia libraries contain only Skia modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1-motley. No FreeType, libwebp, ANGLE, Vulkan, D3D, EGL, fontconfig, Brotli, WOFF2, DNG SDK, or XPS code is in the prebuilt Skia archive; the FreeType FTL notice is retained conservatively. No full reproducible-build proof exists, but the archive key, source configuration, embedded ICU data, and binary strings agree.
- Candidate-001's frozen snapshot (255 components, 321 files, 319 licence files) predates the F-02, F-03, and F-04 source additions; the current source notice package verifies with 259 components, 332 files, and 330 licence files (see sections 11 and 14 for candidate evidence and the open F-08 refresh). `static_checks.py`, focused `test_release_build` tests, and JSON/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF entries for the restored upstream license copies (`vcpkg-0.2.15/LICENSE-MIT`, `target-lexicon-0.13.6/LICENSE`). Legal review remains open; this is not legal advice.

---

## 14. F-04 technical completion update (2026-12-29, F-04)

Technical notice and source/binary composition work for cryptography 51.0.1 is complete for the current source inventory; F-04 remains PARTIALLY RESOLVED only for legal review (D-7). No dependency, lock, `urv.spec`, or application functionality changed.

- **OpenSSL 4.1.1:** The published `openssl-4.1.1.tar.gz` source archive (55,863,916 bytes; SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`; 6,387 entries) was verified. No `NOTICE` file exists. `openssl/LICENSE.txt` (10,175 bytes; SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`), `openssl/AUTHORS.md` (1,022 bytes; SHA-256 `b9f638dfc06b59c2d3b808186c3b30f713805a5db390f5b77b1703ac58acb83e`), and `openssl/ACKNOWLEDGEMENTS.md` (159 bytes; SHA-256 `58dee45791f007ced048114717f86672778fe75c551827c57e760861446ce3c3`) are included. `ACKNOWLEDGEMENTS.md` only links to https://www.openssl.org/community/thanks.html. `external/perl/Text-Template-1.56` is a build-time Perl module used by `Configure`/`dofile.pl`, not compiled into `_rust.pyd`; it is the only other license-like file in the archive.
- **Published Rust crates:** All 33 published crate archives named in the SBOM were checked for NOTICE, COPYING, COPYRIGHT, AUTHORS, PATENT, and ACKNOWLEDGEMENTS files. No crate has a `NOTICE` file. `pyo3-ffi` 0.30.1 has `ACKNOWLEDGEMENTS` (source 259 bytes; SHA-256 `417ebd38ebf3dfb26a3796b69b6f657215a81bd43032d0efa658515ebd5a9d21`; CRLF copy 265 bytes, SHA-256 `2809da35ec67557a506d9520f57bf2f87b8ca0d8a0e7cc64b966bf7907365167`), added at `licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS`; it states that pyo3-ffi is a Rust reimplementation of the CPython public headers with PyPy metadata and points to CPython and PyPy. CPython's license is already in `Python/LICENSE.txt`; PyPy is not bundled. `openssl` 0.10.82 declares Apache-2.0 and its 618-byte `LICENSE` is only a short notice; full Apache-2.0 text was added at `licenses/openssl-0.10.82/LICENSE-APACHE` (source 11,358 bytes; SHA-256 `c6596eb7be8581c18be736c846fb9173b69eccf6ef94c5135893ec56bd92ba08`; CRLF copy 11,560 bytes, SHA-256 `2e54cd84a645bea25943c75dd8ae67cb291e66a47a11578333c9b4b3b6b86c85`). `vcpkg` 0.2.15 `LICENSE-MIT` and `target-lexicon` 0.13.6 `LICENSE` copies were corrected to match their crate archives. Selected license files match the archives after line-ending normalization. The 40 Rust component sets now contain 43 license/notice files; `self_cell` still selects Apache-2.0 and does not rely on GPL-2.0-only.
- **Workspace crates:** The seven `cryptography-*` 0.51.1 workspace crates were checked in the `pyca/cryptography` tag `51.0.1` source archive (SHA-256 `3fe395796769dbccd432fd17ef95c6771e2c089776359e21ade55243a85170d0`). Root `Cargo.toml` declares `Apache-2.0 OR BSD-3-Clause` and authors `The cryptography developers <cryptography-dev@python.org>`; no separate crate license/NOTICE/acknowledgement files exist; root `LICENSE`, `LICENSE.APACHE`, and `LICENSE.BSD` match the locked wheel; `vectors/LICENSE*` duplicates are test data.
- **Binary evidence:** Installed `cryptography/hazmat/bindings/_rust.pyd` is 10,275,328 bytes with SHA-256 `2ae1a27cbab160132751b03aea62b83a397ba1c050e17e786204c1061dc3468b`; it contains `OpenSSL 4.1.1 1 Dec 2026`, no external OpenSSL DLL name strings, cargo registry paths for 9 published crate versions (asn1 0.25.1, base64 0.23.1, itoa 1.0.19, once_cell 1.21.4, openssl-sys 0.9.118, openssl 0.10.82, pem 4.0.0, pyo3-ffi 0.30.1, pyo3 0.30.1), and source paths for all 7 workspace crates. The 40-component set is a conservative target-all/build-dependency superset; this is not a full reproducible-build proof. Candidate-001 matched `_rust.pyd` and embedded SBOM/license hashes (`07209067...`, `7d5450cb...`), but its frozen snapshot contains the earlier cryptography set (41 Rust files and `openssl/LICENSE.txt`) and predates the four new F-04 files.
- **Files updated:** `ThirdPartyLicenses/cryptography/third-party/{README.md,components.json,openssl/AUTHORS.md,openssl/ACKNOWLEDGEMENTS.md,licenses/openssl-0.10.82/LICENSE-APACHE,licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS,licenses/vcpkg-0.2.15/LICENSE-MIT,licenses/target-lexicon-0.13.6/LICENSE}`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `docs/RELEASE_BUILD.md`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files (candidate-001 frozen snapshot unchanged at 255/321/319); focused `test_release_build` tests pass; JSON/hash/line-ending checks passed. `git diff --check` reports only the two intentional blank-line-at-EOF entries for the upstream-exact `vcpkg-0.2.15/LICENSE-MIT` and `target-lexicon-0.13.6/LICENSE` copies. No legal clearance is claimed.
- **Remaining:** legal review of notices and any additional NOTICE/attribution obligations (D-7); candidate-001 refresh in F-08. F-04 remains PARTIALLY RESOLVED only for legal review; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 15. F-05 technical completion update (2026-12-29, F-05)

Technical review of the Microsoft Visual C++ runtime terms, official Microsoft 14.44.35211.0 payload comparison, import scan, and build-machine runtime confirmation is complete for the locked inputs and candidate-001. F-05 remains PARTIALLY RESOLVED only for D-5 (owner entitlement confirmation and legal review of the two bundled Qt-signed re-signed copies). No dependency, lock, `urv.spec`, or application functionality changed; no new licence files were added.

- **Official Microsoft comparison:** `VC_redist.x64.exe` 14.44.35211.0 (25,635,768 bytes; SHA-256 `cc0ff0eb1dc3f5188ae6300faaf32bf5beeba4bdd6e8e445a9184072096b713b`; Valid Microsoft Corporation) was downloaded from https://aka.ms/vs/17/release/vc_redist.x64.exe and its x64 minimum runtime MSI `vc_runtimeMinimum_x64.msi` (212,992 bytes; SHA-256 `1a02538446a0136b27ebf9965269454e515d7ce9619b7c53521df3d996fe3e4e`) was extracted. All 8 bundled wheel DLLs (`concrt140`, `msvcp140`, `msvcp140_1`, `msvcp140_2`, `msvcp140_codecvt_ids`, `vccorlib140`, `vcruntime140`, `vcruntime140_1`) match the official 14.44.35211.0 PE payload after zeroing the checksum and security directory and removing the certificate table; the signature block differs. This includes both bundled Qt-signed files `PySide6/MSVCP140_1.dll` and `MSVCP140_2.dll`; only the signature block differs. Wheel copies of `vcamp140.dll` and `vcomp140.dll` are older 14.24.28127.4 files that differ from the official payload; neither is bundled. Root `VCRUNTIME140.dll` and `VCRUNTIME140_1.dll` are 14.51.36247.0 from installed official PythonCore 3.15.2 with Valid Microsoft signatures. Version decision: keep the locked 10-file set; no DLLs were removed or replaced.
- **Candidate-001 imports and smoke:** 10 of 22 inputs are bundled (all match locked wheel/PythonCore inputs and signatures: 8 Microsoft, 2 Qt, all Valid). Import scan of all 76 bundled PE entries (normal and delay-load) found only `msvcp140.dll` (22), `msvcp140_1.dll` (4), `msvcp140_2.dll` (1), `vcruntime140.dll` (65), and `vcruntime140_1.dll` (18) imported; no entry imports `concrt140`, `msvcp140_codecvt_ids`, `vcamp140`, `vccorlib140`, `vcomp140`, or any of the 12 omitted DLL names. Packaged `URV.exe --release-smoke report.json` run from a non-project directory on the build machine (2026-12-29) exited 0 with 15/15 checks passed (report SHA-256 `8dc6d886c317e2eddf432175f3172ba62c837494262906415a0487599ccf7c1a`); candidate `URV.exe` hash was unchanged (`2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`). The build machine has system System32 VC runtime 14.42.34438.0; clean-machine smoke without a system VC++ runtime remains an F-08 check.
- **Files updated:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; and the four compliance documents. Notice package counts are unchanged (259 components, 332 files, 330 licence files); candidate-001 frozen snapshot is unchanged.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files; focused `test_release_build` tests pass; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** D-5 owner confirmation that distribution is covered by a licensed Visual Studio user with redistribution rights and legal review of whether the two bundled Qt-signed re-signed copies qualify as permitted unmodified redistributables. F-05 remains PARTIALLY RESOLVED only for D-5; F-02 to F-04 remain PARTIALLY RESOLVED only for their legal reviews; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. Clean-machine smoke is tracked under F-08.

---

## 16. F-06 technical completion update (2026-12-29, F-06)

Technical work for the recipient-facing notice package (F-06) is complete for the current source inventory. Candidate-002 and candidate-003 completed the next candidate rebuild and package verification on 2026-12-30; F-06 candidate verification is complete, with final signed-artifact verification remaining under F-08. No dependency, lock, `urv.spec`, or application code changed.

- **URV licence in the notice package:** `THIRD-PARTY-NOTICES` now includes `LICENSE` at its root. It is an unchanged copy of repository root `LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`; GPL-3.0-or-later). `README.md`, `THIRD-PARTY-LICENSES.md`, and `manifest.json` label it as URV's own licence, and `manifest.json` records `application.license = GPL-3.0-or-later` and `application.license_file = LICENSE`. The verifier requires the file, checks for GPLv3 text, and requires a byte-for-byte match with repository root `LICENSE`; it rejects a missing or changed `LICENSE`.
- **Package counts:** Source assembly and verification produce 259 components, 333 files, and 330 licence files (previously 332 files). The added file is the top-level `LICENSE`. Candidate-001's frozen snapshot is unchanged at 255 components, 321 files, and 319 licence files and has no root URV `LICENSE`.
- **Files updated:** `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 333 files, 330 licence files; focused `test_release_build` tests pass, including missing URV `LICENSE`, changed URV `LICENSE`, and missing repository `LICENSE` cases; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** candidate-002 and candidate-003 regenerated and verified the notice package on 2026-12-30 (259 components, 335 files, 332 licence files; root `LICENSE` and refreshed materials included); the remaining F-08 checks are the UNKNOWN / not-tested manual items; final scans completed 2026-12-30; signing is done and the clean-machine test is finished by owner decision (2026-12-30; automated `--release-smoke` not run, accepted as not required). F-06 remains PARTIALLY RESOLVED only for that candidate rebuild/refresh under F-08; F-02 to F-05 remain PARTIALLY RESOLVED only for their legal reviews; F-07 remains PARTIALLY RESOLVED; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

## 17. F-07 technical completion update (2026-12-29, F-07)

Technical F-07 work is complete for the current source inventory, and public source publication is complete. F-07 remains PARTIALLY RESOLVED only for D-3 counsel review. No dependency, lock file, `urv.spec`, application code, or functionality changed.

- **Owner licence decision (already recorded):** URV is licensed under GPL-3.0-or-later (root `LICENSE`, `README.md`, `docs/DECISIONS.md`). Repository root `LICENSE` is the GNU GPL version 3 text (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`). The source notice package copies it unchanged to `THIRD-PARTY-NOTICES/LICENSE` and verifies it byte-for-byte (F-06).
- **Technical licence inventory (metadata check, not a legal conclusion):**

| Component | Version | Declared licence(s) or notice basis |
| --- | --- | --- |
| PySide6_Essentials, PySide6_Pdf, shiboken6 | 6.12.0 / 6.12.0.140 / 6.12.0 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| pypdfium2 | 5.16.0 | BSD-3-Clause, Apache-2.0, PDFium dependency licences (notices bundled) |
| pypdf | 7.3.1 | BSD-3-Clause |
| cryptography | 51.0.1 | `Apache-2.0 OR BSD-3-Clause` (OpenSSL 4.1.1 Apache-2.0 notice bundled) |
| cffi / pycparser | 2.1.1 / 3.12 | MIT-0 / BSD-3-Clause |
| openpyxl / et_xmlfile | 3.1.5 / 2.0.0 | MIT / MIT |
| defusedxml | 0.7.1 | PSF-2.0 |
| olefile | 0.47 | BSD |
| mtdxpdf | 0.4.0 | MIT, plus bundled Rust and Skia third-party notices (SBOM; F-03) |
| CPython, SQLite, OpenSSL, PyInstaller bootloader | 3.15.2; embedded; 3.5.9/4.1.1; bootloader | PSF-2.0; public domain; Apache-2.0; GPL-2.0-or-later with bootloader exception |
| Microsoft VC++ runtime DLLs | 14.44.35211.0 payload | Microsoft redistribution terms; technical payload/import evidence complete under F-05; entitlement/legal review D-5 remains open |

- **Technical result:** all locked runtime components declare permissive, LGPL/GPLv3-option, or bootloader-exception licence terms; no component metadata declares a proprietary licence apart from the Microsoft runtime DLLs, which are governed by Microsoft terms and remain under D-5. This is inventory metadata and notice-text evidence, not legal advice or a compatibility opinion. Counsel must still decide D-3: compatibility of GPL-3.0-or-later with the chosen Qt/PySide6/shiboken licence option, the combined-work structure (including the one-file PyInstaller distribution and LGPLv3 section 4 source/relinking requirements), and interactions with the MPL-2.0 source statement (D-4) and the Microsoft runtime (D-5).
- **GPL-only Qt module check:** the Windows lock contains only `PySide6_Essentials`, `PySide6_Pdf`, and `shiboken6`; `PySide6_Addons` is absent. `urv.spec` excludes `PySide6.QtQml`, `PySide6.QtQuick`, `PySide6.QtQuickWidgets`, `PySide6.QtWebEngineCore`, `PySide6.QtWebEngineWidgets`, `PySide6.QtWebEngineQuick`, `PySide6.QtVirtualKeyboard`, `PySide6.QtTest`, PyQt5, PyQt6, and PySide2, and removes `qtvirtualkeyboardplugin.dll`, `qt6virtualkeyboard.dll`, `qt6quick.dll`, and `qt6qml*.dll`. A scan of candidate-001's `bundled-resources.json` (384 resources, 76 binaries, 503 data entries, 632 modules) finds no QML, WebEngine, VirtualKeyboard, QtTest, PyQt, PySide2, QtSQL, QtDBus, QtCharts, QtMultimedia, QtBluetooth, QtOpcUa, QtSpatialAudio, QtQuick3D, or Qt6Test paths; the one `quick` substring match is the `quick-xml-0.39.4` licence path under mtdxpdf third-party licences. Candidate-001 inspection also confirms 145 Qt entries (140 PySide6 and 5 shiboken6), 21 plugins, 99 translations, no QML/Quick/WebEngine/VirtualKeyboard/QtTest, and no `QtSvg.pyd`.
- **Public source publication complete:** On 2026-12-29 the GitHub repository `https://github.com/mmatthews0836-hue/URV` was changed from private to public. GitHub API metadata reports `private: false` and `visibility: public`. An anonymous read test (`GIT_TERMINAL_PROMPT=0 git -c credential.helper= ls-remote https://github.com/mmatthews0836-hue/URV.git refs/heads/main`) succeeds and returns `1130ed6cefa8796c3fdb712db102517022ecf2dd refs/heads/main`. The public `main` branch at `1130ed6` ("Complete F-02 to F-07 licence compliance records and notices.") contains the source tree, root `LICENSE`, the root `README.md` Licence section (GPL-3.0-or-later, SPDX identifier, copyright, LICENSE link, and third-party notice pointer), `dev/docs/DECISIONS.md`, build/test instructions, and the F-02 to F-07 compliance and notice records (the earlier commit `149e692` added the original licence and notice records). Local `main` matched `origin/main` at `1130ed6` at verification. Public source publication is complete; no owner publication action remains for F-07. The F-01 Qt source-availability and relinking package remains separate and open.
- **Files updated for the F-07 work and publication update:** `packaging/notice_package.py`; `docs/DECISIONS.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `ThirdPartyLicenses/Qt/third-party/{README.md,LGPL-OBLIGATIONS.md,components.json}`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; and the four compliance documents.
- **Checks performed:** GitHub API metadata confirmed `private: false` and `visibility: public`, and an anonymous `git ls-remote` returns `1130ed6cefa8796c3fdb712db102517022ecf2dd refs/heads/main`; `static_checks.py` PASS (67 required materials); notice package assembly/verification returns 259 components, 333 files, and 330 licence files; the six focused `test_release_build` notice-package tests pass; JSON, hash, and line-ending checks pass; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries; temporary scripts are removed. No legal clearance is claimed.
- **Remaining:** (1) D-3 counsel review of GPL-3.0-or-later compatibility with Qt/PySide6/shiboken and all bundled components, including the combined-work structure and Qt licence option; (2) the F-01 Qt/PySide6 compliance package (source availability, relinking approach, and final notices). F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; F-02 to F-05 remain PARTIALLY RESOLVED only for their legal reviews; F-06 candidate refresh and verification are complete (candidate-003, 2026-12-30); final signed-artifact verification remains under F-08; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. This is not legal advice and does not clear URV for public binary distribution.

## 18. F-01 technical completion update (2026-12-29, F-01)

- **Technical result:** The technical Qt/PySide6/shiboken6 LGPLv3 compliance package is complete for the current source inventory. About and Third-Party Software dialogs state the LGPL-3.0 use, Qt copyright, notice location (`THIRD-PARTY-NOTICES\licenses\Qt`), and URV's GPL-3.0-or-later licence. `ThirdPartyLicenses/Qt/SOURCE-OFFER.md` gives the LGPL-3.0 statement, upstream Qt 6.12.0 source locations, public URV source pointer, and URV-controlled written source offer through https://github.com/mmatthews0836-hue/URV/issues (at least three years). `ThirdPartyLicenses/Qt/BUILD-AND-RELINK.md` gives the rebuild/relink procedure for modified Qt/PySide6/shiboken6; `LGPL-OBLIGATIONS.md` records each item and remaining counsel questions.
- **Integration and checks:** `build_release.py` requires both new Qt documents (69 required materials). `notice_package.py` includes them and records F-01 as partially resolved; the manifest adds a Qt/URV source-availability entry and points MPL-2.0 to D-4. `static_checks.py` PASS; `notice_package.py --assemble` and `--verify` return status ok (259 components, 335 files, 332 licence files); focused `test_release_build` and About/Help tests pass; JSON, hash, line-ending, and `git diff --check` checks pass.
- **Remaining:** D-3 counsel review of GPL-3.0-or-later compatibility, Qt licence option, and combined-work/relinking/installation wording; D-4 counsel review of the MPL-2.0 source statement; F-08 next-candidate build/artifact verification (modified-Qt rebuild not executed). F-01 remains PARTIALLY RESOLVED only for these items. No legal clearance is claimed.

---

## 2026-12-31 — Commercial licence option update (F-07)

The owner added a commercial dual-licence option on 2026-12-31. URV remains free software under GPL-3.0-or-later for the public source and for copies already released. The copyright holder (Michael Matthews) may also offer URV, including the executable, under a separate paid commercial licence (root `COMMERCIAL-LICENSING.md`). Outside contributions are accepted only under the contributor licence agreement in root `CONTRIBUTING.md`, so the copyright holder keeps the right to offer commercial licences. This is a policy and documentation change only; no dependency, code, binary, candidate, or archive changed. F-07 remains PARTIALLY RESOLVED: counsel review of GPL/LGPL compatibility (D-3) is still open and now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 relinking/source terms or a commercial Qt licence; Microsoft runtime D-5). This is not legal advice.
