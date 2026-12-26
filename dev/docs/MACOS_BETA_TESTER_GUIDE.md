# URV macOS internal tester guide

This guide is for the first **internal, non-distributed** macOS prototype.
It is not a production release. Licensing review is required before public
distribution. Do not send the app or source outside your approved internal
testing process.

Use only synthetic test records supplied for this evaluation. Do not use real
regulatory records. The app has not yet been built or tested on a Mac.

## What you need

- A Mac running macOS 14 or later, with an Apple silicon or Intel processor.
- Internet access and sufficient free disk space; 5 GB is a suggested starting
  point, not a measured requirement.
- The complete URV project and a synthetic eCTD test folder containing a PDF,
  a DOCX, and text you can search for. Ask the URV team for these materials.
- A default macOS application for opening the test PDF or DOCX externally.

The first build may take **15-45 minutes**, depending on download speed and
the Mac. This is an estimate; there is no measured macOS build time yet.

## 1. Install Python

1. Visit [Python 3.15 downloads](https://www.python.org/downloads/latest/python3.15/).
2. Under **Files**, download and run the **macOS installer**. Follow its
   prompts. Use the standard CPython 3.15 installation, not a free-threaded
   interpreter.
3. Open a new Terminal window: press Command-Space, type `Terminal`, and press
   Return.
4. Paste this command and press Return:

   ```sh
   python3.15 -c 'import platform, struct, sys; print(sys.version); print(platform.python_implementation(), platform.machine(), str(struct.calcsize("P") * 8) + "-bit")'
   ```

   **Expected:** Python 3.15, `CPython`, `64-bit`, and either `arm64` or
   `x86_64`. If `python3.15` is not found, open a new Terminal window after
   installation. If it is still not found, stop and contact the URV team.

## 2. Put the project in place

1. In Finder, open your home folder with Shift-Command-H.
2. Copy the complete URV project into a folder named `URV` there. Do not merge
   it into an unrelated existing folder. The project must contain a `dev`
   folder.
3. In Terminal, run:

   ```sh
   cd "$HOME/URV/dev"
   ```

   If Terminal reports that the folder does not exist, stop and ask the URV
   team to help locate the copied project. Do not run the remaining commands
   from a different directory.

## 3. Build the prototype

Keep the same Terminal window open for the remaining commands. Paste this
entire block:

```sh
set -o pipefail
mkdir -p "$HOME/URV-builds"
BUILD_ROOT="$HOME/URV-builds/candidate-$(date +%Y%m%d-%H%M%S)-$$"
LOG_FILE="$(mktemp "$HOME/URV-builds/build-XXXXXX.log")"
echo "Build folder: $BUILD_ROOT"
echo "Build log: $LOG_FILE"
if python3.15 packaging/build_macos.py --output-root "$BUILD_ROOT" 2>&1 | tee "$LOG_FILE"; then
    echo "BUILD SUCCEEDED: $BUILD_ROOT/dist/URV.app"
else
    echo "BUILD FAILED. Stop and share the error with the URV team."
fi
```

The build downloads the pinned dependencies, checks their hashes and builds
the app. A prominent **INTERNAL macOS PROTOTYPE ONLY - DO NOT DISTRIBUTE**
licensing warning is expected; it does not mean licensing has been approved.
The build is successful only if it finishes with `BUILD SUCCEEDED` and reports
the development-only bundle path. Do not use an app left behind after a failed
build.

Expected files, under the printed build folder:

- `dist/URV.app`: the prototype app.
- `build/macos-development/components.json`: installed build components.
- `build/macos-development/architecture.txt`: build architecture.
- `build/macos-development/bundled-resources.json`: bundle inventory.
- The separately printed build log records Terminal output.

If you retry, run the block again to choose a new build folder. Do not remove
or overwrite an earlier candidate.

## 4. Launch and test the app

Only continue after a successful build. In the same Terminal window, run:

```sh
open "$BUILD_ROOT/dist/URV.app"
```

**Expected:** a URV splash screen, a beta welcome notice, and then the main
window after you acknowledge the notice. If macOS blocks the app, stop and
report the exact message. Do not change Mac security settings to bypass it.
No macOS screenshots are available yet; these milestones are based on the
application's startup code.

Using the synthetic test folder:

- [ ] Open the eCTD folder and confirm records appear.
- [ ] Expand and collapse the record tree and select a record.
- [ ] Edit a record's date and display name, then switch between Chronology View
      and Current View. Confirm the edits remain visible without a source rescan.
- [ ] In Current View, confirm files with an identifiable originating sequence
      show their effective name followed by `(SN 0003)` (using the actual SN,
      including leading zeros). Verify no suffix is added in Chronology View or
      for files without an identifiable SN, and repeated switches/Refresh do not
      duplicate suffixes or change stored titles/source files.
- [ ] Add or rename a disposable synthetic source file outside URV, then use
      **Refresh** on its application and confirm the change appears. Metadata
      edits and view switches reuse loaded data; they do not detect external
      source changes.
- [ ] Search for the supplied known text and confirm the expected result.
- [ ] Create two synthetic products and use **Associate Existing Application...**
      to associate the same loaded application with both. Confirm each product
      shows it once, in chronological order, in Chronology View and Current View.
- [ ] Correct a shared date/title under one product and verify the other product
      updates while the products' names and notes remain independent.
- [ ] Remove one association, then close and reopen URV. Confirm the other
      association and corrections survive, and original source bytes are unchanged.
- [ ] Open a PDF and confirm its pages display.
- [ ] Open a DOCX and confirm its content displays.
- [ ] Select an existing local test file in the viewer, choose
      **Actions > Open in Default Application**, and confirm the warning.
      Verify it opens in the Mac's default app. External apps can edit the
      original file, so use only a disposable synthetic copy.
- [ ] Close and reopen URV.

### Standalone published sequence review

- [ ] With no application loaded, select **Tools > eCTD Published Output Check**
      and choose a synthetic US FDA eCTD 3.2.2 sequence folder (for example `0003`),
      not its application folder. Confirm progress and Cancel Analysis remain usable.
- [ ] Select a loaded eCTD sequence and use **Record Details > Actions >
      eCTD Published Output Check**. Confirm analysis starts for that sequence
      without another folder picker, including under each product sharing the
      application. Check both Chronology View and Current View wherever a
      sequence-level record is selectable; the action does not add sequence rows
      to Current View.
- [ ] Confirm this action is absent on documents, ordinary/module/section folders,
      and non-eCTD records. For unsupported versions or a sequence whose loaded
      metadata does not identify US FDA scope, confirm a limitation message
      appears without launching analysis. Selecting records must not rescan sources.
- [ ] Confirm the seven sections: Submission Overview, Extracted Application
      Metadata, Metadata Consistency Checks, Cover Letter Check, FDA Submission
      Form Check, Signature Assessment, and Warnings and Items Requiring Review.
      Check original values, leading-zero SN, XML sources/locations, missing values,
      conflicting metadata, and multiple candidate documents.
- [ ] Select a metadata/candidate row and **Open Selected Source for Review**.
      Confirm the existing read-only preview opens without importing an application.
      Verify candidate identity, form applicability, and signatures manually.
      **Apparently Signed** is not cryptographic or regulatory verification;
      blank digital fields do not rule out wet ink. Scanned/dynamic forms need
      manual review, and dynamic XFA requires an approved viewer on a separate copy.
- [ ] Try a missing index, malformed/missing regional XML, non-US input, and eCTD
      4.0 input. Confirm explicit errors or incomplete/review-required findings,
      never a formal compliance claim. Cancel another analysis and confirm no
      partial report remains.
- [ ] Compare all source bytes and folder contents before/after analysis, preview,
      and cancellation. Confirm no source changes, analysis files, workspace
      imports, or unexpected scans of sibling sequences. Existing metadata edits,
      Chronology/Current View switching, and explicit Refresh must remain unchanged.

Record which steps pass or fail. A working launch does not prove that the
background workers' security limits are enforced on macOS; that remains a
separate blocker for broader beta use.

## 5. Run the synthetic smoke test

Close URV first. In the same Terminal window, run:

```sh
if "$BUILD_ROOT/dist/URV.app/Contents/MacOS/URV" --release-smoke "$BUILD_ROOT/smoke.json"; then
    echo "SMOKE TEST PASSED"
else
    echo "SMOKE TEST FAILED; report the results."
fi
if [ -f "$BUILD_ROOT/smoke.json" ]; then
    cat "$BUILD_ROOT/smoke.json"
else
    echo "No smoke report was created."
fi
```

The test uses generated sample files. A successful report has `"passed": true`
and individual checks marked `"status": "pass"`. This test does not replace
the normal launch or manual checklist. It refuses to overwrite an existing
`smoke.json`; use a new candidate for another run.

## Troubleshooting, in order

1. **Python or folder not found:** repeat steps 1 and 2, using a new Terminal
   window if needed. Confirm the printed Python version and project location.
2. **Build fails:** check internet connectivity and free space. Save the build
   log and exact error; retry only with a new candidate. Do not change package
   versions, hashes, license checks or other validation to make it pass.
3. **App does not launch:** record the macOS message and whether the splash
   screen appeared. Do not bypass macOS security controls or delete URV settings.
4. **Records, search or viewing fail:** note the first failing checklist step,
   the visible error, and whether other steps work. Use only synthetic inputs.
5. **Smoke test fails or produces no report:** record its message and retain
   `smoke.json` if one was created. Stop and contact the URV team.

Do not disable worker limits, recovery, locks, session checks or other
safeguards. If the Mac reports conflicting URV data locations, stop and ask
the URV team for help; do not delete or merge the folders.

## What to send back

Through an approved internal channel, send:

1. macOS version, Mac processor type, and the Python version and architecture
   printed in step 1.
2. Whether the build succeeded, the first failing step, and the exact error.
3. Checklist results, plus the smoke report if created.
4. The build log and a screenshot of the error or milestone, if useful.

Review the log, report and screenshots before sharing: they may contain local
usernames, paths or other sensitive information. Remove sensitive details and
do not send source records, credentials, or real regulatory data.
