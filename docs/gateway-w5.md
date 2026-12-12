# W5 network gateway and streams

Contract 44.2.0 adds an optional network gateway for the current App Server
v5 JSON-RPC protocol. The session log and inbox remain the execution authority.
The gateway is an authorized S1 reader and input submitter. Workers alone
claim leases, reconcile operations and invoke providers. The Python
distribution exposes the gateway through the `vv-agent[gateway]` extra.

## Transport and identity

The WebSocket endpoint is `/gateway/v1/ws`. Each WebSocket text message is one
JSON frame. `GET /gateway/v1/events` opens an SSE stream. Each SSE event has one
JSON frame in `data`. The client sends frames through
`POST /gateway/v1/connections/{connectionId}/messages`. HTTP `202` means the
frame was accepted for delivery to that connection's owner. RPC responses and
control results arrive through that SSE stream. SSE event IDs do not carry a
durable replay position. The client presents its durable cursor on subscribe.

An authenticator supplies the trusted principal and tenant before `ready`.
The server issues an opaque connection ID scoped to that principal and tenant.
Every HTTP POST authenticates again and checks its binding to that connection.
A connection ID grants no access by itself. Any gateway can accept and forward
the POST to the short-lived owner of the live SSE connection. This includes
RPC responses to outstanding server requests. A stale or unreachable owner
fails the request without acceptance. A reconnect establishes a fresh connection
on any gateway and restores its subscriptions. No client or load-balancer
affinity is required.

Gateways check an exact allowlist for every supplied browser Origin on
WebSocket, SSE GET and message POST. The default allowlist is empty.
Requests without Origin still authenticate. The host serves cross-origin
HTTP preflight and response headers with the same allowed origins. Browser
WebSockets can authenticate with secure same-origin cookies. HTTP/SSE can
authenticate with a Bearer header on both GET and POST. Keep credentials out
of URLs and serve authenticated traffic over TLS.

Every read, write, subscription, outgoing delta and RPC path applies the
authenticated tenant and per-thread authorization. Missing threads and threads
in another tenant return the same thread-not-found result. The outer control
form uses `error.code = "thread_not_found"`; the inner RPC uses its existing
`-32020` thread-not-found code on the gateway. The host authorization rule and
response on existing local transports are unchanged. Inputs never select the
acting principal or tenant. Authentication, authorization and content clearance
precede serialization of outbound content. Disconnect or access revocation drops
subscriptions and buffered output. Ingress and delivery limits are tenant-scoped;
bounded slow connections cannot block workers or other tenants.

## Frames

Each frame is a closed object with `schemaVersion: "vv-agent.gateway.v1"`,
a `kind`, and exactly the fields shown below. A question mark indicates an
optional field. IDs are nonempty strings. `rpc.message` is validated against the
unchanged App Server v5 JSON-RPC protocol. Unknown outer versions, kinds and
fields fail before tenant state is accessed. Binary frames and arbitrary bytes
are rejected. The [schema](../fixtures/gateway_w5.schema.json) specifies the
outer shapes.

| Direction | Kind | Additional fields |
| --- | --- | --- |
| Server | `ready` | `connectionId` |
| Both | `rpc` | `message` |
| Client | `subscribe` | `requestId, threadId, afterCursor?` |
| Client | `unsubscribe` | `requestId, threadId` |
| Server | `subscribed` | `requestId, threadId, throughCursor` |
| Server | `unsubscribed` | `requestId, threadId` |
| Server | `error` | `requestId, code` |
| Server | `event` | `cursor, event` |
| Server | `checkpoint` | `cursor` |
| Server | `delta` | `threadId, turnId, callId, writerEpoch, lane, startOffset, nextOffset, delta` |

Control error codes are `invalid_frame`, `thread_not_found`,
`permission_denied`, `invalid_cursor`, `limit_exceeded` and
`connection_unavailable`. If no valid request ID can be recovered, a transport
can reject the input without a correlated frame. A durable event carries the
current RunEvent. A connection may also exchange ordinary inner v5 RPCs.
A gateway connection uses the outer `subscribe` for network record delivery.
Inner v5 requests that imply subscription cannot open an extra delivery path or
bypass the network subscription's authorization and replay rules.

## Durable replay

