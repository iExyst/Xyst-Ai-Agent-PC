"""Inventory pinned platform registrations and source declarations without importing adapters."""

import argparse
import ast
import json
import subprocess
from pathlib import Path
from typing import Any, TypedDict

import yaml
from audit_execution_inventory import PIN, ROOT, check_reference, digest

OUTPUT = Path("docs/parity/channel-inventory.json")
XAA_ROOT = Path(__file__).resolve().parents[1]


class XaaChannelSlice(TypedDict):
    module: str | None
    modules: list[str]
    status: str
    scope: str


XAA_CHANNEL_SLICES: dict[str, XaaChannelSlice] = {
    "telegram": {
        "module": "engine/xaa/channels/telegram.py",
        "modules": [
            "engine/xaa/channels/telegram.py",
            "engine/xaa/api/app.py",
            "engine/xaa/storage/runs.py",
            "apps/desktop/src/ChannelsPanel.tsx",
        ],
        "status": "implemented_partial",
        "scope": "Authorized private text ingress, bounded JPEG/PNG photo ingress for vision-capable models, one validated PDF/DOCX/XLSX/UTF-8 text/Markdown/CSV document up to 4 MiB as retained untrusted source and extracted-text artifacts, and Windows-only PCM WAV, MP3 audio-file, or bounded Ogg/Opus voice-note transcription through the installed offline speech recognizer. Voice notes are capped at 4 MiB and 60 seconds and decoded locally; MP3 audio files are capped at 4 MiB and 60 seconds and decoded locally. Original audio and transcript are retained as untrusted artifacts. Private /start and /help commands reply locally without starting runs. Private pairing, durable update deduplication and reply delivery are enforced; duplicate IDs are checked before media fetch/transcription. Owner-approved groups accept text only from privately paired users, isolate sessions per group/forum topic, route replies to the original topic, and recheck sender and group authorization before send. Group access defaults off and group media is never fetched. Unsupported photos receive runless notices; invalid/unsupported documents are ignored. Live bot acceptance, other group media, interactive operations and wider topic parity remain open.",
    },
    "email": {
        "module": "engine/xaa/channels/email.py",
        "modules": ["engine/xaa/channels/email.py"],
        "status": "implemented_partial",
        "scope": "Allowlisted plain-text and bounded HTML-to-text ingress, plus one supported PDF/DOCX/XLSX/UTF-8 text/Markdown/CSV document up to 4 MiB or one validated PNG/JPEG/GIF/WebP image up to 3 MiB. Images are retained as untrusted managed artifacts and included only when the selected LM Studio model advertises vision; a valid image-bearing message is rejected before run creation if vision is unavailable. GIF/WebP are normalized to their first frame while preserving the source. A supported document takes precedence when both media kinds are present; multiple images and unsupported, invalid, or oversized attachments are ignored. HTML is never rendered. Threaded text replies and durable ambiguous-send reconciliation remain implemented. Polling uses UIDVALIDITY-scoped cursors; transient FETCH gaps stop processing before later UIDs so the failed message is retried, while oversized UIDs receive a durable rejected record before the cursor advances. Live mailbox interoperability and broader email parity remain open.",
    },
    "line": {
        "module": "LINE signature-verified private, group, and multi-person room text/location/sticker and attachment ingress",
        "modules": [
            "engine/xaa/channels/line.py",
            "engine/xaa/channels/line_delivery.py",
            "engine/xaa/api/app.py",
            "engine/xaa/api/contracts.py",
            "apps/desktop/src/ChannelsPanel.tsx",
            "apps/desktop/src/api/client.ts",
        ],
        "status": "implemented_partial",
        "scope": "The owner stores the LINE channel secret, optional channel access token, explicit user-ID allowlist, and optional group-ID and multi-person room-ID allowlists in Windows Credential Manager. The webhook verifies X-Line-Signature over the exact bounded request body, accepts at most 100 events and 5,000 characters per text/caption, and starts idempotent LM Studio-only Observe-mode runs for allowlisted private-user messages, location labels/addresses, and sticker keywords, group/room messages whose sender and conversation are both allowlisted, or allowlisted postbacks with at most 300 characters of action data and validated date-time picker or rich menu switch parameters. Location titles and addresses are bounded to 2,048 characters each; latitude and longitude are omitted. Sticker descriptions accept up to 15 keywords bounded to 256 characters each and 2,048 total; the sticker image is not fetched. With the access token and a selected vision-capable model, it fetches at most two unique LINE-hosted PNG/JPEG/GIF/WebP images per webhook, each bounded to 3 MiB and validated through the shared decoder; normalized and original bytes are retained as managed untrusted artifacts. It also accepts at most one unique PDF/DOCX/XLSX/UTF-8 text/Markdown/CSV document up to 4 MiB per webhook, checks declared and downloaded sizes, and retains the source plus locally extracted text as managed untrusted artifacts. Vision capability is checked without inference and duplicate event IDs are checked before media fetch. Replies are disabled by default. When enabled, a bounded single-use reply token is stored only in Windows Credential Manager for at most 50 seconds; after its Observe-mode run finishes, X.A.A. makes at most one text-reply request. A separate explicit opt-in enables one push fallback only for an HTTP 400 with the exact Invalid reply token response; that push uses a stable retry key. Ambiguous outcomes never trigger fallback or automatic replay and are marked unknown for owner review. Tokens and push destinations are excluded from event idempotency digests, database rows, and diagnostic exports. Documented date-time picker and rich menu switch postback params are validated and normalized; other postback parameter types and media are unsupported. A public HTTPS reverse proxy is required to reach the loopback API; no live LINE account or reverse proxy has been tested.",
    },
    "irc": {
        "module": "TLS/SASL IRC text client and durable run/reply channel",
        "modules": [
            "engine/xaa/channels/irc.py",
            "engine/xaa/storage/runs.py",
            "engine/xaa/api/app.py",
            "apps/desktop/src/ChannelsPanel.tsx",
            "apps/desktop/src/api/client.ts",
        ],
        "status": "implemented_partial",
        "scope": "Configured IRC TLS with normal certificate validation and SASL PLAIN; requires server-provided `account-tag`, `message-tags`, stable `msgid`, and an explicit allowlist of authenticated account names. Channel messages and DMs use isolated durable sessions; duplicate message IDs are ignored. Messages whose authenticated account matches the bot's SASL account are discarded as self-echoes even if the server rewrites the bot's displayed nickname. Replies are bounded and split to the IRC 512-byte wire limit; interrupted sends and process-abandoned `sending` rows become unknown and are never automatically retried. An authenticated owner can explicitly mark an unknown reply delivered or retry it after checking the destination; resolution is compare-and-set, recorded in run history, and delivery transcript rows reflect owner-confirmed sends. Inbound `msgid` deduplication survives restart. Desktop settings store bot credentials in the OS credential manager. Local TLS/SASL fixture acceptance verifies fragmented capability listing, server identity, allowlist enforcement, inbound Observe-mode runs, and channel routing. Live IRC network interoperability and other IRCv3 features remain open.",
    },
    "webhook": {
        "module": "engine/xaa/channels/webhook.py, authenticated API ingress, and desktop route/reconciliation UI",
        "modules": [
            "engine/xaa/channels/webhook.py",
            "engine/xaa/api/app.py",
            "engine/xaa/storage/runs.py",
            "apps/desktop/src/ChannelsPanel.tsx",
            "apps/desktop/src/api/client.ts",
        ],
        "status": "implemented_partial",
        "scope": "Signed bounded text ingress creates isolated Observe-mode runs with durable event deduplication. Owners configure HTTPS callback destinations and secrets; credentials stay in the OS store. A callback is sent only after the owner explicitly accepts the completed run, with a bounded signed payload sent to the configured route. Ambiguous delivery is recorded as unknown for owner reconciliation and is never automatically retried; a retry requires explicit owner action. Live provider interoperability and broader callback semantics remain open.",
    },
    "api_server": {
        "module": "Authenticated local API and coordinator-backed OpenAI Chat Completions/Responses adapters",
        "modules": [
            "engine/xaa/channels/api_server.py",
            "engine/xaa/api/app.py",
            "engine/xaa/api/contracts.py",
            "engine/xaa/storage/cli_chat.py",
            "engine/xaa/providers/lm_studio.py",
            "engine/xaa/runtime/coordinator.py",
            "engine/xaa/storage/runs.py",
            "engine/xaa/providers/router.py",
            "apps/desktop/src/ProviderSetup.tsx",
            "apps/desktop/src/api/client.ts",
        ],
        "status": "implemented_partial",
        "scope": "Authenticated local /v1/models, /v1/chat/completions, /v1/responses, /v1/audio/transcriptions and /v1/files routes feed Observe-mode runs through the shared coordinator. Chat Completions supports text, one final-user inline image, one final-user PDF inline or by local file ID, text/JSON-object/bounded JSON-Schema output, optional final measured-usage chunks for streaming, and up to 32 caller-defined function schemas with bounded locally checked JSON Schema; parallel_tool_calls=false requests one handoff and rejects multi-call proposals; actual provider/model support remains model-dependent. tool_choice supports auto, none, required and named function choices; required/named requests are rejected if the model does not hand off a caller function, named choices expose only the selected function, and streamed prose is withheld until the required handoff is known. A generated proposal is checked against the caller schema, durably recorded as api.function_call.proposed and returned as OpenAI-compatible tool_calls JSON or SSE; the run enters a distinct blocked caller-handoff state, and X.A.A. never executes that proposal. Calls and matching results submitted in a later full transcript are durably recorded as api.function_call.received and api.function_result.received with an untrusted caller transcript marker. X-Hermes-Session-Id continuity is rejected for function-tool requests so call/result history is not silently lost. Responses supports text, one final-user inline image, and one final-user PDF/DOCX/XLSX/CSV/TXT/Markdown inline or by local file ID. File IDs identify local user_data records, not provider-hosted files. Windows offline transcription accepts PCM WAV up to 10 minutes and Ogg/Opus, MP3, and FLAC up to 60 seconds under the whisper-1 compatibility name. Inputs are bounded, remote media URLs and provider file IDs are rejected, and attachment bytes are not copied into transcript text. Idempotency-Key replay/conflict checks, hashed X-Hermes-Session-Id continuity for text-only turns, chained previous_response_id function handoffs with caller function schemas re-sent on each function-result continuation and durable untrusted call/result history, response retrieval/deletion, cancellation, and verifying-candidate owner-review metadata are implemented. JSON and SSE response envelopes are available. Plain-text Chat Completions and Responses SSE forward persisted coordinator deltas while runs are active; the assembled text is checked against the final persisted candidate, and failures or mismatches terminate the stream. Structured Responses output remains buffered until validation succeeds. Schedules and /api/jobs provide durable recurrence, saved-skill routing, configured local/Telegram/ntfy delivery, pause/resume, repeat limits and idempotent manual runs with HTTP 200 responses. API job creation returns HTTP 200, malformed job IDs return HTTP 400, and only include_disabled=true or 1 enables disabled jobs, and PATCH ignores unknown fields but returns 400 when none are recognized, matching the pinned gateway. Named OpenAI-compatible profiles can be created with independent endpoints and OS-vault credential references; routing, model IDs, exclusive model selection, status, and trajectory-export redaction remain profile-scoped, while the original default profile preserves its legacy vault key. Deterministic API/router and desktop acceptance covers isolated credentials, profile-scoped diagnostics, guarded profile deletion, and model routing. Open: provider-hosted file lifecycle, audio formats beyond WAV/Ogg/Opus/MP3/FLAC, broader gateway job behavior beyond malformed-ID status parity, and live provider interoperability.",
    },
    "ntfy": {
        "module": "engine/xaa/channels/ntfy.py plus authenticated API and desktop settings",
        "modules": [
            "engine/xaa/channels/ntfy.py",
            "engine/xaa/api/app.py",
            "engine/xaa/storage/runs.py",
            "engine/xaa/credentials.py",
            "apps/desktop/src/ChannelsPanel.tsx",
        ],
        "status": "implemented_partial",
        "scope": "HTTPS protected-topic streaming ingress and reply publishing with separate OS-vault read/publish tokens, durable message deduplication into isolated Observe-mode runs, own-echo filtering, bounded text, and manual reconciliation for ambiguous replies. Local and hosted Windows/WSL acceptance against pinned loopback self-hosted ntfy v2.38.3 verifies deny-by-default server ACLs, authenticated read-only/write-only roles, own-echo suppression, Observe-mode inbound queueing, and one tagged synthetic reply without model inference. Public hosted ntfy service interoperability, deployment-specific ACLs, model-mediated completion, and broader channel parity remain unverified.",
    },
    "a2a": {
        "module": "A2A inbound listener and owner-authorized outbound client",
        "modules": [
            "engine/xaa/channels/a2a.py",
            "engine/xaa/channels/a2a_listener.py",
            "engine/xaa/channels/a2a_outbound.py",
            "engine/xaa/channels/a2a_push.py",
            "engine/xaa/api/app.py",
            "engine/xaa/api/contracts.py",
            "engine/xaa/storage/runs.py",
            "apps/desktop/src/ChannelsPanel.tsx",
        ],
        "status": "implemented_partial",
        "scope": "Authenticated bounded text JSON-RPC ingress on Observe-mode runs with one optional inline A2A v1 raw image (PNG/JPEG/GIF/WebP, when the selected model advertises vision), supported text document (PDF/DOCX/XLSX/CSV/Markdown/UTF-8 text), or Windows PCM WAV (offline System.Speech transcription). Attachments are size-limited, content is passed as untrusted reference material, originals and extracted/recognized text are stored as managed artifacts, and event history stores metadata instead of attachment bytes. Scanned PDFs use bounded page rendering and OCR only with a compatible vision path. Message IDs are deduplicated before OCR or transcription. Remote file URLs are rejected and never fetched. Ingress supports canonical v1 methods, durable task history/artifacts, owner-review state, lookup, bounded A2A-only task listing with filters and pagination, cancel, SSE streaming of durable model deltas, and active-task stream resubscription through `SubscribeToTask` with saved updates; optional TLS listener exposes only the Agent Card and task endpoint. Authenticated peers can configure at most ten per-task push callbacks using HTTPS public destinations only; callback secrets are held in the OS credential store, destinations are re-resolved and public-IP pinned for each send, redirects and environment proxies are disabled, and durable status/artifact notifications retry at most five times. The owner can configure HTTPS A2A 1.0 JSON-RPC peers with credentials in Windows Credential Manager and manually send bounded text or one inline image, supported document, or PCM WAV when the peer advertises its media type, poll, and request remote cancellation. Explicit sends bind attachment bytes, type, and filename into idempotency and never automatically replay ambiguous outcomes; peer-returned attachment bytes and URLs are redacted before persistence. The client verifies TLS, sends the A2A 1.0 version header, disables redirects and ambient proxies, restricts Agent Card endpoints to the configured origin, and caps time/response size. Local official-SDK acceptances cover inbound image/document/WAV interoperability, task-history reconstruction and event redaction, OCR/transcription orchestration and retry deduplication, per-task push configuration CRUD, outbound image/document/WAV transfer, terminal artifact streaming, polling/artifact/cancel, and refusal before submission to peers without the required media mode. Automatic replies, broader protocol/media support, live external service exchange, and full-parity claim remain open.",
    },
    "discord": {
        "module": None,
        "modules": [],
        "status": "excluded_by_product_scope",
        "scope": "Explicitly excluded from X.A.A. product scope; retained in this upstream inventory for audit completeness.",
    },
}
XAA_CHANNEL_SLICES["api_server"]["scope"] = XAA_CHANNEL_SLICES["api_server"]["scope"].replace(
    "broader gateway job behavior beyond malformed-ID status parity",
    "other gateway job behavior beyond the implemented status, query, PATCH, and prompt parity",
)
XAA_CHANNEL_SLICES["api_server"]["scope"] += (
    " The /api/jobs create, PATCH prompt, and manual run routes apply the same bounded injection screening; manual context is appended to the durable run objective without changing the saved job and idempotency replay is bound to its prompt hash."
    " It returns a retryable HTTP 503 with Retry-After while the local engine is shutting down, before creating another scheduled execution."
    " Deleting an /api/jobs entry retires its compatibility ID and disables future runs while preserving the native schedule record and execution history; subsequent Hermes job lookup returns 404."
    " Job creation ignores unrecognized JSON fields like the pinned gateway, while explicit X.A.A. model and timezone fields remain supported."
    " Authenticated /api/sessions routes support local list, detail, create, delete, title edit, paginated text history, and transcript fork. Fork copies saved text and immutable runtime settings into an independent child, stores `parent_session_id`, marks the source `end_reason=branched`, and rejects forks or new turns from active/ended sources; transcript ancestry beyond this local CLI subset remains limited. Owned local sessions support synchronous chat, durable async submission, and SSE chat streaming through the coordinator; streamed output is checked against the persisted candidate before completion. Model locking for an available provider/model pair is implemented for owned local sessions and rejects unavailable or mismatched choices, ended sessions, and active runs; profile/channel chat identity and richer Hermes reasoning/service-tier routing remain unsupported. Tool-call details are exposed only as a local subset when `include_protocol=true`: assistant rows add a direct `tool_calls` field and preserve ordered `protocol_messages`, but X.A.A. still stores one logical assistant turn rather than Hermes’ native separate message-row sequence. Text import preserves system and developer rows for transcript review and export while excluding them from subsequent model context. Full native role ordering, profile/channel transcript ownership, and compacted transcript archives remain unsupported."
)
HOMEASSISTANT_SOURCE_AUDIT = {
    "repository": "NousResearch/hermes-official-plugins",
    "reference_commit": "4d492b1dc5326af3e38bb2cf3e4b9ad6d65f0072",
    "paths": [
        "homeassistant/__init__.py",
        "homeassistant/adapter.py",
        "homeassistant/tools.py",
        "homeassistant/README.md",
    ],
    "evidence_level": "pinned source reviewed; external plugin tests and live Home Assistant runtime not independently verified",
}
EXTERNAL_CHANNEL_SOURCE_AUDITS = {
    "agentchat": (
        "AgentChat peer-to-peer WebSocket messaging; inbound events wake the agent and outbound sends are explicit tool calls.",
        ["plugin.yaml", "agentchatme_hermes/__init__.py"],
    ),
    "aichipmunk": (
        "Hermes Desktop pairing connector for the AI Chipmunk mobile app; reviewed plugin manifest and pairing implementation.",
        ["plugin.yaml", "pairing.py"],
    ),
    "ando-platform": (
        "Persistent gateway adapter receiving Ando messages and replying through the invited agent connection.",
        ["plugin/plugin.yaml", "plugin/adapter.py"],
    ),
    "artil": (
        "Email, phone, and workspace account connector; catalog source describes direct customer/team messaging.",
        ["plugin.yaml", "README.md"],
    ),
    "bridge-adapter": (
        "Generic filesystem bridge: polls inbox JSON and writes outbound JSON through registered bridge wrappers.",
        ["plugin.yaml", "adapter.py"],
    ),
    "bunny_space-platform": (
        "Bunny Space gateway adapter joining private rooms, receiving messages, and replying over outbound pull transport.",
        ["plugin.yaml", "adapter.py"],
    ),
    "call-me": (
        "Phone messaging gateway with verified-device allowlisting, inbound texts/voice answers, and agent replies/calls.",
        ["plugin.yaml", "adapter.py"],
    ),
    "carbonvoice-platform": (
        "Carbon Voice gateway adapter using Socket.IO with REST polling fallback and outbound replies.",
        ["plugin.yaml", "adapter.py"],
    ),
    "chatto-platform": (
        "Chatto gateway adapter with realtime WebSocket inbound events and ConnectRPC outbound messages.",
        ["plugin.yaml", "adapter.py"],
    ),
    "fluxer-platform": (
        "Fluxer gateway adapter using REST outbound and Gateway WebSocket inbound events.",
        ["plugin.yaml", "adapter.py"],
    ),
    "fmsg-platform": (
        "fmsg platform adapter with realtime WebSocket inbound delivery and REST outbound routes.",
        ["plugin.yaml", "plugin/adapter.py"],
    ),
    "gadget": (
        "Hermes Gadget device platform with WebSocket connections, device messaging, voice, and device-action tools.",
        ["plugin.yaml", "adapter.py"],
    ),
    "hermes-github-mentions": (
        "Receive-only GitHub mention gateway adapter that routes trusted mention requests into Hermes.",
        ["plugin.yaml", "hermes_github_mentions/adapter.py"],
    ),
    "hermes-jetstream": (
        "Jetstream platform adapter; reviewed pinned adapter and manifest for its event transport declaration.",
        ["plugin.yaml", "adapter.py"],
    ),
    "hermes-mobile": (
        "Hermes Mobile adapter; reviewed pinned adapter and manifest for mobile client messaging transport.",
        ["plugin.yaml", "adapter.py"],
    ),
    "hermes-rustpush-imessage": (
        "Local iMessage adapter communicating with a same-user RustPush sidecar over a Unix-domain socket, with optional sender allowlisting.",
        ["plugin.yaml", "adapter.py"],
    ),
    "inkbox": (
        "Multi-modal communications adapter routing email, SMS/MMS, iMessage, voice, and A2A into contact-keyed sessions.",
        ["plugin.yaml", "adapter.py"],
    ),
    "inline-platform": (
        "Inline platform adapter with a supervised Node realtime-SDK sidecar for inbound updates and outbound messaging.",
        ["plugin.yaml", "adapter.py"],
    ),
    "iris-chat-channel": (
        "Iris Chat platform adapter for encrypted Iris messaging.",
        ["plugin.yaml", "adapter.py"],
    ),
    "jp-chatwork": (
        "Chatwork platform adapter polling the API, routing room mentions/replies, and preventing duplicate replies across restarts.",
        ["plugin.yaml", "adapter.py"],
    ),
    "max-platform": (
        "MAX messenger gateway adapter supporting long-polling and webhook transports.",
        ["plugin.yaml", "adapter.py"],
    ),
    "minecraft-platform": (
        "Minecraft gateway adapter joining a server and relaying player chat to/from Hermes.",
        ["plugin.yaml", "adapter.py"],
    ),
    "mqtt": (
        "MQTT platform adapter subscribing to configured topics and routing messages by per-topic policy; supports TCP/TLS transport.",
        ["plugin.yaml", "adapter.py"],
    ),
    "nextcloud-talk-platform": (
        "Nextcloud Talk platform repository declaring webhook-bot and real-user polling modes.",
        ["plugin.yaml", "bot/adapter.py", "user/adapter.py"],
    ),
    "nextcloud-talk": (
        "Nextcloud Talk signed text webhook bot platform adapter.",
        ["plugin.yaml", "adapter.py"],
    ),
    "onebot-platform": (
        "QQ OneBot platform adapter supporting reverse-WebSocket server or forward client modes for direct and group messages.",
        ["plugin.yaml", "adapter.py"],
    ),
    "openmail": (
        "OpenMail email platform with websocket inbound wakeups, in-thread replies, and account tools.",
        ["plugin.yaml", "adapter.py"],
    ),
    "pidgeon": (
        "Pidgeon email platform routing messages by email thread and enforcing declared sender/address filters.",
        ["plugin.yaml", "adapter.py"],
    ),
    "pushover-hermes-plugin": (
        "Outbound-only Pushover notification platform; it declares no inbound message handling.",
        ["plugin.yaml", "pushover_hermes_plugin/adapter.py"],
    ),
    "radio-dm-gateway": (
        "Meshtastic radio direct-message platform with encrypted-DM and sender allowlist requirements; channel packets are not answered.",
        ["plugin.yaml", "adapter.py"],
    ),
    "rocketchat-platform": (
        "Rocket.Chat gateway using REST outbound operations and Realtime DDP WebSocket inbound messages.",
        ["plugin.yaml", "adapter.py"],
    ),
    "rply-platform": (
        "rply inbox gateway with inbound/outbound messages, acknowledgements, cron delivery, and interactive approvals.",
        ["plugin.yaml", "adapter.py"],
    ),
    "salesforce-chatter": (
        "Salesforce Chatter gateway adapter for mentions and replies.",
        ["plugin.yaml", "adapter.py"],
    ),
    "vector-platform": (
        "Vector gateway adapter relaying direct messages over HTTP/SSE through a local Rust sidecar.",
        ["plugin.yaml", "adapter.py"],
    ),
    "vk-platform": (
        "VK Messenger gateway adapter using community messages and Group Long Poll.",
        ["plugin.yaml", "adapter.py"],
    ),
    "watchline": (
        "Watchline delivery adapter polling a pull channel and forwarding matched events into the Hermes gateway.",
        ["plugin.yaml", "watchline_hermes_plugin/adapter.py"],
    ),
    "whatsapp-agent-platform": (
        "WhatsApp Agent Platform adapter using its long-poll API to route chats between WhatsApp agents and Hermes.",
        ["plugin.yaml", "adapter.py"],
    ),
    "xchat": (
        "X Chat platform adapter for encrypted direct messages, using polling for inbound events and signed/encrypted outbound replies.",
        ["plugin.yaml", "adapter.py"],
    ),
    "zalo-platform": (
        "Zalo Bot Platform adapter supporting long-polling and webhook transports.",
        ["plugin.yaml", "zalo/adapter.py"],
    ),
}
EXTERNAL_NON_CHANNEL_SOURCE_AUDITS = {
    "deepinfra-sandbox": (
        "Billable remote terminal sandbox backend, not a messaging adapter; its provider and execution lifecycle are separately reviewed in the external execution audit.",
        [
            "README.md",
            "plugin.yaml",
            "deepinfra_hermes_sandbox/__init__.py",
            "deepinfra_hermes_sandbox/environment.py",
        ],
    ),
    "discord-tps": (
        "post_api_request metrics hook plus a Discord presence handler on the gateway's existing bot connection; publishes the latest model name and token rate, but does not receive or send messages.",
        [
            "discord-tps/README.md",
            "discord-tps/plugin.yaml",
            "discord-tps/__init__.py",
            "tests/test_discord_tps.py",
        ],
    ),
    "hermes-fleet-connector": (
        "Standalone phone and fleet reporting service; its pinned manifest declares kind=standalone and no tools/hooks/middleware, not a gateway platform adapter.",
        ["plugin.yaml", "README.md"],
    ),
    "hermes-telegram-business": (
        "Telegram Business observe-with-approval workflow plugin that drafts replies for owner approval; it consumes a connected account workflow and does not declare a platform adapter manifest/transport.",
        ["plugin.yaml", "__init__.py", "manager.py"],
    ),
    "mermail": (
        "Multi-agent skill bundle and marketplace plugin; its pinned source does not declare a Hermes gateway platform adapter.",
        ["plugin.json", "README.md", "skills"],
    ),
    "render-platform": (
        "Hosted Render Streamable HTTP MCP connection plus a hash-checked bundle of Render skills; no native gateway adapter, tools, hooks, or middleware are declared. Account-backed remote operations and bundled shell guidance still require trust and approval controls.",
        [
            "README.md",
            "plugin.json",
            "mcp.json",
            "upstream.json",
            "scripts/verify_package.py",
            "skills/render-mcp/SKILL.md",
            "skills/render-deploy/SKILL.md",
        ],
    ),
    "microsoft365": (
        "Standalone Microsoft 365 Graph tools plugin; its pinned manifest declares kind=standalone rather than a messaging platform adapter.",
        ["plugin.yaml"],
    ),
    "sendblue": (
        "Sendblue messaging dispatch tools and hook; its pinned plugin declares tools/hooks but no gateway platform adapter.",
        ["plugin.yaml", "README.md"],
    ),
    "session-mirror": (
        "Conversation mirroring hook that posts session turns to Discord; it is an observer plugin, not an inbound/outbound gateway adapter.",
        ["plugin.yaml", "__init__.py"],
    ),
}
# Transport observations and channel-specific acceptance, not runtime verification.
REQUIREMENTS = {
    "a2a": (
        "HTTP JSON-RPC and SSE; stdlib server",
        "Agent Card discovery, authenticated task submission, streamed result/cancel and restart deduplication; outbound peers need separate authorization and owner-confirmed cancellation.",
    ),
    "bluebubbles": (
        "macOS BlueBubbles REST and inbound webhook",
        "Authorize the server/callback, retain iMessage chat identity and attachment boundaries, and prove exactly one reply after callback replay.",
    ),
    "buzz": (
        "Nostr relay WebSocket with CLI polling/send path",
        "Authenticate the relay identity, preserve channel/thread routing, bound and supervise CLI calls, and deduplicate WebSocket/poll overlap.",
    ),
    "dingtalk": (
        "DingTalk Stream SDK; session webhook/AI-card replies",
        "Validate application identity, session reply lifetime and reconnect behavior; retain group/user scope and reject forged callbacks.",
    ),
    "discord": (
        "discord.py gateway; guild/DM/thread routing",
        "Verify bot permissions, allowed users/roles, guild/DM/thread separation and reconnect deduplication; voice/media need separate evidence.",
    ),
    "email": (
        "Polled IMAP receive and SMTP send; durable scheduled result/failure outbox",
        "Verify TLS/authentication, mailbox UID/message-ID deduplication, sender authorization, thread headers and automated-mail loop prevention. Scheduled delivery must require an authorized sender binding, respect quiet hours, expose ambiguous sends for owner reconciliation and never auto-retry after an unknown SMTP outcome.",
    ),
    "feishu": (
        "Feishu/Lark WebSocket or HTTP webhook",
        "Test each configured transport, authenticated callbacks, DM/group mention gates, user allowlists, media and thread/session isolation.",
    ),
    "google_chat": (
        "Authenticated HTTP callbacks or Pub/Sub pull; Chat REST outbound",
        "Verify audience/account authentication, space/thread identity, Pub/Sub acknowledgement/replay and one authorized reply.",
    ),
    "irc": (
        "asyncio IRC connection, configurable TLS",
        "Verify server/TLS identity, user authorization beyond spoofable display text, channel/DM scope, line splitting, reconnect and loop suppression.",
    ),
    "line": (
        "Signed LINE webhook; reply token or push send",
        "Reject invalid signatures and duplicate event IDs; handle single-use/expired reply tokens without duplicate or unauthorized billable push.",
    ),
    "matrix": (
        "mautrix homeserver adapter; optional encryption",
        "Verify account/room/device scope, event replay and thread routing; encrypted-room claims require real E2EE key/device tests.",
    ),
    "mattermost": (
        "REST v4 plus WebSocket via aiohttp",
        "Verify server/account/team/channel/thread identities, token scope, replay after reconnect and bounded media delivery.",
    ),
    "ntfy": (
        "HTTP streaming topic subscription and POST publish",
        "Treat the protected topic as the trust boundary: publisher-controlled title is not authenticated identity. Test read-token protection and topic isolation.",
    ),
    "photon": (
        "Supervised Node Spectrum sidecar; NDJSON and gRPC SDK stream",
        "Validate sidecar protocol, startup/crash/cancellation, chat identity and attachment scope; no sidecar command may gain coordinator permissions.",
    ),
    "qqbot": (
        "Official QQ Bot v2 WebSocket receive and REST send",
        "Verify application credentials, channel/group/DM identity, token refresh, event replay, send sequence and media upload authorization.",
    ),
    "raft": (
        "Local wake endpoint plus raft agent bridge process",
        "Authenticate wake hints, fetch actual bounded messages through the bridge, isolate session identity and stop/join the owned bridge on disconnect.",
    ),
    "signal": (
        "signal-cli HTTP daemon SSE receive and JSON-RPC send",
        "Verify configured account and daemon boundary, source/group identity, SSE reconnect, attachment scoping and no duplicate reply.",
    ),
    "simplex": (
        "Persistent WebSocket to simplex-chat daemon",
        "Verify daemon ownership, contact/group identifiers, reconnect event replay, command/result correlation and scoped media transfer.",
    ),
    "slack": (
        "slack-bolt Socket Mode; messages/slash commands/threads",
        "Verify bot/app-token scopes, workspace/channel/thread/user isolation, event retries and slash acknowledgements; no cross-workspace memory leak.",
    ),
    "sms": (
        "Twilio REST send and inbound HTTP webhook",
        "Verify webhook signature and configured number/account, E.164 sender policy, duplicate message SID handling and authorized SMS spending.",
    ),
    "teams": (
        "Teams SDK auth/activity processing and HTTP webhook",
        "Verify tenant/application/activity identity, conversation references, replay and proactive-send authorization; never route across tenants by display name.",
    ),
    "telegram": (
        "python-telegram-bot inbound updates and outbound replies",
        "Verify bot identity, sender allowlist, DM/group/topic separation, update replay after restart and one authorized text reply; test media independently.",
    ),
    "wecom": (
        "Smart Robot WebSocket with streaming/media mixins",
        "Verify robot credentials, user/group authorization, reconnect deduplication and scoped native streaming/send behavior.",
    ),
    "wecom_callback": (
        "Encrypted HTTP/XML callback; proactive message/send replies",
        "Verify callback crypto and receiver identity, reject malformed XML, isolate corp_id:user_id, acknowledge promptly and deliver one authorized reply.",
    ),
    "weixin": (
        "Tencent iLink getupdates long poll; encrypted CDN media",
        "Verify account/peer identity and latest peer context_token routing, restart cursor handling and media encryption/size boundaries.",
    ),
    "whatsapp": (
        "Owned Baileys Node bridge with local HTTP polling/send",
        "Verify linked account, bridge ownership, normalized user/group identifiers, replay/loop suppression and process-tree shutdown.",
    ),
    "whatsapp_cloud": (
        "Meta Graph API plus webhook",
        "Verify challenge/signature/account identifiers, duplicate delivery IDs, token scope, approved recipient and outbound policy.",
    ),
    "yuanbao": (
        "WebSocket AUTH_BIND/heartbeat and text/media sender",
        "Verify application/bot identity, authenticated reconnect, inbound/outbound sequence mapping, replay and chat/user isolation.",
    ),
    "api_server": (
        "aiohttp OpenAI-compatible API and session/job routes",
        "Verify bearer authentication, allowed origins, profile/session isolation, streamed runs, response retrieval and cancellation across every claimed compatibility route; named compatible-provider profiles require credential isolation, per-profile diagnostics, guarded deletion, and adapter-routing verification.",
    ),
    "webhook": (
        "HMAC-authenticated generic/provider HTTP ingress with signed owner-approved callback delivery",
        "Verify signatures/timestamps, body limits, route allowlists, duplicate IDs and explicit delivery targets; deliver only after owner approval, reconcile ambiguous outcomes without automatic replay, and ensure payload text cannot grant tool permissions.",
    ),
    "msgraph_webhook": (
        "Microsoft Graph change-notification HTTP ingress",
        "Verify subscription validation, client_state, tenant/resource identity, notification replay and authorization before fetching protected content.",
    ),
}
METHODS = {
    "connect",
    "disconnect",
    "send",
    "send_image",
    "send_document",
    "send_voice",
    "send_video",
    "send_draft",
    "edit_message",
}


