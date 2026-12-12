# Contract 45.0.0

Contract 45.0.0 adds the W6b declarative policy document, canonical policy
digest, `PolicyDecisionPoint` response shape, and quorum-bound approval records.
It also adds the W8 audit consumer envelope, canonical chain verification,
at-least-once sink acknowledgement, and JSONL/HTTP sink contracts.
The W5 gateway allocation from Contract 44.2.0 is part of this verified
release. Python producer adoption and the cross-repository gate passed for the
exact revisions below; Rust retains its frozen 23.0.0 baseline. See [the W6b
policy contract](policy-w6b.md) and [the W8 audit protocol](audit-w8.md).

## Verification

- Contract revision: `d32c3a83bfc6dc0ce6de35bd04c8b3b501ba50b1`
- Contract artifact SHA-256: `49612793496b33c3ac1a2a79cd10cb0b241d249deef5a145da6d6583bf3ef6fd`
- Python revision: `1ddc6715f23a995e01914507aa43724b6d004470`
- Canonical plan SHA-256: `82ec8676edc8f57b42a2da5fc1e873de2173de55e6055a7183afdb10e56a7208`
- [Cross-repository conformance run](https://github.com/AndersonBY/vv-agent-contract/actions/runs/48936077390)
- [Python release run](https://github.com/AndersonBY/vv-agent/actions/runs/48941403125)

The final Colab gate covered static checks, installation matrix, serial stages,
all pytest shards, W5 checks, PostgreSQL 17 TCP, and RustFS 153/153 with
resource cleanup. The support matrix is the authority for current adoption
status.
