import type { components } from '../generated/api.js';
import { decodeRunEvents, EventStreamDisconnected } from './events.ts';

function reconnectDelay(milliseconds: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const abort = () => { clearTimeout(timer); reject(signal?.reason ?? new DOMException('Aborted', 'AbortError')); };
    const timer = setTimeout(() => { signal?.removeEventListener('abort', abort); resolve(); }, milliseconds);
    signal?.addEventListener('abort', abort, { once: true });
    if (signal?.aborted) abort();
  });
}

export type Run = components['schemas']['RunRecord'];
export type PendingRunControl = NonNullable<Run['pending_controls']>[number];
export type PendingRunClarification = Extract<PendingRunControl, {kind:'clarification'}>;
export type PendingRunApproval = Extract<PendingRunControl, {kind:'approval'}>;
export type PermissionGrant = components['schemas']['PermissionGrant'];
export type RunEvent = components['schemas']['RunEvent'];
export type RunWorkspaceChange = components['schemas']['RunWorkspaceChange'];
export type RunWorkspaceChangesPage = components['schemas']['RunWorkspaceChangesPage'];
export type CreateRun = components['schemas']['CreateRunRequest'];
export type Artifact = components['schemas']['ArtifactRecord'];
export type LocalFileRecord = {id:string;object:'file';bytes:number;created_at:number;expires_at:null;filename:string;purpose:'user_data';status:'processed'};
export type LocalFileList = {object:'list';data:LocalFileRecord[];first_id:string|null;last_id:string|null;has_more:boolean};
export type Memory = components['schemas']['MemoryRecord'];
export type Plan = components['schemas']['PlanRecord'];
export type Candidate = components['schemas']['TaskCandidate'];
export type ReviewDecision = components['schemas']['TaskReviewDecision'];
export type RunReviewDecision = components['schemas']['RunReviewDecision'];
export type ProjectValidation = components['schemas']['ProjectValidationSummary'];
export type RunHistory = components['schemas']['RunHistory'];
export type Schedule = components['schemas']['ScheduleRecord'];
export type TelegramChannelStatus = components['schemas']['TelegramCredentialStatus'];
export type EmailChannelStatus = components['schemas']['EmailCredentialStatus'];
export type NtfyChannelStatus = components['schemas']['NtfyCredentialStatus'];
export type IrcChannelStatus = components['schemas']['IrcCredentialStatus'];
export type WebhookChannelStatus = components['schemas']['WebhookChannelStatus'];
export type LineChannelStatus = components['schemas']['LineChannelStatus'];
export type WebhookCredential = components['schemas']['WebhookCredentialRecord'];
export type WebhookRoute = components['schemas']['WebhookRouteRecord'];
export type WebhookRouteCredential = components['schemas']['WebhookRouteCredentialRecord'];
export type WebhookDelivery = components['schemas']['WebhookDeliveryRecord'];
export type A2ACredential = components['schemas']['A2ACredentialRecord'];
export type A2AListenerSettings = components['schemas']['A2AListenerSettings'];
export type A2AListenerStatus = components['schemas']['A2AListenerStatus'];
export type A2AOutboundPeer = components['schemas']['A2AOutboundPeerRecord'];
export type A2AOutboundTask = components['schemas']['A2AOutboundTaskRecord'];
export type ChannelIdentityBinding = components['schemas']['ChannelIdentityBinding'];
export type CredentialStatus = components['schemas']['LMStudioCredentialStatus'];
export type MCPTool = components['schemas']['MCPToolResponse'];
export type MCPServer = components['schemas']['MCPServerResponse'];
export type MCPConnect = components['schemas']['MCPConnectResponse'];
export type MCPResource = {uri:string;name:string;title:string|null;description:string|null;mime_type:string|null;size:number|null};
export type MCPResourceTemplate = {name:string;title:string|null;uri_template:string;variables:string[];description:string|null;mime_type:string|null};
export type MCPResourceRead = {trust:'untrusted_mcp_output';contents:Array<{uri:string;mime_type:string|null;kind:'text';text:string}|{uri:string;mime_type:string|null;kind:'blob';base64:string}>};
export type MCPResourceNotification = {kind:'resource_updated';uri:string;trust:'untrusted_mcp_output'}|{kind:'tools_list_changed';trust:'untrusted_mcp_output'}|{kind:'resources_list_changed';trust:'untrusted_mcp_output'}|{kind:'prompts_list_changed';trust:'untrusted_mcp_output'}|{kind:'resync_required';trust:'untrusted_mcp_output'};
export type MCPPrompt = {name:string;title:string|null;description:string|null;arguments:Array<{name:string;description:string|null;required:boolean}>};
export type MCPPromptPreview = {trust:'untrusted_mcp_output';description:string|null;messages:Array<{role:'user'|'assistant';content:Record<string,unknown>}>};
export type MCPArgumentCompletions = {trust:'untrusted_mcp_output';values:string[];total:number|null;has_more:boolean|null};
export type MCPReconciliationItem = components['schemas']['MCPReconciliationItem'];
export type WorkspaceWriteReconciliationItem = components['schemas']['WorkspaceWriteReconciliationItem'];
export type PluginDiscovery = components['schemas']['PluginDiscovery'];
export type PluginInstallResult = components['schemas']['PluginInstallResult'];
export type PluginRemovalResult = components['schemas']['PluginRemovalResult'];
export type PluginDataListing = components['schemas']['PluginDataListing'];
export type ProcedureSearchRoot = components['schemas']['ProcedureSearchRoot'];
export type TrustedProjectSkillRoot = components['schemas']['TrustedProjectSkillRoot'];
export type PluginDataRemovalResult = components['schemas']['PluginDataRemovalResult'];
export type SpecialistProfile = components['schemas']['SpecialistProfileResponse'];
export type SpecialistProcedure = components['schemas']['SpecialistProcedureChoice'];
export type ChatSession = components['schemas']['CLIChatSessionRecord'];
export type ChatSessionSummary = components['schemas']['CLIChatSessionSummary'];
export type ChatSessionSearchResult = Pick<ChatSessionSummary, 'model'|'title'> & {
  session_id: string;
  lineage_root: string;
  snippet: string;
  role: string|null;
};
export type ChatSessionSettings = components['schemas']['CLIChatSessionSettings'];
export type SessionProtocolMessage = components['schemas']['HermesSessionProtocolMessage'];
export type SessionHistoryMessage = components['schemas']['HermesSessionMessageRecord'];
export type SystemResourceSnapshot = components['schemas']['SystemResourceSnapshot'];
export type ModelResourceEstimate = components['schemas']['ModelResourceEstimateResponse'];

export class EngineRequestError extends Error {
  readonly status: number;
  readonly technicalMessage: string;
  constructor(status: number, message: string) {
    super(/^Engine request failed/.test(message) ? engineStatusMessage(status) : message);
    this.name = 'EngineRequestError';
    this.status = status;
    this.technicalMessage = message;
  }
}

function engineStatusMessage(status: number): string {
  if (status === 401 || status === 403) return 'X.A.A. could not authenticate with its local engine. Restart the desktop app and reconnect.';
  if (status === 404) return 'That item is no longer available. Refresh the list and try again.';
  if (status === 408 || status === 504) return 'The local engine took too long to respond. Check its status and try again.';
  if (status === 409) return 'The saved state changed before this action completed. Refresh it and review the latest version.';
  if (status === 413) return 'The request or attachment is too large. Reduce it and try again.';
  if (status === 422) return 'The engine could not accept this request. Check the fields and permissions, then try again.';
  if (status === 429) return 'The local engine is busy or a run limit was reached. Wait for the active task to finish, then try again.';
  if (status === 502 || status === 503) return 'The local engine is unavailable. Check that it is running, then try again.';
  if (status >= 500) return 'The local engine encountered an error. Check its log for details, then try again.';
  return 'The engine could not complete this request. Review the current state and try again.';
}

export class EngineClient {
  #token: string;
  #base: URL;
  #fetch: typeof fetch;

