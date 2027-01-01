# URV User Data Inventory

> This inventory predates User Data Store Phases 1 through 7. Navigator columns,
> Display panel expansion, search scope, UI zoom, window/viewer layout, and
> viewer bookmarks width now use the user store first and continue to fall
> back to and write QSettings. Product, record and sequence notes, record and
> sequence statuses, and hidden records now also use the user store first and
> are mirrored to QSettings. Product and application overlays use UUID-backed
> stores with legacy fallback; record review data still uses its existing
> identities. Link projects now also retain optional UUID endpoint mappings
> alongside legacy IDs and unchanged anchors. Phase 8 (UDP-2) also consolidates
> workspace registrations and session, library roots, linked folders and files,
> license tier, DMS profiles and sources, feature flags, display content areas,
> relevance settings, and the link-project folder into settings.json under
> user_settings, with QSettings kept as fallback and mirror. QSettings is not
> retired. See USER_DATA_STORAGE.txt for details and exceptions. Other entries
> describe the legacy storage examined for this report.

## 1. Executive summary

**Assessment:** URV already persists substantial user data, but it does not yet have the proposed unified user data store or stable, path-independent identities for every product, application, and record. The current native desktop startup uses Qt `QSettings("eCTD Viewer", "eCTD Viewer")`; on Windows this normally means the user registry. An injected INI profile is also supported. User links use a separate SQLite database in a user-selected project folder. Extracted chronology and optional workspace snapshots use separate SQLite caches. See [desktop_app.py:14841](../../../../Desktop/URV/dev/desktop_app.py#L14841), [USER_DATA_STORAGE.txt](../../../../Desktop/URV/dev/USER_DATA_STORAGE.txt), [record_link_ui.py:193](../../../../Desktop/URV/dev/record_link_ui.py#L193), and [metadata_cache.py:187](../../../../Desktop/URV/dev/metadata_cache.py#L187).

**Key findings**

1. Product names, application regulatory overrides, notes, statuses, hidden records, relevance aliases/dismissals, linked folders, navigator columns, and many preferences are already saved. Their continued association is not guaranteed after moves: the common metadata key is SHA-256 of a resolved, case-folded path. [correspondence.py:222](../../../../Desktop/URV/dev/correspondence.py#L222).
2. Locally created products get a UUID-like synthetic *path*, but current downstream identity is still a hash of that path. Source applications and ordinary records are path-based; this is not a general permanent-ID system. [workspace_applications.py:179](../../../../Desktop/URV/dev/workspace_applications.py#L179).
3. There is no identified general-purpose user tag editor, persistent product-relevance assignment editor, named saved-filter feature, general URL-link editor, or user-data archive import/export in the active desktop UI. Study tags are extracted source metadata; relevance review saves aliases and dismissed findings, not an explicit relevant/irrelevant assignment.
4. Current filters, sort and view mode are ordinarily session state. The experimental snapshot can restore them when enabled and compatible, but is invalidated on version/settings changes and is not a durable user-preference store. Search scope is saved; search text is not.
5. Link records have their own UUIDs, but their endpoints use path-based identities; exact anchors also depend on a source version and preview context. Moving or changing a file can make a link unresolvable or require re-anchoring. A backup of settings alone omits the separately selected link database.
6. Missing sources are not equivalent to confirmed deletion. In particular, workspace removal explicitly clears registered folder/file links for removed items even though other metadata is retained. A future cleanup policy must distinguish this deliberate workspace action from rescan, temporary unavailability, and permanent deletion.
7. Source values and display overrides are not the same thing. Several currently editable fields derive from source metadata. A future store must retain the source value separately and label the override; it must never use an override as the authoritative source identifier.

**Scope and method.** The active root-level desktop Python modules were systematically searched for settings writes, SQLite, file writes, editable widgets, model flags, and identity usage; model field declarations were inventoried and relevant implementations traced. The separate `dev/web-demo` was checked. Archived desktop versions, tests, build outputs, bundled third-party code, and mock submissions are not treated as active product features. This is a static architectural inventory, not a line-by-line proof of every possible runtime/plugin path or a runtime test of every control. The desktop source examined includes the pre-existing working-tree changes; no application code was changed for this report. Source line references below are relative to the workspace at review time.

### Reading the tables

* **Q** = current Qt `QSettings` profile; native Windows normally uses the user registry, not the proposed JSON directory. Keys are abbreviated where a prefix is defined below.
* **M** = in-memory model/widget; **S** = optional experimental snapshot cache; **DB** = user-selected `urv-links.sqlite3`; **E** = explicitly chosen export file; **C** = rebuildable cache. `Q + M` means the persisted value is used to populate the model.
* **User data / source metadata / derived data** describes provenance, not whether a display override can exist. A control can display source data while edits produce user data.
* **Editable:** Yes = user can change it in an identified control; Create = enterable at creation but no general later editor was identified; No = no identified user editor; API = persistence capability exists but no user-facing editor was identified.
* **Persist:** Required = preserve explicit user work or essential registrations; Recommended = useful preference/session restoration; Optional = deliberate product choice; No = regenerate or keep transient. These are recommendations, not claims about existing behavior.
* **Risk:** High = incorrect association, destructive loss, security, or compliance impact; Medium = stale/ambiguous state or user-visible loss; Low = presentation-only. Suggested categories are logical, not existing files.
* Prefixes: `A = application_summary/<hash(application path)>`; `R = correspondence/applications/<hash(application path)>/events/<hash(record path)>`; `Seq = correspondence/applications/<hash(application path)>/sequences/<sequence number>`; `P = correspondence/products/<hash(product path)>`; `F = non_ectd_folders/<hash(application path)>`.

## 2. User data inventory

### 2.1 Products, applications, and registrations

| Location | Field | Type | Current storage | Editable | Provenance | Persist | Proposed category | Risk | Notes |
|---|---|---|---|---|---|---|---|---|---|
| New Product | Product name | String | Q `workspace/applications` + M | Create | User data | Required | `products.json` | High | Initial `product_name`; separate from later display-name override. |
| Rename Product | Product display name | String | Q `A/display_name` | Yes | User customization | Required | `products.json` | High | Rename affects displayed product label; do not assume all uses of `product_id` change. |
| New Product | Product ID | String | Q registration + `A/product_id`/legacy override | Create | User data / possibly derived initial value | Required | `products.json` | High | Optional at creation, defaults to name. Existing initialization also recognizes legacy overrides and detected values. No general later editor for this exact field was identified. |
| New Product | Product type | String | Q registration + M | Create | User data | Required | `products.json` | Medium | Free-text creation field; distinct from source document type. |
| Product Details | DSUR due date | ISO date string or empty | Q `A/overrides/next_dsur_due_date` | Yes | User customization | Required | `products.json` | High | Suggestion and user-entered date must remain distinguishable; not evidence of a regulatory deadline. |
| Product Details | Product notes | Multiline string | Q `P/user_notes` | Yes | User customization | Required | `notes.json` | High | Saved separately from record/sequence notes. |
| New Application | Product ID / initial application name | String | Q `workspace/applications` + M | Create | User data | Required | `applications.json` | High | UI labels this field Product ID; do not conflate with source application number. |
| New Application | Description | Multiline string | Q registration/session + M | Create | User data | Required | `applications.json` | Medium | No general later description editor was identified. |
| New Application | Existing application folder | Absolute local path | Q registration/session + M | Create | User configuration referencing source | Required | `applications.json` / `sources.json` | High | Locator, not permanent identity. Choosing/relinking a source must not modify the source. |
| Product / eCTD actions | Product-to-eCTD associations | List of local paths | Q registration `ectd_sources` | Yes | User customization | Required | `products.json`, `applications.json` | High | Add/remove association; paths are currently the association keys. |
| Application regulatory editor | Application ID | Normalized identifier string(s) | Q `A/overrides/application_id` | Yes | User customization over source/derived value | Required | `applications.json` | High | Existing editor requires type and number; an arbitrary display alias such as “COVID Vaccine US License” is not currently accepted. High-confidence source IDs prompt before edit. |
| Application regulatory editor | Sponsor / applicant | String | Q `A/overrides/sponsor` | Yes | User customization over source/derived value | Required | `applications.json` | High | Preserve source sponsor separately. |
| Application regulatory editor | Indication | String | Q `A/overrides/indication` | Yes | User customization over suggestion | Required | `applications.json` | High | Suggestion provenance and user value differ. |
| Application regulatory editor | Country | String | Q `A/overrides/country` | Yes | User customization over suggestion | Required | `applications.json` | High | Not the immutable source region identifier. |
| Application regulatory editor | Current status | String | Q `A/overrides/current_status` | Yes | User customization | Required | `applications.json` | High | Distinct from record status and derived lifecycle status. |
| Application summary | Product name and product ID override slots | String | Q `A/overrides/product_name`, `A/overrides/product_id`; legacy/current reads | API / legacy | User customization or legacy data | Required | `products.json` | High | Preserve existing values during migration; these fields are not both exposed by the current `FIELD_GROUPS` editor. |
| Application library | Library root folders | List of absolute paths | Q `library/root_folders` | Yes | User configuration | Required | `settings.json` / `sources.json` | High | Preserve even when currently unavailable; requires relocation workflow across machines. |
| Startup notice | Automatically search common folders | Boolean | Q `library/auto_search_common_folders` | Yes | User configuration | Recommended | `settings.json` | Medium | Device-specific directories should be re-evaluated on the target machine. |
| Product/application | Linked folders: path | Absolute local path list | Q `F/folders` | Yes | User configuration referencing source | Required | `applications.json` / `sources.json` | High | Folder paths are locators; missing folders remain meaningful registrations. |
| Product/application | Linked folders: enabled / role | Boolean / enum (`non_ectd`, `submissions_planning`, `estar`) | Q `F/folders` | Yes / limited | User configuration | Required | `applications.json` | High | Role may be legacy/configuration-dependent; only one planning folder is allowed. |
| Product/application | Individually linked files | List of absolute local paths | Q `F/files` | Yes | User configuration referencing source | Required | `applications.json` / `sources.json` | High | Paths and associations need relocation and stable target IDs. |
| Legacy correspondence | Folder and enabled | Path / boolean | Q `correspondence[/_content]/applications/<hash>/folder`, `enabled` | API / legacy | User configuration | Required | `applications.json` | High | Legacy migration and recovery must be preserved, not silently discarded. |
| Workspace | Open products, selected application, expanded product roots, local application descriptions | Path lists / strings | Q `workspace/session` | Yes | User session configuration | Recommended | `workspace.json` | High | Normal restoration records product/application-level paths; not every record tab or tree node. |

Evidence: [workspace_applications.py:18](../../../../Desktop/URV/dev/workspace_applications.py#L18), [product_identity.py:91](../../../../Desktop/URV/dev/product_identity.py#L91), [desktop_app.py:1133](../../../../Desktop/URV/dev/desktop_app.py#L1133), [application_summary.py:19](../../../../Desktop/URV/dev/application_summary.py#L19), [desktop_app.py:13750](../../../../Desktop/URV/dev/desktop_app.py#L13750), [non_ectd_folders.py:21](../../../../Desktop/URV/dev/non_ectd_folders.py#L21), [desktop_app.py:6336](../../../../Desktop/URV/dev/desktop_app.py#L6336).

### 2.2 Records, sequences, notes, and review

| Location | Field | Type | Current storage | Editable | Provenance | Persist | Proposed category | Risk | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Record Details | Record notes | Multiline string | Q `R/user_notes`; some eCTD documents use document path key | Yes | User customization | Required | `notes.json` | High | Saved empty note removes key; unsaved editor draft is separate. |
| Sequence Details | Sequence notes | Multiline string | Q `Seq/user_notes` | Yes | User customization | Required | `notes.json` | High | Key is application-path hash plus source sequence number. |
| Record Details | Record status | String | Q `R/status` | Yes | User customization | Required | `records.json` | High | Blank restores default; default is Planned for planning-folder records, otherwise Completed. |
| Sequence Details | Sequence status | String | Q `Seq/status` | Yes | User customization | Required | `records.json` | High | Not the eCTD operation/lifecycle status. |
| Edit Record Details | Title | String | Q `R/title` or `Seq/title` | Yes | User override of source/derived display | Required | `records.json` | High | Keep extracted title separately. |
| Edit Record Details | Record/submission date | ISO date string | Q `R/date` or `Seq/date` | Yes | User override of source/derived date | Required | `records.json` | High | Preserve extracted date, source, confidence and user-entered status. |
| Edit Record Details | Application ID | Normalized string(s) | Q `R/application_id` or `Seq/application_id` | Yes | User override of source evidence | Required | `records.json` | High | Existing validation expects application type/number; source candidate evidence remains separate. |
| Edit Record Details | Author | String | Q `R/author` or `Seq/author` | Yes | User override of extracted author | Required | `records.json` | High | Must not mutate original email/XML/PDF metadata. |
| Edit Record Details | Description | String | Q `R/description`; sequence saves as `Seq/descriptor` | Yes | User override | Required | `records.json` | High | Sequence descriptor has a dedicated edit/reset action. |
| Edit Record Details | Associated sequence(s) | String | Q `R/associated_sequence` or `Seq/associated_sequence` | Yes | User override of source/derived association | Required | `records.json` | High | Display association is not the immutable extracted sequence number or a stable ID. |
| Edit Record Details | Date source | String | Q `R/date_source` or `Seq/date_source` | Yes | User override | Required | `records.json` | High | Do not overwrite or misrepresent actual extraction provenance. |
| Record date review | Date confirmation | ISO date string matching confirmed displayed date | Q `R/date_confirmed` | Yes | User review state | Required | `records.json` | High | Reassess/invalidate appropriately if underlying date/source changes. |
| Edit Record Details | File format | Derived string | M / source-derived | No | Derived data | No | None / `cache` | Low | Field is read-only. Source type is separate. |
| Record/sequence override backend | Type and source type | String / enum | Q `R/type`, `R/source_type`, `Seq/source_type`; legacy values separately retained | API / legacy | User override over source/derived classification | Required | `records.json` | High | Preserve existing values; the current record editor does not expose a general source-type control. |
| Hidden Records | Hidden/unhidden selection | Set of entries with application, kind, key, location, name, type, hidden timestamp | Q `hidden_records/items` | Yes | User customization | Required | `records.json` | High | Applies to file, folder, sequence, section, study, unresolved and embedded kinds. Cascading visibility is derived, not a separate hide. |
| Product Relevance Review | Additional product-name aliases | Ordered unique string list | Q `A/product_relevance` | Yes | User customization | Required | `products.json` | High | Saved when scan starts, not necessarily while text is an unsaved draft. |
| Product Relevance Review | Dismissed conflict IDs | String/hash set | Q `A/product_relevance` | Yes | User review state | Required | `records.json` / `products.json` | High | Finding hash includes path, evidence, and expected names/numbers; rename/move/evidence changes can orphan dismissals. |
| Product Relevance Review | Show dismissed flags | Boolean | Dialog M | Yes | User preference | Optional | `layouts.json` | Low | Reset when dialog is recreated. |
| Product Relevance Review | Findings, evidence, warnings | Structured results | M | No | Derived data | No | `cache` only if desired | Medium | A finding is a suggestion, not an assignment or conclusion. |
| Relevance assignment | Explicit product-to-record relevant/irrelevant assignment | Proposed relationship | Not identified | No | Proposed user customization | Required | `records.json` / `products.json` | High | If introduced, persist assignments; current dismiss action is not equivalent. |
| User record tags | Custom tags and assignments | Proposed strings / set | Not identified | No | Proposed user customization | Required | `records.json` | High | If introduced, persist separately; do not treat STF file tags as user tags. |
| Notes editor | Unsaved note draft | Multiline string | Widget M | Yes | User data not yet committed | Optional | Draft recovery, separate from committed `notes.json` | Medium | Close/hide paths can discard after confirmation; do not silently restore as a committed note. |

Evidence: [correspondence.py:79](../../../../Desktop/URV/dev/correspondence.py#L79), [correspondence.py:234](../../../../Desktop/URV/dev/correspondence.py#L234), [desktop_app.py:1230](../../../../Desktop/URV/dev/desktop_app.py#L1230), [desktop_app.py:13510](../../../../Desktop/URV/dev/desktop_app.py#L13510), [hidden_records.py:13](../../../../Desktop/URV/dev/hidden_records.py#L13), [product_relevance.py:81](../../../../Desktop/URV/dev/product_relevance.py#L81), [product_relevance_ui.py:104](../../../../Desktop/URV/dev/product_relevance_ui.py#L104).

### 2.3 Links and related-record workflows

Suggested Related Records has been removed. Manual record links remain available.

| Location | Field | Type | Current storage | Editable | Provenance | Persist | Proposed category | Risk | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Link project chooser | Link project folder | Absolute local path | Q `record_links/project_folder` | Yes | User configuration | Required until migrated | `settings.json` / migration manifest | High | Database is not automatically inside a central URV folder. Missing project is reported; don't replace it with an empty DB. |
| User Link | Link UUID | UUID string | DB `record_links.id` | No | User-data internal identity | Required | `links.json` or transactional DB | High | Already generated with UUID; immutable, not a source-record ID. |
| User Link | Source and destination record/document identities | Strings + paths | DB `source_record_id`, `target_record_id`, document IDs, encoded anchors | Yes, via re-anchor | User relationship to source | Required | `links.json` | High | Current `record:`/`document:`/`metadata:` identities contain path hashes. |
| User Link | Endpoint location | Record / PDF pages and rectangles / text offsets and digest / table row and column | DB anchor JSON | Yes, via selection/re-anchor | User customization | Required | `links.json` | High | Exact anchors require source stamp; text/geometry may become stale after content changes. |
| User Link | Relationship type | String from relationship table | DB `relationship` | Yes | User customization | Required | `links.json` | High | Predefined choices; backend can register additional relationship types, but no general type-creation dialog was identified. |
| User Link | Label | String | DB `label` | Yes | User customization | Required | `links.json` | Medium | Optional free text. |
| User Link | Created/modified time and user-created flag | Timezone timestamps / boolean | DB | No | User-data provenance | Required | `links.json` | Medium | Preserve immutable creation time and modification history as supported. |
| User Link | Selected text/excerpt, preview digest, source file stamp, anchor context | String / hash / size and mtime / structured data | DB anchor JSON | Selection / re-anchor | Mixed: user selection and source-derived evidence | Required for anchor validation | `links.json` | High | May contain sensitive source text. A stored stamp is evidence, not a globally unique record ID. |
| Create Link | Pending first endpoint and replacement operation | In-memory anchor | Controller M | Yes | User interaction | No | None | Low | Incomplete action; not a committed link. |
| Custom external links | Arbitrary URL/name | Proposed string | Not identified | No | Proposed user customization | Required | `links.json` | High | If introduced, persist separately; existing user links are record-to-record/anchor relationships. |

Evidence: [record_links.py:22](../../../../Desktop/URV/dev/record_links.py#L22), [record_links.py:52](../../../../Desktop/URV/dev/record_links.py#L52), [record_links.py:177](../../../../Desktop/URV/dev/record_links.py#L177), [record_links.py:340](../../../../Desktop/URV/dev/record_links.py#L340), [record_link_ui.py:62](../../../../Desktop/URV/dev/record_link_ui.py#L62).

### 2.4 Navigator, search, layouts, and display

| Location | Field | Type | Current storage | Editable | Provenance | Persist | Proposed category | Risk | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Navigator header | Column order | Ordered field IDs | Q `navigator/columns.order` | Yes | User customization | Required | `layouts.json` | Medium | Current columns: Date, SN, Title, Application ID, Region. |
| Navigator header | Column visibility | Set of field IDs | Q `navigator/columns.hidden` | Yes | User customization | Required | `layouts.json` | Medium | At least one column stays visible. |
| Navigator header | Column widths | Field-to-integer map | Q `navigator/columns.widths` | Yes | User customization | Recommended | `layouts.json` | Low | Validation and future columns require compatible migration. |
| Navigator | Sort field and direction | Field / enum | M; possibly S | Yes | User preference | Recommended | `layouts.json` | Low | Not normally persisted by `navigator/columns`. |
| Navigator | View mode: Sequence / Current / Study | Enum | M; possibly S | Yes | User preference | Recommended | `layouts.json` | Medium | Experimental snapshot restore is conditional, not a named persistent setting. |
| Navigator filter | Date mode | Enum: all, exact, range, last 30 days, last year | M `HistoryFilters`; possibly S | Yes | User customization | Recommended | `layouts.json` / `filters.json` | Medium | Relative periods must be evaluated at use time. |
| Navigator filter | Date from / to | Optional date pair | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Date range validation is performed by dialog. |
| Navigator filter | Only dates needing verification | Boolean | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Filter is based on derived date evidence. |
| Navigator filter | Sequence number text | String | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Text filter, not an editable source sequence number. |
| Navigator filter | Title query and match mode | String / contains, starts, exact | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Applies to displayed record title. |
| Navigator filter | Application ID selection | Tuple of strings | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Matching normalizes IDs and can also compare numeric parts. |
| Navigator filter | Region selection | Set of region strings | M; possibly S | Yes | User customization | Recommended | `filters.json` | Medium | Selection is user state; region itself is source/derived. |
| Navigator | Named saved filters | Proposed name + filter object | Not identified | No | Proposed user customization | Recommended | `filters.json` | Medium | Experimental snapshot captures only active filter state, not reusable named filters. |
| Navigator/tree | Selected item, expanded/collapsed branches | QModel/tree state; product paths in Q | Q `workspace/session` for top-level roots/selected application; deeper tree possibly S | Yes | User session state | Recommended | `workspace.json` | Medium | Ordinary restoration is less complete than experimental snapshot. |
| Search | Search scope | Enum | Q `search/scope` | Yes | User preference | Recommended | `settings.json` | Low | Current document, sequence, application, or all loaded applications. |
| Search | Query text | String | M search field | Yes | User input | Optional | `filters.json` if user opts in | Medium | Sensitive text; no ordinary `QSettings` persistence found. |
| Search | Results, current hit, selection, progress | Model/list/index | M | Yes / derived | Derived data / session state | No | None / `cache` | Low | Re-run against current visible records. |
| Display panel | eCTD / folders / eSTAR / planning selections | Booleans | Q `display/<area>` | Yes / availability-gated | User preferences | Required | `settings.json` | Medium | Folder subareas are coupled in `DisplayPreferences`; migration must preserve semantics and feature gating. |
| Display panel | Panel expanded | Boolean | Q `display/panel_expanded` | Yes | User preference | Recommended | `layouts.json` | Low | |
| View > Skin menu | UI skin | String key (`classic`, `light`, `dark`) | Q `display/skin` and user store `display.skin` | Yes | User preference | Recommended | `settings.json` | Low | Classic is the default; missing, empty or unknown values use Classic. |
| View menu | Show eCTD technical files | Boolean | Q `display/show_ectd_technical_files` | Yes | User preference | Recommended | `settings.json` | Medium | Impacts content visibility. |
| View | UI zoom | Integer percent | Q `display/ui_zoom` | Yes | User preference | Recommended | `settings.json` | Low | Separate from PDF document zoom. |
| Main window | Geometry | Qt byte array | Q `window/geometry` | Yes | User preference | Recommended | `layouts.json` | Low | Screen geometry should be validated on a different device. |
| Main window | Dock arrangement / visibility | Qt byte array + version | Q `window/state`, `window/state_version` | Yes | User preference | Recommended | `layouts.json` | Medium | Opaque Qt-versioned data requires migration/fallback, not naive JSON serialization. |
| Viewer | Viewer dock arrangement | Qt byte array | Q `window/document_viewer_state` | Yes | User preference | Recommended | `layouts.json` | Low | Distinct from source documents. |
| Viewer | Bookmarks panel width | Integer | Q `viewer/bookmarks_width` | Yes | User preference | Recommended | `layouts.json` | Low | Width persists; manual panel visibility is in-memory. |
| Viewer | Bookmarks panel visibility | Boolean | M `_bookmarks_manual_visibility` | Yes | User preference | Optional | `layouts.json` | Low | Source PDF/text bookmarks themselves are not user-created bookmarks. |
| Viewer | PDF zoom, page, scroll, open tabs, detached windows | Numeric / selection / list | Viewer M | Yes | User session state | Optional | `workspace.json` | Medium | No general normal-startup restore identified; avoid persisting sensitive viewing history by default. |
| Advanced metadata | Expanded panel | Boolean | Widget M | Yes | User preference | Optional | `layouts.json` | Low | Initialized collapsed. |
| Other tables | Widths, selected rows, sort and splitter positions in reports, Define, datasets, Excel, links | Widget state | M | Yes | User preference | Optional | `layouts.json` | Low | Current table content is read-only; no generic layout persistence found. |
| Extracted form viewer | Show empty fields; show internal field names; selected section / attachment | Booleans / selection | Widget M | Yes | User preference | Optional | `settings.json` / `layouts.json` | Low | Not an edit to extracted form values. |
| Dataset viewer | Selected XPT dataset/member | Selection | Widget M | Yes | User session state | Optional | `workspace.json` | Low | Dataset table itself is read-only. |

Evidence: [desktop_app.py:540](../../../../Desktop/URV/dev/desktop_app.py#L540), [desktop_app.py:911](../../../../Desktop/URV/dev/desktop_app.py#L911), [desktop_app.py:10228](../../../../Desktop/URV/dev/desktop_app.py#L10228), [display_preferences.py:25](../../../../Desktop/URV/dev/display_preferences.py#L25), [desktop_app.py:8975](../../../../Desktop/URV/dev/desktop_app.py#L8975), [workspace_snapshot.py:91](../../../../Desktop/URV/dev/workspace_snapshot.py#L91), [snapshot_startup.py:81](../../../../Desktop/URV/dev/snapshot_startup.py#L81).

### 2.5 Reports, export, comparisons, assistant, and demo

| Location | Field | Type | Current storage | Editable | Provenance | Persist | Proposed category | Risk | Notes |
|---|---|---|---|---|---|---|---|---|---|
| Regulatory / date report | Selected applications | Set of application IDs/paths | Dialog M | Yes | User selection | Optional | `layouts.json` / report presets | Medium | Not a saved report definition today. |
| Regulatory report | Source types | Set of enum values | Dialog M | Yes | User selection | Optional | Report presets | Medium | |
| Regulatory report | Include user notes | Boolean | Dialog M | Yes | User selection | Optional | Report presets | High | Controls disclosure of potentially sensitive notes in exports. |
| Study Inventory | Selected applications | Set | Dialog M | Yes | User selection | Optional | Report presets | Medium | |
| Report preview | Generated rows, warnings, generated date | Structured report | M | No | Derived data, may include user notes/overrides | No | `cache` only if justified | High | Rebuild from current state; saved exports can contain sensitive data. |
| Reports | Export destination and format | Local path / CSV, XLSX, PDF | E; file dialog M | Yes | User-generated artifact | No automatic store | User-selected export | High | Explicit export is a copy, not a user-data backup. Source-protected roots are checked. |
| Application summary / health | Exported summary or health CSV | Text / CSV | E | Yes, by generating | Derived data + potentially user values | No automatic store | User-selected export | High | A report is not an authoritative store or a backup. |
| Sequence/PDF comparison | Compared documents and search within PDF report | Paths / string | M; exported TXT/HTML | Yes | User selection / derived data | Optional | Report presets / explicit export | Medium | Comparison output is derived; do not confuse with review status. |
| Combined PDF | Selected records and order | Record list | Dialog M | Yes | User selection | Optional | Report presets | Medium | Record titles and source selection can change; identify by IDs if saved. |
| Combined PDF | Output mode, include cover, include table of contents | Enum / booleans | Dialog M | Yes | User preference | Optional | Report presets | Low | Generated PDF may be in memory or written to chosen path. |
| Extracted form | Export format and output path | JSON/CSV/TXT / path | E | Yes | User-generated artifact | No automatic store | User-selected export | High | Derived values and source details can be sensitive. |
| Extracted form | Save embedded attachment destination | Path | E | Yes | User-generated copy of source attachment | No automatic store | User-selected export | High | Export is a separate copy; it must not overwrite protected source. |
| Experimental assistant | Enabled | Boolean | Q `leafy/enabled` | Yes when feature available | User preference | Recommended | `settings.json` | Low | Separate from deployment availability. |
| Experimental assistant | Observation frequency | Enum manual/normal/low | Q `leafy/frequency` | Yes | User preference | Recommended | `settings.json` | Low | |
| Experimental assistant | Assistant position | Qt point | Q `leafy/position` | Yes | User preference | Optional | `layouts.json` | Low | Device/screen-dependent. |
| Experimental assistant | Hide/show for session | Boolean | M `session_hidden` | Yes | Session state | No | None | Low | Explicitly session-only. |
| Deployment/features | `enable_non_ectd`, `enable_submissions_planning`, `enable_leafy` | Booleans | Q `features/*` | Configuration, not all exposed in UI | Deployment configuration | Required to preserve separately | `settings.json` or admin policy | High | Do not silently convert admin-controlled feature availability into portable user preferences. |
| Dormant startup option | Snapshot enable | Boolean | Q `features/enable_snapshot_startup` | Yes | User preference / experimental feature | Optional | `settings.json` | Medium | No menu item in Beta 0.5; off by default. Cache may contain user and source metadata and isn't source-validated on restore. |
| Experimental startup | Snapshot validity flag | Boolean | Q `snapshot/startup_invalid` | No | Internal state | No | `cache` | Medium | Not user content; do not migrate as a user preference. |
| Browser demo | Display checkboxes, search, tabs, expansion, tour | Browser in-memory state | JavaScript M | Yes | Demo session state | No | None | Low | Fictional, self-contained demo; README says no changes survive reload. Not the desktop store. |

Evidence: [report_ui.py:122](../../../../Desktop/URV/dev/report_ui.py#L122), [report_export.py:181](../../../../Desktop/URV/dev/report_export.py#L181), [combined_pdf_ui.py:95](../../../../Desktop/URV/dev/combined_pdf_ui.py#L95), [extracted_form_viewer.py:266](../../../../Desktop/URV/dev/extracted_form_viewer.py#L266), [leafy_assistant.py:15](../../../../Desktop/URV/dev/leafy_assistant.py#L15), [web-demo/README.md](../../../../Desktop/URV/dev/web-demo/README.md).

## 3. Source metadata inventory

“Editable” below refers to the **underlying source value**. A separate local display override can be editable without modifying that value. Preserve raw value, extraction provenance, source version, and any local override as distinct concepts. This table groups related source fields by model, not by whether every file format supplies them.

| Location/model | Source field(s) and type | Current location | Source editable? | Classification | Persist? | Proposed category | Risk / notes |
|---|---|---|---|---|---|---|---|
| eCTD application/submission | Application number/type, submission ID/type, extracted sequence number/subtype and submission date; strings/dates | Source XML, parsed `SubmissionApplicationMetadata` / `FdaSubmissionInformation` | No | Source metadata | Source stays authoritative; cache optional | `cache` and read-only identity evidence | High. User application ID/date display edits must not replace these values. |
| eCTD applicant | Sponsor/company, applicant ID, contact name/type/phone/email, submission description | Source XML and `SubmissionMetadata` | No | Source metadata | Cache optional | `cache` | High. Sponsor/description may have independent user overrides. |
| eCTD backbone | Leaf ID/GUID, title, href, operation, source XML path, attributes, section name/title/context | Source XML and `Leaf`, `DocumentNode`, `SectionNode`, `NodeMetadata` | No | Source metadata | Cache optional | `cache` / read-only source evidence | High. Preserve identifiers even if user supplies a title. GUID/leaf ID uniqueness and scope must be established per source. |
| eCTD hierarchy | Sequence folder, application folder, backbone paths, relative document path | Filesystem and parsed models | No | Source locator | Retain locator/evidence, not as sole ID | `sources.json` | High. Users may rebind a location; never edit a source path or rewrite a source reference. |
| Lifecycle | Operation, predecessor/target, leaf reference, calculated current/superseded/deleted state | Source backbone + `LifecycleRecord` / derived projection | No | Source metadata + derived data | Cache optional | `cache` | High. Different from user record status and from source document deletion. |
| Regional data | Raw FDA attributes, source region identifiers, source document type, submission type | Source XML and metadata attributes | No | Source metadata | Cache optional | `cache` | High. Any display classification override must be separate. |
| General source records | Source file/folder path, file size, modification/creation times, hashes and source version stamps | Filesystem; `ContentSource`, cache/link anchors | No | Source locator / evidence | Retain only needed evidence | `sources.json`, `cache`, anchor evidence | High. Hash and filesystem times may change, collide or be unavailable; they are not user-editable source facts or permanent IDs. |
| Internal identities | Database primary keys, source record GUID/ID, internal record IDs | DB/model/source metadata | No | Internal/source identity | Required for associations | Store-managed IDs / `sources.json` | High. Existing path hashes are implementation keys, not proof of immutable source identity. |
| Correspondence | Sender/author, recipient, CC, subject/title, date, body, associated sequence, extracted application-ID candidates/confidence | Source email/files and `RegulatorySummaryRecord` | No | Source metadata / derived extraction | Cache optional | `cache`; overrides in `records.json` | High. `original_extracted_values` and `user_override_values` must remain separate. |
| Date evidence | Extracted date, location, context, source, confidence | Parser model / cache | No | Source/derived evidence | Cache optional; retain needed review evidence | `cache` / `records.json` review provenance | High. User confirmation applies to a particular observed date, not all future versions. |
| STF / Study View | Study ID, title, categories, file tags, tag name/info type/value, properties, references and hrefs | STF XML, `StudyMetadata`, `StudyTag`, `StfReference` | No | Source metadata | Cache optional | `cache` | High. User tags, if introduced, must be separate and never rewrite STF tags. |
| Define-XML | Study names, versions, dataset name/label/class/structure/purpose/keys, variable name/type/length/codelist/origin/method/comment, document href/page | Source XML, `DefineMetadata` | No | Source metadata | Cache optional | `cache` | High. Display/table selections are not edits to metadata. |
| SAS XPT / Excel | Dataset/member/variable names, labels, types, records, workbook sheets/cells, sizes | Source files, `XportFile`/dataset and viewer models | No | Source metadata/content | Cache optional | `cache` | High. Display counts may be estimates; no source-cell edit is implied. |
| SPL | Document fields, section IDs/titles/text/HTML/images; NDC, packaging and counts | Source SPL XML and parsed `SplDocument` | No | Source metadata/content / derived counts | Cache optional | `cache` | High. Anchor IDs and page/text positions require source-version validation. |
| ICSR | Safety-case sections, sender, source XML | Source XML and `SafetyCase` | No | Source metadata/content | Cache optional | `cache` | High privacy risk; do not include source content in backup by default. |
| eSTAR / extracted forms | Template/version/completion/title, extracted field values, attachment identifiers/names/descriptions/sizes and application ID evidence | Source PDF/XFA and extraction models | No | Source metadata / derived extraction | Cache optional | `cache` | High. Extracted values are review-only; saved attachment is an exported copy. |
| Email / ZIP containers | Parent path, entry name/key, CRC, size, modified time, embedded attachment metadata | Source archive/email, `ContentSource`/`ContainedRecord` | No | Source metadata | Cache optional | `sources.json` evidence / `cache` | High. Same name/CRC is not sufficient proof; nested records need stable IDs plus parent identity. |
| Source PDF / text navigation | Bookmarks, outline text, page coordinates, text offsets, preview-derived bookmarks | Source document / derived preview | No | Source metadata / derived data | Cache optional | `cache` | Medium. User link anchor is a separate overlay, not an edit to the source bookmark. |

Evidence: [submission_model.py:22](../../../../Desktop/URV/dev/submission_model.py#L22), [ectd_index.py:20](../../../../Desktop/URV/dev/ectd_index.py#L20), [document_lifecycle.py:16](../../../../Desktop/URV/dev/document_lifecycle.py#L16), [study_tagging.py:27](../../../../Desktop/URV/dev/study_tagging.py#L27), [define_metadata.py:27](../../../../Desktop/URV/dev/define_metadata.py#L27), [xport_reader.py:18](../../../../Desktop/URV/dev/xport_reader.py#L18), [content_sources.py:54](../../../../Desktop/URV/dev/content_sources.py#L54).

## 4. Suggested JSON / user store structure

This is a proposal, not current behavior. A transactional database is also appropriate for cross-file consistency and links; JSON is not mandatory merely because the files below are named JSON.

```text
%LOCALAPPDATA%\URV\
  manifest.json          # schema version, store ID, migration version
  settings.json          # user preferences; clearly separate deployment policy
  products.json          # product IDs, user names/types, aliases, associations
  applications.json      # application IDs, user display overrides, folder links
  records.json           # record IDs, overrides, tags, statuses, confirmations,
                         # hidden state, relevance decisions and source mappings
  notes.json             # product/application/sequence/record notes by stable ID
  links.json             # relationship UUIDs, endpoints, anchors and provenance
  layouts.json           # columns, visibility, order, widths, layout versions
  filters.json           # named filters and optional active filter state
  workspace.json         # optional session restoration and source bindings
  sources.json           # locators, source evidence, aliases and reconciliation
  cache\\                 # disposable derived chronology/snapshot data
```

Keep source metadata immutable and outside user overlays; storing a read-only evidence snapshot is not the same as making the store authoritative for the source. Preserve internal UUIDs separately from editable names and IDs. Do not store confidential document contents in `sources.json` merely to improve matching. Version each component and define validation, explicit upgrades, rollback and unknown-field preservation. For multi-file writes/imports, use a journal or transactional storage rather than treating independent atomic file replacements as one transaction.

Archive export should include every authoritative user category, including source bindings, stable-ID maps, hidden state, relevance decisions, custom relationship types, and links—not just the six suggested filenames. Exclude rebuildable caches and source documents by default. The existing external link database must be backed up consistently (e.g., SQLite backup API), not copied while open without a consistency mechanism. Make archive contents and confidentiality clear.

## 5. Stable-ID requirements

| Entity / dependency | Current identity evidence | Failure on move / rename | Requirement |
|---|---|---|---|
| Locally created product | Random component in synthetic local path, subsequently path-hashed | Product name changes are separate, but moving/recreating the synthetic path or migrating to another machine can sever associations | Persist an immutable product UUID as data, not a path; migrate existing path aliases. |
| Discovered / linked application | Resolved absolute application path, and path hash in multiple stores | Relocation changes keys and linked registrations; source application number is editable as an overlay and may be absent/duplicated | Persist application UUID and one-to-many source locators/evidence; support explicit rebinding. |
| Sequence | Application path hash + sequence number | Application move breaks association; source sequence number can repeat in different applications and is not an internal ID | Persist UUID scoped to application, retaining original sequence identifier as source evidence. |
| File/folder record | Application and record path hashes | File or parent move changes key; same file may appear in multiple application contexts | Persist record UUID; model context and source binding explicitly. Keep missing entries and orphaned user data. |
| XML leaf / unresolved section | Application and backbone path hashes plus leaf ID, or sequence/context/title/attributes for hidden nodes | Move, changed hierarchy, changed labels/context or duplicate IDs may break match | Store scoped source IDs and tree context as evidence; never assume a source ID is globally unique. |
| Embedded email/ZIP/eSTAR item | Parent source and attachment/entry name/key, CRC, stamp | Parent move, changed archive version, duplicate names or reordering can invalidate identities | Persist parent and child UUIDs plus scoped identity/version evidence and explicit reconciliation. |
| Study and source tags | Study key and source metadata/context | Same study ID/title may appear in different contexts or change with revisions | Assign user-data IDs separately; preserve source IDs, tags and revision relationships. |
| Hidden records, notes, status, overrides, relevance | Path hashes / finding hashes | Reattachment fails or may be ambiguous | Key by target UUID; keep original values, revisions and evidence for migration. |
| User links | Link UUID plus path-based endpoint IDs and versioned anchors | Link object survives, but endpoint lookup or exact anchor may fail | Preserve link UUID, refer to record UUIDs, and keep source version/anchor validation; allow explicit re-anchor. |
| Workspace, filters and layout | Application paths; field IDs | Renames/moves and schema evolution break restoration | Reference entity UUIDs; version field IDs and preserve unknown/new columns safely. |

**Matching policy:** deterministic matching only when evidence uniquely supports the association. Evidence can include scoped source GUID/leaf ID, stable source structure and content fingerprints, but neither a filename nor a content hash proves identity: two distinct records can be byte-identical, and one record's bytes can change. If multiple matches are plausible, leave customization unattached and **ask the user to match it**. Never silently merge or discard. Preserve missing/unmatched records and offer cleanup only after explicit confirmation. Maintain migration provenance and aliases so rescans and upgrades do not rewrite the original source.

## 6. Persistence implementation recommendations

1. **Establish source boundaries first.** Keep all writes outside registered and resolved source roots, including linked folders, files and reparse-point targets. Maintain existing atomic export checks; guard the store, cache, migration staging, link database and backups as well. Do not rewrite XML, PDFs, STFs, emails or original attachments.
2. **Inventory and migrate existing data before cutover.** Read and validate all `QSettings` keys, including legacy values, local registrations, notes, per-field overrides, hidden records, relevance aliases/dismissals, feature settings and layout byte arrays. Locate and include the actual link DB and custom relationship types. Distinguish INI/test/demo profiles from native settings. Keep the legacy store intact until a verified migration and rollback point exist.
3. **Map identities non-destructively.** Build a versioned identity/locator registry with stable UUIDs and mappings for path-hash keys, source sequence numbers, embedded children, hidden keys, relevance findings and link anchors. Leave ambiguous/missing records unresolved; prompt as described above. Preserve unresolved data through rescans and upgrades.
4. **Separate source, overlay and projection.** Show the user value when present while retaining extracted original and provenance. Distinguish absent override from explicit empty string and reset-to-source. Support a non-destructive original-values view in each applicable editor. Existing Record Details has a “Show Original Values” action; this does not establish equivalent functionality in every other view.
5. **Treat session state and caches differently.** Persist required user work immediately and surface failures. Named filters, report presets and optional session restoration should have explicit semantics. Derived chronology and experimental snapshots are rebuildable caches, never the sole copy of notes or user data.
6. **Design import/export as a transaction.** Validate schema, versions, archive size/entries and paths before writing. Stage and verify the whole import, display a summary, and **ask before replacing existing data**. Preserve a recoverable pre-import backup; handle unavailable source paths and incompatible versions without losing data. Apply atomically or with a recoverable journal, coordinate concurrent app instances, then reload/restart safely. Do not silently merge conflicts.
7. **Protect sensitive data.** Notes, links, source paths, selected text, filters, snapshots and exported reports can contain confidential regulatory or personal information. Restrict permissions, document that current data is unencrypted, avoid logging values, and make any encryption, retention and sharing policy explicit.
8. **Test actual workflows.** Cover product rename/restart, application override/rescan, record notes/restart, layout restart, source byte-for-byte unchanged, version upgrade, missing/returning sources, moves, duplicate-identical files, ambiguous matching prompt, failed/mid-crash migration, cancellation and rollback, link re-anchoring, imported path rebinding and backup round-trip. Test ordinary and experimental snapshot startup separately.

## 7. High-risk areas requiring special handling

* **Path migration is cross-cutting.** The same `_identity` function is referenced by correspondence, product identity, non-eCTD folders, link references, workspace removal and desktop summary logic; changing only one store would split associations. Pylance reference lookup and source tracing confirm these call sites. [correspondence.py:222](../../../../Desktop/URV/dev/correspondence.py#L222).
* **Workspace removal is not rescan cleanup.** `remove_from_workspace` currently removes registrations/associations and clears linked-folder/file settings for removed paths, while other saved notes/overrides are not cleared there. Its confirmation talks about removal from URV and source-file safety; it is not a general confirmation to destroy all user customizations. [workspace_applications.py:149](../../../../Desktop/URV/dev/workspace_applications.py#L149), [desktop_app.py:6471](../../../../Desktop/URV/dev/desktop_app.py#L6471).
* **Startup recovery can clear settings.** “Reset Settings” explicitly calls `settings.clear()` after a destructive warning; “Continue with Defaults” uses a temporary profile. A new store needs recovery/export-before-reset and must not confuse temporary edits with durable data. [desktop_app.py:14690](../../../../Desktop/URV/dev/desktop_app.py#L14690).
* **Snapshots can be stale and sensitive.** Experimental snapshots serialize source/model/tree data and can include notes and filters. Their compatibility fingerprint includes settings and application/parser version; startup restoration does not validate all contents against sources. Do not treat them as backups or as authoritative user data. [workspace_snapshot.py:1](../../../../Desktop/URV/dev/workspace_snapshot.py#L1), [snapshot_startup.py:27](../../../../Desktop/URV/dev/snapshot_startup.py#L27).
* **Source identity versus display alias.** Current ID editors normalize application types/numbers and affect filtering/grouping. The requested arbitrary display value requires a separate display alias, not a change to the regulatory identity or normalization pipeline. [application_identifiers.py:88](../../../../Desktop/URV/dev/application_identifiers.py#L88), [desktop_app.py:13804](../../../../Desktop/URV/dev/desktop_app.py#L13804).
* **Links are more than labels.** Preserve relationship types, endpoint IDs, text/PDF/table anchors, timestamps, selected text, source stamp and re-anchor behavior. An archive that contains only the `record_links/project_folder` setting is incomplete. [record_links.py:281](../../../../Desktop/URV/dev/record_links.py#L281).
* **Relevance and hidden state affect outputs.** Hidden records suppress content in views/reports; relevance dismissals depend on paths and identity evidence. Reattaching them to the wrong entity can conceal or misrepresent review material.
* **No automatic deletion for absence.** A scan can be incomplete, a drive unavailable, a folder inaccessible, or a record moved. Preserve all user state and unresolved mappings; only user-confirmed cleanup may remove it.
* **Portability and conflicting profiles.** Absolute paths, Qt geometry byte arrays and separate database locations may not transfer across machines. Validate/rebind them; never overwrite another profile or silently choose between conflicting user edits.
* **Coverage limitation.** This report derives from static inspection and searches, not live verification of every widget, build variant, installed dependency or external launcher. Features with “not identified” are findings of this review, not a proof that no downstream extension or historical build implements them.
