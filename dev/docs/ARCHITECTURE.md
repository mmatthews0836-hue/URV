# Architecture

## Repository layout

The application is a flat Python project at the repository root; it does not currently have a `src/` package.

- `desktop_app.py` — main PySide6 UI, application orchestration, workers, navigation, document viewer integration, and dialogs. It re-exports moved helper and contract names during the incremental modularization.
- `navigator_display.py`, `identity_keys.py`, `task_contracts.py` — pure navigator/application display and tooltip formatters, stable identity-key helpers, and data/signal contract classes shared by desktop tasks. These modules do not import `desktop_app`.
- `startup.py`, `ui_zoom.py` — startup settings validation, recovery choice, runtime resource checks and session release, plus the saved UI zoom and skin preferences and application-wide `UiZoomController`. `main`, `_run_gui`, `StartupSplash` and the settings recovery loop stay in `desktop_app.py`; these modules do not import `desktop_app`.
- `skins.py` — pure UI skin registry (`Classic`, `Light`, `Dark`) with window fonts, tokenized main-window and splash stylesheets, and lookup with Classic fallback. To add a skin, add one `Skin` entry to `SKINS`; the selector reads `available_skins()` in order. This module does not import Qt or `desktop_app`.
- `navigator_ui.py` — `ProductNavigatorModel`, `NavigatorHeader`, `NavigatorItemDelegate`, navigator history/occurrence display types and helpers, and the tree payload classes the model checks (`LifecycleTreeItem`, `NonEctdFolder`, `UnavailableWorkspaceApplication`). `EctdWindow` keeps chronology and lifecycle tree building; this module does not import `desktop_app`.
- `application_summary_ui.py`, `hidden_records_ui.py` — application summary and record metadata edit dialogs, and the hidden records management dialog. They take values, stores and callbacks from the caller; stores, override logic, saving and window wiring stay in `desktop_app.py`; these modules do not import `desktop_app`.
- `document_viewer.py` — `DocumentViewerPane`, `SelectablePdfView`, `SeparateDocumentWindow`, `EmptyContentPanel`, the content loading tasks (`DefineTask`, `IcsrTask`, `ZipIndexTask`, `ImageTask`, `ContentReadTask`, `DocxRenderTask`, `ExtractedFormTask`), the document measurement decorators, the plain-text `QLabel`, and `NumericTableItem`. `EctdWindow` keeps tab management, window wiring and callbacks; this module does not import `desktop_app`.
- `application_library_ui.py` — `ApplicationLibraryPanel`, `LibraryScanTask`, `LibraryScanResult`, `LibraryScanDialog`, `ApplicationLibraryEntry`, and the New Application, New Product, Rename Product and Associate Existing Application dialogs. `EctdWindow` passes settings and the identity registry, connects the panel signal, and keeps workspace wiring; this module does not import `desktop_app`.
- `ectd_index.py`, `ectd_v4.py`, `submission_model.py`, `document_lifecycle.py`, `ectd_statistics.py` — version-specific eCTD parsing, shared models, lifecycle projection, and statistics.
- `correspondence.py`, `non_ectd_content.py` — non-eCTD traversal, format/text extraction, classification, metadata, and persisted record overrides.
- `dms_connector.py`, `universal_dms_connector.py`, `dms_integration_ui.py`, `dms_connection_management.py`, `dms_sessions.py`, `dms_sources.py` — generic DMS browsing, user-managed configuration, transient sessions and persistent product references. Standalone mock-validated connectors also remain available.
- `application_identifiers.py` — record-level application identifier candidates, confidence, provenance and conflict detection.
- `non_ectd_folders.py` — per-application linked folder/file settings, export protections and one-time legacy-folder migration.
- `workspace_applications.py` — persistent local registrations for created applications, reconstructed as the shared `SubmissionModel`.
- `node_classification.py`, `node_icons.py` — typed, UI-independent Navigator classification and cached multi-resolution Qt icon rendering.
- The Sequence and Current View navigators display `fda-regional` as United States FDA and omit the FDA administrative wrapper chain and direct `m1-regional` wrapper. The underlying sections, source context, attributes and document records remain in the submission model; other agencies retain their own hierarchy.
- `user_notes_editor.py` — reusable inline read-only/Edit Notes/Save/Cancel widget with an injected persistence callback.
- `study_tagging.py`, `study_ui.py` — bounded STF metadata parsing, backbone references, study/lifecycle projections, threaded structured previews and Study Inventory Report.
- [record_links.py](../record_links.py), [record_link_ui.py](../record_link_ui.py) - immutable record/anchor/link models, versioned SQLite project schema, transactional relationship manager, Qt overlays and linking workflow.
- `define_metadata.py`, `icsr_reader.py`, `xml_source_view.py` — Define-XML parsing/cache, E2B(R3) parsing, and XML source editor.
- `spl_reader.py`, `spl_viewer.py` — read-only SPL detection, structured metadata and narrative model, section navigation, and source preview.
- [xport_reader.py](../xport_reader.py), [dataset_summary.py](../dataset_summary.py), [dataset_ui.py](../dataset_ui.py) - bounded pure-Python XPORT decoding, source-derived dataset context, asynchronous Dataset Summary and lazy read-only table.
- `excel_viewer.py` — background read-only XLSX/XLSM loading, bounded worksheet data and spreadsheet table model.
- `leafy_assistant.py` — optional local rule-based observation model and animated, draggable assistant overlay.
- `application_summary.py`, `application_snapshot.py` — application-level suggestions and submission snapshots for application search.
- `published_output_check.py`, `published_output_ui.py` - standalone **Tools > eCTD Published Output Check**. The analyzer reuses bounded XML parsing and `ectd_index.parse_index_tree` without loading an application or inferring submission dates. Original administrative values retain XML file/element/attribute provenance. A deduplicated inventory follows only references inside the selected four-digit sequence; PDFs are opened once for form identifiers and conservative signature evidence, including existing XFA packet inspection. A cancellable, resource-limited worker returns progress and session-only results through pipes; no analysis files are created in the source folder. The dedicated results/preview dialogs do not modify workspace associations, records, or metadata caches.
- `reports.py`, `report_ui.py`, `report_export.py`, `spreadsheet_safety.py` — UI-independent report records and builder, Qt report dialog, PDF/Excel/CSV export, and spreadsheet-safe text handling.
- `date_display.py` — shared English calendar-date presentation and parsing.
- `file_security.py`, `input_limits.py`, `privacy_logging.py`, `worker_security.py` — local path/export boundaries, bounded document parsing, privacy-safe diagnostics, and child-process resource limits.
- `urv.spec`, `build_release.bat`, `packaging/build_release.py`, `build_release.ps1`, `requirements*-win.lock` — single-file/windowed Windows packaging, isolated dependency-locked builds, resource/component/integrity inventories, and an unsigned-release gate.
- `worker_stdio.py`, `packaging/rthook_worker_stdio.py` — preserve inherited worker IPC pipes in windowed Python before application imports; the main GUI has no console.
- `release_smoke.py` — isolated 15-check synthetic window, viewer, worker and persistence smoke suite invoked by `--release-smoke`; writes a new user-selected JSON report with per-check status, detail and duration.
- `assets/urv.svg`, `assets/urv.ico`, `packaging/generate_icon.py` — original vector/multi-resolution Windows icon and its reproducible generator.
- `print_application.py`, `print_ectd_index.py`, `parse_index.ps1` — command-line/PowerShell inspection utilities.
- `test_*.py` — root-level unittest modules covering search, reports and export, dates, application summary, statistics, XPORT, correspondence, Define-XML, lifecycle, viewer docking, ICSR, non-eCTD content, PDF selection, recovery suites and release validation.
- `Reference materials/`, `Mock submissions/` and `URV_Mocks/` — test data and reference material; not application modules. They live outside the source tree in OneDrive: `Mock submissions/` and `URV_Mocks/` in `C:\Users\mmatt\OneDrive\Mock stuff\`, and `Reference materials/` in `C:\Users\mmatt\OneDrive\URV docs\`. `mock_paths.py` resolves them for the tests; set `URV_MOCKS_DIR`, `URV_MOCK_SUBMISSIONS_DIR` or `URV_REFERENCE_MATERIALS_DIR` to use another location.
- `dist/` — prebuilt distribution artifacts; they are not updated automatically with source edits.
- `Back-ups/` — dated historical source/document copies; do not treat these as the active source of truth.
- `docs/` — project memory and session handoff documents.

Direct dependencies are listed in `requirements.txt`. Windows x64 CPython 3.15 runtime and build locks pin transitive packages and wheel SHA-256 hashes. The tested build interpreter is CPython 3.15.2; the locks are platform-specific. The PyMuPDF/D8 removal and replacement PDF stack (Qt PDF, PDFium, pypdf and mtdxpdf) are validated by source-side recovery tests and R7; packaged-runtime validation remains outstanding.

## DMS connector foundation

The universal connector is integrated with the DMS browser and Regulatory
History navigator. Custom connections are user-managed by default: URV validates
the bounded request grammar and destination, requires HTTPS and user
confirmation, and keeps credentials in memory. URV cannot verify the semantics
of arbitrary endpoints; DMS permissions and least-privilege credentials remain
essential. An injected enterprise policy remains optional and does not fall
back to user-managed authorization. See
[Universal DMS schema and security](./UNIVERSAL_DMS_SCHEMA_AND_SECURITY.md).

The original Phase 1 `DmsConnector` contract is independent of local content loading, the
Navigator, chronology, search and workspace persistence. A future connector
subclasses it and implements authentication, session state, capability
reporting, discovery/search, metadata, version listing and a context-managed
download stream. That original foundation did not include a UI, credential
store or persistent document cache.

Connection and record identity preserve the profile, system, repository,
original document ID and optional original version ID without changing their
case or deriving identity from a filename. Normalized values carry a source
field, missing/source/inferred/confirmed state and optional existing
`DateEvidence`; original metadata remains separately available. Search reports
an opaque cursor and complete/partial/unknown coverage. Capability gates
reject unsupported searches, filters, pagination, version history and
downloads. A versioned download requires exact-version capability and a
matching, verified version identity. A current download without verified
version evidence must not claim a version. Downloads are read in memory with
the existing URV file-size ceiling and a caller-selected lower limit.

Connection configuration requires HTTPS except when loopback-IP HTTP is
explicitly enabled for a mock. Transports must verify TLS, enforce the
configured connect/read timeouts, validate redirects without forwarding
credentials to another origin, and translate vendor/network errors to
`DmsError` without embedding response text or secrets. Credentials are
ephemeral and excluded from their representation. The interface contains no
source modification methods; connectors and their dependencies are trusted
code, not sandboxed by this contract.

The standalone ZenQMS connector uses bearer authentication, version search,
metadata and version history, and bounded in-memory PDF downloads. It preserves
raw version metadata and the provenance of lifecycle timestamps; calendar
dates extracted from them are inferred and unverified, not submission dates.
Search returns versions, with unknown completeness: access-filtered searches
cannot distinguish an inaccessible document from a missing one. Key lookup
can report a permission denial explicitly. Unversioned downloads select the
sole effective version; absent or ambiguous effective versions fail. Explicit
version requests never fall back to another version. Pagination is query-bound,
and the mock's `key_id` filter performs substring matching.

Exact-version downloads are currently verified using ZenQMS mock response
headers. Responses without that evidence are rejected as unsupported; this
is not certification of a real ZenQMS API. The connector does not follow
redirects, persists neither tokens nor downloaded documents, and has been
tested against the local mock rather than a real service. Additional vendors
can implement the common contract without modifying URV's core, provided
their transport, permissions, version evidence and capabilities are handled
explicitly.

The standalone MasterControl connector accepts the API base URL including
`/{tenant}/restapi/v1` and an ephemeral `api_key`. It searches InfoCards via
the read-only POST search endpoint, using zero-based pages and query-bound
cursors. Search text and filters are sent in the request body rather than the
URL. Document identities use the original numeric InfoCard ID; the document
number and revision labels remain separate source values. Revision history and
revision-specific metadata are available, but all version-specific downloads
are explicitly unsupported. Lifecycle dates are source values with unknown
confidence and verification status, not submission dates.

The mock's file endpoint resolves the current revision, including an In Review
revision; the `released-revision` alias does not guarantee Released status.
The response identifies the document number using a mock-specific header but
does not independently identify its revision. Current-file downloads therefore
return an unversioned, unverified identity even when metadata describes a
current revision; metadata and file may also change between requests. A
missing mock identity header is reported as unsupported. These observations
do not certify real MasterControl behavior.

The mock's read-only key can read even restricted InfoCard metadata despite the
README's stronger access claim; file downloads are denied. Search coverage is
reported as unknown. Neither connector follows redirects or persists keys,
tokens or file contents. Both require mock-specific evidence for downloads,
so real-service identity and revision validation remain unresolved. The
contract's boolean exact-version capability cannot express per-revision or
per-document retrieval support, and its search result model does not itself
describe whether a vendor returns documents or versions; consumers must honor
connector semantics.

The existing corrupt-registry window-loading regression previously stalled
with its captured stack in `desktop_app.py`'s `_remember_product_order`; it was
not rerun or changed during Phase 3.

## Security and privacy boundaries

Source-derived eCTD, lifecycle, Define-XML, and PDF file references are validated before filesystem resolution. UNC/device/network reparse targets are rejected; relative references remain inside the applicable application/content root. Library discovery and optional traversal prune unsafe or out-of-root links. Selected network repositories are not supported under this local-only policy.

The Regulatory Submissions and summary export paths receive loaded application roots and all saved optional roots, including disabled ones. A fresh, thread-local QSettings read checks for invalid folder lists or pending recovery before temporary creation and again before replacement; either condition blocks exports globally. Summary workspaces use the same check. `atomic_export` replaces the destination instead of modifying an existing inode, protecting source bytes behind external hard links. Path checks are not a substitute for OS read-only permissions against concurrent filesystem or settings changes.

Created application locations and individually linked files are also checked from persistent settings, even when not loaded. Invalid registrations or linked-file lists block exports rather than silently dropping protection. A linked file grants access to that file, not its entire parent folder; link a folder to include its other content.

XML parsing uses defusedxml with entities/external entity references disabled and streaming structural/byte limits. Ordinary external DTD declarations are accepted without retrieving the DTD. Limits reject content explicitly rather than silently truncate: 64 MiB text/XML/DOCX parts, 512 MiB files, XML depth 128 and 500,000 elements, and 10,000 PDF pages.

Search and summary subprocesses have a 120-second parent-owned deadline and, on Windows, a Job Object limiting each worker to 1 GiB and 60 seconds of CPU. The parent kills only its own expired worker and reports failure normally. These are resource controls, not security sandboxes; native PDF rendering and some extraction still occur in the UI process/threads.

Source-derived labels/messages use plain text; generated rich views escape their values, and metadata tooltips escape markup. Application logs retain severity/logger/function/line, not source values, filesystem paths, or exception text/tracebacks. Contextual application failures remain visible to users.

Default persistent state is the local user-data store under `%LOCALAPPDATA%\URV` plus local QSettings (Windows `HKCU\Software\eCTD Viewer\eCTD Viewer`) for legacy data and mirrors. Notes, overrides, and settings are not written into source content. Summary JSON uses private directories under `%LOCALAPPDATA%\URV\Temporary` (`freectd-summary-*`), normally removed at completion/close; crash residue can contain derived information. Historical health-check crash residue may also remain untouched. The location is checked against every protected source root before creating any directory; overlapping source/application-data layouts fail explicitly. Exports intentionally write user-selected, permitted destinations. Settings, notes, temporary files, and exports are not encrypted by URV.

### Workspace restore and removal

`workspace/session` stores the loaded top-level product/application paths, selected application and expanded product/application nodes at normal shutdown. It also retains local identity details for unregistered applications without eCTD sequences. Registered product identities and their eCTD links remain in `workspace/applications`; per-application Other, eSTAR, planning and individual-file links remain in `non_ectd_folders`. Display preferences are saved separately as they change. On startup the saved paths are restored directly without relying on discovery; registered products use their saved identities and eCTD applications are reloaded from their sources. With no saved session, existing registrations are loaded once for compatibility. Missing or invalid sources are reported and retained for a later retry, with unavailable Navigator entries that can be removed; invalid session or registration data is reported and not overwritten. A failed workspace save prevents normal window closure.

Normal restoration uses a modal progress dialog and sequential parsing and discovery workers. Indexed PDF inspection uses the existing subprocess, while navigation widgets are built in UI-thread batches. Progress is indeterminate except for measured PDF inspection; its ETA is shown only when the observed rate is sufficiently stable. Partial scan errors are reported without changing saved associations. Some linked-content inspection and final navigation work remain synchronous. Snapshot startup is dormant in this release: its code and off-by-default flag (`features/enable_snapshot_startup`) remain, but no menu item exposes it. It does not validate sources automatically.

The product context menu can rename a loaded product's display name. The override is stored in user settings under its existing path-based identity, independently of Product ID, regulatory Product Name, registrations and source paths. Existing products without an override retain their previous display; removing a product retains the local display override along with other local metadata.

Startup validates known configuration, hidden-record, workspace and window-state values before opening the main window. On an error, the user may exit without resetting, explicitly reset all URV settings and local metadata, or use a separate temporary QSettings workspace. Temporary defaults leave the original settings untouched, are discarded at exit, and may expose records hidden in the saved workspace; the window title identifies this mode. This recovery does not modify source records or guarantee recovery from failures before Qt starts.

File > Remove Product or a product's Navigator context menu asks for confirmation and removes its workspace entry, registration and source links. Removing a nested eCTD application unlinks only that child. Changes to the session, registrations and linked-source settings are synchronized together, with rollback on a settings error. The operation never deletes or edits source content. Local record notes, overrides and hidden-record metadata are retained. Discovery does not automatically reload removed applications into a saved workspace.

No intentional telemetry, update checker, or repository-upload client was found. QtNetwork remains a required native dependency of Qt PDF, not evidence of telemetry. Default-application launches and clipboard copies leave URV's control and may expose content to other applications or OS sync. A strict offline deployment needs OS network policy and approved runtime verification.

The Viewer starts with its compact toolbar; the separate Source: Read-only badge/header was removed at the user's request to reclaim space. Inline notes and metadata editors explain local-only storage and use Save Local Notes/Save Local Overrides labels. Existing field order, store keys and Save/Cancel behavior are unchanged. Every Open in Default Application path uses one confirmation before launch, warning that the original file may be edited externally and defaulting to Cancel. Integrity checks, export behavior, deployment controls and source permissions are unchanged.

### DOCX preview lifecycle

`DocxRenderTask` reads through the bounded, context-managed `DiskFileSource`/`read_bytes` path; the disk handle is closed before conversion. It retries `PermissionError` up to 10 read attempts separated by 200 ms in the worker, then reports persistent failure. The successful byte snapshot is retained for PDF-display text fallback, avoiding another read while Word might be saving. No input-file handle is retained by the preview.

`docx_renderer` sends bytes through subprocess pipes to the isolated renderer and receives PDF bytes, without creating DOCX/PDF preview temporary files. PDF validation uses the bounded Qt PDF reader. The bounded session cache stores PDF bytes under the SHA-256 of DOCX bytes; changed content selects a fresh entry. Qt displays the PDF from a `QBuffer`; reloading closes the old PDF document and buffer and schedules the buffer for deletion. Superseded task completions are ignored.

The Viewer watches both the origin file and its parent directory. Modification-time/size changes reload DOCX sources; watches are reattached after replacement or disappearance/restoration. A save notification can precede read availability, which is why bounded read retries are required even when timestamp-based reload and content-based caching work correctly. Locks lasting beyond the retry window remain visible errors; a later explicit preview starts a new read. Saves that preserve both timestamp and size cannot be detected by these watches' stamp comparison alone.

### UI zoom

Ctrl+mouse wheel adjusts one application-wide interface zoom, stored in `display/ui_zoom` and restored when the main window is created. The supported levels are 90, 100, 110, 125, 150, 175 and 200 percent; the default is 100. The Qt application font and the active skin's main-window font and font size are scaled from their original sizes rather than cumulatively. A Qt event filter applies the shortcut to the main window, its dialogs and detached viewers. PDF views and their children are excluded so their existing wheel behavior and PDF zoom factors remain independent.

Most standard controls and text follow the scaled font. Fixed-size icons, pixel-sized report headings, custom-painted elements, fixed table dimensions, native operating-system dialogs, and the startup splash/confirmation do not necessarily scale. At high zoom, constrained panes may need resizing or scrolling; a fit-to-width PDF may change its rendered size if its available viewport changes.

### UI skins

The View menu has a Skin submenu with three built-in options in this order: Classic, Light and Dark. Classic is the default and keeps the existing look. The chosen key is saved as `display/skin` in QSettings and the user-data store through `PreferenceSettings`. A missing, empty or unknown saved value uses Classic. A failed save returns the menu selection and skin to the previous skin and shows a warning.

Each `Skin` entry supplies a key, label, window font family and size, a main-window stylesheet, and a startup-splash stylesheet. Stylesheets use the `__FONT_SIZE__` token, which `UiZoomController` and `StartupSplash` fill with the active scaled font size. `UiZoomController` owns the active skin; `set_skin()` swaps it without changing the current zoom level. The startup splash uses the saved skin after settings load and after settings recovery.

### Date evidence and Record Date Report

`date_evidence.py` derives an internal confidence and reviewer-facing status from the selected date and its actual extraction source. eCTD sequence dates use local overrides first, then an explicit regional XML submission date (including legacy `applicant-info/date-of-submission/date`), then the referenced FDA 1571 `db_sbmsn_date` field, then a regional form-title date; otherwise existing missing-date behavior applies. Referenced forms are bounded to the sequence folder and read with the existing input limits. Invalid, inaccessible, or conflicting sources are logged; ambiguous title dates are not guessed. The chosen date flows through the existing chronology, sorting, and reporting paths. Structured eCTD sequence or backbone metadata, SPL, eSTAR, ICSR, and explicit FDA form fields are High Confidence. Email dates and PDF/Office document metadata dates are Medium and shown as Unknown. Filenames, form titles, cover-letter inference, document text and other pattern matches are Low and marked Needs Verification; filesystem modification dates also remain Low. Missing dates are Missing; unrecognized sources are Unknown. A locally entered date is User Entered, not Verified, unless explicitly confirmed. For linked files and folders, Confirm Date in the context menu or Record Details asks the reviewer to verify the displayed date; approval stores that date and its confirmation locally, fixes it against later source-date changes, and marks it Verified. Editing or resetting the date clears the confirmation. No automated extraction grants Verified status.

Low-confidence displayed dates show a warning and the tooltip “This date should be manually verified.” Supporting context is a bounded excerpt or actual metadata value where available; location is a field or metadata source, not a guessed PDF page. Unknown locations and context remain blank or generic. Source evidence is derived in memory; confirmations are stored locally and do not alter source files.

Reports > Record Date Report includes visible chronology records from selected loaded applications: eCTD sequences and non-eCTD/folder records, not individual eCTD document leaves. Hidden records and disabled content remain excluded, and scan errors are reported. The report includes record, displayed date, status, source, location, and context, with the existing protected CSV/XLSX/PDF export mechanism. Indexed eSTAR chronology entries are built only in Chronology View; the report warns if another view is active. The report reflects the loaded navigator snapshot and is not a completeness or verification determination.

### Experimental regulatory history navigator

The Navigator presents one multi-column `QTreeView` for regulatory history and contents. Its proxy projects loaded sequence and non-eCTD/eSTAR events from the existing models and navigator snapshot; it does not create persistent metadata. Sequence dates and overrides use the existing lifecycle event. Folder records group generic supporting files, while independently classified correspondence and other events in explicitly linked content appear as separate records. Initial eCTD loading and Refresh use the same physical discovery and retain unindexed sequence files under their sequence; application-level unindexed files remain in a separate area. Neither area contributes chronology records, including when technical files are shown. Existing indexed eSTAR event behavior is unchanged. Refresh restores expanded tree paths when their hierarchy is unchanged. The record's original source and ownership remain in the underlying tree. Indexed eCTD document leaves, supporting content and unindexed sequence contents remain navigable. Empty metadata stays blank; FDA v3 regional metadata identifies US sequences, while other regions are left unknown.

Product labels in the navigator append the normalized application type and ID when one unique application is identifiable, or `(multiple)` for multiple distinct IDs. The projection deduplicates IDs from application metadata and loaded record events, independently of record filters, and respects application and record overrides. Missing or conflicting linked-application identifiers are not guessed; where uniqueness cannot be determined, no single-ID suffix is shown. Product names and source data remain unchanged.

In Chronology View, records are sorted beneath their product or application by the chosen column; the default is oldest-first, with missing values last. The default columns are Date, SN, Title, Application ID and Region. Sequence titles omit a leading sequence number when SN is visible; hiding SN shows the number in the title, even for custom titles. Stored metadata is unchanged, and Title sorting follows the displayed title. Users can drag headers, resize columns and use the header's Show Columns menu; order, visibility and widths are saved in user settings. At least one column remains visible. The proxy maps the first visible field to Qt's first logical column so subordinate folder and document rows can span the table and keep their hierarchy at the left, even if Date is hidden or moved. Record rows retain their separate columns. Search, context menus, multi-selection, document opening and lazy archive expansion use the existing tree behavior. Current and Study Views retain their existing trees; switch to Chronology View to browse the submission chronology and indexed eSTAR records. The projection is refreshed after tree changes without re-reading every supporting file.

The header context menu provides record filters, individual and global clearing, and Reset Columns to Default Layout. Reset restores order, visibility, default widths and ascending date sorting without clearing filters or changing data. Filters are session-only, combine across columns, and apply to record rows in Chronology View; their contents remain navigable. Active columns are marked with an asterisk, and a count and clear button remain visible even if a filtered column is hidden. Date ranges are inclusive; quick filters cover today and the preceding 30 or 365 days. Undated records only match All dates, unless the low-confidence restriction excludes them. Application IDs are matched case-insensitively as comma-separated exact values, and regions are selected from loaded records (including unknown regions). Explicitly revealing a filtered-out search result or document clears navigator filters and reports this in the status bar. Current and Study Views are not filtered.

The visible tree is a proxy over the existing `QTreeWidget` model. For workspace products it elides linked eCTD application nodes and interleaves their records with product records in Chronology View; independently classified nested records are projected at product level while their supporting children retain their structure. In Current View, linked eCTD application nodes are shown beneath the product with their existing current documents and application-associated non-eCTD content. Their labels use the application ID, including an available application type for numeric IDs, or the source folder name when no ID is available. Product-level content remains under the product. Study View retains its existing flattened projection. Source grouping and unavailable application entries remain available for folder actions or retry/removal. The underlying application models and tree items remain intact for ownership, selection, search, hidden-record scope and refresh. Record tooltips identify the source, and the product context menu provides application details and application-specific actions. Application searches include existing application numbers in sequence metadata so those records can still be found and revealed by ID.

### Application identifier evidence

Non-eCTD record IDs are extracted from the individual record, not inherited from its owning application. The parser recognizes explicit IND, BLA, NDA, ANDA and DMF numbers and FDA device identifiers K, P, G, Q and DEN. Bare numbers and contextual guesses are not assigned. Record titles (including filename-derived titles), document metadata titles, email subjects and selected relevant headers, first-page PDF headers, and referenced DOCX headers provide medium-confidence evidence; explicit IDs in extracted body text provide low-confidence evidence. Confidence and provenance remain internal. The first 20% of a PDF's first page is treated as its header; image-only text is not OCRed. Unsupported or unextractable formats have correspondingly limited evidence.

FDA PreSTAR 3.01 and eSTAR 7.01 parent-application fields, and the eSTAR 7.01 marketing-application field, supply structured high-confidence evidence. Other versions, jurisdictions and related-submission fields are not inferred. eSTAR discovery uses its structured fields rather than scanning the dynamic form or its attachments. eCTD sequence IDs use their structured application type and number, including multiple explicitly associated applications. If a sequence contains no application number, a unique structured ID from the same application can be used. An untyped number remains blank rather than guessing its type; the original metadata remains available. IDs use the display form `TYPE NUMBER`.

One distinct candidate is assigned even when its explicit body-text evidence is low confidence. For non-eCTD records, multiple candidates or candidates from an extraction that failed remain unassigned and show a review warning in the Application ID column, record details and regulatory report; candidate IDs remain searchable. Extraction errors are also reported. Filtering and reports use the effective record ID. The record's Edit dialog accepts typed IDs or a blank value and warns before allowing changes to a high-confidence detected value. A local override is stored using the same QSettings record/sequence identity as date overrides; the original candidates and confidence remain available, and Reset Editable Fields restores the detected ID. A user override resolves the review warning without altering the source evidence. Record overrides do not relocate records or rename their application containers; application-summary overrides remain separate application-level metadata.

### Initial eCTD 4.0 browsing

`submission_model.load_submission` keeps the v3-only loader unchanged and combines its records with the separate `ectd_v4.py` adapter when v4 messages are present. V4 submission units, application identifiers, sponsors, contacts, context codes and document references become the existing neutral sequence, metadata, section and document models. Sequence numbers are sorted numerically. A document registry resolves UUID references to previously loaded v4 definitions, including title-only updates; same-application v3 forward-compatible leaf references are resolved from existing v3 records. Unknown, unsafe, missing, ambiguous or external-application references are not guessed.

The bounded, entity-disabled XML and local path guards are shared with other parsers. Module groups use the context-of-use code, and `config/ectd_v4_contexts.json` provides labels for the supplied ICH context list v6 and FDA context list v7, keyed by their exact code-system OIDs; unknown versions show the original code. The resource is bundled by the existing `config` packaging rule. Context status, replacement identifiers, keywords and declared checksums remain source metadata, not calculated lifecycle state or integrity results.

Navigator discovery, refresh, timeline, metadata, document search and viewing use the shared models. Reused-document search results reveal the context for the selected sequence. The v3 Current View/lifecycle and STF projection do not model v4 contexts, so Current View and Study View explicitly report unavailable for mixed/v4 applications. This is not validation, editing, publishing or an advanced lifecycle implementation.

### Persistent user links

Tools > Choose URV Link Project Folder selects an existing local folder outside source content. Links live in `urv-links.sqlite3` there; QSettings stores only the selected project-folder pointer. The project is restored on startup, independently of open document tabs. Notes, plans and metadata overrides retain their existing stores.

Restoring a saved project requires the existing database and never initializes a missing or empty one. If its folder or database is missing, the recovery dialog displays the saved path and offers Retry, Choose Another Folder, or Cancel. Cancel preserves the saved setting; an explicitly selected folder without a database creates a separate empty project and does not transfer links. Invalid existing databases and filesystem errors remain explicitly reported.

The `SCHEMA` constant in [record_links.py](../record_links.py) defines schema version 2 with a URV SQLite application ID. Version 1 projects remain readable and upgrade when a new link is saved:

- `relationship_types`: registered relationship names, seeded with References, Supports, Responds To, Supersedes, Related To, FDA Question, Sponsor Response and User Defined. `LinkManager.register_relationship()` adds future types without changing anchor storage.
- `record_links`: UUID primary key; source/target record IDs and nullable document IDs; source/target anchor JSON; relationship foreign key; optional label; created/modified UTC timestamps and user-created flag. Each anchor JSON contains the record reference, location, complete selected text and optional source size/mtime snapshot. Indexes cover both endpoint record IDs; no endpoint uniqueness constraint prevents multiple incoming/outgoing links.
- `LinkManager` uses parameterized SQL, per-operation closed connections, transactions and enabled foreign keys. Unsupported databases, invalid stored anchors, missing links and failed writes are reported without replacing project data.

Database paths are checked against loaded applications, saved optional roots (including disabled ones), explicitly configured library roots, open standalone source directories and remembered link endpoint roots before access. Canonical local-path guards reject network/reparse escapes. Filesystem-hard-linked databases are rejected before SQLite access because SQLite updates in place. These checks are not OS locks or protection against concurrent external filesystem manipulation. Project databases contain selected source text and paths and are not encrypted; use an approved storage location.

Record/document identities reuse the existing normalized-path hashing convention. Planned records use their existing UUID and have no document attachment/ID. Unresolved eCTD leaves with native IDs can be linked as metadata-only records using the backbone path and leaf ID, without resolving/opening the unsafe document reference. Identifiable records with missing attachments support whole-record links; exact document anchors still require an available, unchanged file. File paths and associated application roots are saved separately from source content; moving records/projects to different source paths does not silently retarget links.

Right-click Create Link From Here captures an anchor; Complete Link Here on another record opens a relationship/label confirmation. Pending sources are shared across main/detached panes. Cancel leaves an unfinished source available for retry; Cancel Pending User Link explicitly clears it. Failed saves keep dialog fields and pending anchors. View Linked Records and Tools > Manage User Links expose both endpoints, editing, source/destination re-anchoring and confirmed deletion. Navigator menus provide explicitly labeled whole-record anchors for planned, folder and unsupported-preview records.

PDF anchors store zero-based pages, PDF-point rectangles and available native text-selection indices; multiple selected pages are retained. Text/XML/structured-text anchors store the logical preview, Qt UTF-16 cursor positions, selected text and a preview digest. Dataset and study context are retained where needed. Define tables anchor a cell by complete row content and column, not the current sort order. Duplicate/missing table rows or datasets are rejected rather than guessed.

Indicators are view-only PDF painting, text extra selections and table-item fonts; no PDF annotations, XML edits or eCTD writes occur. Existing native links, text copying, source selection and search highlights remain available. Hover shows destination information; clicking follows a single link or offers a destination choice. Navigation restores the appropriate preview/tab/dataset/study, opens/reveals the target record and highlights its exact anchor after asynchronous loading. Source size/mtime and rendered-text/selection checks reject changed or unavailable destinations with an explicit re-anchor error. Preview hashing validates placement only; it is not a submission-integrity verification feature.

### Structured Product Labeling

HL7 v3 `document` XML containing a `structuredBody` is recognized as SPL, while other XML retains its existing handling. Navigator file icons use this structural detection; linked SPL records use their effective date when available and remain subject to their existing eCTD, Non-eCTD or planning Display selection. SPL parsing and source reading use the existing bounded, entity-disabled XML helpers and run in the background when a document is opened. The immutable SPL model supplies product and regulatory summaries and a hierarchical section tree; missing values are shown as Not Available.

The labeling view renders escaped narrative, common emphasis, lists, tables, internal anchors and bounded embedded or locally referenced images. Image references must remain under the XML file's containing folder; external/network references are not loaded, image data is limited to 16 MiB and 128 images, and decoded dimensions to 20 million pixels per image and 40 million total. Unavailable or unsupported images are reported. External HTML links are not opened. Other specialized SPL markup may be rendered as text rather than preserving every presentation feature. The Original XML tab uses the existing read-only XML editor. Malformed files show an error while retaining source access.

Application and sequence search index SPL summary values and section text, with section hits opening the corresponding labeling location. The existing external link project can anchor selected rendered text or a section heading (right-click its tree item); anchors use the existing source-stamp and preview-digest checks. No schema, validation, authoring, source write, submission or FDA business-rule processing is performed.

### Experimental regulatory assistant

The internal startup flag `FeatureFlags.enable_leafy` in `feature_flags.py` defaults to false. With the flag off, the assistant and its menu are not created, and saved Leafy settings are neither read nor changed. To restore it for a deployment, set the flag default to true or set the internal QSettings key `features/enable_leafy` to true before startup. When enabled, Tools > Regulatory Assistant (Experimental) provides Leafy. Enablement, last dragged position, and observation frequency are saved in local QSettings; its close button and Hide for Session do not change the saved preference, and Show Leafy restores it for the current session. Normal (the default) displays automatic observations at most once every 30 seconds; Low uses 120 seconds, and Manual speaks only when clicked. Automatic observations require a selected context; selection changes within the interval are coalesced. Clicking cycles through observations, preferring messages not recently shown. The overlay is confined to the main window; its temporary message is mouse-transparent, and animations and timers stop when hidden.

The immutable context contains facts from the selected application, navigator, and already-loaded record/viewer models. A debounced update responds to selection, viewer, link, and asynchronous SPL/dataset changes; mismatched previews are ignored. Leafy uses existing cached links for open previews, not extra link-project queries. Explicitly clicked buttons can show chronology, search, Record Details, or the selected record's linked-record dialog; no navigation occurs automatically. Rules are deterministic and run locally, without AI, network access, source modifications, or additional document scans.

Chronology observations count top-level timeline entries sharing a displayed record date. Upcoming observations cover loaded planning-folder entries (and the selected record if marked Planned) dated today through 15 days ahead; file-modification fallback dates are excluded. They describe record dates, not confirmed activity or submission deadlines. Sequence gaps are not represented as proof of missing submissions; ambiguous XPT padding is shown as a range. This separation permits a future observation provider without changing source documents.

### SAS Dataset Summary and preview

Selecting an XPT opens a dedicated Dataset Summary above a read-only `QAbstractTableModel`/`QTableView`. A background task reads the transport and nearby Define-XML metadata; stale results cannot replace a newer document. Multiple transport members have a dataset selector. Cells are decoded on demand, rather than creating Qt items for every observation. No ReadStat, pandas, new dependency, source annotation or dataset write is used.

The pure-Python reader follows [SAS TS-140](https://support.sas.com/techsup/technote/ts140.pdf) and [TS-140_2](https://support.sas.com/techsup/technote/ts140_2.pdf): V5 (140/136-byte descriptors), V8, IBM hexadecimal numbers, special missing values, physically reordered variables and LABELV8/LABELV9 long labels. Four-digit V8 writer counts are supported only when their descriptor boundary is confirmed. Existing 512-MiB file limits apply, with 128 members, 10,000 variables and 16-MiB observation-width limits; malformed/truncated/overlapping structures fail visibly.

XPORT does not encode an observation count. When complete blank rows are indistinguishable from the final physical-record padding, the summary shows a minimum-maximum count range. All possible complete rows remain visible, with uncertain rows italicized and marked `?`; they are not reported as confirmed observations. Wider/unambiguous datasets show exact complete-data counts. Text uses explicitly disclosed Windows-1252 decoding, with undefined bytes shown as `\xNN`; transport files cannot identify another source encoding. Numeric values remain raw SAS numbers, without date/time or custom-format rendering.

Dataset names and counts come from XPORT. Description and preferred variable labels come from uniquely matched Define-XML; descriptions otherwise say "Description not available". Matching prefers contained archive references plus member names; a name-only match is accepted only when unique and no archive reference contradicts it. Dataset type uses Define 2.0 StandardName or 2.1 IG Standard/StandardOID declarations, not domain/filename guesses. Missing/conflicting/unrecognized standards yield Unknown; CT publishing sets alone do not establish dataset type.

The summary has no editor or User Notes. Its form follows Regulatory Summary label sizing/palette behavior, with responsive stacking and a resizable summary/table split. It shows up to 12 key variables, metadata warnings, safe existing Define documentation, locally discovered ADRG/SDRG and incoming/outgoing project links. Metadata/guide discovery walks containing folders only up to the permitted root, never recursively across the library. Existing associated-document and exact user-link navigation are reused; XPT table context menus offer whole-record links, not fabricated cell anchors. Link changes update related records immediately. Binary XPT content search and opening dataset files through Define documentation links remain unchanged/unavailable.

### Windows build and release gates

`build_release.bat` creates a short, isolated temporary build environment, installs `requirements-build-win.lock` with `--require-hashes --only-binary=:all:`, checks dependencies, and builds `urv.spec` to **`dist/URV.exe`**. `packaging/build_release.py` statically checks the GUI PE subsystem, icon, eCTD v4 configuration, Qt/PDF resources and required feature modules, then emits resource/component inventories, a checksum and signature status under `build/release`. Existing executable/metadata output is not overwritten. The default blocks an unsigned release; `--allow-unsigned-candidate` explicitly permits evaluation only. The existing PowerShell wrapper delegates to the same pipeline and preserves its parameters; machine execution policy is never changed.

The spec is **one-file with `console=False`**, not a hidden-console build. A custom pre-import runtime hook restores inherited worker pipe handles, including Product Relevance Review; absent GUI output streams use the OS null device. The windowed bootloader can show unhandled Python startup errors. The application loads its bundled ICO and `config/ectd_v4_contexts.json` relative to `__file__`; designated `assets`, `templates` and `config` resources preserve relative paths. User configuration remains in QSettings. Official Qt hooks collect native resources and translations. QML/Quick/WebEngine/VirtualKeyboard, application tests and development dependencies are excluded; required QtNetwork/PDF and hook-required native compatibility helpers remain. UPX is disabled.

Single-file execution extracts its runtime to the OS temporary `_MEI*` directory; it is not a diskless build. Do not run elevated or configure extraction inside source repositories. The original beta distribution and earlier security candidate are not replaced. See [RELEASE_BUILD.md](RELEASE_BUILD.md) for bundled plugins/DLLs/data, build commands, no-console behavior, release structure and approval gates.

Before distribution: scan the exact Python/native component inventory, sign and timestamp the candidate using an authorized trusted certificate, regenerate hashes after signing, verify Authenticode, and run packaged UI/worker/read-only/network smoke tests on an approved Windows machine. A successful build or an empty package-advisory lookup is not release/security approval.

## Main runtime and UI

`desktop_app.py` owns `EctdWindow` (main window and orchestration), `ApplicationLibraryPanel` (application discovery/library), `DocumentViewerPane` (reusable viewer), `SeparateDocumentWindow`, and Regulatory Summary editing dialogs. The library panel is hosted in a reusable independent top-level window; opening it does not replace the main viewer workspace. The navigator uses typed item payloads (`SubmissionModel`, `SubmissionSequence`, `SubmissionNodeSelection`, `LifecycleTreeItem`, and `NonEctdFolder`) to dispatch selection, context-menu, and search-hit behavior.

Refresh operates on the selected loaded application only. It reloads sequence indexes using the shared submission model, checks linked folders and files, invalidates search and source-derived caches, and rebuilds the existing navigator/timeline without deleting user metadata. Index failures leave the old model intact; missing indexed documents remain as references and are reported. An on-demand physical walk of eCTD application and sequence directories adds unindexed files and folders as ordinary selectable records, excluding indexed document paths and configured linked content. Their discovered paths are held for the session, while their Notes and Status use existing persistent path-based keys; repeat Refresh after reopening. Hidden content stays hidden even when checked. No continuous application-folder watcher is introduced.

Excel previews use `openpyxl` in read-only mode with external links and VBA retention disabled. A background task reads bounded worksheet values into a non-editable Qt model; sheet selection never saves the workbook, evaluates formulas or runs macros. XML members are capped at 64 MiB each and 256 MiB total, and one million row-cell slots across the workbook; unsupported sheet types and exceeded limits are reported rather than silently truncated.

File > New Application records an existing local directory, name and optional description in QSettings; it creates no source files or folders. The library merges these registrations with discovered eCTD applications and reconstructs the same `SubmissionModel`. Individually linked files are stored per application alongside the existing folder configuration and use `CorrespondenceService` events, tree payloads, local overrides, search candidates, reports and summary extraction. A file already inside an enabled linked folder appears only once; it remains independently linked if that folder is hidden or removed. Missing sources are retained and reported rather than silently removed.

The Viewer embeds Qt PDF components and text/document pages in tabs. PDF zoom uses Ctrl+mouse wheel and Ctrl+plus/minus, with Ctrl+0 resetting to 100%. The Viewer toolbar contains the checkable Bookmarks action followed by direct actions: Reveal in Submission Tree, Open in Separate Window, Open in Default Application, View Linked Records, and (when applicable) View DMS Metadata & Provenance, then Form Viewer and Original PDF Pages when applicable. At narrow widths, extra actions move into the toolbar's built-in overflow menu; the removed Search Controls/zoom action row remains absent. PDF bookmarks use Qt's PDF bookmark model; Define-XML dataset/linked-document bookmarks and ICSR report bookmarks are populated by their respective views. DOCX headings (including outline levels/inherited heading styles) and visible named bookmarks navigate within the extracted-text preview. Ordinary XML with an element hierarchy gets generated navigation into its raw-text preview; malformed XML retains raw preview with a logged navigation-generation warning. Legacy DOC still requires an external application.

The Form Viewer derives its section tree from extracted dataset paths, grouping repeated instances while keeping their values and distinguishing identical section names under different parents. It displays fields with extracted labels, template radio/dropdown choices and checkbox values; opaque names receive a neutral label. Empty fields are hidden by default but can be shown. The summary uses conservative label and section-context heuristics and counts embedded PDF attachments, so information without recognizable labels may not appear there. The Attachments section lists all embedded files; local-source PDF attachments use the existing bounded in-memory attachment viewer, while saving remains available for other attachments and contained forms. Raw Form Data retains the full grid, internal-name and empty-field options, and search navigation. No form-specific profile or version detection is required. The viewer does not execute XFA logic or infer conditional visibility and is not an authoritative rendering.

`DocumentViewerPane` owns shared bookmark availability, visibility, and toggle synchronization. Empty/loading/error records keep the panel hidden and the toggle disabled. PDF model changes and asynchronous Define-XML/ICSR completion refresh availability. A manual toggle is retained for the current activation, including later model updates; opening/reloading a record or activating a different record re-applies automatic visibility. The same toolbar/controller travels with detached panes. Splitter dragging saves only the last manually selected width under `viewer/bookmarks_width` in the existing QSettings store; auto-opening restores that width (default 180 pixels, constrained by available space) without overwriting it during layout changes.

Document actions belong to each `DocumentViewerPane`: the main window handles reveal and detachment, and the pane opens files through the platform association. Availability is refreshed on activation, application loading, and source-file changes; reveal additionally requires an associated loaded application. Each toolbar action is enabled independently when it is available for the current document. A detached pane keeps its toolbar and cannot be detached again. The record-tab context menu contains Close and Close All. Window/dock geometry, search scope, library folders, and other preferences use QSettings.

eSTAR PDF attachments use `EStarAttachmentSource` and the same in-memory `DocumentViewerPane` loader as other contained PDFs. Their tab identity includes the container path, embedded key and name; navigator reveal and visibility checks use the specific attachment. Dynamic XFA detection is unchanged. Current-document search results retain this source in memory; application-wide search does not index eSTAR attachment content, and workspace restoration does not persist open document tabs. Consequently this source does not currently need worker serialization or tab-state serialization. Persistent links to attachments remain unsupported.

`EmptyContentPanel` is the shared centered empty-state component. `DocumentViewerPane` uses it for zero-byte files, previews with no extracted text, HTML without visible body content, and PDFs with zero pages. Define-XML inventories without datasets/linked documents and ICSR reports without displayable case fields use the same component inside their respective views; available XML source remains accessible. File type and an optional reason distinguish empty content from an unsupported preview. Corrupt/unreadable files keep explicit error handling. Future preview loaders should use `_show_empty_content` or `EmptyContentPanel` rather than leave a blank view. PDFs with pages remain rendered, including scanned and blank-page documents.

### Navigator icons

The tree calls `getNodeIcon(NavigatorNode(...))`; extension classification lives only in `classifyNode`, not in item rendering. These are typed Python/PySide6 equivalents of the requested helpers, returning `NodeType` and `QIcon`, rather than React nodes. The existing Qt drawing system supplies original icons without a new library.

Parsed four-digit sequences are yellow folders. Parsed module sections (`m1` through `m5`, including full XML module names) and their descendant sections are also yellow, using the original section ancestry rather than display titles. Configured Non-eCTD folders never receive parsed eCTD context, even when named `0000` or `m3-quality`; they remain gray. Application roots and unrecognized top-level sections are gray.

File icons use the resolved record path's case-insensitive extension, independent of titles and source-type overrides. Missing references and unlisted types use a generic file. PDF, XML, email, Word, Excel, PowerPoint, image and ZIP types have separate icons. The extension registry is expandable. Icons are cached per type at 16/20/24/32/48 pixels; the tree uses a uniform 16-pixel slot. Chronology View and Current View share the mapping, without changing payloads, sorting, selection or expand/collapse handlers.

## eCTD parsing and data flow

1. The application library discovers candidate submission roots.
2. `ectd_index.load_application` parses sequence `index.xml` files into `Application`, `Sequence`, `Section`, and `Leaf` structures; recognized FDA regional metadata is collected alongside the hierarchy.
3. `submission_model.py` converts parser structures into UI-independent `SubmissionModel`, `SubmissionSequence`, `SectionNode`, and `DocumentNode` models and resolves document references. Resolved links are constrained to the application root.
4. `EctdWindow` creates navigator items from the model. Selection routes to document preview, metadata, sequence, or application summary behavior.
5. `document_lifecycle.build_current_view` processes lifecycle references to derive a current document tree and warnings without rewriting sequence data.

`ectd_statistics.py` provides sequence counts/comparisons; it is not the UI lifecycle engine.

## Study Tagging Files

`study_tagging.py` recognizes the ICH `study` XML root, independently of filenames. Bounded/defused XML parsing reads study IDs, titles, categories, document references, file tags and properties; external DTD declarations are accepted without retrieval or DTD validation. Named but malformed STFs produce findings rather than invented study metadata.

References resolve to unique `(backbone path, leaf ID)` records using the shared `document_lifecycle.leaf_reference_key` helper, then to existing `DocumentNode` paths inside the application. Fragment-only mock/legacy references are explicitly reported and scoped to the STF's containing backbone. Ambiguous, missing, unsafe, self and future-sequence references are not guessed. Missing documents and already-superseded references remain visible as findings.

Study identity follows explicit STF backbone lifecycle links within one application. Unrelated STF branches remain separate even when IDs or titles match; reused IDs generate a finding. STF append/replace/delete controls current membership; document replacements, appendices and deletions follow the existing lifecycle engine. History preserves original references and document operations. Current Sequence search builds an as-of-sequence projection, excluding later changes.

The optional Navigator Study View groups current documents by actual file-tag names, preserves history by sequence and lists source STFs. Document items reuse the normal selection payloads and icon utility. Synthetic study/tag groups are gray folders; parsed sequence groups retain sequence classification. Non-eCTD content and date-ordered plans remain directly under the application. Background catalog completion inserts only study items, preserving plan selection and inline notes drafts. Re-entering Study View rebuilds STF metadata against the loaded backbone model.

`StfPreview` supplies a read-only Study Overview and XML Source tab in each existing `DocumentViewerPane`. Links open through the normal viewer flow and recheck application containment/existence. Application context is explicit for search hits, including overlapping application roots; switching that context reloads a cached STF preview. Stale task results cannot overwrite a newer selection. Selecting a study uses its source STF, not a fabricated file identity. Study details remain outside the simplified seven-field Regulatory Summary.

Application/sequence search workers enrich linked-document candidates with study IDs, titles, categories and tags. Study Inventory Report is a Reports command with application selection and existing PDF/Excel/CSV export infrastructure. Rows contain study metadata, STF sequences/source references, document sequence, tags, operation, lifecycle status and findings. They do not fabricate submission dates or Complete/Planned statuses. The shared `Report` model supplies its own notice and explicitly indicates whether record-date conversion applies; regulatory report defaults and date formatting remain unchanged.

STFs are grouping metadata, not dataset contents or regulatory events. Authoring, controlled-vocabulary/DTD validation, XPT content loading and regulatory acceptance conclusions are outside this implementation.

## Non-eCTD records and Regulatory Summary

Application-level Regulatory Summary fields use the same read-only, selectable labels as other summaries. `ApplicationRegulatoryEditor` stages fields defined in `application_summary.FIELD_GROUPS`, validates changed dates before Save, and writes only changed overrides through `EctdWindow`. The application context menu and Tools command select the editor's application; Cancel writes nothing. Existing suggestion refresh and report export remain on the summary, and refreshes update untouched editor fields without replacing unsaved edits.

Record Details uses Title, File Format, Status, Record Date, Documents, Author, Description, File Path and User Notes, in that order, followed by Actions. Selectable eCTD and study files use the common source extractor on a background task with file-stamp caching and stale-selection protection; indexed titles and explicit attributes take precedence. PDF and Office metadata are read without scanning document body text, while supported text/XML content can supply dates. The existing non-eCTD extractor also reads Office metadata from XLSX and XLSM files. Record dates can fall back to filesystem modification dates. Status and notes use existing per-application local keys; unsaved statuses default to Planned in the planning folder and Completed elsewhere, without changing saved values. Copy File Path and Open File Location support existing linked files and folders; missing paths are disabled. Empty metadata displays `Not Available`; empty notes display `No notes added.`. File Format comes from the real record format or folder identity. Sequence counts use the parsed model; folder/section counts use loaded descendants, not page counts. Application summaries retain their separate grouped layout.

`UserNotesEditor` replaces the modal notes dialog/context-menu workflow. It displays selectable plain text and Edit Notes by default, switches to a multiline editor with Save/Cancel, and changes its committed value only after the persistence callback succeeds. Cancel restores the original text. Failed saves keep the draft visible and report an error; failed QSettings synchronization restores the prior in-memory note key. Same-record asynchronous metadata refreshes retain the active editor and its draft. Selection changes discard the unsaved editor rather than copy notes to another record. No fixed colors or widths are introduced.

`RegulatoryMetadataStore.get_user_notes`/`save_user_notes` reuse existing hashed record or sequence `user_notes` keys; saving an empty string removes only that key. No source path is opened for writing. Saves update matching navigator event annotations without reopening documents or rebuilding the active editor. eCTD documents use record-path keys; sequence annotations remain separate. A section or unresolved document without a valid record path shows empty notes and a disabled Edit Notes button with an explanation; no synthetic persistence identity is invented.

Data Source, Source Type, Content Origin and Record Format are absent from record-summary rendering. Associated sequence/date-source/extraction fields are also outside the seven-field layout. Source Type and Record Format controls have been removed from Edit Regulatory Summary; existing classification values are preserved, including when other editable fields are reset. Define-XML and FDA Form 1571 detail fields remain available in the technical Metadata Panel rather than extending the record-summary field list.

### Internal module configuration

`feature_flags.py` reads a frozen startup snapshot from the existing `QSettings("eCTD Viewer", "eCTD Viewer")` store:

| Key | Default |
| --- | --- |
| `features/enable_non_ectd` | `true` |
| `features/enable_submissions_planning` | `true` |

eCTD has no disabling deployment flag. Values accept booleans, `true`/`false`, or `1`/`0`; invalid values fail startup explicitly. Deployment configuration changes require restarting URV. No flag controls or licensing screens are exposed to users. Planning now creates metadata-only activities; existing explicit deployment/Display values remain authoritative even though missing planning values default on. Future module flags can be added to the dataclass and wired at their service/UI entry points.

`RegulatoryMetadataStore` persists shared record and sequence overrides without scanning content. One `CorrespondenceService` handles enabled Non-eCTD records when that area is available and selected. `NonEctdFolders` stores a JSON list of paths and per-folder enabled states under `non_ectd_folders/<identity>/folders`; identity is SHA-256 of the resolved, case-folded application path. Before resetting an invalid list, it persists a recovery marker containing the original value. Re-adding folders does not clear the marker: the user must explicitly confirm the complete list from the application context menu. The menu also adds folders and provides per-folder Show/Remove actions. Removal changes settings only, not source content.

Invalid saved folder lists are detected before loading an application, logged, and reset only for that application to an empty list; the user is warned to re-add the folders. A reset write failure stops the load before a partial tree is created. Other settings, record overrides, and source files are not reset.

On first access per application, the old `correspondence` and `correspondence_content` folder settings are copied to the list without deleting the old keys. Legacy folder enabled states are retained; the former Correspondence folder is also disabled if its old deployment flag or Display selection was off. Once migrated, the old folder settings no longer control loading. Record/sequence override keys and stored Source Type values are unchanged; Content Origin is not displayed in the simplified record summary.

In Chronology View, each immediate subfolder of an enabled root is a timeline event and retains its descendant hierarchy; loose root files are individual events. These are sorted with eCTD sequences by record date, with undated events last and eCTD sequences first on equal dates. Folder dates use saved record-date overrides or filesystem modification dates; they are not inferred from child files. Current View displays source folders directly beneath the application without a Non-eCTD wrapper. Search, reports, path association and summary workers use all enabled roots. All configured roots, including disabled ones, remain protected export roots and are excluded from eCTD searches and other folder traversals. Equal or nested configured roots are rejected before optional scanning, with an explicit warning. Individual folder changes cancel active search/index and summary work and invalidate derived summary caches.

Newly loaded application roots and descendants are collapsed in both Navigator views. Explicit tree controls and record navigation can expand them; search results, Viewer Reveal, and document bookmarks reveal the selected record's ancestor path. Tree construction and content scanning remain eager.

Source Type remains internal record metadata, not a module switch: an existing record classified as Correspondence inside an enabled Non-eCTD folder remains unchanged and available to report filters. Shared eCTD reports, summaries, and workers continue to operate when optional modules are disabled.

### Navigator Display selections

`display_preferences.py` defines the content-area registry and persistent selections. The collapsible Display group contains the view selector, eCTD and Folders filters, Add eCTD and Add Folder actions, and Add New Product. The Skin selector is in the View > Skin submenu. The group's expanded state is saved as `display/panel_expanded`. The `display/folders` selection governs all available folder roles and eSTAR chronology; when absent, it defaults on if any available legacy folder selection was on. Legacy selection keys remain untouched. Deployment flags still constrain individual roles. Invalid settings and save failures are reported explicitly.

Selections are read before service construction and library discovery. With eCTD deselected, library discovery retains folder identity without parsing index/regional XML; `load_submission(..., include_records=False)` returns a `SubmissionModel` with `records_loaded=False`. Disabling eCTD releases parsed sequences/metadata/derived identifier from owned models and library entries and switches to Chronology View so Non-eCTD events remain chronological. Enabling it reparses the source before committing the selection; a load failure leaves the disabled selection intact. Current View requires eCTD Records.

Changing Display cancels search debounce, result rendering, worker processes, summary refreshes, and queued/cooperative index tasks. An in-progress extraction finishes before the transition returns; discarded task generations cannot restore stale caches even after re-enabling a module. Search/index caches and results are cleared. Affected main/detached panes close (discard/cancel confirmation for modified editable content); unrelated panes remain open. No source records or metadata overrides are changed.

Navigation, document opening/indexing, search candidates and worker roots, regulatory reports, and application-summary inputs share effective selections. Configured optional roots are excluded from eCTD directory searches and FDA-form extraction so nested roots cannot bypass a disabled selection. Derived summary caches use a new eCTD/Non-eCTD profile and are invalidated when configured folders change; user-entered application overrides remain shared. Summary-worker index reparsing preserves explicit folder/exclusion limits.

### Legacy folder roles

Existing planning and eSTAR folder roles remain in the per-application folder configuration and can be managed from the application Navigator context menu. Add Folder creates an ordinary folder role and detects eSTAR PDFs alongside other records. Older folder configurations default to the ordinary role. Legacy planned-activity settings are left untouched but are no longer displayed or created.

The legacy planning root itself is not displayed. Its immediate files and folders appear directly in the application timeline sorted by record date; nested folder contents retain their hierarchy. Planning items show a Planned label and folders use blue icons. The same traversal, selectable record payloads, local path-based notes and status, search, report and export protections apply as for other linked content. The Folders filter controls its visibility, and Refresh rescans it on demand. A folder already linked as a file or ordinary root is not duplicated; overlapping linked roots are rejected.

The navigator hides known eCTD backbone, regional and publishing infrastructure by default, including indexed or unindexed index metadata, checksum, schema and stylesheet files and sequence `util` trees. Other unindexed reviewer content remains visible after Refresh. View > Show eCTD Technical Files persists locally, is off by default, and scans loaded eCTD applications on enable; enabled settings also scan them when loaded. Filename-based classification is conservative and may not recognize every publisher-specific infrastructure name.

Refresh replaces the application tree and its derived scan data in a single rebuild. In Chronology View, physical `m1`–`m5` folders immediately under indexed eCTD sequence roots appear within an unindexed-content group under their respective sequence rather than as separate chronology entries. Their folders and files retain their source paths, metadata and sequence associations. Other unindexed content, linked Non-eCTD folders and planning folders are unchanged. Refresh logs the number of top-level chronology nodes without logging source paths.

`walk_content` recursively traverses an associated folder and prevents recursive folder links from being followed. All encountered files/folders can appear in the navigator. Preview/search capability is narrower and is defined by `non_ectd_content.py`.

`CorrespondenceService` in `correspondence.py` builds the common `RegulatorySummaryRecord` (also exposed through the legacy `LifecycleEvent` name). It can derive dates and metadata from PDF, Word, email, filename/content, filesystem information, and ICSR fields. Record-summary Title maps to `event_title`, Record Date to `event_date`, Author to `author`, Description to `description`, and User Notes to the existing local store. File Format uses `record_format()` for files and `Folder` for folders/sequences, not the legacy eCTD/Non-eCTD Record Format label. User overrides are saved in QSettings under an application-and-record identity; old override keys, including legacy content classification, are retained separately.

Source Type is restricted to `SOURCE_TYPES` in `correspondence.py`. Legacy values are normalized on read without rewriting settings; before replacing or resetting a legacy override, its original value is preserved under per-record legacy keys and remains visible in metadata. Internal FDA/sponsor correspondence detection remains separate so application-summary FDA suggestions retain their source distinction.

The application-level summary is a separate model: `application_summary.py` gathers source candidates and returns conservative suggestions; `EctdWindow` persists user values and can refresh suggestions without replacing edits. The application editor exposes only application ID, sponsor/applicant, indication, country and current status. Product name and DSUR suggestions remain for product relevance, the deferred combined PDF feature and Product Details; obsolete saved summary keys are ignored when read and are not rewritten as new suggestions.

Submission sequences also use `RegulatorySummaryRecord` and the shared editor. Sequence-specific QSettings keys retain existing date and descriptor overrides; the descriptor backs the shared Description field. Author defaults to the sequence's parsed XML sponsor, with saved user overrides taking precedence and reset restoring that sponsor. Additional summary overrides remain per application and sequence. The eCTD format and sequence number are derived, and source sequence metadata is not modified. Individual eCTD sections and documents retain their own summaries; administrative selections display the XML sponsor as Author. The redundant sequence, sponsor, date, application number, description, and contact rows are not rendered in eCTD record summaries.

## Parsing and viewer architecture

- **PDF:** Qt PDF widgets/models, PDFium, pypdf and the mtdxpdf DOCX renderer provide the PDF components. Source-side recovery tests and R7 cover the PyMuPDF/D8 removal; packaged-runtime validation remains outstanding.
- **Plain text / DOCX / EML:** `non_ectd_content.extract_non_pdf_text` extracts UTF-8 text or DOCX paragraphs / EML headers and body. It does not preserve original Word formatting or email attachments.
- **Define-XML:** `read_define_metadata` reads ODM/Define XML, caches parsed detail keyed by file identity/content signature, and returns dataset/variable/document models. `DefineTask` executes parsing away from the UI thread.
- **ICSR:** `is_icsr` identifies HL7 message roots; `parse_icsr` extracts supported E2B(R3) fields from case elements. `IcsrTask` runs parsing in the thread pool. The report HTML and section tree are built in the viewer; `XmlSourceEdit` supplies line numbers and syntax highlighting for source.
- **XPT:** Pure-Python V5/V8 Dataset Summary and read-only data table are available, with explicit padding-count uncertainty and nearby Define-XML context. Variable statistics/profiling and binary content search are not implemented. External opening retains confirmation.

## Search and background work

The right-side dock tab strip is positioned at the top, ordered Search, Record Details, Metadata Panel. A single Search dock contains a query-first row with compact accessible previous/next arrow buttons, a Search Scope row directly beneath it, then match count, dynamic status, progress, and the result tree. Controls remain fixed above the result tree, which stretches into all remaining vertical space and scrolls independently. There are no separate Search Controls/Search Results tabs or static "Enter text to search" prompt. Existing search is live; no new search options or action buttons were introduced.

Selecting Search focuses the enabled query field after tab activation. Ctrl+F selects Current Document, reveals Search, and focuses the query field, including when invoked from a detached Viewer. Viewer panes retain per-document search state and Qt PDF search models, not a second toolbar search interface. Existing algorithms, scope selection, highlighting, asynchronous workers, and previous/next navigation are unchanged.

The Search dock (`searchDock`, retained internally as `search_results_dock`) participates in Window-menu visibility and saved dock layout. Layout version 4 migrates earlier split-search arrangements to the unified tab group/order. Version 5 removes the obsolete Validation Messages dock reference from restored Qt layouts and persists the migrated main-window state without overwriting the separate Viewer state. Other docking and visibility choices are preserved; right-dock tab positioning remains North after restoration.

Current Document PDF search uses the Qt search model; other current-document searches use `SearchTask`. Sequence and application searches use a cancellable `QProcess` worker with generation guards, candidate and metadata snapshots, sequence-folder ICSR discovery, and enabled non-eCTD folder scans where applicable. Results are grouped and rendered incrementally; result actions reuse viewers, open detached windows, or reveal navigator items. ICSR results default to the human-readable report, with explicit raw XML access. Define-XML and ICSR parsing use `QRunnable`/`QThreadPool`. Search/index and metadata extraction errors are reported rather than silently converted into successful results.

## Validation architecture

There is **no formal eCTD, FDA, ICH, or E2B validator** implemented. The former static Validation Messages panel and Application Health Check have been removed. The separate Published Output Check remains a limited review aid, not formal validation.

## Reporting

The Regulatory Submissions Report snapshots sequence summaries from loaded application models and enabled non-eCTD file/folder summaries from the loaded navigator, independent of Chronology/Current View. Include User Notes defaults on; when enabled, `RegulatoryMetadataStore` snapshots the existing per-application record and sequence notes, and `reports.py` includes them in the generated rows. Disabling it omits the notes column and values and clears any prior report until regeneration. The dialog filters by controlled Source Type, while the Type column retains the technical file format (or eCTD for sequences). `reports.py` deduplicates by resolved-path record identity within each application, sorts by record date, and returns a generic `Report` with application-labeled rows. A worker builds the report off the UI thread; `ReportTableModel` presents it without a widget per cell and sizes visible multiline notes on demand. Scan and extraction issues are shown as report warnings.

`report_export.py` exports the same generated snapshot in a worker to UTF-8 CSV, native XLSX, or paginated PDF. PDF uses readable per-record fields, wraps long notes, and includes warnings and the status disclaimer. XLSX uses styled headers, wrapped notes, and native date cells where representable; CSV escapes formula-like values. Output is written to a temporary file before replacement. Printing is not implemented.

`date_display.py` formats recognized calendar dates as `YYYY MMM DD` using English uppercase month abbreviations. Storage, date comparisons, and raw source text are not changed; unknown or incomplete values remain unaltered.

## Persistence

The user-data store (`%LOCALAPPDATA%\URV`) is primary for migrated preferences and for consolidated user configuration in `settings.json` under `user_settings`: workspace registrations and session, library roots, linked folders and files, license tier, DMS profiles and sources, feature flags, display content areas, relevance settings, and the link-project folder. QSettings remains the legacy fallback and a mirror for those values. The store is also primary for UUID-backed entity overlays, notes, statuses, hidden records, and the identity registry; full backups and restore policy are separate, internal-only capabilities. Remaining legacy data and the Qt window layout byte arrays still use QSettings through the compatibility bridges. Product notes use a separate namespace keyed by the product identity; record-specific keys are derived from normalized paths hashed by `CorrespondenceService`. Source submission files are read-only from URV's perspective.

### Shared regulatory applications

An application's normalized source path remains its canonical identity. One
`LoadedApplicationState` owns its `SubmissionModel`, source tree, record collection,
and retained extraction cache, regardless of how many products reference it.
Existing product `ectd_sources` lists are the many-to-many edges, serialized in
`workspace/applications`; duplicates are rejected within a product, not across
products. Generic registered application models use the existing registration
format. Existing single-product workspaces require no migration.

`product_parent` identifies only the primary physical backing-tree location.
`ProductNavigatorModel` projects lightweight `NavigatorOccurrence` indexes containing
the canonical source index and product context. Chronology View sorts shared records
alongside the product's other applications; Current View projects application
branches. Both map back to the same source objects. Selection, search reveal,
folder actions, relevance decoration, and removal preserve the product context.
Application overrides are keyed by application/source identity and therefore
update every occurrence. Product notes, identifiers, and relevance settings remain
product-owned.

Removing one edge preserves shared corrections and linked-source settings.
Removing a product retains applications still referenced by another product,
moving the canonical backing tree when necessary. Workspace/session writes use
the existing synchronized settings transaction before changing live membership.
Snapshots retain one application state and all product child lists, with one
primary physical parent; no new snapshot schema or identity store is introduced.
Refresh remains the explicit external-change boundary.
