# Xyst AI Agent user guide

**Development preview · updated 2026-12-10**

Xyst AI Agent (X.A.A.) is a Windows-first local agent application. It sends model requests to the LM Studio server you configure, records runs in SQLite, and requires explicit review before accepting agent results. The product is still under development; this guide describes behavior currently present in the repository and does not claim full Hermes parity or production release readiness.

## Requirements and installation

- Windows 10 or later, with Microsoft WebView2 available.
- LM Studio installed separately, with its local server started and a model loaded when you want to run an objective.
- A model that supports the required tool calls for the selected workflow. X.A.A. discovers model IDs; it does not download or select a model automatically.
- WSL 2 with an Ubuntu distribution is required for isolated command execution, project validation commands, and selected Python or shell procedures. Workspace file tools remain available without WSL. X.A.A. does not install WSL or a distribution for you.

The current Windows installer is an unsigned development build. GitHub Actions is only the build dashboard; you do not run the workflow page as the application. Open the latest successful manual `windows-installer` run in the [Engine checks workflow](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/workflows/engine.yml) and download the `xaa-windows-installer-unsigned` artifact. Extract its ZIP, check the included manifest, and run `Xyst AI Agent_0.1.1_x64-setup.exe` for a per-user install. The installer bundles X.A.A.'s engine; Python and Node are not runtime prerequisites. Hosted acceptance covers install/upgrade/boot/uninstall, standard-user installation, recovery, frozen workers and desktop behavior on a disposable GitHub runner. These checks use synthetic data; they do not establish signed distribution or recovery of a real user's profile. See [installer scope and evidence](releases/windows-installer.md).

For a development build, follow the commands in the repository [README](../README.md). Do not run the source checkout as if it were an installed production release.

## First launch

1. Start LM Studio's local server. The default address is `http://127.0.0.1:1234`; **Model setup** can change it to another HTTP loopback address.
2. The packaged desktop connects to its bundled local engine automatically. If the engine was started separately for development, enter that engine's API token; the renderer holds it in memory for the current window.
3. In **Model setup**, check the connection, discover models, and select the exact model ID to use.
4. Run the harmless structured tool diagnostic. Tool use stays unavailable when the diagnostic fails.
5. Choose a project folder with the workspace picker.
6. Start the **read-only onboarding demonstration**. It reads project documentation in Observe mode. Inspect its answer and evidence, then submit the explicit final review.

If LM Studio requires authentication, save its token through **Model setup** or `uv run xaa credentials set`. X.A.A. stores that provider credential in Windows Credential Manager. Restart the engine after using the CLI credential command. See [provider settings](architecture/provider-settings.md).

## Run a project objective

1. Select the project workspace and choose a model.
2. Enter a specific objective and observable acceptance criteria. Optional run limits and an exact file-content check are available in the desktop.
3. Choose an operating mode:
   - **Observe** allows workspace reads and does not grant file edits.
   - **Workspace** allows supported file creation and edits within the selected workspace. New files require an existing parent directory and do not overwrite an existing destination.
4. Grant optional capabilities only for the next run. Isolated commands require Workspace mode and a passing sandbox readiness check; the command runs against a private copy and its changes are discarded. WSL and Windows AppContainer commands have no network access. Docker commands also deny networking by default; a separate unchecked **Allow this run’s Docker commands to use the bridge network** option grants Docker bridge networking for that run only. Bridge networking can reach external and other hosts, so enable it only when the command needs it. Browser, web-search and MCP tools have separate per-run controls.
5. Watch the saved run state and events. You can pause, resume or cancel a run from the desktop. The CLI has matching run-control commands.
6. Inspect the answer, task candidates, file evidence, command results and validation artifacts. A candidate is not an accepted result. Use final review to accept or reject it. For code changes, select current successful project-validation evidence when the run requests it.

