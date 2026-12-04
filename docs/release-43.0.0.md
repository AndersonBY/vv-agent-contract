# Contract 43.0.0

Status: draft. Python adoption is pending.

The server accepts `approval/resolve`, `turn/action` and `turn/interrupt` from
connections authorized for the corresponding request. It acknowledges the
durable input and can recover the affected turn independently of the sender's
subscription. These requests leave subscriptions unchanged and grant no read
permission. Live lifecycle notifications go to authorized subscribers. Clients
can recover the result through authorized `thread/read` or `thread/events/list`
requests, or subscribe through an authorized `thread/resume`.

This change affects live notification recipients. App Server remains v5, with
the existing request, receipt and notification formats. The approval's retained
deadline continues to govern the accepted answer.
See [App Server submission and control](session-kernel.md#submission-and-control).

The App Server fixtures were captured by Python producer revision
`b751f754e6acafba63cfae6b788f0752ae9c3390` using the verified Contract 42
checkout `9957caad9eef6a77105519ca54906f8db3b88728`. The producer recorded the
approval acknowledgement and an empty notification queue on the unsubscribed
connection. The subscribed connection received the approval resolution and
completion of the same turn. The observable projection fixture is byte-identical
to the Contract 42 capture. The protocol fixture records the separate recipients.
