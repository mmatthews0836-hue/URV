# Qt bundle inventory and notice mapping (Beta 0.4.2 candidate-001)

Inspected against the unsigned Beta 0.4.2 candidate-001 `URV.exe` (built 2026-12-29 from commit `149e692`; 78,268,468 bytes; SHA-256 `2a41efda00db040d344403f486ed39205f7ff38caad12f0d783e0839121474ea`; `NotSigned`). The candidate contains **145 Qt/PySide6/shiboken6 entries** (140 PySide6, 5 shiboken6) matching the locked dev wheels: 25 top-level files, 21 plugins (all expected plugins), and 99 translations. `PySide6/QtSvg.pyd` is absent. The table below maps the expected Qt files to notice coverage; full inspection evidence is in `docs/CANDIDATE_001_ARTIFACT_INSPECTION.md`.

The inventory comes from `docs/RELEASE_BUILD.md`, `urv.spec`, `packaging/build_release.py`, the installed PySide6 packages, and the earlier runtime provenance review. The candidate's frozen snapshot embeds 55 Qt attribution files and 319 `ThirdPartyLicenses/` files; the current source catalogue has 59 Qt attribution files and two official Qt 6.12.0 CycloneDX SBOMs for the next build. The candidate's frozen snapshot embeds 55 Qt attribution files and 319 `ThirdPartyLicenses/` files; the current source catalogue has 59 Qt attribution files and two official Qt 6.12.0 CycloneDX SBOMs for the next build. The candidate's frozen snapshot embeds 55 Qt attribution files and 319 `ThirdPartyLicenses/` files; the current source catalogue has 59 Qt attribution files and two official Qt 6.12.0 CycloneDX SBOMs for the next build.

## Installed inputs

| Input | Version | Notes |
| --- | --- | --- |
| PySide6_Essentials | 6.12.0 | Qt 6.12.0 native binaries; wheels contain only the commercial-reference notice, no SBOM |
| PySide6_Pdf | 6.12.0.140 | Qt PDF bindings and libraries |
| shiboken6 | 6.12.0 | Shiboken bindings |
| Qt native PE version | 6.12.0.0; Qt PDF 6.140.0.0 | `Qt6Core/Gui/Widgets/Network/Svg.dll` report 6.12.0.0; `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` report 6.140.0.0, matching Qt PDF 6.140.0 (Qt WebEngine 6.140.0; Chromium 140.0.7339.264; pin `PySide6_Pdf==6.12.0.140`) |

## Expected bundled Qt files and third-party mapping

