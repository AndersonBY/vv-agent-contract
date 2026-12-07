# Contract 44.2.0 draft

The [W5 gateway](gateway-w5.md) adds WebSocket and HTTP/SSE transports for the
current App Server v5 JSON-RPC. Connections authenticate and bind a tenant and
principal. Clients reconnect using a durable event cursor. Authorized live
assistant text uses separate UTF-8 byte offsets and reconciles to the durable
result. The S1 record and inbox envelopes retain their existing feature levels.

`gateway_w5.schema.json` defines the outer frames. `gateway_w5.json` allocates
examples and producer cases. Focused Colab topology observations are recorded
for both transports. Python adoption and full cross-repository results are
pending. Rust retains its frozen 23.0.0 baseline. [W5 producer evidence](gateway-w5.md#acceptance)
