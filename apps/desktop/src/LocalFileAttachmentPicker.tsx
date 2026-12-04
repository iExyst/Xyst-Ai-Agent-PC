import {useState} from 'react';
import type {EngineClient,LocalFileRecord} from './api/client.ts';

const MAX_FILE_BYTES=4*1024*1024;
const MEDIA_TYPES:Record<string,string>={
  pdf:'application/pdf',
  docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  csv:'text/csv',
  txt:'text/plain',
  md:'text/markdown',
};

function documentDataUrl(blob:Blob,mediaType:string):Promise<string>{
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>typeof reader.result==='string'?resolve(`data:${mediaType};base64,${reader.result.split(',',2)[1]}`):reject(new Error('The stored file could not be read.'));
    reader.onerror=()=>reject(new Error('The stored file could not be read.'));
    reader.readAsDataURL(blob);
  });
}

export function LocalFileAttachmentPicker({client,disabled,onAttach}:{client:EngineClient|null;disabled:boolean;onAttach:(dataUrl:string,filename:string)=>void}){
  const [files,setFiles]=useState<LocalFileRecord[]>([]);
  const [selectedId,setSelectedId]=useState('');
  const [open,setOpen]=useState(false);
  const [loading,setLoading]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');

  async function showFiles(){
    if(!client)return;
    setError('');setOpen(true);setLoading(true);
    try{const result=await client.listLocalFiles();setFiles(result.data);setSelectedId(current=>result.data.some(file=>file.id===current)?current:result.data[0]?.id??'');}
    catch(failure){setError(String(failure));}
    finally{setLoading(false);}
  }

  async function attach(){
    const file=files.find(item=>item.id===selectedId);
    if(!client||!file)return;
    setError('');setBusy(true);
    try{
      const extension=file.filename.split('.').at(-1)?.toLowerCase()??'';
      const mediaType=MEDIA_TYPES[extension];
      if(!mediaType)throw new Error('This file type cannot be attached to a task.');
      const content=await client.localFileDownload(file.id);
      if(content.size!==file.bytes||content.size===0||content.size>MAX_FILE_BYTES)throw new Error('The stored file size does not match its library record or exceeds the 4 MiB limit. Refresh the file library.');
      onAttach(await documentDataUrl(content,mediaType),file.filename);
    }catch(failure){setError(String(failure));}
    finally{setBusy(false);}
  }

  return <section className="local-file-attachment" aria-label="Attach a file from the local library">
    <button type="button" className="secondary-button" disabled={disabled||!client||busy} onClick={()=>void showFiles()}>Choose from file library</button>
    {open&&<div className="local-file-attachment-picker">
      {loading?<p role="status">Loading stored files…</p>:files.length===0?<p>No stored files are available. Add one in Files first.</p>:<>
        <label htmlFor="stored-file-attachment">Stored document</label>
        <select id="stored-file-attachment" value={selectedId} disabled={disabled||busy} onChange={event=>setSelectedId(event.target.value)}>
          {files.map(file=><option key={file.id} value={file.id}>{file.filename}</option>)}
        </select>
        <button type="button" className="secondary-button" disabled={disabled||busy||!selectedId} onClick={()=>void attach()}>{busy?'Attaching…':'Attach selected file'}</button>
      </>}
    </div>}
    {error&&<p role="alert" className="error-message">{error}</p>}
  </section>;
}