def tracked(prefix: str) -> list[Path]:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "-z", "HEAD", "--", prefix],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return sorted(ROOT / path for path in result.stdout.split("\0") if path)


def classes(path: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.ClassDef) or not any(
            "Adapter" in ast.unparse(base) for base in node.bases
        ):
            continue
        result.append(
            {
                "name": node.name,
                "line": node.lineno,
                "bases": [ast.unparse(base) for base in node.bases],
                "declared_direct_methods": [
                    {"name": method.name, "line": method.lineno}
                    for method in node.body
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and method.name in METHODS
                ],
            }
        )
    return result


def literal_or_expression(node: ast.expr) -> dict[str, Any]:
    try:
        return {"literal": ast.literal_eval(node)}
    except (ValueError, TypeError):
        return {"expression": ast.unparse(node)}


def inventory() -> dict[str, Any]:
    check_reference()
    files = tracked("plugins/platforms")
    manifests = [path for path in files if path.name == "plugin.yaml"]
    baseline = json.loads(Path("docs/parity/pinned-inventory.json").read_text(encoding="utf-8"))
    if baseline["reference_commit"] != PIN or {
        row["manifest"] for row in baseline["platform_manifests"]
    } != {path.relative_to(ROOT).as_posix() for path in manifests}:
        raise ValueError(
            "The earlier manifest inventory needs reconciliation with the pinned source."
        )
    registrations: list[dict[str, Any]] = []
    sources: dict[str, Any] = {}
    for path in files:
        if path.suffix != ".py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "register_platform"
        ]
        if not calls:
            continue
        relative = path.relative_to(ROOT).as_posix()
        sources[relative] = {"sha256": digest(path), "registrations": len(calls)}
        for call in calls:
            keywords = {
                keyword.arg: keyword.value for keyword in call.keywords if keyword.arg is not None
            }
            if "name" not in keywords or not isinstance(keywords["name"], ast.Constant):
                raise ValueError(
                    f"Dynamic platform registration needs review: {relative}:{call.lineno}"
                )
            name = ast.literal_eval(keywords["name"])
            if name not in REQUIREMENTS:
                raise ValueError(f"Unreviewed channel: {name}")
            registrations.append(
                {
                    "name": name,
                    "manifest": path.parent.relative_to(ROOT).as_posix() + "/plugin.yaml",
                    "source": relative,
                    "line": call.lineno,
                    "factory_expression": ast.unparse(keywords["adapter_factory"]),
                    "declared_registration_settings": {
                        key: literal_or_expression(value)
                        for key, value in keywords.items()
                        if key
                        in {
                            "required_env",
                            "max_message_length",
                            "allowed_users_env",
                            "allow_all_env",
                            "display_overrides",
                            "env_enable_credentials",
                        }
                    },
                }
            )
    names = {row["name"] for row in registrations}
    if len(names) != len(registrations) or names != set(REQUIREMENTS) - {
        "api_server",
        "webhook",
        "msgraph_webhook",
    }:
        raise ValueError("Platform registrations differ from the reviewed channel set.")
    manifest_rows: list[dict[str, Any]] = []
    for path in manifests:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        relative = path.relative_to(ROOT).as_posix()
        adapter_sources = [
            source
            for source in files
            if source.parent == path.parent and source.suffix == ".py" and classes(source)
        ]
        manifest_rows.append(
            {
                "manifest": relative,
                "sha256": digest(path),
                "name": data["name"],
                "label": data.get("label"),
                "version": str(data["version"]),
                "declared_required_environment": [
                    {"name": item["name"], "secret": bool(item.get("password"))}
                    for item in data.get("requires_env", [])
                ],
                "declared_optional_environment": [
                    {"name": item["name"], "secret": bool(item.get("password"))}
                    for item in data.get("optional_env", [])
                ],
                "registered_names": [
                    row["name"] for row in registrations if row["manifest"] == relative
                ],
                "adapter_declarations": [
                    {
                        "source": source.relative_to(ROOT).as_posix(),
                        "sha256": digest(source),
                        "classes": classes(source),
                    }
                    for source in adapter_sources
                ],
            }
        )
    channels: list[dict[str, Any]] = []
    for name, (transport, acceptance) in REQUIREMENTS.items():
        core = name in {"api_server", "webhook", "msgraph_webhook"}
        source = ROOT / "gateway/platforms" / f"{name}.py" if core else None
        xaa_slice = XAA_CHANNEL_SLICES.get(name)
        xaa_modules: list[str] = xaa_slice["modules"] if xaa_slice is not None else []
        missing_xaa_modules = [
            module for module in xaa_modules if not (XAA_ROOT / module).is_file()
        ]
        if missing_xaa_modules:
            raise ValueError(
                f"X.A.A. channel mapping for {name} references missing modules: "
                + ", ".join(missing_xaa_modules)
            )
        channels.append(
            {
                "id": name,
                "kind": "core_transport" if core else "registered_platform",
                "phase": 8 if name in {"telegram", "webhook"} else 9,
                "status": "planned",
                "full_parity_phase": 9,
                "phase_scope": "initial authenticated text path"
                if name in {"telegram", "webhook"}
                else "parity expansion",
                "xaa_module": (
                    xaa_slice["module"]
                    if xaa_slice is not None
                    else f"engine/xaa/channels/{name} (not implemented)"
                ),
                "xaa_modules": xaa_modules,
                "xaa_implementation_status": (
                    xaa_slice["status"] if xaa_slice is not None else "not_implemented"
                ),
                "xaa_implemented_scope": xaa_slice["scope"] if xaa_slice is not None else None,
                "transport_observation": transport,
                "acceptance_id": f"CHANNEL-{name.upper()}",
                "acceptance": acceptance,
                "common_requirements": "CHANNEL-COMMON-1 through CHANNEL-COMMON-8",
                **(
                    {
                        "source": source.relative_to(ROOT).as_posix(),
                        "sha256": digest(source),
                        "adapter_declarations": classes(source),
                    }
                    if source is not None
                    else {}
                ),
            }
        )
    supporting = [
        "gateway/config.py",
        "gateway/platforms/base.py",
        "gateway/platforms/event.py",
        "gateway/session.py",
        "gateway/platform_registry.py",
    ]
    external: list[dict[str, Any]] = []
    for path in tracked("plugin-catalog"):
        if path.suffix != ".yaml":
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data.get("category") != "platform":
            continue
        external.append(
            {
                "id": path.stem,
                "manifest": path.relative_to(ROOT).as_posix(),
                "sha256": digest(path),
                "repository": data.get("repo"),
                "reference_commit": data.get("sha"),
                "subdirectory": data.get("subdir") or "",
                "version": str(data.get("version", "")),
                "required_environment_names": data.get("capabilities", {}).get("requires_env", []),
                "classification": "catalog-declared gateway and toolset"
                if path.stem == "homeassistant"
                else "not a messaging adapter (terminal backend)"
                if path.stem == "deepinfra-sandbox"
                else "not a messaging adapter (presence hook)"
                if path.stem == "discord-tps"
                else "not a messaging adapter (deployment MCP/skills)"
                if path.stem == "render-platform"
                else "source-reviewed messaging or gateway adapter"
                if path.stem in EXTERNAL_CHANNEL_SOURCE_AUDITS
                else "source-reviewed non-channel plugin candidate"
                if path.stem in EXTERNAL_NON_CHANNEL_SOURCE_AUDITS
                else "unclassified platform-category discovery candidate",
                "external_source_inspected": path.stem == "homeassistant"
                or path.stem in EXTERNAL_CHANNEL_SOURCE_AUDITS
                or path.stem in EXTERNAL_NON_CHANNEL_SOURCE_AUDITS,
                "external_source_evidence": (
                    HOMEASSISTANT_SOURCE_AUDIT
                    if path.stem == "homeassistant"
                    else {
                        "repository": data.get("repo"),
                        "reference_commit": data.get("sha"),
                        "subdirectory": data.get("subdir") or "",
                        "paths": EXTERNAL_CHANNEL_SOURCE_AUDITS[path.stem][1],
                        "finding": EXTERNAL_CHANNEL_SOURCE_AUDITS[path.stem][0],
                        "evidence_level": "pinned source reviewed statically; plugin/runtime behavior not independently verified",
                    }
                    if path.stem in EXTERNAL_CHANNEL_SOURCE_AUDITS
                    else {
                        "repository": data.get("repo"),
                        "reference_commit": data.get("sha"),
                        "subdirectory": data.get("subdir") or "",
                        "paths": EXTERNAL_NON_CHANNEL_SOURCE_AUDITS[path.stem][1],
                        "finding": EXTERNAL_NON_CHANNEL_SOURCE_AUDITS[path.stem][0],
                        "evidence_level": "pinned source reviewed statically; plugin/runtime behavior not independently verified",
                    }
                    if path.stem in EXTERNAL_NON_CHANNEL_SOURCE_AUDITS
                    else None
                ),
                "status": "planned",
                "phase": 9,
            }
        )
    homeassistant = next(row for row in external if row["id"] == "homeassistant")
    homeassistant["acceptance"] = (
        "Source review complete. Verify configured service identity, authorized entity/state-change ingress, durable event deduplication and exactly-once notification delivery; require explicit per-run write grants and entity allowlists for service actions. Runtime/protocol acceptance remains open."
    )
    return {
        "reference_commit": PIN,
        "audit_date": "2026-11-03",
        "manifest_count": len(manifests),
        "registered_platform_count": len(registrations),
        "core_transport_count": 3,
        "manifests": manifest_rows,
        "registrations": registrations,
        "channels": channels,
        "registration_sources": sources,
        "supporting_sources": [
            {"path": path, "sha256": digest(ROOT / path)} for path in supporting
        ],
        "external_platform_category_candidates": external,
        "limitations": [
            "Method declarations and mixin names do not prove supported behavior; inherited methods may be stubs or fallbacks.",
            "Transport observations come from source declarations and selected paths; adapters have not been executed.",
            "Home Assistant is an external catalog-declared gateway/toolset, not an in-tree registration; pinned source was reviewed but plugin tests and live runtime were not executed.",
            "Catalog category platform includes non-channel features and can omit other categories that register channels; candidates are not an exhaustive channel count.",
            "The X.A.A. implementation fields describe only implemented slices; they do not establish full parity or live external interoperability.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = inventory()
    encoded = json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    if args.check:
        if OUTPUT.read_text(encoding="utf-8") != encoded:
            raise SystemExit(
                "Channel inventory drifted; inspect pinned declarations before regenerating."
            )
    else:
        OUTPUT.write_text(encoded, encoding="utf-8")
    print(
        f"Channel audit: {data['manifest_count']} manifests, {data['registered_platform_count']} platform names, {data['core_transport_count']} core transports."
    )


if __name__ == "__main__":
    main()