`subscribe` starts a connection-scoped subscription. Its optional
`afterCursor` is the full [EventCursor](session-kernel.md#replay)
`{threadId,seq,offset,recordDigest}`. An absent cursor starts at the beginning
of the visible retained log. The nested `offset` counts consumed events in
the specified record. It does not count bytes. A malformed, stale, out-of-range
or wrong-thread cursor for an authorized thread returns `invalid_cursor`.
Authorization precedes cursor validation that could disclose another tenant's
records.

The server returns a single inclusive `throughCursor` selected from the durable
head. It emits bounded increasing pages after the requested cursor through
that fixed head, then tails strictly after it. Writes committed during catch-up
remain visible to this tail. `checkpoint.cursor` advances across consumed record
positions with no visible event, including filtered events at a positive offset.
The checkpoint carries only the cursor. Emit authorized events in raw prefix
order and deliver a checkpoint before the next visible event after a filtered
gap. Every visible event must be delivered before any checkpoint beyond it.
The client accepts progress on its current authenticated subscription, requires
the same record digest at the same sequence, and applies positions monotonically.
An event or checkpoint advances durable progress once the associated prefix is
applied. The client persists that cursor and deduplicates events by `event_id`.
A checkpoint explicitly accounts for any filtered gap between visible offsets.
Unsubscribe or disconnect drops the volatile subscription. The server creates
no durable consumer cursor or second ledger. A reconnect does not resubmit
writes. Existing stable input and action IDs govern deliberate write retries.

Writes commit the existing inbox transaction before a wake hint can be sent.
A WakeBus hint contains only the tenant and session identity and can be lost,
reordered or repeated. Workers discover pending committed inputs and expired
leases without the hint. Gateway tailing also falls back to the durable store.
A worker takeover follows the existing lease, epoch and outcome rules.

## Live output

A stream key is scoped to the authenticated tenant and contains thread, turn,
model call attempt (`callId`), `writerEpoch`, and `lane`. The gateway exposes
only `lane: "assistant"` for model-visible public assistant text permitted by
the current user's content authorization. Private reasoning, provider payloads,
and undispatched tool arguments are excluded. Tenants appear in internal keys,
not in frames. A higher writer epoch never appends to the lower epoch's buffer.
After takeover or a definitive result, delayed lower-epoch frames are ignored.

Offsets are nonnegative JSON-safe integers, start from zero per key and count
raw UTF-8 bytes. `startOffset` is inclusive and `nextOffset` is exclusive.
For each nonempty `delta`, `nextOffset = startOffset + utf8ByteLength(delta)`.
The gateway refuses malformed Unicode, bad lengths or invalid offsets. StreamBus
`from_offset` names the next-byte boundary. It may return complete available
chunks at or after that point and need not retain older chunks. Duplicate or
out-of-order data must not append duplicate text. A gap marks a best-effort
projection incomplete. The definitive retained event or item replaces the
buffer for the same call/item. `model_call_completed.call_id` identifies the
completed model stream. Its accounting payload carries no assistant text.
An authorized `run_completed.final_output` or v5 `thread/read` restores the
durable display after volatile loss. Diagnostic bodies that the principal
cannot read are omitted. Live data never advances a durable cursor,
authorizes an action, confirms completion or implies retry eligibility.

In-process and PostgreSQL LISTEN/NOTIFY support WakeBus and StreamBus. Redis is
optional. PostgreSQL notification payloads are visible to other listening roles
connected to the same database. A deployment therefore isolates the broker
to its trusted roles or uses authenticated encryption for notifications.
Channels, key scope, size limits and bounded buffers must preserve tenant
confidentiality and isolation even when the broker drops messages.

## Acceptance

The W5 allocation is included in the verified Contract 45.0.0 Python adoption.
The final 1.2.0 gate used the frozen Python/Contract pair and canonical plan
recorded in [the Python release notes](https://github.com/AndersonBY/vv-agent/blob/main/docs/releases/1.2.0.md).
The historical topology capture below keeps its original revision binding; it
is not relabeled as a fresh release-topology run.

The generated TypeScript package reuses the existing v5 types and validates the
gateway frames. It restores subscriptions with fresh authentication and bounded
backoff after connection loss. Run the same replay and authorization cases over
both transports. A two-gateway, two-worker exercise starts on A, reconnects to B,
gets the complete durable prefix and subsequent live text, and continues after
the original worker dies. Capture network and bus output from the real producer,
including dropped wakes and deltas, cross-tenant indistinguishability and
bounded slow-client behavior.

The allocation vectors in `gateway_w5.json` provide synthetic frame examples and
scenario requirements. The separate topology capture contains the observations
emitted by the real WebSocket and SSE integration tests in pytest's
`gateway_topology` property. It records the original cursor digests and offsets,
writer epochs, dropped wake, incomplete UTF-8 preview, 21 applied durable events,
one SQL side effect, and process exits. The Node client checked repair from the
durable result. Python compared the entire applied stream with PostgreSQL and
checked the unique terminal record and side-effect row. Those comparisons are
assertions in `tests/gateway/test_distributed_gateway.py` and
`tests/gateway/distributed_client.mjs`. The capture contains the test's selected
topology properties. [Producer capture](../fixtures/gateway_w5_producer/topology.json)

The historical focused run used Python `5cb50cf75be99b512f79d2dd01ab6cf91c50bef3`
and Contract draft source `a1c58e686bc572611a86c1e1e789e99becd5b229`. The
Python release lock used `534d7fb3df5f66711f451e7a90c5188257480a84`. Record
digests are specific to each runtime observation. Given the original focused
delivery, the extractor verifies its revision and JUnit digest before checking
the exact committed bytes. These are historical topology evidence; current
adoption is recorded by the Contract 45.0.0 support matrix.

```sh
python3 scripts/capture_gateway_w5.py "$FOCUSED_EVIDENCE_DIR" \
  --check fixtures/gateway_w5_producer/topology.json
```
