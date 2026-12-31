# URV License Remediation Plan

Audit date: 2026-12-28
Repository revision: `local-urv-dev` at commit `13bcadd`
Related reports: [THIRD_PARTY_LICENSE_AUDIT.md](THIRD_PARTY_LICENSE_AUDIT.md), [LICENSE_COMPLIANCE_GAPS.md](LICENSE_COMPLIANCE_GAPS.md)
Scope: Corrective action plan prepared 2026-12-28. A later same-day implementation pass completed source-side work for F-02 to F-06; status and evidence are in section E.12. On 2026-12-29 the owner selected open source and GPL-3.0-or-later; section E.13 records the licence addition and F-07 status (PARTIALLY RESOLVED only for D-3 counsel review and public source publication; technical work complete in section E.20). On 2026-12-29 an unsigned Beta 0.4.2 candidate was built and inspected; section E.14 records F-08 as PARTIALLY RESOLVED and lists the open checks. Section E.15 records the 2026-12-29 F-02 technical completion (59 Qt components, 2 official Qt 6.12.0 SBOMs); F-02 remains PARTIALLY RESOLVED only for counsel review of the MPL-2.0 statement (D-4). Section E.16 records the 2026-12-29 F-03 technical completion (bundled WOFF2 notice; Windows prebuilt Skia archive/binary evidence); F-03 remains PARTIALLY RESOLVED only for legal review. Section E.17 records the 2026-12-29 F-04 technical completion (full Apache-2.0 text for openssl 0.10.82, pyo3-ffi ACKNOWLEDGEMENTS, OpenSSL AUTHORS/ACKNOWLEDGEMENTS, source/archive/binary verification); F-04 remains PARTIALLY RESOLVED only for legal review. Section E.18 records the 2026-12-29 F-05 technical completion (official Microsoft 14.44.35211.0 payload comparison, import scan, build-machine packaged smoke 15/15); F-05 remains PARTIALLY RESOLVED only for D-5 entitlement/legal review. Section E.19 records the 2026-12-29 F-06 technical completion (URV GPL-3.0-or-later LICENSE copied unchanged into the recipient notice package; source package 259 components, 335 files, 332 licence files); Section E.20 records the 2026-12-29 F-07 technical completion (licence-compatibility inventory, source-publication readiness, and public source publication); F-07 remains PARTIALLY RESOLVED only for D-3 counsel review; public source publication is complete (GitHub repository public at `1130ed6`). Section E.21 records the 2026-12-29 F-01 technical completion (LGPLv3 dialog notices, Qt/SOURCE-OFFER.md, Qt/BUILD-AND-RELINK.md; required materials 67 to 69); candidate-003 completed next-candidate build/artifact verification on 2026-12-30; F-01 remains PARTIALLY RESOLVED only for D-3/D-4 counsel review. Candidate-003 (2026-12-30) built from commit `126a65f` and passed notice-package verification (259 components, 335 files, 332 licence files) and independent 20-check artifact inspection; F-08 remains PARTIALLY RESOLVED for signing, clean-machine smoke/manual checks, and final scans. On 2026-12-31 the owner added a commercial dual-licence option (GPL-3.0-or-later for the public source and existing copies, plus a separate paid commercial licence from the copyright holder; root `COMMERCIAL-LICENSING.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`). F-07 remains PARTIALLY RESOLVED, and counsel review now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 or a commercial Qt licence; D-3, D-4, D-5).

This plan favors minimal, targeted corrections. It does not recommend replacing functional libraries. No identified component is unusable solely because of its license: Qt/PySide6, pypdfium2/PDFium, pypdf, cryptography, openpyxl, defusedxml, olefile, and mtdxpdf all permit redistribution. The gaps are mostly notice, source-availability/relinking, provenance, and packaging-material issues. PyMuPDF is already removed and should stay removed.

Complexity scale: Low = hours to about one day; Medium = one to several days; High = architectural or legal/business change.

Section E is the focused, sequenced resolution plan for the HIGH findings F-02 to F-07. Sections A to D remain the full remediation plan (including CRITICAL finding F-01).

---

## A. Required before public distribution

### A-1. Select and document the distribution model and URV license (findings F-01, F-07)

- **What should change:** Record a decision: free proprietary, commercial proprietary, or open source (with the specific URV license, for example GPL-3.0-or-later if open source). If proprietary, choose either the LGPLv3 compliance route or a commercial Qt license. Add a URV `LICENSE` file only when the owner approves the choice.
- **Why:** The model determines the Qt LGPLv3 obligations (source offer/relinking vs. published source vs. commercial license) and the terms recipients receive for URV code. The repository currently has no URV license and an unconfirmed internal note that URV will be open source.
- **Files/processes affected:** Repository root `README.md` "Licence" section; new root `LICENSE` file when approved; `docs/DECISIONS.md`; `ThirdPartyLicenses/_Tracker.xlsx` (internal record); future release notes.
- **Application functionality affected:** None.
- **How to verify afterward:** A written decision exists in `docs/DECISIONS.md`; if open source, the chosen license file is present and compatible with the LGPLv3/GPLv3 obligations; the tracker and README no longer contradict the decision.
- **Status (2026-12-29):** Owner selected open source with GPL-3.0-or-later. The decision and documentation step is complete (`LICENSE`, `README.md`, `docs/DECISIONS.md`, tracker). Technical licence-compatibility inventory and publication readiness are complete, and public source publication is complete (GitHub repository public at `1130ed6`); D-3 counsel review remains open; see sections E.13 and E.20.
- **Complexity:** Low (decision/documentation); Medium if a commercial Qt license or proprietary LGPL package is needed.

### A-2. Close the Qt/PySide6 LGPLv3 compliance package (findings F-01, F-02)

- **What should change:** Based on A-1:
  - **Open-source route:** Publish the complete URV source (and build instructions) under the chosen GPLv3-compatible license with a release archive; include the LGPLv3/GPLv3 texts, Qt copyright notice, a prominent statement that Qt/PySide6/shiboken6 are used under LGPLv3, and the Qt third-party notices (A-3). Document how a recipient can rebuild with a modified Qt.
  - **Proprietary/LGPL route:** Deliver the complete corresponding source for the exact Qt/PySide6/shiboken6 libraries (with modifications, if any) or a written source offer under URV's control (Qt's FAQ states a link to Qt's own source is not sufficient); provide the LGPLv3/GPLv3 texts, Qt copyright notice, prominent LGPLv3 statement, and a practical relinking/replacement mechanism. Because one-file packaging hides Qt DLLs inside the exe, either switch the Windows release to a one-folder (`onedir`) layout with separate Qt DLLs, or provide a documented re-link/repack method with the Corresponding Application Code needed. Obtain legal review of the chosen mechanism.
  - **Commercial Qt route:** Record the commercial license entitlement and confirm coverage of the exact Qt modules; still include Microsoft/Qt third-party notices as required. Do not ship the three `LicenseRef-Qt-Commercial.txt` files as if they were a license grant unless the commercial entitlement is real; they only describe the commercial option.
- **Why:** LGPLv3 §4 requires notices, license texts, and the source/relinking mechanism for a Combined Work. Qt's LGPL terms allow URV's own code to remain under another license only when these conditions are met. The current repository has none of the source/offer/relinking materials, and the one-file executable does not give users a practical way to replace Qt DLLs.
- **Files/processes affected:** New `THIRD-PARTY-NOTICES`/`Qt` materials; `docs/RELEASE_BUILD.md`; release archive process; `urv.spec`/`packaging/build_release.py` if switching to onedir or adding new required notice files; `desktop_app.py` About/Help dialog text (after approval).
- **Application functionality affected:** None for notices/source offer. Switching from one-file to one-folder changes distribution shape and startup/temp extraction behavior; test packaged startup, worker pipes, shortcuts, and `--release-smoke`.
- **How to verify afterward:** A checklist confirms: (a) prominent LGPLv3 statement present; (b) LGPLv3 and GPLv3 texts included; (c) Qt/PySide6/shiboken6 copyright notice included; (d) Qt source delivered or written offer present and under URV control; (e) relinking/replacement documented and tested (or onedir replacement tested); (f) legal review recorded; (g) built artifact contains the same Qt files listed in the notices.
- **Complexity:** Medium (notices + offer/repackaging); High if switching packaging architecture or licensing model.
- **Alternatives:** Buy a commercial Qt license (removes LGPL relinking/source-offer burden for Qt modules; third-party notices inside Qt PDF still apply). Do not replace Qt without a substantiated licensing reason; none exists.

### A-3. Add Qt third-party notices and license texts (finding F-02)

- **What should change:** Obtain Qt 6.12.0's third-party attribution/SBOM data (https://doc.qt.io/qt-6/sbom.html and the attribution pages linked from https://doc.qt.io/qt-6/licenses-used-in-qt.html) for the exact Qt modules/plugins in the built executable. Add full license texts and copyright notices for the shipped components, including at minimum the components Qt documents for Qt GUI/Widgets/Network/Svg/Image Formats/PDF and `opengl32sw.dll` (for example PDFium, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, AGG, Chromium code, lcms, fast_float, DejaVu fonts, libpsl, Public Suffix List MPL-2.0, Mesa llvmpipe MIT/BSL-1.0). Include MPL-2.0 text and a PSL/libpsl source-availability statement. Do not just copy the pypdfium2 license set and assume it covers Qt.
- **Why:** These licenses require notice/license-text reproduction in binary distributions; MPL-2.0 also requires source availability for MPL-covered files. Qt wheels do not ship these notices (`pyside6_*` dist-info has only `LicenseRef-Qt-Commercial.txt`).
- **Files/processes affected:** `ThirdPartyLicenses/` (new `Qt/third-party/` materials); `urv.spec` (automatic inclusion via existing ThirdPartyLicenses scan); `packaging/build_release.py` required-path list if specific notices should be enforced; `docs/RELEASE_BUILD.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** Build a mapping table of shipped Qt files/plugins to third-party components; confirm every component's license text/copyright notice is in the release notice package; confirm MPL-2.0 source statement; confirm `build_release.py` executable verifier checks a representative Qt third-party notice path (if added).
- **Complexity:** Medium (one-time per Qt version; use Qt's SBOM/attribution pages).
- **Alternatives:** Limit notices to components actually present in the built artifact (Qt docs allow this). Do not remove required Qt plugins solely to reduce notice volume without packaged testing.

### A-4. Add mtdxpdf native third-party notices (finding F-03)

- **What should change:** Extract `mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json` into the source-side license materials; review it and the Skia build contents; add a notices section listing each component, version, selected license, copyright notice, and full license text where required (MIT, Apache-2.0, BSD-3-Clause, Unicode-3.0, LLVM-exception, Zlib, ISC, etc.); state the chosen license option for dual-licensed components. Confirm whether Skia's C++ third-party code (fonts/codecs/ICU/HarfBuzz/etc.) is covered; if not, obtain Skia's license/attribution inventory for the `skia-bindings` 0.93.1 build. Include the SBOM itself as provenance. Update `ThirdPartyLicenses/mtdxpdf/` and `README.txt`.
- **Why:** MIT/BSD/Apache/Unicode/LLVM licenses require copyright and license notices when binary copies are distributed. The wheel ships only mtdxpdf's MIT license; the SBOM does not replace license texts.
- **Files/processes affected:** `ThirdPartyLicenses/mtdxpdf/`; `urv.spec` (already collects ThirdPartyLicenses folder); `packaging/build_release.py` required paths if specific files must be enforced; `docs/RELEASE_BUILD.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** SBOM component list is mapped to notice entries; all bundled native components have required texts/notices in the release notice package; a review note records that Skia's C++ contents were checked; built exe contains the new notice files.
- **Complexity:** Medium.
- **Alternatives:** If mtdxpdf's native dependencies cannot be documented, remove mtdxpdf from the bundle and accept the existing text-preview fallback for DOCX (loss of DOCX-to-PDF rendering). Do not replace it with a different renderer unless this fallback is unacceptable.

### A-5. Add cryptography native dependency notices (finding F-04)

