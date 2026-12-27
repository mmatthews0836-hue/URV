# Feature Roadmap

This roadmap consolidates explicit unchecked items in `PRODUCT_VISION_AND_LOG.txt` and recent user priorities. Time horizons are planning groupings, not committed release dates. Implemented capabilities are tracked in [CURRENT_STATE.md](CURRENT_STATE.md).

## Near term

- Finish consistent URV product branding, including source UI identity and rebuilt distribution.
- Extend Regulatory Submissions Report with print support and richer lifecycle status; PDF/Excel/CSV export and Planned status are implemented.
- Standardize date presentation across Regulatory Summary, submission-date editing, and navigator.
- Revisit application search UX and correctness.
- Extend the existing deployment/Display controls as new optional capabilities arrive; planning record availability and default-on behavior are implemented.
- Complete pre-release security review, rebuild the executable, and finish a user manual.

## Mid term

- Extend the implemented indexed sequence and PDF comparisons with lifecycle-aware and additional document-type comparisons.
- Broaden dataset exploration beyond the implemented STF study navigation, structured previews, linked-document search, lifecycle history and inventory exports.
- Add application metrics and viewer diagnostics for missing PDFs, dataset files, and XML findings.
- Support correspondence highlighting, reminders and advanced planning workflows for linked content.
- Add module-to-PDF compilation if technically and legally appropriate.
- Build preference controls for date format, appearance, branding, and PDF viewing options.
- Add SPL and ClinicalTrials.gov structured-data viewing.
- Improve structured regulatory tracking such as CMC changes, stability, protocol milestones, and labeling checks.

## Long term

- Further eCTD 4.0 lifecycle and regional support, non-U.S. regional content, and NEES viewing; initial read-only v4 browsing is implemented.
- Publishing Workbench progression: sequence/submission planning and metadata editing; package generation; formal validation; publishing.
- AI-assisted due diligence, application/sequence summaries, and regulatory strategy recommendations, with explainability and appropriate user controls.
- Explore integrations such as Accumulus Technologies only after requirements and external dependencies are understood.

## Product and licensing exploration

The product vision proposes an exploratory free/licensed split. Candidate free capabilities include NEES support, document search, unlimited applications/sequences, basic reports, Regulatory Summary, and notes. Candidate licensed capabilities include correspondence, broader search, advanced reporting/metrics, automated reports/reminders, and future-submission planning. This is an idea in the vision document, not an approved pricing, licensing, or feature-gating decision.

## Not included in current scope

Formal submission validation, automatic source-content modification, guaranteed regulatory conclusions, and unattended AI decisions are not current deliverables. Any future validation/publishing work should be a separately scoped product effort.

## Regional XML enhancement (RXML-2 to RXML-7)

Planning record established 2026-12-27 from the RXML-1 architecture assessment. Work proceeds one phase per authorization; RXML-2 is the only authorized phase at recording time.

Objective: region-agnostic interactive regional XML tables of contents that reuse the existing index.xml viewer experience. The shared framework separates format detection, region-specific parsing adapters, a common TOC representation, shared rendering, secure document-link resolution and Navigator integration. Operation stays read-only, source files are never modified, XML parsing stays bounded and entity-disabled, existing eCTD behavior is preserved, the US-only Published Output Check is unchanged, and eCTD v4 regional support stays out of scope unless separately authorized.

Navigator placement: each recognized regional XML appears as the first child under Module 1: Administrative Information, labelled from the detected region (for example, "Regional Table of Contents (US)"). Unknown regions use a neutral label such as "Regional Table of Contents". The existing index.xml TOC remains immediately after Module 1 at sequence level. Recognition must not depend only on file name or folder location.

