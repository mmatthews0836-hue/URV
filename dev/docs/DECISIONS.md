# Decisions

## 2026-12-31 — URV licence: GPL-3.0-or-later plus commercial licence option

Decision: Keep the public URV licence as GPL-3.0-or-later. Add a commercial dual-licence option: the copyright holder (Michael Matthews) may also offer URV, including URV.exe, under a separate written commercial licence. Add root `COMMERCIAL-LICENSING.md` and `CONTRIBUTING.md` (contributor licence agreement), and state the option in `README.md`, the About dialog, and the notice-package text.

Reason: The owner wants URV free software now and wants the option to sell copies of the executable later. The GPL already lets anyone sell copies, but those copies carry GPL rights and source duties. A separate commercial licence is the route to proprietary or otherwise non-GPL sales. GPL grants already made cannot be withdrawn.

Impact: Existing GPL copies, including candidate-003 and its frozen notice package and archive, stay under GPL-3.0-or-later and do not change. A source-only wording change post-dates candidate-003; a new build and signature are needed before an executable carries the new notice. A commercial licence covers only the copyright holder's code; third-party terms still apply (Qt/PySide6/shiboken6 LGPL-3.0 or a commercial Qt licence, Microsoft runtime, notices), and the commercial/proprietary route needs counsel review (D-3, D-4, D-5). F-07 remains PARTIALLY RESOLVED. Outside contributions require the written contributor licence agreement in `CONTRIBUTING.md`. This is a licence decision, not legal advice or clearance.

## 2026-12-29 — URV licence: GPL-3.0-or-later (open source)

Decision: License URV under the GNU General Public License, version 3 or (at your option) any later version (`GPL-3.0-or-later`). The full licence text is in the repository root `LICENSE`. Copyright (C) 2026 Michael Matthews.

Reason: The owner chose open source. A GPLv3-compatible copyleft licence supports the Qt/PySide6 open-source route and requires people who distribute modified URV to provide the source under the same terms.

Impact: Resolves the owner decision in finding F-07 and selects the open-source route for the Qt/PySide6 work in F-01. Technical licence-compatibility inventory and source-publication readiness were completed on 2026-12-29 (all locked runtime components have permissive, LGPL/GPLv3-option, or bootloader-exception terms (Microsoft runtime under D-5); candidate-001 contains no GPL-only Qt modules). On 2026-12-29 the GitHub repository was made public; GitHub metadata reports private: false and visibility: public, an anonymous read succeeds, and main is at 1130ed6 with source, LICENSE, README licence text, DECISIONS, build instructions, and the F-02 to F-07 compliance records. This is a licence decision, not legal clearance: counsel review of licence compatibility (D-3) and the rest of the F-01 Qt materials remain open. F-07 is partially resolved only for D-3 counsel review.

## 2026-11-24 - Metadata-only planning in the application lifecycle

Historical decision (superseded): Store metadata-only planned activities locally with stable UUIDs and insert them into the application timeline. Submission Planning now uses a linked folder; legacy local data remains untouched.

Reason: The user requested one lifecycle for actual and future activities and explicitly chose to preserve Current View grouping. Planning metadata must not fabricate source documents or alter submissions.

Impact: Planning deployment and Display defaults are now true, per the user's confirmed choice; explicit existing settings still win. Search handles plan IDs/metadata separately from document extraction, and reports/export rows use Planned status without assigning an actual source classification. Existing source filters apply to actual records; plans are included for selected applications when the Planning Display area is enabled. The old Coming Soon node/pane is removed. Advanced planning/edit/delete/publishing workflows remain future work.

## 2026-11-14 — Chronological regulatory events

Decision: Chronology View interleaves eCTD sequences with Non-eCTD events. Each immediate source-folder subfolder is an event preserving its descendants; loose root files are individual events. Current View retains source-folder hierarchy directly under the application.

Reason: A unified chronological history should retain each regulatory event's contents rather than separate records by source.

Impact: Folder events use saved dates or folder modification dates, and undated events sort last. Regulatory Summary Record Format identifies eCTD or Non-eCTD; technical File Format and editable Source Type remain separate. The report's technical Type values and persisted data are unchanged.

