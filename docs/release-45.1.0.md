# Contract 45.1.0

Contract 45.1.0 adds the opt-in App Server reasoning Item stream. Clients
advertise `initialize.capabilities.reasoning: true`, and the host must authorize
the `item/reasoning` scope before private reasoning content is delivered.

The stream uses `item/reasoning/delta` with `itemId`, `threadId`, `turnId`,
`delta`, `cycleIndex`, `createdAt`, a per-thread delivery `sequence`, and
optional `reasoningChars`. Each cycle has `item/started` and `item/completed`
lifecycle notifications. Live delivery is volatile. Authorized reconnects use
`thread/events/list` to recover canonical `reasoning_delta` events. Persisted
RunEvent and session record formats are unchanged.

Python 1.3.0 is the required implementation release. Rust remains frozen at
Contract 23.0.0 and package series 0.21.x. Adoption status is recorded in
`support-matrix.json` after the central cross-repository conformance run.
