# Session consumers and projections

The [session kernel](session-kernel.md) owns execution truth. Named consumers
retain separate acknowledged ordered prefixes; a batch preserves entire commits
with inclusive first/last positions. A host transaction SHOULD commit projection
and ACK together, and rollback MUST restore both. Consumer work requires no
execution lease. Wake is a hint; scanning recovers due work, queued inputs,
dependency changes and consumer lag, including unprojected terminals. No-deadline
waits and unresolved dependencies MUST NOT spin.

## Yield scheduling and host responsibilities

These requirements apply to current S1/W4 execution. Declared Python local App
Server, Interactive and Runner entry points MUST use the same core W4 worker path
for yielding. Surface producer capture and Python adoption remain governed by the
support matrix; a declaration surface is not adoption proof.

Under W4, each LocalWorker has one coordinator and one bounded drive slot. The
coordinator makes periodic scans and claims due work through SQL; the coordinator
and drive thread each use their own store/connection. PostgreSQL claims with
`FOR NO KEY UPDATE ... SKIP LOCKED`. Wake is a droppable coalescing hint, so a lost
wake MUST NOT lose work and a wake marker is not correctness state. An empty scan
MUST NOT repeat model calls, tool effects or receipts. Input push MUST NOT create a
root run independently of the worker. Predictive work filters MUST NOT determine
correctness.

One process-level LeaseKeeper has its own connection, renews only lease rows and
does not drive sessions. Session writes MUST verify the database lease owner,
epoch and unexpired deadline in the committing transaction. Renewal affects
liveness; the database fence makes a stale owner unable to write. Correctness MUST
NOT depend on process-local scheduling, renewal/value or commit locks, and no
same-thread reentry exception is a current requirement.

Admission within a nested or host-owned transaction MUST NOT wait synchronously
for an execution owner. Wake/recovery observes inputs only after the actual
outermost commit; savepoint release is not commit. Rollback or failed commit may
leave an empty hint but MUST NOT dispatch rolled-back inputs or publish a
successful terminal for them. Each atomic admission unit MUST include applicable
host writes, child creation/start and parent admission in the same real database
transaction. The host MUST exclusively own the shared raw connection for that
unit. Concurrent native host/runtime transactions on that connection are
unsupported, and the SDK does not promise to detect them. A host MUST NOT wrap a
whole drive/poll in an outer write transaction: savepoints retain its locks.
These requirements do not add a connection checkout or transaction callback API.

The host that creates a run owns its wake, cancellation and completion handoff.
A wake retains root and target session identity until a new owner can recover
committed work. Cancellation targets its admitted turn and MUST NOT transfer to
a successor. Closing a local owner discards hints, never durable inputs; another
worker's periodic scan can recover them. Late child delivery remains an atomic
input push and delivery ACK, including after yielding.

Startup or asynchronous completion errors MUST retain their original identity
and reach the host error path with the target session ID. Lease loss, stop or
completion MUST NOT mutate another owner's claim. An unstarted worker cannot
publish completion. A reported execution/read failure MUST NOT be turned into a
guessed business terminal or trigger repeated reads of corrupt state. Only
verified retained records authorize terminal notifications. Callback defects must
escape through the host's existing error boundary; an admission ACK already
attempted MUST NOT cause a second RPC response on later failure.

A retained provider-query failure is scoped to the original session, turn,
operation and attempt. Its fence MUST NOT be rebound to a later healthy wait,
including another wait in the same turn. Input admission alone is not permission
to retry the failed query: inputs still pass through the core's typed readers
and authentication while the original query remains fenced. Unrelated input
consumption or head growth MUST NOT clear that fence. Both execution and pure
observation paths MUST reconcile it against the retained original wait; another
worker's definitive completion, cancellation or terminal turn can resolve the
old error without a local execution claim. A new failing operation has its own
error identity and notification acknowledgement. Retained records remain the
sole authority for business terminals.

Tool completions use the bounded [tool result projection](tool-results.md).
Raw result bodies and private resource locators MUST NOT travel in the
`tool_result` diagnostic. Reprojection changes event bytes under stable IDs;
hosts with immutable materialized events must account for their own projection
version boundary, independently of kernel record schema versions.