- **What should change:** Copy and review `cryptography-51.0.1.dist-info/sboms/sbom.json` (OpenSSL 4.1.1 static, build flags) and `cryptography-rust.cyclonedx.json` (40 crates). Add a notices section with license texts and copyright notices for the compiled crates and the OpenSSL 4.1.1 copy, recording the chosen license option for dual-licensed crates (note `self_cell` 1.3.0 is `Apache-2.0 OR GPL-2.0-only`; choose Apache-2.0) and any NOTICE files. Record OpenSSL 4.1.1 provenance separately from the OpenSSL 3.5.9 copy in CPython. Include the SBOMs as provenance and update `ThirdPartyLicenses/README.txt` item 5.
- **Why:** Apache-2.0 and MIT/BSD/Unicode/LLVM terms require license/notice reproduction; the wheel's own three license files do not enumerate its statically linked native dependencies.
- **Files/processes affected:** `ThirdPartyLicenses/cryptography/`; `urv.spec`/`packaging/build_release.py` if new required files are enforced; `docs/RELEASE_BUILD.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** Every SBOM component maps to a license text/notice entry (or to a documented common license set); OpenSSL 4.1.1 source/notice is recorded; built exe includes the new notice files.
- **Complexity:** Medium.
- **Alternatives:** Remove `pypdf[crypto]`/`cryptography`/`cffi`/`pycparser` from the bundle, losing AES-encrypted PDF support. Not recommended while a notice fix is feasible.

### A-6. Verify and document Microsoft VC++ runtime redistribution terms (finding F-05)

- **What should change:** Inspect a future built executable to list the exact bundled MSVC runtime DLLs and versions; review Microsoft's current "Redistributing Visual C++ files" terms for those versions; record the redistribution basis in `ThirdPartyLicenses/` or a provenance note; correct the `_Tracker.xlsx` contradiction. Include any Microsoft-required notice in the release notice package.
- **Why:** Redistribution of Microsoft runtime DLLs requires compliance with Microsoft's redistributable terms; the repository has no local terms/entitlement evidence.
- **Files/processes affected:** `ThirdPartyLicenses/` (new MSVC provenance/notice note); `ThirdPartyLicenses/README.txt`; `docs/RELEASE_BUILD.md`; internal tracker.
- **Application functionality affected:** None.
- **How to verify afterward:** Written provenance note lists exact DLLs/versions, source toolchain/wheel, applicable Microsoft terms URL, and reviewer/date; built artifact matches the list.
- **Complexity:** Low-Medium.
- **Alternatives:** Require the Microsoft VC++ redistributable installer as a prerequisite instead of bundling DLLs (adds an install step). Not recommended unless bundling rights cannot be confirmed.

### A-7. Create a recipient-facing notice package and wire it into the release (finding F-06)

- **What should change:** Have the release process produce a release-level `THIRD-PARTY-NOTICES/` folder (or a single combined `THIRD_PARTY_LICENSES.txt` plus a `licenses/` tree) next to `URV.exe`, containing all current `ThirdPartyLicenses/` content plus the new Qt, mtdxpdf, cryptography, and MSVC materials, and a release `README.txt`. Update the About/Help dialog text to point to the included notice files (after approval) and regenerate checksums after signing. Keep the embedded copy in the exe, but do not rely on it as the only copy.
- **Why:** Notice and license-text obligations apply to distributed copies; a one-file exe hides embedded texts inside a temporary extraction directory. MIT/BSD/Apache/PSF and LGPLv3 §4(b) expect accessible accompanying materials.
- **Files/processes affected:** `packaging/build_release.py` (or a release packaging step); `docs/RELEASE_BUILD.md` (implement the recommended archive structure); `desktop_app.py` dialog text; `README.md`.
- **Application functionality affected:** None (dialog text/docs only).
- **How to verify afterward:** A test release folder contains `URV.exe`, `README.txt`, `THIRD-PARTY-NOTICES/` with all required files, and a manifest/hash list; a script/test asserts the release folder contains no missing required notices and excludes `_Tracker.xlsx`; the About/Help text matches the actual package.
- **Complexity:** Low-Medium.
- **Alternatives:** Ship an installer that places a `licenses` folder beside the exe; or provide a Help menu that opens the bundled notice file from the extracted runtime folder. A website notice page alone is not recommended as the sole mechanism.

### A-8. Build and inspect the actual Windows artifact (finding F-08)

- **What should change:** After explicit authorization, run the isolated locked build (`requirements-build-win.lock`, CPython 3.15 x64 Windows) and inspect `dist/URV.exe`:
  - PE subsystem, icon, version metadata (Beta 0.4.2 / FileVersion 0.4.2 / 0.4.2.0), signature/hash.
  - Archive listing: all required `ThirdPartyLicenses/` and `licenses/` files; no `pymupdf`/`fitz`/`_mupdf`/`mupdfcpp64`/ReadStat; no QML/Quick/WebEngine/VirtualKeyboard; no tests/dev tools.
  - Native binary hashes versus locked wheels/PythonCore; Qt plugin/DLL list; OpenSSL/SQLite/CPython versions where exposed; MSVC DLL versions.
  - Run `--release-smoke` and worker checks on a clean machine.
- **Why:** Source-side spec checks cannot prove the built exe contents. At audit time no Beta 0.4.2 executable or release archive existed. An unsigned evaluation candidate was later built and inspected on 2026-12-29; see section E.14 for results and remaining checks.
- **Files/processes affected:** Build output (`dist/URV.exe`, `build/release/`); release verification records; no source changes unless the verifier needs updates.
- **Application functionality affected:** None directly; release gate.
- **How to verify afterward:** Recorded artifact inspection report, `URV.exe.sha256`, signature status, and verifier output; updated `bundled-resources.json` retained with the release.
- **Complexity:** Low-Medium (existing pipeline/verifier plus inspection script).
- **Alternatives:** None; this is required before distribution.

### A-9. Correct recipient-facing inventory accuracy (finding F-11)

- **What should change:** When assembling the final notices, fix `ThirdPartyLicenses/README.txt`: correct the pypdfium2 `BUILD_LICENSES` count (34 files, not 40), update the mtdxpdf SBOM status, clarify that `LicenseRef-Qt-Commercial.txt` does not grant a commercial license, keep the unresolved-blocker list only while blockers remain, and regenerate the file from the final contents.
- **Why:** The README is the recipient-facing index; inaccurate statements weaken compliance evidence and confuse recipients.
- **Files/processes affected:** `ThirdPartyLicenses/README.txt` (and later the release notice copy).
- **Application functionality affected:** None.
- **How to verify afterward:** File counts in README match the actual folder; statement of status matches the release decision; test/diff confirms the final notice package.
- **Complexity:** Low.
- **Alternatives:** Replace the README with a generated index in A-7.

### A-10. Verification of OpenSSL/CPython runtime provenance (findings F-09, F-10)

- **What should change:** In the built-artifact inspection (A-8), record the exact OpenSSL 3.5.9 copy/source and any NOTICE file; record the exact CPython 3.15.2 build and the versions/provenance of libffi, bzip2, zlib-ng, liblzma, mpdecimal, Expat, and Zstandard; confirm CPython LICENSE.txt covers them and add any missing notice. Update `ThirdPartyLicenses/README.txt` items 1 and 13.
- **Why:** CPython LICENSE.txt and OpenSSL LICENSE.txt are present, but exact compiled component provenance and NOTICE content are unverified.
- **Files/processes affected:** `ThirdPartyLicenses/Python/`, `ThirdPartyLicenses/OpenSSL/`, `ThirdPartyLicenses/README.txt`, build provenance records.
- **Application functionality affected:** None.
- **How to verify afterward:** Provenance record lists versions/hashes and notice mapping; notice package contains any missing notices.
- **Complexity:** Low.
- **Alternatives:** None needed beyond verification.

---

## B. Strongly recommended before public distribution

### B-1. Fix pypdfium2 copyright attribution (finding F-12)

- **What should change:** Add a short pypdfium2 attribution line (project/author copyright and chosen SPDX license option) alongside `pypdfium2/LICENSES/`, and choose/document Apache-2.0 or BSD-3-Clause for the wrapper. Keep the PDFium and BUILD_LICENSES files unchanged.
- **Why:** The wheel's BSD-3-Clause text contains `<year> <owner>` placeholders; proper attribution improves BSD/Apache compliance.
- **Files/processes affected:** `ThirdPartyLicenses/pypdfium2/`; `README.txt`.
- **Application functionality affected:** None.
- **How to verify afterward:** Notice package contains a non-placeholder pypdfium2 attribution and license choice.
- **Complexity:** Low.
- **Alternatives:** Rely on Apache-2.0 option and include its text/attribution; document choice.

### B-2. Confirm or remove `assets/logo.png` (finding F-13)

- **What should change:** Confirm the origin/copyright of `assets/logo.png` (created for URV) and document it, or remove it from `assets/` / add an explicit spec exclusion because it is unreferenced.
- **Why:** The file is bundled by the assets scan but has no provenance; unknown third-party art could add notice obligations.
- **Files/processes affected:** `assets/logo.png`; `docs/RELEASE_BUILD.md` asset table; `urv.spec` if excluded.
- **Application functionality affected:** None (unreferenced).
- **How to verify afterward:** Asset provenance note exists, or the built artifact no longer contains `logo.png`.
- **Complexity:** Low.
- **Alternatives:** Keep if confirmed original URV asset.

### B-3. Decide on release-level verification test additions (findings F-02 to F-06)

- **What should change:** Extend the release verifier or add a release-packaging check that fails if required new notice files (Qt third-party, mtdxpdf, cryptography, MSVC note) or the release-level notice folder are missing, and that checks the release folder excludes internal files. Keep checks source-side runnable with fixtures like existing tests.
- **Why:** The current verifier checks only a subset of notice paths; the new obligations should not silently regress.
- **Files/processes affected:** `packaging/build_release.py`, `test_release_build.py`, `static_checks.py`, `docs/RELEASE_BUILD.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** Focused tests pass with fixture distributions; a dry-run spec selection includes the new files; built artifact verifier requires them.
- **Complexity:** Low-Medium.
- **Alternatives:** Manual release checklist only.

### B-4. Harden the macOS prototype license exception (finding F-14)

- **What should change:** Keep the internal macOS prototype non-distributed. Before any macOS public release, remove `PROTOTYPE_QT_LICENSE_EXCEPTIONS` and apply the same Qt compliance package. Optionally make the prototype build output name/notice explicit and keep the "DO NOT DISTRIBUTE" warning.
- **Why:** The exception bypasses Qt license inventory checks; it is currently limited to Darwin prototype builds with a warning, but must not leak into a public release.
- **Files/processes affected:** `packaging/build_macos.py`, `urv_macos.spec`, `docs/MACOS_DEVELOPMENT_BUILD.md`.
- **Application functionality affected:** None for Windows.
- **How to verify afterward:** Code search confirms the exception is absent from any release build path; macOS release docs include the same notice/compliance gate.
- **Complexity:** Low.
- **Alternatives:** None needed for Windows; keep prototype internal.

---

## C. Recommended maintenance improvements

### C-1. Lightweight license inventory maintenance (Phase 7)

- **What should change:** Adopt a simple per-release process appropriate for a small desktop app:
  1. Keep `requirements-win.lock` as the pin source; after any dependency update, run a short review of `License-Expression`, new `License-File` entries, new native wheels/SBOMs, and license texts; update `THIRD_PARTY_LICENSES`/notices and the `README`.
  2. Keep a single `ThirdPartyLicenses/README.txt` (or generated index) listing component, version, chosen license option, notice files, and source URL/evidence. Record decisions in `docs/DECISIONS.md`.
  3. Use a lightweight automated scan or metadata inventory script (for example a small stdlib script that reads installed dist-info metadata and SBOMs, or an existing scanner if the team prefers) as a prompt for review, not as proof of compliance. Do not add enterprise compliance tooling.
  4. At release time, run `static_checks.py`, `test_release_build.py`, the isolated build, artifact inspection, and a notice-folder check. Compare the built exe's `bundled-resources.json` and notice file list with the approved notice package.
  5. Store SBOMs (cryptography/mtdxpdf; Qt SBOM from Qt) with the release evidence, not just in the wheel cache.