## 2026-11-14 — Consolidate Correspondence into Non-eCTD Records

Decision: Use one Non-eCTD Display area with multiple independently enabled per-application source folders. Migrate both legacy folder settings without deleting their keys, preserving folder enablement and the former Correspondence deployment/Display restrictions.

Reason: Correspondence is a subset of non-eCTD content; users need multiple organized sources without losing existing classifications or settings.

Impact: Source Type remains an editable classification and Content origin identifies Non-eCTD Records separately. Search, reports, summary extraction and source protection use the configured folder list. The legacy Correspondence flag and Display value are migration inputs, not ongoing module switches.

## 2026-11-14 — Single-file windowed releases

Decision: Produce `dist/URV.exe` using PyInstaller's one-file Windows GUI bootloader, with a bundled original application icon, designated resource directories and dependency-locked isolated builds. Use a runtime hook to restore inherited worker pipes rather than keeping a hidden console.

Reason: A truly console-free executable must preserve the existing QProcess JSON search protocol; changing only the spec's console setting would break it.

Impact: Main GUI streams go to the OS null device; workers require valid inherited pipes and keep their security limits. The single file extracts runtime DLLs temporarily. Static PE/resource checks and source/Pythonw tests are mandatory but do not replace trusted signing and approved frozen-runtime testing. Existing beta/security outputs remain separate.

## Security boundaries and release policy

Decision: Restrict runtime repositories/references to local, contained filesystem paths; prohibit exports into any loaded/configured source root; render untrusted metadata as text; and retain only source-free application diagnostics. Share atomic export handling so outside hard links cannot overwrite repository inodes.

Reason: Source content must not cause network credential disclosure, read unrelated files, alter repository content through exports, or place sensitive record values into diagnostics.

Impact: Network repositories, external links, oversized inputs and expensive worker jobs can now fail explicitly. Local notes remain separate plaintext annotations. Dependency-locked minimal Windows candidates require trusted signing and approved packaged/runtime/network verification before distribution; successful compilation is not release approval. Resource controls do not replace OS read-only permissions or native-parser isolation.

## Navigator Display versus deployment availability

Decision: Persist user Display selections separately from internal startup feature flags. Hide controls for deployment-unavailable modules; allow users to deselect eCTD without introducing an eCTD deployment flag.

Reason: Users need runtime control over loading and search without changing administrator/deployment policy or source data. The user explicitly chose to close affected main and detached Viewers when disabling an area.

Impact: Effective selections gate services and content producers. eCTD-off applications retain lightweight folder identity, optional boundaries remain folder-based rather than Source Type-based, and derived summary caches are content-profile-specific. Planning has only a deployment-gated, opt-in Coming Soon pane.

## Internal optional-module boundaries

Decision: Use startup QSettings feature flags and separate associated folders for Non-eCTD and Correspondence; eCTD is always enabled.

Reason: Source Type is often inferred only after reading a file, so classification cannot prevent disabled-module scanning. The user selected independent folder boundaries and compatible defaults (Non-eCTD/Correspondence enabled, Planning disabled).

Impact: The legacy folder remains Non-eCTD; Correspondence uses a new internal namespace. Shared eCTD metadata persistence is independent of optional scanning services. Existing record classification/overrides are retained; flags have no end-user controls. Planning has no business functionality; its gated Display placeholder is described above.

## 2026-11-06

Decision: Separate the UI-facing submission model from eCTD parser structures.

Reason: Keep application logic less coupled to eCTD version-specific XML structures and leave room for future format support.

Impact: `ectd_index.py` parses source indexes; `submission_model.py` adapts them into UI-independent models. This is not itself eCTD 4.0 support.

## 2026-11-07

Decision: Keep historical sequence data intact and derive Current View from lifecycle operations.

Reason: Reviewers need both the submitted history and an at-a-glance current document set; unresolved lifecycle references must not be silently guessed.

Impact: `document_lifecycle.py` computes a projection and warnings. Chronology View remains available. Current View is incomplete when lifecycle references cannot be resolved.

## 2026-11-07

