# Contract 43.0.2

Status: draft. Python adoption is pending. This patch adds producer evidence for
the existing W3 contracts. Runtime, wire, ledger and store formats stay the same.

The captures are byte-for-byte S1 skeleton exports from the Python recovery
test with a scripted model, synthetic publisher input and a test provider
registry. A first worker reaches one original command launch and exits before
its accepted receipt commits. A second worker records authenticated lookup and
adopts the original exit. The SQLite file and PostgreSQL 17 TCP runs each
preserve 25 records, 25 signed checkpoints and two signed inbox admissions.
[SQLite export](../fixtures/execution_worker_w3_producer/sqlite.jsonl) ·
[PostgreSQL export](../fixtures/execution_worker_w3_producer/postgres.jsonl)

The source receipt records the clean producer and input Contract revisions,
the exact SQL test node, cold ledger head, raw-byte digest and observed test
registry launch for each capture. It includes the public verification key for
the Python test-only signer. The committed exports contain S1 references and
signatures from that public synthetic fixture. [Source receipt](../fixtures/execution_worker_w3_producer/provenance.json)

Contract validation checks the storage scopes, chain, original record and inbox
identities and worker handoff. The Node verifier checks canonical export bytes,
checkpoint signatures and the original inbox admission proofs copied into the
committed records. The capture covers signed store and recovery behavior with a
test provider. Physical Host behavior and Python snapshot adoption have separate
gates. Rust remains frozen at 23.0.0 / 0.21.x.
