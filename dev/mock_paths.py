"""Locate the mock data folders kept outside the source tree.

The test data lives in OneDrive:

    C:\\Users\\mmatt\\OneDrive\\Mock stuff\\Mock submissions
    C:\\Users\\mmatt\\OneDrive\\Mock stuff\\URV_Mocks
    C:\\Users\\mmatt\\OneDrive\\URV docs\\Reference materials

Set URV_MOCKS_DIR, URV_MOCK_SUBMISSIONS_DIR or URV_REFERENCE_MATERIALS_DIR
to use another location.
"""

import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent
_DEFAULT_ROOT = Path.home() / "OneDrive" / "Mock stuff"


def _resolve(env_name, default_path, legacy_path):
    candidates = []
    override = os.environ.get(env_name)
    if override:
        candidates.append(Path(override).expanduser())
    candidates.append(default_path)
    if legacy_path is not None:
        candidates.append(legacy_path)
    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve()
    return candidates[0].resolve()


URV_MOCKS = _resolve(
    "URV_MOCKS_DIR", _DEFAULT_ROOT / "URV_Mocks", _REPO_ROOT.parent / "URV_Mocks")
MOCK_SUBMISSIONS = _resolve(
    "URV_MOCK_SUBMISSIONS_DIR", _DEFAULT_ROOT / "Mock submissions",
    _REPO_ROOT.parent / "Mock submissions")
REFERENCE_MATERIALS = _resolve(
    "URV_REFERENCE_MATERIALS_DIR",
    Path.home() / "OneDrive" / "URV docs" / "Reference materials",
    _REPO_ROOT / "Reference materials")