- **RXML-2 — Shared TOC rendering foundation.** Extract reusable TOC rendering from `ectd_toc.py`; separate XML parsing from presentation; preserve the Section/Leaf model, clickable document links, View Source, secure path resolution and `document_requested` signaling; keep index.xml appearance and behavior unchanged; do not add regional XML rendering yet. Status: complete (2026-12-27).
- **RXML-3 — Regional XML format detection.** Introduce content-based detection evidence (namespace, root element, DTD/schema version) with file and directory names as supporting hints; return region, format, version, evidence and confidence; add an extensible adapter registry; unknown formats must not be classified as supported; no Navigator or Viewer changes. Status: implemented as independent infrastructure (2026-12-27); production detection paths are unchanged.
- **RXML-4 — Interactive US regional XML viewer.** Implement the first adapter with the shared framework; preserve FDA metadata extraction and existing US regional expansion; add a regional TOC under Module 1 with View Source and clickable links; resolve references from the regional XML location; avoid duplicate unindexed regional entries. Status: implemented and covered by focused tests (2026-12-27).
- **RXML-5 — Regional folder and unindexed classification.** Correct the confirmed folder-pruning gap where fully indexed regional folders stay under Unindexed Files; preserve genuinely unindexed documents, technical-file visibility, nested folders and all existing navigation behavior; do not assume `m1/us`.
- **RXML-6 — Non-US regional XML support.** Determine real formats from representative or authoritative sample files; add EU, Japan, Canada and other adapters incrementally; reuse the common model and renderer; document exactly which formats and versions were validated; keep a safe fallback for unknown formats.
- **RXML-7 — Regression validation and documentation.** Run existing eCTD and regional tests; validate index.xml TOC, regional TOC navigation, US metadata, chronology, Current View, document opening, technical-file visibility, unindexed classification, malformed input and source preservation; update technical documentation, inventory tests and document supported regions, versions and limitations.

Each phase stops for separate authorization and reports confirmed findings separately from assumptions and unresolved issues.

### RXML-3 regional XML detection (implemented infrastructure)

`regional_detection.py` provides `detect_regional_xml(path)`, `detect_regional_root(root, source_path=...)`, structured `RegionalDetectionResult` values and an extensible `RegionalFormatRegistry`. The module is independent infrastructure: no Navigator, Viewer, index.xml TOC, regional expansion, metadata, chronology, Current View, unindexed classification or Published Output Check path calls it yet.

- **Evidence and precedence.** Content evidence is primary: XML root local name plus namespace, then `dtd-version` when present. Filename and directory context (for example `m1/us`) are recorded as supporting hints only. A matching content signature establishes a recognized format even when the filename is nonstandard. A known filename hint that disagrees with recognized content returns `CONFLICTING`, not a name-based classification. Directory disagreement is recorded as a warning while content still decides. Root and namespace must both match; matching only the root local name without the required namespace returns `UNKNOWN`.
- **Recognition states.** `RECOGNIZED` means a registered format signature matched. `UNKNOWN` covers unrecognized regional XML, nonregional XML, missing namespace on a US-like root, unexpected root elements and unsupported versions. `CONFLICTING` covers a filename hint that suggests a region while the XML content does not match it, or content that matches a region different from the filename hint. `INVALID` covers missing files, path rejection, oversized input, unsafe entities/DTDs and malformed XML. No region or format is assigned for `UNKNOWN`, `CONFLICTING` or `INVALID`.
- **Adapter registry.** `RegionalFormatRegistry` stores format definitions by root local name plus namespace and stores optional adapter registrations separately. A format can be recognized without an adapter; an adapter can be available without being validated. Results expose `adapter_id`, `adapter_available` and `adapter_validated` so recognition is not treated as support. RXML-3 registers only the US format and no parser adapter; RXML-4 adds the US adapter through this registry without changing detection rules.
- **Validated US detection rules.** Registered format `us-fda-regional`, region `US`: root local name `fda-regional` with namespace URI `http://www.ich.org/fda` in any prefix or default-namespace form. Missing `dtd-version` is recognized with no version. Present `dtd-version` is reported verbatim; `3.2` and `3.2.2` are treated as known values; other values are reported with a warning, and `4`/`4.0` return `UNKNOWN` because existing Published Output Check logic treats those as not a US FDA eCTD v3 regional backbone. No DTD or schema validation is performed. Existing production US expansion, metadata, dates, application identifiers and lifecycle behavior remain unchanged and still use `ectd_index.py` and `desktop_app.py` directly.
- **Security boundaries.** File detection uses `local_path` plus URV's `input_limits.parse_xml` (defusedxml, entities and external references disabled, 64 MiB size limit, depth 128, 500,000 elements). External DTDs are not fetched. Detection only reads the file and never writes source XML. Error messages do not include parsed entity content.
- **Unknown and unsupported formats.** Unknown, conflicting and invalid results are returned as data and never claim support. Generic XML viewing, unindexed handling and all existing application behavior are unchanged. Filename hints for `eu-regional.xml`, `jp-regional.xml` and `ca-regional.xml` mirror existing Published Output Check naming and are used only to detect conflicts; they do not imply EU, Japan or Canada support.
- **Remaining limitations.** Only US FDA v3 regional XML is recognized. Version validation is limited to the existing 4/4.0 exclusion and does not validate DTDs or schemas. Non-US formats, eCTD v4 regional XML and production non-US adapters remain for later authorized phases. Unknown non-US filename conventions are not inferred.

