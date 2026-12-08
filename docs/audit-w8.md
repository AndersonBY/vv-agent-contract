# W8 audit export

Contract 44.3.0 defines an independent audit consumer for the S1 session log.
Audit is a durable delivery path for compliance and evidence. It is separate from
telemetry, which may acknowledge before a non-transactional processor and may
lose data after that acknowledgement.

## Audit consumer and sink

`audit` is a named consumer cursor. It reads whole committed record batches in
sequence order and does not require an execution lease. The cursor advances only
after the sink has durably accepted every event in the batch. A sink failure or
worker crash leaves the cursor unchanged, so the next delivery may repeat the
same event. Consumers deduplicate by the tuple `(session_id, seq)`. A duplicate
with the same canonical event bytes is an idempotent success. A duplicate with
different bytes, a sequence gap, or a chain mismatch is a terminal integrity
error and must not advance the cursor.

The language-neutral sink operation is `deliver(event) -> acknowledged`. A false
or exceptional result leaves the cursor at its previous value. Sinks do not join
the SQL transaction and cannot claim that an external notification is a business
commit. The producer must preserve the event until the audit cursor is acked.

The built-in JSONL sink appends one canonical JSON object and a newline, flushes
and calls `fsync` before returning `acknowledged=true`. A partial final line is
rejected during recovery and is retried from the last acknowledged cursor. The
HTTP sink sends one event per `POST` with `Content-Type: application/json` and
`Idempotency-Key: audit/{session_id}/{seq}`. Only an authenticated `2xx` response
acknowledges delivery. Timeouts, connection failures and non-2xx responses leave
the cursor unchanged and are retried with bounded backoff.

## Stable event format

Every line and HTTP body is a closed `vv-agent.audit-event.v1` object. It carries
the tenant and session identity, ordered sequence, record and chain digests,
writer epoch and committed time. `record` is the structural skeleton needed for
independent review. It includes record identity, kind, turn/operation identity,
attempt, principal and any policy decision. Host, model, user and tool bodies
are omitted by default. `content` is `null` in skeleton mode. A caller may opt in
to `content.mode = "included"`, in which case the body is carried under the
explicit opaque `body` member. Content inclusion never changes the record or
chain digest.

The event canonical bytes are RFC 8785 JSON (JCS), encoded as UTF-8 without a
trailing newline. `record_digest` is the SHA-256 of the logical S1 record's
canonical bytes. The event's `chain_digest` is the S1 storage chain value and is
verified independently with the tenant, session, sequence and record digest.
The chain is initialized with `SHA256(UTF8("vv-agent/S1") || LP(tenant_id) ||
LP(session_id))` and extended with
`SHA256(previous_chain || U64BE(seq) || HEX_DECODE(record_digest))`.

An audit receiver can therefore verify canonical bytes, event identity and the
entire chain without accessing the session database. It must not infer execution
authority, retry eligibility or successful business effects from an audit event.

See [`audit_protocol.json`](../fixtures/audit_protocol.json) and its strict
[`schema`](../fixtures/audit_protocol.schema.json) for vectors and negative
cases. Producer capture, Python adoption and cross-repository acceptance remain
pending for this allocation.
