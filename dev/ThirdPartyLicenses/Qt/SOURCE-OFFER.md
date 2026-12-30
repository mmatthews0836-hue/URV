# Qt/PySide6/shiboken6 licence notice and source offer

This file is part of the F-01 Qt/PySide6 compliance package for URV Beta 0.4.2. It records the technical notice and source-availability information; final legal review remains open (D-3 and D-4). It is not legal advice.

## Prominent LGPLv3 notice

URV uses Qt 6.12.0 and the PySide6/shiboken6 bindings under the GNU Lesser General Public License version 3 (LGPL-3.0):

- PySide6_Essentials 6.12.0
- PySide6_Pdf 6.12.0.140 (Qt PDF 6.140.0)
- shiboken6 6.12.0

Qt is Copyright (C) The Qt Company Ltd. and other contributors.

URV relies on the LGPL-3.0 option in the component licence expression `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`; it does not rely on a commercial Qt licence. The full texts of the GNU LGPL version 3 (`LGPL-3.0-only.txt`), GNU GPL version 2 (`GPL-2.0-only.txt`), and GNU GPL version 3 (`GPL-3.0-only.txt`) are in this folder and in the recipient notice package. Qt third-party copyright notices and licence texts are in `third-party/`. The files in `Qt/PySide6_Essentials/`, `Qt/PySide6_Pdf/`, and `Qt/shiboken6/` are the 470-byte commercial-reference notices shipped in the wheels; they are included as received and are not a licence grant.

The About and Third-Party Software dialogs in URV show the Qt/PySide6/shiboken6 LGPL-3.0 statement and the location of these materials.

## Written source offer (under URV control)

URV offers, on written request, the complete corresponding source for the exact Qt, PySide6, and shiboken6 versions listed above, together with the scripts and instructions used to control their compilation and installation and the scripts used to build and relink URV.

- **How to request:** open an issue at https://github.com/mmatthews0836-hue/URV/issues with the subject `Qt source request` and state the URV release version or commit. This is URV's public, owner-controlled request channel.
- **Validity:** the offer is valid for at least three years from the date URV distributes an executable containing these Qt components.
- **Cost:** URV will provide the source by a reasonable transfer method and will not charge more than the cost of physically performing the distribution.
- **What is provided:** corresponding source code, exact version and commit identifiers, licence texts, Qt/PySide6 build scripts or recipes, URV build/relink instructions (`BUILD-AND-RELINK.md`), and any URV modifications to the covered libraries (if URV modifies them in a release). URV does not provide prebuilt modified binaries as part of the source offer.

This offer is not a substitute for the upstream links below; those links identify the exact upstream source, while this offer is the URV-controlled way to obtain the source. Final wording and the chosen Qt licence option require counsel review (D-3).

## Covered components and upstream source locations

| Component | Version | Source location / identifier |
| --- | --- | --- |
| Qt base modules (Core, GUI, Widgets, Network) | 6.12.0 | `qtbase` tag `v6.12.0`: https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.12.0 |
| Qt Image Formats | 6.12.0 | `qtimageformats` tag `v6.12.0`: https://code.qt.io/cgit/qt/qtimageformats.git/tag/?h=v6.12.0 |
| Qt SVG | 6.12.0 | `qtsvg` tag `v6.12.0`: https://code.qt.io/cgit/qt/qtsvg.git/tag/?h=v6.12.0 |
| Qt translations | 6.12.0 | `qttranslations` tag `v6.12.0`: https://code.qt.io/cgit/qt/qttranslations.git/tag/?h=v6.12.0 |
| Qt PDF | 6.140.0 | `qtwebengine` tag `v6.140.0`: https://code.qt.io/cgit/qt/qtwebengine.git/tag/?h=v6.140.0; Chromium submodule `qtwebengine-chromium` commit `e2b413ea3e2dc3c533335e12297abfda95b26cfa` (Chromium 140.0.7339.264) |
| PySide6 and shiboken6 | 6.12.0 / 6.12.0.140 | `pyside-setup` tag `v6.12.0`: https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.12.0 (also https://pyside.org) |
| `opengl32sw.dll` fallback | Mesa 11.2.2 / LLVM 3.6.2 | Shipped in the official Qt 6.12.0 Windows package; upstream Mesa/LLVM source is identified in `third-party/attribution/additional-llvmpipe.txt` and `third-party/attribution/additional-llvm.txt` |

The official Qt source archive directory for Qt 6.12.0 is https://download.qt.io/official_releases/qt/6.12/6.12.0/submodules/. The exact Qt 6.12.0 source tags and SBOMs used for the notices are recorded in `third-party/components.json` and `third-party/sboms/`.

## URV application source

URV is licensed under GPL-3.0-or-later. The complete URV source, licence, compliance records, and release/build scripts are public at https://github.com/mmatthews0836-hue/URV (branch `main`). See the repository root `README.md` and `dev/docs/RELEASE_BUILD.md` for build requirements, and `BUILD-AND-RELINK.md` for the Qt replacement/rebuild procedure.

## Status

Technical notice, source-offer, and build/relink materials are present for F-01. Candidate-003 completed next-candidate build/artifact verification on 2026-12-30. F-01 remains PARTIALLY RESOLVED only for counsel review of the Qt licence option and combined-work structure (D-3) and counsel review of the MPL-2.0 source statement (D-4). This file is not a legal conclusion or a claim of legal compliance.
