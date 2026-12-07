# Contract 44.1.0

The Python public API inventory adds the optional keyword-only `actor` parameter
on `RunHandle.approve`. A host supplies its authenticated user's principal
when approving an exact request under the [strict policy](content-trust.md).

The inventory also records six fields on three SDK types.

| Type | Fields |
| --- | --- |
| `RunConfig` | `strict_policy`, `strict_policy_allowed_tools`, `model_allowed_regions` |
| `ToolMetadata` | `output_source`, `output_classification` |
| `ToolExecutionResult` | `output_labels` |

The public API inventory uses its existing v15 format. S1 level 5 and App
Server v5 carry the same authorization and content bindings as in 44.0.0.

The inventory was projected from Python commit
`05e278c94ac4915cd690fb84b63f6e7d7c1cb6cc` with
`Author.public_api()` and the public API serializer. Its SHA-256 is
`34574d0597cf9ff9cef83f851384edee511241906a4bf1ef624ccfcedd1d717d`.
