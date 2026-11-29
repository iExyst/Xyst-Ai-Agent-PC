import { chromium, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { createServer } from 'node:http';
import { mkdir, readFile, symlink, writeFile } from 'node:fs/promises';
import { spawn, execFileSync } from 'node:child_process';
import path from 'node:path';

if (process.platform !== 'win32') throw new Error('Installed desktop cancellation acceptance requires Windows.');

const desktopExecutable = path.resolve(process.argv[2] ?? 'build/native-release/xaa-desktop.exe');
const skipMicrophone = process.argv.includes('--skip-microphone');
const estimatorFixtureProfile = process.env.XAA_NATIVE_ESTIMATOR_FIXTURE_PROFILE
  ? path.resolve(process.env.XAA_NATIVE_ESTIMATOR_FIXTURE_PROFILE)
  : null;
const estimatorFixtureBin = estimatorFixtureProfile
  ? path.join(estimatorFixtureProfile, '.lmstudio', 'bin')
  : null;
const root = path.resolve('.acceptance', `native-browser-ui-cancel-${randomUUID()}`);
const profile = path.join(root, 'profile');
const localAppData = path.join(profile, 'localappdata');
const roamingAppData = path.join(profile, 'appdata');
const configDirectory = path.join(profile, 'config');
const dataDirectory = path.join(root, 'data');
const workspace = path.join(root, 'workspace');
const logs = path.join(localAppData, 'dev.xyst.xaa', 'logs');
const engineLog = path.join(logs, 'engine.log');
const fakeModel = 'xaa-native-browser-cancel-fixture';
const fakeState = { requests: 0, diagnostics: 0, browserProposals: 0, browserResultFollowups: 0, browserSubmissionProposals: 0, browserSubmissionResultFollowups: 0, workspaceReadProposals: 0, workspaceReadFollowups: 0, voiceTranscriptRequests: 0, voiceWavPayloadVerified: false };
const workspaceMarker = `XAA_WORKSPACE_FIXTURE_${randomUUID().replaceAll('-', '')}`;
const browserSubmissionMarker = `XAA_BROWSER_SUBMIT_FIXTURE_${randomUUID().replaceAll('-', '')}`;
const launchCredentials = [];
let server;
let desktop;
let browser;
let page;
let connection;
let runId;
let providerModelEstimate;
let providerModelEstimateNoLoad = false;
let cancelledBrowserRunId;
let browserCallId;
let browserSubmissionRunId;
let browserSubmissionCallId;
let browserSubmissionResult;
let workspaceRunId;
let workspaceCallId;
let microphoneCapturePassed = false;
let microphoneSelectionPassed = false;
let voiceTranscriptionPassed = false;
let voiceTranscriptionRequestCount = 0;
let stdout = '';
let stderr = '';
let report;

await mkdir(root, { recursive: true });
await Promise.all([localAppData, roamingAppData, configDirectory, dataDirectory, workspace, logs]
  .map(directory => mkdir(directory, { recursive: true })));
const systemEdgeApplication = path.join(process.env['ProgramFiles(x86)'] ?? 'C:\\Program Files (x86)', 'Microsoft', 'Edge', 'Application');
const isolatedEdgeApplication = path.join(localAppData, 'Microsoft', 'Edge', 'Application');
await mkdir(path.dirname(isolatedEdgeApplication), { recursive: true });
await symlink(systemEdgeApplication, isolatedEdgeApplication, 'junction');
await writeFile(path.join(workspace, 'fixture.txt'), `${workspaceMarker}\n`);

function sendJson(response, status, value) {
  response.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' });
  response.end(JSON.stringify(value));
}

function sendCompletion(response, message) {
  fakeState.requests += 1;
  sendJson(response, 200, {
    id: `ui-cancel-fixture-${fakeState.requests}`,
    object: 'chat.completion',
    created: 1,
    model: fakeModel,
    choices: [{ index: 0, message, finish_reason: message.tool_calls ? 'tool_calls' : 'stop' }],
    usage: { prompt_tokens: 32, completion_tokens: 8, total_tokens: 40 },
  });
}

function sendStream(response, message) {
  fakeState.requests += 1;
  response.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache' });
  response.write(`data: ${JSON.stringify({ choices: [{ index: 0, delta: { role: 'assistant' }, finish_reason: null }] })}\n\n`);
  if (message.tool_calls) {
    const call = message.tool_calls[0];
    response.write(`data: ${JSON.stringify({ choices: [{ index: 0, delta: { tool_calls: [{ index: 0, ...call }] }, finish_reason: null }] })}\n\n`);
  } else if (message.content) {
    response.write(`data: ${JSON.stringify({ choices: [{ index: 0, delta: { content: message.content }, finish_reason: null }] })}\n\n`);
  }
  response.write(`data: ${JSON.stringify({ choices: [{ index: 0, delta: {}, finish_reason: message.tool_calls ? 'tool_calls' : 'stop' }], usage: { prompt_tokens: 32, completion_tokens: 8, total_tokens: 40 } })}\n\n`);
  response.end('data: [DONE]\n\n');
}

server = createServer(async (request, response) => {
  if (request.method === 'GET' && request.url === '/v1/models') {
    sendJson(response, 200, { data: [{ id: fakeModel, object: 'model' }] });
    return;
  }
  if (request.method === 'GET' && request.url === '/api/v1/models') {
    sendJson(response, 200, { models: [{ key: fakeModel, max_context_length: 8192, size_bytes: 2_500_000_000, loaded_instances: [], capabilities: { trained_for_tool_use: true } }] });
    return;
  }
  if (request.method === 'POST' && request.url === '/v1/audio/transcriptions') {
    const chunks = [];
    for await (const chunk of request) chunks.push(Buffer.from(chunk));
    const body = Buffer.concat(chunks);
    const valid = request.headers['content-type']?.includes('multipart/form-data')
      && body.includes(Buffer.from('filename="audio.wav"'))
      && body.includes(Buffer.from('WAVEfmt '));
    fakeState.voiceTranscriptRequests += 1;
    fakeState.voiceWavPayloadVerified = valid;
    sendJson(response, valid ? 200 : 400, valid
      ? { text: 'Installed microphone transcript fixture.' }
      : { error: 'expected a multipart PCM WAV recording' });
    return;
  }
  if (request.method !== 'POST' || request.url !== '/v1/chat/completions') {
    sendJson(response, 404, { error: 'not found' });
    return;
  }
  let raw = '';
  for await (const chunk of request) raw += chunk.toString();
  let body;
  try { body = JSON.parse(raw); }
  catch { sendJson(response, 400, { error: 'invalid JSON' }); return; }
  const messages = body.messages ?? [];
  const user = messages.find(message => message.role === 'user');
  const userText = typeof user?.content === 'string' ? user.content : '';
  const diagnostic = userText.includes('Call xaa_echo with value ');
  const workspaceObjective = userText.includes('Read the fixture marker in fixture.txt');
  let message;
  if (diagnostic && messages.some(item => item.role === 'tool')) {
    const result = messages.find(item => item.role === 'tool')?.content;
    message = { role: 'assistant', content: `Diagnostic result ${String(result ?? '')}` };
  } else if (diagnostic) {
    const match = userText.match(/value ([a-f0-9]+), then report/);
    if (!match) { sendJson(response, 400, { error: 'diagnostic nonce is missing' }); return; }
    fakeState.diagnostics += 1;
    message = {
      role: 'assistant',
      content: null,
      tool_calls: [{
        id: `ui-cancel-diagnostic-${fakeState.diagnostics}`,
        type: 'function',
        function: { name: 'xaa_echo', arguments: JSON.stringify({ value: match[1] }) },
      }],
    };
  } else if (workspaceObjective) {
    const tool = (body.tools ?? []).find(item => item.function?.name === 'workspace_read_file');
    if (!tool) { sendJson(response, 409, { error: 'workspace_read_file was not available for this run' }); return; }
    const toolResult = messages.find(item => item.role === 'tool')?.content;
    if (toolResult !== undefined) {
      fakeState.workspaceReadFollowups += 1;
      if (!String(toolResult).includes(workspaceMarker)) {
        sendJson(response, 409, { error: 'The workspace tool did not return the expected fixture marker' });
        return;
      }
      message = { role: 'assistant', content: `Fixture marker: ${workspaceMarker}` };
    } else {
      fakeState.workspaceReadProposals += 1;
      message = {
        role: 'assistant',
        content: null,
        tool_calls: [{
          id: 'ui-workspace-read',
          type: 'function',
          function: { name: 'workspace_read_file', arguments: JSON.stringify({ path: 'fixture.txt' }) },
        }],
      };
    }
  } else if (userText.includes('Summarize this installed voice recording')) {
    message = { role: 'assistant', content: 'Voice transcript fixture confirmed.' };
  } else if (userText.includes('Submit synthetic values to the approved HTTPBin echo form')) {
    const tool = (body.tools ?? []).find(item => item.function?.name === 'browser_submit_form');
    if (!tool) { sendJson(response, 409, { error: 'browser_submit_form was not authorized for this run' }); return; }
    const toolMessage = messages.find(item => item.role === 'tool');
    if (toolMessage) {
      let result;
      try { result = JSON.parse(toolMessage.content); }
      catch { sendJson(response, 409, { error: 'The browser submission result was not valid JSON' }); return; }
      if (result.status !== 'ok' || result.submitted !== true || !String(result.content ?? '').includes(browserSubmissionMarker)) {
        sendJson(response, 409, { error: 'The approved browser form did not echo the synthetic marker' });
        return;
      }
      fakeState.browserSubmissionResultFollowups += 1;
      message = { role: 'assistant', content: `HTTPBin echoed ${browserSubmissionMarker}; the browser response is untrusted.` };
    } else {
      fakeState.browserSubmissionProposals += 1;
      message = {
        role: 'assistant',
        content: null,
        tool_calls: [{
          id: 'ui-approved-browser-submit',
          type: 'function',
          function: {
            name: 'browser_submit_form',
            arguments: JSON.stringify({
              url: 'https://httpbin.org/forms/post',
              form_index: 0,
              values: [
                { name: 'custname', value: browserSubmissionMarker },
                { name: 'custemail', value: 'xaa-native-browser-submit@example.invalid' },
                { name: 'comments', value: 'Synthetic native desktop acceptance value.' },
              ],
              submitter_label: 'Submit order',
            }),
          },
        }],
      };
    }
  } else {
    const tool = (body.tools ?? []).find(item => item.function?.name === 'browser_run');
    if (!tool) { sendJson(response, 409, { error: 'browser_run was not authorized for this run' }); return; }
    const toolResult = messages.some(item => item.role === 'tool');
    if (toolResult) {
      fakeState.browserResultFollowups += 1;
      message = { role: 'assistant', content: 'The browser operation returned.' };
    } else {
      fakeState.browserProposals += 1;
      message = {
        role: 'assistant',
        content: null,
        tool_calls: [{
          id: 'ui-cancel-browser-read',
          type: 'function',
          function: { name: 'browser_run', arguments: JSON.stringify({ url: 'https://httpbin.org/delay/10' }) },
        }],
      };
    }
  }
  if (body.stream === true) sendStream(response, message);
  else sendCompletion(response, message);
});

await new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', resolve);
});
const providerEndpoint = `http://127.0.0.1:${server.address().port}`;

