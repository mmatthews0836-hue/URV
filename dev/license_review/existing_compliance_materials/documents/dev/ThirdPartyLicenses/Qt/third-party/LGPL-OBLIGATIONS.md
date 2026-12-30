# Qt/PySide6/shiboken6 LGPLv3 compliance status

This file records the technical status of the Qt/PySide6/shiboken6 LGPLv3 compliance package for URV Beta 0.4.2. It is not legal advice. The technical package is complete for the current source inventory; Candidate-003 completed next-candidate build/artifact verification on 2026-12-30. F-01 remains PARTIALLY RESOLVED only for counsel review of the Qt licence option and combined-work/relinking wording (D-3) and counsel review of the MPL-2.0 source statement (D-4). URV is licensed under GPL-3.0-or-later (repository root `LICENSE`), and the public source repository is https://github.com/mmatthews0836-hue/URV.

## Components and license metadata

- PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0.
- Wheel metadata license expression: `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. URV relies on the LGPL-3.0 option and does not rely on a commercial Qt license.
- The wheels contain only `LicenseRef-Qt-Commercial.txt` (a commercial-reference notice), not full notices or SBOMs.
- GNU texts on file: `../LGPL-3.0-only.txt`, `../GPL-2.0-only.txt`, `../GPL-3.0-only.txt` (fetched from Qt v6.12.0).
- No evidence of a commercial Qt license is relied on in the repository. Do not treat `LicenseRef-Qt-Commercial.txt` as a commercial license grant.

## Technical package items

1. **Notice and license copy (LGPLv3 section 4(a)):** implemented. The About and Third-Party Software dialogs in `desktop_app.py` state that Qt/PySide6/shiboken6 are used under the GNU LGPL v3.0 (LGPL-3.0), give the Qt copyright notice (The Qt Company Ltd. and other contributors), and point to `THIRD-PARTY-NOTICES\licenses\Qt`. The LGPL-3.0 and GPL-3.0 texts are in this package and in the recipient notice package.
2. **Combined-work notice (LGPLv3 section 4(b)):** wording is included in the dialogs, the notice package `README.md`, `THIRD-PARTY-LICENSES.md`, and `../SOURCE-OFFER.md`. Final wording requires counsel review (D-3).
3. **Re-linking or modified library replacement (LGPLv3 section 4(d)(0)/(1)):** `../BUILD-AND-RELINK.md` documents how to rebuild URV from the public source with a modified Qt/PySide6/shiboken6 build and repackage the one-file executable. The one-file executable extracts files to a temporary directory and is not itself a practical replacement mechanism. A modified-Qt rebuild was not run during the 2026-12-29 source-side preparation or the 2026-12-30 candidate-003 build; verify it before relying on the procedure, and obtain counsel review (D-3).
4. **Installation information (LGPLv3 section 4(e)):** counsel review remains open (D-3). This file does not decide whether the distribution is a User Product or whether installation information is required.
5. **Reverse engineering and no added restrictions (LGPLv3 section 4(f)/(g)):** URV's GPL-3.0-or-later licence text adds no restriction on the LGPL-covered library's rights; counsel review remains open (D-3).
6. **Source availability for the LGPL-covered library:** `../SOURCE-OFFER.md` gives a written source offer under URV's control (request through https://github.com/mmatthews0836-hue/URV/issues, valid for at least three years) for the exact Qt/PySide6/shiboken6 source and build/installation scripts and instructions. It also lists the upstream source tags and commits. Final offer wording and the chosen Qt licence option require counsel review (D-3).
7. **Third-party notices inside Qt:** provided in this folder (`attribution/`, `sboms/`, `README.md`); these address F-02 attribution content, not the LGPL compliance mechanism. F-02 technical notice content is complete; counsel review of the MPL-2.0 statement remains D-4.
8. **MPL-2.0 source statement:** see `MPL-2.0-SOURCE-STATEMENT.md`; counsel review remains pending (D-4).

## Open decisions and remaining checks

- F-01: technical package complete; candidate-003 completed next-candidate build/artifact verification on 2026-12-30; PARTIALLY RESOLVED only for counsel review (D-3, D-4).
- D-3: counsel review of GPL-3.0-or-later compatibility with Qt/PySide6/shiboken and all bundled third-party licences, including which Qt licence option applies and the combined-work/relinking/installation-information wording.
- D-4: counsel review of the MPL-2.0 source statement (Public Suffix List / libpsl) and related F-02 item.
- F-07: owner decision recorded 2026-12-29; public source publication complete; PARTIALLY RESOLVED only for D-3 counsel compatibility review.
- Candidate-001 unsigned executable was statically inspected on 2026-12-29: 145 Qt entries matched the locked wheels, 21 plugins and 99 translations are present, and QtSvg.pyd is absent. Qt6Pdf.dll/Qt6PdfWidgets.dll report 6.140.0.0, matching Qt PDF 6.140.0 (PySide6_Pdf 6.12.0.140). Candidate-001 predates the F-01 dialogs, source offer, build/relink instructions, and completed F-02 Qt notice set; candidate-003 (2026-12-30) includes and verifies them (259 components, 335 files, 332 licence files; 332 embedded files match the recipient mirror and source byte for byte; unsigned, not smoke-tested or clean-machine checked).
