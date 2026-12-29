# Building URV and rebuilding or relinking with modified Qt/PySide6/shiboken6

This file is part of the F-01 Qt compliance package. It documents how a recipient can rebuild URV from source with a modified Qt, PySide6, or shiboken6 build. The Windows release is a one-file PyInstaller executable; it does not support replacing Qt DLLs inside an already-built URV.exe. The practical replacement method is to rebuild URV with the modified libraries and repackage it. This is a technical procedure, not legal advice; counsel review of the final LGPLv3 mechanism remains open (D-3).

## Prerequisites

- Windows x64 and CPython 3.15 x64 (tested with 3.15.2).
- Git and access to https://github.com/mmatthews0836-hue/URV.
- The URV source at the release commit: `git clone https://github.com/mmatthews0836-hue/URV.git` and check out the release commit or tag.
- For a modified Qt/PySide6 build: the corresponding source identified in `SOURCE-OFFER.md` and a working Qt/PySide6 build environment. Follow the official Qt and PySide6 build instructions for those exact versions; obtain source through the written offer or the upstream links in `SOURCE-OFFER.md`.

## Rebuild and relink procedure

Run these commands from the `dev` folder unless stated otherwise.

1. Get the URV source and exact release commit:

   ```bat
   git clone https://github.com/mmatthews0836-hue/URV.git
   cd URV\dev
   git checkout <release-commit>
   ```

2. Build or modify Qt/PySide6/shiboken6 from the corresponding source. Keep the exact component versions recorded in `ThirdPartyLicenses\Qt\SOURCE-OFFER.md`. If only Qt binaries are changed, keep the Python package versions (PySide6_Essentials 6.12.0, PySide6_Pdf 6.12.0.140, shiboken6 6.12.0) so the lock and notices remain meaningful. If versions change, update the lock files and notices before distributing.

3. Create an isolated build environment and install the locked runtime and build inputs:

   ```bat
   py -3.15 -m venv .venv-relink
   .venv-relink\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-build-win.lock
   .venv-relink\Scripts\python.exe -m pip check
   ```

4. Replace the Qt/PySide6/shiboken6 files in the isolated environment with your rebuilt files:

   - Installed package roots are `.venv-relink\Lib\site-packages\PySide6` and `.venv-relink\Lib\site-packages\shiboken6`.
   - Replace the `Qt6*.dll`, `pyside6*.pyd/.dll`, `shiboken6*.pyd/.dll`, plugins, translations, and `opengl32sw.dll` files with your rebuilt versions. Keep the package layout that PySide6 expects.
   - If you built Python wheels instead, install them into `.venv-relink` with `pip install --force-reinstall --no-deps <wheel files>` and confirm `pip check` still passes.
   - Keep the package metadata versions unchanged unless you also update the lock files and notices.

5. Validate and rebuild the executable with PyInstaller using the repository spec:

   ```bat
   .venv-relink\Scripts\python.exe -B validate_code.py
   .venv-relink\Scripts\python.exe -m PyInstaller --clean --noconfirm --distpath dist-relink --workpath build-relink-pyinstaller urv.spec
   ```

6. Verify the rebuilt executable and assemble and verify its recipient notices:

   ```bat
   .venv-relink\Scripts\python.exe packaging\build_release.py --verify-executable dist-relink\URV.exe
   .venv-relink\Scripts\python.exe -B packaging\notice_package.py --assemble dist-relink\THIRD-PARTY-NOTICES
   .venv-relink\Scripts\python.exe -B packaging\notice_package.py --verify dist-relink\THIRD-PARTY-NOTICES
   ```

7. Sign and timestamp `dist-relink\URV.exe` if you distribute it, and recompute the SHA-256 hash and signature-status metadata. Run the packaged smoke and clean-machine checks in `docs/RELEASE_BUILD.md`. Update the notices under `ThirdPartyLicenses\Qt\` and `SOURCE-OFFER.md` if your Qt or PySide6 build changes files, components, or versions.

## Notes and limits

- The standard `build_release.py` and `build_release.bat` pipeline installs the hash-locked original wheels into a fresh isolated environment. To use modified Qt binaries, use the direct isolated environment and PyInstaller steps above, or rebuild matching wheels and update the hash-locked inputs and notices before using the standard pipeline.
- Do not try to replace DLLs inside an already-built one-file `URV.exe`. The executable extracts libraries to a temporary folder at runtime. Rebuild and repackage as above.
- A modified-Qt rebuild was not executed during the 2026-12-29 F-01 source-side preparation because no modified Qt build is part of the current source inventory. Candidate-001 used the original locked wheels. Verify this procedure during the next release build (F-08) and record the result.
- This file is not a legal conclusion. Counsel review of the LGPLv3 mechanism and installation-information question (D-3) remains open.
