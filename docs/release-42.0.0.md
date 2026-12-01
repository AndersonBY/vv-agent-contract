# Contract 42.0.0

## Runtime tracing

Runtime spans use the verified structural S1 prefix and SQL envelope times.
Starts have empty metadata and ends expose only recorded lifecycle status.
Agent names, tool names, workflow names and final output are removed. Tool end
status now reports whether the operation completed or was abandoned. These
observable changes require a contract major. [The consumer specification](session-consumers.md)
defines the structural projection and the separate at-most-once delivery cursor.

The trace fixtures carry forward the structural tracing capture from canonical
draft `c3d54a49d82338624a9155381d6b87af245ebcd3`. Regeneration and exact producer
equality on the combined Python implementation remain required for adoption.
Product results, authorized body exports, run events and App Server keep their
existing content-access boundaries.

## Retained compaction counting evidence

S1 record feature level 4 adds one encrypted counting evidence reference to
`context_compacted`. It allows logical replay on a worker without the tokenizer
of a completed turn once the original worker has committed the exact counts
used to verify the replacement. The active turn's own tokenizer and routing
requirements remain in force. Old records replay using their original path.

The [session kernel](session-kernel.md#retained-compaction-counting-evidence)
defines the receipt, its owner, write and replay checks, and the format floor.
The storage major, database layout, inbox, App Server and event shapes retain
their existing versions. W3's feature-level-3 execution allocation is independent.
The [B5 source-authority proposal](contract-42-b5-source-authority.md) remains
deferred. Existing compaction identities and their digest preimages remain valid.

[`session_compaction_counting.json`](../fixtures/session_compaction_counting.json)
contains the 42.0.0 synthetic allocation vectors for schema, digest, turn admission
and routing. The separate [producer capture](../fixtures/session_compaction_counting_producer.json)
retains its historical `41.1.0` input version and
comes from signed SQLite file runs of the actual Python producer for summary,
emergency and micro compaction. It records the committed ledger prefix,
checkpoint and admission proof, retained `counting_evidence` owner and body,
and the measured logical count requests in order. The inputs and Ed25519 signer
are deterministic public test fixtures. Contract validation checks the level-4
producer records and measurements. The independent Node checks verify canonical
bytes, the checkpoint and admission signatures and the retained body MAC. The
capture hashes the encrypted body observed by the producer. It does not export
the ciphertext.

The capture is 893,441 bytes with SHA-256
`dac6d19c297ea9e6741160c9d9f7f236f9b67989b7a1c8f80481046f4abeb67e`.
The Python producer and generator both ran at `8a221e646a57f4a37ea92b366c19b38b8f7720f5`
(tree `757a3a82897e3c2ce5434aaa8383e60b4fe1af9e`). `provenance.contract_revision` identifies the clean
Contract input `51041e29e2317e5fdc0d2d4300d8b01ffc48429f` used for capture and
verification. The revision that contains the output is identified separately by
the containing Git commit and generated fixture manifest.

### Rebuild the producer capture

Run from the Contract checkout containing the fixture. Set `a17_python_repo` to
the absolute path of the vv-agent repository containing the generator commit.

```sh
a17_contract_repo=$PWD
a17_rebuild_dir=$(mktemp -d)
git -C "$a17_contract_repo" worktree add --detach "$a17_rebuild_dir/contract" 51041e29e2317e5fdc0d2d4300d8b01ffc48429f
git -C "$a17_python_repo" worktree add --detach "$a17_rebuild_dir/python" 8a221e646a57f4a37ea92b366c19b38b8f7720f5
cd "$a17_rebuild_dir/python"
export PYTHONPATH="$PWD:$PWD/src:$PWD/tests"
uv run --locked --python 3.12 scripts/session_compaction_counting_evidence.py \
  --contract-root "$a17_rebuild_dir/contract" \
  --source-revision 8a221e646a57f4a37ea92b366c19b38b8f7720f5 \
  --output "$a17_rebuild_dir/producer.json"
cmp "$a17_rebuild_dir/producer.json" "$a17_contract_repo/fixtures/session_compaction_counting_producer.json"
uv run --locked --python 3.12 scripts/session_compaction_counting_evidence.py \
  --contract-root "$a17_rebuild_dir/contract" --verify "$a17_rebuild_dir/producer.json"
```

The verifier exercises six deliberate mutations covering owner identity,
checkpoint signature, logical input bytes, measured count and receipt-body
substitution. The capture is SQLite evidence. Adoption is pending until the
combined Python revision pins the immutable artifact and passes the required
producer and conformance gates. Rust remains frozen at the verified contract
23.0.0 / 0.21.x baseline. Required runtime verification includes the following.

- Cold reopen and handoff on independent workers for all three compaction modes,
  at cuts after the compaction and turn commits. Verify unchanged logical
  projection, exactly one next-turn dispatch, and active tokenizer enforcement.
- Verify the exact signed record sequence, owner slot and reference. Reject
  wrong owners, unavailable or altered evidence and malformed observations.
- Exercise both explicit SQL lease acquisition and runnable worker claim. A
  level-4 worker with a matching handler and capabilities must still reject an
  authenticated W3 envelope or a legacy level-3 requirement before granting
  an epoch. A thin reader can read the compatible wire. Mixed P2/W3 execution
  remains pending a separate pre-admission declaration and acceptance.
- Prove that a selected level-2 bound cannot publish an actual level-4 turn
  under a level-4 worker and write ceiling. Check raw fold rejection and no
  invalid append or dispatch. Check bootstrap fallback and explicit input
  precedence, including a noncompacting level-4 turn followed by a level-2 input
  with the retained level-4 store admission requirement.
