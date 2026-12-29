# Expected Qt 6.12.0 bundle inventory and notice mapping

No Beta 0.4.2 executable exists in the workspace, so this inventory is source-side and expected, not an inspected artifact. It comes from `docs/RELEASE_BUILD.md`, `urv.spec`, `packaging/build_release.py`, the installed PySide6 packages, and the earlier runtime provenance review. Confirm the actual file list after the first isolated build (F-08).

## Installed inputs

| Input | Version | Notes |
| --- | --- | --- |
| PySide6_Essentials | 6.12.0 | Qt 6.12.0 native binaries; wheels contain only the commercial-reference notice, no SBOM |
| PySide6_Pdf | 6.12.0.140 | Qt PDF bindings and libraries |
| shiboken6 | 6.12.0 | Shiboken bindings |
| Qt native PE version | 6.12.0.0 | Recorded in the runtime provenance review |

## Expected bundled Qt files and third-party mapping

| Bundled file/group | Source package | Third-party notice coverage |
| --- | --- | --- |
| `Qt6Core.dll`, `QtCore.pyd` | PySide6_Essentials | `qtcore-*` attributions (PCRE2, zlib, double-conversion, TinyCBOR, Unicode data, Tika mimetypes, hash/easing/expected components) |
| `Qt6Gui.dll`, `QtGui.pyd` | PySide6_Essentials | `qtgui-*` attributions (FreeType, HarfBuzz, libjpeg-turbo, libpng, pixman, MD4C, ICC profile, AGLFN, emoji-segmenter, Wintab, OpenGL headers, D3D12/Vulkan components, and others) |
| `Qt6Widgets.dll`, `QtWidgets.pyd` | PySide6_Essentials | No third-party entries in Qt's official 6.12 list for Qt Widgets |
| `Qt6Network.dll`, `QtNetwork.pyd` | PySide6_Essentials | `qtnetwork-psl-data.txt` (MPL-2.0), `qtnetwork-libpsl.txt` (BSD-3-Clause); see `MPL-2.0-SOURCE-STATEMENT.md` |
| `Qt6Pdf.dll`, `QtPdf.pyd` | PySide6_Pdf | `qtpdf-*` attributions (PDFium, Chromium, ICU, FreeType, libjpeg-turbo, libpng, zlib, Abseil, fast_float) |
| `Qt6PdfWidgets.dll`, `QtPdfWidgets.pyd` | PySide6_Pdf | No third-party entries in Qt's official 6.12 list for Qt PDF Widgets |
| `Qt6Svg.dll`, `QtSvg.pyd` | PySide6_Essentials | No third-party entries in Qt's official 6.12 list for Qt SVG |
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

## Action at build time

1. After the isolated build, compare the executable's actual Qt binaries/plugins (from `bundled-resources.json` or verifier inspection) with this table.
2. Add any Qt file or third-party component not covered above, and record the result in the F-08 artifact inspection.
3. If a Qt Online Installer 6.12.0 kit or configured source build is used later, copy its `sbom/` files into this folder as provenance and resolve the Qt PDF and Qt PDF libpng version caveats.
