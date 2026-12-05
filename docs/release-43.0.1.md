# Contract 43.0.1

Status: draft. Python adoption is pending.

This evidence-only patch corrects the synthetic W3 `exited` lookup vector to
include `directive: "continue"`, which the existing
[ToolExecutionResult v4 contract](prompt-bundles-and-tool-results.md#bounded-tool-results)
requires. The canonical validator checks the required result fields for terminal
lookup vectors. The W3 vector retains its allocation-only provenance. Runtime,
wire, ledger and store formats stay the same.

Contract 43.0.0 was verified for Python 0.41.0 at
`57bcc4561c3cab0a50e1753090afcf77f26c41c0`. See the
[recorded support matrix](https://github.com/AndersonBY/vv-agent-contract/blob/7cc12bdcbd34b24e2b35bb153aaae1c702bd17b9/support-matrix.json)
and [cross-repository run](https://github.com/AndersonBY/vv-agent-contract/actions/runs/47538728173).
Rust retains its frozen 23.0.0 / 0.21.x baseline.
