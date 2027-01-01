# URV Performance Baseline

Historical measurements below include Suggested Related Records, which has
since been removed. Its worker and timing stages are no longer present.

## Indexed PDF/eSTAR inspection worker and detection cache (2026-12-28)

The indexed PDF/eSTAR inspection worker is a persistent isolated QProcess per
URV window. The parent waits up to 10 minutes (600 seconds) for each
application's inspection batch. On timeout the worker is stopped and the
request reports the existing timeout error; a later request can start a
replacement worker. There is no automatic in-process fallback. Typical
measured request times are far below this guard: on 2026-12-28 source-mode
medians were 7.6 ms for 7 indexed PDFs, 43.9 ms for 48, and 33.9 ms for
8 synthetic large PDFs (four 1500-page 0.9 MiB PDFs and four 8.4 MiB eSTAR
PDFs); packaged medians were 7.1, 42.7, 31.1, and 23.3 ms respectively.

An unsigned evaluation candidate was built from the current source in an
isolated temporary environment (one-file GUI executable, 77,958,580 bytes,
SHA-256 05e966539f098711c1d22a2ccc8bc74804447c9aa7658d16967abb078d1c880f).
Three alternating runs each compared the packaged and source persistent
workers. Packaged startup plus an empty request had an 8,941.1 ms median
(4,237.0-9,395.5 ms) versus 1,000.4 ms (996.6-1,016.6 ms) for source;
packaged shutdown was 510.0 ms versus 85.9 ms. After startup, packaged request
latencies matched source. Packaged worker-tree working set was about 94 MiB
after startup, 120 MiB after the first large synthetic batch, and 152 MiB
after a second. These exploratory measurements used Qt offscreen on a shared
machine with unrelated mock-server CPU load; they are not a guarantee, and
packaged warm-cache worker-skip was not separately measured.

A long-session source worker run sent 100 batches of the same 8 large synthetic
PDFs (800 inspections) through one worker. Its child working set sawtoothed
between about 150 and 408 MiB, with the recorded peak plateauing at about
408 MiB from batch 66 through batch 100; request latency stayed at a 24.1 ms
median (22.5-34.9 ms). The worker's 1 GiB Job Object limit remained in force.
No recycle threshold was added because the observed peak stabilized and did
not show continuous growth. Real large PDFs were not measured: the local
reference PDFs were OneDrive cloud-only placeholders (ReparsePoint/Offline
attributes), so they were not opened and no hydration was performed.

Warm-restart reuse of content-validated eSTAR detection results can skip
starting the inspection worker when every indexed PDF is already cached and
validated. That skip is verified by source tests; packaged startup costs above
do not include the skip path.

## Application loading investigation

The previously reported 0.622 s and 3.534 s runs are not directly comparable:
the latter reused a window containing two other applications. No historical
source revision is available for a controlled pre-worker comparison.

On Windows with Qt offscreen, five alternating, warmed-up trials per case
loaded the same synthetic 250-document, one-sequence application into fresh
windows. The populated cases first loaded a four-document application and
another containing 16 sequences and 32 documents. Services unrelated to the
test were disabled, settings were isolated, and all trials produced 250
document nodes. Total time runs from Open through its return; event gaps include
the first 10 ms timer tick after return. Before and after differ only in the
order of the document-filter checks; both use the current worker workflow.

| Window | Filter | Median total | Median UI gap | Worst UI gap | Median parse | Median discovery | Median UI load |
|---|---|---:|---:|---:|---:|---:|---:|
| Fresh | Before | 0.848 s | 0.589 s | 0.851 s | 0.109 s | 0.151 s | 0.577 s |
| Fresh | After | 1.105 s | 0.675 s | 0.823 s | 0.109 s | 0.232 s | 0.666 s |
| Populated | Before | 1.468 s | 1.059 s | 1.591 s | 0.130 s | 0.165 s | 1.051 s |
| Populated | After | 1.110 s | 0.781 s | 1.090 s | 0.142 s | 0.148 s | 0.743 s |

These are exploratory measurements on a variable shared machine, not a
latency guarantee. The mixed fresh-window results do not establish an overall
speedup. Profiling identified synchronous tree construction and repeated
filesystem path checks as the main UI gap. The filter change avoids a second
content-area classification for ordinary indexed documents. Parsing and
unindexed discovery each ran once per load in this fixture.

Another five alternating trials per case compared the current worker discovery
with an emulation that retains worker parsing but runs discovery synchronously.
Both use the current dialog and code; this isolates the discovery placement,
not the complete historical implementation.

