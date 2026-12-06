# Contract 44.0.0

S1 level 5 adds the opt-in [content trust and baseline policy](content-trust.md)
contract. The kernel carries source and classification through model requests,
tool operations, child results and compaction. Strict model requests require
an authorized endpoint with sufficient clearance and an eligible region.
Tools with external effects can require approval of the exact prepared
request. The signed S1 history binds the decision and any applied approval.

The release changes model-facing rendering and governed tool behavior for
enabled sessions. It adds optional typed output declarations to `ToolMetadata`.
The S1 storage major, inbox envelope, RunEvent v6 and App Server v5 stay the
same. Existing S1 sessions remain readable without conversion. Earlier workers
cannot claim sessions with a level-5 format floor.

Ordinary compaction supports label propagation. Combining strict policy with
the distinct level-4 retained tokenizer counting profile is rejected before
admission.

The content trust fixture is a contract allocation with synthetic inputs.
Python adoption requires a pinned candidate, deterministic real-producer
captures, full implementation gates, and central verification. Rust remains
frozen at its previously verified Contract 23.0.0 / package series 0.21.x.
