# Universal DMS profile schema and security policy

**Status:** Step 1 design baseline; Step 2 universal runtime implemented and tested  
**Schema:** [`DMS_PROFILE_SCHEMA_1.0.json`](./DMS_PROFILE_SCHEMA_1.0.json)  
**Credential-free mock profiles:** [MasterControl](./DMS_PROFILE_MASTERCONTROL_MOCK.json), [Veeva Vault](./DMS_PROFILE_VAULT_MOCK.json), [ZenQMS](./DMS_PROFILE_ZENQMS_MOCK.json)

This specification defines a constrained, declarative input to the single
`UniversalDmsConnector` implementation in `../universal_dms_connector.py`.
Profiles describe API differences. Standard URV uses user-managed connections:
the user reviews the destination and authentication method and confirms before
the first test or connection. Confirmation is held in memory for the exact
profile; profile changes and application restart require confirmation again.
Profiles are stored locally without credentials. Renaming preserves the stable
identifier, and product references survive deletion but cannot be opened until
the connection is restored.

### Shared-responsibility boundary

URV validates the bounded operation grammar, requires HTTPS with certificate
and hostname verification, restricts destinations, methods and headers, and
does not follow redirects. User-managed connections deny non-global network
addresses. The connection's selected origin and routes are bound into an
in-memory runtime policy after validation; this is **not** independent approval.
Credentials and session tokens are transient; an OS credential vault is not
implemented.

URV cannot determine whether an arbitrary DMS endpoint actually behaves as its
configured operation claims. In particular, POST authentication and search can
have server-side effects, and even GET can be implemented with side effects.
The DMS enforces the supplied account's permissions. Verify endpoints and use
read-only or least-privilege credentials; URV does not guarantee read-only
behavior against arbitrary servers.

The three bundled mock approvals remain pinned. A trusted caller may instead
inject an independent enterprise policy; when supplied, it is enforced for all
custom profiles without fallback to user-managed mode. Standard URV has no
enterprise policy-provisioning, expiry or revocation mechanism. Deploying one
requires an independently protected trust anchor and policy authority.

The form edits a bounded subset of schema 1.0: existing template endpoints,
metadata pointers, MIME types, simple GET page/offset parameters, standard
GET version history, and API-key, bearer-token or username/password-session
authentication. Complex template operations are retained but are not generally
editable in the form. Folder browsing, OAuth, SSO and arbitrary scripting are
not implemented. Current-version downloads require a configured response
identity check; unsupported API structures require future development.

The examples are illustrative configurations for the local synthetic mocks.
They contain no credentials and are not certified configurations for real
vendor services.

## 1. Schema and validation rules

The profile schema uses JSON Schema Draft 2020-12 and `schema_version: "1.0"`.
The top-level profile is closed to unknown fields. Unknown profile versions
must be rejected, never guessed or silently upgraded.

### Top-level fields

| Field | Required | Meaning and constraints |
|---|---:|---|
| `schema_version` | Yes | Exact schema version string; currently `1.0`. |
| `profile_id` | Yes | Stable profile key, 1–128 characters; letters, digits, dot, underscore and hyphen. |
| `source_system` | Yes | Stable source label, same identifier syntax. It is descriptive, not an authorization grant. |
| `repository_id` | Yes | Stable tenant/repository identifier from configuration; 1–256 characters. Must not contain a secret. |
| `connection` | Yes | URL, optional API version, bounded timeouts and resource limits; optional allowlisted non-secret headers. |
| `authentication` | Yes | Exactly one of static API key/Bearer token or username/password session authentication. |
| `capabilities` | Yes | Explicit booleans, search result kind and allowlisted filter names. These are declarations, not proof. |
| `operations` | Yes | Search, metadata, history and download behavior, with optional connection validation request. |
| `metadata` | Yes | Original metadata preservation, source identity mappings and normalized field mappings. |
| `errors` | Yes | Ordered HTTP-status/body-code translations and a safe fallback. |
| `extensions` | No | Optional namespaced primitive values; inert and ignored by the engine. |

### Connection defaults and constraints

