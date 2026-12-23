# Changelog

## 46.0.1 — 2026-12-23

[Contract 46.0.1](docs/release-46.0.1.md) aligns the hash-pinned build backend with the Python SDK.

## 46.0.0 — 2026-12-23

[Contract 46.0.0](docs/release-46.0.0.md) changes model request defaults, usage accounting and context capacity planning.

## 45.1.0 — 2026-12-18

Add the opt-in App Server reasoning Item stream. `item/reasoning/delta` carries
cycle identity, delivery sequencing and optional character counts, with started
and completed Item lifecycle notifications. Reasoning remains private by default
and reconnect recovery uses the durable `thread/events/list` projection. See
[release notes](docs/release-45.1.0.md).

## 45.0.0 — 2026-12-11

W6b adds the declarative policy document, canonical digest, policy decision point response, multi-approver binding, and the W8 audit consumer with stable JSONL/HTTP delivery, canonical byte verification, and chain/deduplication rules. See [release notes](docs/release-45.0.0.md).

Python adoption is verified for revision
`1ddc6715f23a995e01914507aa43724b6d004470` against Contract revision
`d32c3a83bfc6dc0ce6de35bd04c8b3b501ba50b1`, artifact
`49612793496b33c3ac1a2a79cd10cb0b241d249deef5a145da6d6583bf3ef6fd`, and
[central conformance run 48936077390](https://github.com/AndersonBY/vv-agent-contract/actions/runs/48936077390).
Rust remains frozen at 23.0.0 / 0.21.x.

## 44.2.0 — historical allocation

The optional W5 WebSocket and HTTP/SSE gateway, connection-scoped durable
replay and best-effort assistant streaming were allocated here and carried into
the verified 45.0.0 release. See [release notes](docs/release-44.2.0.md).

## 44.1.0

Add the authenticated approval actor and six strict-policy and content-label
fields to the Python public API inventory. See [release notes](docs/release-44.1.0.md).

## 44.0.0

S1 feature level 5 adds strict content labels, model endpoint checks, and
durable baseline decisions and request-bound approvals. Enabled model requests
can include delimited untrusted text. Earlier S1 sessions retain their recorded
format and behavior. See [release notes](docs/release-44.0.0.md).

## 43.0.2 — draft

Add signed W3 recovery exports from the Python producer on SQLite and
PostgreSQL. See [release notes](docs/release-43.0.2.md).

## 43.0.1 — draft

Add the existing required tool result `directive` to the synthetic W3 exited
lookup vector. See [release notes](docs/release-43.0.1.md).

## 43.0.0 — draft

The server can recover a turn after `approval/resolve`, `turn/action` or
`turn/interrupt` without subscribing the sender. Live notifications go to
authorized subscribers. See [release notes](docs/release-43.0.0.md).

## 42.0.0

Runtime spans project verified structural S1 records. Start metadata is empty
and end metadata has only operation or turn status. Consumers of the removed
metadata and logical tool result status must update.

S1 feature level 4 adds an encrypted compaction counting receipt for cold
replay. Earlier S1 records retain their existing replay and counting semantics.
The storage major, inbox, run-event and App Server versions stay the same.
See [release notes](docs/release-42.0.0.md).

## 41.0.5 — 2026-11-25 — complete App Server A2 evidence refresh

Patch evidence correction. Refresh the canonical App Server A2 fork fixture to
the reviewed producer clock baseline used by the other Contract 41 evidence.
Schemas, wire fields, validation rules and runtime behavior are unchanged. See
[release notes](docs/release-41.0.5.md).

## 41.0.4 — 2026-11-24 — complete deterministic S1 evidence refresh

Patch evidence correction completing the deterministic producer clock baseline across the generated budget, runner, event-store, configured-sub-agent, session-kernel and App Server fixtures. Schemas, wire fields, validation rules and runtime behavior are unchanged. See [release notes](docs/release-41.0.4.md).

## 41.0.3 — 2026-11-24 — deterministic S1 evidence baseline

Patch evidence correction. Regenerated the session-kernel, event, projection and App Server producer fixtures from the reviewed Python producer with one deterministic clock baseline. Schemas, wire fields, validation rules and runtime behavior are unchanged. Python adoption remains pending until the immutable lock and official cross-repository conformance pass. See [release notes](docs/release-41.0.3.md).

## 41.0.2 — S1 evidence correction

Republish the reviewed producer evidence and manifest updates that landed after
the 41.0.1 tag. The observable schemas and behavior remain unchanged.

## 41.0.1 — S1 producer evidence

Refresh the S1 record, inbox, projection and recovery examples from the Python
producer. The current projection is `session_projection_s1.json`. Its content
references resolve through `session_content_capture_s1.json`, which contains
deterministic test values and keys. Independent canonical encoding and the
tenant/session-bound HMAC verify those values. The validator also checks each
reference against its owning session, including nested content. The provider
wait fixture binds the accepted handle to the S1 request digest. The original
Contract 39 projection is retained as historical evidence.

Refresh the model completion capture with the requested model on ordinary
definitive responses and the failure-event sequences after S1 usage records.

Refresh the A2 fork lineage digest from the S1 source record. The fork
receipt, replay and context read now identify the sealed cut record at the
same sequence.

The patch keeps the record, inbox and App Server schemas. It adds logical fold
rejection evidence for modified summary and micro-compaction payloads and
retains the level-3 execution worker's allocation status. Python adoption is
pending independent replay and the required implementation gates.

## 41.0.0 — unreleased — W4 worker routing and W3 execution allocation

This major replaces worker routing behavior while retaining storage S1 and its
existing columns/state machines. The S1 discriminators and level-1 field shapes
remain in the same storage major, but this candidate refreshes the producer
capture: ordinary `ContentLabels.source` now uses the S1 default `[]` instead of
the earlier local capture's `["internal"]`, which changes affected ContentRef MACs
and dependent digests. The captured principal-attributes case retains its explicit
`["internal"]` label.
Level 2 adds a required typed `session_created.bootstrap` and required
`InboxItem.requirements` for `user`, `follow_up` and `model_selection`; the new
fields reject at level 1 and level 2 rejects for any other kind. The bootstrap and
pre-turn requirements are trusted static capability bounds derived from frozen
configuration, including host declarations for custom factories, rather than
opaque content, `definition.capabilities` or pre-admission compile effects.

The single `sk_session` cache is recomputed atomically at creation, turn start,
input publication and turn end. Active turns retain the initial requirements and
union applied/pending model-selection model tags until turn end; idle turns process
both queued inputs and ready pending inputs through the existing apply-to-exhaustion
then stable start order, then bootstrap or level-1 defaults. Its existing `level`
member is the maximum of the monotonic envelope-format floor and applicable routing
requirement levels. A level-2 `session_created` or activated level-2 inbox item keeps
the session at level 2 after turn end even when its nested requirements level is 1;
an activated level-1 `user` or `follow_up` keeps its old bytes and inherits the
level-2 session bootstrap for routing instead of replacing it with empty requirements.
Level-1-only sessions retain their original level-1 behavior. The format floor
includes every stored unconsumed inbox item, including future-unavailable and
otherwise non-ready items; a ready-only count understates the rule. Format level
remains a reader and executor gate, while only tool/model/handler supports are
waived for thin readers. Cache validation permits a legal time projection after the
last authenticated proof boundary, validates it under the claim lock before
refreshing `now`, and rejects signed projections whose boundary precedes the signed
checkpoint/input lower bounds. Weak no-signature mode trusts SQL metadata and
ordering but keeps the same completeness, structural and availability rules. Tool tags
cover `{name,schema,metadata}` for the conservative pre-admission bound and the
exact subset later frozen by `turn_started`; `schema` is the complete OpenAI
function object from the registry, including its function description and strict
flag. Model tags hash each atomic resolved binding's backend, model and nullable
capacity limits, excluding endpoints and never hashing `internal` as one model.
Workers advertise the complete trusted registry and model configuration. Actual
requirements must be a subset of
the bound with the same handler and no lower level; overflow leaves the immutable
input bytes unchanged and exposes an unsatisfiable-bound configuration error
without dispatch, a fabricated terminal or automatic retry. The current producer
has already queued the input before compilation, and the existing control surface
cannot safely discard it; correcting the declaration therefore requires a new
session. No cancellation, supersession or replacement-input protocol is added.
Cache understatement is
checked against existing raw chain and admission proofs before epoch/lease grant.
Tool/model/handler supports remain execution capabilities: an authorized gateway,
thin client or projection consumer with the matching S1 format level may decode and
project records without executor supports, while claim/drive still requires the full
worker match. Reader authorization continues to use the existing tenant, Principal,
RLS and content-label rules.
No active/next state, copied source digest, profile framework, DDL replacement,
second drain, compatibility reader or shim is introduced. Existing immediate model
selection, pending-batch delay, target and replay semantics remain unchanged.

Feature level 3 allocates the W3 command identity and authenticated provider
lookup boundary without adding a record kind, execution store, registry, proxy or
second outcome enum. `turn_started` adds the exact environment capability binding;
`op_planned` tool operations add the stable execution identity and proposal
session-HMAC command digest; `op_prepared` records the final post-hook command
digest used for retries; `provider_evidence` stores the closed lookup result in one
encrypted ContentRef and validates its owner, slot and logical binding before use.
Only an authenticated `not_started` response permits one logged retry with the
same idempotency key and execution ID. `running` reuses the original execution,
`exited` reconciles a Definitive result, and `unknown` never retries start.
Level-2 workers and readers reject level-3 bodies before decode. The W3 fixture is
synthetic contract allocation only. Python source and tests consume it, but that
does not turn it into producer evidence. W3 producer capture, immutable release,
lock/snapshot synchronization, full gates and central adoption remain pending.
See [the 41.0.0 release allocation](docs/release-41.0.0.md).

The after-cycle public hook decision still accepts a bounded, valid host-defined
stop code. Its persisted S1 `stop.code` is now the closed set
`host.policy_stop`, `host_stop`, `hook_stop` and `stopped`; any other valid host
code is recorded as the generic `host_stop`. The original
`"code: message"` diagnostic remains in the encrypted `error` C slot, and
`stop.message` remains the message C slot. Registered producer records keep their
existing code. There is no store version change, migration, compatibility reader
or Rust support claim.

`fixtures/worker_compatibility.json` is marked `contract-allocation-only`, has no
producer capture and does not count as adoption. Python has real-SQL routing and
worker compatibility tests, but no canonical producer capture. Rust remains frozen
at contract 23.0.0 / package series 0.21.x.

`fixtures/trusted_storage_s1.json` was refreshed from two byte-identical clean
producer runs at Python revision
`a5061281b95e92c528ea96c4b46dd57c28280b9b`, source-tree SHA-256
`393a1518ae2934e525403d0eebcae5b7e302bbe955ac6d389f1761cf11fc7d51`.
The capture carries 10 accepted and 26 rejected S1 cases and has fixture SHA-256
`47775bf5230a16c387388caaa912c788d446ff88c3fdaab3b776e9c402807f84`.
It records ordinary content with the default empty source labels and the explicit
internal principal attributes. The level-1 provider handle remains separate from
the uncaptured level-3 `provider_lookup` slot. Neither v40.0.0 nor v41.0.0 has an
immutable release, release URL or published artifact; this local evidence leaves
`support-matrix.json` `in-progress` and does not close adoption.

B5 compaction source authority is not part of 41.0.0. Replacing the existing
`source_digest` preimage or `prefix_ids`/`tail_ids` identity changes the meaning,
identity and validation of existing fields, so the version policy requires a new
major. The refreshed S1 capture described above is a separate producer correction;
the proposed Contract 42 domain-separated, session-scoped source reference is
recorded in [the B5 source authority proposal](docs/contract-42-b5-source-authority.md).

## 40.0.0 — unreleased — trusted storage S1 schema allocation

This major replaces the current session storage discriminators with logical and SQL
`"S1"` plus `feature_level=1`. Record and inbox envelopes now require tenant-scoped
Principal/actor, admission/input proofs, frozen session requirements,
policy/environment/usage/tokenizer slots, and closed ContentRef labels. Logical C
fields use reference form. Storage `record_digest`, `chain_digest`, sequence,
writer epoch and creation time live in a separate envelope excluded from record
identity. Unknown fields and levels reject.

This is a contract-first allocation: no Python S1 producer or storage implementation
is claimed, and the 39.0.0 producer captures remain historical evidence rather than
S1 adoption. There is no compatibility reader, alias, legacy decoder or dual format.
Rust remains frozen at contract 23.0.0 / package series 0.21.x. See
[release notes](docs/release-40.0.0.md).

## 39.0.0 — unreleased — concise session-schema diagnostics

Closed session-schema failures report exactly `invalid session schema`, without
customer input or schema dumps. Concrete jsonschema causes and pretty-print
identity are not compatibility requirements. Specific semantic, parser and
duplicate-member messages, fixed provider/model-selection codes, rejection
boundaries, canonical bytes and IDs retain their behavior.

This major changes a public diagnostic that can reach App Server clients.
Record 1, inbox 3, SQL layouts, RunEvent v6, App Server v5 and frozen definitions
remain unchanged; no data migration, store drain or historical decoder is
required. Python P1 may remain 0.36.x. Rust stays frozen at 23.0.0 / 0.21.x.

Local real-producer evidence is in `fixtures/session_record_diagnostics.json`,
generated by Python `scripts/record_codec_fixtures.py` and checked by its producer
comparison test. Immutable publication/lock/snapshot, required Python full gates
and central adoption remain pending.
See [release notes](docs/release-39.0.0.md).

## 38.0.0 — unreleased — SQL yieldable waits and L1

- Yield callbacks observe read-only host state; verified child terminal results
  and references are supplied, files stay on the host delivery path.
- Provider acceptance recovery preserves and authenticates the original yield
  declaration; later conflicting attachments/queries are rejected.
- L1 serializes lease renewal/publication and rejects synchronous poll reentry.
  Long receipt candidates include content SHA-256; structured yield bodies validate.
- Local App Server, Interactive and Runner retain declarations but do not yield.
  Shared raw connections require exclusive host use; concurrent native
  transactions are unsupported. L2–L5 remain unfixed.

Hosts can declare foreground child and Accepted provider observations yieldable
on steer. Results and steering commit together; children continue and notify by
background rules, provider handles close without cancellation. Optional closed
record fields reject old readers. No SQL migration or global schema bump. Python
0.35.0 local implementation; immutable publication/adoption pending. Frozen Rust
does not support this capability. See [release notes](docs/release-38.0.0.md).

## 37.0.0 — 2026-11-07 — unseen input protection

New sessions freeze input protection in the closed creation seed. Summary,
emergency, microcompaction, hooks and replay preserve inputs until an adopted
primary response commits. Rejections, endpoint retries, Unknown and non-primary
receipts do not advance coverage. Existing undeclared sessions retain prior
behavior. Python 0.33.3 rejects the new declaration. See
[release notes](docs/release-37.0.0.md). Python adoption is in progress; frozen Rust
does not support this capability. No global schema changes.

Model completion now uses final vv-llm >=0.10.1 evidence. New sessions freeze
`response_rejection=true`: content filtering and refusal without answer text
fail with HTTP 200 model_request_rejected and a safe descriptor. Hosts must close
or replace temporary streamed text; rejected partial output is not history.
Refusal text with no content becomes the assistant answer. Missing termination
EOF is Unknown with existing retries; degraded observation preserves behavior.
Old sessions remain readable and continuable by 0.33.3; declared sessions and
derived dependents stay on the new runtime. No store schema bump.


## 36.0.0 — 2026-11-06 — context and quota classification

Quota and time-window signals now veto only generic `too many tokens` and
`request too large` matches in the same text source. `per request` remains
input-size evidence outside 429. HTTP 429 accepts only the explicit context
allowlist and content-specific string-limit rule; other 429s retain rejection
backoff without compaction. Non-429 explicit context markers keep priority over
quota. `context window exceeded` and `model context window is` now recover;
`too large for model with N maximum context length` remains covered by the
explicit maximum-context marker. Adapter flags use the same classification.

This corrects a normative defect but changes observable results, so versioning
policy requires a major release. 413, uncertainty vetoes, observation coverage
and exception graph traversal retain their behavior. No schema, protocol, store
or frozen-definition boundary is added; historical receipts are unchanged.
Real kernel producers add quota/request/window cases without replacing existing
vectors. Python release snapshot/adoption remains pending; Rust stays frozen
at contract 23.0.0 / package series 0.21.x. See [release notes](docs/release-36.0.0.md).


## 35.0.0 — 2026-11-06

A provider invocation whose every observed physical send returns 4xx other than
408 has rejected the request. Vendor SDK hidden retries are included. A final 400
after a timeout or 5xx stays Unknown. Unobservable adapters require an explicit
assertion, and uncertainty anywhere in the exception graph vetoes even that. Retrying it as though
execution might have succeeded wastes requests and leaves hosts waiting for an
outcome that is already known. Model 4xx responses other than 408 now produce a
confirmed failure with a safe status, provider code/type and message. Permanent
rejections stop immediately; 429 and adapter-confirmed temporary rejections can
retry with retained backoff and end as confirmed failure when exhausted.

A 4xx counts only after its entire raw response body reaches EOF and decodes
successfully; unread/closed bodies and decoder failures remain Unknown, including
413. Every non-408 4xx is pre-read within min(request read timeout, 10 seconds)
and 1 MiB of raw/decoded bytes; exceeded bounds stay Unknown. Buffered bytes and
the remaining stream, or the original read error, reach the vendor on consumption.
Status, headers, vendor retry decisions/counts and backoff remain unchanged,
including Retry-After, x-should-retry and default 409 retries. Each optional
vendor's import/export failure is isolated and is retried on the next lookup.
Pre-reading runs synchronously without observation threads. Before raw iteration,
the request timeout extension is copied and read capped at the observation
deadline. Extra network wait is at most the deadline plus one recv timeout
(at most 20 seconds); replay keeps that shortened per-recv timeout.

Timeouts, 408, 5xx, dropped connections, interrupted streams and cancellation
keep their existing Unknown behavior. Rejected ordinary summaries keep history
and let the primary call continue. Arbitrary error prose is replaced by a generic explanation; status and validated
code/type reach hosts in failed events. Output repair uses the same safe constructor.
Oversized input is recognized first: real HTTP 400 context errors, HTTP 413 and
content-specific string-length errors keep compaction and its exhaustion boundary.
Content-related rejections stop without endpoint failover. With multiple frozen
endpoints, 401/403/404 try the next endpoint immediately within the existing
attempt limit; a single endpoint is called only once. 429 keeps its backoff and
may retry once even with a single endpoint. Explicit adapter retryability wins
over these defaults. Exhaustion reports the last safe rejection.

This is a major observable behavior change, without a store, protocol or frozen
turn boundary. Old Unknown records are not reinterpreted. Python adoption is
pending; Rust stays frozen at contract 23.0.0 / package 0.21.x.

Provider-native connection/timeout failures also veto rejection and oversized-input
recovery when the low-level cause is absent. Concurrent sends keep their own
failure evidence; an unindexed failure cannot be cleared by later 4xx responses.
Observation preserves provider network defaults and host proxy/timeout priority,
and callback exit closes streams explicitly. Real producers regenerate the safe
repair diagnostic in the existing session projection and add native-error cases.

## 34.0.0 — 2026-11-05 — search CPU budget correction

33.0.0 incorrectly made 250 ms the cumulative CPU budget for an entire search,
including enumeration and Python's per-line work. In vectorvein.ai's 40,000-line,
1.92 MB acceptance artifact, ordinary regex and literal searches stopped around
lines 24,009 and 25,809, before the target at line 33,333; 0.32.0 completed it.
This was a budget design error, not a catastrophic regex.

Each regex engine invocation now gets its own 250 ms interruptible timeout to
stop catastrophic backtracking. The shared request budget becomes 10 s of thread
CPU across enumeration and all matching. Partial content results keep earlier
hits and interruption coordinates, with different messages for a slow invocation
and the total limit. Local, Memory, S3, artifacts, globs/find_files and child
exclusion filters use these rules. Window, page, head and file size limits stay
unchanged.

This changes existing observable behavior, so the versioning policy requires a
major contract release. Tool schemas, frozen definitions, records, inbox, SQL,
events and App Server wire versions do not change. No old decoder or frozen-turn
compatibility branch is needed for this handler correction. Python adoption is
pending; Rust retains its verified contract 23.0.0 / package series 0.21.x.

## 33.0.0 — 2026-11-04 — artifact reread gaps

Major: replace lossy compaction authorization scopes with type-separated task
and session identities, and change existing read_file, search and terminal
failure behavior. Ordinary UUID-like task paths stay byte-identical.
read_file adds start_char with a fixed 12,000-character page and returns
continuation coordinates on every truncated page. Page notices participate in
body byte counts. Search scans oversized lines with overlap and character columns.
All model-controlled content, glob and child exclusion matching has an
interruptible cumulative request budget; timeouts are explicit and reverse mode
is rejected. Word matching includes combining marks: \w/\b/\W change for
`a\u0301b`; case-insensitive `i` no longer matches dotless `ı` in the portable
matcher. Terminal output failures preserve command results and return retention
unavailable without recovery pointers.

No record, inbox, SQL or App Server version changes. Frozen executable turns
with the old read_file schema fail the existing definition guard. Old compaction
objects remain stored but are no longer model-readable through tools.
Nonliteral task IDs also change artifact directories: lowercase `s-` prefixes,
separators, IDs over 64 characters and non-ASCII IDs lose model read authorization
for their old paths. Only 1–64 ASCII characters matching
`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`, without the lowercase `s-` prefix, preserve
their literal directory. Guard closure preserves unconfirmed provider waits
when the turn is not marked cancelled and cancellation cannot prove a definitive
outcome; late results are audit-only. User cancel/abort retains its existing
`op_unknown` behavior, including `provider_result_invalid` for invalid Definitive replies.

## 32.1.1 — 2026-11-03

Correct `bounded_tool_result.json`: the released 32.1.0 fixture omitted
`metadata.vv_artifact` from `canonical_results.truncated_bash` and
`canonical_results.truncated_error`. Both existing producer captures must record
`source_complete=false` and `capture_completeness_unverified`, with the artifact
reference and source bound to the admitted operation. A second generator had
refreshed only `unified_projection`, preserving stale canonical results. The
session-kernel generator now owns the whole fixture.

This patch corrects evidence only. Runtime behavior, normative tool-result rules
and all schema versions are unchanged; there is no store boundary.
Implementations must re-sync their pinned snapshot to 32.1.1.

## 32.1.0

Apply the existing 12,000-character projection at the kernel completion boundary
for every previously untruncated tool result. Stream full received text into
exclusive immutable storage before committing its verified reference. Reserved
`metadata.vv_artifact` binds the reference to the admitted operation and records
capture completeness; unknown producer capture completeness remains explicit.
Archive failure marks recovery unavailable without retrying a completed effect.
Search retained artifacts through a task-scoped, read-only search_files route with
real artifact line numbers and bounded streaming results. New completion previews
name the recovery path and describe both read_file ranges and search_files regexes.
New writes check the exclusive writer's byte count and available file metadata;
existing objects still require full UTF-8, digest and size validation.
Record schema 1 and inbox schema 3 are unchanged.

## 32.0.0

App Server v5 and public API v15 register host tool providers and validate their
results before completion. Missing bindings retain waits. Cancellation retains
unconfirmed external work. Record schema 1, inbox schema 3, SQLite user_version 3
and RunEvent v6 stay unchanged; this is not a store boundary.

Bounded, replayable tool results and paged body/resource reads share the exact
completion record identity. Workspace retention is optional: immutable backends
name existing versions without copying; copying backends own private snapshots.
The raw tool-result diagnostic body is replaced by the bounded descriptor.
Every resource page requires host authorization.

Typed retained user forms now appear in status, snapshot state and event replay.
respond takes a target and typed answer. Free text remains legal for all forms
and produces a labeled free_text result; selections are checked strictly. Direct
inbox replies receive the same validation. Child routing follows admitted graphs,
and parent cancellation drains descendant controls. Ordinary child messages queue
steering rather than guessing a human-wait target. Resource backends support range
reads with per-page immutable version checks and cached digest verification.
Python exports a public heartbeat-stopped signal.

32.0.0 adoption evidence is retained in release history. The support matrix owns
current implementation adoption status.


## 31.0.0

Require renewal throughout runtime factory preparation and fenced handoff of the
latest lease, including failure and not-ready cleanup. Require captured-prefix
state reads without history-sized session row lock holds. These replace the
previous preparation lifetime behavior, so this is a major behavior release.
Record schema 1, inbox schema 3, SQL layouts, public API inventory v14 and
App Server v4 stay unchanged. Python adoption is in-progress; Rust stays frozen.

## 30.1.0

- Add thread/fork with stable cross-node creation, ended-turn cuts, copied context,
  frozen model selection, lineage and opaque host workspace binding.
- Retain readable compaction artifact references without copying workspace files.
- No record, inbox, SQL store or App Server version boundary. Python adoption is
  in-progress pending immutable release and central CI; Rust remains frozen.

## 30.0.0

App Server v4 adds context reads and durable manual compaction. Model listing
replaces the previous closed shape with nullable catalog capabilities and limits.
This shape change requires a major contract release. Record schema 1, inbox
schema 3, SQL layouts and RunEvent v6 stay unchanged. Python adoption and
central CI are in progress; Rust keeps its frozen baseline.

## 29.1.0

Add durable tool compaction intent and fresh summary dependencies before child
admission. Summary-only child preparation preserves parent context. Reuse the
model ledger, receipt selection and Unknown fences. No store boundary. Python
adoption and central CI remain in progress; Rust stays frozen.

## 29.0.0

Endpoint IDs are routing, not model or runtime identity. Each new model plan
uses its current client ordering hook, including after model selection. A
missing endpoint closes an undispatched attempt with endpoint_unavailable and
empty usage. Started attempts retain their evidence and retry limits. Existing
0.24/0.25 records remain readable; record, inbox and SQL schemas do not change.
Python adoption and central CI are pending. Rust stays at its frozen baseline.

## 28.0.0

App Server v3 adds stable inbox submissions, cross-connection control and
approval, bounded record cursor replay and detailed execution status. Default
SessionDriver surfaces share the provider model ID resolver; App Server also
binds its host resolver hook and authorizes thread methods. Client IDs cannot overlap internal IDs. Lifecycle
notifications follow durable turns on every subscribed node. Python adoption is
pending-adoption; Rust remains frozen. No record, inbox or SQL schema changes.
The embedded server exposes wake(thread_id). Lease retries wait for each renewed
or replacement holder's expiry; child delivery wakes the parent after commit.
Disconnected recovery does not subscribe dead connections; approvals remain durable.
Observers back off independently per session, survive
transient errors and release store locks before projection or transport I/O.
Re-subscription starts at the head or active turn, and releases unused positions.
Default model-ID resolution filters the configured backend first and uses the
resolved endpoint model_id. Controller actionIds written before the 0.25.0
upgrade are not deduplicated afterwards: drain them or do not retry them across
the upgrade.

## 27.0.0

Durable session-scoped model_selection inbox (schema 3), retained route/settings
and resolved model binding, boundary-only latest-wins/clear behavior, rejection
without poisoning, per-plan execution/billing/capacity and App Server submission.
Public API inventory v11. Python 0.24.0 adoption pending; Rust remains frozen.

## 26.0.0 — major (candidate)

- Inbox schema 2 requires provider_result.usage as an object; empty means no
  observed usage. Missing, null, invalid and extra fields reject.
- Retain authenticated late usage in canonical completions and typed billing
  projections, including audit attempts. Result and usage bytes both participate
  in completed-attempt replay/conflict checks; replay never bills twice.
- Public API inventory v10 records the inbox/accounting rule. Record schema 1,
  RunEvent v6, model-call v2, task-token-usage v3, TokenUsage v1 and App Server v2
  keep their shapes. Provider submit/query usage remains authoritative.
- Python adoption and central verification pending; Rust stays frozen at v23.

## 25.0.0 — major (local candidate)

- Add atomic custom child batches and typed invalid-batch rejection.
- Add isolated dispatch supervision and lease-fenced readiness/failure retry.
- Public API inventory v9; existing wire shapes unchanged.
- Python adoption pending; no central verification recorded. Rust stays frozen.

## 24.0.1 — patch

Evidence correction; no wire shape or normative behavior change. The 24.0.0
generator captured an App Server kernel defect: the frozen definition's
`memory_settings` used default limits (`model_context_window` 279000,
`model_max_output_tokens` null) instead of the resolved provider limits already
recorded in task metadata (128000 / 16384). Regenerated from the corrected real
producer: `session_records.jsonl` (line 46), `session_codec_vectors.json`
(vector 45) and `session_projection.json` (thread_2, thread_3 turn_started),
including the derived definition digest, canonical bytes and SHA-256. All other
fixtures are byte-identical to 24.0.0. Python F3 adoption pending; Rust frozen at
23.0.0 / 0.21.x.

## 24.0.0 — major

One ordered session log/inbox kernel owns execution, recovery and projections.
Retire require_reconciliation, checkpoint, deferred, distributed and controller
surfaces, their configuration, readers and tests. Storage layout remains outside
the language-neutral contract. Python F3 adoption is pending; Rust is frozen at
23.0.0 / 0.21.x, verified baseline
00f4240786f1adea1dc0c4730da8ddd06a5ab8ac.

| Source / item | v23 behavior | 24.0.0 behavior | Owning doc / fixture |
| --- | --- | --- | --- |
| Maker: execution authority | Checkpoint/controller/distributed and transcript stores | One log/inbox kernel; no require_reconciliation | session-kernel.md / session_semantics.json, public_api.json |
| F2d-1 ask_user | Reply resumes a successor run | Reply completes original turn/op with one definitive receipt | session-kernel.md / completion_policy.json, runner_session_messages.jsonl |
| F2d-1 no-tool wait | Returned WAIT_USER; successor resume | Real turn_parked; same-turn user reply, no fabricated tool | session-kernel.md / completion_policy.json |
| F2d-1 approval deadline | Immediate provider decision can pass zero timeout | Absolute park deadline includes decision time; expired allow rejects | session-kernel.md / approval_tool_policy.json |
| F2d-1 cancel | Function/SDK path can throw CancelledError without terminal event | Durable cancelled terminal/event; confirmed stop versus unknown | stream-events.md / runner_terminal.json, run_events.jsonl |
| F2d-1 hooks | Process callbacks without unified boundary recovery | Committed result reused; precommit interruption may rerun | after-cycle-lifecycle.md / session_semantics.json |
| F2d-1 Bash | Process-local manager | Explicit original-owner/live-manager reattach limit; otherwise unknown | bash-process-management.md / session_semantics.json |
| F2d-2 boundary wire | No boundary_recorded | Seven closed stages retain callbacks/decisions | session-kernel.md / session_record.schema.json, session_records.jsonl |
| F2d-2 added fields | No kernel endpoint/interaction/archive/completion evidence fields | endpoint_id, interaction_result, micro_usage, child_result.status | session-kernel.md / session_record.schema.json, session_inbox.schema.json |
| F2d-2 tool budget | Preflight without durable whole-batch reservation | Atomic model receipt + reservation + plans; skipped reserved calls count | run-budgets.md / run_budget.json, budget_events.jsonl |
| F2d-2 internal tokens | Repair absent from public call ledger | All internal calls/attempts counted, including repair | model-call-accounting.md / token_usage.json |
| F2d-2 unavailable wall | Old process interval cannot be reconstructed uniformly | Lost interval unavailable; strict stop, no downtime estimate | run-budgets.md / run_budget.json |
| F2d-2 tracing | Immediate processor delivery | ACK-first at most once; possible telemetry loss | stream-events.md / runner_trace_spans.json |
| F2d-2 events | Immediate event/outbox paths | At-least-once projection; stable external deduplication IDs | stream-events.md / event_store_replay.jsonl |
| F2d-2 child event ownership | Configured lifecycle belongs to child run | Parent record/run owns admission/completion and carries child identity | session-consumers.md / configured_sub_agent_events.jsonl |
| F2d-2 endpoints | Internal client fallback/retry merged in ledger | Independent logged logical attempts; vendor HTTP retries observed; max(2,endpoints) | model-call-accounting.md / token_usage.json, runner_events.jsonl |
| F2d-2 coercion/repair | Coercion may throw; no repair public enum | Durable failed output; budgeted logged repair, unknown never retried | output-validation.md / output_validation.json, public_api.json |
| F2d-2 rejected summary | Identical summary callback can repeat | Same source/mode/tail reuses receipt even if rejected | session-kernel.md / session_compaction.json, memory_lifecycle.json |
| F2d-3 delegation | Separate configured/SDK/background/handoff execution adapters | One atomic child mechanism | session-kernel.md / configured_sub_agent.json, public_configured_sub_agent.json |
| F2d-3 child wait | Intermediate child WAIT_USER can complete parent tool | Child keeps wait; parent adopts only terminal | session-consumers.md / manager_tool_envelope.json, session_semantics.json |
| F2d-3 background | Start snapshot races child execution; in-process handles | Start=running; read/control from records/inbox after reconstruction | session-consumers.md / public_api.json, session_semantics.json |
| F2d-3 handoff | Mutable live limit; over-limit RuntimeError; source marker guardrail | Admitted count/limit; durable failure; target validation only | session-kernel.md / handoff_contract.json |
| F2d-3 shared_state | Arbitrary Python objects in state | Durable JSON plus explicit host bindings; MissingHostBinding | session-kernel.md / result_public.json, public_api.json |
| F2d-3 Agent.as_tool cancel | Can throw CancelledError | Durable child cancelled terminal and failed/cancelled projection | session-kernel.md / public_configured_sub_agent.json |
| F2d-3 added fields | No admitted child descriptor/siblings/delegation/binding namespace | Exact closed and reserved fields in §§2.4, 2.7 | session-kernel.md / session_record.schema.json, run_definition.json |
| F2d-4 entrypoints | Old defaults; private selector only in F2 | Runner/interactive/CLI/App Server share kernel; selector deleted in F3 | parity-contract.md / public_api.json, cli_contract.json |
| F2d-4 thread metadata | Independent ThreadStore | Thread=session, turn=run; attributes.app_server sole metadata home | session-kernel.md / app_server_observable.json |
| F2d-4 multimodal | Input stored on old thread/run path | Original input + frozen vv_session.input_messages survive rebuild | session-kernel.md / app_server_observable.json, run_definition.json |
| F2d-4 wait projection | turn/completed interpreted as final attempt/run result | interrupted attempt is nonterminal; same turn continues, one turn_ended | session-kernel.md / app_server_observable.json |
| F2d-4 ask_user item | WAIT_RESPONSE tool item can appear before reply | Safe interaction projection until definitive tool receipt | session-kernel.md / app_server_observable.json |
| F2d-4 restart owner/status | stale running thread→idle | Preserve active turn and original approval owner; no repeat calls | session-kernel.md / app_server_observable.json |
| F2d-4 closed thread | Resume can reopen ephemeral closed status | Durable closed boundary; start fails -32602 Thread is closed | session-kernel.md / app_server_observable.json |
| F2d-4 history | Default App Server has no shared transcript session | Later turns use same session's full retained context projection | session-kernel.md / app_server_observable.json, runner_session_messages.jsonl |
| F2d-4 action | Controller receipt/revision/outbox-derived projection | Inbox admission; immediate accepted/running; no controller fields | session-kernel.md / app_server_observable.json |
| F2d-4 approval order | Relative requested/request order unspecified | approval/requested projection precedes owner approval/request | session-kernel.md / app_server_observable.json |
| F2d-4 resume wire | checkpointKey and summaries | Only threadId/turnId; records supply result, no summaries | session-kernel.md / app_server_observable.json |
| F2d-4 client cursor | thread/read cursor; thread/resume lacks schema field | thread/resume afterItemId, stable timeline replay | session-kernel.md / app_server_observable.json |
| F2d-4 interaction wire | Prompt-only sanitized status | Safe interaction identities and interactions[] | session-kernel.md / app_server_observable.json |
| F2d-4 item/model identities | Separately generated turn/run/call identities | turnId=runId; record-derived operation/call/item identities | session-kernel.md / app_server_observable.json, token_usage.json |

| Reviewer versions | RunEvent v5, model-call v1, task-token-usage v2, App Server v1, API v7 | RunEvent v6, model-call v2 with output_repair, task-token-usage v3, protocolVersion v2, public API v8; TokenUsage v1 retained | stream-events.md / token_usage.json, public_api.json |
| Reviewer Q2 | Null summary ID stringified | compact/{source_digest}/{mode} omits final segment; non-null appends summary_operation_id | session-kernel.md / session_compaction.json |
| Reviewer Q3 | Separate session_* reserved task/request keys; shared state inside usage | One closed vv_session per metadata map; compile rejects user vv_session; op_completed.shared_state separate from measurements | session-kernel.md / session_record.schema.json |
| Reviewer Q5 | Thread snapshot/status have different enums | One idle/running/interrupted/archived/closed enum and projection everywhere | session-kernel.md / app_server_protocol.json |
| Reviewer Q6/Q7 | Closed resume and disconnected owner behavior | All closed execution resumes -32602 Thread is closed; original approval owner retained, observer cannot approve; unanswered approval resolves at absolute deadline via timeoutDecision | session-kernel.md / approval_tool_policy.json |
| Reviewer Q9 | Hash anchors could accept newline | Exactly 64 lowercase hex characters; full-match with trailing-newline negative | session-kernel.md / session_invalid.json |
| Reviewer Q10 / v-claw | replace_messages hydration, replace_shared_state retry reset, clear_queues and writable session access | Creation-time closed attributes.seed={messages,shared_state}, both required; projects before first context/state; v-claw seeds a new durable session; no mid-session mutation | session-kernel.md / session_semantics.json |
| Reviewer inbox | deferred_result | provider_result; provider authentication and retained evidence binding | session-kernel.md / session_inbox.schema.json |

### Fixture actions

- Delete (13): `checkpoint_codec.json`, `checkpoint_config.json`, `checkpoint_resume.json`, `checkpoint_sqlite_canonical.sql`, `checkpoint_store.json`, `controller_command.json`, `deferred_tool.json`, `distributed_run_driver.json`, `distributed_run_envelope.json`, `distributed_worker_response.json`, `operation_journal.json`, `resume_events.jsonl`, `session_sqlite_canonical.sql`.
- Replace (34): `after_cycle_hook.json`, `app_server_observable.json`, `approval_tool_policy.json`, `bounded_tool_result.json`, `budget_events.jsonl`, `completion_policy.json`, `configured_sub_agent.json`, `configured_sub_agent_events.jsonl`, `event_store_replay.jsonl`, `handoff_contract.json`, `llm_stream_projection.json`, `manager_tool_envelope.json`, `memory_lifecycle.json`, `memory_local.json`, `output_validation.json`, `prompt_bundle.json`, `public_api.json`, `public_configured_sub_agent.json`, `result_public.json`, `run_budget.json`, `run_config_controls.json`, `run_definition.json`, `run_events.jsonl`, `run_events_invalid.json`, `run_handle.json`, `runner_events.jsonl`, `runner_session_messages.jsonl`, `runner_terminal.json`, `runner_trace.jsonl`, `runner_trace_spans.json`, `session_codec.json`, `session_items.jsonl`, `token_usage.json`, `tool_metadata.json`.
- New (11): `app_server_protocol.json`, `session_codec_vectors.json`, `session_compaction.json`, `session_inbox.jsonl`, `session_inbox.schema.json`, `session_invalid.json`, `session_projection.json`, `session_record.schema.json`, `session_records.jsonl`, `session_recovery.json`, `session_semantics.json`.
- Keep (7): `assistant_reasoning_history.json`, `bash_process_management.json`, `builtin_tool_behavior.json`, `builtin_tools.json`, `cli_contract.json`, `model_ref.json`, `model_settings.json`.

Five action-ID golden vectors move byte-for-byte in identity value to
app_server_observable.json actionAdmission.commandIdCases; app_server_protocol.json
retains real child-reply identity evidence. Rendered prompts, summaries, artifacts,
cursors and provider deltas preserve their independent content rules.

v23 verification evidence: Python 951ffc4be155321c535d7bbb9cce1eb788b2c27e,
Rust 00f4240786f1adea1dc0c4730da8ddd06a5ab8ac, central run
https://github.com/AndersonBY/vv-agent-contract/actions/runs/37561132745,
2026-10-07T02:32:42Z. This evidence verifies v23 only.


## 23.0.0 — adoption in progress

- Replace history only after an accepted complete-prefix summary; retain an
  atomic raw tail and preserve safely pruned history on failure.
- Preserve the complete localized summary prompts and normalize harmless model
  formatting/schema variations before checking effective summary content.
- Keep typed artifact/cursor evidence in closed summary metadata through
  recompression, session serialization and deterministic receipt replay.
- Re-summarize for emergency recovery or exhaust without dropping history.
- Remove automatic file restoration, duplicate pruning, image stripping and
  obsolete MemoryManager controls; keep current unrelated discriminators.
- Contract authoring is in progress; paired implementation adoption and central
  verification are outstanding.

## 21.0.0

- Separate Bash initial wait (`yield_time_ms`, default 1000, range 0..10000)
  from an optional execution deadline (`timeout_seconds`, range 1..86400).
- Start and running-query receipts are definitive successes that permit the
  next model cycle under a durable checkpoint.
- Add owner-scoped process-tree stop, bounded live output, immutable artifacts,
  and explicit missing/unknown observations without invented exit codes.
- Advance the built-in tool manifest and capability to version 4; remove the
  replaced Bash controls. Paired adoption is pending.

## 20.0.0

- Add an optional first-delivery admission callback to distributed start. A
  false callback result transfers first-delivery ownership to the caller's
  transactional outbox without creating a framework transport receipt.

## 19.0.0

- Workspace edits return a compact replacement receipt and file identity metadata.
- Consecutive edits retain current baseline validation, exact matching, and UTF-8/CRLF preservation.

## 14.0.0

- Distributed recipes accept an empty settings-file path when a registered
  LLM client reference supplies the model client.
- File-backed recipes still require a non-blank path. Missing client
  references fail before execution without file fallback.
- Current closed wire shapes and backend/model/workspace identities remain
  unchanged.

## 13.0.0 — adoption in progress

- Host interaction prompts and response messages retain their original UTF-8
  content across persistence, recovery, notifications, and App Server reads.
- Content digests bind the original payload. Business text and JSON values
  are opaque to the framework, including credential-like examples and URLs.
- Closed schemas, UTF-8 limits, identity checks, CAS, and explicit platform
  credential slots retain their existing boundaries. Wire shapes are unchanged.

Paired implementation and cross-repository verification remain required
before this contract can be marked verified.

## 12.0.0 — pending adoption

- Ordinary definitive `ERROR` tool receipts persist the complete canonical
  `ToolExecutionResult` with `status_code=ERROR` in the existing journal
  `result` field; `result_digest` covers that exact result.
- Retained `OperationError` values are normalized diagnostic projections of
  the result. Checkpoint and session recovery verify the digest and construct
  `Message` directly from `journal.result`, preserving metadata, directive,
  and legal truncation pointers without inference.
- Synthetic terminal `tool_cancelled` closures remain the independent
  resultless exception with no definitive `result_digest`; model-visible
  `tool_outcome_unknown` receipts persist the complete `ERROR` result, digest,
  and `resume_observation` evidence.
- Advanced the operation-journal schema to v5 and checkpoint codec to v10;
  public API, result-public, event, and distributed response shapes are
  unchanged. No new projection, digest, table, index, API, compatibility
  reader, or migration is introduced.

This release remains `pending-adoption` until both language implementations
pin the same contract revision and pass their real producer and cross-language
quality gates.

## 11.0.0 — pending adoption

- Defined one canonical definitive tool receipt event identity for ordinary
  and deferred `tool_call_completed` receipts: `evt_receipt_` followed by the
  shared receipt `identity_key`.
- Reused the closed RFC 8785 receipt identity object
  `{attempt, checkpoint_key, operation_id, request_digest, tool_call_id}`;
  status, result digest, suffixes, and version markers do not affect the
  event ID.
- Required same-identity same-result replays to retain and reuse the event
  ID with zero writes, while same-identity different-result calls remain
  `tool_receipt_conflict` with zero writes.
- Scoped controller wake reaping to
  `CheckpointStore.reap_controller_command_wakes(checkpoint_key, now_ms)` with
  stable `(expected_revision, command_id)` ordering and explicit ambiguous-wake
  reconciliation.

This release remains `pending-adoption` until both language implementations
pin the same contract revision and pass their real producer and cross-language
quality gates.

## 10.0.0 — pending adoption

- Advanced the closed RunEvent discriminator to v5 and the public API
  inventory to `vv-agent-public-api-v7`/schema 7. The AgentResult/result-public
  wire remains v6 and the distributed worker response remains v4.
- Required live-claim cancellation to emit a complete top-level typed
  `run_state_changed` transition with
  `cancel_requested: {from: false, to: true}`.
- Defined a distinct repeated live-cancel command as an atomic applied no-op
  receipt: checkpoint revision, claim, lease, event outbox, and wake outbox
  remain unchanged, with zero-write same-command replay and no duplicate
  state event.
- Standardized completed-outcome rejection at `admit_deferred_batch` on
  `deferred_admission_completed_outcome_invalid`; definitive receipts are not
  rewritten by deferred admission.

This release remains `pending-adoption` until both language implementations
pin the same contract revision and pass their real producer and cross-language
quality gates.

## 9.0.0 — pending adoption

- Added durable per-tool receipts that persist the journal entry and
  `tool_call_completed` event immediately while retaining the active claim.
- Restricted `admit_deferred_batch` to deferred barrier admission and atomic
  claim release; definitive ordinary receipts are never written twice.
- Defined ordinary receipt identity as the sole `identity_key` lookup key;
  `result_digest` is the stored RFC 8785/SHA-256 digest of the complete strict
  `ToolExecutionResult` after canonical typed-writer normalization (empty
  optional metadata is omitted) and drives replay versus typed conflict.
- Upgraded checkpoints to `vv-agent.checkpoint.v9` with `cancel_requested`,
  typed renewal outcomes, expired-claim control recovery, and durable
  `cycle_aborted` lifecycle closure.
- Reserved `commit_cycle` for successful cycle commits; claimed cancellation,
  operator abort, and lease-loss closure use `finalize_claimed`, while an
  unclaimed operator abort uses the existing `finalize` operation.
- Replaced the terminal `resume_observation` field with the breaking v9
  `resume_observations` list, sorted and deduplicated by operation identity;
  each item is projected from the authoritative closed tool journal.
- Bumped the public result wire to version 6, the public API inventory to
  `vv-agent-public-api-v6`/schema 6, and the distributed worker response to
  `vv-agent.distributed-worker-response.v4`; the prior singular result member
  is not accepted by the current readers.
- Made fail-forward ambiguity the default: bounded model retry with duplicate
  risk and model-visible unknown tool outcomes; reconciliation remains explicit.
- Classified post-start timeout and `tool_execution_failed` outcomes as
  ambiguous unless an adapter proves a definitive result.

This major release remains `pending-adoption` until both language
implementations pin the same contract revision and pass their real producer
and cross-language quality gates. Python and Rust producers must adopt these
breaking v9 result, receipt, finalization, and terminal-observation shapes.

## 8.1.2 — pending adoption

- Added canonical invalid coverage requiring `ToolExecutionResult` values with
  `status_code=SUCCESS` and a non-null `error_code` to be rejected.
- Kept wire and runtime behavior unchanged.

This patch remains `pending-adoption` until both language implementations pin
the same contract revision and pass their real producer and cross-language
quality gates.

## 8.1.1 — pending adoption

- Recorded Redis checkpoint atomicity as implementation-neutral
  compare-and-swap transaction semantics. Lua, WATCH/MULTI/EXEC, and
  equivalent transactions satisfy the contract when they preserve the
  required revision, claim, lease, and pending-event fences.
- Kept all wire and runtime behavior unchanged.

This patch remains `pending-adoption` until both language implementations pin
the same contract revision and pass their real producer and cross-language
quality gates.

## 8.1.0 — pending adoption

- Added a task-neutral compiled distributed-start capability. Callers may pass
  an already-compiled `AgentTask`; the framework preserves that prepared task,
  does not re-run compile-time producers, and still returns a passive handle
  without waiting for cycle completion.
- Kept the existing distributed envelope, worker response, checkpoint, and
  driver decision wire shapes unchanged.
- Hardened cross-repository conformance with an isolated Redis service,
  dynamic service-port discovery, and an explicit health probe.

This minor release remains `pending-adoption` until both language
implementations pin the same revision and pass their real producer and
cross-language quality gates.

## 8.0.1 — pending adoption

- Corrected the `claimed_active_cycle` checkpoint fixture by removing an
  accidental top-level `vendor_future` member. Current checkpoint objects stay
  closed; vendor extension data remains valid only under `extension_state`.
- Audited all current checkpoint valid/invalid cases and controller-command
  digest vectors; no digest or state-metadata changes are introduced by this
  patch.

This patch remains `pending-adoption` until both language implementations pin
the same revision and pass their real producer and cross-language quality gates.

## 8.0.0 — pending adoption

- Added the task-neutral `vv-agent.controller-command.v1` closed command wire
  and `vv-agent.controller-command-receipt.v1` durable receipt.
- Added framework-produced host interaction admission with complete strict
  request persistence, an independent full request/response interaction
  record, notification-only `host_interaction_requested` event outbox,
  response-consumed marker, same-logical-cycle recovery, strict CAS fences,
  replay/conflict/stale behavior, and crash-after-commit recovery.
- Kept deferred resolution, terminal successor continuation, and terminal
  `ask_user`/`wait_user` semantics as independent protocols.
- Added canonical SQLite/Redis receipt and interaction indexes, strict UTF-8
  and invalid cases, worker observation mappings, stable App Server `actionId`
  admission/message schema, and concrete C1-C17 fault evidence.
- Aligned host-response recovery with the canonical `recovery` claim mode:
  successful combined recovery increments `resume_attempt` once and propagates
  the new value through the consumed event and next envelope.
- Separated UI notification ambiguity reconciliation from controller wakes;
  notifications now have explicit delivered/retry/abort resolution and an
  `aborted` terminal state.
- Corrected C16 to emit `run_cancelled` with terminal
  `completion_reason=cancelled` and removed the UI notification action from the
  controller receipt outbox protocol.
- Defined the global App Server `command_id` as the length-prefixed
  RFC 8785/JCS UTF-8 SHA-256 derivation of `(threadId, turnId, actionId)`;
  `actionId` remains scope-local while receipts, indexes, replay, and conflict
  checks use the derived id.
- Made producer admission, controller response admission, and notification
  claim/delivery/reconciliation transaction boundaries explicit across the
  SQLite, checkpoint-store, and codec metadata; synchronized aborted
  notification columns with the canonical SQL schema.

This release remains `pending-adoption` until both language implementations
pin the same contract revision and pass their real producer and cross-language
quality gates.
