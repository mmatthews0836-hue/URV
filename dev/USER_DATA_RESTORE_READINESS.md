# User data backup and restore readiness

## Assessment

The new primitives preserve the **currently migrated Phase 2, 3 and 5
categories** in a snapshot and provide post-shutdown coordination for a
dedicated worker. The process tests demonstrate that a worker waits for the
old process and rejects another live session. They do not prove safety against
unregistered writers, arbitrary native threads, hardware power loss, or a
future caller that bypasses the protocol.

**Phase 6D is not yet ready to ship.** It must launch and supervise the
dedicated worker, handle cancelled shutdown, persist a safety backup, validate
the archive and destination, and restart only after the worker exits. The
existing transaction can still be called directly; the new protocol is not
automatically enforced for such callers.

## Snapshot scope and precedence

`materialize_snapshot()` returns bytes for the eight files registered in
`restore_transaction.FILES`: manifest, settings, notes, records, products,
applications, identity registry and restore state. It reads a stable store
and a fresh QSettings profile supplied by the caller; it does not modify
either. It rejects missing, linked, malformed or unsupported files and invalid
legacy values rather than creating a success-shaped partial snapshot.

| Category | Legacy inputs materialized |
|---|---|
| Settings | Navigator column layout; display panel expansion; search scope; UI zoom; window geometry, dock state/version, viewer dock state and bookmark width. |
| Notes | Product, record and sequence notes, including empty strings and stored null tombstones. |
| Records | Record and sequence statuses and hidden-record entries. |
| Products | Product display name, summary name and ID overrides, product aliases and UUID order, and registered product name, type and ID; local-application product IDs. |
| Applications | Registered and local-application display names; application ID, sponsor, country, indication and status overrides, including product-only objects. Existing application notes already in the store are retained. |
| Identity | Existing UUIDs and aliases are retained. Missing product/application UUIDs are allocated in the copied registry using the existing path-hash alias. Orphaned overrides are retained without requiring the source to exist. An application UUID used for product-only overrides is a compatibility identity, not a claim that a source application exists. |

Store values take precedence. Category authority suppresses legacy fallback,
including on absent values; product authority also blocks legacy product notes.
Product-only application-style fields remain legacy-only in normal
non-authoritative use and in older authoritative stores without the
`_product_only_overrides_authoritative` marker. A materialized snapshot
sets the marker; after applications become authoritative, these fields read
the restored application overlay and new edits dual-write both stores.
Source-derived cached product IDs for ordinary scanned applications are not
promoted as user edits.

Qt can reject syntactically valid window-state bytes at runtime. If a
non-authoritative store and QSettings contain different window-layout bytes
or state versions, snapshotting stops instead of guessing which layout is
effective. The user must resolve that conflict before backup. An orphaned
application override also fails if its authority or precedence cannot be
distinguished safely from a product-only override. Conflicting stored
product-only overrides and invalid stored preferences or hidden records are
likewise preserved in place and cause snapshotting to fail, even if the GUI
would fall back to QSettings. Semantic
hidden-record and navigator-layout validation use the existing validators.
The navigator snapshot uses Qt's current default maximum section width of
1,048,575; review this invariant if URV changes the header limit or Qt.

This is **not a backup of all URV user data**. Workspace registrations and
source associations, linked folders/files, relevance dismissals, other
QSettings-only preferences and metadata, the separately selected
`urv-links.sqlite3` database, caches and workspace snapshot databases are not
included. Some registration fields are read to materialize the listed entity
overlays; the registrations themselves are not restored. Links and identity
mappings must be kept consistent; restoring an old registry without the
separately stored link database requires further Phase 6D design. No source
regulatory content is included.

## Known writers and their boundaries

