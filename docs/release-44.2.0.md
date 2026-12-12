# Contract 44.2.0 allocation (superseded)

This allocation was not published as a separate adopted release. Its W5
gateway surface was carried into the verified Contract 45.0.0 release; use
[the 45.0.0 release notes](release-45.0.0.md) and the support matrix for the
current Python adoption status.

The [W5 gateway](gateway-w5.md) adds WebSocket and HTTP/SSE transports for the
current App Server v5 JSON-RPC. Connections authenticate and bind a tenant and
principal. Clients reconnect using a durable event cursor. Authorized live
assistant text uses separate UTF-8 byte offsets and reconciles to the durable
result. The S1 record and inbox envelopes retain their existing feature levels.

`gateway_w5.schema.json` defines the outer frames. `gateway_w5.json` allocates
examples and producer cases. Focused Colab topology observations are recorded
for both transports. Rust retains its frozen 23.0.0 baseline. [W5 producer evidence](gateway-w5.md#acceptance)
