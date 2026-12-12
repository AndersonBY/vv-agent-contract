# W8 audit export

Contract 45.0.0 defines an independent audit consumer for the S1 session log.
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
rejected fail-closed during recovery and must be repaired or quarantined before
delivery retries from the last acknowledged cursor. The HTTP sink sends one
event per `POST` with `Content-Type: application/json` and
`Idempotency-Key: audit/{session_id}/{seq}`. Only an authenticated `2xx` response
acknowledges delivery. Timeouts, connection failures and non-2xx responses leave
the cursor unchanged and are retried with bounded backoff.

## Stable event format

Every line and HTTP body is a closed `audit.v1` object. It carries the tenant
and session identity, ordered sequence, record and chain digests, plus the
structural skeleton fields `record_kind`, `turn_id`, `operation_id`, `attempt`,
`policy` and `identity`. Host, model, user and tool bodies are omitted. The
current allocation is skeleton-only. An explicitly authorized body export needs
an additional contract allocation and must not be inferred from this event.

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
cases. The producer capture and Python adoption were verified in the Contract
45.0.0 central gate; the current status and exact revisions live in
[`support-matrix.json`](../support-matrix.json) and
[`release-45.0.0.md`](release-45.0.0.md).