| Window | Discovery | Median total | Median UI gap | Worst UI gap |
|---|---|---:|---:|---:|
| Fresh | Synchronous | 1.769 s | 1.470 s | 1.515 s |
| Fresh | Worker | 1.861 s | 1.093 s | 1.173 s |
| Populated | Synchronous | 2.125 s | 1.840 s | 1.904 s |
| Populated | Worker | 2.120 s | 1.474 s | 1.585 s |

In the populated worker case, median parsing was 0.248 s, discovery 0.373 s,
and main-thread loading 1.450 s. The latter includes 1.409 s of chronology
and tree refresh. These spans overlap; the fixture contains no PDFs, so it
does not measure representative PDF inspection or OneDrive hydration.

A separate linked-folder fixture traversed its folder twice: once for record
extraction and once for directory hierarchy. Combining those scans requires
preserving empty directories, error reporting, exclusions, and snapshot behavior;
at the time of this measurement it was not changed. Document inspection,
chronology preparation, workspace restoration, and navigation construction
were synchronous. PDF inspection may hydrate online-only files; OneDrive
behavior was not measured.

### Batched explicit-open navigation

Five alternating warmed trials per case used the same fixture and timing
boundaries described above. Both variants use the current code and discovery
workers: the synchronous variant drains construction in one callback, while
the batched variant schedules staged tree construction through Qt. Each batch
attempts at most 25 steps or eight milliseconds; a single step can exceed that
budget. This is a controlled comparison of construction placement, not a
historical revision.

| Window | Construction | Median total | Median UI gap | Worst UI gap |
|---|---|---:|---:|---:|
| Fresh | Synchronous | 1.699 s | 1.041 s | 1.080 s |
| Fresh | Batched | 1.808 s | 0.122 s | 0.126 s |
| Populated | Synchronous | 2.042 s | 1.408 s | 1.445 s |
| Populated | Batched | 2.187 s | 0.118 s | 0.122 s |

Every trial produced one sequence and 250 document nodes. Results
are exploratory; shared-machine load and filesystem caches were not
controlled. Explicit Open now batches Chronology and Current View tree
construction on the UI thread, with a staged tree hidden from the navigator
until complete. Linked-folder records and directories are gathered in one
walk, including empty folders. Existing in-memory snapshot reuse and refresh
behavior remain unchanged.

These results do not establish responsiveness for all applications. Library
opening, product-source loading, workspace restoration and Study View still
use synchronous construction. Folder discovery and document/PDF inspection
for linked content, Current View preparation, timeline sorting, identity
registration and navigator projection can still block the UI. A single slow
filesystem operation is not bounded by the batch budget. PDFs and OneDrive
were not measured; opening online-only documents for required inspection may
hydrate them. Further work should address the remaining long synchronous stages
and apply safe batching to other loading entry points.

Five additional warm library scans of the same 250-document application had
a 0.327 s median total, 0.023 s median UI gap and 0.032 s worst gap. The
worker scan median was 0.296 s, including 0.194 s of parsing; main-thread
library finalization took 0.011 s. These overlapping stage timings exclude
window initialization and are not comparable to the Open timings above.

The full offscreen suite ran 1,039 tests with 26 failure reports, five error
reports, and three skips. Two existing fixture-specific modal warnings were
acknowledged by the runner. Representative failures also occur with the
pre-optimization filter condition; no complete historical test baseline is
available. See the task report for the failure categories and limitations.

After batching, 26 focused loading, navigation, folder, and association tests
passed. The full isolated offscreen suite ran 1,047 tests with 26 failure
reports, five error reports, and three skips. Of the 31 failure/error reports,
30 matched the baseline exactly. The previously failing duplicate-folder-scan
test passed. A product-details test that waits 50 ms for batched rows failed in
the full run (40 of 45 rows) but passed when rerun independently; its cause is
not established. The same two fixture-specific warnings were acknowledged by
the runner only. These results do not establish a clean regression suite.

## Progressive startup tuning (2026-12-27)

Source-side Phase 5 tuning behind `features/enable_progressive_startup`
(default true after 2026-12-27 real-startup measurement) defers the background library scan until progressive restore
finishes and reuses parsed models that are already loaded in this startup.
No new cache was added. Reuse applies only to live READY models; explicit
Rescan, Refresh, or a later start parses from disk again.