The desktop can attach one PNG or JPEG image up to 3 MiB to a new objective. Images are fully decoded before use and limited to 1,600 pixels per side and 2.5 megapixels. The engine checks the selected model's advertised vision capability, stores the image with the run, and verifies its checksum before resending it after restart. Image input uses the default context estimate, which assigns a fixed allowance to each image; actual image token use varies by model and image. Exact text-token admission does not count image tokens and refuses image runs. A real local Qwen3.5 9B run correctly counted two red circles in a synthetic image; this single example does not establish general visual accuracy across models or image types. See [live image acceptance](releases/evidence/live-image-vision.json).

The desktop can also attach one PDF, DOCX, XLSX, CSV, UTF-8 text file or Markdown document up to 4 MiB. CSV files are read as bounded UTF-8 text and retained for authenticated download; formulas are not evaluated. PDFs have at most 50 pages. Text extraction reads embedded PDF text; up to four pages with no embedded text are rendered locally with the bundled PDFium engine at up to 144 DPI (at most 1,600 pixels per side and 2.5 million pixels) and sent to the selected vision model through LM Studio's native API for bounded OCR with reasoning disabled. Scanned pages require a model advertising vision, and each generated PNG is limited to 2 MiB (6 MiB total). The page previews are retained as inspectable artifacts; the OCR text enters the normal untrusted-document path, and page images are not sent again in the agent prompt. OCR is model-generated and can make transcription errors: the synthetic native OCR case passed with google/gemma-4-e4b, while Qwen3.5 9B was inconsistent on the same fixture. OCR token usage is included in the run total; a configured total-token budget must allow at least 4,608 tokens per scanned page before OCR starts. Exact text-token admission is unavailable for scanned PDFs. DOCX and XLSX extraction read bounded XML parts from the ZIP package and never extract archive members to disk. Spreadsheet extraction is limited to 50 worksheets, 10,000 cells, and 8 MiB of uncompressed worksheet XML; it includes cached cell values, bounded formula text and number-format codes without evaluating formulas. Simple date, fixed-point, grouped decimal, currency-prefix and percentage formats also receive deterministic display text beside the raw value. This is not full Excel rendering: locale-specific behavior, conditional format sections, fractional seconds, column-width clipping, scientific notation and fractions remain unsupported. Common clock and elapsed formats (h:mm, h:mm:ss, h:mm AM/PM, [h]:mm:ss and mm:ss) and simple combined date-time formats (m/d/yy h:mm AM/PM and yyyy-mm-dd hh:mm:ss) now receive deterministic display text beside the raw value. All extracted text is limited to 48,000 characters. The original document, extracted text and scanned page previews are retained with checksums and included in backup; original PDF, DOCX and XLSX files can be downloaded from the run's artifact list. A real Qwen3.5 9B acceptance returned an unseen marker from a generated PDF; see [live PDF acceptance](releases/evidence/live-document-reading.json). These individual cases do not establish broad document accuracy. Text input uses the normal selected-model prompt and exact text-token admission where configured; image-plus-document attachments are not accepted together.

### Local file library

Open **Files** in the desktop navigation to keep supported PDF, DOCX, XLSX, CSV, TXT, and Markdown documents in this X.A.A. profile. Add a file, download its original bytes, or delete it after the explicit confirmation. The library allows up to 32 files, 4 MiB each, and 64 MiB total; files remain local to this computer and are included in profile backups. Deleting a library entry cannot be undone, but it does not delete a copy already attached to a run.

To use a saved document in an objective, open **New objective**, expand **Permissions, attachments and run limits**, choose **Choose from file library**, select the document, and press **Attach selected file** before starting the run. X.A.A. copies the saved bytes into that run and verifies the file size before submission. The attached document and extracted reference text are treated as untrusted input; they do not grant permission to run commands or change files. The Files screen's limits and confirmation dialog show the current storage constraints and deletion behavior.

### Voice input

The desktop can record from a selected microphone as mono 16 kHz PCM WAV, with a 4 MiB size cap (about 131 seconds), or attach one PCM WAV file up to 4 MiB and 10 minutes. After attaching audio, choose **Speech transcription**:

- **Windows offline speech** uses the System.Speech recognizer and language installed in Windows. Audio is processed locally; this option does not need a transcription URL, download a model, or send audio to a cloud service.
- **Configured local speech service** requires a running service that accepts OpenAI-compatible `POST /v1/audio/transcriptions` requests and returns JSON with a nonempty `text` field. Enter its full loopback URL in **Local speech service URL**; the default is `http://127.0.0.1:8000/v1/audio/transcriptions`. Set **Local speech model** to the identifier expected by that service; it defaults to `whisper-1`. X.A.A. sends multipart `audio/wav` data with that model identifier and `response_format=json`. The address must use a numeric loopback IP (`127.0.0.1` or `::1`) and the exact route. Hostnames such as `localhost`, LAN addresses, redirects, URL credentials and proxy routing are rejected. LM Studio's chat server at its default port 1234 is not a transcription service for this flow.

The submitted WAV is retained as a run artifact, and the returned transcript is stored as untrusted input for the run. The native Windows desktop passes physical-device enumeration, signal capture, WAV creation, and stream cleanup on this host ([acceptance report](releases/evidence/physical-microphone-capture-2026-11-28.json)). That diagnostic discarded audio and did not submit it for transcription. A prompted physical-microphone check once misrecognized “Hello world” as “MIFF Callahan” at 5.4% confidence ([report](releases/evidence/physical-microphone-speech-2026-11-28.json)). Windows offline recognition now rejects invalid or below-0.15 confidence results with a retry message before saving text or creating a run. The exact packaged engine passed synthetic “Hello world” recognition ([acceptance report](../.acceptance/installed-appcontainer-local-host-20261128-speech-guard/speech/report.json)). This guard addresses low-confidence output; human speech accuracy, language packs, and microphone-to-transcript acceptance remain unverified. Starting the agent run still requires a configured language model.

Specialists work on bounded assignments. Their file edits are isolated proposals until the user previews and integrates them. Existing workspaces are not changed by an isolated command; explicit file integration is a separate reviewed operation.

## Saved runs, memory and reusable procedures

The **Saved runs** panel reopens prior run records without repeating execution. Conversation search is available from run history.

In **Memory preferences**, save, edit, search, export or delete preferences that you want the parent agent to recall. In **Specialist identities and model routes**, choose a discovered model, edit role instructions, and save or delete explicit per-role memories. Routes and instructions are snapshotted into newly saved plans. Saved memories are bounded context; they do not grant tools or permissions.

**Reusable procedures** are versioned packages. A procedure trial is shown as unverified data, and only a procedure with the required evaluation evidence can be activated for reuse. Review the version and declared requirements before selecting it for a run. Optional per-run grants can let the model draft a new candidate, revise the selected procedure text, create or replace linked UTF-8 text files, or remove one linked file. The write and removal grants are separate and can be selected together for one atomic batch of up to eight total operations, including at most one removal. Each grant is off by default. Model edits create an inactive, unevaluated version; they do not activate it or change the previous version. Review and evaluate the candidate through the procedure library before activation. Linked resources are untrusted reference data. A selected procedure's `.py` and `.sh` resources, plus `.js`/`.mjs`/`.cjs` Node.js resources, can run only in the restricted WSL command sandbox after you separately grant command access for that run; specialist tasks also need `workspace.command`. Node.js must already be installed in the selected WSL distribution. npm dependencies are not installed by this feature; approved Python wheel environments use a separate owner-reviewed flow. Other script types remain inert and command edits are discarded.

## Optional integrations

