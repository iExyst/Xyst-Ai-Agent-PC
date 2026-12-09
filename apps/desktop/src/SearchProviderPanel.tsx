import {useEffect,useState} from 'react';
import type {EngineClient,CredentialStatus,PermissionGrant} from './api/client.ts';

export function SearchProviderPanel({client}:{client:EngineClient}) {
  const [status,setStatus]=useState<CredentialStatus>();
  const [grants,setGrants]=useState<PermissionGrant[]>([]);
  const [key,setKey]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [diagnostic,setDiagnostic]=useState('');
  async function refresh() {
    try {
      const [nextStatus,nextGrants]=await Promise.all([client.braveSearchStatus(),client.permissionGrants()]);
      setStatus(nextStatus);setGrants(nextGrants);setError('');
    }
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not read search provider status.');}
  }
  useEffect(()=>{void refresh();},[client]);
  async function save() {
    setBusy(true);setError('');
    try {setStatus(await client.setBraveSearchKey(key));setKey('');setDiagnostic('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save the search API key.');}
    finally {setBusy(false);}
  }
  async function clear() {
    setBusy(true);setError('');
    try {setStatus(await client.clearBraveSearchKey());setKey('');setDiagnostic('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear the search API key.');}
    finally {setBusy(false);}
  }
  async function revokeGrant(scope:PermissionGrant['scope'],sessionId?:string) {
    setBusy(true);setError('');
    try {await client.revokePermissionGrant(scope,sessionId);setGrants(await client.permissionGrants());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not revoke the saved permission.');}
    finally {setBusy(false);}
  }
  async function testConnection() {
    setBusy(true);setError('');setDiagnostic('');
    try {
      const result=await client.diagnoseBraveSearch();
      setDiagnostic(`Connection verified. Brave Search returned ${result.result_count} result${result.result_count===1?'':'s'} for the check.`);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not verify the Brave Search connection.');}
    finally {setBusy(false);}
  }
  return <section aria-labelledby="web-search-title">
    <h3 id="web-search-title">Brave Search</h3>
    <p>The API key is stored in Windows Credential Manager. When search is enabled for a run, its search queries are sent to Brave. Testing sends the fixed query “X.A.A. Brave Search connection check” and displays only whether Brave responded and how many results it returned. Results are untrusted; fetching result pages requires separately approving their exact hostnames for that run.</p>
    <label htmlFor="brave-search-key">Brave Search API key</label>
    <input id="brave-search-key" type="password" autoComplete="new-password" maxLength={512} value={key} onChange={event=>setKey(event.target.value)} disabled={busy}/>
    <div className="controls">
      <button type="button" onClick={()=>void save()} disabled={busy||!key.trim()}>Save search key</button>
      {status?.configured&&<button type="button" onClick={()=>void clear()} disabled={busy}>Clear saved key</button>}
      <button type="button" onClick={()=>void testConnection()} disabled={busy||!status?.configured}>Test connection</button>
      <button type="button" onClick={()=>void refresh()} disabled={busy}>Refresh status</button>
    </div>
    {status&&<p role="status">{status.configured?'Brave Search is configured':'Brave Search is not configured'}</p>}
    <h4>Saved search permission</h4>
    {grants.some(grant=>grant.scope==='web.search'&&!grant.session_id)?<><p role="status">Web search is always allowed for desktop-created runs in this profile until revoked.</p><button type="button" onClick={()=>void revokeGrant('web.search')} disabled={busy}>Revoke profile web search permission</button></>:null}
    {grants.filter(grant=>grant.scope==='web.search'&&grant.session_id).map(grant=><div key={grant.session_id}><p role="status">Web search is always allowed in conversation {grant.session_id}.</p><button type="button" onClick={()=>void revokeGrant('web.search',grant.session_id??undefined)} disabled={busy}>Revoke conversation web search permission</button></div>)}
    {grants.length===0&&<p>No persistent web search permission is saved.</p>}
    {diagnostic&&<p role="status">{diagnostic}</p>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