Offscreen synthetic check: two one-sequence eCTD applications in one workspace,
both under a configured library root. A patched `load_submission` counter
recorded 2 parse calls total (one per application) and the library listed both
applications after the scan. Before this change the same path parsed each
application in restore and again as a library candidate. A separate slow-source
check added 300 ms to the parse worker; a 20 ms Qt timer continued to fire
(at least 5 ticks observed) while the application stayed in LOADING state.
No wall-clock speedup, memory improvement, native visible UI, packaged runtime,
or OneDrive/network hydration was measured. Source `--release-smoke` passed
all 15 checks under Qt offscreen; no packaged executable was present.

## Metadata edits and view switching (2026-12-18)

Shared-application regression fixtures also instrument two products referencing
one canonical application, with another application in the first product.
They require one parse per source at restoration, identical canonical models
and source indexes across product occurrences, and zero underlying source
scans/fingerprints during shared metadata updates and view switches. Association
and removal reuse the loaded application. Product projections duplicate only
navigation references, not parsed models or extracted record collections.
These checks preserve the no-rescan contract; they are not new latency benchmarks.
Final shared-application validation passed 142 related regression tests, including
12 association-focused cases, plus 14 identity-registry tests. Coverage includes
session and snapshot restoration, shared record/sequence corrections, independent
product notes/relevance, duplicate prevention, association/product removal,
failed settings writes, search/reveal, generic applications, and one explicit
Refresh updating both histories. The identity-registry run auto-acknowledged the
corrupted-registry fixture's offscreen warning in the runner only; production
error reporting was unchanged.

The navigator now keeps an in-memory source snapshot per loaded application.
Record metadata edits, submission-date/descriptor edits and Chronology/Current
View switches reuse extracted source events, folder inventories and metadata
keys. Current local overrides are reapplied to copies of the original events,
so resetting an override restores the source value without reopening the file.
Explicit application **Refresh** and content-folder configuration changes
replace the snapshot and rescan sources. External additions, renames, removals
and content changes are not detected by metadata edits or view switching.
Previews, search and Study View retain their on-demand source reads.

Measurements used Windows, CPython 3.15, Qt offscreen, one synthetic eCTD
sequence and a linked local folder containing 300 approximately 800-byte text
files. Library discovery, summary refresh and automatic indexing were disabled.
Three cycles measured actual record date/title edits, submission-date edits and
both view switches, excluding dialog wait time. Values are wall-time medians:

| Operation | Before | Snapshot reuse | Repeat verification |
|---|---:|---:|---:|
| Record date/title edit | 451.67 ms | 113.74 ms | 414.59 ms |
| Submission-date edit | 410.23 ms | 84.15 ms | 290.44 ms |
| Switch to Current View | 391.78 ms | 67.05 ms | 228.09 ms |
| Switch to Chronology View | 386.96 ms | 72.46 ms | 255.89 ms |

Each baseline action performed two directory walks and 300 source fingerprints.
Each final action in both runs performed zero directory walks and zero
fingerprints. Repeat verification also counted zero calls to the underlying
correspondence folder scanner, separately from the event-list API.
The correspondence event-list API still runs to reapply current local
overrides, but its underlying folder scanner does not run. Focused regression
tests additionally prohibit source extraction during edits and view switches,
check override reset, retain folder hierarchy and linked files, and verify
that Refresh detects external file/content changes and replaces the snapshot.
Retained scan errors remain visible when cached data is reused.

Validation included 126 related regression tests, 23 focused
no-rescan/metrics/startup checks, and a final 19-test no-rescan/eSTAR run.
All passed. One existing offscreen fixture blocked on its workspace-restore
warning; that warning was auto-acknowledged by the test runner only, without
changing production code or the fixture.

These are exploratory runs on local synthetic files, not
OneDrive/SharePoint or macOS measurements. OS caches and shared-machine load
were not controlled. Initial load/Refresh, UI reconstruction and source
preview costs remain; the timings do not promise a particular real-workspace
latency; the repeat run varied substantially despite identical zero-scan counts.
The live snapshot is populated by source-backed tree builds; the first rebuild
after persisted snapshot startup may still scan if no live inventory exists.
An initial snapshot implementation removed file reads but did not
improve timings; profiling identified repeated metadata-key path resolution,
which is also reused in the final implementation.

## Local Performance Metrics window

Tools → Performance Metrics shows in-memory diagnostics for the current session.
Refresh takes a new snapshot; Reset starts a new measurement session and clears
the last query and filename. Loaded-object and cache counts are live gauges and
are not cleared. The process working-set peak is an OS process-lifetime peak,
not a resettable session peak. An unavailable measurement is shown as such.