| Bundled file/group | Source package | Third-party notice coverage |
| --- | --- | --- |
| `Qt6Core.dll`, `QtCore.pyd` | PySide6_Essentials | `qtcore-*` attributions (PCRE2, zlib, double-conversion, TinyCBOR, Unicode data, Tika mimetypes, hash/easing/expected components) |
| `Qt6Gui.dll`, `QtGui.pyd` | PySide6_Essentials | `qtgui-*` attributions (FreeType, HarfBuzz, libjpeg-turbo, libpng, pixman, MD4C, ICC profile, AGLFN, emoji-segmenter, WebGradients, Wintab, OpenGL headers, D3D12/Vulkan components, XSVG, and others) |
| `Qt6Widgets.dll`, `QtWidgets.pyd` | PySide6_Essentials | No third-party entries in Qt's official 6.12 list for Qt Widgets |
| `Qt6Network.dll`, `QtNetwork.pyd` | PySide6_Essentials | `qtnetwork-psl-data.txt` (MPL-2.0), `qtnetwork-libpsl.txt` (BSD-3-Clause); see `MPL-2.0-SOURCE-STATEMENT.md` |
| `Qt6Pdf.dll`, `QtPdf.pyd` | PySide6_Pdf | `qtpdf-*` attributions (PDFium, Abseil, Anti-Grain Geometry, Chromium, fast_float, FreeType, ICU, libjpeg-turbo, libpng, Little CMS, zlib) |
| `Qt6PdfWidgets.dll`, `QtPdfWidgets.pyd` | PySide6_Pdf | No third-party entries in Qt's official 6.12 list for Qt PDF Widgets |
| `Qt6Svg.dll` (`QtSvg.pyd` absent) | PySide6_Essentials | No separate Qt Svg third-party entries; XSVG arc-handling code in Qt GUI is covered by `qtgui-xsvg.txt` (SBOM target `Gui_Attribution_xsvg`) |
| `pyside6.abi3.dll`, `shiboken6/Shiboken.pyd`, `shiboken6.abi3.dll` | PySide6_Essentials / shiboken6 | Qt/PySide6/shiboken6 themselves are under LGPLv3/GPLv3/commercial terms; see `LGPL-OBLIGATIONS.md`. No separate third-party attribution entries are listed for Shiboken in this folder. |
| `plugins/imageformats/qjpeg.dll` | PySide6_Essentials | libjpeg-turbo (`qtgui-libjpeg.txt`) |
| `plugins/imageformats/qpng.dll` (if present) | PySide6_Essentials | libpng (`qtgui-libpng.txt`). The installed imageformats folder did not list `qpng.dll`; PNG support is also compiled into Qt GUI. Keep this notice for either case. |
| `plugins/imageformats/qgif.dll`, `qico.dll`, `qicns.dll`, `qtga.dll`, `qwbmp.dll`, `qsvg.dll`, `qpdf.dll` | PySide6_Essentials | No separate third-party attributions listed in Qt's official 6.12 list; mapped to Qt module notices above. |
| `plugins/imageformats/qtiff.dll` | PySide6_Essentials | libtiff (`qtimageformats-libtiff.txt`) |
| `plugins/imageformats/qwebp.dll` | PySide6_Essentials | libwebp (`qtimageformats-libwebp.txt`) |
| `plugins/iconengines/qsvgicon.dll`, `plugins/styles/qmodernwindowsstyle.dll`, platform plugins (`qwindows`, `qminimal`, `qoffscreen`, `qdirect2d`), `qtuiotouchplugin.dll`, TLS backends, `qnetworklistmanager.dll`, Qt `translations/*.qm` | PySide6_Essentials | No additional third-party attributions listed in Qt's official 6.12 list; preserved because PyInstaller's official hooks collect them. |
| `opengl32sw.dll` | PySide6_Essentials | Mesa llvmpipe and LLVM attribution (`additional-llvmpipe.txt`, `additional-llvm.txt`) |

## Not shipped

PyQt5/PyQt6/PySide2, QtTest, QML, Quick, WebEngine, VirtualKeyboard and their helper processes are excluded by `urv.spec` and the release verifier. Qt SQL (SQLite), Qt D-Bus, Qt Multimedia, Qt Bluetooth, Qt 3D, Qt Quick 3D, Qt Spatial Audio, and Qt OPC UA modules are not part of the Essentials/PDF runtime and are not listed here.

## Candidate-001 inspection result and remaining actions

1. **Completed:** compared the executable's Qt entries with this table and the locked wheels. All 145 entries match the wheels; 25 top-level files, all 21 expected plugins, and 99 translations are present; no Qt module outside the expected set was found. `QtSvg.pyd` is absent and requires no separate third-party entry; the expected plugin set matches the 21 bundled plugins.
2. **Resolved (F-02):** `Qt6Pdf.dll` and `Qt6PdfWidgets.dll` version `6.140.0.0` matches Qt PDF 6.140.0 from Qt WebEngine 6.140.0 (`PySide6_Pdf==6.12.0.140`; Chromium 140.0.7339.264). These records now use Qt PDF 6.140.0 for the Qt PDF modules.
3. **Completed (F-02):** the source inventory now has 59 Qt attribution files (adding WebGradients, XSVG, Anti-Grain Geometry, Little CMS, Qt PDF libpng 1.6.59, and libjpeg-turbo 3.1.0 with README.ijg) and two official Qt 6.12.0 CycloneDX SBOMs. Candidate-001's frozen snapshot still embeds 55 attributions and 319 files; the next build will embed the complete set (notice package 259 components, 327 files, 325 licence files) after rebuild.
4. **Status:** F-08 is PARTIALLY RESOLVED for other open checks; F-02 technical notices are complete, with counsel review of the MPL-2.0 statement (D-4) still open. The unsigned candidate is not a public release.
