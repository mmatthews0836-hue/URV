# macOS development build

For an internal tester, see the [macOS tester guide](MACOS_BETA_TESTER_GUIDE.md).

This is a development-only workflow, not an approved, signed, notarized or
commercial release. PyInstaller may ad-hoc sign native code. Run it on macOS
14 or later with 64-bit CPython 3.15 and the target architecture (arm64 or
x86_64). Install Xcode command-line tools if needed. Build and test each
architecture separately; a universal build is not established.

## Temporary prototype-only licensing exception

The pinned macOS wheels for `PySide6_Essentials`, `PySide6_Pdf` and
`shiboken6` do not contain license files. For this internal macOS development
build only, the inventory verifier temporarily bypasses the requirement that
each of those three packages have a bundled license entry. The applicable Qt
licensing materials have not yet been selected, and the build emits a warning.
This exception does not apply to Windows or any production/release workflow.

The spec still collects available license files and rejects missing declared
license files, unsafe paths and duplicate destinations. License inventory
checks for all other packages, dependency hashes, resource checks, native
component checks and bundle validation remain in force. No licensing notices
or attribution requirements are changed.

**Blocker: Complete Qt licensing validation before any public distribution.**
The resulting app is for non-distributed internal evaluation only.

## First-build checklist

1. Copy the complete `dev` project to a Mac with macOS 14 or later. Use
   synthetic or otherwise approved test data, not real regulatory records.
2. Install 64-bit CPython 3.15 for the Mac's architecture and verify it:

   ```sh
   python3.15 -c 'import platform, sys; print(sys.version); print(platform.machine())'
   ```

3. From the copied `dev` directory, attempt the build with an unused output
   directory. Internet access is needed to install the hash-locked wheels:

```sh
python3.15 packaging/build_macos.py --output-root "$HOME/URV-builds/candidate-001"
```

The script creates an isolated environment, installs locked binary wheels with
hash checks, runs pip check, bundles the required resources and licenses, and
verifies an inventory and app layout. It refuses to overwrite an existing
candidate. The output is `dist/URV.app` under the selected output root. A
successful build does not prove runtime security or release readiness. Save
any error and use a new output directory for each subsequent attempt.

4. After the build succeeds, launch the app and confirm that the splash screen
   and main window appear:

   ```sh
   open "$HOME/URV-builds/candidate-001/dist/URV.app"
   ```

5. Close the app and run the packaged synthetic smoke test with a new report
   path:

   ```sh
   "$HOME/URV-builds/candidate-001/dist/URV.app/Contents/MacOS/URV" \
     --release-smoke "$HOME/URV-builds/candidate-001/smoke.json"
   ```

   Inspect `smoke.json` for individual results. The smoke test does not
   substitute for normal startup or manual navigation.
6. With synthetic records, open an eCTD folder, navigate its tree, search for
   known text, and view a PDF and a DOCX document. Close and reopen the app.
   Record failures, the macOS version and architecture. Review diagnostics for
   sensitive paths before sharing them.

## Required validation on a Mac

Before beta use, run the session, restore, user-data, security and packaging
tests on the target Mac, then run `--release-smoke` against the packaged
executable using a new, disposable output path and synthetic inputs. Exercise
all workers and verify their CPU and memory restrictions are actually enforced.
The existing POSIX address-space limit may be rejected or behave differently on
macOS; do not disable it to make the smoke test pass. Until equivalent enforced
limits are demonstrated, affected worker features remain a beta blocker.
Test Finder reveal, file opening, Qt settings after restart, case-sensitive
volumes, crash recovery, and a clean user account. Keep real regulatory files
out of development smoke tests.

## Storage and migration

New stores use `~/Library/Application Support/URV`; an existing
`~/.local/share/URV` store continues in place. An empty new directory or one
containing only the worker `Temporary` directory is not treated as a store.
If both stores exist, startup fails
without choosing or moving either. Back up both and resolve the conflict
offline before starting URV. The native `QSettings("eCTD Viewer", "eCTD Viewer")`
domain is unchanged; Qt normally backs it with
`~/Library/Preferences/com.ectd-viewer.eCTD Viewer.plist`. Verify the actual
location using Qt on the target system. Windows registry data is not imported.
Viewer bookmark outlines remain in source documents; saved panel preferences
use QSettings and user-store settings. Chronology caches use Qt's generic cache
location under `~/Library/Caches/URV`. Link databases remain in the
user-selected project folder. Private worker temporary folders use
`~/Library/Application Support/URV/Temporary`; other temporary files use the
system temporary directory. URV does not create a persistent log file.