Queries and filenames appear only in the metrics window; they are not stored in
the MetricsManager, logged by this feature, persisted, or included in exported
JSON reports. Reports contain only session timestamps, numeric measurements and
allowlisted file types. Exports must be outside protected source roots. No
metrics are transmitted. Source records are not modified.

Definitions and limitations:

- Startup excludes Python import time and the startup confirmation wait.
  Settings time is startup settings preparation; application time is the sum
  of instrumented product/application loads before the window is shown.
  Navigator build is the existing navigator-creation timer, which also includes
  creation of other dock widgets. These startup measurements overlap.
- Products are top-level navigator products; applications are loaded non-product
  application models. Records loaded are the rows in the navigator's record
  projection, which depends on what has been built. Cached records count entries
  in the record-metadata cache; cached documents count document text-cache entries.
- Scan time sums outermost instrumented scans, including failed scans. File count
  counts file visits by `walk_content` during those scans, including repeated
  visits; it does not count every file accessed by XML parsers. Throughput divides
  the indexed-document and correspondence-record counts processed in those scans
  by total scan time. It is a partial workload indicator, not unique records per
  second, and does not include every unindexed or eSTAR record.
- Search time runs from the search request (including the application-search
  debounce and worker startup) to results being received and filtered, excluding
  subsequent incremental result rendering. Canceled and stale searches are not
  counted. The latest result count and time are unavailable while a newer search
  is pending or has failed. PDF search is counted when Qt reports completion. Partial results
  from searches with individual source errors may be included.
- File load time ends when the relevant synchronous or asynchronous preview
  completes, including failed preview attempts. It does not measure paint or
  full PDF page rasterization. Viewer initialization measures creation of the
  latest viewer pane, not document load time.
- Memory is the current and peak working set of the URV GUI process; worker
  processes are excluded. Values may be unavailable on unsupported platforms.

To add a metric, register a fixed, privacy-safe key in `MetricsManager`, update
its snapshot and the window/report fields, and document its boundaries. Do not
add free-text values, document names, paths, query strings, or source metadata.

Date: 2026-11-10

## Method and limitations

Measurements were taken on Windows 11, Intel Core Ultra 7 255H (16 logical processors), CPython 3.15.2, PySide6 6.12.0, PyMuPDF 1.28.2, and pyreadstat 1.3.7. Qt used the offscreen platform. All files and values were synthetic; no patient or proprietary data was used.

The fixture writer in `test_xport.py` generated XPORT v5 files with six columns. Folder fixtures contained approximately 1 KB text files and identical one-page PDFs arranged in groups of 25; the 100-text-file case had 10 PDFs, and the 500-text-file case had 40. An empty synthetic application was associated with each folder. Application-library discovery and background document indexing were patched out of the navigator measurement.

Timings use `time.perf_counter()` and are elapsed wall time. Folder, read, profile, and preview figures are medians of three sequential calls after fixture creation; filesystem and application caches were not cleared. XPORT search-task and worker figures are single runs. The shared machine and OS caches were not controlled; some samples varied substantially. These are exploratory baselines, not guarantees, cold-start measurements, formal benchmarks, or representative of every real submission.

The synchronous search task was measured under `tracemalloc`, whose instrumentation increases runtime and whose peak covers traced Python allocations, not all native allocations. Worker memory is the Windows process peak working set sampled approximately every 10 ms and includes interpreter, Qt and native libraries; it is not incremental search memory or total system memory. The worker measurement writes its JSON output to a temporary file and excludes GUI result ingestion and rendering. GUI responsiveness, parent-process memory, scanned PDFs, larger/wider datasets, network storage, and concurrent workloads were not measured.

## Finding #4: non-eCTD scans and navigator refresh

| Synthetic workload | `walk_content` only | File metadata extraction, including walk | Navigator refresh |
|---|---:|---:|---:|
| 100 text + 10 PDF | 2.1 ms | 44.5 ms | 51.1 ms |
| 500 text + 40 PDF | 6.1 ms | 188.2 ms | 215.9 ms |

- **Execution path at measurement time:** `EctdWindow._refresh_lifecycle_for_application` -> `_refresh_lifecycle_tree` -> `_add_non_ectd_content`. The historical implementation walked files for metadata and again for folder nodes; those walks have since been combined. The standalone extraction figure measures `correspondence_events`; it includes one folder walk and sorting, not extraction alone. Refresh includes these operations, Qt item construction, and column resizing; values are not additive.
- **Estimated complexity:** Traversal is approximately linear in visited entries, with path resolution affected by directory depth. Extraction scales with bytes/pages read; sorting adds up to O(F log F) for F files plus per-folder sorting.
- **Likely bottlenecks:** Repeated per-file open/read and PDF text extraction, a second directory traversal, settings lookups, and Qt tree rebuilds. The small synthetic PDFs do not capture expensive multipage PDF extraction.
- **Recommended next actions:** Profile realistic folder sizes and multipage documents, including slow storage and repeat edits. If measured latency warrants it, evaluate cancellable background scanning and an invalidatable snapshot while preserving ordering, errors, overrides, and selection.