- **Why:** Dependencies and their native contents change; the gaps in this audit came mainly from native wheels' embedded components and from missing release-level notice assembly.
- **Files/processes affected:** `docs/RELEASE_BUILD.md` (add a short release-time license checklist), `ThirdPartyLicenses/README.txt`, optional small helper script in `packaging/` (only if approved), `docs/DECISIONS.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** Next dependency update or release follows the checklist; notice folder check passes; decisions are recorded.
- **Complexity:** Low.

### C-2. Update or archive the internal tracker (finding F-15)

- **What should change:** Replace or update `ThirdPartyLicenses/_Tracker.xlsx` rows so they do not contradict the README (MS runtime, mtdxpdf, Qt, PyMuPDF, open-source plan). Keep it excluded from packaging. Prefer recording license decisions in `docs/DECISIONS.md` or a Markdown inventory.
- **Why:** Stale internal status rows can mislead future maintainers and auditors.
- **Files/processes affected:** `ThirdPartyLicenses/_Tracker.xlsx` (internal), `docs/DECISIONS.md`.
- **Application functionality affected:** None.
- **How to verify afterward:** Tracker no longer contains stale PyMuPDF/open-source claims or contradictory MS runtime status; packaging tests still assert exclusion.
- **Complexity:** Low.

### C-3. Document asset and configuration provenance (findings F-13, F-17)

- **What should change:** Add provenance lines to `docs/RELEASE_BUILD.md` (asset table) or a small `docs/ASSET_PROVENANCE.md`: origin/copyright for `urv.svg`, `urv.ico`, `logo.png`; source/authoring method for `config/ectd_v4_contexts.json`; note that DMS mock JSON files are project-authored. If any config text is transcribed from ICH documents, confirm reuse terms.
- **Why:** Asset/config provenance is part of defending third-party content and supports future audits.
- **Files/processes affected:** `docs/RELEASE_BUILD.md` or new docs file.
- **Application functionality affected:** None.
- **How to verify afterward:** Provenance table covers every bundled asset/config file.
- **Complexity:** Low.

### C-4. Review PDF trademark wording (finding F-18)

- **What should change:** Review UI/help/marketing text for Adobe PDF trademark usage; keep generic "PDF" wording and avoid Adobe-branded marks or implied endorsement.
- **Why:** Qt documents Adobe's PDF trademark restrictions.
- **Files/processes affected:** `README.md`, `desktop_app.py` about/help strings, docs/marketing materials (review only).
- **Application functionality affected:** None.
- **How to verify afterward:** Review note records the check.
- **Complexity:** Low.

---

## D. Items requiring legal interpretation or external advice

| ID | Topic | Why legal/external input is needed | Related findings | Suggested owner/next step |
| --- | --- | --- | --- | --- |
| D-1 | LGPLv3 §4(d) compliance design for one-file PyInstaller distribution (whether source delivery/written offer + relink instructions is sufficient, or onedir is needed) | Involves statutory combined-work, Corresponding Application Code, and installation-information terms | F-01 | Obtain legal review after technical options are documented; compare one-file vs. onedir evidence |
| D-2 | Commercial Qt license option and coverage of current modules/plugins | Commercial entitlement is a contract fact not present in the repo; Qt PDF still carries third-party terms | F-01, F-02 | Confirm with The Qt Company / license owner; record entitlement |
| D-3 | GPL/LGPL compatibility of chosen URV open-source license | Depends on final license choice and combined-work structure | F-07 | Counsel review if URV goes open source; verify GPL-only Qt modules remain excluded |
| D-4 | MPL-2.0 source-availability duty for Public Suffix List data in Qt Network | Whether PSL data is "Covered Software" and how to provide source/notice in a binary distribution | F-02 | Counsel/Qt SBOM review; include MPL-2.0 text and source statement defensively |
| D-5 | Microsoft VC++ redistributable entitlement and notice duties | Microsoft license terms are external contract terms; exact DLL versions depend on build | F-05 | Verify against Microsoft's current redistribution terms for the exact files |
| D-6 | mtdxpdf/Skia native component coverage and fork-maintainer confirmation | SBOM covers Rust crates, not necessarily all Skia C++ third-party contents; fork maintainer may have build/license details | F-03 | Request fork-maintainer confirmation and/or inspect skia-bindings build; compare with Skia attribution |
| D-7 | OpenSSL 4.1.1 / Rust crate NOTICE content | Requires inspecting upstream NOTICE files for the exact crates/source | F-04, F-09 | Technical review of SBOM versions and upstream NOTICE files |
| D-8 | ICH eCTD v4 label reuse in config JSON | Copyright/reuse terms of ICH documents are external | F-17 | Confirm source/authoring; counsel if copied |
| D-9 | Adobe PDF trademark usage | Trademark guidance/application to product text | F-18 | Review marketing/UI strings against Adobe guidelines |

---

## E. Focused resolution plan: HIGH findings F-02 to F-07

Scope: F-02 (Qt third-party notices), F-03 (mtdxpdf native notices), F-04 (cryptography native notices), F-05 (Microsoft VC++ runtime terms), F-06 (recipient notice package), F-07 (URV license and distribution model). F-01 (CRITICAL, Qt LGPLv3 compliance package) is out of scope, but F-07 and the Qt notice work feed F-01. Implementation status: F-02 to F-06 source-side work is complete with remaining obligations recorded in section E.12 (all five are PARTIALLY RESOLVED; section E.14 records the 2026-12-29 unsigned candidate build and inspection); F-07 owner decision recorded 2026-12-29 (GPL-3.0-or-later; PARTIALLY RESOLVED; see section E.13).

### E.0 Goal, target state, and sequencing

**Goal:** Close findings F-02 to F-07 with documentation, notice, provenance, and release-assembly work. Do not replace Qt, mtdxpdf, or cryptography. Do not change application functionality.

**Target state:**

- The distribution model and URV license are decided and documented (F-07).
- Every third-party component embedded in a planned URV executable has a recipient-facing copyright notice and license text, or a documented reason why no notice is required (F-02, F-03, F-04, F-05).
- The release output includes a readable `THIRD-PARTY-NOTICES/` folder beside `URV.exe` (F-06).
- The verifier and tests fail if required notice materials are missing.

**Phases and order:**

| Phase | Work | Findings | Timing (indicative) |
| --- | --- | --- | --- |
| 0 | Decide model/license; send mtdxpdf fork-maintainer request for Skia attribution; freeze expected bundle inventory | F-07, start F-03 | Day 1 |
| 1 | Assemble notice sets (parallel): Qt, mtdxpdf, cryptography, Microsoft runtime evidence | F-02, F-03, F-04, F-05 | Days 2-5 |
| 2 | Build recipient notice package, release assembly step, verifier/tests, README/dialog/docs updates | F-06 | Days 6-7 |
| 3 | Isolated build, artifact inspection, match notices to actual bundle, legal sign-off, release gate | Close-out F-02 to F-07 and F-08 | After approval to build |

Effort estimate for one developer/editor: about 6 to 9 working days, parallelizable to about 4 to 5 calendar days after the Phase 0 decisions. Counsel review and owner decisions add calendar time.

**Dependency on F-01:** The Qt route wording and legal mechanism belong to F-01/A-2. The Qt third-party notice content (F-02) does not depend on the route choice and can start immediately. F-07 must be decided before release wording is final.

---

### E.1 F-07 — Decide and document the distribution model and URV license

**Owner:** Product owner (decision); developer (documentation); counsel (compatibility check if needed).

**Tasks:**

1. Pick one model: free proprietary, commercial proprietary, or open source with a named license. If open source, confirm the license text and compatibility with the Qt LGPLv3/GPLv3 terms. If proprietary, pick the Qt route: LGPLv3 compliance package or commercial Qt license.
2. Record the decision in `docs/DECISIONS.md` with date, choice, Qt route, and any conditions.
3. Update root `README.md` "Licence" section. Add a root `LICENSE` file only when the owner approves the chosen license.
4. Update or archive `ThirdPartyLicenses/_Tracker.xlsx` so it no longer contradicts the decision (see C-2).
5. Confirm the Qt route with counsel (remediation item D-1/D-2) and record the outcome.

**Outputs:** decision entry; README update; optional root `LICENSE`; tracker update/archive.

**Acceptance criteria:**

- Model, URV license, and Qt route are written down in `docs/DECISIONS.md`.
- No repository document says "add a license before sharing" or "URV will be open source" without matching the decision.
- If open source: root `LICENSE` exists and is recorded in README.

**Effort:** 0.5 day plus owner/counsel wait time.

---

### E.2 F-02 — Qt third-party notice and license-text set

**Owner:** Developer/compliance editor. **Reviewer:** counsel for MPL-2.0 statement (D-4).

**Scope:** Qt 6.12.0 libraries, plugins, translations, and `opengl32sw.dll` that PyInstaller collects for the Windows build.

**Step 1 — Freeze the expected Qt file list (Day 1-2):**

- Record the expected shipped Qt files from `urv.spec`, `packaging/build_release.py`, `docs/RELEASE_BUILD.md`, and the installed PySide6 package. Expected groups: `Qt6Core/Gui/Widgets/Network/Svg/Pdf/PdfWidgets.dll`; `PySide6/Qt*.pyd` for the imported modules; `pyside6.abi3.dll`; `shiboken6/Shiboken.pyd` and `shiboken6.abi3.dll`; plugins under `platforms/`, `imageformats/`, `iconengines/`, `styles/`, `tls/`, `networkinformation/`, `generic/`; Qt `translations/*.qm` as collected by hooks; `opengl32sw.dll`.
- Mark the list "expected" until the isolated build produces the actual file list. Match notices to the actual built file list in Phase 3.

**Step 2 — Obtain Qt 6.12.0 third-party data (Day 1-3):**

- Qt publishes SBOMs from Qt 6.8+ (SPDX 2.3 and, from 6.11, CycloneDX). The Qt Online Installer puts them in `<INSTALL_DIR>/<version>/<platform>/sbom/` as per-module files (`qtbase-*.spdx`, `qtpdf-*.spdx`, `qtsvg-*.spdx`, `qtimageformats-*.spdx`, and CycloneDX variants). They can also be generated from Qt sources with `./configure -sbom`. See https://doc.qt.io/qt-6/sbom.html.
- PySide6 wheels do not include these SBOMs. Obtain them for the exact Qt version in the wheels (PE metadata and provenance show Qt 6.12.0; PySide6_Pdf package 6.12.0.140). If an installer SBOM for 6.12.0 is not readily available, use the official Qt 6.12.0 source tags' `REUSE.toml`/`LICENSES/` files and the attribution pages linked from https://doc.qt.io/qt-6/licenses-used-in-qt.html. Record the exact source URL/tag and SHA-256 for every file used. Do not silently use 6.12.1 documentation as if it were 6.12.0.
- Use the SBOM relationships to map each shipped Qt binary/plugin to the third-party components it contains. Example components documented for Qt 6.12 (verify against the exact SBOM): Qt PDF — PDFium snapshot and its bundled components (Abseil, AGG, FreeType, lcms, Chromium code, fast_float, ICU, libjpeg-turbo, libpng, zlib); Qt GUI/Widgets — libjpeg-turbo 3.2.1, libpng 1.6.59, FreeType components, DejaVu Fonts 2.37, pixman, and others listed by Qt; Qt Image Formats — libtiff 4.7.2, libwebp 1.6.0; Qt Network — libpsl (BSD-3-Clause) and Public Suffix List (MPL-2.0); `opengl32sw.dll` — Mesa llvmpipe (MIT and Boost Software License 1.0).

**Step 3 — Assemble license texts and copyright notices (Day 3-5):**

- Create a mapping table: shipped Qt file -> third-party component -> version -> license expression -> copyright text -> license text file. Save it as the index file in the notice folder (for example `ThirdPartyLicenses/Qt/third-party/README.md`).
- Collect full license texts (deduplicate common texts such as MIT, BSD-3-Clause, Apache-2.0, FTL, IJG, Zlib, libpng, BSL-1.0, MPL-2.0) and keep per-component copyright lines from the SBOM (`PackageCopyrightText`) or Qt attribution pages.
- For MPL-2.0 (Public Suffix List data in QtNetwork): include the full MPL-2.0 text, the PSL/libpsl copyright notice, and a clear statement on how to obtain the source of those MPL-covered files (for example the Qt source tag or a URV-hosted copy/offer). Ask counsel to confirm the wording (D-4).
- Do not reuse the pypdfium2 license set as the Qt notice set. It covers a different PDFium build and lacks the other Qt components (MPL-2.0, FTL, libpng, libtiff, libwebp, DejaVu, BSL-1.0, etc.).

**Step 4 — Add materials to the repository and packaging checks (Day 5):**

- Add files under `ThirdPartyLicenses/Qt/third-party/` (index plus license/copyright files; keep the existing `ThirdPartyLicenses/Qt/` GNU and commercial-reference files in place).
- Update `ThirdPartyLicenses/README.txt` item 2: replace "full third-party/plugin notices unresolved" with the assembled notice location and remaining legal items.
- Add representative paths to `REQUIRED_THIRD_PARTY_LICENSES` in `packaging/build_release.py` (for example the Qt third-party index, MPL-2.0 text, PDFium/FreeType notice) so `static_checks.py` and `test_release_build.py` enforce them. The existing `urv.spec` scan will bundle the new files automatically.
- Note: `opengl32sw.dll` is collected by PyInstaller as a Qt GUI fallback; confirm its presence and Mesa/LLVM notices in Phase 3.

**Acceptance criteria:**

- Every Qt file in the actual built bundle maps to third-party component entries, or is documented as Qt-only code covered by the LGPLv3/GPL texts.
- Every mapped component has the required license text and copyright notice in `ThirdPartyLicenses/Qt/third-party/`.
- MPL-2.0 text and PSL/libpsl source statement are present.
- `urv.spec`, `build_release.py` required lists, `static_checks.py`, and `test_release_build.py` pass and check representative Qt notice paths.
- `ThirdPartyLicenses/README.txt` no longer lists Qt third-party notices as missing (legal items remain listed separately).

**Effort:** 1.5 to 2 days (one-time per Qt version).

---

### E.3 F-03 — mtdxpdf native third-party notices

**Owner:** Developer/compliance editor. **Support:** mtdxpdf fork maintainer (github.com/mtt-mtt/dxpdf-mt; PyPI MtRick) for Skia confirmation. Upstream nerdy.pro authored dxpdf, not mtdxpdf (replied 2026-12-29).

**Step 1 — Preserve SBOM provenance (Day 1):**

- Copy `.venv/Lib/site-packages/mtdxpdf-0.4.0.dist-info/sboms/dxpdf.cyclonedx.json` (SHA-256 recorded) to `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`.
- Record source (installed locked wheel `mtdxpdf==0.4.0`, SBOM timestamp 2026-08-20, CycloneDX 1.5, 130 components) in the mtdxpdf notice index.

**Step 2 — Build the component and license register (Day 2-3):**

- Parse the SBOM into a table: component name, version, license expression, chosen license option. Current summary: 89 `MIT OR Apache-2.0`, 12 `MIT`, 7 `Apache-2.0 OR MIT`, 4 `Unlicense OR MIT`, 3 `BSD-3-Clause`, 3 `Zlib OR Apache-2.0 OR MIT`, 2 `Apache-2.0`, and single entries for `0BSD OR MIT OR Apache-2.0`, `BSD-3-Clause OR MIT`, `BSD-3-Clause AND MIT`, `Zlib`, `ISC`, `MIT OR Zlib OR Apache-2.0`, `Apache-2.0 WITH LLVM-exception`, `MIT OR Apache-2.0 OR Zlib`, and `(MIT OR Apache-2.0) AND Unicode-3.0`. Choose one option per dual-licensed component (state the rule, for example prefer MIT, then Apache-2.0) and record it.
- For each component, collect the full license text and the copyright/author line for the exact version. The SBOM lists versions and repository links but not full texts. Extract `LICENSE*` files and author/copyright lines from the crates.io `.crate` archives (or a cargo vendor tree) for the exact SBOM versions; deduplicate identical license texts, but keep each component's copyright line in the index.

**Step 3 — Resolve the Skia C++ content (Day 2-4):**

- The SBOM lists `skia-safe` 0.93.1, `skia-bindings` 0.93.1, and `skia-svg-macros` 0.1.0 as MIT, but `skia-bindings` compiles Google's Skia C++ library (BSD-3-Clause) plus Skia's own third-party code. The SBOM does not itemize the Skia C++ contents.
- Determine the Skia revision used by `skia-bindings` 0.93.1 (from the crate source/build scripts or `https://github.com/rust-skia/rust-skia`) and the build features (for example text layout/HarfBuzz, image codecs). Obtain the Skia `LICENSE` and relevant third-party notices for that revision. Send a request to the mtdxpdf fork maintainer (`https://github.com/mtt-mtt/dxpdf-mt`, PyPI user `MtRick`) for the Skia build flags and third-party attribution; upstream nerdy.pro replied on 2026-12-29 that mtdxpdf is a fork of their dxpdf, not their package. Treat the reply as supporting evidence, not a substitute for shipping the required notices.
- Record the confirmation result or the remaining uncertainty in the notice index. If Skia's third-party contents cannot be established, escalate the decision in E.3 contingency.

**Step 4 — Assemble and wire in notices (Day 4-5):**

- Add `ThirdPartyLicenses/mtdxpdf/third-party/` (index plus license/copyright files) and keep the MIT `LICENSE`, `fonts/README.md`, and SBOM copy. Update `ThirdPartyLicenses/README.txt` item 12.
- Add representative mtdxpdf notice paths to `packaging/build_release.py` `REQUIRED_THIRD_PARTY_LICENSES` so checks enforce them.

**Contingency decision point (end of Day 4):** If Skia/Rust notices cannot be assembled or the fork maintainer does not confirm Skia content, remove mtdxpdf from the Windows bundle and use the existing DOCX text-preview fallback. That requires removing `dxpdf`/`docx_renderer` requirements from `urv.spec` hiddenimports and `packaging/build_release.py` required modules/resources, and updating tests/docs. Functional impact: no DOCX-to-PDF rendering in URV. Do not choose this unless the notice route is truly blocked.

**Acceptance criteria:**

- All 130 SBOM components are mapped to a chosen license and have a copyright notice and license text in the notice folder.
- Skia's BSD-3-Clause license and applicable third-party notices are included, with the Skia revision recorded.
- SBOM copy is in the repository; `ThirdPartyLicenses/README.txt` item 12 is updated.
- Verifier/tests require representative mtdxpdf notice files.

**Effort:** 1.5 to 2 days, plus supplier response time.

---

### E.4 F-04 — cryptography native dependency notices

**Owner:** Developer/compliance editor.

**Step 1 — Preserve SBOM provenance (Day 1):**

- Copy `.venv/Lib/site-packages/cryptography-51.0.1.dist-info/sboms/sbom.json` and `cryptography-rust.cyclonedx.json` to `ThirdPartyLicenses/cryptography/sboms/` with SHA-256 and source note (cryptography 51.0.1, OpenSSL 4.1.1 static, 40 Rust crates).

**Step 2 — Build the component and license register (Day 2-3):**

- Record OpenSSL 4.1.1: Apache-2.0, static build (`no-shared`, win64; flags in `sbom.json`), source archive URL and SHA-256 from the SBOM. Record that this is a separate copy from the OpenSSL 3.5.9 DLLs in CPython. Include the Apache-2.0 text (already present as `cryptography/LICENSE.APACHE` and `ThirdPartyLicenses/OpenSSL/LICENSE.txt`) and check the OpenSSL 4.1.1 source archive for any NOTICE file; record the result.
- Register the 40 Rust crates from the CycloneDX SBOM with chosen license option. Specifically record `self_cell` 1.3.0 (`Apache-2.0 OR GPL-2.0-only`) and choose/documents Apache-2.0. Note the Unicode-3.0 and LLVM-exception components.
- Collect full license texts and copyright lines for the exact crate versions using the same extraction method as E.3 (crates.io archives or cargo vendor tree). Deduplicate common license texts; keep per-component copyright lines in the index.

**Step 3 — Assemble and wire in notices (Day 3-4):**

- Add `ThirdPartyLicenses/cryptography/third-party/` (index plus license/copyright files) and the SBOM copies. Update `ThirdPartyLicenses/README.txt` item 5 and the OpenSSL item (F-09) to distinguish the 3.5.9 and 4.1.1 copies.
- Add representative paths to `packaging/build_release.py` required license list and update tests/static checks as needed.

**Acceptance criteria:**

- OpenSSL 4.1.1 and all 40 crates are mapped to chosen licenses with license texts and copyright notices in the notice folder.
- `self_cell` Apache-2.0 choice is documented; no GPL option is relied on.
- OpenSSL 4.1.1 provenance and NOTICE check are recorded; SBOMs are copied.
- Verifier/tests require representative cryptography notice files; README updated.

**Effort:** 1 to 1.5 days.

---

### E.5 F-05 — Microsoft Visual C++ runtime documentation

**Owner:** Developer (evidence); owner/counsel (entitlement review D-5).

**Step 1 — Inventory runtime DLLs in the inputs and built artifact (Day 1, then repeat at build):**

- Inventory all `msvcp*.dll`, `vcruntime*.dll`, `concrt*.dll`, `vcamp*.dll`, `vccorlib*.dll`, and `vcomp*.dll` from PythonCore, PySide6, and shiboken6 with FileVersion, SHA-256, and Authenticode status. Already observed in `dev/.venv` (to be confirmed in the built exe): PySide6 and shiboken6 contain `concrt140`, `msvcp140`, `msvcp140_1`, `msvcp140_2`, `msvcp140_codecvt_ids`, `vccorlib140`, `vcruntime140`, `vcruntime140_1` at 14.44.35211.0, and `vcamp140`, `vcomp140` at 14.24.28127.4; earlier provenance records PythonCore `VCRUNTIME140`/`VCRUNTIME140_1` at 14.51.36247.0. The exact set bundled by PyInstaller depends on binary analysis and must be read from the built artifact.

**Step 2 — Verify against Microsoft terms (Day 1-2):**

- Review Microsoft's current "Redistribute Visual C++ files" page (https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) and the Visual Studio 2022 Microsoft Software License Terms/REDIST list (https://visualstudio.microsoft.com/license-terms/). Key facts to record: redistribution of the redistributable package, merge modules, and individual binaries is limited to licensed Visual Studio users and subject to Microsoft license terms; app-local deployment of the DLLs is allowed; Microsoft recommends the redistributable package for servicing.
- Confirm each DLL file in the built artifact appears on the applicable REDIST/distributable list, or document if it is not needed/not permitted. Record the build-toolchain source of each copy (official PythonCore installer, PySide6/shiboken6 wheels built with MSVC) and the review date/reviewer.
- Decide whether Microsoft's terms require any notice in the release package. Write `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md` with the DLL table, versions, hashes, license terms links, review conclusion, and any notice text if required. Fix `ThirdPartyLicenses/README.txt` item 16 and the conflicting `_Tracker.xlsx` row.

**Step 3 — Keep alignment with build (Day build):** After the isolated build, replace the "input" table with the exact DLL set/versions inside `URV.exe` extraction output, re-verify the REDIST list, and update the note if anything changed.

**Acceptance criteria:**

- `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md` exists, lists exact artifact DLL names/versions/hashes, records the Microsoft terms basis, and states whether any notice is required.
- README item 16 and tracker agree with the note.
- Owner/counsel sign-off recorded for D-5.

**Effort:** 0.5 to 1 day plus build-time confirmation.

---

### E.6 F-06 — Recipient-facing notice package and release assembly

**Owner:** Developer. **Approval:** owner for UI text changes.

**Step 1 — Fix the release layout (Day 1):** Use the structure already recommended in `docs/RELEASE_BUILD.md`:

```text
URV-<approved-version>-win-x64/
    URV.exe                         signed and timestamped
    README.txt                      install/support, known limitations, licence pointer
    THIRD-PARTY-NOTICES/            all recipient license/notice materials + index
    release-manifest/
        bundled-resources.json
        components.json
        URV.exe.sha256              recomputed after signing
        signature-status.txt        regenerated after signing
```

**Step 2 — Implement notice assembly (Day 2-3, after approval):**

- Add a small release-assembly step (extend `packaging/build_release.py` or add a helper script) that copies the full recipient `ThirdPartyLicenses/` content (excluding `_Tracker.xlsx`, `.gitkeep`, dot-files) to `THIRD-PARTY-NOTICES/` in the release folder, adds the new Qt, mtdxpdf, cryptography, and Microsoft materials from E.2 to E.5, writes a top-level index (for example `THIRD-PARTY-NOTICES/README.txt`) explaining that copies are also embedded in `URV.exe`, and writes a release `README.txt`.
- Keep the existing embedded copy inside `URV.exe` (from `urv.spec` / `licenses/` and `ThirdPartyLicenses/`) for completeness, but do not rely on it as the only copy.
- Run assembly after signing so the manifest hash matches the final `URV.exe`. Do not place internal files or build intermediates in the release folder.
- Add/extend tests in `test_release_build.py` (using temporary fixtures) that verify: the release notice folder contains all required files; missing required notice files fail the check; `_Tracker.xlsx`/`.gitkeep` are excluded; the release layout matches `docs/RELEASE_BUILD.md`. Update `docs/RELEASE_BUILD.md` to describe the implemented step.

**Step 3 — Update UI pointer text (Day 3, after approval):**

- Change the About dialog text ("Third-party software notices available in the release package.") and Help > Third-Party Software dialog text so they point to `THIRD-PARTY-NOTICES/README.txt` beside the executable. Keep the component list accurate; add the LGPLv3 statement/licence reference from F-01/A-2 when that wording is approved.
- Update the expected dialog strings in `test_document_viewer_dock.py` and run the focused test.

**Acceptance criteria:**

- A test release folder produced by the assembly step contains signed `URV.exe`, `README.txt`, `THIRD-PARTY-NOTICES/` (with all required license/notice files and index), and `release-manifest/` with the post-signing hash.
- Automated checks fail if any required notice file is missing or an internal file appears in the release folder.
- Embedded `URV.exe` license file list matches the release notice list.
- About/Help dialogs point to the included notices and match actual files; focused tests pass.
- `docs/RELEASE_BUILD.md` describes the implemented layout and steps.

**Effort:** 1 to 2 days.

---

### E.7 Consolidated deliverables map (planned; not yet implemented)

| Finding(s) | Files to add/update | What goes there |
| --- | --- | --- |
| F-07 | `docs/DECISIONS.md`, `README.md`, optional root `LICENSE`, `ThirdPartyLicenses/_Tracker.xlsx` | Model/license/Qt-route decision; README licence section; license text if open source; consistent internal status |
| F-02 | `ThirdPartyLicenses/Qt/third-party/**`, `ThirdPartyLicenses/README.txt`, `packaging/build_release.py`, `test_release_build.py` | Qt 6.12.0 third-party index, license texts, copyright notices, MPL-2.0/PSL source statement, Qt SBOM/provenance; required notice paths |
| F-03 | `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`, `ThirdPartyLicenses/mtdxpdf/third-party/**`, `ThirdPartyLicenses/README.txt`, `packaging/build_release.py`, `test_release_build.py` | mtdxpdf SBOM copy, 130-component register, license texts/copyrights, Skia notices, chosen options; required notice paths |
| F-04 | `ThirdPartyLicenses/cryptography/sboms/{sbom.json,cryptography-rust.cyclonedx.json}`, `ThirdPartyLicenses/cryptography/third-party/**`, `ThirdPartyLicenses/README.txt`, `packaging/build_release.py`, `test_release_build.py` | cryptography SBOM copies, OpenSSL 4.1.1 provenance/NOTICE check, 40-crate register and notices, `self_cell` choice; required notice paths |
| F-05 | `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`, `ThirdPartyLicenses/README.txt`, `ThirdPartyLicenses/_Tracker.xlsx` | Exact DLL inventory, versions, hashes, Microsoft terms basis, review conclusion; consistent README/tracker |
| F-06 | `packaging/build_release.py` (or new assembly helper), `test_release_build.py`, `static_checks.py`, `docs/RELEASE_BUILD.md`, `desktop_app.py`, `test_document_viewer_dock.py`, release `README.txt` | Release folder assembly and checks, notice index, docs, dialog text |
| Cross-cutting | `docs/LICENSE_REMEDIATION_PLAN.md` status notes, `THIRD_PARTY_LICENSE_AUDIT.md` / gaps status updates after completion | Record evidence and close findings only when verified |

---

### E.8 Roles, milestones, and schedule

| Role | Responsibility | Effort |
| --- | --- | --- |
| Product owner | Decide F-07 model/license/Qt route; approve dialog/README wording; approve release | 0.5 day + review |
| Developer/compliance editor | F-02, F-03, F-04, F-05 evidence, F-06 assembly, verifier/tests, README/docs corrections (F-11) | 6 to 9 days |
| Counsel | D-1/D-2 Qt LGPL route and notice wording, D-4 MPL-2.0 statement, D-5 Microsoft runtime, D-6 mtdxpdf/Skia | Asynchronous review |
| mtdxpdf fork maintainer (github.com/mtt-mtt/dxpdf-mt; PyPI MtRick; upstream dxpdf by nerdy.pro) | Optional confirmation of Skia build flags/third-party attribution for mtdxpdf 0.4.0 | Upstream nerdy.pro replied 2026-12-29 that mtdxpdf is a fork, not theirs; fork request not yet sent; response time unknown |

**Milestones:**

- **M0 (Day 1):** F-07 decision recorded; mtdxpdf fork-maintainer request sent; expected bundle list frozen; SBOM copies made (mtdxpdf, cryptography).
- **M1 (Day 5):** F-02, F-03, F-04 notice folders and indexes ready; F-05 input DLL table and terms note drafted; README items updated.
- **M2 (Day 7):** F-06 release assembly + verifier/tests + docs/dialog updates ready; focused tests pass.
- **M3 (after build authorization):** Isolated build; artifact inspection; F-05 exact DLL table; notice list matched to actual exe; packaged smoke test passes.
- **M4:** Counsel/owner sign-off on D items; F-02 to F-07 closed with evidence; F-01 Qt compliance package completed separately; release gate decision.

---

### E.9 Acceptance checklist (definition of done for F-02 to F-07)

- [ ] **F-07:** Model, URV license, and Qt route recorded in `docs/DECISIONS.md`; README updated; root `LICENSE` added if open source; tracker consistent.
- [ ] **F-02:** Qt 6.12.0 third-party SBOM/attribution mapped to shipped Qt files; all required license texts and copyright notices included; MPL-2.0 text and PSL source statement included; README and verifier updated.
- [ ] **F-03:** mtdxpdf SBOM copied; all 130 components mapped to chosen licenses with notices; Skia license/attribution included and revision recorded; README and verifier updated (or documented contingency decision to remove mtdxpdf).
- [ ] **F-04:** cryptography SBOMs copied; OpenSSL 4.1.1 and 40 crates mapped with notices; `self_cell` Apache-2.0 choice recorded; OpenSSL provenance/NOTICE check recorded; README and verifier updated.
- [ ] **F-05:** Microsoft runtime DLL table (exact built artifact versions/hashes) and Microsoft terms review recorded; notice requirement decided; README/tracker corrected.
- [ ] **F-06:** Release folder contains `THIRD-PARTY-NOTICES/` with index and all required files, release `README.txt`, and manifest; assembly/check step exists; tests fail on missing notices; dialogs point to included notices; `docs/RELEASE_BUILD.md` updated.
- [ ] **Cross-cutting:** `static_checks.py` and focused release tests pass; isolated build + artifact inspection complete; no PyMuPDF/ReadStat/QML/Quick/WebEngine/VirtualKeyboard payload; no functional library replacement performed; remaining legal items (D-1 to D-9) dispositioned before public release.

---

### E.10 Risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Qt 6.12.0 SBOM not readily available or docs show 6.12.1 | Notices may not match the exact shipped Qt version | Prefer exact 6.12.0 SBOM/source tag data or generate SBOM from Qt 6.12.0 sources; if using docs pages, diff versions and record the limitation; ask Qt if needed |
| Qt SBOM/attribution files are large and repetitive | High manual effort, missing components | Parse the SBOM with a small script; deduplicate license texts; keep a per-component index; verify against the actual built Qt file list |
| mtdxpdf SBOM lacks copyright texts and Skia C++ details | Notices incomplete | Extract crate license files from crates.io/vendor tree; inspect `skia-bindings` source for the Skia revision; request fork-maintainer confirmation; use the mtdxpdf removal contingency only if blocked |
| Notice volume makes files hard to maintain | Drift on future updates | Store full texts once (for example `licenses/common/` or per-component folders) with a mapping index; automate checks in `static_checks.py`/`test_release_build.py`; record per-Qt/per-dependency update steps in `docs/RELEASE_BUILD.md` |
| Legal uncertainty about LGPLv3/MPL-2.0 wording | Release delay or rework | Separate F-01 legal track; draft fact-based notices; get counsel review early (D-1, D-4) |
| Built artifact differs from expected file list | Notices missing or extra | Perform F-06/verifier validation after the isolated build; match notices to actual archive contents |
| Microsoft DLL set changes with PyInstaller analysis | Wrong entitlement assumptions | Re-inventory from the built artifact; keep the review tied to exact versions/hashes |
| One-file exe hides notices | Recipients cannot access notices | Release-level `THIRD-PARTY-NOTICES/` folder and dialog pointer (F-06) |

---

### E.11 Explicit non-actions for this plan

- Do not replace Qt, mtdxpdf, cryptography, or other functional libraries; no license defect requires replacement.
- Do not ship an SBOM in place of required license texts and copyright notices.
- Do not rely only on Qt's upstream source link as a written source offer (F-01).
- Do not reuse the pypdfium2 license set as the Qt third-party notice set.
- Do not treat `LicenseRef-Qt-Commercial.txt` as evidence of a commercial license.
- Do not strip required Qt plugins/DLLs to reduce notice work without packaged testing.
- Do not include `_Tracker.xlsx`, `.gitkeep`, tests, or build intermediates in the release notice package.
- Do not declare compliance from an automated scan; close findings only against the acceptance checklist and built artifact evidence.

---

## Verification checklist for the release gate

Use this after implementing approved actions and before any public distribution:

- [ ] Distribution model and URV license decided and documented; no contradictory README/tracker text.
- [ ] Qt route resolved: open-source source publication, or LGPLv3 compliance package (notices, LGPLv3+GPLv3 texts, copyright notice, source or written offer under URV control, relinking/replacement mechanism tested), or documented commercial Qt license.
- [ ] Qt third-party notices/license texts included (PDFium snapshot, FreeType, ICU, libjpeg-turbo, libpng, zlib, libtiff, libwebp, Abseil, AGG, Chromium, lcms, fast_float, DejaVu, libpsl, PSL MPL-2.0, Mesa llvmpipe, and any other shipped components).
- [ ] mtdxpdf SBOM reviewed; Skia and Rust crate notices/texts included; selected license option documented.
- [ ] cryptography SBOM reviewed; OpenSSL 4.1.1 and Rust crate notices/texts included; chosen option documented.
- [ ] Microsoft VC++ runtime terms/entitlement verified and documented; notice included if required.
- [ ] OpenSSL 3.5.9 and CPython incorporated library provenance/notices verified for the built artifact.
- [ ] pypdfium2 attribution fixed; `logo.png` provenance confirmed or file excluded.
- [ ] Release output includes `THIRD-PARTY-NOTICES/` (or combined notice file) beside `URV.exe` with README; About/Help text matches.
- [ ] Isolated locked build completed; `URV.exe` inspected: version metadata, signature/hash, PE subsystem/icon, required modules/resources/license files present; no PyMuPDF/MuPDF, ReadStat, QML/Quick/WebEngine/VirtualKeyboard, tests, or dev tools; native hashes/versions checked.
- [ ] `static_checks.py` passes; focused release tests pass; source-side spec selection includes all new notice files; packaged `--release-smoke` passes on a clean machine.
- [ ] Legal-review items D-1 to D-9 dispositioned or explicitly accepted by the decision-maker.

---

### E.12 Implementation status update — 2026-12-28

This update records the authorized source-side implementation pass for F-02 to F-06. Not done: F-07 (owner decision), F-01 (Qt LGPLv3 compliance package), and built-artifact inspection (F-08). No dependency or lock file changed, `urv.spec` was not changed, no application functionality was changed, URV's licensing model was not changed, and no commit or push was made. No `URV.exe` or release archive exists in the workspace; every artifact-level check below is still outstanding.

**Final status table**

| Finding | Final status | Basis |
| --- | --- | --- |
| F-02 | PARTIALLY RESOLVED | 55 Qt third-party attribution files, MPL-2.0 and LGPLv3 statements, and notice index assembled; Qt PDF and opengl32sw/Mesa/LLVM pages remain on 6.12.1-labeled online documentation; built Qt file matching and legal review open |
| F-03 | PARTIALLY RESOLVED | mtdxpdf SBOM preserved; all 130 declared Rust components mapped to license texts and copyright/author records; Skia license and 9 third-party notices included; fork-maintainer confirmation and artifact check open |
| F-04 | PARTIALLY RESOLVED | cryptography SBOMs preserved; OpenSSL 4.1.1 license and NOTICE check recorded; all 40 Rust components mapped; `self_cell` Apache-2.0 choice recorded; artifact check and legal review open |
| F-05 | PARTIALLY RESOLVED | 22 expected runtime DLLs inventoried with versions, hashes, and signers; Microsoft redistribution terms reviewed in `MSVC-RUNTIME.md`; licensed Visual Studio entitlement, Qt-signed copy review, and built-artifact DLL set open |
| F-06 | PARTIALLY RESOLVED | `packaging/notice_package.py` assembles and verifies `THIRD-PARTY-NOTICES/` (README.md, THIRD-PARTY-LICENSES.md, licenses/, manifest.json) and is called by `build_release.build()`; 255 components and 321 files verify source-side; no real executable build has run the assembly |

#### F-02 — Qt third-party licensing

- **Original issue:** Qt 6.12.0 third-party copyright notices, license texts, and MPL-2.0/PSL source statement were missing from recipient materials; the PySide6 wheels contain only `LicenseRef-Qt-Commercial.txt` and no SBOM.
- **Corrective action taken:** Built a Qt third-party catalogue scoped to the shipped Windows modules: Qt Core, GUI, Network, Image Formats, Qt PDF, and the `opengl32sw.dll` fallback. Qt Core/GUI/Network/Image Formats entries were generated from the exact Qt 6.12.0 source tags (`qt/qtbase@v6.12.0`, `qt/qtimageformats@v6.12.0`): each `qt_attribution.json`, its copyright/usage metadata, and the named license files. Qt PDF, Mesa llvmpipe, and LLVM entries use the Qt 6.12 online attribution pages (site label 6.12.1) because the wheels contain no SBOM and the public qtwebengine mirror has no `v6.12.0` tag. The Qt PDF libpng page returned HTTP 404, so the qtbase v6.12.0 libpng notice is included with a substitute note. Six non-Windows components were excluded with reasons (android-native-style, forkfd, android-gradle-wrapper, dejayvu, xcb-xinput, qeventdispatcher_cf). Separate MPL-2.0 source statement, LGPL obligations list, expected bundle inventory, and `components.json` were written. No Qt component versions were inferred from the 6.12.1 docs when 6.12.0 tag data existed (for example libpng 1.6.58, libjpeg-turbo 3.2.0, FreeType 2.14.3, HarfBuzz 14.5.0, PCRE2 10.48, zlib 1.3.2, TinyCBOR 7.0, MD4C 0.5.3).
- **Files created or modified:** Created `ThirdPartyLicenses/Qt/third-party/{README.md,components.json,MPL-2.0-SOURCE-STATEMENT.md,LGPL-OBLIGATIONS.md,SHIPPED-INVENTORY.md}` and `attribution/*.txt` (55 files). Modified `ThirdPartyLicenses/README.txt` (item 2), `packaging/build_release.py` (representative required paths), `packaging/notice_package.py` (manifest/index), `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** 44 exact-tag entries plus 9 Qt PDF entries and 2 additional (`llvmpipe`, `LLVM`) entries; `components.json` records module, version, declared license, raw tag/revision sources, and SHA-256 for each attribution file. Exact Qt tag data was verified to differ from the current 6.12.1 online list, confirming the need for tag data. Qt PDF modules listed: PDFium, Chromium, ICU, FreeType, libjpeg-turbo, libpng, zlib, Abseil, fast_float. Qt Svg, Qt Widgets, and Qt PDF Widgets have no third-party entries in the official 6.12 list. PySide6 wheel `licenses/` contains only the 470-byte `LicenseRef-Qt-Commercial.txt`; no SBOM files are present.
- **Tests performed:** `static_checks.py` passes (54 required third-party materials present and required); `test_third_party_license_materials_are_present_and_selected`, `test_spec_with_installed_distributions_selects_all_required_resources`, `test_spec_collects_required_locked_license_files`, and the notice-package tests pass; no compiled Qt artifact exists to inspect.
- **Remaining obligations:** Obtain the exact Qt 6.12.0 SBOM for Qt PDF and `opengl32sw.dll` from a Qt Online Installer 6.12.0 kit or a configured Qt build and resolve the Qt PDF/opengl32sw version caveat and the Qt PDF libpng substitution. Match the actual built Qt binary/plugin list from `bundled-resources.json` to the notices (F-08). LGPLv3 compliance obligations remain under F-01 (see `LGPL-OBLIGATIONS.md`); the licensing-model/Qt route decision remains F-07; counsel review of the MPL-2.0 source statement remains D-4.
- **Final status:** PARTIALLY RESOLVED.

#### F-03 — mtdxpdf native third-party notices

- **Original issue:** mtdxpdf 0.4.0 `dxpdf/_native.pyd` contains Skia and about 130 Rust crates; the wheel SBOM was not preserved in the repository, and Rust/Skia notices and license texts were missing.
- **Corrective action taken:** Preserved the installed wheel SBOM as `mtdxpdf/sboms/dxpdf.cyclonedx.json` (SHA-256 `8cba424927a72ca8120804be428ad5f0d405d7f27824206dade5adacd2850e7b`). Parsed all 130 declared components and copied license texts for each exact SBOM version from the published crate archives through the docs.rs source viewer (the crates.io download host did not resolve in this environment). Where a crate archive omitted a license file, a project repository text was used and recorded (alloc-stdlib, defmt-parser, fontcull, fontcull-klippa, skia-bindings, skia-safe, skia-svg-macros). License selection follows a documented rule (OR: prefer MIT, then Apache-2.0, BSD-3-Clause, BSD-2-Clause, ISC, Zlib, Unlicense, 0BSD, BSL-1.0, Unicode-3.0, then other; AND: include every part). `brotli-decompressor` 4.0.3 declares `BSD-3-Clause OR MIT` but its archive contains only BSD-3-Clause text; BSD-3-Clause was selected with a recorded note. The SBOM is a target-all/build-dependency superset; all 130 components are documented conservatively. For Skia C++, recorded that `skia-bindings` 0.93.1 metadata names `m145-0.92.0` (rust-skia commit `319323662b1685a112f5459850463271d984b156`, Skia branch m145); mtdxpdf 0.4.0 source enables `skia-safe` features `embed-freetype`, `textlayout`, and `svg`, plus `gl` on Windows (plus defaults `binary-cache`, `embed-icudtl`, `pdf`); rust-skia's `config.rs` sets expat, ICU/HarfBuzz, SVG, bundled FreeType, libjpeg-turbo, libpng, zlib, and Wuffs, with Ganesh/native GL on Windows (no webp, Vulkan, Metal, D3D, or ANGLE); `_native.pyd` strings corroborate these libraries. Included Skia BSD-3 license and license texts for FreeType, HarfBuzz, ICU, Expat, libjpeg-turbo, libpng, zlib, and Wuffs, fetched at the revisions pinned in Skia's DEPS file where retrievable.
- **Files created or modified:** Created `ThirdPartyLicenses/mtdxpdf/sboms/dxpdf.cyclonedx.json`, `ThirdPartyLicenses/mtdxpdf/third-party/{README.md,components.json}`, `licenses/<name>-<version>/` for 130 components (132 license files), `skia/NOTICE.md`, `skia/LICENSE.txt`, and `skia/licenses/*` (9 files). Modified `ThirdPartyLicenses/README.txt` (item 12), `packaging/build_release.py`, `packaging/notice_package.py`, `docs/RELEASE_BUILD.md`, and `ThirdPartyLicenses/_Tracker.xlsx` (mtdxpdf row and a new cryptography row).
- **Supporting evidence:** SBOM is CycloneDX 1.5 with 130 components (SBOM timestamp 2026-08-20). Selected licenses: 119 MIT, 4 BSD-3-Clause, 2 Apache-2.0, 1 BSD-3-Clause AND MIT, 1 Zlib, 1 ISC, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0. `components.json` records declared expression, selected license, authors/copyright lines, license file paths, source URLs, and notes. `skia/NOTICE.md` records the `_native.pyd` SHA-256, revision evidence, included component list, limitations, and missing supplier information. Provenance check: PyPI owner MtRick and source github.com/mtt-mtt/dxpdf-mt at commit 68fef23c0f564418c67805281ede7d3189f39bb4 (sdist SHA-256 961878866e6c1b905d896903200b77fb1c5fee25e749f925768949ca9f496068) identify mtdxpdf as a fork of nerdy.pro's dxpdf; the source declares skia-safe features embed-freetype, textlayout, svg, plus gl on Windows (defaults binary-cache, embed-icudtl, pdf). The project owner sent an inquiry to nerdy.pro on 2026-12-29; nerdy.pro replied that mtdxpdf is not theirs and looks like a fork of dxpdf. The fork maintainer is the correct contact; no request has been sent to the fork maintainer yet.
- **Tests performed:** Notice package assembly/verification includes 130 mtdxpdf Rust components and 9 Skia components with existing non-empty notice files; static checks and release unit tests pass; no built artifact exists to inspect.
- **Remaining obligations:** Fork-maintainer confirmation (github.com/mtt-mtt/dxpdf-mt; PyPI MtRick) of the exact Skia revision/build flags/prebuilt binary composition and any additional Skia third-party code (missing information: whether the Windows wheel used a prebuilt Skia archive or local build, exact Skia build configuration, complete linked component list, and any build log/notice file; reason: Skia BSD-3 and third-party notices depend on the actual linked components; alternative source: rust-skia metadata and DEPS identified the revision and the public sdist identifies the feature flags, so the included notice set is based on that evidence, but exact linked contents remain unverified). Upstream nerdy.pro replied on 2026-12-29 that mtdxpdf is a fork of dxpdf, not theirs; the fork maintainer has not yet been contacted. Verify the linked Rust crate subset and Skia contents against the built executable (F-08). Legal review remains. mtdxpdf was not removed and DOCX/PDF functionality was not changed.
- **Final status:** PARTIALLY RESOLVED.

#### F-04 — cryptography native dependency notices

- **Original issue:** cryptography 51.0.1 `_rust.pyd` statically links OpenSSL 4.1.1 and 40 Rust crates; wheel SBOMs were not collected, native license/notice texts were missing, and OpenSSL provenance/NOTICE status was unrecorded.
- **Corrective action taken:** Copied both wheel SBOMs to `cryptography/sboms/` (`sbom.json`, `cryptography-rust.cyclonedx.json`). Recorded OpenSSL 4.1.1 source URL, source archive SHA-256, build flags, and OS/arch from `sbom.json`; fetched and included `openssl/LICENSE.txt` from the `openssl-4.1.1` tag; checked for a `NOTICE` file (HTTP 404, none present) and recorded the result. Mapped all 40 Rust components to selected license texts and author/copyright records using published crate archives via docs.rs; the seven `cryptography-*` 0.51.1 workspace crates are not separately published on docs.rs, so they use the project's wheel `LICENSE.APACHE` with the SBOM author field as notice, recorded in `components.json`. Documented and applied the license selection rule. Recorded that `self_cell` 1.3.0 declares `Apache-2.0 OR GPL-2.0-only` and Apache-2.0 is selected; GPL-2.0-only text is not included or relied on. This OpenSSL copy is recorded separately from the OpenSSL 3.5.9 copy in CPython.
- **Files created or modified:** Created `ThirdPartyLicenses/cryptography/sboms/{sbom.json,cryptography-rust.cyclonedx.json}`, `ThirdPartyLicenses/cryptography/third-party/{README.md,components.json}`, `openssl/LICENSE.txt`, and `licenses/<name>-<version>/` for 40 components (41 license files). Modified `ThirdPartyLicenses/README.txt` (items 5 and 13), `packaging/build_release.py`, `packaging/notice_package.py`, `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** `sbom.json` (CycloneDX 1.5) lists OpenSSL 4.1.1 with source URL `https://github.com/openssl/openssl/releases/download/openssl-4.1.1/openssl-4.1.1.tar.gz`, source SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`, flags `no-zlib no-shared no-module no-comp no-apps no-docs no-sm2-precomp no-atexit`, windows/win64. `cryptography-rust.cyclonedx.json` SHA-256 `07209067e21905b499e4767ae9b5b4e8088dcca66839f41803a02fa5c6f8f079` lists 40 components. Selected licenses: 27 MIT, 9 Apache-2.0, 2 BSD-3-Clause, 1 Apache-2.0 WITH LLVM-exception, 1 MIT AND Unicode-3.0. OpenSSL `LICENSE.txt` is 10,175 bytes, SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a` (the same Apache-2.0 text as the 3.5.9 copy).
- **Tests performed:** Notice package assembly/verification includes 40 cryptography Rust components, OpenSSL license, and both SBOMs; static checks and release unit tests pass; no built artifact exists to inspect.
- **Remaining obligations:** Verify `_rust.pyd` and its native contents in the built executable (F-08). Legal review of notices and any crate/OpenSSL NOTICE obligations remains (D-7); no crate NOTICE files were systematically collected beyond the license/notice files named in crate archives. Cryptography functionality and dependencies were not changed.
- **Final status:** PARTIALLY RESOLVED.

#### F-05 — Microsoft Visual C++ runtime documentation

- **Original issue:** Microsoft VC++ runtime DLLs from PythonCore, PySide6, and shiboken6 lacked a local inventory, terms review, and entitlement record; the internal tracker said "Review Complete / No unresolved blocker identified" while the recipient README said unresolved.
- **Corrective action taken:** Inspected the installed locked packages and recorded all 20 runtime DLLs in PySide6 and shiboken6 (10 each) with file names, versions, Authenticode status, signer, and SHA-256. Added the two PythonCore DLLs (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` 14.51.36247.0) from the runtime provenance review. Reviewed the Microsoft Visual Studio 2022 distributable-code page and the C++ "Redistributing Visual C++ files" page. Recorded that files under `VC\redist` (except `debug_nonredist`) may be distributed unmodified with a program; that distribution of the runtime package, merge modules, and individual binaries is limited to licensed Visual Studio users and subject to Microsoft Software License Terms; and that app-local deployment is possible but central `vc_redist.x64.exe` is recommended for servicing. Documented that no `debug_nonredist` files are present; that 3 of 10 DLLs per wheel are Microsoft-signed and 7 are Qt-signed (valid Authenticode); that no local Visual Studio `VC\redist` folder or `redist.txt` was available for byte-for-byte comparison; that 14.44.35211.0 (wheels) and 14.51.36247.0 (PythonCore) differ; and that the reviewed pages do not state a copyright-attribution notice requirement. Updated the recipient README item 16 and the tracker row to match.
- **Files created or modified:** Created `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`. Modified `ThirdPartyLicenses/README.txt` (item 16 and unresolved list), `ThirdPartyLicenses/_Tracker.xlsx` (MS Runtime DLL row; also mtdxpdf/Qt/PyMuPDF rows and a cryptography row), `packaging/build_release.py`, `packaging/notice_package.py`, `docs/RELEASE_BUILD.md`.
- **Supporting evidence:** `MSVC-RUNTIME.md` contains 20 hashed wheel rows plus the 2 PythonCore rows, Microsoft URL citations and quoted terms, a requirement/comparison table, and open items. Wheel versions: 14.44.35211.0 except `vcamp140.dll` and `vcomp140.dll` at 14.24.28127.4 built by vcwrkspc. PythonCore copies: 14.51.36247.0 per `Code clean up files/URV-runtime-provenance.md`.
- **Tests performed:** Static checks and release tests confirm the file is present, required, and included in the notice package; no built executable exists to confirm the actual bundled DLL set.
- **Remaining obligations:** Owner confirmation that distribution is covered by a licensed Visual Studio user with redistribution rights (D-5); legal review of whether the Qt-signed runtime copies qualify as permitted unmodified redistributables (and comparison with official `vc_redist.x64.exe` payload or an installed Visual Studio `VC\redist` folder); built-artifact inventory of the actual bundled DLL set (F-08); decision on mixed runtime versions. Microsoft runtime DLLs were not removed or replaced.
- **Final status:** PARTIALLY RESOLVED.

#### F-06 — Recipient-facing notice package and release assembly

- **Original issue:** The build produced only `dist/URV.exe` and build metadata; license files were hidden inside the one-file executable, no `THIRD-PARTY-NOTICES/` folder or index was generated, and About/Help dialogs gave no concrete recipient location.
- **Corrective action taken:** Added the standard-library-only `packaging/notice_package.py` with `assemble_notice_package()` and `verify_notice_package()` plus a CLI (`--assemble`, `--verify`). Assembly is deterministic (no timestamps; sorted files/components) and produces `THIRD-PARTY-NOTICES/README.md`, `THIRD-PARTY-LICENSES.md`, `licenses/` (mirror of recipient-visible `ThirdPartyLicenses/`, excluding `_Tracker.xlsx`, `.gitkeep`, dotfiles, `~$` files), and `manifest.json` (schema `urv-third-party-notices/1`; 255 component records; every file's size and SHA-256; 13 runtime packages from `requirements-win.lock`; 8 runtime/infrastructure, 55 Qt, 130 mtdxpdf Rust, 9 Skia, 40 cryptography Rust records; exclusions; unresolved obligations F-01 to F-07; MPL-2.0 source-availability entry). Integrated assembly and verification into `packaging/build_release.py` `build()` next to `dist/URV.exe` (using build `components.json` for cross-check) and added `--verify-notice-package`. Extended `REQUIRED_THIRD_PARTY_LICENSES` with representative Qt, mtdxpdf, cryptography, and Microsoft notice paths. Updated About/Help dialogs and their test expectations minimally (pointer to `THIRD-PARTY-NOTICES\README.md` and `THIRD-PARTY-LICENSES.md`; added Microsoft Visual C++ Runtime to the component list). Updated `docs/RELEASE_BUILD.md` with the implemented layout and verification commands.
- **Files created or modified:** Created `packaging/notice_package.py`. Modified `packaging/build_release.py`, `desktop_app.py`, `test_document_viewer_dock.py`, `test_release_build.py` (four new tests), `static_checks.py` (allow the local build-only `notice_package` import), `docs/RELEASE_BUILD.md`, `ThirdPartyLicenses/README.txt`. Also updated `ThirdPartyLicenses/_Tracker.xlsx`.
- **Supporting evidence:** Source-side assembly and verification produced 255 components, 321 manifest files, and 319 mirrored license files; deterministic re-assembly produced identical manifest, README, and index bytes. Verification checks required files, schema, file sizes/hashes, extra/internal files, unique component ids/entries, component notice existence, runtime-lock and build-metadata package/version match, excluded components (PyMuPDF, MuPDF, ReadStat, PyQt5/6, PySide2, NumPy, Narwhals), mandatory notices, and source-mirror equality. `THIRD-PARTY-NOTICES` is assembled in `dist/` beside `URV.exe` rather than in the illustrative `URV/URV.exe` folder; no root release `README.txt` or release archive is generated.
- **Tests performed:** `static_checks.py`: PASS (204 Python files, 0 defects, 54 required third-party materials). Targeted `test_release_build.py` tests: notice assembly/verification, tamper/missing/invalid/duplicate/excluded detection, inventory mismatch detection, CLI and `build_release --verify-notice-package`, third-party material selection, spec license selection, build-helper refusal/early-failure behavior — all pass. `test_document_viewer_dock.py` About/Help tests pass. Source-side `release_smoke` test passes (15 checks, including Qt application startup, PDF viewing, and DOCX-to-PDF). No isolated executable build was possible in this environment (PyInstaller/pefile are not in the development venv and the release build requires a separate Windows x64 CPython 3.15 isolated environment); therefore the build-time notice assembly and any packaged-artifact comparison were not executed.
- **Remaining obligations:** Run the isolated hash-locked build; confirm `dist/THIRD-PARTY-NOTICES/` is produced next to the real `URV.exe` and passes verification with `build/release/components.json`; compare `bundled-resources.json` and the executable's actual Qt/native file list with the notice package; inspect the signed artifact; if a release archive is assembled, add its recipient README and keep the notice folder; record the actual built artifact evidence (F-08). Automated verification is not legal approval; unresolved obligations remain listed in the manifest and README.md.
- **Final status:** PARTIALLY RESOLVED.

**Other audit items touched:** F-11 partially corrected (`ThirdPartyLicenses/README.txt`: `BUILD_LICENSES` count 40 to 34, updated Qt/mtdxpdf/cryptography/Microsoft statuses). F-15 partially corrected (internal tracker rows updated; still excluded from packaging). F-19 partially addressed (notice assembly and manifest verification added; no standardized artifact SBOM generated). F-01, F-07, F-08, F-09, F-10, F-12, F-13, F-14, F-16, F-17, F-18 were not modified beyond the files listed above.

### E.13 Licensing model update — 2026-12-29

The owner selected open source. URV is licensed under GPL-3.0-or-later (SPDX identifier `GPL-3.0-or-later`: GNU General Public License version 3 or any later version). This records the owner decision for F-07 and selects the open-source route for F-01. No dependency, lock file, `urv.spec`, application functionality, or packaging layout changed. No commit, push, or public repository publication was made.

**F-07 — URV licence and distribution model: PARTIALLY RESOLVED**

- **Original issue:** No `LICENSE` file existed; `README.md` said to add a licence before sharing; the distribution model was undecided (see F-07 above and section E.1).
- **Owner decision:** Open source under GPL-3.0-or-later, copyright (C) 2026 Michael Matthews.
- **Corrective action taken:** Added root `LICENSE` with the GNU GPL version 3 text (SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`, the same text as the Qt-sourced copy after line-ending normalization); replaced the `README.md` "Licence" placeholder with the GPL-3.0-or-later notice, SPDX identifier, copyright line, and third-party notice pointer; recorded the decision in `docs/DECISIONS.md`; updated the internal tracker and notice-package and licence-catalogue status text to remove the "pending" wording. The generated notice package now states URV's licence and keeps F-07 in its unresolved-obligations list as partially resolved.
- **Files created or modified:** `LICENSE` (new); `README.md`; `docs/DECISIONS.md`; `ThirdPartyLicenses/_Tracker.xlsx`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/Qt/third-party/{README.md,LGPL-OBLIGATIONS.md,components.json}`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; the four compliance documents (sections E.13, 10, 13, and 6).
- **Supporting evidence:** Root `LICENSE` hash; `README.md` licence section; `docs/DECISIONS.md` entry; regenerated notice package with 255 components and 321 files passes verification; text search shows no remaining "F-07 licensing model decision is pending" status text in current project documents.
- **Tests performed:** `static_checks.py` PASS; the four notice-package tests in `test_release_build.py` pass; About/Help dialog tests in `test_document_viewer_dock.py` pass. At the time of E.13 no executable was built; section E.14 records the later unsigned candidate.
- **Remaining obligations:** F-07 stays PARTIALLY RESOLVED because a licence file alone does not complete the open-source route: publish the source (commit, push, and make the repository public), have counsel confirm compatibility of GPL-3.0-or-later with Qt/PySide6 and every bundled component (D-3), and finish the F-01 Qt materials (prominent licence statements, published source and build instructions, and the relinking/source-availability approach for the one-file build). F-01 remains open, F-08 is recorded in E.14 as PARTIALLY RESOLVED with open checks, and the remaining F-02 to F-06 obligations are unchanged. This is not legal advice and does not clear URV for public binary distribution.

---

### E.14 Candidate build and artifact inspection — 2026-12-29 (F-08)

An unsigned Beta 0.4.2 evaluation candidate was built from commit `149e692` with the isolated hash-locked pipeline: `C:\URV-builds\candidate-001\dist\URV.exe` (78,268,468 bytes, SHA-256 `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`, FileVersion/ProductVersion `0.4.2`, signature `NotSigned`). The build passed `pip check`, `validate_code.py`, the executable verifier, and notice-package verification (255 components, 321 files, 319 licence files). Full static inspection evidence is in [CANDIDATE_001_ARTIFACT_INSPECTION.md](CANDIDATE_001_ARTIFACT_INSPECTION.md). The executable was not run.

**F-08 — Build and inspect the actual Windows artifact: PARTIALLY RESOLVED.** The audit-time absence of an artifact is superseded by this candidate; the remaining checks keep the finding open.

**Completed in the candidate inspection:** PE AMD64/GUI subsystem, icon/version metadata, and hash match; all 384 resources, 76 binaries, 503 data entries, and 632 modules present; no PyMuPDF/MuPDF, ReadStat, PyQt/PySide2, QML/Quick/WebEngine/VirtualKeyboard/QtTest, development/test files, or `debug_nonredist`; 319 embedded `ThirdPartyLicenses/` files match the source and notice mirror; 57 wheel licence files match the locked packages; manifest hashes and runtime pins match; native module hashes match the locked wheels; CPython/SQLite/OpenSSL runtime DLLs match the installed CPython 3.15.2 files.

**Resolved after the candidate inspection:** the Qt PDF version difference (`Qt6Pdf.dll`/`Qt6PdfWidgets.dll` `6.140.0.0`) is resolved under F-02: it matches Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (Chromium 140.0.7339.264; pin `PySide6_Pdf==6.12.0.140`), and the Qt third-party notice set is complete (59 attributions, 2 official Qt 6.12.0 SBOMs; section E.15). `QtSvg.pyd` is absent; 21 actual plugins match the expected plugin set.

**Discrepancies and open F-08 checks:**

1. Completed 2026-12-30 by candidate-002 and candidate-003: build PATH cleanup and DLL rejection were added, and both candidates contain no `libcrypto-3-x64.dll` or `libssl-3-x64.dll` (candidate-002 SHA-256 `2159b2d9...`; candidate-003 SHA-256 `7a3c37a4...`, 75,872,894 bytes; refreshed notice package 259 components / 335 files / 332 licence files in both). Candidate-003 passed independent 20-check artifact inspection, including 332 embedded `ThirdPartyLicenses/` files matching the recipient mirror and source, 57 wheel licence files, native/Qt/MSVC hashes, and no outside-locked binary sources. Candidate-001 is unchanged.
2. Update the MSVC runtime record: 10 of 22 inventoried DLLs are bundled (all present hashes/versions/signatures match; 8 Microsoft-signed, 2 Qt-signed; 12 omitted). Confirm omitted DLLs are not needed at runtime; keep entitlement (D-5) and Qt-signed-copy review open (F-05).
3. Completed by candidate-002 and candidate-003 on 2026-12-30: URV's root GPL-3.0-or-later licence and the F-01 Qt `SOURCE-OFFER.md`/`BUILD-AND-RELINK.md` documents are in the recipient package and generated notice package; candidate-003 verified the 259/335/332 manifest, hashes, and embedded/recipient matches. A signed candidate-003 executable was produced on 2026-12-30 (SHA-256 `2F4A741D…`, Authenticode `Valid`). The tester reported a Windows Sandbox smoke test (9/9 passed) and manual checks on that file: PASS for startup notice, DOCX, eCTD v3, reports and exports, eSTAR, settings recovery; UNKNOWN for error paths, worker timeouts, cleanup (see `docs/CLEAN_ENVIRONMENT_SMOKE_TEST_BETA_0.4.2.md`).
4. Sign and timestamp `URV.exe`, verify Authenticode `Valid`, and recompute `URV.exe.sha256` and `signature-status.txt` after signing. Signing is done on the OneDrive candidate-003 executable (2026-12-30, Authenticode `Valid`, SHA-256 `2F4A741D…`, SSL.com timestamp; `signature-status.txt` reads `Signed`; `URV.exe.sha256` holds the signed hash and `URV.exe.pre-signing.sha256` keeps the pre-signing hash `7a3c37a4…`).
5. Run packaged `--release-smoke` from a non-project directory on a clean Windows machine without Python or mtdxpdf; inspect all 15 checks, including `docx_viewing`. The 2026-12-30 Windows Sandbox test used the normal GUI launch, not `--release-smoke`. On 2026-12-30 the owner directed that the clean-machine test is finished and accepted this item as not required.
6. Complete the manual clean-machine and UI checklist in `docs/RELEASE_BUILD.md`. On the signed candidate-003 executable (2026-12-30, tester-reported), the Windows Sandbox smoke test passed 9/9, and startup notice, DOCX, eCTD v3, reports and exports, eSTAR, and settings recovery passed. Error paths, worker timeouts, and cleanup are unknown; eCTD v4, links/Product Relevance Review/Leafy, the full viewer set, application-control policy, cancellation, and source-file integrity were not recorded.
7. Completed 2026-12-30 on the signed candidate-003 executable: final artifact/notice comparison (39/39 checks), security scans (Windows Defender no threats; OSV 0 hits for 20 locked pins; VirusTotal 74 engines: 0 malicious, 0 suspicious), and the signed archive with checksums (`URV-Beta-0.4.2-candidate-003-signed-20261230.zip`, 76,113,817 bytes, SHA-256 `3D50AD78…`); see `docs/FINAL_ARTIFACT_VERIFICATION_BETA_0.4.2.md`.

**Status effect:** F-02 to F-07 remain PARTIALLY RESOLVED; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. The unsigned candidate is **NOT CLEARED for public distribution**. Automated inspection is not legal approval.
---

### E.15 F-02 technical completion — 2026-12-29 (F-02)

Qt technical notice work is complete: 59 third-party attribution files (46 from Qt 6.12.0 source tags, 11 Qt PDF 6.140.0 entries from `qt/qtwebengine` v6.140.0 / `qtwebengine-chromium` commit `e2b413ea...`, and 2 Mesa llvmpipe 11.2.2 / LLVM 3.6.2 entries) and two official Qt 6.12.0 CycloneDX SBOMs (`qtbase`, `qtimageformats`) are in `ThirdPartyLicenses/Qt/third-party/`. The earlier 6.12.1-labeled page and Qt PDF libpng-substitution caveats are closed. Candidate-001's 145 Qt entries match the locked wheels, and `Qt6Pdf.dll`/`Qt6PdfWidgets.dll` 6.140.0.0 match Qt PDF 6.140.0 (`PySide6_Pdf==6.12.0.140`). F-02 remains PARTIALLY RESOLVED only for counsel review of the MPL-2.0 source-availability statement (D-4). F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

### E.16 F-03 technical completion — 2026-12-29 (F-03)

Technical notice and Windows Skia composition work for mtdxpdf 0.4.0 is complete for the current source inventory; F-03 remains PARTIALLY RESOLVED only for legal review. No fork-maintainer confirmation is pending: no request was sent to the fork maintainer; public source, workflow, prebuilt archive, and installed binary close the technical gap. No dependency, lock, `urv.spec`, or application functionality changed.

- **Bundled WOFF2 notice:** `woofwoof` 1.0.2 (SHA-256 of published crate archive `6b724d1c19ed8a369027b646cedc4542cb9f6237190d400f75106c06627507a0`; enabled by `fontcull`'s default `woff2` feature) compiles Google WOFF2 C++ from `vendor/woff2`. Its license (`Copyright (c) 2013-2017 by the WOFF2 Authors`) is included at `ThirdPartyLicenses/mtdxpdf/third-party/licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt` (1,090 bytes; SHA-256 `8cefe53dc80c1ac5ad0c3491da9999286433f1276044c85e3b4727f388d2619f`, a CRLF copy of crate member `vendor/woff2/LICENSE`). The 130 Rust component sets now contain 133 license files.
- **Skia Windows composition:** rust-skia commit `319323662b1685a112f5459850463271d984b156` (`skia-bindings` 0.93.1) strips `embed-freetype` on Windows MSVC (`uses_freetype()` returns false; `skia_use_freetype=false`); Windows uses system DirectWrite APIs. The exact Windows prebuilt archive key is `319323662b1685a112f5-x86_64-pc-windows-msvc-gl-jpegd-jpege-pdf-svg-textlayout` (release 0.93.1; SHA-256 `a67adec68f5a140792f129a4619973ccc06f8b275b609e580f1939c1c6403fc3`; 23,635,629 bytes; 14 entries). Its `icudtl.dat` (10,468,208 bytes; SHA-256 `9ae98c06cbb0ea43c5cd6b5725310c008c65e46072421a1118cb88e1de9a8b92`) is embedded byte-for-byte in installed `dxpdf/_native.pyd` (`aa66e2dc...`; 42,271,744 bytes) at offset `0x1bee448`; 2,812 strings match prebuilt `skia.lib`.
- **Skia third-party components:** Prebuilt libraries contain only Skia in-tree modules plus Expat 2.7.1, HarfBuzz 12.2.0, ICU 74.2, libjpeg-turbo 3.1.0, libpng 1.6.53, Wuffs 0.3.3, and zlib 1.3.0.1-motley. No FreeType, libwebp, ANGLE, Vulkan, D3D, EGL, fontconfig, Brotli, WOFF2, DNG SDK, or XPS code is in the prebuilt Skia archive; the PE imports only system/runtime DLLs. The FreeType FTL notice is retained conservatively. This is not a complete reproducible-build proof, but source configuration, archive key, embedded ICU data, and binary strings agree. WOFF2 C++ comes from `woofwoof`, not Skia.
- **Files updated:** `ThirdPartyLicenses/mtdxpdf/third-party/{README.md,components.json,skia/NOTICE.md,licenses/woofwoof-1.0.2/WOFF2-LICENSE.txt}`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `docs/RELEASE_BUILD.md`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS; notice package assembly/verification: 259 components, 332 files, 330 licence files (candidate-001 frozen snapshot unchanged at 255/321/319 and lacking the F-02, F-03, and F-04 source additions); focused `test_release_build` tests pass; JSON/hash/line-ending checks passed. The only `git diff --check` notices are the two intentional blank-line-at-EOF entries for the restored upstream license copies (`vcpkg-0.2.15/LICENSE-MIT`, `target-lexicon-0.13.6/LICENSE`). No legal clearance is claimed.
- **Remaining:** legal review of notices; candidate-001 refresh in F-08. F-03 remains PARTIALLY RESOLVED only for legal review; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

### E.17 F-04 technical completion — 2026-12-29 (F-04)

Technical notice and source/binary composition work for cryptography 51.0.1 is complete for the current source inventory; F-04 remains PARTIALLY RESOLVED only for legal review (D-7). No dependency, lock, `urv.spec`, or application functionality changed.

- **OpenSSL 4.1.1:** The published `openssl-4.1.1.tar.gz` source archive (55,863,916 bytes; SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`; 6,387 entries) was verified. No `NOTICE` file exists. `openssl/LICENSE.txt` (10,175 bytes; SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`), `openssl/AUTHORS.md` (1,022 bytes; SHA-256 `b9f638dfc06b59c2d3b808186c3b30f713805a5db390f5b77b1703ac58acb83e`), and `openssl/ACKNOWLEDGEMENTS.md` (159 bytes; SHA-256 `58dee45791f007ced048114717f86672778fe75c551827c57e760861446ce3c3`) are included. `ACKNOWLEDGEMENTS.md` only links to https://www.openssl.org/community/thanks.html. `external/perl/Text-Template-1.56` is a build-time Perl module used by `Configure`/`dofile.pl`, not compiled into `_rust.pyd`; it is the only other license-like file in the archive.
- **Published Rust crates:** All 33 published crate archives named in the SBOM were checked for NOTICE, COPYING, COPYRIGHT, AUTHORS, PATENT, and ACKNOWLEDGEMENTS files. No crate has a `NOTICE` file. `pyo3-ffi` 0.30.1 has `ACKNOWLEDGEMENTS` (source 259 bytes; SHA-256 `417ebd38ebf3dfb26a3796b69b6f657215a81bd43032d0efa658515ebd5a9d21`; CRLF copy 265 bytes, SHA-256 `2809da35ec67557a506d9520f57bf2f87b8ca0d8a0e7cc64b966bf7907365167`), added at `licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS`; it states that pyo3-ffi is a Rust reimplementation of the CPython public headers with PyPy metadata and points to CPython and PyPy. CPython's license is already in `Python/LICENSE.txt`; PyPy is not bundled. `openssl` 0.10.82 declares Apache-2.0 and its 618-byte `LICENSE` is only a short notice; full Apache-2.0 text was added at `licenses/openssl-0.10.82/LICENSE-APACHE` (source 11,358 bytes; SHA-256 `c6596eb7be8581c18be736c846fb9173b69eccf6ef94c5135893ec56bd92ba08`; CRLF copy 11,560 bytes, SHA-256 `2e54cd84a645bea25943c75dd8ae67cb291e66a47a11578333c9b4b3b6b86c85`). `vcpkg` 0.2.15 `LICENSE-MIT` and `target-lexicon` 0.13.6 `LICENSE` copies were corrected to match their crate archives. Selected license files match the archives after line-ending normalization. The 40 Rust component sets now contain 43 license/notice files; `self_cell` still selects Apache-2.0 and does not rely on GPL-2.0-only.
- **Workspace crates:** The seven `cryptography-*` 0.51.1 workspace crates were checked in the `pyca/cryptography` tag `51.0.1` source archive (SHA-256 `3fe395796769dbccd432fd17ef95c6771e2c089776359e21ade55243a85170d0`). Root `Cargo.toml` declares `Apache-2.0 OR BSD-3-Clause` and authors `The cryptography developers <cryptography-dev@python.org>`; no separate crate license/NOTICE/acknowledgement files exist; root `LICENSE`, `LICENSE.APACHE`, and `LICENSE.BSD` match the locked wheel; `vectors/LICENSE*` duplicates are test data.
- **Binary evidence:** Installed `cryptography/hazmat/bindings/_rust.pyd` is 10,275,328 bytes with SHA-256 `2ae1a27cbab160132751b03aea62b83a397ba1c050e17e786204c1061dc3468b`; it contains `OpenSSL 4.1.1 1 Dec 2026`, no external OpenSSL DLL name strings, cargo registry paths for 9 published crate versions (asn1 0.25.1, base64 0.23.1, itoa 1.0.19, once_cell 1.21.4, openssl-sys 0.9.118, openssl 0.10.82, pem 4.0.0, pyo3-ffi 0.30.1, pyo3 0.30.1), and source paths for all 7 workspace crates. The 40-component set is a conservative target-all/build-dependency superset; this is not a full reproducible-build proof. Candidate-001 matched `_rust.pyd` and embedded SBOM/license hashes (`07209067...`, `7d5450cb...`), but its frozen snapshot contains the earlier cryptography set (41 Rust files and `openssl/LICENSE.txt`) and predates the four new F-04 files.
- **Files updated:** `ThirdPartyLicenses/cryptography/third-party/{README.md,components.json,openssl/AUTHORS.md,openssl/ACKNOWLEDGEMENTS.md,licenses/openssl-0.10.82/LICENSE-APACHE,licenses/pyo3-ffi-0.30.1/ACKNOWLEDGEMENTS,licenses/vcpkg-0.2.15/LICENSE-MIT,licenses/target-lexicon-0.13.6/LICENSE}`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `docs/RELEASE_BUILD.md`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files (candidate-001 frozen snapshot unchanged at 255/321/319); focused `test_release_build` tests pass; JSON/hash/line-ending checks passed. `git diff --check` reports only the two intentional blank-line-at-EOF entries for the upstream-exact `vcpkg-0.2.15/LICENSE-MIT` and `target-lexicon-0.13.6/LICENSE` copies. No legal clearance is claimed.
- **Remaining:** legal review of notices and any additional NOTICE/attribution obligations (D-7); candidate-001 refresh in F-08. F-04 remains PARTIALLY RESOLVED only for legal review; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

### E.18 F-05 technical completion — 2026-12-29 (F-05)

Technical review of the Microsoft Visual C++ runtime terms, official Microsoft 14.44.35211.0 payload comparison, import scan, and build-machine runtime confirmation is complete for the locked inputs and candidate-001. F-05 remains PARTIALLY RESOLVED only for D-5 (owner entitlement confirmation and legal review of the two bundled Qt-signed re-signed copies). No dependency, lock, `urv.spec`, or application functionality changed; no new licence files were added.

- **Official Microsoft comparison:** `VC_redist.x64.exe` 14.44.35211.0 (25,635,768 bytes; SHA-256 `cc0ff0eb1dc3f5188ae6300faaf32bf5beeba4bdd6e8e445a9184072096b713b`; Valid Microsoft Corporation) was downloaded from https://aka.ms/vs/17/release/vc_redist.x64.exe and its x64 minimum runtime MSI `vc_runtimeMinimum_x64.msi` (212,992 bytes; SHA-256 `1a02538446a0136b27ebf9965269454e515d7ce9619b7c53521df3d996fe3e4e`) was extracted. All 8 bundled wheel DLLs (`concrt140`, `msvcp140`, `msvcp140_1`, `msvcp140_2`, `msvcp140_codecvt_ids`, `vccorlib140`, `vcruntime140`, `vcruntime140_1`) match the official 14.44.35211.0 PE payload after zeroing the checksum and security directory and removing the certificate table; the signature block differs. This includes both bundled Qt-signed files `PySide6/MSVCP140_1.dll` and `MSVCP140_2.dll`; only the signature block differs. Wheel copies of `vcamp140.dll` and `vcomp140.dll` are older 14.24.28127.4 files that differ from the official payload; neither is bundled. Root `VCRUNTIME140.dll` and `VCRUNTIME140_1.dll` are 14.51.36247.0 from installed official PythonCore 3.15.2 with Valid Microsoft signatures. Version decision: keep the locked 10-file set; no DLLs were removed or replaced.
- **Candidate-001 imports and smoke:** 10 of 22 inputs are bundled (all match locked wheel/PythonCore inputs and signatures: 8 Microsoft, 2 Qt, all Valid). Import scan of all 76 bundled PE entries (normal and delay-load) found only `msvcp140.dll` (22), `msvcp140_1.dll` (4), `msvcp140_2.dll` (1), `vcruntime140.dll` (65), and `vcruntime140_1.dll` (18) imported; no entry imports `concrt140`, `msvcp140_codecvt_ids`, `vcamp140`, `vccorlib140`, `vcomp140`, or any of the 12 omitted DLL names. Packaged `URV.exe --release-smoke report.json` run from a non-project directory on the build machine (2026-12-29) exited 0 with 15/15 checks passed (report SHA-256 `8dc6d886c317e2eddf432175f3172ba62c837494262906415a0487599ccf7c1a`); candidate `URV.exe` hash was unchanged (`2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`). The build machine has system System32 VC runtime 14.42.34438.0; clean-machine smoke without a system VC++ runtime remains an F-08 check.
- **Files updated:** `ThirdPartyLicenses/Microsoft/MSVC-RUNTIME.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; `packaging/notice_package.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; and the four compliance documents. Notice package counts are unchanged (259 components, 332 files, 330 licence files); candidate-001 frozen snapshot is unchanged.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 332 files, 330 licence files; focused `test_release_build` tests pass; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** D-5 owner confirmation that distribution is covered by a licensed Visual Studio user with redistribution rights and legal review of whether the two bundled Qt-signed re-signed copies qualify as permitted unmodified redistributables. F-05 remains PARTIALLY RESOLVED only for D-5; F-02 to F-04 remain PARTIALLY RESOLVED only for their legal reviews; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains. Clean-machine smoke is tracked under F-08.

---

### E.19 F-06 technical completion — 2026-12-29 (F-06)

Technical work for the recipient-facing notice package (F-06) is complete for the current source inventory. Candidate-002 and candidate-003 completed the next candidate rebuild and package verification on 2026-12-30; F-06 candidate verification is complete, with final signed-artifact verification remaining under F-08. No dependency, lock, `urv.spec`, or application code changed.

- **URV licence in the notice package:** `THIRD-PARTY-NOTICES` now includes `LICENSE` at its root. It is an unchanged copy of repository root `LICENSE` (35,147 bytes; SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`; GPL-3.0-or-later). `README.md`, `THIRD-PARTY-LICENSES.md`, and `manifest.json` label it as URV's own licence, and `manifest.json` records `application.license = GPL-3.0-or-later` and `application.license_file = LICENSE`. The verifier requires the file, checks for GPLv3 text, and requires a byte-for-byte match with repository root `LICENSE`; it rejects a missing or changed `LICENSE`.
- **Package counts:** Source assembly and verification produce 259 components, 333 files, and 330 licence files (previously 332 files). The added file is the top-level `LICENSE`. Candidate-001's frozen snapshot is unchanged at 255 components, 321 files, and 319 licence files and has no root URV `LICENSE`.
- **Files updated:** `packaging/notice_package.py`; `packaging/build_release.py`; `test_release_build.py`; `docs/RELEASE_BUILD.md`; `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`; `ThirdPartyLicenses/README.txt`; `ThirdPartyLicenses/_Tracker.xlsx`; and the four compliance documents.
- **Checks:** `static_checks.py` PASS (67 required materials); notice package assembly/verification: 259 components, 333 files, 330 licence files; focused `test_release_build` tests pass, including missing URV `LICENSE`, changed URV `LICENSE`, and missing repository `LICENSE` cases; JSON/hash/line-ending checks passed; `git diff --check` reports only the two intentional blank-line-at-EOF F-04 notice entries. No legal clearance is claimed.
- **Remaining:** candidate-002 and candidate-003 regenerated and verified the notice package on 2026-12-30 (259 components, 335 files, 332 licence files; root `LICENSE` and refreshed materials included); the remaining F-08 checks are the UNKNOWN / not-tested manual items; final scans completed 2026-12-30; signing is done and the clean-machine test is finished by owner decision (2026-12-30; automated `--release-smoke` not run, accepted as not required). F-06 remains PARTIALLY RESOLVED only for that candidate rebuild/refresh under F-08; F-02 to F-05 remain PARTIALLY RESOLVED only for their legal reviews; F-07 remains PARTIALLY RESOLVED; F-01 next-candidate verification is complete (candidate-003, 2026-12-30); only D-3/D-4 counsel review remains.

---

### E.20 F-07 technical completion — 2026-12-29 (F-07)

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

### E.21 F-01 technical completion — 2026-12-29 (F-01)

- **Technical result:** The technical Qt/PySide6/shiboken6 LGPLv3 compliance package is complete for the current source inventory. About and Third-Party Software dialogs state the LGPL-3.0 use, Qt copyright, notice location (`THIRD-PARTY-NOTICES\licenses\Qt`), and URV's GPL-3.0-or-later licence. `ThirdPartyLicenses/Qt/SOURCE-OFFER.md` gives the LGPL-3.0 statement, upstream Qt 6.12.0 source locations, public URV source pointer, and URV-controlled written source offer through https://github.com/mmatthews0836-hue/URV/issues (at least three years). `ThirdPartyLicenses/Qt/BUILD-AND-RELINK.md` gives the rebuild/relink procedure for modified Qt/PySide6/shiboken6; `LGPL-OBLIGATIONS.md` records each item and remaining counsel questions.
- **Integration and checks:** `build_release.py` requires both new Qt documents (69 required materials). `notice_package.py` includes them and records F-01 as partially resolved; the manifest adds a Qt/URV source-availability entry and points MPL-2.0 to D-4. `static_checks.py` PASS; `notice_package.py --assemble` and `--verify` return status ok (259 components, 335 files, 332 licence files); focused `test_release_build` and About/Help tests pass; JSON, hash, line-ending, and `git diff --check` checks pass.
- **Remaining:** D-3 counsel review of GPL-3.0-or-later compatibility, Qt licence option, and combined-work/relinking/installation wording; D-4 counsel review of the MPL-2.0 source statement; F-08 next-candidate build/artifact verification (modified-Qt rebuild not executed). F-01 remains PARTIALLY RESOLVED only for these items. No legal clearance is claimed.

---

## 2026-12-31 — Commercial licence option update (F-07)

The owner added a commercial dual-licence option on 2026-12-31. URV remains free software under GPL-3.0-or-later for the public source and for copies already released. The copyright holder (Michael Matthews) may also offer URV, including the executable, under a separate paid commercial licence (root `COMMERCIAL-LICENSING.md`). Outside contributions are accepted only under the contributor licence agreement in root `CONTRIBUTING.md`, so the copyright holder keeps the right to offer commercial licences. This is a policy and documentation change only; no dependency, code, binary, candidate, or archive changed. F-07 remains PARTIALLY RESOLVED: counsel review of GPL/LGPL compatibility (D-3) is still open and now also covers the commercial/proprietary route (Qt/PySide6 LGPL-3.0 relinking/source terms or a commercial Qt licence; Microsoft runtime D-5). This is not legal advice.
