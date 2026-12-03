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

Non-streaming requests return the final persisted assistant text. With `stream: true`, the API returns OpenAI `chat.completion.chunk` SSE frames and periodic keepalives. Direct engine/API launches enable incremental provider text delivery by setting `XAA_STREAM_RESPONSES=1`; otherwise the endpoint keeps its final-candidate fallback. Streamed text is provisional until the coordinator finishes, and the API reports a stream error if those deltas do not exactly match the persisted final candidate. `X-XAA-Run-Id` identifies the durable run.

## Responses

`POST /v1/responses` accepts a text `input` string or an array of text messages with the same roles as Chat Completions. Optional `instructions`, `stream`, `max_output_tokens`, and `previous_response_id` are supported. A single new user text message is saved to the bounded local chat store and the returned opaque response ID can anchor a follow-up. The prior response must still be retained and use the same model; unsupported, expired, or out-of-scope IDs are rejected. This is local bounded continuity, not durable OpenAI background response storage. `X-Hermes-Session-Id` is not supported on this route. It returns a Responses-shaped JSON object, or Responses event names over SSE when `stream: true`; `XAA_STREAM_RESPONSES=1` enables incremental provider text deltas, with the final stream outcome checked against the persisted candidate.

`GET /v1/responses/{response_id}` retrieves the run represented by a returned Responses ID. While the coordinator is active it reports `in_progress`; after completion it returns the same text candidate and owner-review marker as the original response. Failed and cancelled runs preserve their terminal state. The route requires the same bearer token.

`DELETE /v1/responses/{response_id}` requires the same bearer token and revokes that response ID: subsequent retrieval and `previous_response_id` chaining return not found. The local coordinator run and its audit events remain in the database; deleting the API response ID does not erase run history.

When a candidate is awaiting independent owner review, the response includes `xaa.status: "verifying"` and `xaa.candidate_requires_owner_review: true`. This is not an accepted or verified result. `GET /v1/runs/{run_id}` reports the current coordinator state, and `DELETE /v1/runs/{run_id}` requests cancellation. Both routes require the same bearer token.

## Parity limits

This interface is partial Hermes `api_server` coverage. It does not implement profile-scoped credentials, background job listing, OpenAI tool calling, or multimodal inputs. Incremental provider text delivery requires the streaming coordinator setting and is not full Hermes streaming/tool-output parity. Responses chaining is limited to retained local text turns as described above. Response deletion revokes API access but retains local audit history. The authenticated X.A.A. run/session APIs remain available for the rest of the desktop workflow. See [the Hermes channel acceptance requirements](parity/channel-requirements.md#channel-specific-acceptance).