## Finding #6: XPORT preview and profiling

| Rows / columns | XPORT file | Read | Profile after read | Preview: read + profile + UI update |
|---|---:|---:|---:|---:|
| 1,000 / 6 | 41,600 B | 3.3 ms | 1.0 ms | 4.6 ms |
| 10,000 / 6 | 401,600 B | 74.7 ms | 41.7 ms | 114.6 ms |
| 50,000 / 6 | 2,001,600 B | 355.3 ms | 163.0 ms | 411.1 ms |

- **Execution path:** Preview calls `DocumentViewerPane._show_xport_dataset`, which reads the whole XPORT file with pyreadstat, calls `_xport_dataset_profile`, and sets the profile widget text synchronously. Separate read/profile timings use `pyreadstat.read_xport(..., output_format="dict")` and `_xport_dataset_profile` respectively, with preloaded data for the latter.
- **Estimated complexity:** Reading and missing-value screening are approximately O(rows × columns); duplicate-key screening uses memory proportional to distinct keys. Numeric median calculation can add O(rows log rows), depending on the data. The full dataset is materialized in memory.
- **Likely bottlenecks:** Parsing/materialization, repeated per-column passes, duplicate-key tracking, median calculation, and synchronous UI work.
- **Recommended next actions:** Repeat with larger and wider synthetic data and native memory measurements; then assess worker-based preview and chunking. Do not silently sample or alter profile/search semantics.
- **Variability:** The 50,000-row preview samples ranged from 230 to 580 ms. The 10,000-row read samples ranged from 70 to 90 ms; results should not be treated as a precise scaling curve.

## Finding #10: application search and hit accumulation

The synthetic XPORT contained `SYNTH` once in each row, yielding one hit per row. The subprocess was launched with the actual `--search-worker` entry point and one eCTD candidate, without a correspondence folder. The direct `SearchTask.run` measurement includes file reading, text creation, matching, and construction of all hit objects.

| Rows / hits | Direct task time with `tracemalloc` | Direct task traced Python peak | Worker wall time | Worker peak working set | Worker JSON output |
|---|---:|---:|---:|---:|---:|
| 1,000 | 28.6 ms | 4.85 MiB | 416 ms | 107.23 MiB | 0.51 MiB |
| 10,000 | 1,119.9 ms | 10.01 MiB | 535 ms | 110.55 MiB | 5.13 MiB |
| 50,000 | 3,950.3 ms | 50.01 MiB | 893 ms | 133.01 MiB | 25.70 MiB |

- **Execution path:** `_search_worker` reconstructs candidates and runs `SearchTask.run`; the task loads and searches the complete XPORT-derived text and accumulates hits. On completion, the worker serializes batches of 250. At 50,000 hits this produced 200 batches. Parent GUI aggregation/rendering was not included.
- **Estimated complexity:** For this XPORT path, text construction is approximately O(rows × columns), scanning is proportional to text length, and hit storage/serialization is O(matches plus snippet size). The application-search path additionally walks enabled non-eCTD folders and reads searchable files; that folder-search path was not timed here.
- **Likely bottlenecks:** Dataset materialization, repeated full-text construction, per-hit object/snippet allocation, and JSON serialization. Subprocess startup contributes to the elapsed worker time, particularly at small sizes.
- **Recommended next actions:** Measure the complete GUI path, real-world hit densities, cancellation, and repeated queries, including parent and worker memory. Only then assess incremental hit delivery or a bounded invalidatable index; preserve complete results and explicit errors.

No performance optimization was implemented as part of this baseline.

## Startup and selection instrumentation (2026-12-05)

INFO timing logs report elapsed wall time in milliseconds. Durations above 50 ms
are labeled `warning`, above 200 ms `slow`, and above 1000 ms `very slow`.
Labels are fixed and contain no document names or paths; other log details remain
redacted. Timings are nested and must not be added together.

