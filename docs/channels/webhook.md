# Signed generic webhook routes

In **Messaging channels → Generic webhook**, create a named route with an owner-selected HTTPS callback URL. Route IDs use lowercase letters, digits, `_` or `-`; `inbound` is reserved for the legacy single-secret endpoint. Each route gets its own HMAC-SHA256 secret stored in Windows Credential Manager. The secret is shown only once. The callback URL cannot contain user information, query parameters, or a fragment, and route deletion is refused while a callback is awaiting review or delivery.

A named route accepts `POST /webhooks/routes/{route_id}`. The owner registers the route and callback before a sender can use it. The inbound body is at most 64 KiB of UTF-8 JSON with `sender_id`, optional `conversation_id`, and `text`; extra fields are rejected. Text is limited to 10,000 characters; identifiers are each limited to 256 characters. The endpoint requires these headers:

- `X-XAA-Timestamp`: Unix seconds within five minutes of the engine clock.
- `X-XAA-Event-Id`: 1–128 ASCII letters, digits, `.`, `_`, `:`, or `-`.
- `X-XAA-Signature`: lowercase `sha256=` HMAC over the exact timestamp, event ID, and body bytes.

Each signed route event starts an isolated Observe-mode run with no workspace or channel-granted tools. Event data cannot select a route, destination, model, tool, or credential. Repeated event IDs with identical content return the same run; changed content returns HTTP 409. Invalid signatures and invalid payloads return HTTP 401. Unknown route IDs return HTTP 404.

A candidate remains local until the owner accepts the run in X.A.A. Only after acceptance does X.A.A. POST a JSON object containing `event_id`, `run_id`, and the accepted `text` to the route’s saved HTTPS callback. The request is capped at 64 KiB and uses a route-scoped HMAC signature in the same headers. Redirects and ambient proxy settings are disabled; the response body is not read or retained. HTTP 2xx is recorded as sent, a definite non-2xx status as failed, and transport uncertainty as unknown. Sending is never automatically retried after an ambiguous result. A delivery interrupted in `sending` is marked unknown on database reopen. The authenticated `GET /runs/{run_id}/webhook-delivery` endpoint reports the durable delivery state without exposing the callback URL or secret.

The legacy `/webhooks/inbound` endpoint and its single shared secret remain available for existing integrations. It creates Observe-mode runs but has no configured reply destination.

Unit fixtures verify route allowlisting, distinct vault credentials, HTTPS callback validation, payload destination rejection, event idempotency, owner-review gating, signed callback output, non-replay after review, and schema migration. An additional end-to-end test sends an accepted reply over a real loopback HTTPS connection to a standard-library receiver that validates the TLS certificate, exact JSON, stable event ID, timestamp, and HMAC signature, then returns HTTP 204. This verifies the wire contract and TLS handling against a local independent receiver; it does not establish interoperability with a public or third-party deployment. The local API binds to loopback by default; remote exposure requires deliberate network configuration.
