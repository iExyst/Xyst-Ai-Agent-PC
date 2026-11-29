# Agent Client Protocol integration

X.A.A. provides an ACP stdio agent through `xaa acp`. It is a client bridge to the existing authenticated X.A.A. API: prompts create normal durable runs, the coordinator retains control of model/tool execution, and ACP cancellation requests cancel the corresponding run. The bridge does not implement a second agent loop.

## Current scope

- The user explicitly chooses the LM Studio model, workspace, and `observe` or `workspace` mode when launching the server. The adapter publishes the current model and permitted execution modes both through ACP's native model/mode state and its `configOptions` selector contract for hosts that render those controls there. Selector updates use the same persisted model and grant-bounded mode setters; launch-time authority remains the upper bound.
- The ACP host must send that exact workspace as `session/new`'s `cwd`. Additional directories and host-provided MCP servers are refused.
- ACP accepts text, one inline PNG/JPEG/GIF/WebP image, one supported document resource, or one PCM WAV audio attachment per prompt. Images are canonical base64 up to 3 MiB and pass through the authenticated run API's image decoder and selected-model vision check. Documents use the existing bounded extraction path. On Windows, the initialize response advertises ACP audio and one canonical-base64 WAV up to 4 MiB is sent through the authenticated run API using Windows offline speech recognition; the installed recognizer must support the recorded language. Other operating systems do not advertise ACP audio. Only WAV is accepted for audio; other formats are rejected. Audio and image bytes are not copied into later turn context; saved turns retain an attachment reference and the user must resend the media for follow-up. No physical microphone is involved in ACP file input.
- Text plus linked-resource references or embedded text resources are bounded to 8,000 UTF-8 bytes. ACP resource links are passed into the model context as explicitly untrusted JSON references and are never fetched by the adapter. Embedded text resources are included as explicitly untrusted data; image, document and audio blobs are passed through their bounded run paths without dereferencing the supplied URI. `session/new` stores its ID and workspace/model/mode settings immediately, so empty sessions survive ACP process restarts. `session/load` replays saved text turns to the host; the pinned SDK's unstable `session/resume` extension reattaches to an existing saved session with the same workspace/model/mode checks and replays its saved transcript, but does not reconnect to an in-flight coordinator run. `session/list` finds matching saved sessions with bounded pages; and `session/delete` removes the durable session from future lists. Deletion is scoped to the session's bound model, workspace and mode, and cancels an active prompt before removing history.
- The ACP process sends its bearer token only to a numeric loopback HTTP URL. HTTPS, remote hosts, DNS names, URL credentials, query strings, and fragments are rejected.
- ACP cancellation and the pinned SDK's unstable `session/close` extension call the authenticated `/runs/{run_id}/cancel` route when a run is active. Closing releases process-local state while retaining saved text history for `session/load`. A run in `verifying` returns its candidate and states that independent review is still required; it is not saved as a completed chat turn.
- The SDK's unstable `session/fork` extension creates a durable, independent copy of a saved transcript with the same selected model, workspace and mode. The copied turns are replayed to the host, and future prompts append only to the fork.
- The pinned Python SDK does not yet provide the stable v1 `session/delete` route, so X.A.A. registers the protocol method on its SDK router and advertises `sessionCapabilities.delete` in the initialize response. The method follows the [ACP v1 session delete contract](https://agentclientprotocol.com/protocol/v1/session-delete): successful deletion and unknown IDs return an empty result.
- Public coordinator tool intents and execution outcomes are forwarded as ACP `tool_call` / `tool_call_update` notifications. Internal calls are omitted, and raw arguments and results are not forwarded. ACP and API version metadata comes from the packaged engine distribution.

## Launching from an editor

The ACP process uses `XAA_API_TOKEN` and `XAA_API_URL` when they are present. Otherwise, while the desktop engine is running, it reads the current launch token and loopback URL from temporary Windows Credential Manager entries. The engine removes those entries at normal shutdown. Credential Manager is scoped to the logged-in Windows user, so this integration assumes ACP clients run as that same user.

For a development engine started outside Tauri, keep its API token in a protected environment; do not put it in shared editor settings or a committed file:

```powershell
$env:XAA_API_TOKEN = Read-Host "X.A.A. local API token"
uv run python -m xaa.api
```

For development, register `xaa` with arguments like these in an ACP-capable editor:

```json
{
  "command": "xaa",
  "args": [
    "acp",
    "--model",
    "qwen/qwen3.5-9b",
    "--workspace",
    "C:\\Users\\you\\Projects\\demo",
    "--mode",
    "observe"
  ]
}
```

The desktop installer bundles the same ACP entry point in `xaa-engine.exe`. Point an editor at the installed executable and pass `--cli` before the ACP arguments. For example, if installed to the default per-user location:

```json
{
  "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Xyst AI Agent PC\\xaa-engine.exe",
  "args": [
    "--cli",
    "acp",
    "--model",
    "qwen/qwen3.5-9b",
    "--workspace",
    "C:\\Users\\you\\Projects\\demo",
    "--mode",
    "observe"
  ]
}
```

This packaged invocation uses the API URL and token placed in Windows Credential Manager by the running desktop engine. The editor process must run as the same Windows user.

The ACP process refuses to send the API token to nonnumeric hosts and requires a numeric loopback URL. An explicit `--api-url` argument or `XAA_API_URL` overrides the OS-vault launch URL; the selected URL must still pass this loopback check.

This remains a partial ACP implementation. It does not yet support audio formats other than PCM WAV, non-Windows audio transcription, host MCP servers, additional workspace roots, tool subprocess output streaming, or evaluation batch generation. The desktop launcher enables streamed responses by default; direct engine/API starts can opt in with `XAA_STREAM_RESPONSES=1`. ACP forwards ordered `model.delta` text as it arrives and avoids replaying that text when the final answer is saved. Live evidence with `qwen3-0.6b` is recorded in [`acp-tool-streaming-live.json`](../releases/evidence/acp-tool-streaming-live.json). When a public tool call completes, ACP receives its persisted result as bounded text content (up to 16 KB); internal calls, arguments and raw output fields are omitted. Tool status notifications follow the [Agent Client Protocol v1 tool-call lifecycle](https://agentclientprotocol.com/protocol/v1/tool-calls); the SDK's unstable `session/close` extension is enabled explicitly and may change upstream. See the [official Python SDK](https://agentclientprotocol.github.io/python-sdk/quickstart/).

When a coordinator run enters `verifying`, ACP returns its candidate text with a review notice and ends the prompt. X.A.A. does not save that candidate as a completed conversation turn; independent review remains in the desktop workflow. `scripts/acp_live_smoke.py` exercises this boundary with an already-loaded LM Studio model and a disposable workspace. Its sanitized result is recorded in [`acp-tool-lifecycle-live.json`](../releases/evidence/acp-tool-lifecycle-live.json).