All timeouts and limits are required in schema version 1.0; profiles may not
raise their ceilings. The baseline ceilings are:

| Setting | Permitted maximum |
|---|---:|
| TCP/TLS connect timeout | 30 seconds |
| Read timeout | 60 seconds |
| Whole workflow deadline | 180 seconds |
| JSON response | 2 MiB |
| Download | 512 MiB or the lower URV file limit |
| Pages per workflow | 1,000 |
| Records per workflow | 100,000 |
| Requests per workflow | 100 |

The engine applies the lowest of profile, global security-policy, caller and
existing URV file limits. It rejects a response that exceeds a limit; it does
not silently truncate it. `base_url` may be HTTP or HTTPS in the schema so the
local examples can describe loopback mocks; runtime security policy decides
whether that URL is allowed. Runtime validation must also reject URL userinfo,
query strings and fragments. A profile cannot enable its own HTTP exception.

Only syntactically approved ordinary headers may be configured. The profile
schema rejects authorization, cookie, host, proxy, method-override and
hop-by-hop header names; the runtime policy applies a header allowlist.
Authentication headers are injected by the credential boundary and redacted
from diagnostics.

### Authentication forms

* `api_key` and `bearer_token` refer to an opaque `credential_slot` resolved
  externally. `send_as` names an approved header and optional literal prefix.
  An optional validation operation checks the credential before use.
* `username_password_session` defines a POST login request, separate named
  credential slots, a JSON Pointer success condition and token extraction
  pointer, the token's approved header, expiration signals and renewal policy.
* Session tokens are ephemeral. On a configured and verified expiration, the
  engine may discard the token, re-resolve credentials and authenticate once.
  It must not loop on a failed renewal. A revoked or invalid credential is a
  safe authentication error, not a retry signal.
* Literal secrets, passwords, bearer values, session IDs and refresh tokens
  are invalid profile data. Credential-slot names are references, not values.
  The strict loader must reject credential references outside the configured
  authentication header or login body, reject literal values in credential
  fields, and scan for likely accidental secrets before any network request.

### Operations and closed grammar

An API request has a required operation `role`, HTTP method and relative path.
Only `GET` and `POST` exist in the schema. `POST` requires explicit `json` or
`form` encoding and a bounded structured body. `GET` cannot have a body.
Path variables are declared by name and resolve only from typed inputs such as
the requested document/version identity or a validated record field. The
runtime must require an exact match between placeholders and declared
parameters, encode every value as one path segment, and reject traversal,
absolute URLs, query/fragment injection and undeclared variables.

Every request role is limited to `validate`, `login`, `search`, `metadata`,
`history` or `download`. A role describes intent; it does **not** grant
permission or prove server behavior. A runtime policy binds roles to the
selected origin, HTTP method and canonical path template.

Request body/query templates contain JSON primitives, bounded arrays/objects,
typed `$ref` inputs or one of the enumerated operations below. Response access
uses RFC 6901 JSON Pointers only. Header extraction is limited to the response
headers needed for validation and identity/version verification.

#### Permitted transformations

1. JSON Pointer lookup; missing, null, wrong type, duplicate or ambiguous
   values are explicit conditions, not empty-string defaults.
2. Safe scalar type checks/conversions for string, integer, number, boolean,
   ISO date and ISO date-time. Original JSON values are retained.
3. Bounded concatenation of configured pointers and short literal separators
   (for example major + "." + minor). It cannot call functions or format
   arbitrary objects.
4. Allowlisted search-field mapping and literal equality/contains/LIKE
   comparisons. Field names always come from the profile's allowlist, never
   directly from user input.
5. The restricted query builders `field_parameters`, `field_clauses` and
   `select_where`. The latter generates only a fixed SELECT/FROM/WHERE/ORDER
   BY/LIMIT/OFFSET grammar, with allowlisted fields, operators, quoting and
   escaping. It is not a general SQL or VQL evaluator.
6. Pagination modes `page`, `offset` and `continuation`. Each has explicit
   starting value, size and end condition. Continuation tokens can only be
   read by a configured JSON Pointer and inserted into a declared query/body
   field. Opaque cursor values are not interpreted.
