# W6b declarative policy contract

Contract 45.0.0 allocates a closed, language-neutral policy document. The
policy is data and is evaluated in rule order. A missing match condition does
not constrain a rule. When no rule matches, `default` supplies the effect.
The policy digest is SHA-256 over the RFC 8785 canonical UTF-8 bytes of the
policy document with its `digest` member removed. The digest is frozen in
`turn_started` and in every `PolicyDecision`.

`PolicyDecisionPoint` is the boundary for an in-process or external decision
engine. An external response must have exactly `policy_digest`, `rule_id`, and
`effect`, and the digest must equal the admitted document. Recovery and replay
use the recorded decision and do not evaluate the document again.

A `require_approval` rule declares an approver attribute and quorum. An
approval record binds the session, turn, operation, attempt, exact request and
arguments digests, policy digest, rule ID, and expiry in its closed `scope`.
Each approver is an authenticated `Principal`. Subjects are unique, and a
rule with `distinct_from_requester` rejects self-approval. The quorum is met
only when the number of distinct approvers reaches the rule count. A changed
request, rule, policy, or expiry cannot reuse the approval.

The canonical allocation and negative-free structural vectors are in
`fixtures/policy_w6b.json`, with its closed schema in
`fixtures/policy_w6b.schema.json`. Python producer capture and adoption were
verified in the Contract 45.0.0 central gate; the fixture remains the
language-neutral source of truth for that adopted behavior.
