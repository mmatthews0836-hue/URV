# URV — Universal Regulatory Viewer

URV is a Windows desktop application for navigating and reviewing regulatory submission content (eCTD and non-eCTD folders, PDFs, Define-XML, Study Tagging Files, ICH E2B(R3) safety reports, DOCX and email files).

It is a local review and navigation tool. It is not a formal eCTD validator and does not author or modify submissions.

## Repository layout

- `dev/` — application source (`desktop_app.py` is the entry point), tests (`test_*.py`), packaging scripts, and project documentation in `dev/docs/`.
- `dev/docs/PROJECT_OVERVIEW.md` — start here. It links to `ARCHITECTURE.md`, `CURRENT_STATE.md` and `SESSION_HANDOFF.md`.
- `dev/docs/RELEASE_BUILD.md` — how to build the Windows executable.

## Test data

Mock submissions, mock DMS servers and reference documents are not stored in this repository. Tests find them through `dev/mock_paths.py`, which defaults to the OneDrive folders and accepts the environment variables `URV_MOCKS_DIR`, `URV_MOCK_SUBMISSIONS_DIR` and `URV_REFERENCE_MATERIALS_DIR`.

## Requirements

- Windows x64
- CPython 3.15 (tested with 3.15.2)
- Runtime packages: `dev/requirements.txt` (pinned locks: `dev/requirements-win.lock`, `dev/requirements-build-win.lock`)
- The UI is built with PySide6. PDF handling uses pypdfium2, pypdf and mtdxpdf.

## Run from source

```
cd dev
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe desktop_app.py
```

## Tests

Run the fast read-only pre-test validation from `dev/` before targeted tests:

```
cd dev
.venv\Scripts\python.exe -B validate_code.py
```

It checks Python syntax, undefined names (Pyflakes), and production-module imports with Qt offscreen. It prints file names, line numbers and error details, and exits nonzero on new failures. Known unresolved findings are listed in `dev/validation_baseline.json`; use `--strict` to fail on those known findings too, or `--json` for machine-readable output.

To run validation and then targeted tests in one command:

```
.venv\Scripts\python.exe -B run_tests.py test_reports test_ectd_v4 test_dms_connector
```

Or run the unit tests directly after validation:

```
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\python.exe -B -m unittest -q test_reports test_ectd_v4 test_dms_connector
```

Some tests need the external mock and reference data described above. Tests that need it skip or fail when the folders are missing.

`validate_code.py` needs Pyflakes (pinned in `dev/requirements.txt`). Pyflakes is a development/build check only; it is not bundled in the application.

## Build the Windows release

Use `dev\build_release.bat` (or `dev\build_release.ps1`) with the locked environment. The build runs `validate_code.py` before PyInstaller. See `dev/docs/RELEASE_BUILD.md` for details and the signing requirements.

## Licence

No licence file is currently included in this repository. Add one before sharing or distributing the code.