- **Web search:** configure a Brave Search key in the integration panel and explicitly allow search for the next run. Queries are sent to Brave; returned content is untrusted. Search permission does not authorize opening result pages.
- **Managed browser:** approve exact hostnames for the next run and enable browser reads. X.A.A. uses a fresh Edge session without your saved browser profile. It reads visible page content and can capture screenshots. Form filling and standalone button clicks share an optional interaction grant: filling enters values into supported visible fields without submitting the form, while POST and other write requests stay blocked. Field values are omitted from the browser journal. Form submission and downloads need separate optional grants. Page scripts and state-changing GET requests can still change site state, so review the result before retrying an interrupted interaction.
- **MCP:** configure and connect an MCP server. Automatic protocol negotiation is recommended; choose legacy compatibility only when required by that server. Discovered tools default to no permission. Map read/write permissions, and select any write tool explicitly for the next run. Legacy connections can also receive an explicit per-run grant for text-only `sampling/createMessage`; it uses the run's model and limits without access to its objective, workspace, history or tools. Treat server descriptions and tool results as untrusted. See [MCP setup and limits](architecture/mcp.md).
- **Automations and Telegram:** schedules run through the local engine in read-only Observe mode by default. For a selected workspace, each schedule can separately authorize file creation, edits, and reviewed deletions; this does not grant commands, browser writes, or MCP writes. Telegram is text-only and requires a configured bot plus private-account pairing. A scheduled reply is sent only to a linked account selected as its destination. Review [Telegram setup, delivery and recovery](channels/telegram.md).
- **ntfy:** the protected-topic integration accepts shared-topic messages as untrusted Observe-mode run requests and can publish bounded replies with a separate credential. Configure the server-side topic ACL before enabling it; publisher titles are not verified identities. Review [ntfy setup and uncertain reply delivery](channels/ntfy.md).
- **IRC:** the TLS/SASL integration accepts messages only from explicitly allowlisted authenticated IRC accounts and replies in the source channel or DM. Stable IRCv3 message IDs are required for deduplication. Review [IRC setup and delivery](channels/irc.md).
- **LINE:** signed private text webhooks can create Observe-mode runs for explicitly allowlisted LINE user IDs. Configure a public HTTPS reverse proxy for the webhook path; this slice does not send replies. Review [LINE text ingress](channels/line.md).
- **A2A peer access:** configure the peer credential and optional network listener in the messaging-channel panel. Incoming text tasks use the shared coordinator in Observe mode without workspace or tool grants. The network listener exposes only the A2A card and task routes; the owner API stays on loopback. See [A2A peer access](channels/a2a.md) for setup and current protocol limits.

These integrations require their own credentials or local services. A fixture test does not prove compatibility with a real third-party server or account.

## Local OpenAI-compatible API

The local engine exposes a partial OpenAI Chat Completions interface for compatible clients. It requires the same bearer token as the desktop API and submits requests through the shared Observe-mode coordinator. See [API routes, request limits, and current compatibility gaps](api-server.md).

## Command-line use

Set `XAA_API_TOKEN` for the CLI and start the local engine before issuing authenticated commands. Useful commands include:

```powershell
uv run xaa models
uv run xaa run "Read the project overview and summarize it" --model MODEL_ID --workspace C:\path\to\project
uv run xaa status RUN_ID
uv run xaa events RUN_ID
uv run xaa history --scope conversation --query "deployment details"
uv run xaa sessions list
uv run xaa sessions rename project-notes "Project notes"
uv run xaa sessions delete project-notes --yes
uv run xaa export RUN_ID --output C:\path\to\run.json
uv run xaa batch C:\path\to\cases.json --output C:\path\to\batch-results --model MODEL_ID --workspace C:\path\to\project
```

Batch JSON cases can include deterministic checks for final text, proposed/completed tool calls, and run state; the report does not auto-approve candidates. Use `--resume` with the same input and settings after interruption. See the [batch evaluation guide](evaluations/batches.md) for the input schema and scoring rules.