7. Bounded exact-match lookups, deterministic version selection and shallow
   joins of configured response rows. Each lookup declares `lookup_filters`
   binding allowed search fields to typed identity inputs; returned rows must
   still match those identity values before they can be used. Document
   aggregation explicitly names stable `aggregate_fields` and fails closed on
   conflicting values. Each workflow has request, page, record, byte and
   deadline ceilings. Duplicate matches fail closed when a single result is
   required.
8. Identity equality checks and version checks against configured response
   pointers/headers. Version verification is true only when the server
   response carries evidence that unambiguously matches the requested version.

The grammar prohibits Python, shell commands, dynamic evaluation, arbitrary
regular expressions, arbitrary query fragments, arbitrary HTTP methods,
arbitrary headers, redirect-driven workflows, recursive workflows, and
unbounded loops. If an API needs behavior outside this grammar, report
`UNSUPPORTED`; do not add a one-off vendor branch to the universal engine.

### Pagination and response extraction

The schema distinguishes a page number from an offset and a continuation
token. Page numbering starts at the configured zero- or one-based value.
Totals, rows and continuation values are extracted with JSON Pointers.
Implementations must validate page/offset progress, repeated tokens, duplicate
identities and inconsistent totals. A provider whose search omits inaccessible
records cannot be reported as complete merely because its own total was
reached; completeness remains unknown unless the API provides sufficient
evidence.

Search `result_kind` is either `document` or `version`. The connector must not
silently collapse version rows into documents or expand documents into
versions. Any configured aggregation retains original source rows and checks
that supposedly document-level fields agree. A
`consistent_document_fields` aggregation lists its `aggregate_fields`
explicitly; only those stable values are surfaced as document metadata.
Version-specific values such as status or revision dates remain missing at
document scope unless the profile provides a separate reliable mapping.

### Metadata, dates and provenance

`preserve_original` is required to be true. The original source response (or
bounded original rows sufficient to reproduce the mapping) remains available
separately from normalized values. Every normalized field names its source
pointer or supported transformation and a source/inferred state.
When a configured source is absent, null, ambiguous or the wrong type, the
runtime reports that normalized value as missing/invalid rather than
substituting an empty string or a different record's value.

Date mapping must state the source role, confidence and context. Configuration
cannot mark a vendor date reviewer-confirmed. Dates default to unknown
confidence. A date extracted from source metadata is not thereby a regulatory
submission date. Creation, modification, approval, effective, expiry and
document dates retain their distinct meanings. If URV later derives a calendar
date from a timestamp, it is inferred and retains the original timestamp and
timezone provenance.
`high` confidence describes the mapping/source evidence only; it is not user
verification or regulatory acceptance.

Stable identity includes connection profile, source system, repository,
original document identifier and optional source version identifier. A
document number, key, title, InfoCard ID and version label are separate
metadata unless the API explicitly defines one as its canonical identifier.
Derived version labels are marked inferred; do not replace the source's native
version identifier.

### Capabilities and errors

Capabilities explicitly distinguish discovery, metadata/full-text search,
filters, result kind, pagination, history, downloads and exact-version
retrieval. Capability declarations are validated against operations. For
example, `exact_version_retrieval: true` requires a supported version
download target and non-empty verification requirements. A supported download
must declare content types and a maximum byte count.

Error rules are ordered and match HTTP status and, optionally, a body code
obtained from a JSON Pointer. Only the common contract's existing error set is
currently standard: authentication, session expired, permission denied,
not found, locked, network, timeout, unsupported, invalid response and limit
exceeded. A download whose response content type is not allowed by the profile
returns the runtime-generated `unsupported_format` error. This does not expand
the permitted content types. The fallback is a sanitized standard error. Vendor messages, error
bodies, URL query strings, credentials and metadata are not copied into
exceptions or logs.

