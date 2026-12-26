"""Local file boundaries shared by parsers, navigation, and exports."""

import os
import sys
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
import tempfile
from typing import Iterable
from urllib.parse import unquote, urlsplit


def local_path(path: Path) -> Path:
    """Resolve local reparse points without first following a network target."""
    candidate = Path(os.path.abspath(path))
    for _ in range(40):
        windows = PureWindowsPath(str(candidate))
        if str(candidate).startswith(("\\\\", "//")) or windows.drive.startswith("\\\\"):
            raise ValueError("Network and device paths are not permitted.")
        changed = False
        parts = candidate.parts
        current = Path(parts[0])
        for index, part in enumerate(parts[1:], 1):
            current /= part
            if current.is_symlink() or os.path.isjunction(current):
                target = Path(os.readlink(current))
                if str(target).startswith(("\\\\?\\", "\\??\\")):
                    text = str(target)
                    if text.casefold().startswith("\\\\?\\unc\\"):
                        raise ValueError("Network links are not permitted.")
                    target = Path(text[4:])
                candidate = Path(os.path.abspath(
                    (target if target.is_absolute() else current.parent / target).joinpath(*parts[index + 1:])
                ))
                changed = True
                break
        if not changed:
            return candidate
    raise ValueError("Too many filesystem links.")


def relative_reference(base: Path, href: str, root: Path) -> Path:
    decoded = unquote(href.strip()).replace("\\", "/")
    parsed = urlsplit(decoded)
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
            or not parsed.path or parsed.path.startswith("/")
            or PureWindowsPath(parsed.path).drive):
        raise ValueError("Only relative local file references are permitted.")
    boundary = local_path(root)
    target = local_path(base / parsed.path)
    if not target.is_relative_to(boundary):
        raise ValueError("Document path resolves outside the application folder.")
    return target


def export_destination(path: Path, protected_roots: Iterable[Path] = ()) -> Path:
    destination = local_path(path)
    if any(destination.is_relative_to(local_path(root)) for root in protected_roots):
        raise ValueError("Exports must be saved outside loaded repository content.")
    return destination


@contextmanager
def atomic_export(path: Path, protected_roots: Iterable[Path] = ()):
    roots = tuple(protected_roots)
    destination = export_destination(path, roots)
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".urv-report-", suffix=".tmp", dir=destination.parent, delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
    except OSError as error:
        raise OSError(
            "Unable to create a temporary export in {}. Check folder permissions and free space: {}".format(
                destination.parent, error)
        ) from error
    try:
        yield temporary_path
        export_destination(destination, roots + tuple(protected_roots))
        try:
            os.replace(temporary_path, destination)
        except OSError as error:
            raise OSError(
                "Unable to save {}. Check folder permissions, free space and whether the file is open: {}".format(
                    destination, error)
            ) from error
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def private_temporary_directory(prefix: str, protected_roots: Iterable[Path] = ()):
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            raise OSError("LOCALAPPDATA is not configured. Contact your administrator to restore a writable user profile.")
        parent = Path(base)
    elif sys.platform == "darwin":
        parent = Path.home() / "Library" / "Application Support"
    else:
        parent = Path.home() / ".local" / "share"
    parent = export_destination(parent / "URV" / "Temporary", protected_roots)
    try:
        parent.mkdir(parents=True, exist_ok=True)
        return tempfile.TemporaryDirectory(prefix=prefix, dir=parent)
    except OSError as error:
        raise OSError(
            "Unable to create URV temporary files in {}. Check folder permissions and free space: {}".format(
                parent, error)
        ) from error