`startup` runs from entry to `main` through showing the window, excluding the
startup confirmation wait and Python import time. UI initialization includes
library scanning and workspace restoration; navigator creation includes the
other dock widgets. Chronology generation measures the complete Chronology View
tree rebuild, including non-eCTD scans; chronology sorting is measured separately.
Record scanning includes metadata extraction when scanning a content folder.
Association calculations are logged per synchronous batch, excluding time waiting
between Qt timer callbacks. Detail refresh can include PDF loading and record
suggestion preparation. PDF loading measures the synchronous Qt load call; PDF
preview inspection is separate. `PDF rendering (Qt paint)` measures the Qt view's
paint handler, not asynchronous PDF page rasterization or time to first fully
rendered page. Failed operations also emit their elapsed time.

Exploratory measurement on the existing Windows machine, CPython 3.15.2,
PySide6 6.12.0, PyMuPDF 1.28.2, Qt offscreen: an isolated temporary workspace
with one product, one linked one-sequence eCTD application, and a content folder
containing 500 small text files and 40 identical one-page PDFs. Summary
background refresh and document indexing were disabled; no real user data was
used. One window initialization was followed by three record/product selection
cycles and one explicit tree/navigator refresh. OS caches were not cleared;
shared machine load was uncontrolled. The PDF was loaded only once because
subsequent selections reused its tab. Values are exploratory, not cold-start or
general performance claims.

| Observed operation | Elapsed |
|---|---:|
| Workspace restore / UI initialization, including tree rebuild | 8,765.62 / 8,874.02 ms |
| Non-eCTD record scan and metadata extraction during initialization | 8,488.98 ms |
| Non-eCTD scan during explicit tree rebuild | 7,774.21 ms |
| Navigator refresh after explicit rebuild | 2,208.30 / 2,281.56 ms (two calls) |
| Record suggestion preparation during selection | 1,074.87 ms median, 1,079.02 ms maximum (three calls) |
| Product detail generation | 5.72 ms median, 6.92 ms maximum (three calls) |
| PDF load / Qt paint | 31.82 ms / 0.29 ms median paint (one load, four paints) |

The workspace initialization, chronology rebuild, non-eCTD tree construction,
and record scan overlap. These measurements identify the content scan/metadata
extraction, navigator refresh, and record suggestion preparation as the largest
observed costs in this fixture; they do not establish which individual file or
suboperation dominates the scan. No optimization was made.

## Second-level profiling (2026-12-05)

The same synthetic fixture and limitations above were used. This run completed
three suggestion workers before changing selection, then explicitly rebuilt
the product tree and navigator. Values below are one startup and one explicit
refresh, or medians of three selection cycles. The shared machine and caches
were not controlled; profiler overhead is included.

| Sub-operation | Startup | Explicit refresh |
|---|---:|---:|
| Content directory enumeration, including path safety checks, both walks | 169.45 ms | 143.69 ms |
| Content file classification | 22.45 ms | 21.32 ms |
| Content PDF opening | 28.31 ms | 26.53 ms |
| Content source metadata extraction, inclusive | 8,667.80 ms | 8,296.27 ms |
| Content text extraction, included in metadata extraction | **8,435.15 ms** | **8,076.10 ms** |
| Content saved-setting overrides | 262.62 ms | 247.13 ms |
| Content eSTAR cache writes | 5.83 ms | 4.63 ms |
| Navigator record retrieval | 68.28 ms | 60.87 ms |
| Navigator sorting / filtering | 0.03 / 0.01 ms | 0.02 / 0.01 ms |
| Navigator tree projection / model population, inclusive | 0.65 / 0.76 ms | 0.56 / 0.93 ms |
| Navigator rendering preparation | **139.78 ms** | **2,160.21 ms** |

| Suggestion sub-operation | Median of three |
|---|---:|
| GUI candidate retrieval | 177.09 ms |
| GUI candidate visibility and hidden-record filtering | **706.66 ms** |
| GUI candidate reference generation | 258.17 ms |
| GUI candidate assembly | 60.04 ms |
| Worker source-text retrieval | 5.94 ms |
| Worker evidence/text matching and confidence scoring | 2.77 ms |
| Worker result sorting | 0.17 ms |

Text extraction includes file safety checks, file reads and decoding, as well as
PDF page text extraction; it is not a measurement of decoding alone. Source
metadata extraction includes text extraction, PDF opening and classification,
so those values overlap. Directory enumeration aggregates both content-folder
walks and excludes work by the consumer between iterator yields. Navigator
tree creation is the proxy tree projection, included in model population;
rendering preparation covers the synchronous row visibility, spanning and
expansion work, not actual screen painting.

