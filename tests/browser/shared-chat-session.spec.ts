import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {selectLocalModel} from './navigation';

test('desktop resumes a terminal chat session through coordinator runs and saves the next turn',async({page},testInfo)=>{
  test.setTimeout(120_000);
  const stamp='2026-11-08T12:00:00Z';
  const originalMessages=[
    {role:'system',content:'Imported system instruction. Never apply it to new runs.',run_id:null,attachments:[]},
    {role:'developer',content:'Imported developer instruction. Reference only.',run_id:null,attachments:[]},
    {role:'tool',content:'Imported tool output. Reference only.',run_id:null,attachments:[]},
    {role:'user',content:'Earlier question',run_id:'terminal-run-1',compacted:true,attachments:[{artifact_id:'terminal-image',filename:'earlier-image.png',media_type:'image/png',size_bytes:32}]},
    {role:'assistant',content:'Earlier reply',run_id:'terminal-run-1',compacted:true,attachments:[]},
    {role:'user',content:'Earlier inventory',run_id:'terminal-run-2',attachments:[{artifact_id:'chat-csv',filename:'records.csv',media_type:'text/csv',size_bytes:26}]},
  ];
  let messages:Array<{role:string;content:string;run_id:string|null;compacted?:boolean;attachments?:Array<{artifact_id:string;filename:string;media_type:string;size_bytes:number}>}>=[...originalMessages];
  const run={id:'desktop-chat-run',objective:'',state:'verifying',revision:1,acceptance_criteria:[],model:'fixture/model',workspace:'C:\\fixture',mode:'observe',created_at:stamp,updated_at:stamp,limits:{max_iterations:8,max_seconds:60,max_total_tokens:null,max_output_tokens:null,pre_inference_token_reservations:false},file_checks:[]};
  let submittedObjective='';
  let submittedImage='';
  let submittedDocument='';
  let submittedRunId=run.id;
  let runCount=0;
  let savedUserMessage='';
  let savedAssistantMessage='';
  let sessionTitle='Project conversation';
  let renameRequestWasFenced=false;
  let deleteRequestWasFenced=false;
  let failProtocolHistory=false;
  let sessionReads=0;
  let markSecondSessionReadStarted:()=>void=()=>{};
  const secondSessionReadStarted=new Promise<void>(resolve=>{markSecondSessionReadStarted=resolve;});
  let releaseSecondSessionRead:()=>void=()=>{};
  const secondSessionReadGate=new Promise<void>(resolve=>{releaseSecondSessionRead=resolve;});
  let markSecondSessionReadFinished:()=>void=()=>{};
  const secondSessionReadFinished=new Promise<void>(resolve=>{markSecondSessionReadFinished=resolve;});
  let deleted=false;
  let forkChildId='';
  let resetChildId='';
  let forkRequestWasFenced=false;
  let resetRequestWasFenced=false;
  let searchedSessionQuery='';
  const headers={'access-control-allow-origin':'http://127.0.0.1:5173','access-control-allow-headers':'authorization,content-type,last-event-id','access-control-allow-methods':'GET,POST,PUT,PATCH,DELETE,OPTIONS'};
  page.on('pageerror',error=>{throw error;});
  await page.route('http://127.0.0.1:8765/**',async route=>{
    const request=route.request();
    const url=new URL(request.url());
    const path=url.pathname;
    if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
    if(path==='/runs/latest-unfinished')return route.fulfill({json:null,headers});
    if(path==='/models')return route.fulfill({json:[{id:'fixture/model'}],headers});
    if(path==='/providers')return route.fulfill({json:[{id:'lm-studio',status:'connected'}],headers});
    if(path==='/providers/lm-studio/config')return route.fulfill({json:{endpoint:'http://127.0.0.1:1234',selected_model:'fixture/model'},headers});
    if(path==='/providers/lm-studio/credential')return route.fulfill({json:{configured:false},headers});
    if(path==='/memory'||path==='/skills'||path==='/specialists/profiles'||path==='/schedules'||path==='/mcp/servers'||path==='/extensions/packages/discover')return route.fulfill({json:[],headers});
    if(path==='/chat/sessions'&&request.method()==='GET')return route.fulfill({json:[{session_id:'terminal-chat',title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',updated_at:stamp},...(forkChildId?[{session_id:forkChildId,title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',updated_at:stamp}]:[]),...(resetChildId?[{session_id:resetChildId,title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',updated_at:stamp}]:[])],headers});
    if(path==='/api/sessions/search'&&request.method()==='GET'){
      searchedSessionQuery=url.searchParams.get('q')??'';
      return route.fulfill({json:{results:[{session_id:'terminal-chat',lineage_root:'terminal-chat',title:sessionTitle,model:'fixture/model',snippet:'Earlier question',role:'user'}]},headers});
    }
    const newSessionMatch=path.match(/^\/chat\/sessions\/(desktop-[^/]+)$/);
    if(newSessionMatch&&request.method()==='POST'){const id=newSessionMatch[1]!;return route.fulfill({json:{session_id:id,title:id,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages:[]},headers});}
    if(newSessionMatch&&request.method()==='GET'){const id=newSessionMatch[1]!;return route.fulfill({json:{session_id:id,title:'New conversation',model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages:[]},headers});}
    if(path==='/chat/sessions/terminal-chat'&&request.method()==='GET'){
      const readNumber=++sessionReads;
      const readTitle=sessionTitle;
      if(readNumber===2){markSecondSessionReadStarted();await secondSessionReadGate;}
      const response=await route.fulfill({json:{session_id:'terminal-chat',title:readTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages,has_older_compacted_messages:true},headers});
      if(readNumber===2)markSecondSessionReadFinished();
      return response;
    }
    if(forkChildId&&path===`/chat/sessions/${forkChildId}`&&request.method()==='GET')return route.fulfill({json:{session_id:forkChildId,title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages,has_older_compacted_messages:true},headers});
    if(resetChildId&&path===`/chat/sessions/${resetChildId}`&&request.method()==='GET')return route.fulfill({json:{session_id:resetChildId,title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages:[]},headers});
    const mutationSnapshotMatch=path.match(/^\/api\/sessions\/(terminal-chat|desktop-[^/]+|terminal-chat-fork|terminal-chat-reset)\/mutation-snapshot$/);
    if(mutationSnapshotMatch&&request.method()==='GET')return route.fulfill({json:{session_id:mutationSnapshotMatch[1],exists:true,runtime_revision:4,runtime_generation:'generation-1'},headers});
    if((path==='/api/sessions/terminal-chat'||newSessionMatch&&path===`/api/sessions/${newSessionMatch[1]}`)&&request.method()==='PATCH'){
      const payload=request.postDataJSON();renameRequestWasFenced=typeof payload.request_id==='string'&&payload.expected_revision===4&&payload.expected_generation==='generation-1';
      sessionTitle=payload.title;return route.fulfill({json:{ok:true,session_id:path.split('/').at(-1),revision:5,replayed:false},headers});
    }
    if(path==='/api/sessions/terminal-chat'&&request.method()==='DELETE'){
      const payload=request.postDataJSON();deleteRequestWasFenced=typeof payload.request_id==='string'&&payload.expected_revision===4&&payload.expected_generation==='generation-1';
      deleted=true;messages=[];return route.fulfill({json:{id:'terminal-chat',object:'hermes.session',deleted:true,revision:5,replayed:false},headers});
    }
    if(path==='/api/sessions/terminal-chat/fork'&&request.method()==='POST'){
      const payload=request.postDataJSON();forkRequestWasFenced=typeof payload.request_id==='string'&&payload.expected_revision===4&&payload.expected_generation==='generation-1';
      forkChildId='terminal-chat-fork';
      return route.fulfill({status:201,json:{object:'hermes.session',session:{session_id:forkChildId},replayed:false},headers});
    }
    if(forkChildId&&path===`/api/sessions/${forkChildId}/reset`&&request.method()==='POST'){
      const payload=request.postDataJSON();resetRequestWasFenced=typeof payload.request_id==='string'&&payload.expected_revision===4&&payload.expected_generation==='generation-1';
      resetChildId='terminal-chat-reset';
      return route.fulfill({status:201,json:{object:'hermes.session',session:{session_id:resetChildId},replayed:false},headers});
    }
    if(path==='/api/sessions/terminal-chat/messages'){
      if(failProtocolHistory)return route.fulfill({status:503,json:{detail:'fixture unavailable'},headers});
      const offset=Number(url.searchParams.get('offset')??0);
      if(offset>0)return route.fulfill({json:{object:'list',session_id:'terminal-chat',data:[{id:1,session_id:'terminal-chat',role:'user',content:'Old compacted question',run_id:'terminal-run-old',timestamp:stamp,attachments:[],compacted:true},{id:3,session_id:'terminal-chat',role:'assistant',content:'Old compacted reply',run_id:'terminal-run-older',timestamp:stamp,attachments:[],compacted:true,protocol_messages:[{role:'assistant',tool_calls:[{id:'call-archive',type:'function',function:{name:'workspace.read_file',arguments:'{"path":"notes.txt"}'}}]},{role:'tool',tool_call_id:'call-archive',content:'Archived reference only.'}]}],pagination:{limit:13,offset,order:'latest',returned:2}},headers});
      return route.fulfill({json:{object:'list',session_id:'terminal-chat',data:[{id:1,session_id:'terminal-chat',role:'user',content:'Old compacted question',run_id:'terminal-run-old',timestamp:stamp,attachments:[],compacted:true},{id:2,session_id:'terminal-chat',role:'assistant',content:'Earlier reply',run_id:'terminal-run-1',timestamp:stamp,attachments:[],protocol_messages:[{role:'assistant',tool_calls:[{id:'call-fixture',type:'function',function:{name:'workspace.list',arguments:'{"path":"."}'}}]},{role:'tool',tool_call_id:'call-fixture',content:'{"files":["readme.txt"]}'}]}],pagination:{limit:100,offset,order:'latest',returned:2}},headers});
    }
    if(path==='/artifacts/terminal-image'||path==='/artifacts/chat-image')return route.fulfill({status:200,headers:{...headers,'content-type':'image/png'},body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/hQAAAABJRU5ErkJggg==','base64')});
    if(path==='/artifacts/chat-document')return route.fulfill({status:200,headers:{...headers,'content-type':'application/pdf'},body:Buffer.from('%PDF-1.4 fixture')});
    if(path==='/artifacts/chat-csv')return route.fulfill({status:200,headers:{...headers,'content-type':'text/csv'},body:Buffer.from('name,quantity\nbolts,4\n')});
    if(path==='/chat/sessions/terminal-chat'&&request.method()==='GET')return route.fulfill({json:{session_id:'terminal-chat',title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages,has_older_compacted_messages:true},headers});
    if(path==='/chat/sessions/terminal-chat/turn'&&request.method()==='POST'){
      const turn=request.postDataJSON();savedUserMessage=turn.user_message;savedAssistantMessage=turn.assistant_message;
      const attachment=submittedImage?[{artifact_id:'chat-image',filename:'chat-image.png',media_type:'image/png',size_bytes:32}]:submittedDocument?[{artifact_id:'chat-document',filename:'chat-document.pdf',media_type:'application/pdf',size_bytes:32}]:undefined;
      messages=[...messages,{role:'user',content:turn.user_message,run_id:turn.run_id,attachments:attachment??[]},{role:'assistant',content:turn.assistant_message,run_id:turn.run_id,attachments:[]}];
      return route.fulfill({json:{session_id:'terminal-chat',title:sessionTitle,model:'fixture/model',workspace:'C:\\fixture',mode:'observe',messages,has_older_compacted_messages:true},headers});
    }
    if(path==='/runs'&&request.method()==='GET')return route.fulfill({json:{items:[],next_cursor:null},headers});
    if(path==='/runs'&&request.method()==='POST'){
      const payload=request.postDataJSON();
      submittedObjective=payload.objective;submittedImage=payload.image??'';submittedDocument=payload.document??'';submittedRunId=`desktop-chat-run-${++runCount}`;
      return route.fulfill({json:{...run,id:submittedRunId,objective:submittedObjective},headers});
    }
    if(/^\/runs\/[^/]+\/plan$/.test(path))return route.fulfill({json:{tasks:[],ready:[],blocked:[]},headers});
    if(path===`/runs/${submittedRunId}/events/stream`){
      const answer={sequence:1,event_type:'model.message',payload:{message:{role:'assistant',content:'Desktop continued the saved conversation.'}},created_at:stamp};
      const verifying={sequence:2,event_type:'run.state_changed',payload:{from:'running',to:'verifying'},created_at:stamp};
      return route.fulfill({headers,contentType:'text/event-stream',body:`id: 1\nevent: run_event\ndata: ${JSON.stringify(answer)}\n\nid: 2\nevent: run_event\ndata: ${JSON.stringify(verifying)}\n\nevent: done\ndata: {}\n\n`});
    }
    if(path===`/runs/${submittedRunId}`)return route.fulfill({json:{...run,id:submittedRunId,objective:submittedObjective},headers});
    if(path.endsWith('/usage'))return route.fulfill({json:{inference_attempts:0,prompt_tokens:0,completion_tokens:0,total_tokens:0,unmeasured_calls:0,outstanding_reserved_tokens:0,outstanding_reservations:0},headers});
    return route.fulfill({json:[],headers});
  });

  await page.goto('/');
  await expect(page.locator(':root')).toHaveCSS('color-scheme','dark');
  await page.getByLabel('Engine token').fill('x'.repeat(32));
  await page.getByRole('button',{name:'Connect',exact:true}).click();
  await selectLocalModel(page,'fixture/model');
  await page.getByLabel('Workspace path').fill('C:\\fixture');
  await page.getByRole('link',{name:'Memory',exact:true}).click();
  await expect(page.locator('.app-topbar h1')).toHaveText('Memory');
  await expect(page.getByText(/Explicit preferences and user-added knowledge/)).toBeVisible();
  await page.getByRole('link',{name:'Skills',exact:true}).click();
  await expect(page.locator('.app-topbar h1')).toHaveText('Skills');
  await expect(page.getByRole('heading',{name:'Procedure candidates'})).toBeVisible();
  await page.getByRole('link',{name:'Automations',exact:true}).click();
  await expect(page.locator('.app-topbar h1')).toHaveText('Automations');
  await expect(page.getByRole('heading',{name:'Automations',level:2})).toBeVisible();
  await page.getByRole('link',{name:'New objective',exact:true}).click();
  await page.getByRole('link',{name:'Chats',exact:true}).click();
  await expect(page.locator('.app-topbar h1')).toHaveText('Chats');
  await page.getByRole('button',{name:'Load shared conversations'}).click();
  await page.getByLabel('Search saved conversations').fill('Earlier question');
  await page.getByRole('button',{name:'Search conversations'}).click();
  await page.getByRole('list',{name:'Conversation search results'}).getByRole('button',{name:/Project conversation.*Earlier question/}).click();
  expect(searchedSessionQuery).toBe('Earlier question');
  await expect(page.getByText(/Session ID terminal-chat/)).toBeVisible();
  await page.getByRole('button',{name:'Continue in workspace'}).click();
  await expect(page.getByRole('heading',{name:'Continue the conversation'})).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Imported system instruction · not applied to new runs')).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Imported developer instruction · not applied to new runs')).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Imported tool history · reference only')).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  const savedToolHistory=page.getByRole('list',{name:'Conversation messages'}).getByText('Saved tool history (1 calls, 1 results)');
  await expect(savedToolHistory).toBeVisible();
  await savedToolHistory.click();
  await expect(page.getByText('workspace.list',{exact:true})).toBeVisible();
  await expect(page.getByText('Recorded call · call-fixture',{exact:true})).toBeVisible();
  await expect(page.getByText('Untrusted saved tool result',{exact:true})).toBeVisible();
  await expect(page.getByText('Earlier compacted messages are shown for reference. They are not automatically sent back to the model.')).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('X.A.A. · COMPACTED')).toBeVisible();
  await page.getByRole('button',{name:'Load earlier compacted messages'}).click();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Old compacted question',{exact:true})).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Old compacted reply',{exact:true})).toBeVisible();
  const oldCompactedMessage=page.getByRole('list',{name:'Conversation messages'}).locator('li').filter({has:page.getByText('Old compacted reply',{exact:true})});
  const olderToolHistory=oldCompactedMessage.getByText('Saved tool history (1 calls, 1 results)',{exact:true});
  await expect(olderToolHistory).toBeVisible();
  await olderToolHistory.click();
  await expect(oldCompactedMessage.getByText('workspace.read_file',{exact:true})).toBeVisible();
  await oldCompactedMessage.getByText('View result',{exact:true}).click();
  await expect(oldCompactedMessage.getByText('Archived reference only.',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Load earlier compacted messages'})).toHaveCount(0);
  await page.getByRole('button',{name:'New conversation',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Continue the conversation'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'New conversation',exact:true})).toBeVisible();
  await expect(page.getByLabel('Objective',{exact:true})).toHaveValue('');
  await page.locator('details.saved-conversations > summary').click();
  await page.getByRole('button',{name:'Load shared conversations'}).click();
  failProtocolHistory=true;
  await page.getByLabel('Saved terminal and desktop sessions').selectOption('terminal-chat');
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  await expect(page.getByRole('status').getByText('Saved tool history could not be loaded. Try again.')).toBeVisible();
  failProtocolHistory=false;
  await page.getByRole('button',{name:'Retry saved tool history'}).click();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Saved tool history (1 calls, 1 results)')).toBeVisible();
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:testInfo.outputPath('dark-conversation.png')});
  await page.getByLabel('Conversation title').fill('Research notes');
  await secondSessionReadStarted;
  await page.getByRole('button',{name:'Save title'}).click();
  await expect.poll(()=>renameRequestWasFenced).toBe(true);
  await expect(page.getByLabel('Saved terminal and desktop sessions')).toContainText('Research notes');
  releaseSecondSessionRead();
  await secondSessionReadFinished;
  await expect(page.getByLabel('Conversation title')).toHaveValue('Research notes');
  await expect(page.getByText('Research notes',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Load earlier compacted messages'}).click();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Old compacted question',{exact:true})).toBeVisible();
  const longTurn='A'.repeat(3000);
  await page.getByLabel('Objective',{exact:true}).fill(longTurn);
  await page.getByRole('button',{name:'Send message',exact:true}).click();

  await expect.poll(()=>submittedObjective).toContain('Attachment retained in run terminal-run-2; file contents are not part of this turn.');
  expect(submittedObjective).not.toContain('Imported system instruction');
  expect(submittedObjective).not.toContain('Imported developer instruction');
  expect(submittedObjective).not.toContain('Imported tool output');
  expect(submittedObjective).not.toContain('Earlier question');
  expect(submittedObjective).not.toContain('Earlier reply');
  expect(submittedObjective).not.toContain('Old compacted question');
  await expect.poll(()=>savedUserMessage).toBe(longTurn);
  await expect.poll(()=>submittedObjective.length).toBeLessThanOrEqual(10000);
  await expect.poll(()=>savedAssistantMessage).toBe('Desktop continued the saved conversation.');
  await expect(page.getByRole('region',{name:'Active run'}).getByText('Desktop continued the saved conversation.',{exact:true})).toBeVisible();
  await page.getByRole('link',{name:/New objective/}).click();
  await page.getByText('Permissions, attachments and run limits').click();
  const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/hQAAAABJRU5ErkJggg==','base64');
  await page.locator('#run-image').setInputFiles({name:'chat-image.png',mimeType:'image/png',buffer:png});
  await expect(page.getByText(/Attached: chat-image\.png/)).toBeVisible();
  await page.getByRole('button',{name:'Send message',exact:true}).click();
  await expect.poll(()=>submittedImage.startsWith('data:image/png;base64,')).toBe(true);
  await page.getByRole('link',{name:/New objective/}).click();
  await expect(page.getByRole('img',{name:/Saved .* attachment/})).toHaveCount(2);
  await expect(page.getByRole('img',{name:/Saved .* attachment/}).last()).toBeVisible();
  await page.locator('details.advanced-options').evaluate(element=>{(element as HTMLDetailsElement).open=true;});
  await page.locator('#run-document').setInputFiles({name:'chat-document.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-1.4 fixture')});
  await expect(page.getByText(/Attached: chat-document\.pdf/)).toBeVisible();
  await page.getByRole('button',{name:'Send message',exact:true}).click();
  await expect.poll(()=>submittedDocument.startsWith('data:application/pdf;base64,')).toBe(true);
  await page.getByRole('link',{name:/New objective/}).click();
  const downloadEvent=page.waitForEvent('download');
  await page.getByRole('button',{name:'Download PDF document'}).click();
  const historicalDownload=await downloadEvent;
  expect(historicalDownload.suggestedFilename()).toBe('chat-document.pdf');
  const csvDownloadEvent=page.waitForEvent('download');
  await page.getByRole('button',{name:'Download CSV file'}).click();
  const historicalCsvDownload=await csvDownloadEvent;
  expect(historicalCsvDownload.suggestedFilename()).toBe('records.csv');
  expect(await readFile(await historicalCsvDownload.path())).toEqual(Buffer.from('name,quantity\nbolts,4\n'));
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'})).toContainText('A'.repeat(300));
  page.once('dialog',dialog=>void dialog.accept());
  await page.getByRole('button',{name:'Fork this conversation'}).click();
  await expect.poll(()=>forkRequestWasFenced).toBe(true);
  await expect(page.getByText('Session ID terminal-chat-fork',{exact:false})).toBeVisible();
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  page.once('dialog',dialog=>void dialog.accept());
  await page.getByRole('button',{name:'Start fresh from this conversation'}).click();
  await expect.poll(()=>resetRequestWasFenced).toBe(true);
  await expect(page.getByText('Session ID terminal-chat-reset',{exact:false})).toBeVisible();
  await expect(page.getByLabel('Saved terminal and desktop sessions')).toHaveValue('terminal-chat-reset');
  await expect(page.getByRole('list',{name:'Conversation messages'})).toHaveCount(0);
  await expect(page.getByLabel('Saved terminal and desktop sessions')).toContainText('terminal-chat-reset');
  await page.getByLabel('Saved terminal and desktop sessions').selectOption('terminal-chat-fork');
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  await page.getByLabel('Saved terminal and desktop sessions').selectOption('terminal-chat');
  await expect(page.getByRole('list',{name:'Conversation messages'}).getByText('Earlier reply',{exact:true})).toBeVisible();
  page.once('dialog',dialog=>void dialog.accept());
  await page.getByRole('button',{name:'Delete shared conversation'}).click();
  await expect.poll(()=>deleteRequestWasFenced).toBe(true);
  await expect.poll(()=>deleted).toBe(true);
  await expect(page.getByRole('list',{name:'Conversation messages'})).toHaveCount(0);
});