The development DMS dialog retains its active connection in memory when closed
and reuses it when reopened. Disconnect explicitly or exit URV to clear the
connection and credentials. A retrieved document is opened in the existing
viewer before the dialog closes; rendering failures leave the dialog connected.
The viewer identifies versions the source did not verify.

## 2. Runtime security policy

Profiles describe requested operations. User-managed profiles are validated
and confirmed by the user; their runtime policy is derived from that profile.
An independently supplied policy can instead enforce enterprise restrictions.

### Endpoint and origin approval

Before each network request, the runtime validates its origin and resolved
addresses and checks the requested endpoint against its runtime policy. The
policy binds:

* profile ID and approved profile digest/version;
* scheme, normalized hostname, port and allowed resolved address ranges;
* allowed operation roles, exact HTTP methods and canonical path templates;
* whether authentication credentials may be sent to that origin;
* request and response limits, redirect policy and TLS requirements.

Paths are templates with typed placeholders, not user-supplied regex patterns.
The profile may not add an endpoint, widen a path, change an operation's role
or method, or enable a destination outside its runtime policy. Changing a
user-managed profile requires renewed confirmation; an enterprise-managed
profile requires a matching independently supplied policy.

At connection time, resolve DNS and validate the resulting addresses against
policy; revalidate on reconnect to reduce DNS-rebinding/SSRF risk. Preserve
hostname certificate validation and SNI. Deny loopback, private, link-local,
multicast and cloud metadata ranges by default. User-managed connections do not
offer a private-network exception; a separately supplied enterprise policy can
explicitly authorize intended internal network ranges.

### Method-level read-only enforcement

The security layer, not merely the schema, enforces methods and endpoint roles:

* `GET` is allowed only for configured validation, search, metadata, history
  and download paths.
* `POST` is allowed only for configured authentication/login, search or
  validation paths with the configured encoding/body shape.
* `PUT`, `PATCH`, `DELETE`, `HEAD`-as-workflow, checkout/checkin, upload,
  create, update and delete operation roles are not implemented or permitted.
* POST is not assumed read-only from its method name. In user-managed mode
  users must verify the configured endpoint and use a least-privilege account.
  Authentication/session creation and server audit recording can have effects.

The pinned mock profiles do not use document-creation or checkout/checkin
endpoints. A user-managed profile cannot prove that a configured endpoint is
read-only; explicitly configured write operation roles are rejected.

### Transport, bounds and redirects

HTTPS with certificate and hostname verification is mandatory for real
systems. There is no `verify_tls: false` profile setting. HTTP is allowed only
when a separate administrator policy explicitly approves a mock endpoint on a
literal loopback IP and exact port. `localhost` DNS aliases and arbitrary
private IPs are not sufficient by themselves.

Redirects are rejected by default. If a future policy ever permits one, the
destination must independently pass origin and path approval and credentials
must never be forwarded across origins. Step 2 should keep redirect support
off.

Enforce connection, read and total deadlines, maximum response and document
bytes, request count, page count, record count, retry count and maximum
concurrent requests. Stream downloads only into bounded memory for the
existing URV viewer flow; do not persist a remote document cache in this
phase. Validate status, content type, content length, JSON shape, PDF signature
where applicable, and requested versus returned identity/version.

### Logging and error handling

Never log credential material, Authorization/Cookie headers, login bodies,
session IDs, search body contents, full source metadata or document bytes.
Do not include full request URLs when user-supplied search terms or tokens
could appear in them. Log only profile ID, approved operation role, sanitized
origin identifier, status, duration, byte/page counts and safe standardized
error code. Exception chaining must not leak lower-level HTTP exception text.

## 3. Credential-provider boundary

The connector receives an injected provider through a narrow interface:

```text
CredentialProvider.resolve(profile_id, credential_slot) -> SecretLease
SecretLease.reveal_for_request() -> secret value
SecretLease.close() -> discard/release secret material
```

`CredentialProvider` and short-lived `SecretLease` implement this boundary.
`MemoryCredentialProvider` is supplied for transient development/testing;
it is not persistent secure storage. `resolve` provides one API key/Bearer
token or the username/password pair needed for configured login, fails
explicitly when unavailable, and never falls back to profile text.