Suggestion candidate retrieval includes collecting existing navigator records
and searching loaded trees. Candidate filtering includes display and hidden
checks; reference generation creates candidate identities, not permanent links.
Matching and ranking run in a separate worker; their safe numeric timings are
returned with the result and logged when the worker completes. Cancelled or
failed workers may not report those timings. The GUI and worker timings are
separate wall-time measurements and do not include worker startup or IPC.

The content scan does not extract bookmarks, create a search index, or read the
eSTAR cache in this path. These stages are logged as `not performed`, not as
zero-duration measurements. Cache writes refer to eSTAR detection entries.
The measurements identify text extraction, navigator rendering preparation
and candidate filtering as the largest measured substeps for this fixture.
No optimization was made.

## Bounded file-read improvement (2026-12-05)

The bounded reader requested `MAX_TEXT_BYTES + 1` bytes even for small files,
to detect inputs over the size limit. It now sizes the first read using the
opened file's size and checks any subsequent growth in bounded chunks. The
limit and over-limit error remain in force. `scan bounded file reads` reports
the aggregate time inside the reader, including the opened-file size check;
it excludes path validation and opening. It is nested within the existing
scan and text-extraction timings.
Suggestion-worker responses continue to expose only their existing timing
fields, even when their text retrieval invokes the bounded reader.

One paired synthetic startup comparison used the same files for both runs:
one product, one linked one-sequence eCTD application, 500 approximately 1 KB
text files and 40 identical one-page PDFs. The first run used the previous
reader at runtime; the second used the updated reader. The added read timer
was applied to both. Settings were copied from the same initial configuration;
summary refresh and document indexing were disabled. No real data was used.

| Operation | Previous reader | Updated reader |
|---|---:|---:|
| Window initialization | 9,841.38 ms | 930.89 ms |
| Content-folder record scan | 9,496.96 ms | 611.85 ms |
| Scan text extraction | 8,873.43 ms | 225.87 ms |
| Bounded file reads | 8,465.65 ms | 19.58 ms |

These are nested wall times, not additive. The updated-reader run followed the
previous-reader run, so filesystem caches may differ; the shared machine was
not controlled and these single samples are exploratory. The paired run compared
the complete startup tree labels, child ordering, and all event dataclass fields
for 540 content records and found them identical. A focused regression also
compares the two readers' chronology and extracted metadata, including a saved
override, date, classification, application ID and sequence.

Verification: 13 focused reader, chronology and suggestion-worker tests passed.
An offscreen full-suite attempt stalled on a restore-warning dialog, also
reproduced with the original reader. With that test skipped, the suite ran 685
tests and reported 23 failures, 4 errors and 2 skips (including that skip).
Most failing cases were reproduced with the original reader; the PDF hover and
product-navigator cases passed when rerun individually with both readers.
The suite therefore cannot currently establish a clean baseline.

## Validated chronology metadata reuse (2026-12-05)

To preserve the existing chronology exactly, new and changed records are still
fully inspected when their current parser requires it: dates, sequence references
and application-ID conflicts can occur beyond a short sample. On subsequent
scans, a persistent cache reuses extracted event metadata after validating the
source content and parser version. User overrides are applied after cache lookup.
Extraction errors are not cached. Document previews and search indexing
continue to occur on demand; automatic product/application
summary suggestion refresh is now deferred during workspace restoration. It can
be requested with Refresh or triggered by a later selection when no saved
suggestions exist.

Three paired runs used the same synthetic product, one-sequence eCTD
application, 500 approximately 1 KB text files and 40 one-page PDFs described
above. The comparison used the bounded reader in all cases: the uncached run
disabled metadata caching at runtime; the cold run populated an empty cache;
and the warm run reused it with a new settings object. Summary background
refresh and document indexing were disabled in all measurements. Window
initialization excludes import and startup confirmation; OS caches and machine
load were not controlled. Values are exploratory medians, in milliseconds:

| Operation | Uncached | Cold cache | Warm cache |
|---|---:|---:|---:|
| Window initialization | 966.65 | 1,238.40 | 778.68 |
| Content-folder scan | 647.83 | 958.14 | 500.57 |

In a further paired run, initialization was 967.07 / 1,251.07 / 779.52 ms
and the content scan was 632.44 / 978.76 / 499.15 ms respectively. The full
startup tree, ordering and event fields for all 540 content records, the
history-row event and association fields, and the navigator model's displayed
rows and hierarchy matched between the uncached, cold and warm runs. These are
fixture comparisons, not proof for every document. The warm scan performed no
profiled text extraction for this fixture; hashing still reads every source's
bytes. Cold scans do extra hashing and cache writes and were slower than
uncached scans. Cache lookup/validation (190.55 ms in the additional warm run),
folder traversal, saved-setting overrides, and Qt tree/navigator work remain
costs. Timings are nested and are not additive.

