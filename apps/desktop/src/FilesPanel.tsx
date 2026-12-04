import {useCallback,useEffect,useRef,useState} from 'react';
import type {EngineClient,LocalFileRecord} from './api/client.ts';
import {InlineConfirmation} from './InlineConfirmation.tsx';

const MAX_FILE_BYTES=4*1024*1024;
const SUPPORTED_FILE=/\.(pdf|docx|xlsx|csv|txt|md)$/i;
const formatBytes=(value:number)=>value<1024?`${value} B`:value<1024*1024?`${(value/1024).toFixed(1)} KB`:`${(value/1024/1024).toFixed(1)} MB`;

export function FilesPanel({client}:{client:EngineClient}){
  const [files,setFiles]=useState<LocalFileRecord[]>([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [status,setStatus]=useState('');
  const [deleteId,setDeleteId]=useState<string|null>(null);
  const [refresh,setRefresh]=useState(0);
  const fileInput=useRef<HTMLInputElement>(null);
  const load=useCallback(async(signal?:AbortSignal)=>{
    setLoading(true);setError('');
    try{const result=await client.listLocalFiles(signal);if(!signal?.aborted)setFiles(result.data);}
    catch(failure){if(!signal?.aborted)setError(String(failure));}
    finally{if(!signal?.aborted)setLoading(false);}
  },[client]);
  useEffect(()=>{const controller=new AbortController();void load(controller.signal);return()=>controller.abort();},[load,refresh]);

  async function upload(file:File|undefined){
    if(!file)return;
    setStatus('');setError('');
    if(!SUPPORTED_FILE.test(file.name)){setError('Choose a PDF, DOCX, XLSX, CSV, TXT, or Markdown file.');return;}
    if(file.size===0||file.size>MAX_FILE_BYTES){setError('Files must contain data and be no larger than 4 MiB.');return;}
    setBusy(true);
    try{const saved=await client.uploadLocalFile(file);setFiles(current=>[saved,...current.filter(item=>item.id!==saved.id)]);setStatus(`${saved.filename} was added to this computer’s file library.`);}
    catch(failure){setError(String(failure));}
    finally{setBusy(false);}
  }

  async function download(file:LocalFileRecord){
    setBusy(true);setError('');
    try{const blob=await client.localFileDownload(file.id);const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=file.filename;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),0);}
    catch(failure){setError(String(failure));}
    finally{setBusy(false);}
  }

  async function remove(file:LocalFileRecord){
    setBusy(true);setError('');
    try{await client.deleteLocalFile(file.id);setFiles(current=>current.filter(item=>item.id!==file.id));setDeleteId(null);setStatus(`${file.filename} was deleted from the local library.`);}
    catch(failure){setError(String(failure));}
    finally{setBusy(false);}
  }

  const used=files.reduce((total,file)=>total+file.bytes,0);
  return <section className="artifact-panel local-files-panel" aria-label="Local file library">
    <header><div><p className="eyebrow">STORED ON THIS COMPUTER</p><h2>File library</h2></div><span className="artifact-count">{files.length} / 32 files</span></header>
    <p>Keep reference documents here for use with compatible API requests. Files stay in this X.A.A. profile and its backups; up to 4 MiB each and 64 MiB total.</p>
    <div className="local-files-toolbar"><button type="button" className="secondary-button" disabled={busy||files.length>=32} onClick={()=>fileInput.current?.click()}>Add a file</button><input ref={fileInput} aria-label="Choose a file to add" type="file" accept=".pdf,.docx,.xlsx,.csv,.txt,.md" hidden disabled={busy||files.length>=32} onChange={event=>{void upload(event.currentTarget.files?.[0]);event.currentTarget.value='';}}/><span>{formatBytes(used)} / 64 MiB used</span><button type="button" className="secondary-button" disabled={loading||busy} onClick={()=>setRefresh(value=>value+1)}>Refresh</button></div>
    {error&&<p className="error-message" role="alert">{error}</p>}{status&&<p role="status">{status}</p>}
    {loading?<p role="status">Loading stored files…</p>:files.length===0?<p>No files stored yet. Add a supported document to get started.</p>:<ul className="artifact-grid">{files.map(file=><li className="artifact-card" key={file.id}>
      <div className="artifact-card-top"><span className="artifact-file-icon" aria-hidden="true">▤</span><span className="artifact-kind">{file.purpose.replace('_',' ')}</span></div>
      <h3>{file.filename}</h3><div className="artifact-metadata"><span>{formatBytes(file.bytes)}</span><span>{new Date(file.created_at*1000).toLocaleDateString()}</span></div>
      <code className="local-file-id">{file.id}</code><div className="local-file-actions"><button type="button" className="secondary-button" disabled={busy} onClick={()=>void download(file)}>Download</button><button type="button" className="secondary-button danger-button" disabled={busy} onClick={()=>setDeleteId(file.id)}>Delete</button></div>
      <InlineConfirmation id={`delete-local-file-${file.id}`} label={`Confirm delete ${file.filename}`} open={deleteId===file.id}><p>Delete <strong>{file.filename}</strong> from the local file library? This cannot be undone. Attachments already copied into a run stay with that run.</p><div className="local-file-actions"><button type="button" className="secondary-button danger-button" disabled={busy} onClick={()=>void remove(file)}>Delete file</button><button type="button" className="secondary-button" disabled={busy} onClick={()=>setDeleteId(null)}>Cancel</button></div></InlineConfirmation>
    </li>)}</ul>}
  </section>;
}
