import {useEffect,useState} from 'react';
import {EngineClient} from './api/client.ts';
import {NodeRuntimeReadinessPanel} from './NodeRuntimeReadinessPanel.tsx';
import {NpmDependencyPanel} from './NpmDependencyPanel.tsx';
import {ProcedureCredentialsPanel} from './ProcedureCredentialsPanel.tsx';
import {suggestActiveProcedures,type ProcedureSuggestion} from './procedureSuggestions.ts';
import type {components} from './generated/api.js';

type Summary=components['schemas']['SkillSummary'];
type SkillAsset=components['schemas']['SkillAsset'];
type PythonDependencyLockRecord=components['schemas']['PythonDependencyLockRecord'];
export type ProcedureTrialSelection=components['schemas']['SkillTrial']&{name:string;latest_version:number;python_environments:Array<{environment_digest:string;distribution:string;python_version:string;tree_sha256:string}>;npm_environments:Array<{environment_digest:string;distribution:string;node_version:string;npm_version:string;tree_sha256:string}>};
function assetText(asset:SkillAsset):string {
  const bytes=Uint8Array.from(atob(asset.content_base64),character=>character.charCodeAt(0));
  return new TextDecoder('utf-8').decode(bytes);
}
function isPreviewableImage(asset:SkillAsset):boolean {
  return ['image/gif','image/jpeg','image/png','image/webp'].includes(asset.media_type);
}
function isTextResource(asset:SkillAsset):boolean {
  return asset.media_type.startsWith('text/')||['application/json','application/javascript','application/yaml','application/toml','image/svg+xml'].includes(asset.media_type);
}
const RESOURCE_MEDIA_TYPES:Record<string,string>={'.gif':'image/gif','.jpeg':'image/jpeg','.jpg':'image/jpeg','.js':'application/javascript','.json':'application/json','.md':'text/markdown','.pdf':'application/pdf','.png':'image/png','.toml':'application/toml','.txt':'text/plain','.webp':'image/webp','.yaml':'application/yaml','.yml':'application/yaml','.svg':'image/svg+xml'};
function base64Bytes(encoded:string):number {
  return Math.max(0,Math.floor(encoded.length*3/4)-(encoded.endsWith('==')?2:encoded.endsWith('=')?1:0));
}
async function createSkillAsset(file:File,existing:SkillAsset[],folder:string):Promise<SkillAsset> {
  if(file.size>64*1024)throw new Error('Each linked resource must be 64 KiB or smaller.');
  if(existing.length>=32)throw new Error('A procedure can contain at most 32 linked resources.');
  if(existing.reduce((total,asset)=>total+base64Bytes(asset.content_base64),0)+file.size>1024*1024)throw new Error('Linked resources cannot exceed 1 MiB combined.');
  const rawName=file.name.split(/[\\/]/).filter(Boolean).at(-1)?.replace(/[^a-zA-Z0-9._-]/g,'_').replace(/^\.+/,'')||'resource';
  const normalizedFolder=folder.trim();
  const folderParts=normalizedFolder?normalizedFolder.split('/'):[];
  if(normalizedFolder&&(normalizedFolder.startsWith('/')||normalizedFolder.includes('\\')||folderParts.some(part=>!part||part==='.'||part==='..')))throw new Error('Use a relative POSIX resource folder without empty, dot or parent segments.');
  const path=[...folderParts,rawName].join('/');
  if(existing.some(asset=>asset.path===path))throw new Error(`A resource already uses ${path}. Remove it before adding a replacement.`);
  const dot=rawName.lastIndexOf('.');
  const extension=dot>=0?rawName.slice(dot).toLowerCase():'';
  const mediaType=RESOURCE_MEDIA_TYPES[extension]||file.type||'';
  if(!mediaType.startsWith('text/')&&!['application/pdf','application/json','application/javascript','application/yaml','application/toml','image/gif','image/jpeg','image/png','image/svg+xml','image/webp'].includes(mediaType))throw new Error('Choose a UTF-8 text file, PDF, GIF, JPEG, PNG, SVG or WebP resource.');
  const bytes=new Uint8Array(await file.arrayBuffer());
  const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
  const hex=[...digest].map(byte=>byte.toString(16).padStart(2,'0')).join('');
  let binary='';for(let offset=0;offset<bytes.length;offset+=8192)binary+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
  return {path,media_type:mediaType,sha256:hex,content_base64:btoa(binary)};
}
function importedRequirementsJson(raw:string|undefined):string {
  try {
    const value:unknown=JSON.parse(raw??'{}');
    return JSON.stringify(value,null,2);
  } catch {
    return 'Unavailable';
  }
}
function hasNpmDependencySpecs(raw:string|undefined):boolean {
  try {
    const value:unknown=JSON.parse(raw??'{}');
    if(typeof value!=='object'||value===null)return false;
    const declarations=value as Record<string,unknown>;
    return (Array.isArray(declarations.npm_dependency_specs)&&declarations.npm_dependency_specs.length>0)
      || declarations.dependency_names_truncated===true;
  } catch {
    return false;
  }
}
export function SkillsPanel({client,onTrial,refreshKey,objective,executionDistribution,workspace}:{client:EngineClient;onTrial:(selection:ProcedureTrialSelection)=>void;refreshKey:number;objective:string;executionDistribution?:string;workspace?:string}){
  const [items,setItems]=useState<Summary[]>([]);
  const [selected,setSelected]=useState<Summary>();
  const [version,setVersion]=useState(1);
  const [name,setName]=useState('');
  const [projectScoped,setProjectScoped]=useState(false);
  const [description,setDescription]=useState('');
  const [category,setCategory]=useState('');
  const [content,setContent]=useState('');
  const [assets,setAssets]=useState<SkillAsset[]>([]);
  const [assetsChanged,setAssetsChanged]=useState(false);
  const [resourceFolder,setResourceFolder]=useState('resources');
  const [tools,setTools]=useState('');
  const [read,setRead]=useState(false),[write,setWrite]=useState(false);
  const [evidence,setEvidence]=useState<components['schemas']['SkillEvidence']>();
  const [versionProvenance,setVersionProvenance]=useState<components['schemas']['SkillVersionProvenance']>();
  const [trials,setTrials]=useState<components['schemas']['SkillTrialRun'][]>([]);
  const [trialOne,setTrialOne]=useState(''),[trialTwo,setTrialTwo]=useState('');
  const [caseOne,setCaseOne]=useState(''),[caseTwo,setCaseTwo]=useState('');
  const [criteria,setCriteria]=useState(''),[rationale,setRationale]=useState('');
  const [lifecycle,setLifecycle]=useState<components['schemas']['SkillLifecycleEvent'][]>([]);
  const [lifecycleReason,setLifecycleReason]=useState('');
  const [dependencyReadiness,setDependencyReadiness]=useState<components['schemas']['SkillDependencyReadinessResult']>();
  const [dependencyLocks,setDependencyLocks]=useState<PythonDependencyLockRecord[]>([]);
  const [hasNodeScripts,setHasNodeScripts]=useState(false);
  const [suggestions,setSuggestions]=useState<ProcedureSuggestion<Summary>[]>();
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  async function refresh(){const rows=await client.skills();if(!Array.isArray(rows))throw new Error('Procedure library unavailable.');setItems(rows);}
  useEffect(()=>{let active=true;void client.skills().then(rows=>{if(!Array.isArray(rows))throw new Error('Procedure library unavailable.');if(active)setItems(rows);}).catch(failure=>{if(active)setError(String(failure));});return()=>{active=false;};},[client,refreshKey]);
  useEffect(()=>setSuggestions(undefined),[objective]);
  useEffect(()=>setDependencyReadiness(undefined),[executionDistribution]);
  function reset(){setLifecycle([]);setLifecycleReason('');setEvidence(undefined);setVersionProvenance(undefined);setDependencyReadiness(undefined);setDependencyLocks([]);setHasNodeScripts(false);setTrials([]);setSelected(undefined);setVersion(1);setName('');setProjectScoped(false);setDescription('');setCategory('');setContent('');setAssets([]);setAssetsChanged(false);setResourceFolder('resources');setTools('');setRead(false);setWrite(false);setError('');}
  async function inspect(item:Summary,revision=item.latest_version){
    setBusy(true);setError('');
    try{const [data,actions,locks]=await Promise.all([client.skillVersion(item.id,revision),client.skillLifecycle(item.id),client.skillPythonDependencyLocks(item.id,revision)]);if(!Array.isArray(actions))throw new Error('Procedure lifecycle unavailable.');if(!Array.isArray(locks.locks))throw new Error('Python dependency lock list unavailable.');setLifecycle(actions);setEvidence(data.evaluation_evidence);setVersionProvenance(data.provenance);setAssets(data.assets??[]);setAssetsChanged(false);setDependencyReadiness(undefined);setDependencyLocks(locks.locks);setHasNodeScripts(data.assets?.some(asset=>['.js','.mjs','.cjs'].some(extension=>asset.path.toLowerCase().endsWith(extension)))??false);setTrials([]);setTrialOne('');setTrialTwo('');setConfirmed(false);setSelected(item);setVersion(revision);setName(data.name||item.name);setDescription(data.description??'');setCategory(data.category??'');setContent(data.content);setTools(data.required_tools.map(tool=>`${tool.name}@${tool.version}`).join('\n'));setRead(data.required_permissions.includes('workspace.read'));setWrite(data.required_permissions.includes('workspace.write'));}
    catch(failure){setError(String(failure));}finally{setBusy(false);}
  }
  async function selectProcedure(purpose:'evaluation_trial'|'active_use'){
    if(!selected)return;
    setBusy(true);setError('');
    try{
      const [pythonRecords,npmRecords]=await Promise.all([client.skillPythonDependencyLocks(selected.id,version),client.skillNpmDependencyLocks(selected.id,version)]);
      const python_environments=pythonRecords.locks.flatMap(lock=>lock.decision==='approved'&&lock.environment_installed&&lock.installed_tree_sha256?[{environment_digest:lock.environment_digest,distribution:lock.lock.target.distribution,python_version:String(lock.lock.target.environment['python_full_version']??'unknown'),tree_sha256:lock.installed_tree_sha256}]:[]);
      const npm_environments=npmRecords.locks.flatMap(lock=>lock.decision==='approved'&&lock.environment_installed&&lock.installed_tree_sha256?[{environment_digest:lock.environment_digest,distribution:lock.lock.distribution,node_version:lock.lock.node_version,npm_version:lock.lock.npm_version,tree_sha256:lock.installed_tree_sha256}]:[]);
      onTrial({skill_id:selected.id,version,name:selected.name,latest_version:selected.latest_version,purpose,credential_names:[],python_environments,npm_environments});
    }catch(failure){setError(String(failure));}finally{setBusy(false);}
  }
  async function save(){
    setBusy(true);setError('');
    try{
      const dependencies=tools.split('\n').filter(line=>line.trim()).map(line=>{const parts=line.trim().split('@');if(parts.length!==2)throw new Error('Each tool dependency needs name@version.');return {name:parts[0]!,version:parts[1]!};});
      const permissions:('workspace.read'|'workspace.write')[]=[];if(read)permissions.push('workspace.read');if(write)permissions.push('workspace.write');
      const saved=await client.saveSkill({name,description,category,content,required_tools:dependencies,required_permissions:permissions,assets:assetsChanged?assets:[],replace_assets:assetsChanged},selected?.id,selected?.latest_version,projectScoped?workspace:undefined);
      await refresh();await inspect(saved);
    }catch(failure){setError(String(failure));}finally{setBusy(false);}
  }
  async function addResource(file:File){setError('');try{const asset=await createSkillAsset(file,assets,resourceFolder);setAssets(current=>[...current,asset].sort((left,right)=>left.path.localeCompare(right.path)));setAssetsChanged(true);}catch(failure){setError(String(failure));}}
  function removeResource(path:string){setAssets(current=>current.filter(asset=>asset.path!==path));setAssetsChanged(true);}
  async function loadTrials(){if(!selected)return;setBusy(true);setError('');try{const rows=await client.skillTrials(selected.id,version);if(!Array.isArray(rows))throw new Error('Trial list unavailable.');setTrials(rows);}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function checkPythonDependencies(){if(!selected||!executionDistribution)return;setBusy(true);setError('');setDependencyReadiness(undefined);try{setDependencyReadiness(await client.skillPythonReadiness(selected.id,version,executionDistribution));}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function resolvePythonDependencyLock(){if(!selected||!dependencyReadiness||dependencyReadiness.state!=='ready')return;setBusy(true);setError('');try{const record=await client.resolveSkillPythonDependencyLock(selected.id,version,dependencyReadiness.distribution);setDependencyLocks(current=>[record,...current.filter(item=>item.environment_digest!==record.environment_digest)]);}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function acquirePythonDependencyWheelhouse(lock:PythonDependencyLockRecord){if(!selected)return;setBusy(true);setError('');try{const updated=await client.acquireSkillPythonDependencyWheelhouse(selected.id,version,lock.environment_digest);setDependencyLocks(current=>current.map(item=>item.environment_digest===updated.environment_digest?updated:item));}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function installPythonDependencyEnvironment(lock:PythonDependencyLockRecord){if(!selected)return;setBusy(true);setError('');try{const updated=await client.installSkillPythonDependencyEnvironment(selected.id,version,lock.environment_digest);setDependencyLocks(current=>current.map(item=>item.environment_digest===updated.environment_digest?updated:item));}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function removePythonDependencyEnvironment(lock:PythonDependencyLockRecord){if(!selected)return;setBusy(true);setError('');try{const updated=await client.removeSkillPythonDependencyEnvironment(selected.id,version,lock.environment_digest);setDependencyLocks(current=>current.map(item=>item.environment_digest===updated.environment_digest?updated:item));}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function reviewPythonDependencyLock(lock:PythonDependencyLockRecord,decision:'approved'|'rejected'){if(!selected)return;setBusy(true);setError('');try{const updated=await client.reviewSkillPythonDependencyLock(selected.id,version,lock.environment_digest,{decision});setDependencyLocks(current=>current.map(item=>item.environment_digest===updated.environment_digest?updated:item));}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function evaluate(){if(!selected||!evidence)return;setBusy(true);setError('');try{
    const checks=criteria.split('\n').map(text=>text.trim()).filter(Boolean);
    await client.evaluateSkill(selected.id,version,{expected_evaluation_count:evidence.evaluations.length,trials:[{run_id:trialOne,case_description:caseOne},{run_id:trialTwo,case_description:caseTwo}],criteria:checks,confirmed_criteria:confirmed?checks.map((_,index)=>index):[],rationale});
    const rows=await client.skills();setItems(rows);const current=rows.find(item=>item.id===selected.id);if(current)await inspect(current,version);
  }catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function decide(action:'activate'|'rollback'|'deprecate'){
    if(!selected)return;setBusy(true);setError('');try{
      const updated=await client.decideSkillLifecycle(selected.id,{action,target_version:action==='deprecate'?null:version,expected_active_version:selected.active_version,expected_latest_version:selected.latest_version,expected_lifecycle_revision:selected.lifecycle_revision,rationale:lifecycleReason});
      await refresh();await inspect(updated,version);setLifecycleReason('');
    }catch(failure){setError(String(failure));}finally{setBusy(false);}
  }
  async function remove(){if(!selected)return;setBusy(true);setError('');try{await client.deleteSkill(selected.id);reset();await refresh();}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function setPinned(pinned:boolean){if(!selected)return;setBusy(true);setError('');try{const updated=await client.setSkillPinned(selected.id,pinned);await refresh();setSelected(updated);}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function setDisabled(disabled:boolean){if(!selected)return;setBusy(true);setError('');try{const updated=await client.setSkillDisabled(selected.id,disabled);await refresh();setSelected(updated);}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  async function exportVersion(){if(!selected)return;setBusy(true);try{const blob=await client.exportSkillPackage(selected.id,version);const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`procedure-${selected.id}-v${version}.zip`;link.click();setTimeout(()=>URL.revokeObjectURL(url),0);}catch(failure){setError(String(failure));}finally{setBusy(false);}}
  return <section aria-label="Procedure candidates"><h2>Procedure candidates</h2>
    <p>Draft reusable procedures here. Candidates are unverified. Select a version explicitly for an evaluation trial; declared tools and permissions grant no authority.</p>
    <section aria-label="Active procedure suggestions"><h3>Find a verified procedure</h3><p>Suggestions use only objective and procedure metadata. They never select or load procedure instructions; inspect a match and choose its active version yourself.</p><button disabled={busy||!objective.trim()} onClick={()=>setSuggestions(suggestActiveProcedures(items,objective))}>Find matching active procedures</button>{suggestions&&<>{suggestions.length===0?<p>No clear active-procedure match. You can inspect the full library below.</p>:<ul>{suggestions.map(({item,matchedTerms})=><li key={item.id}>{item.name} v{item.active_version} · matched: {matchedTerms.join(', ')||'exact name'} <button disabled={busy} onClick={()=>void inspect(item,item.active_version??item.latest_version)}>Inspect active version</button></li>)}</ul>}</>}</section>
    <div className="controls"><button disabled={busy} onClick={reset}>New procedure</button>
    <button disabled={busy} onClick={()=>{setBusy(true);void refresh().then(()=>reset()).catch(failure=>setError(String(failure))).finally(()=>setBusy(false));}}>Refresh procedure list</button></div>
    <ul>{items.map(item=><li key={item.id}><button disabled={busy} onClick={()=>void inspect(item)}>Inspect {item.name}</button> · {item.lifecycle_state}{item.disabled?' · disabled for this profile':''}{item.pinned?' · pinned':''} &middot; {item.scope_path?`project: ${item.scope_path}`:'profile'} &middot; latest version {item.latest_version} &middot; active version {item.active_version??'none'}</li>)}</ul>
    {selected&&<label>Procedure version<select aria-label="Procedure version" value={version} disabled={busy} onChange={event=>void inspect(selected,Number(event.target.value))}>{Array.from({length:selected.latest_version},(_,i)=><option key={i+1} value={i+1}>{i+1}</option>)}</select></label>}
    <form onSubmit={event=>{event.preventDefault();void save();}}>
      <label>Procedure name<input aria-label="Procedure name" value={name} maxLength={80} disabled={busy} onChange={event=>setName(event.target.value)}/></label>
      {!selected&&<label className="procedure-permission"><input type="checkbox" checked={projectScoped} disabled={busy||!workspace} onChange={event=>setProjectScoped(event.target.checked)}/>Limit this procedure to the selected project{workspace?` (${workspace})`: ' (choose a project in the workspace header first)'}</label>}
      {selected&&<p>Ownership scope: {selected.scope_path??'Profile (available to all projects)'}</p>}
      <label>Procedure description<input aria-label="Procedure description" value={description} maxLength={1024} disabled={busy} onChange={event=>setDescription(event.target.value)}/></label>
      <label>Procedure category<input aria-label="Procedure category" value={category} maxLength={64} pattern="[a-z0-9]+(-[a-z0-9]+)*" placeholder="writing" disabled={busy} onChange={event=>setCategory(event.target.value)}/></label>
      <label>Procedure text<textarea aria-label="Procedure text" value={content} maxLength={81920} disabled={busy} onChange={event=>setContent(event.target.value)}/></label>
      <label>Tool dependencies (one name@version per line)<textarea aria-label="Tool dependencies (one name@version per line)" value={tools} maxLength={5200} disabled={busy} onChange={event=>setTools(event.target.value)}/></label>
      <label className="procedure-permission"><input type="checkbox" checked={read} disabled={busy} onChange={event=>setRead(event.target.checked)}/>Requires reading workspace files</label>
      <label className="procedure-permission"><input type="checkbox" checked={write} disabled={busy} onChange={event=>setWrite(event.target.checked)}/>Requires editing workspace files</label>
      <button disabled={busy||!name.trim()||!content.trim()||!!selected&&version!==selected.latest_version}>{selected?'Save new procedure version':'Save procedure candidate'}</button>
    </form>
    {selected&&<div className="controls"><button disabled={busy||selected.disabled||selected.lifecycle_state==='deprecated'} onClick={()=>void selectProcedure('evaluation_trial')}>Select version for trial run</button>{selected.active_version===version&&selected.lifecycle_state==='active'&&<button disabled={busy||selected.disabled} onClick={()=>void selectProcedure('active_use')}>Select active procedure for next run</button>}<button disabled={busy} onClick={()=>void setDisabled(!selected.disabled)}>{selected.disabled?'Enable matching name for this profile':'Disable matching name for this profile'}</button><button disabled={busy} onClick={()=>void exportVersion()}>Export procedure version</button><button disabled={busy} onClick={()=>void setPinned(!selected.pinned)}>{selected.pinned?'Unpin procedure':'Pin procedure'}</button><button disabled={busy||selected.active_version!==null||selected.pinned} onClick={()=>void remove()}>Delete procedure and all versions</button></div>}
    {selected?.disabled&&<p role="status">This setting applies to every procedure with this exact name in the current profile. It blocks new selections and future procedure reads, including reads by runs already in progress. A specialist task planned earlier will be blocked before dispatch. Saved versions remain, and text already returned to a model cannot be recalled.</p>}
    {selected&&version!==selected.latest_version&&<p>Historical versions are preserved. Select the latest version to revise this procedure.</p>}
    {selected&&<section aria-label="Procedure lifecycle"><h3>Activation and rollback</h3>
      <p>Entry state: {selected.lifecycle_state}. Active version: {selected.active_version??'none'}. New runs use a procedure only when you explicitly select it.</p>
      {selected.active_version!==null&&<p>Deprecate this procedure before deleting it. New draft versions preserve the active version.</p>}
      <label>Lifecycle decision rationale<textarea aria-label="Lifecycle decision rationale" value={lifecycleReason} disabled={busy} maxLength={4000} onChange={event=>setLifecycleReason(event.target.value)}/></label>
      <div className="controls">{evidence?.state==='evaluated'&&selected.active_version!==version&&<button disabled={busy||!lifecycleReason.trim()} onClick={()=>void decide(selected.active_version!==null&&version<selected.active_version?'rollback':'activate')}>{selected.active_version!==null&&version<selected.active_version?'Roll back to this evaluated version':'Activate this evaluated version'}</button>}
      <button disabled={busy||!lifecycleReason.trim()||selected.lifecycle_state==='deprecated'} onClick={()=>void decide('deprecate')}>Deprecate procedure</button></div>
      <ul>{lifecycle.map(action=><li key={action.sequence}>{action.action}: {action.from_version??'none'} to {action.to_version??'none'} &middot; {action.rationale}</li>)}</ul>
    </section>}
    <section className="procedure-resources" aria-label="Procedure linked resources">
      <header><div><p className="eyebrow">{selected?`VERSION ${version}`:'NEW PROCEDURE'}</p><h3>Linked resources</h3></div><span>{assets.length} {assets.length===1?'file':'files'}</span></header>
      <p>Resources are untrusted reference material. Text is displayed literally and never executed here.</p>
      {assets.length===0?<p className="procedure-resource-empty">No linked resources yet.</p>:<ul>{assets.map(asset=>{const dataUrl=`data:${asset.media_type};base64,${asset.content_base64}`;return <li key={asset.path}><div className="procedure-resource-heading"><div><strong>{asset.path}</strong><small>{asset.media_type} · SHA-256 <code>{asset.sha256}</code></small></div><div className="procedure-resource-actions"><a href={dataUrl} download={asset.path.split('/').at(-1)}>Download</a>{(!selected||version===selected.latest_version)&&<button type="button" disabled={busy} aria-label={`Remove ${asset.path}`} onClick={()=>removeResource(asset.path)}>Remove</button>}</div></div>{isPreviewableImage(asset)?<img className="procedure-resource-image" src={dataUrl} alt={`Preview of ${asset.path}`}/>:asset.media_type==='application/pdf'?<p className="procedure-resource-note">PDF preview is not embedded. Download the file to inspect it.</p>:isTextResource(asset)?<details><summary>View text resource</summary><pre>{assetText(asset)}</pre></details>:<p className="procedure-resource-note">This file type is available to download.</p>}</li>})}</ul>}
      <label className="procedure-resource-upload">Resource folder<input aria-label="Resource folder" value={resourceFolder} maxLength={512} placeholder="references or references/images" disabled={busy||!!selected&&version!==selected.latest_version} onChange={event=>setResourceFolder(event.target.value)}/><span>Add a resource<input aria-label="Add linked resource" type="file" accept="image/png,image/jpeg,image/gif,image/webp,image/svg+xml,application/pdf,application/json,application/javascript,application/yaml,application/toml,text/*" disabled={busy||!!selected&&version!==selected.latest_version} onChange={event=>{const file=event.currentTarget.files?.[0];event.currentTarget.value='';if(file)void addResource(file);}}/></span></label>
      <p className="procedure-resource-note">File changes are staged here. Save the procedure to create a new version with these resources.</p>
    </section>
    {selected&&versionProvenance&&<section aria-label="Procedure version history"><h3>Version history</h3>
      <p>Version {version} was recorded by {versionProvenance.actor} ({versionProvenance.operation}) on {new Date(versionProvenance.created_at).toLocaleString()}.</p>
      {versionProvenance.parent_version!==null&&<p>Parent version: {versionProvenance.parent_version} · SHA-256 <code>{versionProvenance.parent_sha256}</code></p>}
      <p>Package snapshot SHA-256: <code>{versionProvenance.snapshot_sha256}</code></p>
      {Object.keys(versionProvenance.source??{}).length>0&&<details><summary>Version source context</summary><dl>{Object.entries(versionProvenance.source??{}).map(([key,value])=><div key={key}><dt>{key}</dt><dd><code>{value}</code></dd></div>)}</dl></details>}
    </section>}
    {selected&&evidence&&<section aria-label="Procedure evaluation"><h3>Version evaluation</h3>
      <p>Version {version}: {evidence.state}. Saved evaluations: {evidence.evaluations.length}. Recording a review does not activate this procedure.</p>
      {(evidence.provenance==='agent_plugin'||evidence.provenance==='agent_plugins_v1'||evidence.provenance==='hermes_skill')&&evidence.source&&<><p>Imported from {evidence.provenance==='hermes_skill'?'Hermes skill':'Agent Plugin'} {evidence.source.package_name}@{evidence.source.package_version} / {evidence.source.skill_name}. Source content SHA-256: <code>{evidence.source.content_sha256}</code></p><p>{evidence.source.description} Declared tools: {evidence.source.allowed_tools||'none'}. Unmapped package tools: {evidence.source.unmapped_allowed_tools||'none'}. Tool requirements are not permission grants; each trial remains constrained by the selected run's permissions.</p><details><summary>Untrusted source dependency declarations (not X.A.A. permissions)</summary><pre>{importedRequirementsJson(evidence.source.declared_requirements)}</pre><p>Review platform, command, environment-name, prerequisite, and dependency declarations before trialing this candidate. Only validated package names are listed; version constraints, direct URLs, other dependency values, environment values, and command paths are omitted.</p></details><ProcedureCredentialsPanel client={client} skillId={selected.id} version={version}/><section aria-label="Restricted WSL Python dependency readiness"><h4>Python dependencies in the restricted WSL environment</h4><p>This checks package metadata in the selected WSL distribution's Python interpreter. It imports no declared procedure packages and installs no declared dependencies; bundled pip is bootstrapped only inside a temporary private venv to read compatible wheel tags. It does not verify dependencies from other package managers.</p><button disabled={busy||!executionDistribution} onClick={()=>void checkPythonDependencies()}>{busy?'Checking…':'Check Python dependencies in WSL'}</button>{!executionDistribution&&<p>Run the sandbox check first to select a ready WSL distribution.</p>}{dependencyReadiness&&<div role="status"><p>Check state: {dependencyReadiness.state}{dependencyReadiness.python_version?` · ${dependencyReadiness.python_version}`:''}</p>{dependencyReadiness.dependencies.length>0&&<ul>{dependencyReadiness.dependencies.map((item,index)=><li key={`${item.requirement}-${index}`}><code>{item.requirement}</code>: {item.status}{item.installed_version?` (${item.installed_version})`:''}</li>)}</ul>}<p>Other or unverified declared dependencies: {dependencyReadiness.unverified_dependency_count}</p>{dependencyReadiness.python_environment&&<details><summary>Python target data for wheel resolution</summary><pre>{JSON.stringify({environment:dependencyReadiness.python_environment,compatible_wheel_tags:(dependencyReadiness.compatible_wheel_tags??[]).slice(0,12)},null,2)}</pre><p>Showing the first 12 of {(dependencyReadiness.compatible_wheel_tags??[]).length} compatible tags.</p></details>}{dependencyReadiness.state==='ready'&&dependencyReadiness.unverified_dependency_count===0&&dependencyReadiness.python_environment&&(dependencyReadiness.compatible_wheel_tags??[]).length>0&&<><p>Resolution and exact-wheel acquisition use network-denied workers with a fixed-host PyPI broker. The resulting lock still needs owner review before installation.</p><button disabled={busy} onClick={()=>void resolvePythonDependencyLock()}>{busy?'Resolving…':'Resolve requirements and prepare lock'}</button></>}</div>}</section><section aria-label="Python dependency lock review"><h4>Review Python dependency lock</h4><p>This proposed lock is metadata only until its exact wheel files are acquired and verified. Fetching downloads only the listed files from PyPI (up to 256 MiB); installation is a separate owner action after approval.</p>{dependencyLocks.length===0?<p>No dependency lock has been prepared for this procedure version.</p>:dependencyLocks.map(lock=><details key={lock.environment_digest}><summary>{lock.lock.target.distribution} · Python {lock.lock.target.environment['python_full_version']??'unknown'} · {lock.decision}</summary><p>Source SHA-256: <code>{lock.source_sha256}</code></p><p>Environment digest: <code>{lock.environment_digest}</code></p><h5>Requirements</h5><ul>{lock.lock.requirements.map(requirement=><li key={requirement}><code>{requirement}</code></li>)}</ul><h5>Locked wheels</h5><ul>{lock.lock.wheels.map(wheel=><li key={wheel.filename}>{wheel.project_name} {wheel.version} · {wheel.size_bytes} bytes · SHA-256 <code>{wheel.sha256}</code> · {wheel.filename}<br/>Requires-Dist: {wheel.requires_dist.length?wheel.requires_dist.map(requirement=><code key={requirement}>{requirement} </code>):'not recorded'}</li>)}</ul><p>Compatible interpreter tags: {lock.lock.target.compatible_wheel_tags.join(', ')}</p>{lock.decision==='pending_review'&&<div className="controls"><button disabled={busy||!lock.wheelhouse_present} onClick={()=>void reviewPythonDependencyLock(lock,'approved')}>Approve this lock</button><button disabled={busy} onClick={()=>void reviewPythonDependencyLock(lock,'rejected')}>Reject this lock</button></div>}{lock.decision==='pending_review'&&!lock.wheelhouse_present&&<><p role="status">The exact wheel files have not been acquired and stored, so approval is unavailable.</p><button disabled={busy} onClick={()=>void acquirePythonDependencyWheelhouse(lock)}>{busy?'Fetching and verifying…':'Fetch and verify wheels from PyPI'}</button></>}{lock.wheelhouse_present&&<p role="status">Stored wheel files will be reverified before approval.</p>}{lock.decision==='approved'&&lock.wheelhouse_present&&!lock.environment_installed&&<button disabled={busy} onClick={()=>void installPythonDependencyEnvironment(lock)}>{busy?'Installing offline in WSL…':'Install approved wheels offline in WSL'}</button>}{lock.environment_installed&&<><p role="status">Installed as an immutable WSL environment · {lock.installed_bytes?.toLocaleString()} bytes · tree SHA-256 <code>{lock.installed_tree_sha256}</code>.</p><p>Removal is refused while a procedure is using this environment. The approved lock and wheelhouse remain available for reinstall.</p><button disabled={busy} onClick={()=>void removePythonDependencyEnvironment(lock)}>{busy?'Removing…':'Remove installed environment'}</button></>}{lock.reviewed_at&&<p>Reviewed {new Date(lock.reviewed_at).toLocaleString()}: {lock.decision}.</p>}</details>)}</section>{hasNodeScripts&&<><NodeRuntimeReadinessPanel client={client} skillId={selected.id} version={version} distribution={executionDistribution}/><NpmDependencyPanel client={client} skillId={selected.id} version={version} distribution={executionDistribution} hasNodeScripts={hasNodeScripts} hasNpmDependencies={hasNpmDependencySpecs(evidence.source.declared_requirements)}/></>}</>}
      {evidence.evaluations.map(entry=><details key={entry.id}><summary>Evaluation {new Date(entry.evaluated_at).toLocaleString()}</summary><p>{entry.rationale}</p><ul>{entry.trials.map(trial=><li key={trial.run_id}>{trial.case_description}: {trial.objective}</li>)}</ul><ul>{entry.criteria.map((criterion,index)=><li key={index}>{criterion}</li>)}</ul></details>)}
      <button disabled={busy} onClick={()=>void loadTrials()}>Find completed procedure trials</button>
      {trials.length<2?<p>At least two completed, explicitly accepted trials of this exact version are required. Describe distinct representative cases when reviewing them.</p>:<form onSubmit={event=>{event.preventDefault();void evaluate();}}>
        <label>First completed trial<select aria-label="First completed trial" value={trialOne} disabled={busy} onChange={event=>{setTrialOne(event.target.value);setConfirmed(false);}}><option value="">Choose a completed trial</option>{trials.map(trial=><option key={trial.id} value={trial.id}>{trial.objective} ({new Date(trial.created_at).toLocaleString()})</option>)}</select></label>
        <label>First representative case<input aria-label="First representative case" value={caseOne} maxLength={500} disabled={busy} onChange={event=>{setCaseOne(event.target.value);setConfirmed(false);}}/></label>
        <label>Second completed trial<select aria-label="Second completed trial" value={trialTwo} disabled={busy} onChange={event=>{setTrialTwo(event.target.value);setConfirmed(false);}}><option value="">Choose a completed trial</option>{trials.map(trial=><option key={trial.id} value={trial.id}>{trial.objective} ({new Date(trial.created_at).toLocaleString()})</option>)}</select></label>
        <label>Second representative case<input aria-label="Second representative case" value={caseTwo} maxLength={500} disabled={busy} onChange={event=>{setCaseTwo(event.target.value);setConfirmed(false);}}/></label>
        <label>Evaluation criteria (one per line)<textarea aria-label="Evaluation criteria (one per line)" value={criteria} maxLength={10000} disabled={busy} onChange={event=>{setCriteria(event.target.value);setConfirmed(false);}}/></label>
        <label>Evaluation rationale<textarea aria-label="Evaluation rationale" value={rationale} maxLength={4000} disabled={busy} onChange={event=>setRationale(event.target.value)}/></label>
        <label className="procedure-permission"><input type="checkbox" checked={confirmed} disabled={busy} onChange={event=>setConfirmed(event.target.checked)}/>I reviewed both trials and confirmed every evaluation criterion</label>
        <button disabled={busy||!confirmed||!trialOne||!trialTwo||trialOne===trialTwo||!caseOne.trim()||!caseTwo.trim()||!criteria.trim()||!rationale.trim()}>Record procedure evaluation</button>
      </form>}
    </section>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
