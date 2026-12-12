import { useEffect, useState } from 'react';
import { open } from '@tauri-apps/plugin-dialog';
import { EngineRequestError } from './api/client.ts';
import type { EngineClient, PluginDiscovery, ProcedureSearchRoot, TrustedProjectSkillRoot } from './api/client.ts';

function declaredRequirementsSummary(value: Record<string, unknown> | undefined): string {
  if (!value) return 'No supported dependency metadata found.';
  const names = (key: string) => {
    const items = value[key];
    return Array.isArray(items) ? items.filter((item): item is string => typeof item === 'string').join(', ') : '';
  };
  const packageNames = (key: string) => {
    const items = value[key];
    return Array.isArray(items) ? items.flatMap(item => {
      if (typeof item !== 'object' || item === null) return [];
      const entry = item as Record<string, unknown>;
      return typeof entry.manager === 'string' && typeof entry.name === 'string'
        ? [`${entry.manager}:${entry.name}`]
        : [];
    }).join(', ') : '';
  };
  const dependencies = value.dependencies_declared === true
    ? `declared (${typeof value.dependency_count === 'number' ? value.dependency_count : 'count unknown'})`
    : 'not declared';
  return [
    `Platforms: ${names('platforms') || 'not declared'}`,
    `Hermes toolsets: ${names('hermes_toolsets') || 'not declared'}`,
    `Hermes tools: ${names('hermes_required_tools') || 'not declared'}`,
    `Fallback toolsets: ${names('hermes_fallback_toolsets') || 'not declared'}`,
    `Fallback tools: ${names('hermes_fallback_tools') || 'not declared'}`,
    `Prerequisite fields: ${names('prerequisite_fields') || 'none'}`,
    `Command names: ${names('required_command_names') || 'none'}`,
    `Required environment variable names: ${names('required_environment_names') || 'none'}; optional: ${names('optional_environment_names') || 'none'}`,
    `Dependencies: ${dependencies}`,
    `Package names: ${names('dependency_names') || 'none parsed'} · manager keys: ${names('dependency_managers') || 'not declared'} · unparsed entries: ${typeof value.unparsed_dependency_count === 'number' ? value.unparsed_dependency_count : 'unknown'}`,
    `Packages outside the checked Python managers: ${packageNames('unverified_dependency_packages') || 'none identified'}`,
    `Python version constraints: ${names('python_dependency_specs') || 'none parsed'}`,
    `npm package constraints (not resolved or installed): ${names('npm_dependency_specs') || 'none parsed'}`,
  ].join(' · ');
}