| Writer | Destination / trigger |
|---|---|
| [UserDataManager](user_data_manager.py) | Creates the eight store files and provides atomic JSON writes; preference section updates write settings.json. |
| [PreferenceSettings](user_preferences.py), [desktop_app.py](desktop_app.py) | Lazy migration and dual writes of preferences; close events save geometry, dock layouts and workspace state, and pending column timers may save. |
| [ReviewDataBridge](user_review_data.py), [correspondence.py](correspondence.py), [hidden_records.py](hidden_records.py) | Lazy/eager migration and dual writes of notes, statuses and hidden records. |
| [EntityDataBridge](user_entity_data.py), [product_identity.py](product_identity.py), [product_relevance.py](product_relevance.py), [workspace_applications.py](workspace_applications.py), [desktop_app.py](desktop_app.py) | Entity migrations and edits, product names/IDs/aliases, application overrides, and registration/session values in QSettings. |
| [IdentityRegistry](identity_registry.py), [desktop_app.py](desktop_app.py), [record_links.py](record_links.py) | UUID creation and alias registration during scans, navigator construction, entity access and link resolution. |
| [RestoreAuthority](restore_authority.py) | restore_state.json policy changes. |
| [SessionManager](session_manager.py) | sessions.json leases and maintenance locks; deliberately excluded from snapshots. |
| [RestoreTransaction](restore_transaction.py) | Transaction journal, staged/before images, target files, rollback history and recovery. |
| [display_preferences.py](display_preferences.py), [non_ectd_folders.py](non_ectd_folders.py), [leafy_assistant.py](leafy_assistant.py), [record_link_ui.py](record_link_ui.py) and [desktop_app.py](desktop_app.py) | Additional QSettings-only options, linked source configuration, project location, suggestions and workspace/snapshot flags; outside this snapshot's categories. |
| [record_links.py](record_links.py), [workspace_snapshot.py](workspace_snapshot.py), [metadata_cache.py](metadata_cache.py) | Separate link project and SQLite snapshot/cache files, not included in the eight-file snapshot. |

GUI callbacks, timers and thread-pool tasks can initiate writes; `closeEvent`
itself writes settings and may reject closing. The known search, summary,
health, PDF, DOCX and relevance worker processes operate on
requests/results rather than opening the user store; callbacks in the GUI may
subsequently write. This inventory covers the active desktop code, not
archived versions, external programs or arbitrary future plugins.

## Coordination contract

1. Capture the registered GUI session using `capture_session()` before
   requesting an ordinary close. Cancel the operation if closing is rejected.
2. Launch a fresh, dedicated worker with that captured process identity. It
   must wait for the **process**, not merely the window or event loop, to exit.
   `quiescent_session()` verifies host, PID and process-birth identity and
   refuses uncertainty or timeout. A fresh worker has no GUI state or pending
   parent threads; the API additionally rejects an existing Qt application,
   other Python threads and active Qt thread-pool work.
3. The worker opens the same persistent QSettings profile, registers its own
   session, and checks for other live or unverifiable sessions. It does not
   recreate missing required store files. Snapshotting holds the coordination
   guard and backup lock, preventing new registered sessions until its bytes
   are captured.
4. The eventual 6D caller must validate input and create a durable safety
   backup from a quiescent snapshot. `restore()` invokes the existing
   transaction, which rechecks sessions while holding its own guard and lock.
   Another instance starting between snapshot and restore therefore causes
   restore to fail rather than race it.
5. After successful restore, terminate the worker before restarting URV. Never
   return to a stale GUI or reuse its settings/models. Propagate errors and
   preserve recovery evidence.

The guard coordinates registered current-version sessions, not older URV
versions, direct JSON/QSettings writers or arbitrary detached processes.
`QThreadPool` and Python-thread checks do not enumerate every possible native
thread. The dedicated worker must therefore be launched as a clean process
whose code is limited to this operation; callers must ensure external writers
are stopped. No archive, safety backup, worker launcher, UI or restart is
implemented in this prerequisite phase.

## Validation

Focused tests cover legacy-only values and UUIDs, tombstones and authority,
orphaned overrides, product-only edits, invalid JSON and layouts, no live-store
mutation, and a transaction restore with unchanged source bytes. Separate
process tests exercise shutdown ordering and contention. See
[test_backup_snapshot.py](test_backup_snapshot.py),
[test_restore_readiness.py](test_restore_readiness.py), and
[test_user_entity_data.py](test_user_entity_data.py). These are simulations,
not real power-loss tests or a complete Phase 6D end-to-end backup test.