Decision: Treat Application Health Check as a practical review aid, not a formal validator.

Reason: The implemented checks are heuristic and cover only selected structure, document, PDF, lifecycle, and metadata conditions.

Impact: UI/help and CSV findings must not imply regulatory acceptance or standards conformance.

## 2026-11-08

Decision: Use a common Regulatory Summary model for non-eCTD files and folders.

Reason: Correspondence and other local regulatory records need the same editable, persistent review metadata.

Impact: `RegulatorySummaryRecord` and `CorrespondenceService` supply shared values and per-record QSettings overrides. Record Format is now derived/read-only; legacy classification data is kept separately for compatibility.

## 2026-11-08

Decision: Render recognized E2B(R3) ICSR XML as a human-readable case report by default, with Raw XML as a secondary view.

Reason: Safety case review is more useful in a structured view than in raw XML while preserving source access.

Impact: `icsr_reader.py` extracts selected fields and the viewer supports report bookmarks and raw-source search. It does not resolve MedDRA terminology or perform formal E2B validation.

## 2026-11-08

Decision: Remove the artificial application-container node from the navigator.

Reason: Applications should appear directly at the root and the tree is intended to support multiple regulatory content types.

Impact: Each loaded application is a top-level tree item; application discovery is based on typed item payloads and loaded state.

## 2026-11-08

Decision: Use a document-stack icon for non-eCTD folders and retain the existing folder icon for eCTD structure.

Reason: Distinguish collections of external regulatory records from the eCTD submission hierarchy.

Impact: Navigator icon assignment is based on non-eCTD folder payloads; eCTD application, sequence, and section icons remain unchanged.

## 2026-11-09

Decision: Use URV (Universal Regulatory Viewer) as the product name and shorten the Viewer dock title to “Viewer”.

Reason: The intended scope now includes non-eCTD content and multiple regulatory record types, and the dock label should be concise.

Impact: The in-app dock title is “Viewer”; source branding, settings identity, and existing distribution have not yet been comprehensively renamed to URV.

## 2026-11-09

Decision: Build reports around reusable UI-independent report data and a shared tabular viewer, starting with the Regulatory Submissions Report.

Reason: Future report types and export formats should not depend on one report's dialog or a table widget's state.

Impact: Report builders produce application-labeled rows and columns. Excel and CSV adapters now consume the generated report snapshot; PDF and print adapters remain future work. The first report uses loaded sequence and enabled non-eCTD file/folder summaries; its Complete status is a temporary placeholder.

## 2026-11-10

Decision: Make Application Library the primary main-toolbar navigation entry and host it in a reusable independent top-level window.

Reason: Application discovery and management should not displace open documents or the main workspace.

Impact: The existing library panel is reused; repeated activation foregrounds the existing window, and closing it leaves the main workspace open. Existing menu actions and underlying navigation remain available.

## 2026-11-10

Decision: Present recognized calendar dates using the shared, locale-independent English `YYYY MMM DD` format.

Reason: Dates should be consistent and unambiguous across URV without changing source data or chronological behavior.

Impact: `date_display.py` centralizes presentation and supported input parsing. Storage and date comparisons remain unchanged; incomplete or unrecognized values and raw source text are preserved.

## 2026-11-10

Decision: Export the generated Regulatory Submissions Report snapshot to Excel and CSV, including application labels.

Reason: Exports should match the generated report's scope and order while remaining useful and safe in spreadsheet software.

Impact: XLSX uses native date cells where representable and literal text cells; CSV is UTF-8 and prefixes formula-like text with an apostrophe. Exports omit on-screen warnings and placeholder-status explanations; PDF and printing remain unimplemented.

## 2026-11-10

Decision: Consolidate search controls and navigation in the Search Results dock, and open ICSR results in the human-readable Safety Report by default.

Reason: Search should be a single workflow, distinct from document viewing, and results should favor the highest-level readable representation.

Impact: Ctrl+F focuses Current Document search in the dock; the Viewer has no duplicate search toolbar. Search results reuse viewers, and ICSR Raw XML remains an explicit option. Broader searches run in a cancellable worker and retain scope-specific candidate selection.
