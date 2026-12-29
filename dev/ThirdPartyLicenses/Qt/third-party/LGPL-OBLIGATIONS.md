# Qt/PySide6/shiboken6 LGPLv3 obligations and open items

This is a factual list of obligations to review for the Qt components distributed with URV. It is not legal advice and does not close finding F-01 or implement the Qt compliance package. On 2026-12-29 the owner selected the open-source route: URV is licensed under GPL-3.0-or-later (repository root LICENSE). Public source publication is complete (GitHub repository public at 1130ed6); compatibility review (D-3) and the F-01 materials remain open (F-07 partially resolved).

## Components and license metadata

- PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0.
- Wheel metadata license expression: `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. A commercial Qt license is an alternative under Qt's terms.
- The wheels contain only `LicenseRef-Qt-Commercial.txt` (a commercial-reference notice), not full notices or SBOMs.
- GNU texts on file: `../LGPL-3.0-only.txt`, `../GPL-2.0-only.txt`, `../GPL-3.0-only.txt` (fetched from Qt v6.12.0).
- No evidence of a commercial Qt license is in the repository. Do not treat `LicenseRef-Qt-Commercial.txt` as a commercial license grant.

## LGPLv3 obligations to address (F-01, outside this task)

1. **Notice and license copy (LGPLv3 section 4(a)):** give prominent notice that Qt/PySide6/shiboken6 are used under the LGPLv3 and include copies of the LGPLv3 and GPLv3 texts. The About/Help dialogs currently do not state this. The third-party notice package now includes the GNU texts and this folder, but the LGPL notice wording is not final.
2. **Combined-work notice (LGPLv3 section 4(b)):** state that the libraries are used under the LGPLv3 and that the user must comply with the LGPLv3 terms when redistributing.
3. **Re-linking / modified library replacement (LGPLv3 section 4(d)(0)/(1)):** ensure recipients can modify the library and re-link the application with the modified library, in the manner specified by the LGPLv3. The owner selected the open-source route (URV licence GPL-3.0-or-later, 2026-12-29), which requires publishing the complete application source and build instructions; that publication is still pending. Other routes include a shared-library layout or another counsel-approved method. The one-file executable extracts files to a temporary directory and is not itself a practical re-linking mechanism.
4. **Installation information (LGPLv3 section 4(e)):** if the application is distributed as a "User Product" and the LGPL-covered library is conveyed in a way that requires installation information, provide the information required by the LGPLv3. Applicability depends on the distribution model.
5. **Reverse engineering and no added restrictions (LGPLv3 section 4(f)/(g)):** do not prohibit reverse engineering of the LGPL-covered library for debugging modifications, and do not add terms that restrict the LGPL rights.
6. **Source availability for the LGPL-covered library:** provide the corresponding source of the Qt/PySide6/shiboken6 version used (Qt 6.12.0) and the scripts needed to control compilation and installation, or a written offer, as required by the LGPLv3 and counsel's advice.
7. **Third-party notices inside Qt:** provided in this folder (`attribution/`, `README.md`); these address F-02 attribution content, not the LGPL compliance mechanism.
8. **MPL-2.0 source statement:** see `MPL-2.0-SOURCE-STATEMENT.md`; counsel review pending.

## Open decisions

- F-07 (owner decision recorded 2026-12-29): URV uses GPL-3.0-or-later and the open-source route. Technical licence-compatibility inventory, publication readiness, and public source publication are complete (GitHub repository public at 1130ed6); D-3 counsel compatibility review remains open; F-07 is partially resolved.
- D-3: counsel review of GPL-3.0-or-later compatibility with Qt/PySide6 and all bundled third-party licences, including which Qt licence option applies.
- F-01: final Qt compliance package (legal mechanism, wording, source availability, build instructions, notices).
- Candidate-001 unsigned executable was statically inspected on 2026-12-29: 145 Qt entries matched the locked wheels, 21 plugins and 99 translations are present, and QtSvg.pyd is absent. Qt6Pdf.dll/Qt6PdfWidgets.dll report 6.140.0.0, matching Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140). The Qt third-party notice set is complete for F-02 (59 attributions, 11 Qt PDF components, 2 official Qt 6.12.0 SBOMs; counsel review of the MPL-2.0 statement remains D-4). F-01 and the remaining F-08 checks (clean rebuild, MSVC record, URV licence file, signing, packaged smoke, clean-machine tests, final scans) remain open.