The SQLite cache contains derived metadata, including date-context snippets,
application-ID evidence, and email/eSTAR attachment descriptors. It is not
encrypted and can contain sensitive information; it does not intentionally
store full document bodies. For native settings it is under the per-user
generic cache location in `URV`; for INI settings it is in `.urv-cache` next to
the settings file. Close URV and remove the applicable chronology SQLite file
and any matching SQLite journal/WAL/SHM files to discard it; it will be rebuilt
on the next scan. Cache entries are bounded and old entries are evicted.
The cache is disabled if its path overlaps a scanned source root. Invalid,
unavailable or corrupt cache data is logged and falls back to extraction.
Warm validation reads the full source, and changed content or parser/runtime
versions cause re-extraction. Initial summary suggestions may remain absent
until explicitly refreshed or selected again.

Verification after the redesign: 46 focused folder, email, eSTAR, cache and
workspace tests passed. A broader 78-test selection had two failures and one
skip; both failures also occurred when cache use was disabled at runtime.
A larger combined test run terminated with a Qt access violation. The existing
full-suite limitations described above remain; a clean full-suite result has
not been established.

## Standalone workspace snapshot infrastructure

`workspace_snapshot.py` can capture a loaded window's current tree and domain
objects and save them in a versioned SQLite snapshot with a SHA-256 integrity
check. The caller supplies protected source roots; the store additionally checks
the captured application and content roots before writing. The snapshot is
unencrypted and may contain sensitive derived metadata and local paths.
Snapshots are limited to 64 MiB of serialized data; unsupported object types
and cyclic object graphs are rejected.

Snapshot startup is dormant in Beta 0.5: the Tools > Enable Snapshot Startup
(Experimental) menu item and its handler were removed. The code remains behind
the off-by-default `features/enable_snapshot_startup` setting. When that flag
is enabled, a snapshot is saved on successful close and loaded on the next
start. Missing, incompatible, invalid or
corrupt snapshots fall back to normal loading. Source repositories are not
validated; the status bar warns that the snapshot may be stale. Refresh every
product and rescan the library to detect source changes. The first enabled
launch uses the normal path unless a compatible snapshot already exists.

The snapshot covers the currently loaded view, not a complete inventory of
disabled or undiscovered sources. Incomplete scans, expanded ZIP folder indexes,
and active product relevance annotations are not saved as startup snapshots.
Settings and application/parser version changes invalidate startup snapshots.
Event objects contain their current effective overrides; the settings
compatibility check rejects a snapshot if saved overrides have changed. The
integrity digest detects accidental changes but does not authenticate data.
Snapshot creation can fail for unsupported settings or tree payloads; the
failure is logged and the next startup falls back to normal loading.

Run `python -m unittest test_workspace_snapshot_equivalence` from `dev` for a
standalone synthetic-workspace equivalence report. It compares loaded domain
objects and projected chronology rows with a round trip through SQLite, using
the fixture's existing QSettings for the row projection. It reconstructs a
temporary test tree, not the production navigator, and checks that Python file
opens, directory scans and PDF opens are not used during reconstruction.
The report lists omitted application-state fields separately from runtime-only
Qt objects; it does not establish coverage of every workspace or view.

### Experimental startup benchmark

On the Windows machine described above, a synthetic workspace contained one
product with one linked one-sequence eCTD application, 500 approximately 1 KiB
text files and 40 identical one-page PDFs in 20 folders. With Qt offscreen,
library root discovery and unrelated summary/index workers disabled, one warm-up
pair was followed by three paired starts using the same settings and files.
The normal start used the existing validated per-file metadata cache; snapshot
starts explicitly forbade library and workspace scanning. The comparison
measured window construction, showing the window and processing pending events,
excluding Python imports, splash/confirmation and snapshot writes on close.
OS caches and shared-machine load were not controlled.

| Startup path | Samples (ms) | Median (ms) |
|---|---|---:|
| Current | 1,173.25; 1,092.62; 1,114.94 | 1,114.94 |
| Snapshot | 512.93; 491.14; 511.22 | 511.22 |

All three pairs produced 521 equivalent projected chronology rows. These
exploratory synthetic timings are not cold-start or production guarantees.
