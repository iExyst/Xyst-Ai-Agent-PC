# OpenAI-compatible local API

X.A.A. exposes a small OpenAI-compatible surface on the authenticated local FastAPI service. It is an agent interface backed by the durable run coordinator, not a direct model proxy. It uses the same bearer token, loopback listener, and trusted-origin CORS policy as the desktop API.

## Model catalog

`GET /v1/models` returns the IDs discovered from the currently configured model providers. Send the local API bearer token:

```http
Authorization: Bearer <XAA_API_TOKEN>
```

Use an ID returned by this endpoint as the request's `model` value.

## Chat completions

`POST /v1/chat/completions` accepts text messages with roles `system`, `developer`, `user`, and `assistant`. The last message must be a user message. Requests may set `stream`, `max_tokens`, or `max_completion_tokens`; the two token-limit fields cannot be combined. The streamed request body is capped at 128 KiB, each message at 32,000 characters, combined message text at 96,000 UTF-8 bytes, and the serialized coordinator objective at 9,900 characters.

Each request creates an Observe-mode coordinator run with no workspace or caller-supplied tools. System and earlier conversation messages are included as caller-provided context inside the run objective. They do not grant permissions. `X-Hermes-Session-Id` enables bounded local history (up to 12 messages and the shared chat context limit); sessions are bound to the selected model and Observe mode. Clients may send only a new user turn to continue saved history, or send their own transcript. Session identifiers are hashed before storage and echoed in the response header. Prior assistant messages remain unverified history and do not count as approval or evidence. OpenAI function tools, images, audio, files, and arbitrary model sampling options are not supported; unknown request fields are rejected instead of silently ignored. Clients can provide `Idempotency-Key`; exact retries reuse the durable run and changed payloads are rejected.

Non-streaming requests return the final persisted assistant text. With `stream: true`, the API returns OpenAI `chat.completion.chunk` SSE frames. The desktop engine launcher enables incremental forwarding with `XAA_STREAM_RESPONSES=1`; direct API launches leave it disabled by default. When enabled, persisted coordinator deltas are forwarded as they arrive, limited to the final text inference. At completion, the assembled deltas must match the final persisted assistant text or the stream fails closed. This prevents provisional tool/retry output from becoming the answer while retaining live token delivery. With incremental forwarding disabled, the route waits for coordinator completion and then emits only matching final-inference deltas. `X-XAA-Run-Id` identifies the durable run.

## Responses

`POST /v1/responses` accepts a text `input` string or an array of text messages with the same roles as Chat Completions. Optional `instructions`, `stream`, `max_output_tokens`, and `previous_response_id` are supported. A single new user text message is saved to the bounded local chat store and the returned opaque response ID can anchor a follow-up. The prior response must still be retained and use the same model; unsupported, expired, or out-of-scope IDs are rejected. This is local bounded continuity, not durable OpenAI background response storage. `X-Hermes-Session-Id` is not supported on this route. It returns a Responses-shaped JSON object, or Responses event names over SSE when `stream: true`. The desktop launcher enables incremental forwarding; direct API launches must set `XAA_STREAM_RESPONSES=1`. Streamed text is restricted to the final persisted inference and must match the completed persisted answer.

`GET /v1/responses/{response_id}` retrieves the run represented by a returned Responses ID. While the coordinator is active it reports `in_progress`; after completion it returns the same text candidate and owner-review marker as the original response. Failed and cancelled runs preserve their terminal state. The route requires the same bearer token.

`DELETE /v1/responses/{response_id}` requires the same bearer token and revokes that response ID: subsequent retrieval and `previous_response_id` chaining return not found. The local coordinator run and its audit events remain in the database; deleting the API response ID does not erase run history.

When a candidate is awaiting independent owner review, the response includes `xaa.status: "verifying"` and `xaa.candidate_requires_owner_review: true`. This is not an accepted or verified result. `GET /v1/runs/{run_id}` reports the current coordinator state, and `DELETE /v1/runs/{run_id}` requests cancellation. Both routes require the same bearer token.

## Parity limits

This interface is partial Hermes `api_server` coverage. X.A.A. has separate authenticated durable schedule routes (`/schedules`) with retrieval, soft deletion, and `POST /schedules/{id}/run` for immediate coordinator execution. Manual runs require `Idempotency-Key`, preserve a durable execution record, and obey overlap prevention. X.A.A. schedules support `frequency: "cron"` with a five-field expression or croniter `@` macro; the local `start_at` must match that expression. Cron occurrences use the saved IANA timezone and the scheduler's missed-run, overlap, and DST policies. X.A.A. now exposes authenticated `/api/jobs` list, create, get, patch, delete, pause, resume, and immediate-run routes backed by durable schedules and the coordinator. Job IDs use 12 lowercase hexadecimal characters; create accepts a cron expression, prompt, name, timezone, local delivery, an optional finite repeat limit, and `paused: true` to create the durable job disabled until resumed. Runs require `Idempotency-Key`, return a durable coordinator run ID, and do not shift the next cron occurrence. Optional finite repeat limits persist with the job, count admitted runs, disable the schedule at its limit, and cannot be exceeded by resume or another manual run. Delete disables the recurring job while retaining run/audit history. This remains partial Hermes coverage: only cron expressions and local delivery are supported; skills, channel delivery, some update fields, profile-scoped credentials, OpenAI tool calling, multimodal inputs, and equivalent tool-output events remain open. Profile-scoped credentials, OpenAI tool calling, multimodal inputs, and equivalent tool-output events are also open gaps. Incremental text streaming is implemented for the desktop launcher and opt-in for direct API launches, with persisted-answer matching as described above. Responses chaining is limited to retained local text turns as described above. Response deletion revokes API access but retains local audit history. The authenticated X.A.A. run/session APIs remain available for the rest of the desktop workflow. See [the Hermes channel acceptance requirements](parity/channel-requirements.md#channel-specific-acceptance).