function requirementReadinessSummary(value: Record<string, unknown> | undefined): string {
  if (!value) return 'No local declaration assessment is available.';
  const names = (key: string) => {
    const items = value[key];
    return Array.isArray(items) ? items.filter((item): item is string => typeof item === 'string').join(', ') : '';
  };
  const packageNames = (key: string) => {
    const items = value[key];
    return Array.isArray(items) ? items.flatMap(item => {
      if (typeof item !== 'object' || item === null) return [];
      const entry = item as Record<string, unknown>;
      return typeof entry.manager === 'string' && typeof entry.name === 'string'
        ? [`${entry.manager}:${entry.name}`]
        : [];
    }).join(', ') : '';
  };
  const platform = typeof value.platform_status === 'string' ? value.platform_status : 'unknown';
  const current = typeof value.current_platform === 'string' ? value.current_platform : 'unknown';
  const dependencies = value.dependencies_declared !== true
    ? 'none declared'
    : value.dependencies_unresolved === true
      ? `${typeof value.dependency_count_unresolved === 'number' ? value.dependency_count_unresolved : 'some'} unresolved`
      : 'declared Python checks passed';
  const fallbackConditions = [names('hermes_fallback_toolsets_unresolved'), names('hermes_fallback_tools_unresolved')]
    .filter(Boolean).join(', ') || 'none';
  const credentialStatus = value.credentials_unresolved === true
    ? 'required credential names missing'
    : value.credentials_unresolved === false
      ? 'required credential names present'
      : 'required credential status unknown';
  return [
    `Current machine (${current}): platform ${platform}`,
    `Commands available: ${names('available_command_names') || 'none'}; missing: ${names('missing_command_names') || 'none'}; not checked: ${names('unchecked_command_names') || 'none'}`,
    `Required environment names present: ${names('present_environment_names') || 'none'}; missing: ${names('missing_environment_names') || 'none'} (${credentialStatus}); optional missing: ${names('missing_optional_environment_names') || 'none'}`,
    `Python package constraints: ${dependencies}; satisfied: ${names('available_python_dependency_specs') || 'none'}; missing: ${names('missing_python_dependency_specs') || 'none'}; version mismatch: ${names('incompatible_python_dependency_specs') || 'none'}; unchecked: ${names('unchecked_python_dependency_specs') || 'none'}`,
    `Other or unverified dependencies: ${typeof value.unverified_dependency_count === 'number' ? value.unverified_dependency_count : 'unknown'}`,
    `Packages not checked by the Python version audit: ${packageNames('unverified_dependency_packages') || 'none identified'}`,
    `Unresolved Hermes toolsets: ${names('hermes_toolsets_unresolved') || 'none'}`,
    `Unresolved Hermes tools: ${names('hermes_tools_unresolved') || 'none'}`,
    `Unresolved fallback conditions: ${fallbackConditions}`,
    `Not assessed: ${names('not_assessed') || 'none'}`,
  ].join(' · ');
}

function RequirementSummaryCard({
  label,
  detail,
  value,
}: {
  label: string;
  detail: string;
  value: string;
}) {
  const rows = value.split(' · ').map((entry) => {
    const separator = entry.indexOf(':');
    return separator < 0
      ? { label: '', value: entry }
      : { label: entry.slice(0, separator), value: entry.slice(separator + 1).trim() };
  });
  return <section className="plugin-requirement-card" aria-label={label}>
    <header><h5>{label}</h5><span>Read only</span></header>
    <p>{detail}</p>
    <dl>{rows.map((row, index) => <div key={`${row.label}:${index}`}>
      {row.label && <dt>{row.label}</dt>}
      <dd>{row.value}</dd>
    </div>)}</dl>
  </section>;
}