After accepting a candidate, refresh its batch checkpoint with `--resume`. `xaa export-training BATCH_DIR --output FILE.jsonl` then exports only accepted, check-passing, text-only examples. It works offline and locally, skips tool-use traces, and will not overwrite an existing file. See the [training export details](evaluations/batches.md#reviewed-text-only-training-export).

For interactive terminal conversation:

```powershell
uv run xaa chat --model MODEL_ID --session project-notes
```

Each turn creates a durable run. A live one-turn acceptance on qwen/qwen3.5-9b read a generated workspace marker and persisted the chat session; broader live model reliability is not established. The named session stores up to six recent user/assistant pairs in the local database, bounded to 8 KiB of context. The session is tied to its model, workspace and mode. Use `/reset` or restart with `--reset` to clear session context; saved runs remain. Ctrl+C requests cancellation of the current run. Full candidate text remains in the run history when saved chat context is clipped.

List and rename saved terminal or desktop conversations with `xaa sessions list` and `xaa sessions rename SESSION_ID "New title"`. Both clients use the same saved session. Permanent deletion requires the explicit `xaa sessions delete SESSION_ID --yes` command.

In the desktop, open **Chats**, load shared conversations, select a session, and choose **Continue in workspace**. The saved transcript appears above the composer. Use **New conversation** to start separately. The conversation controls also let you rename it, fork it into a separate copy, start an empty child while keeping the source, or delete it after confirmation. Earlier compacted messages are reference history and are not automatically sent back to the model. Saved tool calls and results appear collapsed under their assistant turn when available; calls are labeled as recorded, and results as untrusted. Viewing imported or saved tool history never executes those calls.

## Pause, cancel and recover

- Use pause/resume when the run should retain its saved state and continue later.
- Use cancel to stop a run. Cancellation cannot reverse an external action that already completed.
- To stop the whole desktop agent, open **Settings** and choose **Quit and stop the agent**. This exits the desktop and its engine; it does not delete saved data or reverse an external action that already completed. On the next startup, X.A.A. applies its normal recovery rules to interrupted work.
- Closing the main window hides X.A.A. in the system tray and keeps its engine running by default. Change **Settings → App behavior → When the main window closes** to **Quit and stop the agent** if you prefer closing the window to stop it.
- If a command or MCP write ends with an unknown outcome, inspect the saved event and reconciliation controls before deciding what to do. For MCP writes, the run blocks, later calls in that same model response are recorded as not started, and you must inspect the external system and reconcile before resuming. X.A.A. does not automatically repeat the ambiguous write.
- In **Settings → Portable backup**, save a verified `.xaa-backup` bundle before a significant upgrade or data move. The bundle contains the SQLite snapshot and referenced managed artifacts and is not encrypted.
- To restore from the desktop, choose **Restore backup into a new profile**, select the bundle and a parent folder, then review the generated profile path. The current profile remains unchanged until you explicitly select **Restart X.A.A. and use this restored profile** and confirm the restart. Settings can switch back to the default profile; the original data remains on disk.
- To restore from the CLI, restore offline into a new, nonexistent directory:

```powershell
uv run xaa restore-bundle C:\path\to\backup.xaa-backup --destination C:\new-data\XAA
$env:XAA_DATA_DIR = 'C:\new-data'
```

The bundle restore validates the database, schema, foreign keys and artifact hashes. The older `xaa restore` command restores a database-only snapshot and does not restore artifact bytes. Keep backups secure because they contain run, chat and memory data. See [backup and restore](releases/backup-restore.md).

## Local data and security

By default, the engine stores its database under `%LOCALAPPDATA%\XAA\xaa.sqlite3`, with managed artifacts and backups alongside it. Setting `XAA_DATA_DIR` changes the data root. Removing the application does not automatically remove user data.

The local API is authenticated and binds to loopback by default. Do not expose it to a network. Keep the API token private; the desktop keeps its copy in renderer memory. Provider credentials are stored in the operating-system credential store. Workspace files, web content, command output, MCP metadata and saved memories are data, not permission grants.

## Current limits

X.A.A. is not a production release. The installer is unsigned, and clean normal-user-machine recovery with real user data remains open. Voice, broad media accuracy, live third-party channel acceptance, broad Hermes capability families, full cross-interface acceptance, licensing review and full release acceptance are incomplete. Consult the [progress record](progress.md) and [capability matrix](parity/hermes-matrix.md) for the verified scope and remaining gaps. The progress record carries an approximate **74% completion estimate** for project tracking; it is not a weighted release-readiness score, and it does not mean the release gates are complete.