External delivery before ACK is at least once. A crash may duplicate delivery;
stable record/event/item IDs provide deduplication. An ACK proves consumption,
not successful notification or business acceptance. Event stores are projection
and sink capabilities: SessionRunEventStore and a JSONL sink do not introduce a
second execution or event ledger.

Tracing retains a separate cursor and commits ACK before invoking nontransactional
processors. Delivery is at most once: an ACK-to-dispatch crash or processor failure
may lose telemetry. Ambient transactions that can roll back a delivered span MUST
be rejected. Detached span data never grants execution authority.

## Children, host state and projection requirements

| Area | Requirement |
| --- | --- |
| One delegation mechanism | create_sub_task, configured children, Agent.as_tool, BackgroundAgentTask and handoff MUST share atomic admission, independently scheduled child session and terminal delivery. No recursive Runner or child execution under the parent lease. |
| Admission | Child creation, frozen definition/input, parent started/parked records and background admission result MUST commit together with applicable host writes. Child principal inherits parent; policy/budget/workspace/model/prompt/JSON state freeze before admission. |
| Completion | Child terminal input and child_delivery ACK MUST be atomic. Authenticate original child session/turn/generation, parent delivery target, terminal position/digest/status/result. Same-ID same-byte delivery replays; altered bytes conflict. A blocking batch needs every authenticated sibling terminal for its real completion result; a [declared observation](yieldable-waits.md) MAY instead yield to steer without ending the children. |
| WAIT_USER | Keep intermediate wait on the child. Host reply targets child session/turn/interaction; parent remains parked until authenticated terminal or the declared observation yields. Yielding does not answer the child. A child's later continuation MUST NOT replace the original terminal named in the handle. |
| Background | Initial admission receipt is deterministically running. Poll/wait reads records; cancel writes inbox. Reconstructed handles read the same identity. Notification reaches the next safe model boundary; delivery after owning turn ends is audit-only and cannot start a new turn. |
| Cancellation | Parent closure MUST atomically enqueue stable targeted cancellation for live descendants, including background children; each child propagates it. No-start child cancels before dispatch. Unknown dispatched child effects stay unconfirmed until terminal evidence, then audit. Yielding a [declared observation](yieldable-waits.md) is not parent closure and MUST NOT cancel its children, whose later handling follows the Background row. |
| Handoff | Terminal child continuation; source does not resume model work. Use admission-derived count/maximum even after higher live configuration. Over-limit is durable failed result. Validate target execution/output, not the source's temporary transfer marker. |
| Host bindings | Durable shared_state/result state is JSON-only. Hosts re-supply required object references through Runtime.host_bindings. Missing names raise MissingHostBinding before execution; no shadowing durable keys, replacement/deletion, pickle or transaction rollback promise for object mutation. |
| Events/results | Pure projection of a consistent retained prefix; old results stop at their original terminal prefix. Events are at least once with stable IDs; child admission/completion belong to parent run and carry child identity. No second event or thread ledger. |
| Event identity | Current projection uses `sk/{D([session_id,record_id])}/{slot}`; slot distinguishes event/agent/diagnostic/etc. Memory lifecycle projections preserve the event identity retained in the committed memory boundary snapshot. Call ID is `{operation_id}/{attempt}`; App Server item ID is `item_{event_id}`. Replay preserves retained timestamp and identity. |
| Live streaming | Assistant/reasoning/tool deltas are volatile, optional and ordered within delivery. Sink loss MUST NOT affect definitive receipt content or recovery. |
| Tracing | Separate traces cursor MUST commit ACK before nontransactional processors. At most once; ACK-to-dispatch crash or processor failure may lose telemetry. Reject ambient transactions that could roll back an already delivered span. Stable spans and detached data do not grant state authority. |

Runtime span projection uses only the verified S1 structural records and SQL
envelope times. It MUST NOT hydrate protected content or project product events
to serve a trace-only sink. Processor callbacks receive independent copies of the
same span fields as the JSONL trace sink. Span kind, stable span/parent/turn
identifiers and times come from the structural prefix. A span start has empty
`metadata`. A span end has only `metadata.status`. Run and agent spans use the
committed `turn_ended.status`. A started tool span uses `completed` after
`op_completed`, or `abandoned` if still open when the turn ends. Tool `completed`
records operation closure and carries no claim about the logical tool result.
Hosts keep caller-supplied structural identifiers free of user content. Business
result and authorized body export retain their own access boundaries.