### RXML-4 regional XML adapters and shared viewer (implemented)

`regional_adapters.py` defines the Qt-free adapter interface, `RegionalTocDocument` result, `UsFdaRegionalAdapter`, `RegionalAdapterRegistry`, sequence reference discovery and the explicit link boundary helper. `regional_toc_view.py` defines `RegionalTocPreview`, which subclasses the shared `TocPreview` renderer from RXML-2. `ectd_labels.py` provides Qt-free section label formatting reused by `ectd_toc.py` and the US adapter. `toc_view.py` supports optional metadata rows and warnings without changing index.xml output.

- **Common adapter interface.** Adapters expose `adapter_id`, `format_id`, `region`, `region_name`, root local name, namespace, wrapper-path handling, label formatting, optional metadata summary and `build_document(...)`. Adapters return common `Section`/`Leaf` nodes with `source_path` preserved. Parsing has no Qt dependency. `RegionalAdapterRegistry` ties adapters to the RXML-3 format registry and marks adapter availability and validation separately from format recognition. Registration rejects adapters that do not match the registered root, namespace and region.
- **US adapter.** `UsFdaRegionalAdapter` reuses `ectd_index._parse_element` for the hierarchy and `ectd_index._parse_fda_metadata` for optional FDA metadata summary. It applies the existing FDA wrapper paths (administrative chain and direct `m1-regional` wrapper), formats `fda-regional` as "United States FDA", preserves leaf titles, `xlink:href` values and source XML paths. Existing production US regional expansion in `ectd_index.parse_index`, FDA metadata extraction, dates, application identifiers and lifecycle behavior are unchanged. The US adapter is registered as available and validated in the default adapter registry.
- **Shared regional viewer.** `RegionalTocPreview` accepts a detected descriptor, a registered adapter, an XML path and an explicit boundary. It shows Table of Contents and View Source tabs, adapter-formatted hierarchy, optional metadata rows, adapter warnings, clickable document links and readable missing/unsafe/error messages. It does not check US region, filenames, `m1/us`, `fda-regional`, FDA metadata or FDA section names.
- **Link resolution.** Links resolve relative to the regional XML file's actual directory using existing `file_security.relative_reference`, with the containment boundary set to the nearest numeric eCTD sequence folder containing `index.xml` or `submissionunit.xml` (otherwise the regional file's folder). Absolute, remote, escaping and cross-sequence references are rejected. No new path weakening was added.
- **Navigator integration.** Recognized regional XML files with an available adapter are discovered from loaded sequence nodes through detection and the adapter registry. Each appears as the first child under Module 1 with the adapter region label, for example "Regional Table of Contents (US)"; duplicate base labels are qualified by the relative regional path so multiple references keep distinct identities. The node references the original XML path and sequence. Existing index.xml TOC placement after Module 1 is unchanged. Recognized supported regional XML files are excluded from the Unindexed Files and Folders group so the new TOC entry does not duplicate them; general folder pruning is left for RXML-5.
- **Viewer dispatch.** The Viewer checks existing STF, ICSR, SPL and index.xml/define.xml routes first. Recognized regional XML with an available adapter opens `RegionalTocPreview`. Conflicting results keep generic XML preview and show a status message. Invalid XML with a regional filename shows a safe error. Unknown or unsupported regional XML keeps generic XML handling. Nonstandard regional filenames are recognized by content when an adapter is registered. Recognition without an available adapter does not insert a Navigator TOC item or open the regional viewer.
- **Mock non-US adapter validation.** Tests register a test-only `zz-regional` adapter/format with a different root, namespace, region, filename, directory layout, wrapper path and section labels. They verify rendering, link resolution, Navigator placement and labels, absence of FDA metadata requirements and absence of US wrapper rules. The mock adapter is not registered in production.
- **Implemented and tested support.** US FDA regional XML with root `fda-regional` and namespace `http://www.ich.org/fda`; `dtd-version` 3.2 and 3.2.2 are known, missing version is accepted without a version claim, and 4/4.0 is not treated as supported. Validation is source-side/offscreen only; native Windows UI and real-world submissions are not validated.
- **Future planned support.** Production EU, Health Canada, Japan PMDA and other regional adapters require real or authoritative sample files and separate authorization. eCTD v4 regional support remains out of scope. General regional folder pruning remains RXML-5.
