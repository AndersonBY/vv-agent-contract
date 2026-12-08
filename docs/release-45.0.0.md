# Contract 45.0.0 draft

Contract 45.0.0 adds the W6b declarative policy document, canonical policy
digest, `PolicyDecisionPoint` response shape, and quorum-bound approval records.
It also adds the W8 audit consumer envelope, canonical chain verification,
at-least-once sink acknowledgement, and JSONL/HTTP sink contracts.
The policy and approval allocations are contract-only fixtures until Python
producer adoption and the cross-repository gate pass. Rust retains its frozen
23.0.0 baseline. See [the W6b policy contract](policy-w6b.md) and
[the W8 audit protocol](audit-w8.md).