async function availablePort() {
  const listener = createServer();
  await new Promise(resolve => listener.listen(0, '127.0.0.1', resolve));
  const port = listener.address().port;
  await new Promise((resolve, reject) => listener.close(error => error ? reject(error) : resolve()));
  return port;
}

async function waitForApi(baseUrl, headers) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${baseUrl}/runs`, { headers, signal: AbortSignal.timeout(750) });
      if (response.ok) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  throw new Error('The installed desktop API did not become ready.');
}

async function getRunEvents() {
  const response = await fetch(`${connection.base_url}/runs/${encodeURIComponent(runId)}/events`, { headers: { Authorization: `Bearer ${connection.token}` } });
  if (!response.ok) throw new Error(`Could not read run events: ${response.status}`);
  return response.json();
}

async function waitForToolIntent(expectedTool) {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const events = await getRunEvents();
    const intent = events.find(event => event.event_type === 'tool.intended' && event.payload.tool === expectedTool);
    if (intent) return intent.payload.call_id;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw new Error(`The ${expectedTool} tool did not start within the acceptance deadline.`);
}

async function ensurePermissionControlsVisible() {
  const summary = page.locator('summary').filter({ hasText: 'Permissions, attachments and run limits' });
  const detailsOpen = await summary.evaluate(element => element.closest('details')?.open === true);
  if (!detailsOpen) await summary.click();
  await expect(page.locator('#approved-web-hosts')).toBeVisible();
}

async function cleanLaunchCredentials() {
  const latest = launchCredentials.at(-1);
  if (!latest) return true;
  const source = [
    'import sys',
    'from xaa.credentials import API_LAUNCH_TOKEN_PROFILE, API_LAUNCH_URL_PROFILE, CredentialStore',
    'store = CredentialStore()',
    'clean = True',
    'for profile, expected in ((API_LAUNCH_TOKEN_PROFILE, sys.argv[1]), (API_LAUNCH_URL_PROFILE, sys.argv[2])):',
    '    current = store.get(profile)',
    '    if current == expected: store.delete(profile)',
    '    elif current is not None: clean = False',
    'print(clean)',
  ].join('\n');
  try {
    const result = execFileSync('uv', ['run', 'python', '-c', source, latest.token, latest.base_url], {
      windowsHide: true, encoding: 'utf8', timeout: 30000, env: process.env,
    }).trim();
    return result === 'True';
  } catch { return false; }
}

try {
  const configuredDebugPort = Number(process.env.XAA_NATIVE_BROWSER_CANCEL_DEBUG_PORT);
  const debugPort = Number.isInteger(configuredDebugPort) && configuredDebugPort > 0 && configuredDebugPort <= 65535
    ? configuredDebugPort
    : await availablePort();
  const launchEnvironment = Object.fromEntries(Object.entries(process.env)
    .filter(([key]) => !['PATH', 'PYTHONPATH', 'VIRTUAL_ENV'].includes(key.toUpperCase())));
  Object.assign(launchEnvironment, {
    PATH: path.join(process.env.SystemRoot, 'System32'),
    APPDATA: roamingAppData,
    LOCALAPPDATA: localAppData,
    ...(estimatorFixtureProfile ? { XAA_TEST_ACCEPTANCE: '1' } : {}),
    ...(estimatorFixtureProfile ? { XAA_TEST_LM_STUDIO_PROFILE: estimatorFixtureProfile } : {}),
    LM_STUDIO_URL: providerEndpoint,
    XAA_DATA_DIR: dataDirectory,
    XAA_TEST_CONFIG_DIR: configDirectory,
    XAA_TEST_LOG_DIR: logs,
    WEBVIEW2_USER_DATA_FOLDER: path.join(profile, 'webview-profile'),
    WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: [
      `--remote-debugging-port=${debugPort}`,
      ...(!skipMicrophone ? ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] : []),
    ].join(' '),
  });
  const oldLog = await readFile(engineLog, 'utf8').catch(() => '');
  desktop = spawn(desktopExecutable, [], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], env: launchEnvironment });
  desktop.stdout.on('data', chunk => { stdout = (stdout + chunk.toString()).slice(-16000); });
  desktop.stderr.on('data', chunk => { stderr = (stderr + chunk.toString()).slice(-16000); });

  const debugDeadline = Date.now() + 60000;
  let debugEndpoint;
  while (Date.now() < debugDeadline) {
    try {
      const response = await fetch(`http://127.0.0.1:${debugPort}/json/version`, { signal: AbortSignal.timeout(750) });
      const metadata = await response.json();
      if (!response.ok || typeof metadata.webSocketDebuggerUrl !== 'string') throw new Error('WebView debug metadata is unavailable');
      const endpoint = new URL(metadata.webSocketDebuggerUrl);
      if (endpoint.protocol !== 'ws:' || !['127.0.0.1', 'localhost', '[::1]'].includes(endpoint.hostname) || endpoint.port !== String(debugPort)) throw new Error('Unexpected WebView debug endpoint');
      endpoint.hostname = '127.0.0.1';
      debugEndpoint = endpoint.toString();
      break;
    } catch (error) {
      if (desktop.exitCode !== null) throw new Error(`Installed desktop exited during startup: ${String(error)}; stdout=${stdout}; stderr=${stderr}`);
      await new Promise(resolve => setTimeout(resolve, 200));
    }
  }
  if (!debugEndpoint) throw new Error('The installed WebView debugging endpoint did not become available.');
  browser = await chromium.connectOverCDP(debugEndpoint, { timeout: 5000 });
  const pageDeadline = Date.now() + 20000;
  while (!page && Date.now() < pageDeadline) {
    page = browser.contexts().flatMap(context => context.pages())[0];
    if (!page) await new Promise(resolve => setTimeout(resolve, 100));
  }
  if (!page) throw new Error('The installed desktop did not expose its WebView page.');
  await expect(page.getByRole('navigation', { name: 'Main sections' })).toBeVisible({ timeout: 20000 });
  connection = await page.evaluate(() => window.__TAURI_INTERNALS__.invoke('engine_connection'));
  launchCredentials.push(connection);
  const headers = { Authorization: `Bearer ${connection.token}` };
  await waitForApi(connection.base_url, headers);

  await page.getByRole('link', { name: /Model setup/ }).click();
  const providerStatus = page.locator('section[aria-labelledby="provider-setup-title"] [role="status"]').first();
  await expect(providerStatus).not.toHaveText('Checking the local model server…', { timeout: 30000 });
  await page.locator('#lm-studio-endpoint').fill(providerEndpoint);
  await page.getByRole('button', { name: 'Save address and connect' }).click();
  await expect(providerStatus).toHaveText('Connected. Found 1 model.', { timeout: 15000 });
  await expect(page.locator('#local-model').locator('option', { hasText: fakeModel })).toHaveCount(1, { timeout: 15000 });
  const modelSelectionResponsePromise = page.waitForResponse(response =>
    response.request().method() === 'PUT' && new URL(response.url()).pathname === '/providers/lm-studio/selection', { timeout: 15000 });
  await page.locator('#local-model').selectOption(fakeModel);
  const modelSelectionResponse = await modelSelectionResponsePromise;
  if (!modelSelectionResponse.ok()) throw new Error(`Installed LM Studio model selection failed: ${await modelSelectionResponse.text()}`);
  const modelLoadRequests = [];
  page.on('request', request => {
    try {
      if (new URL(request.url()).pathname === '/models/load') modelLoadRequests.push(request.url());
    } catch {}
  });
  const estimateButton = page.getByRole('button', { name: 'Estimate model memory' });
  await expect(estimateButton).toBeEnabled({ timeout: 30000 });
  const [estimateResponse] = await Promise.all([
    page.waitForResponse(response => new URL(response.url()).pathname === '/providers/lm-studio/model-estimate', { timeout: 30000 }),
    estimateButton.click(),
  ]);
  if (!estimateResponse.ok()) throw new Error(`Installed LM Studio estimate request failed: ${await estimateResponse.text()}`);
  providerModelEstimate = await estimateResponse.json();
  if (estimatorFixtureBin) {
    if (providerModelEstimate.status !== 'estimated'
      || providerModelEstimate.estimated_gpu_memory_bytes !== 2 * 1024 ** 3
      || providerModelEstimate.estimated_total_memory_bytes !== 3 * 1024 ** 3
      || providerModelEstimate.guardrail !== 'may_load') {
      throw new Error(`Installed estimator did not parse the fixture estimate: ${JSON.stringify(providerModelEstimate)}`);
    }
    const invocationPath = path.join(estimatorFixtureBin, 'invocation.json');
    const invocation = JSON.parse(await readFile(invocationPath, 'utf8'));
    if (JSON.stringify(invocation.slice(0, 6)) !== JSON.stringify([
      'load', '--estimate-only', fakeModel, '--host', '127.0.0.1', '--port',
    ]) || !/^\d+$/.test(invocation[6] ?? '') || invocation.length !== 7
      || invocation[1] !== '--estimate-only') {
      throw new Error(`Installed estimator CLI arguments did not match the no-load contract: ${JSON.stringify(invocation)}`);
    }
    await expect(page.getByRole('status').filter({ hasText: 'LM Studio estimate · advisory only' }))
      .toContainText('GPU memory: 2.1 GB · Total memory: 3.2 GB');
    await expect(page.getByRole('status').filter({ hasText: 'LM Studio estimate · advisory only' }))
      .toContainText('LM Studio reports this may load within its resource guardrails.');
    providerModelEstimate.invocation = invocation;
  } else {
    if (providerModelEstimate.status !== 'unavailable'
      || !String(providerModelEstimate.message).includes('command-line estimator was not found')) {
      throw new Error(`Installed estimator did not show the expected unavailable state: ${JSON.stringify(providerModelEstimate)}`);
    }
    await expect(page.getByRole('status').filter({ hasText: 'The LM Studio command-line estimator was not found.' }))
      .toContainText('No model was loaded or downloaded.');
  }
  await expect(page.locator('.model-resource-estimate')).toContainText('No model was loaded or downloaded.');
  providerModelEstimateNoLoad = modelLoadRequests.length === 0;
  if (!providerModelEstimateNoLoad) throw new Error('Estimating model memory unexpectedly requested a model load.');
  const diagnosticResponse = page.waitForResponse(response => new URL(response.url()).pathname === '/providers/diagnostics', { timeout: 15000 });
  await page.getByRole('button', { name: 'Run harmless tool-use diagnostic' }).click();
  const diagnosticResult = await diagnosticResponse;
  if (!diagnosticResult.ok()) throw new Error(`Native harmless diagnostic failed: ${await diagnosticResult.text()}`);
  const diagnosticBody = await diagnosticResult.json();
  if (diagnosticBody.tool_round_trip_verified !== true) throw new Error(`Native harmless diagnostic was not verified: ${JSON.stringify(diagnosticBody)}`);
  await expect(page.getByText(/Tool-use diagnostic passed/)).toBeVisible({ timeout: 15000 });

  if (!skipMicrophone) {
    await page.getByRole('link', { name: /New objective/ }).click();
    await page.evaluate(() => {
      const getUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.__xaaAcceptanceMicrophoneConstraints = [];
      Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
        configurable: true,
        value: async (constraints) => {
          window.__xaaAcceptanceMicrophoneConstraints.push(constraints);
          const stream = await getUserMedia(constraints);
          window.__xaaAcceptanceMicrophoneStream = stream;
          return stream;
        },
      });
    });
    await page.locator('summary').filter({ hasText: 'Permissions, attachments and run limits' }).click();
    await page.getByRole('button', { name: 'List microphones', exact: true }).click();
    const microphoneSelect = page.getByRole('combobox', { name: 'Microphone', exact: true });
    await expect(microphoneSelect).toBeVisible({ timeout: 10000 });
    const selectedMicrophoneId = await microphoneSelect.locator('option').nth(1).getAttribute('value');
    if (!selectedMicrophoneId) throw new Error('The installed voice panel did not enumerate a selectable fake microphone.');
    await microphoneSelect.selectOption(selectedMicrophoneId);
    await page.getByRole('button', { name: 'Record voice', exact: true }).click();
    await expect(page.getByText(/Recording locally/)).toBeVisible({ timeout: 10000 });
    const selectedDeviceConstraintObserved = await page.evaluate(expected =>
      window.__xaaAcceptanceMicrophoneConstraints.some(request => {
        if (!request || typeof request !== 'object' || !request.audio || typeof request.audio !== 'object') return false;
        return request.audio.deviceId?.exact === expected;
      }), selectedMicrophoneId);
    if (!selectedDeviceConstraintObserved) throw new Error('The selected installed microphone ID was not used by the recording request.');
    microphoneSelectionPassed = true;
    await new Promise(resolve => setTimeout(resolve, 750));
    await page.getByRole('button', { name: 'Stop recording', exact: true }).click();
    await expect(page.getByText(/Attached: Microphone recording\.wav/)).toBeVisible({ timeout: 10000 });
    await expect.poll(() => page.evaluate(() => {
      const tracks = window.__xaaAcceptanceMicrophoneStream?.getTracks() ?? [];
      return tracks.length > 0 && tracks.every(track => track.readyState === 'ended');
    }), { timeout: 10000 }).toBe(true);
    await page.getByLabel('Workspace path').fill(workspace);
    await page.locator('#run-objective').fill('Summarize this installed voice recording');
    await page.getByLabel('Local speech service URL').fill(`${providerEndpoint}/v1/audio/transcriptions`);
    const voiceRunCreated = page.waitForResponse(response => response.request().method() === 'POST'
      && new URL(response.url()).pathname === '/runs', { timeout: 15000 });
    await page.getByRole('button', { name: 'Start objective', exact: true }).click();
    const voiceRunResponse = await voiceRunCreated;
    if (!voiceRunResponse.ok()) throw new Error(`The installed app could not submit captured WAV audio: ${await voiceRunResponse.text()}`);
    const voiceRun = await voiceRunResponse.json();
    await expect(page.getByRole('region', { name: 'Final run review' })).toBeVisible({ timeout: 20000 });
    await expect(page.getByText('Voice transcript fixture confirmed.', { exact: true })).toBeVisible({ timeout: 15000 });
    if (fakeState.voiceTranscriptRequests !== 1 || !fakeState.voiceWavPayloadVerified) {
      throw new Error('The selected loopback transcription service did not receive the captured WAV as multipart audio.');
    }
    voiceTranscriptionRequestCount = fakeState.voiceTranscriptRequests;
    voiceTranscriptionPassed = true;
    const voiceArtifactsResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(voiceRun.id)}/artifacts`, { headers });
    if (!voiceArtifactsResponse.ok) throw new Error(`Could not inspect the persisted voice artifacts: ${voiceArtifactsResponse.status}`);
    const voiceArtifacts = await voiceArtifactsResponse.json();
    const transcriptArtifact = voiceArtifacts.find(item => item.media_type === 'text/plain');
    if (!transcriptArtifact) throw new Error('The installed voice run did not persist its transcript artifact.');
    const transcriptResponse = await fetch(`${connection.base_url}/artifacts/${encodeURIComponent(transcriptArtifact.id)}`, { headers });
    if (!transcriptResponse.ok || await transcriptResponse.text() !== 'Installed microphone transcript fixture.') {
      throw new Error('The persisted voice transcript did not match the selected local transcription service response.');
    }
    const voiceReview = page.getByRole('region', { name: 'Final run review' });
    await voiceReview.getByLabel('I reviewed the objective, result, and available evidence', { exact: true }).check();
    await voiceReview.getByLabel('Final review rationale').fill('The installed app persisted the exact transcript returned by the selected loopback service.');
    await expect(voiceReview.getByRole('button', { name: 'Accept and complete run', exact: true })).toBeEnabled({ timeout: 15000 });
    await voiceReview.getByRole('button', { name: 'Accept and complete run', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Active run completed' })).toBeVisible({ timeout: 15000 });
    microphoneCapturePassed = true;
  }

  await page.getByRole('link', { name: /New objective/ }).click();
  await ensurePermissionControlsVisible();
  await page.locator('#approved-web-hosts').fill('httpbin.org');
  await page.getByLabel('Allow managed browser reads for this next run').check();
  await page.getByLabel('Workspace path').fill(workspace);
  await page.locator('#run-objective').fill('Open the approved delayed page and summarize its visible content.');
  const created = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === '/runs', { timeout: 15000 });
  await page.getByRole('button', { name: 'Start objective', exact: true }).click();
  const createResponse = await created;
  if (!createResponse.ok()) throw new Error(`Desktop did not create the browser run: ${await createResponse.text()}`);
  const run = await createResponse.json();
  runId = run.id;
  cancelledBrowserRunId = run.id;
  await expect(page.getByRole('region', { name: 'Active run' })).toBeVisible({ timeout: 10000 });
  browserCallId = await waitForToolIntent('browser.run');

  let cancelRequestSeen = false;
  page.on('request', request => {
    const url = new URL(request.url());
    if (request.method() === 'POST' && url.pathname === `/runs/${encodeURIComponent(runId)}/cancel`) cancelRequestSeen = true;
  });
  await new Promise(resolve => setTimeout(resolve, 500));
  await page.getByRole('button', { name: 'cancel', exact: true }).click();

  const cancelDeadline = Date.now() + 15000;
  let finalRun;
  let toolResult;
  while (Date.now() < cancelDeadline) {
    const runResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(runId)}`, { headers });
    if (runResponse.ok) finalRun = await runResponse.json();
    const resultResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(runId)}/tools/${encodeURIComponent(browserCallId)}/result`, { headers });
    if (resultResponse.ok) {
      const body = await resultResponse.json();
      if (typeof body.result === 'string') {
        try { toolResult = JSON.parse(body.result); } catch {}
      }
    }
    if (finalRun?.state === 'cancelled' && toolResult?.status === 'cancelled') break;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  if (!cancelRequestSeen) throw new Error('The desktop UI did not send the authenticated run cancellation request.');
  if (finalRun?.state !== 'cancelled') throw new Error(`The desktop run did not reach cancelled: ${finalRun?.state ?? 'missing'}`);
  if (toolResult?.status !== 'cancelled') throw new Error(`Browser cancellation result was not durably saved: ${JSON.stringify(toolResult)}`);
  if (fakeState.browserProposals !== 1 || fakeState.browserResultFollowups !== 0) throw new Error('The fake provider observed an unexpected browser proposal or post-cancellation inference.');

  await page.getByRole('link', { name: /New objective/ }).click();
  await ensurePermissionControlsVisible();
  await page.locator('#approved-web-hosts').fill('httpbin.org');
  await page.getByLabel('Allow managed browser reads for this next run').check();
  await page.getByLabel('Allow one browser form submission per tool action for this next run').check();
  await page.getByLabel('Workspace path').fill(workspace);
  await page.locator('#run-objective').fill('Submit synthetic values to the approved HTTPBin echo form and report the result.');
  const submissionCreate = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === '/runs', { timeout: 15000 });
  await page.getByRole('button', { name: 'Start objective', exact: true }).click();
  const submissionCreateResponse = await submissionCreate;
  if (!submissionCreateResponse.ok()) throw new Error(`Desktop did not create the browser submission run: ${await submissionCreateResponse.text()}`);
  const submissionRun = await submissionCreateResponse.json();
  browserSubmissionRunId = submissionRun.id;
  runId = browserSubmissionRunId;
  browserSubmissionCallId = await waitForToolIntent('browser.submit');

  const submissionDeadline = Date.now() + 45000;
  let submissionRunResult;
  while (Date.now() < submissionDeadline) {
    const resultResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(browserSubmissionRunId)}/tools/${encodeURIComponent(browserSubmissionCallId)}/result`, { headers });
    if (resultResponse.ok) {
      const body = await resultResponse.json();
      if (typeof body.result === 'string') {
        try { submissionRunResult = JSON.parse(body.result); } catch {}
      }
    }
    if (submissionRunResult?.status === 'ok') break;
    if (submissionRunResult?.status === 'submission_failed') throw new Error(`The authorized browser submission failed: ${JSON.stringify(submissionRunResult)}`);
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  if (submissionRunResult?.status !== 'ok' || submissionRunResult?.submitted !== true
    || !String(submissionRunResult.content ?? '').includes(browserSubmissionMarker)) {
    throw new Error(`The native desktop did not durably complete the browser form submission: ${JSON.stringify(submissionRunResult)}`);
  }
  const submissionFollowupDeadline = Date.now() + 15000;
  while (Date.now() < submissionFollowupDeadline
    && fakeState.browserSubmissionProposals === 1
    && fakeState.browserSubmissionResultFollowups === 0) {
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  if (fakeState.browserSubmissionProposals !== 1 || fakeState.browserSubmissionResultFollowups !== 1) {
    throw new Error(`The deterministic provider observed an unexpected submission sequence: ${JSON.stringify({
      proposals: fakeState.browserSubmissionProposals,
      resultFollowups: fakeState.browserSubmissionResultFollowups,
    })}`);
  }
  const submissionReview = page.getByRole('region', { name: 'Final run review' });
  await expect(submissionReview).toBeVisible({ timeout: 20000 });
  await expect(page.getByText(`HTTPBin echoed ${browserSubmissionMarker}; the browser response is untrusted.`, { exact: true })).toBeVisible({ timeout: 15000 });
  await submissionReview.getByLabel('I reviewed the objective, result, and available evidence', { exact: true }).check();
  await submissionReview.getByLabel('Final review rationale').fill('The approved browser submission returned the synthetic marker from HTTPBin and preserved the untrusted response label.');
  await expect(submissionReview.getByRole('button', { name: 'Accept and complete run', exact: true })).toBeEnabled({ timeout: 15000 });
  await submissionReview.getByRole('button', { name: 'Accept and complete run', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Active run completed' })).toBeVisible({ timeout: 15000 });

  await page.getByRole('link', { name: /New objective/ }).click();
  await page.getByLabel('Workspace path').fill(workspace);
  await page.locator('#run-objective').fill('Read the fixture marker in fixture.txt and report its exact value.');
  const workspaceCreate = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === '/runs', { timeout: 15000 });
  await page.getByRole('button', { name: 'Start objective', exact: true }).click();
  const workspaceCreateResponse = await workspaceCreate;
  if (!workspaceCreateResponse.ok()) throw new Error(`Desktop did not create the workspace run: ${await workspaceCreateResponse.text()}`);
  const workspaceRun = await workspaceCreateResponse.json();
  workspaceRunId = workspaceRun.id;
  runId = workspaceRunId;
  workspaceCallId = await waitForToolIntent('workspace.read_file');
  const reviewPanel = page.getByRole('region', { name: 'Final run review' });
  await expect(reviewPanel).toBeVisible({ timeout: 20000 });
  await expect(page.getByText(`Fixture marker: ${workspaceMarker}`, { exact: true })).toBeVisible({ timeout: 15000 });

  const workspaceEvents = await getRunEvents();
  if (!workspaceEvents.some(event => event.event_type === 'tool.completed' && event.payload.call_id === workspaceCallId)) {
    throw new Error('The workspace read was not durably completed in the run event log.');
  }
  const readResultResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(workspaceRunId)}/tools/${encodeURIComponent(workspaceCallId)}/result`, { headers });
  if (!readResultResponse.ok) throw new Error(`Could not read saved workspace result: ${readResultResponse.status}`);
  const savedReadResultBody = await readResultResponse.json();
  const savedReadResult = typeof savedReadResultBody.result === 'string' ? savedReadResultBody.result : JSON.stringify(savedReadResultBody.result);
  if (!savedReadResult.includes(workspaceMarker)) throw new Error('The saved workspace read result did not contain the fixture marker.');

  await reviewPanel.getByLabel('I reviewed the objective, result, and available evidence', { exact: true }).check();
  await reviewPanel.getByLabel('Final review rationale').fill('The candidate matches the exact marker returned by the saved workspace read.');
  await expect(reviewPanel.getByRole('button', { name: 'Accept and complete run', exact: true })).toBeEnabled({ timeout: 15000 });
  await reviewPanel.getByRole('button', { name: 'Accept and complete run', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Active run completed' })).toBeVisible({ timeout: 15000 });
  const completedResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(workspaceRunId)}`, { headers });
  if (!completedResponse.ok) throw new Error(`Could not confirm completed workspace run: ${completedResponse.status}`);
  const completedRun = await completedResponse.json();
  if (completedRun.state !== 'completed') throw new Error(`Desktop review did not complete the workspace run: ${completedRun.state}`);
  if (workspaceRunId === cancelledBrowserRunId) throw new Error('The follow-up workspace task reused the cancelled browser run ID.');
  const cancelledRunResponse = await fetch(`${connection.base_url}/runs/${encodeURIComponent(cancelledBrowserRunId)}`, { headers });
  if (!cancelledRunResponse.ok) throw new Error(`Could not reconfirm browser run cancellation: ${cancelledRunResponse.status}`);
  const cancelledRun = await cancelledRunResponse.json();
  if (cancelledRun.state !== 'cancelled') throw new Error(`The earlier browser run changed state after the workspace task: ${cancelledRun.state}`);
  const fixtureContentsAfterRun = await readFile(path.join(workspace, 'fixture.txt'), 'utf8');
  if (fixtureContentsAfterRun !== `${workspaceMarker}\n`) throw new Error('The read-only workspace acceptance modified its fixture.');
  if (fakeState.workspaceReadProposals !== 1 || fakeState.workspaceReadFollowups !== 1) throw new Error('The deterministic provider observed an unexpected workspace tool-call sequence.');

  await page.evaluate(() => window.__TAURI_INTERNALS__.invoke('quit_application')).catch(() => {});
  const exitDeadline = Date.now() + 15000;
  while (desktop.exitCode === null && Date.now() < exitDeadline) await new Promise(resolve => setTimeout(resolve, 100));
  if (desktop.exitCode === null) throw new Error('The installed desktop did not stop cleanly after cancellation acceptance.');
  report = {
    passed: true,
    desktop_executable: desktopExecutable,
    model_inference_requested: false,
    installed_microphone_capture: skipMicrophone ? {
      skipped: true,
      reason: 'deferred until final microphone acceptance',
      physical_device_used: false,
      model_inference_requested: false,
    } : {
      passed: microphoneCapturePassed,
      microphone_selection_verified: microphoneSelectionPassed,
      fake_device: true,
      local_wav_attachment_created: true,
      microphone_tracks_ended_after_capture: true,
      submitted_for_transcription: voiceTranscriptionPassed,
      transcription_requests_for_voice_run: voiceTranscriptionRequestCount,
      transcription_payload_verified: fakeState.voiceWavPayloadVerified,
      transcript_artifact_persisted: true,
      transcript_artifact_matches_service_response: true,
      deterministic_transcription_service: true,
      deterministic_provider_response: true,
      model_inference_requested: false,
    },
    provider: 'deterministic loopback OpenAI-compatible fixture',
    provider_model_estimate: {
      passed: ['unavailable', 'estimated'].includes(providerModelEstimate?.status) && providerModelEstimateNoLoad,
      status: providerModelEstimate?.status,
      message: providerModelEstimate?.message,
      cli_invocation: providerModelEstimate?.invocation,
      no_model_load_requested: providerModelEstimateNoLoad,
    },
    user_action: 'cancel browser navigation, submit the approved HTTPBin form, then owner-review the form and workspace results in the native desktop',
    cancel_request_observed: cancelRequestSeen,
    run_id: cancelledBrowserRunId,
    cancelled_browser_run_id: cancelledBrowserRunId,
    browser_call_id: browserCallId,
    final_run_state: finalRun.state,
    saved_browser_result: toolResult,
    browser_proposals: fakeState.browserProposals,
    post_cancel_model_followups: fakeState.browserResultFollowups,
    browser_form_submission: {
      passed: submissionRunResult?.submitted === true,
      run_id: browserSubmissionRunId,
      tool_call_id: browserSubmissionCallId,
      tool_status: submissionRunResult?.status,
      submitted_fields: submissionRunResult?.submitted_fields,
      synthetic_value_echoed: String(submissionRunResult?.content ?? '').includes(browserSubmissionMarker),
      response_untrusted: submissionRunResult?.trust === 'untrusted_web_content',
      deterministic_provider_proposals: fakeState.browserSubmissionProposals,
      deterministic_provider_result_followups: fakeState.browserSubmissionResultFollowups,
      accepted_through_desktop_review: true,
    },
    workspace_task: {
      passed: true,
      run_id: workspaceRunId,
      tool_call_id: workspaceCallId,
      final_run_state: completedRun.state,
      saved_read_contains_fixture_marker: true,
      candidate_matches_fixture_marker: true,
      accepted_through_desktop_review: true,
      workspace_fixture_unchanged: true,
      provider_tool_proposals: fakeState.workspaceReadProposals,
      provider_result_followups: fakeState.workspaceReadFollowups,
    },
    desktop_exit_code: desktop.exitCode,
    profile_root: profile,
  };
  await writeFile(path.join(root, 'report.json'), `${JSON.stringify(report, null, 2)}\n`);
} catch (error) {
  const log = await readFile(engineLog, 'utf8').catch(() => '');
  const tail = log.slice(Math.max(0, log.length - 20000));
  await writeFile(path.join(root, 'desktop-stdout.log'), stdout).catch(() => {});
  await writeFile(path.join(root, 'desktop-stderr.log'), stderr).catch(() => {});
  await writeFile(path.join(root, 'engine-startup.log'), tail).catch(() => {});
  await page?.screenshot({ path: path.join(root, 'failure.png'), fullPage: true, timeout: 5000 }).catch(() => {});
  const providerStatusText = await page?.locator('section[aria-labelledby="provider-setup-title"] [role="status"]').first().innerText().catch(() => null);
  const providerErrorText = await page?.locator('section[aria-labelledby="provider-setup-title"] [role="alert"]').first().innerText().catch(() => null);
  await writeFile(path.join(root, 'report.json'), `${JSON.stringify({
    passed: false,
    error: String(error),
    provider_status: providerStatusText,
    provider_error: providerErrorText,
    run_id: runId,
    cancelled_browser_run_id: cancelledBrowserRunId,
    browser_call_id: browserCallId,
    workspace_run_id: workspaceRunId,
    workspace_call_id: workspaceCallId,
    provider_state: fakeState,
    model_inference_requested: false,
  }, null, 2)}\n`).catch(() => {});
  throw error;
} finally {
  await browser?.close().catch(() => {});
  if (desktop?.exitCode === null && desktop) {
    try { execFileSync('taskkill', ['/PID', String(desktop.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }); } catch {}
  }
  if (server) await new Promise(resolve => server.close(() => resolve()));
  const credentialsClean = await cleanLaunchCredentials();
  if (report) {
    report.launch_credentials_clean = credentialsClean;
    await writeFile(path.join(root, 'report.json'), `${JSON.stringify(report, null, 2)}\n`);
  }
}

if (!report?.passed || !report.launch_credentials_clean) throw new Error('Native browser cancellation acceptance did not finish cleanly.');
console.log(JSON.stringify({ ...report, report: path.join(root, 'report.json') }, null, 2));
