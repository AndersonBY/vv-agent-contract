# Contract 46.0.0

Python 2.0 adopts vv-llm 0.11. The standard adapter and session host require
no vocabulary, counting endpoint or model-specific token counter.

## Model requests and usage

OpenAI-compatible requests omit an unspecified output cap. Preserve explicit
caps and model-specific parameter names. Anthropic requires a positive explicit
cap or a positive configured model limit before dispatch. Unknown models must
supply one. Qwen4 keys are exact. Enable thinking by default and reject
disabled thinking with a non-none effort. Stream usage may arrive in a final
chunk without choices. Missing usage remains unavailable throughout dispatch,
recovery and budgets. Stream progress and capacity estimates never fund a budget.

## Context capacity

Use the last successful primary provider measurement for an unchanged request
prefix on the same model and turn. Include new tool results and other appended
content. Discard the measurement on replacement, model change, incomplete
usage or uncertain lineage. With no usable observation, use a deterministic
capacity estimate. Use the deterministic path for replay checks, protected
inputs and replacement decisions. Preserve tool groups, unseen inputs,
bounded prompt-too-long recovery, side-effect fences and summary receipts.

The UTF-8 policy uses the size of the compact JSON array of projected OpenAI
messages in bytes, divided by three and rounded up, with zero for an empty
array. Use compact UTF-8 JSON without ASCII escaping or optional whitespace.
Count text budgets from UTF-8 bytes with the same divisor. This is an estimate
for existing token-denominated planning thresholds only. It cannot establish
provider acceptance or billable usage.

## Storage

S1 level 4 allocates the counting method utf8_estimate for new retained
compaction. The existing tokenizer_binding field freezes implementation_id
vv-agent/utf8-estimate-v1, asset_identity none, normalization_id
openai-compact-json-v1 and the owning model identity. The capability is the
existing opaque tokenizer: prefix plus the complete binding digest. The tokens
observation is the projected planning estimate under this method. It never
stores raw byte sizes. Absent binding retains ordinary planning. Existing
tokenizer observations remain exact for their frozen binding. Authenticate and
replay completed receipts without loading assets. Drain active old bindings
on their original worker before rollout. Never substitute another policy for
a frozen binding. Keep strict and level-4 profiles separate. No SQL migration,
App Server change or Rust adoption is included.
