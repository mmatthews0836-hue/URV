# URV Third-Party License Audit — Executive Summary

Audit date: 2026-12-28
Project: Universal Regulatory Viewer (URV), Beta 0.4.2 source (0.4.2 / 0.4.2.0)
Repository: `local-urv-dev`, commit `13bcadd`, branch `main`
Reports: [THIRD_PARTY_LICENSE_AUDIT.md](THIRD_PARTY_LICENSE_AUDIT.md) | [LICENSE_COMPLIANCE_GAPS.md](LICENSE_COMPLIANCE_GAPS.md) | [LICENSE_REMEDIATION_PLAN.md](LICENSE_REMEDIATION_PLAN.md)
Status: Audit completed 2026-12-28. A later same-day source-side remediation pass implemented F-02 to F-06 corrective work; all five are PARTIALLY RESOLVED. On 2026-12-29 the owner selected open source and GPL-3.0-or-later; section 10 records F-07 as PARTIALLY RESOLVED (compatibility review and public source publication remain open). F-01 and built-artifact verification (F-08) remain open. See sections 9 and 10. This is a technical assessment, not legal advice.

---

## 1. Overall compliance assessment

**The evidence does not support public distribution of URV from a third-party licensing perspective today.**

URV's dependency set is fundamentally redistributable. The runtime stack is permissive or LGPLv3 (with a commercial Qt option): Python (PSF-2.0), Qt/PySide6/shiboken6 (LGPLv3/GPLv2/GPLv3 or commercial), pypdfium2/PDFium (BSD-3-Clause/Apache-2.0 plus permissive PDFium dependencies), pypdf (BSD-3-Clause), cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT-0), pycparser (BSD-3-Clause), openpyxl/et_xmlfile (MIT), defusedxml (PSF-2.0), olefile (BSD-2-Clause), and mtdxpdf (MIT plus native third-party code). PyMuPDF/MuPDF (AGPL/commercial) is **not** active: it is absent from current dependencies, imports, build configs, and installed packages. No distribution artifact exists to contradict that.

The blockers are notice, source-availability/relinking, provenance, and packaging gaps, not a defective core library:

1. **Qt/PySide6 LGPLv3 compliance is incomplete.** The repo has the LGPLv3/GPLv2/GPLv3 texts and commercial-reference notices, but no Qt source offer or corresponding source, no relinking/library-replacement mechanism, no commercial license evidence, and no full Qt third-party notices. The planned one-file executable hides Qt DLLs inside the exe, making library replacement impractical. This is the top blocker.
2. **Bundled native third-party notices are missing.** Qt contains its own copies of PDFium, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, Chromium code, libpsl/Public Suffix List (MPL-2.0), Mesa llvmpipe, DejaVu fonts, and others. mtdxpdf's `_native.pyd` contains Skia and about 130 Rust crates. cryptography's `_rust.pyd` contains OpenSSL 4.1.1 and 40 Rust crates. The repository does not ship the required copyright notices/license texts for these embedded components. The mtdxpdf and cryptography wheels include SBOMs that were not copied into the notice package.
3. **No recipient-facing notice package is produced.** The build creates `dist/URV.exe` and build metadata only. The recommended `THIRD-PARTY-NOTICES/` release folder from `docs/RELEASE_BUILD.md` is not generated; license files are only embedded inside the one-file exe.
4. **Microsoft VC++ runtime terms/entitlement are undocumented.** No local evidence exists for the redistributable DLLs expected in the bundle.
5. **No built artifact exists.** All packaging evidence is source-side. Beta 0.4.2 has not been built, signed, or released; the actual executable's contents and versions are unverified.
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
| F-08 | MEDIUM | No built artifact; artifact contents/versions/license files unverified |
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

**F-07 — URV licence and distribution model: PARTIALLY RESOLVED.** The licence choice is made and documented. F-07 is not marked RESOLVED because the source is not yet published and counsel has not confirmed GPL-3.0-or-later compatibility with Qt/PySide6 and all bundled components (D-3).

**Effect on F-01:** The open-source route is selected. F-01 remains open: source publication, prominent Qt licence statements, published Qt source/build materials, and the relinking/source-availability approach for the one-file executable still require completion and counsel review. F-08 and the remaining F-02 to F-06 obligations are unchanged.

**Distribution status:** URV is still NOT CLEARED for public distribution. An open-source licence does not by itself satisfy or close F-01, F-08, fork-maintainer confirmation, Microsoft entitlement, or the remaining notice and verification items. This is a technical record, not legal advice.
