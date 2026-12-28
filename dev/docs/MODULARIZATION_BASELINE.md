# URV Modularization Baseline (MOD-0)

Date: 2026-12-28
Branch: `mod-0-baseline`
Baseline commit: `3de0b1f` (Beta 0.4.1). The source code is the same as `4f81f07` except for version strings.
No production code was moved or changed in this step.

## Environment

- Windows x64, CPython 3.15.2.
- Local environment: `dev/.venv`, created from `dev/requirements-win.lock` with hash checks.
- Commands run from `dev/`.

## Baseline measurements for `desktop_app.py`

These replace the 2026-12-27 snapshot figures in `DESKTOP_APP_ARCHITECTURE_INVENTORY.md` for this baseline.

| Measure | Value |
| --- | ---: |
| File size (Git blob, LF) | 1,001,205 bytes |
| Physical lines | 20,492 |
| Top-level classes | 71 |
| Module-level functions | 34 |
| Top-level import statements | 102 |
| Distinct imported top-level roots | 113 (88 local project modules) |
| `EctdWindow` | 12,491 lines, 400 methods |
| `DocumentViewerPane` | 2,681 lines, 102 methods |

## Compatibility contract

The guard test is [`dev/test_modularization_contracts.py`](../test_modularization_contracts.py). It checks two rules:

1. All 76 names in `DESKTOP_APP_CONTRACT_NAMES` stay available from `desktop_app`. Tests and production modules read these names from `desktop_app`, including `mock.patch("desktop_app....")` targets. Moved names must stay re-exported from `desktop_app` until callers are migrated in a separate change.
2. No new production module imports `desktop_app`. Existing production importers at this baseline are `published_output_ui.py`, `record_link_ui.py`, `release_smoke.py`, `snapshot_startup.py` and `workspace_snapshot.py`. Do not add to this list. New modules must use their own helpers or accept values and callbacks.

Other contract rules for later steps:

- Keep every QSettings key, cache format, worker flag and worker start-up path unchanged.
- Do not change behavior in a move commit. Move code and update imports only.
- One area per branch. Run `validate_code.py` and the tests for the moved area after each step.
- Do not move the areas deferred in the modularization plan until a later review.

## Validation at baseline

- `.venv/Scripts/python.exe -B validate_code.py`: **PASS** (195 files syntax, 0 undefined names, 116 modules imported, 0 failures).
- `test_modularization_contracts`: **2 tests OK**.
- Baseline targeted regression (each module run separately with Qt offscreen, `python -B -m unittest -q`):

| Module | Tests | Result |
| --- | ---: | --- |
| `test_indexed_pdf_inspection` | 29 | OK |
| `test_indexed_estar_chronology` | 12 | OK |
| `test_pdf_diagnostics_r823` | 24 | OK |
| `test_document_viewer_dock` | 46 | OK |
| `test_progressive_loading` | 8 | OK |
| `test_progressive_startup` | 17 | OK |
| `test_release_build` | 26 | OK (3 skipped: build tools not installed) |

Total: **162 tests, 0 failures, 3 skipped**.