  systemResources(): Promise<SystemResourceSnapshot> { return this.#request('/system/resources'); }

  constructor(baseUrl: string, token: string, fetcher: typeof fetch = fetch) {
    const base = new URL(baseUrl);
    if (base.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname) || base.username || base.password) {
      throw new Error('The engine address must be an HTTP loopback address.');
    }
    if (token.length < 32) throw new Error('Engine authentication token is missing or too short.');
    this.#base = base;
    this.#token = token;
    this.#fetch = (input, init) => fetcher(input, init);
  }

  async #request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set('Authorization', `Bearer ${this.#token}`);
    if (init.body) headers.set('Content-Type', 'application/json');
    let response: Response;
    try {
      response = await this.#fetch(new URL(path, this.#base), { ...init, headers, redirect: 'error' });
    } catch (failure) {
      if (init.signal?.aborted || (failure instanceof Error && failure.name === 'AbortError')) throw failure;
      throw new Error('X.A.A. could not reach its local engine. Check that the desktop app is running, then try again.');
    }
    if (!response.ok) {
      let message = `Engine request failed (${response.status}).`;
      if (response.status === 422 && path === '/runs' && typeof init.body === 'string') {
        try {
          const input = JSON.parse(init.body) as Record<string, unknown>;
          if (input.transcription_provider === 'windows_offline' && typeof input.audio === 'string') {
            const payload = await response.clone().json() as {detail?: unknown};
            if (typeof payload.detail === 'string' &&
                payload.detail.startsWith('Windows recognized this audio with low confidence.') &&
                payload.detail.length <= 512) {
              message = payload.detail;
            }
          }
        } catch {}
      }
      throw new EngineRequestError(response.status, message);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  createRun(input: CreateRun, signal?: AbortSignal): Promise<Run> {
    return this.#request('/runs', { method: 'POST', body: JSON.stringify({ ...input, owner_interaction_available: true }), ...(signal ? { signal } : {}) });
  }

  chatSessions(): Promise<ChatSessionSummary[]> { return this.#request('/chat/sessions'); }
  searchChatSessions(query: string, limit = 20): Promise<{results:ChatSessionSearchResult[]}> {
    const params = new URLSearchParams({q:query,limit:String(limit)});
    return this.#request(`/api/sessions/search?${params.toString()}`);
  }
  chatSession(sessionId: string, includeCompacted = false): Promise<ChatSession> {
    return this.#request(`/chat/sessions/${encodeURIComponent(sessionId)}${includeCompacted ? '?include_compacted=true' : ''}`);
  }
  chatSessionHistory(sessionId: string, limit: number, offset: number): Promise<{
    data: Array<ChatSession['messages'][number] & SessionHistoryMessage>;
    pagination: { returned: number };
  }> {
    const query = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
      order: 'latest',
      include_compacted: 'true',
      include_client_metadata: 'true',
      include_protocol: 'true',
    });
    return this.#request(`/api/sessions/${encodeURIComponent(sessionId)}/messages?${query}`);
  }
  async #sessionMutationIdentity(encodedId: string): Promise<{
    runtime_revision: number;
    runtime_generation: string | null;
  }> {
    const snapshot = await this.#request<{
      exists: boolean;
      runtime_revision: number;
      runtime_generation: string | null;
    }>(`/api/sessions/${encodedId}/mutation-snapshot`);
    if (!snapshot.exists) throw new EngineRequestError(404, 'That conversation no longer exists. Refresh the list and try again.');
    return snapshot;
  }
  async renameChatSession(sessionId: string, title: string): Promise<ChatSession> {
    const encodedId = encodeURIComponent(sessionId);
    const snapshot = await this.#sessionMutationIdentity(encodedId);
    await this.#request(`/api/sessions/${encodedId}`, {
      method:'PATCH',
      body:JSON.stringify({
        request_id:crypto.randomUUID(),
        expected_revision:snapshot.runtime_revision,
        ...(snapshot.runtime_generation ? {expected_generation:snapshot.runtime_generation} : {}),
        title,
      }),
    });
    return this.chatSession(sessionId,true);
  }
  async resetChatSession(sessionId: string): Promise<string> {
    const encodedId = encodeURIComponent(sessionId);
    const snapshot = await this.#sessionMutationIdentity(encodedId);
    const result = await this.#request<{
      session: { session_id: string };
      replayed: boolean;
    }>(`/api/sessions/${encodedId}/reset`, {
      method:'POST',
      body:JSON.stringify({
        request_id:crypto.randomUUID(),
        expected_revision:snapshot.runtime_revision,
        ...(snapshot.runtime_generation ? {expected_generation:snapshot.runtime_generation} : {}),
      }),
    });
    return result.session.session_id;
  }
  async forkChatSession(sessionId: string): Promise<string> {
    const encodedId = encodeURIComponent(sessionId);
    const snapshot = await this.#sessionMutationIdentity(encodedId);
    const result = await this.#request<{
      session: { session_id: string };
      replayed?: boolean;
    }>(`/api/sessions/${encodedId}/fork`, {
      method:'POST',
      body:JSON.stringify({
        request_id:crypto.randomUUID(),
        expected_revision:snapshot.runtime_revision,
        ...(snapshot.runtime_generation ? {expected_generation:snapshot.runtime_generation} : {}),
      }),
    });
    return result.session.session_id;
  }
  openChatSession(sessionId: string, settings: ChatSessionSettings): Promise<ChatSession> {
    return this.#request(`/chat/sessions/${encodeURIComponent(sessionId)}`, {method:'POST',body:JSON.stringify(settings)});
  }
  appendChatTurn(sessionId: string, input: components['schemas']['CLIChatTurnRequest']): Promise<ChatSession> {
    return this.#request(`/chat/sessions/${encodeURIComponent(sessionId)}/turn`, {method:'POST',body:JSON.stringify(input)});
  }
  async deleteChatSession(sessionId: string): Promise<void> {
    const encodedId = encodeURIComponent(sessionId);
    const snapshot = await this.#sessionMutationIdentity(encodedId);
    await this.#request(`/api/sessions/${encodedId}`, {
      method:'DELETE',
      body:JSON.stringify({
        request_id:crypto.randomUUID(),
        expected_revision:snapshot.runtime_revision,
        ...(snapshot.runtime_generation ? {expected_generation:snapshot.runtime_generation} : {}),
      }),
    });
  }

  usage(id: string, signal?: AbortSignal): Promise<components['schemas']['UsageReport']> {
    return this.#request(`/runs/${encodeURIComponent(id)}/usage`, {signal});
  }

  models(): Promise<components['schemas']['ModelInfo'][]> { return this.#request('/models'); }
  loadModel(model:string,context_length?:number):Promise<{instance_id:string;status:'loaded'}>{
    return this.#request('/models/load',{method:'POST',body:JSON.stringify({model,...(context_length===undefined?{}:{context_length})})});
  }
  estimateModelResources(model:string,context_length?:number):Promise<ModelResourceEstimate>{
    return this.#request('/providers/lm-studio/model-estimate',{method:'POST',body:JSON.stringify({model,...(context_length===undefined?{}:{context_length})})});
  }
  unloadModel(instance_id:string):Promise<{instance_id:string;status:'unloaded'}>{
    return this.#request('/models/unload',{method:'POST',body:JSON.stringify({instance_id})});
  }
  createBackup(): Promise<{path:string;status:'verified'}> { return this.#request('/backups',{method:'POST'}); }
  restoreBackup(bundlePath:string,destinationParent:string):Promise<{data_root:string;database:string;status:'verified'}>{return this.#request('/backups/restore',{method:'POST',body:JSON.stringify({bundle_path:bundlePath,destination_parent:destinationParent})});}
  braveSearchStatus(): Promise<CredentialStatus> { return this.#request('/providers/brave-search/credential'); }
  setBraveSearchKey(token:string): Promise<CredentialStatus> { return this.#request('/providers/brave-search/credential',{method:'PUT',body:JSON.stringify({token})}); }
  clearBraveSearchKey(): Promise<CredentialStatus> { return this.#request('/providers/brave-search/credential',{method:'DELETE'}); }
  diagnoseBraveSearch(): Promise<{reachable:boolean;result_count:number}> { return this.#request('/providers/brave-search/diagnostics',{method:'POST'}); }

  mcpServers(): Promise<MCPServer[]> { return this.#request('/mcp/servers'); }
  async mcpReconciliations(runId:string):Promise<MCPReconciliationItem[]>{const items=await this.#request<unknown>(`/runs/${encodeURIComponent(runId)}/mcp-reconciliations`);if(!Array.isArray(items))throw new Error('MCP reconciliation response was invalid.');return items as MCPReconciliationItem[];}
  async reconcileMcpEffect(runId:string,callId:string,resolution:'applied'|'not_applied'):Promise<MCPReconciliationItem[]>{const items=await this.#request<unknown>(`/runs/${encodeURIComponent(runId)}/tools/${encodeURIComponent(callId)}/mcp-reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_external_effect_reviewed:true})});if(!Array.isArray(items))throw new Error('MCP reconciliation response was invalid.');return items as MCPReconciliationItem[];}
  async workspaceWriteReconciliations(runId:string):Promise<WorkspaceWriteReconciliationItem[]>{const items=await this.#request<unknown>(`/runs/${encodeURIComponent(runId)}/workspace-write-reconciliations`);if(!Array.isArray(items))throw new Error('Workspace write reconciliation response was invalid.');return items as WorkspaceWriteReconciliationItem[];}
  async reconcileWorkspaceWriteNotApplied(runId:string,callId:string):Promise<WorkspaceWriteReconciliationItem[]>{const items=await this.#request<unknown>(`/runs/${encodeURIComponent(runId)}/tools/${encodeURIComponent(callId)}/workspace-write-reconcile`,{method:'POST',body:JSON.stringify({confirmed_workspace_inspected:true})});if(!Array.isArray(items))throw new Error('Workspace write reconciliation response was invalid.');return items as WorkspaceWriteReconciliationItem[];}
  createMCPServer(input:{name:string;transport:'stdio'|'streamable_http';protocol_mode:'auto'|'legacy';trust_environment:boolean;network_isolation:boolean;memory_limit_mb:number|null;cpu_limit_percent:number|null;endpoint:string|null;command:string;args:string[];cwd:string|null;roots:string[];secret_env:string[]}):Promise<MCPServer>{return this.#request('/mcp/servers',{method:'POST',body:JSON.stringify(input)});}
  setMCPServerProcessLimits(serverId:string,limits:{memory_limit_mb:number|null;cpu_limit_percent:number|null}):Promise<{memory_limit_mb:number|null;cpu_limit_percent:number|null}>{return this.#request(`/mcp/servers/${encodeURIComponent(serverId)}/resource-limits`,{method:'PUT',body:JSON.stringify(limits)});}
  deleteMCPServer(id:string):Promise<void>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}`,{method:'DELETE'});}
  connectMCPServer(id:string):Promise<MCPConnect>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/connect`,{method:'POST'});}
  disconnectMCPServer(id:string):Promise<{state:string}>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/disconnect`,{method:'POST'});}
  async listMCPResources(id:string):Promise<MCPResource[]>{const result=await this.#request<{resources:unknown}>(`/mcp/servers/${encodeURIComponent(id)}/resources`,{method:'POST'});if(!Array.isArray(result.resources))throw new Error('MCP resource listing response was invalid.');return result.resources as MCPResource[];}
  async listMCPResourceTemplates(id:string):Promise<MCPResourceTemplate[]>{const result=await this.#request<{resource_templates:unknown}>(`/mcp/servers/${encodeURIComponent(id)}/resource-templates`,{method:'POST'});if(!Array.isArray(result.resource_templates))throw new Error('MCP resource template listing response was invalid.');return result.resource_templates as MCPResourceTemplate[];}
  readMCPResourceTemplate(id:string,name:string,arguments_:Record<string,string>):Promise<MCPResourceRead>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/resource-templates/read`,{method:'POST',body:JSON.stringify({name,arguments:arguments_})});}
  readMCPResource(id:string,uri:string):Promise<MCPResourceRead>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/resources/read`,{method:'POST',body:JSON.stringify({uri})});}
  setMCPResourceSubscription(id:string,uri:string,subscribe:boolean):Promise<{uri:string;subscribed:boolean;trust:'untrusted_mcp_output'}>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/resources/subscription`,{method:'POST',body:JSON.stringify({uri,subscribe})});}
  async mcpResourceNotifications(id:string):Promise<MCPResourceNotification[]>{const result=await this.#request<{notifications:unknown}>(`/mcp/servers/${encodeURIComponent(id)}/resources/notifications`,{method:'POST'});if(!Array.isArray(result.notifications))throw new Error('MCP resource notification response was invalid.');return result.notifications as MCPResourceNotification[];}
  async listMCPPrompts(id:string):Promise<MCPPrompt[]>{const result=await this.#request<{prompts:unknown}>(`/mcp/servers/${encodeURIComponent(id)}/prompts`,{method:'POST'});if(!Array.isArray(result.prompts))throw new Error('MCP prompt listing response was invalid.');return result.prompts as MCPPrompt[];}
  previewMCPPrompt(id:string,name:string,arguments_:Record<string,string>):Promise<MCPPromptPreview>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/prompts/preview`,{method:'POST',body:JSON.stringify({name,arguments:arguments_})});}
  completeMCPArgument(id:string,kind:'prompt'|'resource_template',name:string,argumentName:string,value:string,contextArguments:Record<string,string>):Promise<MCPArgumentCompletions>{return this.#request(`/mcp/servers/${encodeURIComponent(id)}/completions`,{method:'POST',body:JSON.stringify({kind,name,argument_name:argumentName,value,context_arguments:contextArguments})});}
  setMCPToolPermission(serverId:string,tool:MCPTool,permission:MCPTool['permission']):Promise<MCPTool>{return this.#request(`/mcp/servers/${encodeURIComponent(serverId)}/tools/${encodeURIComponent(tool.name)}/permission`,{method:'PUT',body:JSON.stringify({permission,schema_sha256:tool.schema_sha256})});}
  setMCPSecret(serverId:string,name:string,value:string):Promise<{configured:boolean}>{return this.#request(`/mcp/servers/${encodeURIComponent(serverId)}/secrets/${encodeURIComponent(name)}`,{method:'PUT',body:JSON.stringify({value})});}
  clearMCPSecret(serverId:string,name:string):Promise<void>{return this.#request(`/mcp/servers/${encodeURIComponent(serverId)}/secrets/${encodeURIComponent(name)}`,{method:'DELETE'});}
  clearMCPOAuth(serverId:string):Promise<void>{return this.#request(`/mcp/servers/${encodeURIComponent(serverId)}/oauth`,{method:'DELETE'});}
  discoverAgentPlugins(root:string):Promise<PluginDiscovery>{return this.#request('/extensions/packages/discover',{method:'POST',body:JSON.stringify({root})});}
  listExternalSkillRoots():Promise<ProcedureSearchRoot[]>{return this.#request('/extensions/skill-roots');}
  addExternalSkillRoot(root_path:string):Promise<ProcedureSearchRoot>{return this.#request('/extensions/skill-roots',{method:'POST',body:JSON.stringify({root_path})});}
  listTrustedProjectSkillRoots():Promise<TrustedProjectSkillRoot[]>{return this.#request('/extensions/trusted-project-skill-roots');}
  trustProjectSkillRoot(workspace_root:string):Promise<TrustedProjectSkillRoot>{return this.#request('/extensions/trusted-project-skill-roots',{method:'POST',body:JSON.stringify({workspace_root})});}
  removeTrustedProjectSkillRoot(root_id:string):Promise<void>{return this.#request(`/extensions/trusted-project-skill-roots/${encodeURIComponent(root_id)}`,{method:'DELETE'});}
  scanTrustedProjectSkillRoot(root_id:string):Promise<PluginDiscovery>{return this.#request(`/extensions/trusted-project-skill-roots/${encodeURIComponent(root_id)}/scan`,{method:'POST'});}
  scanExternalSkillRoot(rootId:string):Promise<PluginDiscovery>{return this.#request(`/extensions/skill-roots/${encodeURIComponent(rootId)}/scan`,{method:'POST'});}
  removeExternalSkillRoot(rootId:string):Promise<void>{return this.#request(`/extensions/skill-roots/${encodeURIComponent(rootId)}`,{method:'DELETE'});}
  getSkillCreateDirectory():Promise<ProcedureSearchRoot|null>{return this.#request('/extensions/skill-create-directory');}
  setSkillCreateDirectory(root_path:string):Promise<ProcedureSearchRoot>{return this.#request('/extensions/skill-create-directory',{method:'PUT',body:JSON.stringify({root_path})});}
  removeSkillCreateDirectory():Promise<void>{return this.#request('/extensions/skill-create-directory',{method:'DELETE'});}
  listInstalledAgentPlugins():Promise<PluginDiscovery>{return this.#request('/extensions/packages/installed',{method:'GET'});}
  installAgentPluginArchive(archive_path:string):Promise<PluginInstallResult>{return this.#request('/extensions/packages/install',{method:'POST',body:JSON.stringify({archive_path})});}
  removeInstalledAgentPlugin(package_name:string):Promise<PluginRemovalResult>{return this.#request('/extensions/packages/remove',{method:'POST',body:JSON.stringify({package_name})});}
  listAgentPluginData():Promise<PluginDataListing>{return this.#request('/extensions/packages/data',{method:'GET'});}
  removeAgentPluginData(package_name:string):Promise<PluginDataRemovalResult>{return this.#request('/extensions/packages/data/remove',{method:'POST',body:JSON.stringify({package_name})});}
  importAgentPluginSkill(input:{root:string;package_name:string;skill_name:string;expected_source_path:string;expected_source_sha256:string}):Promise<components['schemas']['SkillSummary']>{return this.#request('/extensions/packages/import-skill',{method:'POST',body:JSON.stringify(input)});}
  importAgentPluginMCPServer(input:{root:string;package_name:string;server_name:string}):Promise<{id:string;name:string;transport:'stdio';state:'disconnected';secret_env:string[]}>{return this.#request('/extensions/packages/import-mcp-server',{method:'POST',body:JSON.stringify(input)});}
  async exportSkillPackage(id:string,version:number):Promise<Blob>{
    const path=`/skills/${encodeURIComponent(id)}/versions/${version}/export`;
    const response=await this.#fetch(new URL(path,this.#base),{headers:{Authorization:`Bearer ${this.#token}`},redirect:'error'});
    if(!response.ok)throw new EngineRequestError(response.status,`Engine request failed (${response.status}).`);
    if(!response.headers.get('content-type')?.startsWith('application/zip'))throw new Error('Engine returned an invalid procedure package.');
    return response.blob();
  }

  lmStudioConfig(): Promise<components['schemas']['LMStudioConfigRecord']> {
    return this.#request('/providers/lm-studio/config');
  }

  setLMStudioEndpoint(endpoint: string): Promise<components['schemas']['LMStudioConfigRecord']> {
    return this.#request('/providers/lm-studio/config', {method:'PUT',body:JSON.stringify({endpoint})});
  }

  lmStudioCredentialStatus(): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/lm-studio/credential');
  }

  setLMStudioCredential(token: string): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/lm-studio/credential', {method:'PUT',body:JSON.stringify({token})});
  }

  clearLMStudioCredential(): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/lm-studio/credential', {method:'DELETE'});
  }

  selectLMStudioModel(model: string | null): Promise<{model:string|null}> {
    return this.#request('/providers/lm-studio/selection', {method:'PUT',body:JSON.stringify({model})});
  }

  compatibleProviderConfig(): Promise<components['schemas']['CompatibleProviderConfigRecord']> {
    return this.#request('/providers/openai-compatible/config');
  }

  setCompatibleProviderEndpoint(endpoint: string): Promise<components['schemas']['CompatibleProviderConfigRecord']> {
    return this.#request('/providers/openai-compatible/config', {method:'PUT',body:JSON.stringify({endpoint})});
  }

  compatibleProviderCredentialStatus(): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/openai-compatible/credential');
  }

  setCompatibleProviderCredential(token: string): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/openai-compatible/credential', {method:'PUT',body:JSON.stringify({token})});
  }

  diagnoseCompatibleProviderCredential(): Promise<components['schemas']['CompatibleProviderCredentialDiagnostic']> {
    return this.#request('/providers/openai-compatible/credential/diagnostics', {method:'POST'});
  }

  clearCompatibleProviderCredential(): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request('/providers/openai-compatible/credential', {method:'DELETE'});
  }

  selectCompatibleProviderModel(model: string | null): Promise<{model:string|null}> {
    return this.#request('/providers/openai-compatible/selection', {method:'PUT',body:JSON.stringify({model})});
  }

  createCompatibleProviderProfile(id: string, endpoint: string): Promise<components['schemas']['CompatibleProviderProfileRecord']> {
    return this.#request('/providers/openai-compatible/profiles', {method:'POST',body:JSON.stringify({id,endpoint})});
  }

  compatibleProviderProfiles(): Promise<components['schemas']['CompatibleProviderProfileRecord'][]> {
    return this.#request('/providers/openai-compatible/profiles');
  }

  setCompatibleProviderProfileCredential(id: string, token: string): Promise<components['schemas']['LMStudioCredentialStatus']> {
    return this.#request(`/providers/openai-compatible/profiles/${encodeURIComponent(id)}/credential`, {method:'PUT',body:JSON.stringify({token})});
  }

  diagnoseCompatibleProviderProfileCredential(id: string): Promise<components['schemas']['CompatibleProviderCredentialDiagnostic']> {
    return this.#request(`/providers/openai-compatible/profiles/${encodeURIComponent(id)}/credential/diagnostics`, {method:'POST'});
  }

  deleteCompatibleProviderProfile(id: string): Promise<components['schemas']['CompatibleProviderProfileDeleteRecord']> {
    return this.#request(`/providers/openai-compatible/profiles/${encodeURIComponent(id)}`, {method:'DELETE'});
  }

  selectCompatibleProviderProfileModel(id: string, model: string | null): Promise<{model:string|null}> {
    return this.#request(`/providers/openai-compatible/profiles/${encodeURIComponent(id)}/selection`, {method:'PUT',body:JSON.stringify({model})});
  }

  diagnoseProviderModel(model: string): Promise<{model:string;tool_round_trip_verified:boolean}> {
    return this.#request('/providers/diagnostics', {method:'POST',body:JSON.stringify({model})});
  }

  providers(): Promise<{id:string;status:string;error?:string}[]> { return this.#request('/providers'); }

  specialistProfiles(): Promise<SpecialistProfile[]> { return this.#request('/specialists/profiles'); }

  specialistProcedures(): Promise<SpecialistProcedure[]> { return this.#request('/specialists/procedures'); }

  setSpecialistProcedure(
    role: string,
    skill_id: string | null,
    python_environment_digest?: string | null,
    npm_environment_digest?: string | null,
  ): Promise<SpecialistProfile> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/procedure`, {
      method: 'PUT', body: JSON.stringify({skill_id, python_environment_digest, npm_environment_digest}),
    });
  }

  setSpecialistRoute(role: string, model_route: string | null): Promise<SpecialistProfile> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/route`, {
      method: 'PUT', body: JSON.stringify({model_route}),
    });
  }

  setSpecialistInstructions(role: string, system_instructions: string): Promise<SpecialistProfile> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/instructions`, {
      method: 'PUT', body: JSON.stringify({system_instructions}),
    });
  }

  setSpecialistIdentity(role: string, display_name: string): Promise<SpecialistProfile> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/identity`, {
      method: 'PUT', body: JSON.stringify({display_name}),
    });
  }

  specialistMemory(role: string): Promise<Memory[]> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/memory`);
  }

  saveSpecialistMemory(role: string, content: string): Promise<Memory> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/memory`, {
      method: 'POST', body: JSON.stringify({content}),
    });
  }

  deleteSpecialistMemory(role: string, id: string): Promise<void> {
    return this.#request(`/specialists/profiles/${encodeURIComponent(role)}/memory/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  }

  executionDistributions(signal?: AbortSignal): Promise<components['schemas']['DistributionInventory']> {
    return this.#request('/execution/distributions', {signal});
  }

  executionReadiness(distribution: string, signal?: AbortSignal, backend: 'wsl-bubblewrap-v1'|'windows-appcontainer-v1'|'docker-local-v1'|'ssh-wsl-bubblewrap-v1'='wsl-bubblewrap-v1', imageReference?: string, sshIdentityFile?: string): Promise<components['schemas']['ReadinessResult']> {
    return this.#request('/execution/readiness', {method:'POST',body:JSON.stringify({backend,distribution,...(imageReference?{image_reference:imageReference}:{}),...(sshIdentityFile?{ssh_identity_file:sshIdentityFile}:{})}),signal});
  }

  schedules(): Promise<Schedule[]> { return this.#request('/schedules'); }

  createSchedule(input: components['schemas']['CreateScheduleRequest'], idempotencyKey?: string): Promise<Schedule> {
    return this.#request('/schedules', {method:'POST',body:JSON.stringify(input), ...(idempotencyKey?{headers:{'Idempotency-Key':idempotencyKey}}:{})});
  }

  setScheduleEnabled(id: string, enabled: boolean): Promise<Schedule> {
    return this.#request(`/schedules/${encodeURIComponent(id)}/enabled`, {method:'PUT',body:JSON.stringify({enabled})});
  }

  setScheduleDeliveryDestinations(id: string, input: components['schemas']['ScheduleDeliveryDestinationsRequest']): Promise<Schedule> {
    return this.#request(`/schedules/${encodeURIComponent(id)}/delivery`, {method:'PUT',body:JSON.stringify(input)});
  }

  reconcileScheduleDelivery(scheduleId:string,executionId:string,resolution:'delivered'|'retry'): Promise<Schedule> {
    return this.#request(`/schedules/${encodeURIComponent(scheduleId)}/executions/${encodeURIComponent(executionId)}/delivery/reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_destination_checked:true})});
  }

  telegramStatus(): Promise<TelegramChannelStatus> { return this.#request('/channels/telegram'); }

  reconcileTelegramDelivery(updateId:number,resolution:'delivered'|'retry'): Promise<TelegramChannelStatus> {
    return this.#request(`/channels/telegram/deliveries/${updateId}/reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_destination_checked:true})});
  }

  setTelegramToken(token: string): Promise<TelegramChannelStatus> {
    return this.#request('/channels/telegram/credential',{method:'PUT',body:JSON.stringify({token})});
  }

  clearTelegramToken(): Promise<TelegramChannelStatus> {
    return this.#request('/channels/telegram/credential',{method:'DELETE'});
  }

  telegramPairing(): Promise<components['schemas']['TelegramPairingCode']> {
    return this.#request('/channels/telegram/pairing',{method:'POST',body:JSON.stringify({})});
  }

  setTelegramAllowedGroups(allowed_group_ids: string[]): Promise<TelegramChannelStatus> {
    return this.#request('/channels/telegram/groups',{method:'PUT',body:JSON.stringify({allowed_group_ids})});
  }

  telegramLinkedUsers(): Promise<components['schemas']['TelegramLinkedUsersRecord']> {
    return this.#request('/channels/telegram/linked-users');
  }

  async channelIdentityBindings(): Promise<ChannelIdentityBinding[]> {
    const value=await this.#request<unknown>('/channels/identity-bindings');
    if(!Array.isArray(value)||value.some(item=>{
      if(typeof item!=='object'||item===null)return true;
      const binding=item as Record<string,unknown>;
      return typeof binding.id!=='string'||typeof binding.channel!=='string'||typeof binding.account_id!=='string'||typeof binding.external_identity!=='string'||typeof binding.session_id!=='string'||typeof binding.session_channel!=='string'||typeof binding.authorized!=='boolean'||!(binding.identity_link_id===null||typeof binding.identity_link_id==='string')||!(binding.title===null||typeof binding.title==='string')||!(binding.link_created_at===null||typeof binding.link_created_at==='string');
    }))throw new Error('The engine returned an invalid channel identity list.');
    return value as ChannelIdentityBinding[];
  }

  createChannelIdentityLink(bindingIds: [string,string], sharedHistoryBindingId: string): Promise<components['schemas']['ChannelIdentityLinkRecord']> {
    return this.#request('/channels/identity-links',{method:'POST',body:JSON.stringify({binding_ids:bindingIds,shared_history_binding_id:sharedHistoryBindingId})});
  }

  addChannelIdentityLinkMember(linkId: string, bindingId: string): Promise<components['schemas']['ChannelIdentityLinkMemberResponse']> {
    return this.#request(`/channels/identity-links/${encodeURIComponent(linkId)}/members`,{method:'POST',body:JSON.stringify({binding_id:bindingId,confirmed:true})});
  }

  mergeChannelIdentityLinks(targetLinkId: string, sourceLinkId: string): Promise<components['schemas']['MergeChannelIdentityLinksResponse']> {
    return this.#request(`/channels/identity-links/${encodeURIComponent(targetLinkId)}/merge`,{method:'POST',body:JSON.stringify({source_link_id:sourceLinkId,confirmed:true})});
  }

  revokeChannelIdentityLink(linkId: string): Promise<components['schemas']['RevokeChannelIdentityLinkResponse']> {
    return this.#request(`/channels/identity-links/${encodeURIComponent(linkId)}`,{method:'DELETE',body:JSON.stringify({confirmed:true})});
  }

  revokeTelegramLinks(): Promise<components['schemas']['TelegramLinkRevocation']> {
    return this.#request('/channels/telegram/links',{method:'DELETE'});
  }

  emailStatus(): Promise<EmailChannelStatus> { return this.#request('/channels/email'); }

  webhookStatus(): Promise<WebhookChannelStatus> { return this.#request('/channels/webhook'); }

  lineStatus(): Promise<LineChannelStatus> { return this.#request('/channels/line'); }

  reconcileLineReply(eventKey:string): Promise<LineChannelStatus> {
    return this.#request(`/channels/line/replies/${encodeURIComponent(eventKey)}/reconcile`,{method:'POST',body:JSON.stringify({confirmed_delivered:true})});
  }

  setLineChannel(input:components['schemas']['LineChannelConfig']): Promise<LineChannelStatus> {
    return this.#request('/channels/line',{method:'PUT',body:JSON.stringify(input)});
  }

  clearLineChannel(): Promise<LineChannelStatus> {
    return this.#request('/channels/line',{method:'DELETE'});
  }

  webhookRoutes(): Promise<WebhookRoute[]> { return this.#request('/channels/webhook/routes'); }

  createWebhookRoute(input:components['schemas']['WebhookRouteCreate']): Promise<WebhookRouteCredential> {
    return this.#request('/channels/webhook/routes',{method:'POST',body:JSON.stringify(input)});
  }

  rotateWebhookRouteCredential(routeId:string): Promise<WebhookRouteCredential> {
    return this.#request(`/channels/webhook/routes/${encodeURIComponent(routeId)}/credential`,{method:'POST'});
  }

  deleteWebhookRoute(routeId:string): Promise<void> {
    return this.#request(`/channels/webhook/routes/${encodeURIComponent(routeId)}`,{method:'DELETE'});
  }

  webhookDelivery(runId:string): Promise<WebhookDelivery> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/webhook-delivery`);
  }

  reconcileWebhookDelivery(runId:string,resolution:'confirmed_delivered'|'confirmed_not_delivered'): Promise<WebhookDelivery> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/webhook-delivery/reconcile`,{method:'POST',body:JSON.stringify({resolution})});
  }

  a2aStatus(): Promise<{configured:boolean}> { return this.#request('/channels/a2a'); }

  a2aListenerStatus(): Promise<A2AListenerStatus> { return this.#request('/channels/a2a/listener'); }

  createA2ACredential(): Promise<A2ACredential> {
    return this.#request('/channels/a2a/credential',{method:'POST',body:JSON.stringify({})});
  }

  clearA2ACredential(): Promise<void> {
    return this.#request('/channels/a2a/credential',{method:'DELETE'});
  }

  updateA2AListener(input:A2AListenerSettings): Promise<A2AListenerStatus> {
    return this.#request('/channels/a2a/listener',{method:'PUT',body:JSON.stringify(input)});
  }

  a2aOutboundPeers(): Promise<A2AOutboundPeer[]> { return this.#request('/channels/a2a/peers'); }

  createA2AOutboundPeer(input:components['schemas']['A2AOutboundPeerCreate']): Promise<A2AOutboundPeer> {
    return this.#request('/channels/a2a/peers',{method:'POST',body:JSON.stringify(input)});
  }

  setA2AOutboundPeerCredential(peerId:string,bearerToken:string): Promise<A2AOutboundPeer> {
    return this.#request(`/channels/a2a/peers/${encodeURIComponent(peerId)}/credential`,{method:'PUT',body:JSON.stringify({bearer_token:bearerToken})});
  }

  clearA2AOutboundPeerCredential(peerId:string): Promise<void> {
    return this.#request(`/channels/a2a/peers/${encodeURIComponent(peerId)}/credential`,{method:'DELETE'});
  }

  deleteA2AOutboundPeer(peerId:string): Promise<void> {
    return this.#request(`/channels/a2a/peers/${encodeURIComponent(peerId)}`,{method:'DELETE'});
  }

  sendA2AOutboundTask(peerId:string,text:string,idempotencyKey:string,imageDataUrl?:string,documentDataUrl?:string,documentFilename?:string,audioDataUrl?:string,audioFilename?:string): Promise<A2AOutboundTask> {
    return this.#request(`/channels/a2a/peers/${encodeURIComponent(peerId)}/tasks`,{method:'POST',body:JSON.stringify({text,idempotency_key:idempotencyKey,...(imageDataUrl?{image_data_url:imageDataUrl}:{}),...(documentDataUrl?{document_data_url:documentDataUrl,document_filename:documentFilename}:{}),...(audioDataUrl?{audio_data_url:audioDataUrl,audio_filename:audioFilename}:{})})});
  }

  a2aOutboundTasks(peerId?:string): Promise<A2AOutboundTask[]> {
    const query=peerId?`?peer_id=${encodeURIComponent(peerId)}`:'';
    return this.#request(`/channels/a2a/outbound-tasks${query}`);
  }

  refreshA2AOutboundTask(taskId:string): Promise<A2AOutboundTask> {
    return this.#request(`/channels/a2a/outbound-tasks/${encodeURIComponent(taskId)}`);
  }

  cancelA2AOutboundTask(taskId:string): Promise<A2AOutboundTask> {
    return this.#request(`/channels/a2a/outbound-tasks/${encodeURIComponent(taskId)}/cancel`,{method:'POST'});
  }

  createWebhookCredential(): Promise<WebhookCredential> {
    return this.#request('/channels/webhook/credential',{method:'POST',body:JSON.stringify({})});
  }

  clearWebhookCredential(): Promise<WebhookChannelStatus> {
    return this.#request('/channels/webhook/credential',{method:'DELETE'});
  }

  reconcileEmailDelivery(uidValidity:string,uid:string,resolution:'delivered'|'retry'): Promise<EmailChannelStatus> {
    return this.#request(`/channels/email/deliveries/${encodeURIComponent(uidValidity)}/${encodeURIComponent(uid)}/reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_destination_checked:true})});
  }

  setEmailAccount(input: components['schemas']['EmailCredentialRequest']): Promise<EmailChannelStatus> {
    return this.#request('/channels/email/credential',{method:'PUT',body:JSON.stringify(input)});
  }

  clearEmailAccount(): Promise<EmailChannelStatus> {
    return this.#request('/channels/email/credential',{method:'DELETE'});
  }

  ntfyStatus(): Promise<NtfyChannelStatus> {
    return this.#request('/channels/ntfy');
  }

  setNtfyAccount(input: components['schemas']['NtfyCredentialRequest']): Promise<NtfyChannelStatus> {
    return this.#request('/channels/ntfy/credential',{method:'PUT',body:JSON.stringify(input)});
  }

  clearNtfyAccount(): Promise<NtfyChannelStatus> {
    return this.#request('/channels/ntfy/credential',{method:'DELETE'});
  }

  ircStatus(): Promise<IrcChannelStatus> {
    return this.#request('/channels/irc');
  }

  setIrcAccount(input: components['schemas']['IrcCredentialRequest']): Promise<IrcChannelStatus> {
    return this.#request('/channels/irc/credential',{method:'PUT',body:JSON.stringify(input)});
  }

  clearIrcAccount(): Promise<IrcChannelStatus> {
    return this.#request('/channels/irc/credential',{method:'DELETE'});
  }

  reconcileIrcDelivery(messageId:string,resolution:'delivered'|'retry'): Promise<IrcChannelStatus> {
    return this.#request(`/channels/irc/deliveries/${encodeURIComponent(messageId)}/reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_destination_checked:true})});
  }

  reconcileNtfyDelivery(messageId:string,resolution:'delivered'|'retry'): Promise<NtfyChannelStatus> {
    return this.#request(`/channels/ntfy/deliveries/${encodeURIComponent(messageId)}/reconcile`,{method:'POST',body:JSON.stringify({resolution,confirmed_destination_checked:true})});
  }

  history(query='',before?:string,signal?:AbortSignal,scope:'objective'|'conversation'='objective'): Promise<RunHistory> {
    const params=new URLSearchParams({q:query,limit:'20',scope});
    if(before)params.set('before',before);
    return this.#request(`/runs?${params}`,signal?{signal}:{});
  }

  plan(runId: string, signal?: AbortSignal): Promise<Plan> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/plan`, signal ? { signal } : {});
  }

  taskRecovery(runId:string,taskId:string):Promise<components['schemas']['TaskRecoverySummary']> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/recovery`);
  }

  cancelTask(runId:string,taskId:string):Promise<Plan> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/cancel`,{method:'POST'});
  }

  decideTaskRecovery(runId:string,taskId:string,decision:'resume'|'review_candidate'|'fail'):Promise<Plan> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/recovery`,{method:'POST',body:JSON.stringify({decision})});
  }

  reconcileTaskCommand(runId:string,taskId:string,modelCallId:string):Promise<components['schemas']['TaskRecoverySummary']> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/recovery/commands/${encodeURIComponent(modelCallId)}`,{method:'POST'});
  }

  attachSavedTaskAction(runId:string,taskId:string,modelCallId:string):Promise<components['schemas']['TaskRecoverySummary']> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/recovery/actions/${encodeURIComponent(modelCallId)}`,{method:'POST'});
  }

  integrationPreview(runId:string,taskId:string):Promise<components['schemas']['IntegrationPreview']> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/integration-preview`,{method:'POST'});
  }

  candidate(runId: string, taskId: string): Promise<Candidate> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/candidate`);
  }

  dispatchPlan(runId: string): Promise<Run> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/plan/dispatch`, {method:'POST'});
  }

  reviewRun(runId: string, decision: RunReviewDecision): Promise<Run> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/review`, {method:'POST',body:JSON.stringify(decision)});
  }

  workspaceChanges(runId:string,limit=100,offset=0):Promise<RunWorkspaceChangesPage> { return this.#request(`/runs/${encodeURIComponent(runId)}/workspace-changes?limit=${limit}&offset=${offset}`); }

  projectValidation(runId:string):Promise<ProjectValidation>{return this.#request(`/runs/${encodeURIComponent(runId)}/validation`);}
  runProjectValidation(runId:string,input:{request_id:string;expected_revision:number;argv:string[];max_seconds:number}):Promise<ProjectValidation>{return this.#request(`/runs/${encodeURIComponent(runId)}/validation`,{method:'POST',body:JSON.stringify(input)});}
  reconcileProjectValidation(runId:string,callId:string):Promise<ProjectValidation>{return this.#request(`/runs/${encodeURIComponent(runId)}/validation/${encodeURIComponent(callId)}/reconcile`,{method:'POST'});}

  reviewCandidate(runId: string, taskId: string, decision: ReviewDecision): Promise<Plan> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/review`, {method:'POST',body:JSON.stringify(decision)});
  }

  skills(): Promise<components['schemas']['SkillSummary'][]> { return this.#request('/skills'); }
  skillVersion(id:string,version:number): Promise<components['schemas']['SkillVersion']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}`); }
  skillPythonReadiness(id:string,version:number,distribution:string): Promise<components['schemas']['SkillDependencyReadinessResult']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-readiness`,{method:'POST',body:JSON.stringify({distribution})}); }
  skillNodeRuntimeReadiness(id:string,version:number,distribution:string): Promise<components['schemas']['SkillNodeRuntimeReadinessResult']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/node-readiness`,{method:'POST',body:JSON.stringify({distribution})}); }
  skillCredentialStatus(id:string,version:number): Promise<components['schemas']['SkillCredentialStatus']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/credentials`); }
  setSkillCredential(id:string,version:number,envName:string,value:string): Promise<components['schemas']['SkillCredentialStatus']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/credentials/${encodeURIComponent(envName)}`,{method:'PUT',body:JSON.stringify({value})}); }
  clearSkillCredential(id:string,version:number,envName:string): Promise<components['schemas']['SkillCredentialStatus']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/credentials/${encodeURIComponent(envName)}`,{method:'DELETE'}); }
  inspectSkillNpmDependencyLock(id:string,version:number,distribution:string): Promise<components['schemas']['ProcedureNpmDependencyLock']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks/inspect`,{method:'POST',body:JSON.stringify({distribution})}); }
  skillNpmDependencyLocks(id:string,version:number):Promise<components['schemas']['NpmDependencyLockList']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks`);}
  saveSkillNpmDependencyLock(id:string,version:number,lock:components['schemas']['ProcedureNpmDependencyLock']):Promise<components['schemas']['NpmDependencyLockRecord']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks`,{method:'PUT',body:JSON.stringify(lock)});}
  acquireSkillNpmDependencyTarballs(id:string,version:number,digest:string):Promise<components['schemas']['NpmDependencyLockRecord']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks/${encodeURIComponent(digest)}/acquire`,{method:'POST'});}
  reviewSkillNpmDependencyLock(id:string,version:number,digest:string,decision:components['schemas']['SkillPythonDependencyReview']):Promise<components['schemas']['NpmDependencyLockRecord']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks/${encodeURIComponent(digest)}/review`,{method:'POST',body:JSON.stringify(decision)});}
  installSkillNpmDependencyEnvironment(id:string,version:number,digest:string):Promise<components['schemas']['NpmDependencyLockRecord']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks/${encodeURIComponent(digest)}/install`,{method:'POST'});}
  removeSkillNpmDependencyEnvironment(id:string,version:number,digest:string):Promise<components['schemas']['NpmDependencyLockRecord']>{return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/npm-dependency-locks/${encodeURIComponent(digest)}/install`,{method:'DELETE'});}
  resolveSkillPythonDependencyLock(id:string,version:number,distribution:string): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks/resolve`,{method:'POST',body:JSON.stringify({distribution})}); }
  skillPythonDependencyLocks(id:string,version:number): Promise<components['schemas']['PythonDependencyLockList']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks`); }
  saveSkillPythonDependencyLock(id:string,version:number,lock:components['schemas']['ProcedurePythonDependencyLock']): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks`,{method:'PUT',body:JSON.stringify(lock)}); }
  acquireSkillPythonDependencyWheelhouse(id:string,version:number,digest:string): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks/${encodeURIComponent(digest)}/acquire`,{method:'POST'}); }
  installSkillPythonDependencyEnvironment(id:string,version:number,digest:string): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks/${encodeURIComponent(digest)}/install`,{method:'POST'}); }
  removeSkillPythonDependencyEnvironment(id:string,version:number,digest:string): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks/${encodeURIComponent(digest)}/install`,{method:'DELETE'}); }
  reviewSkillPythonDependencyLock(id:string,version:number,digest:string,decision:components['schemas']['SkillPythonDependencyReview']): Promise<components['schemas']['PythonDependencyLockRecord']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/python-dependency-locks/${encodeURIComponent(digest)}/review`,{method:'POST',body:JSON.stringify(decision)}); }
  saveSkill(draft:components['schemas']['SkillDraft'],id?:string,expectedVersion?:number,scopePath?:string): Promise<components['schemas']['SkillSummary']> {
    const path=!id&&scopePath?`?scope_path=${encodeURIComponent(scopePath)}`:'';
    return this.#request(id?`/skills/${encodeURIComponent(id)}/versions`:`/skills${path}`,{method:'POST',body:JSON.stringify(id?{...draft,expected_version:expectedVersion}:draft)});
  }
  skillTrials(id:string,version:number): Promise<components['schemas']['SkillTrialRun'][]> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/trials`); }
  evaluateSkill(id:string,version:number,review:components['schemas']['SkillEvaluation']): Promise<components['schemas']['SkillVersion']> { return this.#request(`/skills/${encodeURIComponent(id)}/versions/${version}/evaluations`,{method:'POST',body:JSON.stringify(review)}); }
  skillLifecycle(id:string): Promise<components['schemas']['SkillLifecycleEvent'][]> { return this.#request(`/skills/${encodeURIComponent(id)}/lifecycle`); }
  decideSkillLifecycle(id:string,decision:components['schemas']['SkillLifecycleDecision']): Promise<components['schemas']['SkillSummary']> { return this.#request(`/skills/${encodeURIComponent(id)}/lifecycle`,{method:'POST',body:JSON.stringify(decision)}); }
  setSkillPinned(id:string,pinned:boolean):Promise<components['schemas']['SkillSummary']>{return this.#request(`/skills/${encodeURIComponent(id)}/pin`,{method:'PUT',body:JSON.stringify({pinned})});}
  setSkillDisabled(id:string,disabled:boolean):Promise<components['schemas']['SkillSummary']>{return this.#request(`/skills/${encodeURIComponent(id)}/disabled`,{method:'PUT',body:JSON.stringify({disabled})});}
  deleteSkill(id:string): Promise<void> { return this.#request(`/skills/${encodeURIComponent(id)}`,{method:'DELETE'}); }

  memories(query = ''): Promise<Memory[]> { return this.#request(`/memory?q=${encodeURIComponent(query)}`); }
  savePreference(content: string, id?: string): Promise<Memory> { return this.#request(id ? `/memory/${encodeURIComponent(id)}` : '/memory', { method: 'POST', body: JSON.stringify({content}) }); }
  saveSourcedKnowledge(content: string, source_uri: string, id?: string): Promise<Memory> {
    return this.#request(id ? `/memory/knowledge/${encodeURIComponent(id)}` : '/memory/knowledge', {
      method: id ? 'PUT' : 'POST', body: JSON.stringify({content, source_uri}),
    });
  }
  deleteMemory(id: string): Promise<void> { return this.#request(`/memory/${encodeURIComponent(id)}`, { method: 'DELETE' }); }
  exportMemory(): Promise<Memory[]> { return this.#request('/memory/export'); }

  artifacts(runId: string, signal?: AbortSignal): Promise<Artifact[]> {
    return this.#request(`/runs/${encodeURIComponent(runId)}/artifacts`, signal ? { signal } : {});
  }

  async publicToolResult(runId: string, callId: string, signal?: AbortSignal): Promise<string | null> {
    const response = await this.#request<unknown>(`/runs/${encodeURIComponent(runId)}/tools/${encodeURIComponent(callId)}/result`, signal ? { signal } : {});
    if (!response || typeof response !== 'object' || !('result' in response) ||
        (typeof response.result !== 'string' && response.result !== null)) {
      throw new Error('The saved tool result response was invalid.');
    }
    return response.result;
  }

  async artifactPreview(id: string, signal?: AbortSignal): Promise<string> {
    const response = await this.#fetch(new URL(`/artifacts/${encodeURIComponent(id)}`, this.#base), { headers: { Authorization: `Bearer ${this.#token}` }, redirect: 'error', ...(signal ? { signal } : {}) });
    if (!response.ok || !response.body) throw new EngineRequestError(response.status, 'Cannot read artifact.');
    const reader = response.body.getReader();
    const mediaType = response.headers.get('content-type')?.split(';', 1)[0];
    if (mediaType === 'application/pdf') {
      await reader.cancel();
      reader.releaseLock();
      return 'Original PDF is retained with this run. View the adjacent extracted document text artifact for its model input.';
    }
    if (mediaType === 'image/png' || mediaType === 'image/jpeg' || mediaType === 'image/gif' || mediaType === 'image/webp') {
      const chunks: Uint8Array[] = [];
      let size = 0;
      try {
        while (true) {
          const chunk = await reader.read();
          if (chunk.done) break;
          size += chunk.value.byteLength;
          if (size > 3 * 1024 * 1024) throw new Error('Image exceeds the preview limit.');
          chunks.push(chunk.value);
        }
      } finally { await reader.cancel(); reader.releaseLock(); }
      const bytes = new Uint8Array(size);
      let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
      let binary = '';
      for (let index = 0; index < bytes.length; index += 32768) {
        binary += String.fromCharCode(...bytes.subarray(index, Math.min(index + 32768, bytes.length)));
      }
      return `data:${mediaType};base64,${btoa(binary)}`;
    }
    const decoder = new TextDecoder();
    let text = ''; let bytes = 0;
    try {
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) return text + decoder.decode();
        const available = 65536 - bytes;
        const slice = chunk.value.subarray(0, available);
        bytes += slice.byteLength; text += decoder.decode(slice, { stream: true });
        if (bytes >= 65536) return text + decoder.decode() + '\n[Preview limited to 64 KiB]';
      }
    } finally { await reader.cancel(); reader.releaseLock(); }
  }

  async artifactDownload(id: string, signal?: AbortSignal): Promise<Blob> {
    const response = await this.#fetch(new URL(`/artifacts/${encodeURIComponent(id)}`, this.#base), { headers: { Authorization: `Bearer ${this.#token}` }, redirect: 'error', ...(signal ? { signal } : {}) });
    if (!response.ok || !response.body) throw new EngineRequestError(response.status, 'Cannot download artifact.');
    const reader = response.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    try {
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        size += chunk.value.byteLength;
        if (size > 8 * 1024 * 1024) throw new Error('Artifact exceeds the download limit.');
        chunks.push(chunk.value);
      }
    } finally { await reader.cancel(); reader.releaseLock(); }
    const content = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) { content.set(chunk, offset); offset += chunk.byteLength; }
    return new Blob([content], {type: response.headers.get('content-type')?.split(';', 1)[0] ?? 'application/octet-stream'});
  }

  async listLocalFiles(signal?:AbortSignal):Promise<LocalFileList>{
    const value=await this.#request<unknown>('/v1/files?limit=32&order=desc&purpose=user_data',signal?{signal}:{});
    if(!value||typeof value!=='object'||!Array.isArray((value as {data?:unknown}).data))throw new Error('The local file library returned an invalid list. Refresh it or restart X.A.A.');
    return value as LocalFileList;
  }

  async uploadLocalFile(file:File,signal?:AbortSignal):Promise<LocalFileRecord>{
    const form=new FormData();form.set('file',file,file.name);form.set('purpose','user_data');
    const response=await this.#fetch(new URL('/v1/files',this.#base),{method:'POST',headers:{Authorization:`Bearer ${this.#token}`},body:form,redirect:'error',...(signal?{signal}:{})});
    if(!response.ok)throw new EngineRequestError(response.status,`File upload failed (${response.status}).`);
    return response.json() as Promise<LocalFileRecord>;
  }

  async localFileDownload(id:string,signal?:AbortSignal):Promise<Blob>{
    const response=await this.#fetch(new URL(`/v1/files/${encodeURIComponent(id)}/content`,this.#base),{headers:{Authorization:`Bearer ${this.#token}`},redirect:'error',...(signal?{signal}:{})});
    if(!response.ok)throw new EngineRequestError(response.status,`File download failed (${response.status}).`);
    return response.blob();
  }

  deleteLocalFile(id:string):Promise<{id:string;object:'file.deleted';deleted:boolean}>{return this.#request(`/v1/files/${encodeURIComponent(id)}`,{method:'DELETE'});}

  getRun(id: string, signal?: AbortSignal): Promise<Run> {
    return this.#request(`/runs/${encodeURIComponent(id)}`, signal ? { signal } : {});
  }

  latestUnfinishedRun(signal?:AbortSignal):Promise<RunHistory['items'][number]|null>{
    return this.#request('/runs/latest-unfinished',signal?{signal}:{});
  }

  control(id: string, action: 'pause' | 'resume' | 'cancel'): Promise<Run> {
    return this.#request(`/runs/${encodeURIComponent(id)}/${action}`, { method: 'POST' });
  }

  async answerClarification(id: string, request: PendingRunClarification, answer: string): Promise<Run> {
    await this.#request(`/v1/runs/${encodeURIComponent(id)}/clarify`, {
      method: 'POST',
      body: JSON.stringify({
        request_id: request.request_id,
        execution_generation: request.execution_generation,
        answer,
      }),
    });
    return this.getRun(id);
  }

  async answerApproval(id:string,request:PendingRunApproval,decision:'once'|'session'|'always'|'deny'):Promise<Run>{
    await this.#request(`/v1/runs/${encodeURIComponent(id)}/approval`,{
      method:'POST',
      body:JSON.stringify({request_id:request.request_id,execution_generation:request.execution_generation,decision}),
    });
    return this.getRun(id);
  }

  permissionGrants():Promise<PermissionGrant[]>{
    return this.#request('/permissions/grants');
  }

  async revokePermissionGrant(scope:PermissionGrant['scope'],sessionId?:string):Promise<void>{
    const path=sessionId
      ?`/permissions/grants/${encodeURIComponent(scope)}/sessions/${encodeURIComponent(sessionId)}`
      :`/permissions/grants/${encodeURIComponent(scope)}`;
    await this.#request(path,{method:'DELETE'});
  }

  emergencyStop():Promise<components['schemas']['EmergencyStopResult']>{
    return this.#request('/emergency-stop',{method:'POST'});
  }

  async *events(id: string, after = 0, signal?: AbortSignal) {
    if (!Number.isSafeInteger(after) || after < 0) throw new Error('Event cursor must be a nonnegative integer.');
    const url = new URL(`/runs/${encodeURIComponent(id)}/events/stream`, this.#base);
    let cursor = after;
    for (let attempt = 0; ; attempt++) {
      try {
        signal?.throwIfAborted();
        const headers = new Headers({ Authorization: `Bearer ${this.#token}`, 'Last-Event-ID': String(cursor) });
        const response = await this.#fetch(url, { headers, redirect: 'error', ...(signal ? { signal } : {}) });
        if (!response.ok || !response.body) {
          await response.body?.cancel();
          throw new EngineRequestError(response.status, 'Cannot open engine event stream.');
        }
        for await (const event of decodeRunEvents(response.body, cursor)) {
          cursor = event.sequence;
          yield event;
          // Bound consecutive failures, not the lifetime number of recoveries.
          // A valid persisted event proves the connection made forward progress.
          attempt = 0;
        }
        return;
      } catch (failure) {
        if (signal?.aborted) throw failure;
        const transient = failure instanceof EventStreamDisconnected || failure instanceof TypeError ||
          (failure instanceof EngineRequestError && [408, 429, 500, 502, 503, 504].includes(failure.status));
        if (!transient || attempt >= 5) throw failure;
        await reconnectDelay(Math.min(250 * 2 ** attempt, 4000), signal);
      }
    }
  }
}