The initial test provider may read test secrets from process memory/environment
for one test invocation only; it must not write them to profiles, settings,
logs or source files. Production integration should use the operating
system's protected credential service (Windows Credential Manager; equivalent
Keychain/libsecret provider on other supported platforms). Profiles persist
only opaque credential-slot names. Tokens returned by login live in memory,
are associated with the approved profile/origin, expire with the session and
are discarded on disconnect, renewal failure or process shutdown.

Python strings cannot be reliably zeroized. The implementation minimizes
secret copies and lifetime, avoid repr/serialization, prevent exception
chaining from including headers/bodies, and use short-lived leases. OS-vault
integration, migration and recovery are separate security-reviewed work.

## 4. Mock compatibility assessment

| Mock | Profile representation | Supported by profile + generic grammar | Explicit limitation |
|---|---|---|---|
| MasterControl | Static API-key slot in Bearer header; `GET /info`; POST JSON search; zero-based `page`/`size`; InfoCard, revision-list and file endpoints; typed JSON Pointer mappings. | Authentication, InfoCard discovery/search, metadata, revision history, page navigation, current PDF and 401/403/404/409 mappings. Search can be POST because policy allowlists that exact read-search path. | Historical download is unsupported: the mock's `mainFile` always resolves its current revision. File response proves document number but does not independently prove revision. Current download must stay version-unverified. Read-only mock key's metadata visibility differs from README claim. |
| Veeva Vault | Username/password form POST to `/auth`; session ID in raw `Authorization`; POST form VQL query; `LIMIT`/`OFFSET`; JSON Pointers for document/version metadata. | Session creation/renewal, documents, metadata, history listing, current PDF, page/offset traversal and 401/404/423 mapping. The restricted SELECT/WHERE builder emits only allowlisted fields/operators. | Mock's `/versions/{n}/file` route calls the same current file function; exact retrieval is false. Version list `id` is ordinal, not a stable version ID; use an explicitly inferred major.minor identity and preserve both source numbers. Version-specific fields are sparse. VQL mock parser has limited quoting/grammar. |
| ZenQMS | Static Bearer token; POST JSON search; Lucene-subset field clauses; one-based page-size pagination; version rows; history through bounded, identity-filtered search; exact version path. | Version discovery/search, stable-field document aggregation, version metadata, history, current-effective selection, exact download using mock version/document headers, and 401/403/404 mappings. | Search hides inaccessible categories without an error, so completeness is unknown and empty results cannot distinguish missing from inaccessible. Key lookup reports permission explicitly but requires a key ID. Mock-only headers are not real-service certification. |

Static inspection references:

The mock folders now live in OneDrive at `C:\Users\mmatt\OneDrive\Mock stuff\URV_Mocks\`.

* MasterControl `mock-mc\README.md` and
  `mock-mc\server.py` define bearer-key auth, InfoCard
  search, revision resolution and current-only file behavior.
* Vault `mock-vault\README.md` and
  `mock-vault\server.py` define login, VQL, sessions,
  version listings and the current-file implementation.
* ZenQMS `mock-zqms\README.md` and
  `mock-zqms\server.py` define version search, access
  filtering, key lookup and version-specific PDF headers.
* Cross-mock `API_REFERENCE.md` summarizes the
  three route and response conventions.

All three profiles describe only mock-documented routes. No actual credentials
are included. The local HTTP URLs require separate explicit test-policy
approval; profile data is not that approval.

## 5. Behaviors not represented or not guaranteed

1. **Arbitrary vendor auth protocols:** the profile supports static header
   secrets and a username/password login returning one token. OAuth device
   grants, multi-step challenge authentication, certificates, signed requests,
   MFA and refresh-token rotation need future general capabilities or remain
   unsupported. Do not solve them with profile scripts.
2. **Per-record capabilities:** the common contract has profile-wide boolean
   capabilities. It cannot say “download is supported for this record except
   draft/locked objects” or “exact version only for a subset.” The runtime can
   map documented permission/lock errors and reject unsupported records, but
   no profile boolean can predict every record-level outcome.
3. **Versioned metadata schema:** some APIs (Vault mock) expose sparse revision
   metadata while document fields describe current state. Schema permits
   lookups and bounded joins, but there is no universal guarantee that a
   historical status/date belongs to the exact revision. Preserve absence and
   source scope rather than copying current fields.
4. **Search result shape:** `result_kind` distinguishes documents from
   versions, but the existing contract `SearchPage` does not carry a complete
   record-kind descriptor. Profile-aware consumers must retain profile
   semantics until an additive, backward-compatible contract extension is
   approved.
5. **Version-specific download verification:** capability declarations cannot
   manufacture server evidence. MasterControl/Vault mocks do not support
   exact historical file retrieval. ZenQMS's mock headers are test-only.
6. **Rate limiting:** current `ErrorCode` has no rate-limited/retry-after
   variant. For Step 2, fail safely using a standardized network error and no
   automatic retry, or approve an additive vendor-neutral `RATE_LIMITED`
   contract code before implementation. This schema does not pretend the
   current contract already has that code.
7. **Source totals and permission filtering:** the engine cannot claim
   completeness when the API silently omits inaccessible items. Mark results
   `UNKNOWN`; do not issue extra requests to broaden access.
8. **Remote content-source integration:** existing
   [content_sources.py](../content_sources.py) uses a local origin path.
   Remote documents must remain outside that local-file abstraction unless a
   later interface explicitly models remote origin/provenance.

## 6. Reusable implementation and eventual connector retirement

Keep the current implementations unchanged during Step 1:

* [dms_connector.py](../dms_connector.py): identity, capability gating,
  `DmsError`, metadata states, date evidence, bounded in-memory download
  contract and stream closing remain the foundation.
* [zenqms_connector.py](../zenqms_connector.py): safe HTTP behavior, unique
  JSON member checks, bounded JSON/history, pagination cursor binding,
  field/value validation, permission handling and exact-version header
  checks are useful engine/test references. Its endpoint/query/metadata
  mappings should become the ZenQMS profile.
* [mastercontrol_connector.py](../mastercontrol_connector.py): tenant-prefixed
  path handling, InfoCard/revision distinction, current-only capability,
  current file identity validation, checked-out error mapping and bounded PDF
  streaming should inform generic operations and tests. Its vendor mappings
  should become the MasterControl profile.
* Existing connector tests are characterization references and provide
  response/error/version edge cases. Keep them as regression tests until
  profile-driven live tests establish equivalent behavior.

If Step 2's universal implementation passes those tests with all three
profiles and without vendor branches, the two connector classes may become
unnecessary operationally. Do not delete them in Step 2; retire them only in a
separate approved change after parity, maintenance and import/call-site review.

## 7. Unresolved design decisions

* Approver identity, profile signing/digests, profile update/revocation and
  storage/permissions for profile files.
* Exact endpoint allowlist representation and administration workflow,
  including safe deployment of mock exceptions.
* Whether production config is local files, centrally managed policy-backed
  records or both.
* The standardized handling of HTTP 429/retry-after without unsafe retries.
* Whether and how `Capabilities` should express partial/per-record support,
  search result kind and safe download evidence.
* Whether source metadata should be retained wholly in memory or selectively
  redacted for sensitive fields while still retaining provenance.
* How to associate remote documents with URV applications only through
  explicit user verification, without making source-system identifiers
  application identifiers.
* Whether connection validation should be mandatory for every profile; a
  validation request can itself be a POST but must still be individually
  approved.
* Real-vendor behavior, tokens, TLS requirements, API quotas, retention terms
  and permission semantics have not been tested or certified.

## 8. Step 2 implementation requirements and acceptance

1. Preserve the existing `DmsConnector` contract and local-folder behavior.
   Any proposed common-contract change requires a separate compatibility case
   and backward-compatibility tests.
2. Implement a strict loader for schema 1.0. Validate JSON Schema plus
   cross-field invariants: path placeholders, role/method rules, operation
   references, lookup filters bound to identity inputs and allowed search
   fields, supported capabilities, exact-version evidence, bounded pagination,
   date mapping requirements and secret exclusion.
3. Enforce the runtime policy before transport. User-managed connections require
   explicit confirmation; injected enterprise policies remain independent.
   Deny unknown methods, headers, redirects and private address ranges by default.
4. Implement only the finite operation grammar in this document. Test query
   escaping against each mock's parser, including quotes, backslashes,
   operators, Unicode, duplicate fields and empty values.
5. Use an injected credential-provider interface. Test missing credentials,
   rejected credentials, session expiry, one renewal attempt, disconnect,
   secret-safe repr/errors and absence of plaintext profile persistence.
6. Apply global and per-profile ceilings to every request, response, workflow,
   page, join and download. Detect malformed JSON, duplicate keys, wrong
   content types, truncated/oversized bodies, loops, stale cursors and identity
   mismatches. Redirects stay disabled.
7. Preserve original IDs/metadata and field/date provenance; never infer a
   submission date. Test absent, null, invalid and conflicting field values.
8. Run live mock integration tests for all profiles with an owned process and
   teardown. Assert exact historical downloads are rejected for MasterControl
   and Vault; test ZenQMS exact-version mismatch and restricted-category
   visibility. Assert every server-observed method/path is policy-approved.
9. Run the existing contract and connector suites as parity tests plus
   focused URV local-content, chronology/search and identity regressions.
   Keep the previously observed `_remember_product_order` stall separate and
   report it rather than changing unrelated application code.
10. Demonstrate extensibility using a fourth, previously unseen test API with
    header API-key auth, GET search, opaque continuation, nested JSON metadata
    and version-specific download evidence. The test must add a profile and
    fixtures only—no changes to universal connector code.

**Step 2 acceptance:** one unchanged universal connector passes all three live
mock profiles and a fourth profile; no vendor-specific Python branches are
needed; profiles contain no credentials or executable content; runtime policy
gates network requests; source identities and metadata remain
traceable; unsupported/version-unverified behavior fails explicitly; and
existing local-folder functionality remains unchanged.

## 9. Step 2 runtime delivery

The implementation is [universal_dms_connector.py](../universal_dms_connector.py).
It implements the existing `DmsConnector` contract and uses the profiles above;
it does not alter local-folder loading or URV UI behavior. Independent
`EndpointApproval` entries bind a profile digest, normalized origin, exact
role/method/path-template set, approved headers, credential permission and
network ranges. HTTP is accepted only for an explicitly approved literal
loopback mock. Redirects are not followed.

The runtime currently supports static API-key/Bearer credentials and one
username/password session login with bounded one-time renewal. Credentials
are injected through `CredentialProvider`; only a transient in-memory
development provider ships here. Production OS credential-store integration
remains separate work. The workflow applies request/page/record/response/
download limits, timeouts, JSON validation, identity comparisons and
version-evidence checks. It does not create a persistent document cache.

The Vault profile maps its public `type` filter to the source `type__v` field.
The ZenQMS current-document download prepares version history before selecting
the current effective row. These are configuration corrections; no
vendor-specific connector logic was added to the runtime. The v1.0
`vql_select_where` operation name remains a compatibility alias for the same
generic `select_where` processor; new profiles use the generic name.

The fourth-API regression fixture is a test-only API: it uses an API-key
header, GET discovery with an opaque continuation token, nested metadata, a
separate version-metadata endpoint and document/version response headers to
verify exact file retrieval. It adds no connector code.

Focused validation command:

```text
python -m unittest test_dms_connection_management test_dms_integration_ui test_dms_sources test_universal_dms_connector test_dms_connector test_application_refresh test_node_icons -v
```

Real mock processes are owned and stopped by the integration test. The tests
also verify the mock source/seed files remain unchanged. The connector remains
generic and is reused by the connection UI and Navigator. The three
user-managed mock authentication tests simulate the TLS transport because the
mocks expose HTTP only. On Windows, an additional temporary-certificate test
exercises a real TLS handshake and verifies hostname and certificate rejection.
