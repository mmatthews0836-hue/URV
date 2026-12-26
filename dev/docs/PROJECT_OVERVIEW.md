# URV Project Overview

## Purpose

URV (Universal Regulatory Viewer) is a Windows desktop application for navigating and reviewing regulatory submission content. Its goal is to help regulatory affairs and operations staff, consultants, and small biotech teams understand an application's structure, history, documents, and selected clinical and safety data more quickly.

## Current supported content

- **eCTD:** Loads v3.2.2 `index.xml` and initial v4.0 `submissionunit.xml` sequences, including mixed applications, into the historical Chronology View. The derived Current View applies only to v3-only applications.
- **Non-eCTD records:** Associates multiple folders with an application. Chronology View interleaves dated folder events and loose files with eCTD sequences while preserving each folder event's nested contents. Files can be listed regardless of extension.
- **Clinical data:** Parses Define-XML 2.0/2.1 dataset and variable metadata. Pure-Python SAS XPORT V5/V8 previews provide a read-only table and Dataset Summary with sizes/counts, metadata-derived dataset type/descriptions/labels and related records. Ambiguous padding counts are reported as ranges. Statistics/profiling and binary content search are not implemented; external opening remains available with confirmation.
- **Study Tagging Files:** Reads ICH STF study IDs, titles, categories and tagged backbone references. Optional Study View, structured/XML previews, linked-document search and a separate Study Inventory Report expose study organization and document lifecycle history without authoring source files or validating submission compliance.
- **Safety reports:** Recognizes ICH E2B(R3) XML and presents selected case information as a human-readable report with raw XML access.
- **Documents:** Embeds PDF viewing, navigation, search, and text selection. DOCX and common text formats have extracted-text previews; EML messages show headers, body text, and attachment names. Other listed formats can be opened through the Windows default application.

See [Non-eCTD Content - Supported File Types.txt](../Non-eCTD%20Content%20-%20Supported%20File%20Types.txt) for exact preview and search behavior.

## Major capabilities

- Multi-application library and top-level application navigator.
- eCTD sequence history, document links, lifecycle operations, and a derived Current View.
- Regulatory summaries, editable user notes/overrides, and source metadata.
- Linked folders with navigation, search and local metadata, including legacy folder roles.
- PDF bookmarks, links, search, text selection, tabs, detached document windows, and a dock titled **Viewer**.
- Application-wide search across loaded applications and enabled non-eCTD content.
- Define-XML dataset inventory/detail views, variable tables, and associated document links.
- STF study-centric navigation, clickable document inventories, sequence-specific history and Study Inventory Report exports (PDF/Excel/CSV).
- E2B(R3) safety report view, bookmarks, and syntax-highlighted/searchable raw XML.

## High-level system

URV is a Python/PySide6 desktop application. XML and document parsers feed Python data models; `desktop_app.py` assembles these into the navigator, viewer, summaries, search, and dialogs. QSettings stores user preferences and per-record overrides. Parsing and search work is partly moved to worker threads or subprocesses to keep the interface responsive.

## Current scope

The current product is a local review and navigation tool, not a formal eCTD validator or guarantee of regulatory acceptance. The application does not author or modify source submissions. Broad regulatory intelligence, advanced planning workflows, publishing, and validation remain future product ideas.

User-facing application titles use URV branding. The legacy QSettings namespace remains unchanged to preserve existing user data. Packaged executables may not reflect current source changes and must be rebuilt separately.

## Project memory

These documents are the authoritative development handoff. Begin future sessions by reading [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md), [CURRENT_STATE.md](CURRENT_STATE.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [SESSION_HANDOFF.md](SESSION_HANDOFF.md).