export function AgentPluginsPanel({client,onImported}:{client:EngineClient;onImported:()=>void}) {
  const [root,setRoot]=useState('');
  const [managedRoot,setManagedRoot]=useState('');
  const [dataRoot,setDataRoot]=useState('');
  const [dataPackages,setDataPackages]=useState<string[]>([]);
  const [externalRoots,setExternalRoots]=useState<ProcedureSearchRoot[]>([]);
  const [trustedProjectRoots,setTrustedProjectRoots]=useState<TrustedProjectSkillRoot[]>([]);
  const [createDirectory,setCreateDirectory]=useState<ProcedureSearchRoot|null>(null);
  const [result,setResult]=useState<PluginDiscovery>();
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState('');
  useEffect(()=>{void Promise.all([client.listExternalSkillRoots(),client.getSkillCreateDirectory(),client.listTrustedProjectSkillRoots()]).then(([roots,directory,projects])=>{setExternalRoots(roots);setCreateDirectory(directory);setTrustedProjectRoots(projects);}).catch(failure=>setError(failure instanceof Error?failure.message:String(failure)));},[client]);
  async function discover() {
    setBusy(true);setError('');
    try {setResult(await client.discoverAgentPlugins(root.trim()));}
    catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function discoverRoot(path:string,savedRootId?:string) {
    setBusy(true);setError('');setNotice('');
    try {setRoot(path);setManagedRoot('');setResult(await (savedRootId?client.scanExternalSkillRoot(savedRootId):client.discoverAgentPlugins(path)));}
    catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function addExternalRoots() {
    setBusy(true);setError('');setNotice('');
    try {
      const selected=await open({directory:true,multiple:true,title:'Add external procedure roots'});
      if(!selected)return;
      const paths=typeof selected==='string'?[selected]:selected;
      if(paths.length===0)return;
      const added:ProcedureSearchRoot[]=[];
      for(const path of paths){
        const item=await client.addExternalSkillRoot(path);
        added.push(item);
        setExternalRoots(current=>Array.from(new Map([...current,item].map(saved=>[saved.id,saved])).values()));
      }
      setNotice(`${added.length} external root${added.length===1?' was':'s were'} saved. Roots are scanned only when you choose Discover; imported procedures remain inactive until reviewed and activated.`);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function trustProjectRoot() {
    setBusy(true);setError('');setNotice('');
    try {
      const selected=await open({directory:true,multiple:false,title:'Trust project skill roots'});
      if(typeof selected!=='string')return;
      const saved=await client.trustProjectSkillRoot(selected);
      setTrustedProjectRoots(current=>Array.from(new Map([...current,saved].map(item=>[item.id,item])).values()));
      setRoot(saved.workspace_root);
      setManagedRoot('');
      setResult(await client.scanTrustedProjectSkillRoot(saved.id));
      setNotice('Trusted project skill directories were scanned as untrusted, import-only candidates. They were not activated or executed.');
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function discoverTrustedProjectRoot(project:TrustedProjectSkillRoot) {
    setBusy(true);setError('');setNotice('');
    try {setRoot(project.workspace_root);setManagedRoot('');setResult(await client.scanTrustedProjectSkillRoot(project.id));}
    catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function forgetTrustedProjectRoot(project:TrustedProjectSkillRoot) {
    setBusy(true);setError('');setNotice('');
    try {
      await client.removeTrustedProjectSkillRoot(project.id);
      setTrustedProjectRoots(current=>current.filter(item=>item.id!==project.id));
      setNotice(`Removed trusted skill discovery for ${project.workspace_root}. Imported procedure versions were kept.`);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function chooseCreateDirectory() {
    setBusy(true);setError('');setNotice('');
    try {
      const selected=await open({directory:true,multiple:false,title:'Choose procedure creation directory'});
      if(typeof selected!=='string')return;
      const saved=await client.setSkillCreateDirectory(selected);
      setCreateDirectory(saved);
      setNotice('Creation directory saved. Choose Discover this directory to refresh its procedure metadata; it is not created automatically.');
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function clearCreateDirectory() {
    setBusy(true);setError('');setNotice('');
    try {await client.removeSkillCreateDirectory();setCreateDirectory(null);setNotice('Creation directory setting removed.');}
    catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function forgetExternalRoot(root:ProcedureSearchRoot) {
    setBusy(true);setError('');setNotice('');
    try {
      await client.removeExternalSkillRoot(root.id);
      setExternalRoots(current=>current.filter(item=>item.id!==root.id));
      setNotice(`Forgot ${root.root_path}. Imported procedure versions were kept.`);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function discoverInstalled() {
    setBusy(true);setError('');setNotice('');
    try {
      const installed=await client.listInstalledAgentPlugins();
      setRoot(installed.root);setManagedRoot(installed.root);setResult(installed);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function installArchive() {
    setError('');setNotice('');
    try {
      const selected=await open({directory:false,multiple:false,title:'Install Agent Plugin package',filters:[{name:'Agent Plugin ZIP',extensions:['zip']}]});
      if(typeof selected!=='string')return;
      setBusy(true);
      const installed=await client.installAgentPluginArchive(selected);
      setRoot(installed.root);setManagedRoot(installed.root);
      setResult(await client.discoverAgentPlugins(installed.root));
      setNotice(`${installed.package.name} was installed for discovery. Its commands were not run; add skills as inactive candidates or MCP servers as disconnected integrations.`);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function removePackage(packageName:string) {
    if(!window.confirm(`Remove installed package “${packageName}”? Its imported skill versions and package data will be kept.`))return;
    setBusy(true);setError('');setNotice('');
    try {
      await client.removeInstalledAgentPlugin(packageName);
      const installed=await client.listInstalledAgentPlugins();
      setRoot(installed.root);setManagedRoot(installed.root);setResult(installed);
      setNotice(`${packageName} was removed. Imported skill versions and package data were kept.`);
    } catch (failure) {setError(failure instanceof EngineRequestError&&failure.status===409?"Remove this package's MCP integrations before uninstalling it.":failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function discoverPackageData() {
    setBusy(true);setError('');setNotice('');
    try {
      const listing=await client.listAgentPluginData();
      setDataRoot(listing.root);setDataPackages(listing.package_names);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function removePackageData(packageName:string) {
    if(!window.confirm(`Permanently delete retained data for “${packageName}”? This cannot be undone.`))return;
    setBusy(true);setError('');setNotice('');
    try {
      await client.removeAgentPluginData(packageName);
      const listing=await client.listAgentPluginData();
      setDataRoot(listing.root);setDataPackages(listing.package_names);
      setNotice(`Retained data for ${packageName} was deleted.`);
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function importSkill(packageName:string,skillName:string,sourcePath:string,sourceSha256:string) {
    setBusy(true);setError('');setNotice('');
    try {
      const created=await client.importAgentPluginSkill({root:result?.root??root.trim(),package_name:packageName,skill_name:skillName,expected_source_path:sourcePath,expected_source_sha256:sourceSha256});
      setNotice(`${created.name} was imported as an inactive candidate. Review it in Reusable procedures before trials or activation.`);
      onImported();
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  async function importMCPServer(packageName:string,serverName:string) {
    setBusy(true);setError('');setNotice('');
    try {
      const created=await client.importAgentPluginMCPServer({root:result?.root??root.trim(),package_name:packageName,server_name:serverName});
      setNotice(`${created.name} was added as a disconnected MCP server. Review it in MCP servers and connect it when ready.`);
      onImported();
    } catch (failure) {setError(failure instanceof Error?failure.message:String(failure));}
    finally {setBusy(false);}
  }
  return <section aria-label="Agent plugin package discovery">
    <h2>Agent plugin packages</h2>
    <p>Discovery does not run commands, connect servers, or register tools. Importing a skill reads its bounded text into an inactive candidate for review.</p>
    <section aria-label="Procedure creation directory"><h3>Procedure creation directory</h3><p>Hermes-compatible directory used as a procedure discovery source. X.A.A. stores authored procedure candidates in its library and does not write files here automatically.</p>{createDirectory?<p>Configured: <code>{createDirectory.root_path}</code> <button disabled={busy} onClick={()=>void discoverRoot(createDirectory.root_path,createDirectory.id)}>Discover this directory</button> <button disabled={busy} onClick={()=>void chooseCreateDirectory()}>Change directory</button> <button disabled={busy} onClick={()=>void clearCreateDirectory()}>Clear directory</button></p>:<button disabled={busy} onClick={()=>void chooseCreateDirectory()}>Choose creation directory</button>}</section>
    <section aria-label="Trusted project skill roots"><h3>Trusted project skill roots</h3><p>Trust a project root to discover only its <code>.hermes/skills</code> and <code>.agents/skills</code> directories. Their contents stay untrusted and import-only; trust does not activate or execute a skill.</p><button disabled={busy} onClick={()=>void trustProjectRoot()}>Trust a project root</button>{trustedProjectRoots.length===0?<p>No project skill roots trusted.</p>:<ul>{trustedProjectRoots.map(item=><li key={item.id}><code>{item.workspace_root}</code> <button disabled={busy} onClick={()=>void discoverTrustedProjectRoot(item)}>Discover project skills</button> <button disabled={busy} onClick={()=>void forgetTrustedProjectRoot(item)}>Remove trust</button></li>)}</ul>}</section>
    <section aria-label="Saved external procedure roots"><h3>External procedure roots</h3><p>Saved roots are scanned only when selected. Discovery does not execute files; imported procedures remain candidates until reviewed and activated.</p><button disabled={busy} onClick={()=>void addExternalRoots()}>Add external roots</button>{externalRoots.length===0?<p>No external roots saved.</p>:<ul>{externalRoots.map(item=><li key={item.id}><code>{item.root_path}</code> <button disabled={busy} onClick={()=>void discoverRoot(item.root_path,item.id)}>Discover this root</button> <button disabled={busy} onClick={()=>void forgetExternalRoot(item)}>Forget root</button></li>)}</ul>}</section>
    <button disabled={busy} onClick={()=>void installArchive()}>{busy?'Installing…':'Install plugin ZIP'}</button>
    <button disabled={busy} onClick={()=>void discoverInstalled()}>Show installed packages</button>
    <button disabled={busy} onClick={()=>void discoverPackageData()}>Show retained package data</button>
    <label htmlFor="plugin-root">Package folder</label>
    <div><input id="plugin-root" value={root} onChange={event=>{const value=event.target.value;setRoot(value);if(value.trim()!==managedRoot)setManagedRoot('');}} maxLength={2048} placeholder="C:\\path\\to\\plugins"/>
    <button disabled={busy||!root.trim()} onClick={()=>void discover()}>{busy?'Discovering…':'Discover packages'}</button></div>
    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status">{notice}</p>}
    {dataRoot&&<section aria-label="Retained plugin data"><h3>Retained package data</h3><p>Data root: <code>{dataRoot}</code></p>{dataPackages.length===0?<p>No retained package data found.</p>:<ul>{dataPackages.map(name=><li key={name}>{name} <button disabled={busy} onClick={()=>void removePackageData(name)}>Delete retained data for {name}</button></li>)}</ul>}</section>}
    {result&&<>
      <p>Scanned {result.root}. {result.packages.length} package(s) found.</p>
      {result.packages.map(item=><article key={item.path}>
        <h3>{item.name}{item.version?` · ${item.version}`:''}</h3>{managedRoot&&result.root===managedRoot&&<button disabled={busy} onClick={()=>void removePackage(item.name)}>Remove {item.name}</button>}{item.description&&<p>{item.description}</p>}
        <p>Package: <code>{item.path}</code></p>
        <h4>Skills ({item.skills.length})</h4><ul>{item.skills.map(skill=><li key={skill.path} className="plugin-skill-card"><div className="plugin-skill-heading"><div><strong>{skill.name}</strong><p>{skill.description}</p></div><code>{skill.path}</code></div><p className="plugin-skill-tools">Package-declared tools: {skill.allowed_tools?.join(', ')||'none'}</p><div className="plugin-requirement-grid"><RequirementSummaryCard label="Declared requirements" detail="Package metadata only. These declarations do not grant X.A.A. permissions." value={declaredRequirementsSummary(skill.declared_requirements)}/><RequirementSummaryCard label="Current-machine readiness" detail="A local metadata check only. Command versions and credential validity are not verified." value={requirementReadinessSummary(skill.requirement_readiness)}/></div><div className="plugin-skill-actions"><button disabled={busy} onClick={()=>void importSkill(item.name,skill.name,skill.path,skill.source_sha256)}>Import as candidate</button></div></li>)}</ul>
        <h4>MCP servers ({item.servers.length})</h4><ul>{item.servers.map(server=><li key={server.name}>{server.name}: {server.transport==='stdio'?`stdio · ${server.command_name} · ${server.argument_count} arguments · environment names: ${server.environment_names.join(', ')||'none'}`:`${server.transport} · ${server.endpoint} · environment names: ${server.environment_names.join(', ')||'none'}`} <button disabled={busy} onClick={()=>void importMCPServer(item.name,server.name)}>Add disconnected server</button></li>)}</ul>
      </article>)}
      {result.diagnostics.length>0&&<><h3>Package diagnostics</h3><ul>{result.diagnostics.map((diagnostic,index)=><li key={`${diagnostic.path}:${index}`}><code>{diagnostic.path}</code>: {diagnostic.message}</li>)}</ul></>}
    </>}
  </section>;
}
