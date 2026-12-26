# URV Alpha 0.2 — Draft Release Notes

**Draft for evaluation; not a release approval.** These notes describe current
source functionality. An Alpha 0.2 executable must be built and qualified
separately before distribution.

## Highlights

- **User Data Platform:** Local stores, identity tracking, migration and
  diagnostics for selected user settings and review data.
- **Notes and review annotations:** Local notes, statuses, hidden records and
  metadata overrides support reviewer workflows without changing source files.
- **Local records and registrations:** Locally created products and
  applications, along with references to linked source files and folders.
- **Record linking:** User-created links between records and supported document
  locations, stored in a separate local project.
- **Identity registry:** UUIDs and explicit source-key aliases for selected
  products, applications and link endpoints. Moving content does not
  automatically reattach all notes or links.
- **Backup and restore foundation:** Snapshot, transaction and recovery
  primitives are present. A complete user-facing backup and restore workflow
  is not yet available; snapshots exclude link projects and other user data.
- **Licensing framework:** Local Free and Professional feature checks with a
  testing-only tier selector. Licensing is simulated, not a commercial
  activation system.
- **Performance metrics:** Local session metrics and privacy-conscious numeric
  exports for selected operations.
- **Reporting and chronology:** Regulatory and user-data reports, chronology
  improvements and support for multiple eCTD sources under a product.
- **Viewer enhancements:** Read-only PDF, DOCX, Excel, image and text previews,
  subject to format and size limits. PowerPoint files can be listed and opened
  externally; in-app PowerPoint viewing is not implemented.

## Evaluation limitations

- Search coverage varies by format; scanned PDF images, spreadsheet cells and
  PowerPoint content are not fully searchable.
- Local user data and derived caches are not encrypted by URV. External
  applications can modify files opened outside URV.
- An executable build, release verification, policy acceptance and clean-machine
  testing are still required. Historical Alpha builds do not acquire these
  changes.
- See [Known Limitations](KNOWN_LIMITATIONS.md) and
  [Release Build](RELEASE_BUILD.md) before distributing an evaluation build.