Fixtures: `session_projection_s1.json`, `session_semantics.json`,
`configured_sub_agent.json`, `configured_sub_agent_events.jsonl`,
`public_configured_sub_agent.json`, `manager_tool_envelope.json`,
`handoff_contract.json`, `runner_trace.jsonl` and `runner_trace_spans.json`.

## Custom child batches

A custom child callback MAY return one child specification or a nonempty sequence.
Every member MUST be a child specification with the same background flag. Empty,
invalid-member and mixed-background batches raise a typed invalid-batch error
before child creation or parent park. Callback host SQL writes, every child and
initial input, parent started/parked records and background result MUST commit
in one transaction or roll back together. Nontransactional effects inside the
callback have no rollback guarantee and MUST NOT be used for admission. Custom
and delegated batches use the same siblings, completion, cancellation and
late/duplicate evidence rules.

## Isolated supervision and retry

A scan MUST handle later items after any individual runtime factory, drive,
projection or dispatch exception and MUST surface all failures after the scan.
The host MAY supply dispatch(session identity) instead of inline execution. In
dispatch mode the scanner MUST NOT construct runtimes or execute drives. Scan
time is independent of drive duration; SQL, dispatch and inline projection
callbacks MUST have host-enforced bounded I/O timeouts. Inline execution remains
the default for in-process hosts and cannot bound scan time independently of
drives. No thread pool or cancellation of arbitrary host code is implied.

Scheduled execution resolves the runtime factory under a lease. Lease renewal
MUST start before calling the factory and continue through preparation until
execution's heartbeat takes over. The starting TTL is explicit and documented;
it is a renewable ownership interval, not a preparation deadline. The returned
runtime's TTL MUST apply at handoff. Renewal uses an independent store connection
(or the memory store's serialized connection). If renewal fails or the epoch is
fenced, the factory result MUST NOT grant execution authority. Every factory
exit MUST stop and join its renewal worker; exception and not-ready deferral and
release MUST use the most recently renewed lease, with normal fencing checks.
Host callbacks and SQL still require bounded I/O; arbitrary factory code cannot
be forcibly cancelled and MUST NOT dispatch execution effects during preparation.

State reads MUST capture one committed record head, inbox watermark and lease
epoch, then read, validate and fold the immutable prefix without holding the
session row lock. Record sequences MUST be bounded by the captured head;
consumed inputs MUST be bounded by that head and the captured inbox watermark.
Later appends, inputs or consumption cannot enter that result. Digest, gap and
reducer validation remain required. Snapshot copying, projections and scans
MUST NOT hold the session row while doing history-sized read work. Mutations
that prepare from history MUST recheck their captured position under the write
lock before committing. Transactional admission and new-record validation keep
their atomicity and fencing requirements.

A typed
not-ready exception with positive integer retry_after_ms MUST defer admission or
the existing turn without a failed terminal or consuming pending input. Other
factory/driver exceptions back off and re-raise. A retry gate MUST cover ready
inbox, due schedules, direct wakes and duplicate lease acquisition. A stale or
expired lease MUST NOT defer work. Deferral MUST preserve every newer execution
schedule and MUST NOT rewrite the log. Consumer failure backoff is independent
of execution leases and other consumers. Backoff expires using database time;
work MUST become discoverable again without a new external signal.

Dispatch itself is at least once, not a queue claim. Hosts MUST bound queued
not-yet-leased duplicate messages with expiry no longer than the scan interval,
or equivalent coalescing, including wake deliveries; bound prefetched/reserved
work too. Lost/expired messages remain runnable for the next scan. Host queue
latency, callback/SQL timeouts and inline-mode drive time are separate from the
beat interval. Fixtures: session_supervision.json; real producer acceptance
requires the Python batch, supervisor and fake transport suites on both stores.

Model selection is session-local durable execution state. Consumers MUST attribute
model-call usage/backend/model from the original planned request, including late
receipts and replay; current selection is never a billing source. Child sessions
retain their own selection state and do not inherit later parent inputs.

User questions project the same retained form in status, snapshot state and event metadata.interaction. See [interactions](interactions.md). Ordinary child messages enqueue steering and cannot infer a human-wait target. Parent terminal driving must process its descendants' queued cancellation controls; a WAIT_USER child never supplies a terminal parent result.
