import {expect,test} from '@playwright/test';
import {navigateMainSection} from './navigation';
import {visibleTextContrastFailures} from './accessibility';

async function visibleUnnamedControls(panel:import('@playwright/test').Locator){
  return panel.evaluate(root=>Array.from(root.querySelectorAll<HTMLElement>('a[href],button,input:not([type="hidden"]),select,textarea,summary,[role="button"],[role="link"]'))
    .filter(element=>{
      if(!element.getClientRects().length||element.closest('[aria-hidden="true"]'))return false;
      const style=getComputedStyle(element);
      return style.display!=='none'&&style.visibility!=='hidden'&&Number(style.opacity)!==0;
    })
    .map(element=>{
      const labelledBy=element.getAttribute('aria-labelledby')?.split(/\s+/).map(id=>document.getElementById(id)?.textContent?.trim()??'').filter(Boolean).join(' ');
      const ariaLabel=element.getAttribute('aria-label')?.trim();
      const labels='labels' in element?Array.from((element as HTMLInputElement).labels??[]).map(label=>label.textContent?.trim()??'').filter(Boolean).join(' '):'';
      return {tag:element.tagName,text:(labelledBy||ariaLabel||labels||element.textContent?.trim()||element.getAttribute('title')?.trim()||'').slice(0,100)};
    })
    .filter(control=>!control.text));
}

test('save Telegram token securely, pair an account and clear the credential',async({page})=>{
  const errors:string[]=[];const requests:any[]=[];
  let status:any={configured:false,bot_username:null,linked_users:0,allowed_group_ids:[],processed_updates:0,deliveries:{},unknown_deliveries:[]};
  let emailStatus:any={configured:false,address:null,processed_messages:0,deliveries:{},unknown_deliveries:[]};
  let ntfyStatus:any={configured:false,server_url:null,topic:null,publish_topic:null,deliveries:{},unknown_deliveries:[]};
  let ircStatus:any={configured:false,connected:false,server:null,port:null,nickname:null,sasl_account:null,channels:[],allowed_accounts:[],deliveries:{},unknown_deliveries:[]};
  let webhookStatus:any={configured:false};
  let webhookRoutes:any[]=[];
  let lineStatus:any={configured:false,image_ingress_configured:false,media_ingress_configured:false,allowed_user_count:0,allowed_group_count:0,allowed_room_count:0,reply_enabled:false,push_fallback_enabled:false,reply_delivery_counts:{},unknown_replies:[],webhook_path:'/webhooks/line'};
  let a2aStatus:any={configured:false};
  let a2aListener:any={enabled:false,bind_address:'127.0.0.1',port:8766,allow_network:false,listening:false};
  let a2aOutboundPeers:any[]=[];
  let a2aOutboundTasks:any[]=[];
  let a2aOutboundSendCount=0;
  let a2aOutboundImageDataUrl='';
  let a2aOutboundDocumentDataUrl='';
  let a2aOutboundAudioDataUrl='';
  let identityBindings:any[]=[
    {id:'telegram-binding',channel:'telegram',account_id:'bot-1',external_identity:'456',session_id:'telegram-session',session_channel:'telegram',identity_link_id:null,authorized:true,title:'Telegram history',link_created_at:null},
    {id:'email-binding',channel:'email',account_id:'mailbox-1',external_identity:'owner@example.test',session_id:'email-session',session_channel:'email',identity_link_id:null,authorized:true,title:'Email history',link_created_at:null},
    {id:'cli-binding',channel:'cli',account_id:'bot-2',external_identity:'3001',session_id:'cli-session',session_channel:'cli',identity_link_id:null,authorized:true,title:'CLI history',link_created_at:null},
    {id:'webhook-binding',channel:'webhook',account_id:'endpoint-1',external_identity:'sender-1',session_id:'webhook-session',session_channel:'webhook',identity_link_id:null,authorized:true,title:'Webhook history',link_created_at:null},
  ];
  let identityLinkId='';
  let sourceIdentityLinkId='';
  await page.on('pageerror',error=>errors.push(error.message));
  await page.route('http://127.0.0.1:8765/**',async route=>{
    const request=route.request(),url=new URL(request.url()),path=url.pathname;
    const headers={'access-control-allow-origin':'http://127.0.0.1:5173','access-control-allow-headers':'authorization,content-type,last-event-id','access-control-allow-methods':'GET,POST,PUT,DELETE,OPTIONS'};
    if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
    expect(request.headers()['authorization']).toBe(`Bearer ${'x'.repeat(32)}`);
    if(path==='/runs/latest-unfinished')return route.fulfill({json:null,headers});
    if(path==='/models')return route.fulfill({json:[{id:'fixture/model'}],headers});
    if(path==='/providers')return route.fulfill({json:[{id:'lm-studio',status:'connected'}],headers});
    if(path==='/providers/lm-studio/config')return route.fulfill({json:{endpoint:'http://127.0.0.1:1234',selected_model:null},headers});
    if(path==='/providers/lm-studio/credential')return route.fulfill({json:{configured:false},headers});
    if(path==='/runs')return route.fulfill({json:{items:[],next_cursor:null},headers});
    if(path==='/channels/identity-bindings'&&request.method()==='GET')return route.fulfill({json:identityBindings,headers});
    if(path==='/channels/identity-links'&&request.method()==='POST'){
      const body=request.postDataJSON(),source=body.binding_ids.includes('cli-binding');
      if(!source){expect(body.binding_ids).toEqual(['telegram-binding','email-binding']);expect(body.shared_history_binding_id).toBe('telegram-binding');}
      identityLinkId=identityLinkId||'shared-identity-link';sourceIdentityLinkId=source?'source-identity-link':sourceIdentityLinkId;
      const selected=identityBindings.find(binding=>binding.id===body.shared_history_binding_id),linkId=source?sourceIdentityLinkId:identityLinkId;
      identityBindings=identityBindings.map(binding=>body.binding_ids.includes(binding.id)?{...binding,identity_link_id:linkId,session_id:selected.session_id,session_channel:selected.session_channel}:binding);
      return route.fulfill({status:201,json:{id:linkId,shared_history_binding_id:body.shared_history_binding_id},headers});
    }
    if(path==='/channels/identity-links/shared-identity-link/members'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({binding_id:'cli-binding',confirmed:true});
      identityBindings=identityBindings.map(binding=>binding.id==='cli-binding'?{...binding,identity_link_id:identityLinkId,session_id:'telegram-session',session_channel:'telegram'}:binding);
      return route.fulfill({status:201,json:{link_id:identityLinkId,binding_id:'cli-binding',shared_session_id:'telegram-session'},headers});
    }
    if(path==='/channels/identity-links/shared-identity-link/merge'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({source_link_id:'source-identity-link',confirmed:true});
      identityBindings=identityBindings.map(binding=>binding.identity_link_id===sourceIdentityLinkId?{...binding,identity_link_id:identityLinkId,session_id:'telegram-session',session_channel:'telegram'}:binding);
      return route.fulfill({json:{target_link_id:identityLinkId,source_link_id:sourceIdentityLinkId,merged_bindings:2,shared_session_id:'telegram-session',retained_source_session_id:'cli-session'},headers});
    }
    if(path==='/channels/identity-links/shared-identity-link'&&request.method()==='DELETE'){
      expect(request.postDataJSON()).toEqual({confirmed:true});
      identityBindings=identityBindings.map((binding,index)=>({...binding,identity_link_id:null,session_id:`unlinked-session-${index}`,session_channel:binding.channel}));
      return route.fulfill({json:{unlinked_bindings:4},headers});
    }
    if(path==='/memory'||path==='/memory/export')return route.fulfill({json:[],headers});
    if(path.startsWith('/execution/'))return route.fulfill({json:[],headers});
    if(path==='/channels/telegram'&&request.method()==='GET')return route.fulfill({json:status,headers});
    if(path==='/channels/telegram/credential'&&request.method()==='PUT'){
      const body=request.postDataJSON();requests.push(body);expect(body.token).toBe('123456:telegram-test-secret');
      status={configured:true,bot_username:'xaa_test_bot',linked_users:0,allowed_group_ids:[],processed_updates:2,deliveries:{unknown:1},unknown_deliveries:[{update_id:17,user_id:'456',chat_id:'456',topic_id:0,run_id:'fixture-run',updated_at:'2026-11-08T12:00:00Z'}]};
      return route.fulfill({json:status,headers});
    }
    if(path==='/channels/telegram/deliveries/17/reconcile'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({resolution:'retry',confirmed_destination_checked:true});
      status={...status,deliveries:{pending:1},unknown_deliveries:[]};
      return route.fulfill({json:status,headers});
    }
    if(path==='/channels/telegram/credential'&&request.method()==='DELETE'){
      status={configured:false,bot_username:null,linked_users:0,allowed_group_ids:[],processed_updates:0,deliveries:{},unknown_deliveries:[]};
      return route.fulfill({json:status,headers});
    }
    if(path==='/channels/telegram/pairing'&&request.method()==='POST'){
      status={...status,linked_users:1};
      return route.fulfill({status:201,json:{code:'one-time-pair-code',expires_at:'2030-01-01T12:05:00Z'},headers});
    }
    if(path==='/channels/telegram/links'&&request.method()==='DELETE'){
      status={...status,linked_users:0};
      return route.fulfill({json:{revoked_users:1,linked_users:0},headers});
    }
    if(path==='/channels/email'&&request.method()==='GET')return route.fulfill({json:emailStatus,headers});
    if(path==='/channels/email/credential'&&request.method()==='PUT'){
      const body=request.postDataJSON();requests.push(body);expect(body.password).toBe('email-app-password');expect(body.authserv_id).toBe('mx.example.test');
      emailStatus={configured:true,address:'agent@example.test',processed_messages:1,deliveries:{unknown:1},unknown_deliveries:[{uid_validity:'77',uid:'3',sender:'owner@example.test',run_id:'email-fixture-run',updated_at:'2026-11-08T12:00:00Z'}]};
      return route.fulfill({json:emailStatus,headers});
    }
    if(path==='/channels/email/deliveries/77/3/reconcile'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({resolution:'retry',confirmed_destination_checked:true});
      emailStatus={...emailStatus,deliveries:{pending:1},unknown_deliveries:[]};
      return route.fulfill({json:emailStatus,headers});
    }
    if(path==='/channels/email/credential'&&request.method()==='DELETE'){
      emailStatus={configured:false,address:null,processed_messages:0,deliveries:{}};
      return route.fulfill({json:emailStatus,headers});
    }
    if(path==='/channels/ntfy'&&request.method()==='GET')return route.fulfill({json:ntfyStatus,headers});
    if(path==='/channels/ntfy/credential'&&request.method()==='PUT'){
      const body=request.postDataJSON();requests.push(body);
      expect(body.server_url).toBe('https://ntfy.example.test');expect(body.topic).toBe('xaa-private');
      expect(body.publish_topic).toBe('xaa-replies');expect(body.read_token).toBe('read-token');expect(body.publish_token).toBe('publish-token');
      ntfyStatus={configured:true,server_url:body.server_url,topic:body.topic,publish_topic:body.publish_topic,deliveries:{unknown:1},unknown_deliveries:[{message_id:'reply-17',run_id:'ntfy-run',updated_at:'2026-11-08T12:00:00Z'}]};
      return route.fulfill({json:ntfyStatus,headers});
    }
    if(path==='/channels/ntfy/deliveries/reply-17/reconcile'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({resolution:'delivered',confirmed_destination_checked:true});
      ntfyStatus={...ntfyStatus,deliveries:{sent:1},unknown_deliveries:[]};return route.fulfill({json:ntfyStatus,headers});
    }
    if(path==='/channels/ntfy/credential'&&request.method()==='DELETE'){
      ntfyStatus={configured:false,server_url:null,topic:null,publish_topic:null,deliveries:{},unknown_deliveries:[]};return route.fulfill({json:ntfyStatus,headers});
    }
    if(path==='/channels/irc'&&request.method()==='GET')return route.fulfill({json:ircStatus,headers});
    if(path==='/channels/irc/credential'&&request.method()==='PUT'){
      const body=request.postDataJSON();requests.push(body);
      expect(body.server).toBe('irc.example.test');expect(body.port).toBe(6697);
      expect(body.sasl_account).toBe('xaa-bot');expect(body.sasl_password).toBe('sasl-test-password');
      expect(body.channels).toEqual(['#xaa']);expect(body.allowed_accounts).toEqual(['alice']);
      ircStatus={configured:true,connected:false,server:body.server,port:body.port,nickname:body.nickname,sasl_account:body.sasl_account,channels:body.channels,allowed_accounts:body.allowed_accounts,deliveries:{unknown:1},unknown_deliveries:[{message_id:'irc-msg-1',run_id:'irc-run',updated_at:'2026-11-08T12:00:00Z'}]};
      return route.fulfill({json:ircStatus,headers});
    }
    if(path==='/channels/irc/credential'&&request.method()==='DELETE'){
      ircStatus={configured:false,connected:false,server:null,port:null,nickname:null,sasl_account:null,channels:[],allowed_accounts:[],deliveries:{},unknown_deliveries:[]};
      return route.fulfill({json:ircStatus,headers});
    }
    if(path==='/channels/irc/deliveries/irc-msg-1/reconcile'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({resolution:'delivered',confirmed_destination_checked:true});
      ircStatus={...ircStatus,deliveries:{sent:1},unknown_deliveries:[]};return route.fulfill({json:ircStatus,headers});
    }
    if(path==='/channels/webhook'&&request.method()==='GET')return route.fulfill({json:webhookStatus,headers});
    if(path==='/channels/line'&&request.method()==='GET')return route.fulfill({json:lineStatus,headers});
    if(path==='/channels/line'&&request.method()==='PUT'){
      const body=request.postDataJSON();expect(body.channel_secret).toBe('line-channel-secret-that-is-long-enough');expect(body.channel_access_token).toBe('line-access-token-that-is-long-enough');expect(body.allowed_user_ids).toEqual(['Uaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa']);expect(body.allowed_group_ids).toEqual(['Cbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb']);expect(body.allowed_room_ids).toEqual(['Reeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee']);expect(body.reply_enabled).toBe(true);expect(body.push_fallback_enabled).toBe(true);
      lineStatus={configured:true,image_ingress_configured:true,media_ingress_configured:true,allowed_user_count:1,allowed_group_count:1,allowed_room_count:1,reply_enabled:true,push_fallback_enabled:true,reply_delivery_counts:{},unknown_replies:[],webhook_path:'/webhooks/line'};return route.fulfill({json:lineStatus,headers});
    }
    if(path==='/channels/line'&&request.method()==='DELETE'){
      lineStatus={configured:false,image_ingress_configured:false,media_ingress_configured:false,allowed_user_count:0,allowed_group_count:0,allowed_room_count:0,reply_enabled:false,push_fallback_enabled:false,reply_delivery_counts:{},unknown_replies:[],webhook_path:'/webhooks/line'};return route.fulfill({json:lineStatus,headers});
    }
    if(path==='/channels/webhook/routes'&&request.method()==='GET')return route.fulfill({json:webhookRoutes,headers});
    if(path==='/channels/webhook/routes'&&request.method()==='POST'){
      const body=request.postDataJSON();const created={...body,configured:true,created_at:new Date().toISOString(),secret:'route-specific-secret-that-is-long-enough'};webhookRoutes=[created];
      return route.fulfill({status:201,json:created,headers});
    }
    if(path==='/channels/webhook/routes/support-inbox/credential'&&request.method()==='POST'){
      const rotated={...webhookRoutes[0],secret:'rotated-route-secret-that-is-long-enough'};webhookRoutes=[rotated];
      return route.fulfill({json:rotated,headers});
    }
    if(path.startsWith('/channels/webhook/routes/')&&request.method()==='DELETE'){
      webhookRoutes=webhookRoutes.filter(item=>`/channels/webhook/routes/${item.id}`!==path);return route.fulfill({status:204,headers});
    }
    if(path==='/channels/webhook/credential'&&request.method()==='POST'){
      webhookStatus={configured:true};
      return route.fulfill({json:{configured:true,secret:'one-time-webhook-secret-which-is-long-enough'},headers});
    }
    if(path==='/channels/webhook/credential'&&request.method()==='DELETE'){
      webhookStatus={configured:false};
      return route.fulfill({json:webhookStatus,headers});
    }
    if(path==='/channels/a2a'&&request.method()==='GET')return route.fulfill({json:a2aStatus,headers});
    if(path==='/channels/a2a/listener'&&request.method()==='GET')return route.fulfill({json:a2aListener,headers});
    if(path==='/channels/a2a/peers'&&request.method()==='GET')return route.fulfill({json:a2aOutboundPeers,headers});
    if(path==='/channels/a2a/outbound-tasks'&&request.method()==='GET')return route.fulfill({json:a2aOutboundTasks,headers});
    if(path==='/channels/a2a/peers'&&request.method()==='POST'){
      const body=request.postDataJSON();expect(body.name).toBe('Fixture peer');expect(body.agent_card_url).toBe('https://agent.example.test/.well-known/agent-card.json');expect(body.bearer_token).toBe('p'.repeat(40));
      const peer={id:'fixture-peer',name:body.name,agent_card_url:body.agent_card_url,configured:true,created_at:new Date().toISOString()};a2aOutboundPeers=[peer];
      return route.fulfill({status:201,json:peer,headers});
    }
    if(path==='/channels/a2a/peers/fixture-peer/tasks'&&request.method()==='POST'){
      const body=request.postDataJSON();a2aOutboundSendCount++;expect(body.text).toBe(a2aOutboundSendCount===3?'Listen to the fixture recording.':'Review the fixture task.');expect(body.idempotency_key).toMatch(/^[a-f0-9]{32}$/);
      if(a2aOutboundSendCount===1){expect(body.image_data_url).toBe(a2aOutboundImageDataUrl);expect(body.document_data_url).toBeUndefined();expect(body.audio_data_url).toBeUndefined();}
      else if(a2aOutboundSendCount===2){expect(body.image_data_url).toBeUndefined();expect(body.document_data_url).toBe(a2aOutboundDocumentDataUrl);expect(body.document_filename).toBe('notes.md');expect(body.audio_data_url).toBeUndefined();}
      else {expect(body.image_data_url).toBeUndefined();expect(body.document_data_url).toBeUndefined();expect(body.audio_data_url).toBe(a2aOutboundAudioDataUrl);expect(body.audio_filename).toBe('fixture.wav');}
      const task={id:`local-task-${a2aOutboundSendCount}`,peer_id:'fixture-peer',idempotency_key:body.idempotency_key,state:'sent',remote_task_id:`remote-task-${a2aOutboundSendCount}`,remote_context_id:'context-1',remote_task:{id:`remote-task-${a2aOutboundSendCount}`,status:{state:'TASK_STATE_SUBMITTED'}},cancel_state:'not_requested',cancel_error:null,error:null,created_at:new Date().toISOString(),updated_at:new Date().toISOString()};
      a2aOutboundTasks=[...a2aOutboundTasks,task];return route.fulfill({status:202,json:task,headers});
    }
    if(path==='/channels/a2a/outbound-tasks/local-task-1'&&request.method()==='GET'){
      a2aOutboundTasks=[{...a2aOutboundTasks[0],remote_task:{...a2aOutboundTasks[0].remote_task,status:{state:'TASK_STATE_WORKING'}}}];
      return route.fulfill({json:a2aOutboundTasks[0],headers});
    }
    if(path==='/channels/a2a/outbound-tasks/local-task-1/cancel'&&request.method()==='POST'){
      a2aOutboundTasks=[{...a2aOutboundTasks[0],cancel_state:'sent',remote_task:{...a2aOutboundTasks[0].remote_task,status:{state:'TASK_STATE_CANCELED'}}}];
      return route.fulfill({json:a2aOutboundTasks[0],headers});
    }
    if(path==='/channels/a2a/credential'&&request.method()==='POST'){
      a2aStatus={configured:true};
      return route.fulfill({json:{configured:true,secret:'one-time-a2a-peer-secret-with-at-least-32-characters'},headers});
    }
    if(path==='/channels/a2a/credential'&&request.method()==='DELETE'){
      a2aStatus={configured:false};a2aListener={...a2aListener,enabled:false,listening:false};
      return route.fulfill({status:204,headers});
    }
    if(path==='/channels/a2a/listener'&&request.method()==='PUT'){
      const body=request.postDataJSON();
      expect(body.allow_network).toBe(true);expect(body.bind_address).toBe('0.0.0.0');expect(body.port).toBe(9876);
      expect(body.tls_cert_path).toBe('C:\\acceptance\\a2a-cert.pem');expect(body.tls_key_path).toBe('C:\\acceptance\\a2a-key.pem');
      a2aListener={...body,listening:body.enabled};
      return route.fulfill({json:a2aListener,headers});
    }
    return route.fulfill({json:{status:'ok'},headers});
  });
  await page.goto('/');
  await page.getByLabel('Engine token').fill('x'.repeat(32));
  await page.getByRole('button',{name:'Connect',exact:true}).click();
  await navigateMainSection(page,'Tools & integrations');
  await page.locator('summary').filter({hasText:'Messaging channels'}).click();
  const panel=page.getByRole('region',{name:'Messaging channels',exact:true});
  await expect.poll(()=>visibleUnnamedControls(panel)).toEqual([]);
  await expect(panel.getByRole('heading',{level:2})).toBeVisible();
  await expect(panel.getByRole('heading',{name:'LINE (signed text, location, sticker, and attachment ingress)'})).toBeVisible();
  expect(await visibleTextContrastFailures(page)).toEqual([]);
  await expect(panel.getByText('Discord (private DMs)',{exact:true})).toHaveCount(0);
  await panel.getByRole('button',{name:'Create A2A peer credential'}).click();
  await expect(panel.getByRole('region',{name:'New A2A peer credential'})).toContainText('one-time-a2a-peer-secret-with-at-least-32-characters');
  await panel.getByLabel('A2A listener port').fill('9876');
  await panel.getByLabel('A2A TLS certificate (PEM)').fill('C:\\acceptance\\a2a-cert.pem');
  await panel.getByLabel('A2A TLS private key (PEM)').fill('C:\\acceptance\\a2a-key.pem');
  await panel.getByLabel('Allow TLS connections from other devices on this network').check();
  await expect(panel.getByText(/Network access requires a matching certificate and private key/)).toBeVisible();
  await panel.getByRole('button',{name:'Enable A2A listener'}).click();
  await expect(panel.getByText('A2A listener is listening · 0.0.0.0:9876')).toBeVisible();
  await panel.getByRole('button',{name:'Disable A2A listener'}).click();
  await expect(panel.getByText('A2A listener is stopped · 0.0.0.0:9876')).toBeVisible();
  await panel.getByLabel('Peer name').fill('Fixture peer');
  await panel.getByLabel('HTTPS Agent Card URL').fill('https://agent.example.test/.well-known/agent-card.json');
  await panel.getByLabel('Peer bearer token').fill('p'.repeat(40));
  await panel.getByRole('button',{name:'Add authorized peer'}).click();
  await expect(panel.getByLabel('Send task to')).toHaveValue('fixture-peer');
  await panel.getByLabel('Task text').fill('Review the fixture task.');
  const outboundImage=Buffer.from('\x89PNG\r\n\x1a\nfixture-image','binary');
  a2aOutboundImageDataUrl=`data:image/png;base64,${outboundImage.toString('base64')}`;
  await panel.getByLabel('Optional image').setInputFiles({name:'fixture.png',mimeType:'image/png',buffer:outboundImage});
  await expect(panel.getByText('Attached image: fixture.png')).toBeVisible();
  await panel.getByRole('button',{name:'Send task to selected peer'}).click();
  await expect(panel.getByRole('region',{name:'Selected outbound A2A task'})).toContainText('TASK_STATE_SUBMITTED');
  await expect(panel.getByRole('region',{name:'Saved outbound A2A tasks'})).toContainText('remote-task-1');
  expect(a2aOutboundSendCount).toBe(1);
  await panel.getByRole('button',{name:'New task'}).click();
  await panel.getByLabel('Task text').fill('Review the fixture task.');
  const outboundDocument=Buffer.from('# Notes\nFixture document.');
  a2aOutboundDocumentDataUrl=`data:text/markdown;base64,${outboundDocument.toString('base64')}`;
  await panel.getByLabel('Optional document (PDF, DOCX, XLSX, CSV, Markdown or text; up to 4 MiB)').setInputFiles({name:'notes.md',mimeType:'text/markdown',buffer:outboundDocument});
  await expect(panel.getByText('Attached document: notes.md')).toBeVisible();
  await panel.getByRole('button',{name:'Send task to selected peer'}).click();
  await expect(panel.getByRole('region',{name:'Selected outbound A2A task'})).toContainText('TASK_STATE_SUBMITTED');
  expect(a2aOutboundSendCount).toBe(2);
  await panel.getByRole('button',{name:'New task'}).click();
  await panel.getByLabel('Task text').fill('Listen to the fixture recording.');
  const wavSamples=Buffer.alloc(320);
  const outboundAudio=Buffer.alloc(44+wavSamples.length);
  outboundAudio.write('RIFF',0,'ascii');outboundAudio.writeUInt32LE(outboundAudio.length-8,4);outboundAudio.write('WAVEfmt ',8,'ascii');outboundAudio.writeUInt32LE(16,16);outboundAudio.writeUInt16LE(1,20);outboundAudio.writeUInt16LE(1,22);outboundAudio.writeUInt32LE(16000,24);outboundAudio.writeUInt32LE(32000,28);outboundAudio.writeUInt16LE(2,32);outboundAudio.writeUInt16LE(16,34);outboundAudio.write('data',36,'ascii');outboundAudio.writeUInt32LE(wavSamples.length,40);wavSamples.copy(outboundAudio,44);
  a2aOutboundAudioDataUrl=`data:audio/wav;base64,${outboundAudio.toString('base64')}`;
  await panel.getByLabel('Optional audio (PCM WAV; up to 4 MiB and 10 minutes)').setInputFiles({name:'fixture.wav',mimeType:'audio/wav',buffer:outboundAudio});
  await expect(panel.getByText('Attached audio: fixture.wav')).toBeVisible();
  await panel.getByRole('button',{name:'Send task to selected peer'}).click();
  await expect(panel.getByRole('region',{name:'Selected outbound A2A task'})).toContainText('TASK_STATE_SUBMITTED');
  expect(a2aOutboundSendCount).toBe(3);
  await panel.getByRole('button',{name:'Refresh remote task'}).first().click();
  await expect(panel.getByRole('region',{name:'Selected outbound A2A task'})).toContainText('TASK_STATE_WORKING');
  page.once('dialog',dialog=>dialog.accept());
  await panel.getByRole('button',{name:'Cancel remote task'}).first().click();
  await expect(panel.getByRole('region',{name:'Selected outbound A2A task'})).toContainText('TASK_STATE_CANCELED');
  await panel.getByRole('button',{name:'Clear A2A peer credential'}).click();
  await panel.getByLabel('First authorized account').selectOption('telegram-binding');
  await panel.getByLabel('Second account from another channel').selectOption('email-binding');
  await panel.getByRole('radio',{name:/telegram · 456/}).check();
  await panel.getByRole('button',{name:'Link accounts and share selected history'}).click();
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'})).toContainText('telegram: 456 ↔ email: owner@example.test');
  expect(await visibleTextContrastFailures(page)).toEqual([]);
  await panel.getByLabel('First authorized account').selectOption('cli-binding');
  await panel.getByLabel('Second account from another channel').selectOption('webhook-binding');
  await panel.getByRole('radio',{name:/cli · 3001/}).check();
  await panel.getByRole('button',{name:'Link accounts and share selected history'}).click();
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'})).toContainText('webhook: sender-1');
  await panel.locator('#identity-merge-shared-identity-link').selectOption('source-identity-link');
  const mergeButton=panel.getByRole('button',{name:'Merge into this group\'s history'}).first();
  const mergeTargetId=await mergeButton.getAttribute('aria-controls');
  expect(mergeTargetId).toBeTruthy();
  const mergeTarget=panel.locator(`#${mergeTargetId}`);
  await expect(mergeTarget).toBeAttached();
  await expect(mergeTarget).toBeHidden();
  await mergeButton.click();
  const mergeDialog=panel.getByRole('group',{name:'Confirm identity group merge'});
  await expect(mergeDialog).toBeFocused();
  await expect(mergeButton).toHaveAttribute('aria-expanded','true');
  await expect(mergeButton).toHaveAttribute('aria-controls',await mergeDialog.getAttribute('id')??'');
  await expect(mergeDialog).toContainText('earlier session will remain in local session history without being combined');
  await mergeDialog.getByRole('button',{name:'Confirm merge into this history'}).click();
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'}).getByRole('listitem')).toHaveCount(1);
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'})).toContainText('cli: 3001');
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'})).toContainText('shared history from telegram');
  const closedUnlinkButton=panel.getByRole('button',{name:'Unlink these accounts'});
  const unlinkTargetId=await closedUnlinkButton.getAttribute('aria-controls');
  expect(unlinkTargetId).toBeTruthy();
  const unlinkTarget=panel.locator(`#${unlinkTargetId}`);
  await expect(unlinkTarget).toBeAttached();
  await expect(unlinkTarget).toBeHidden();
  await closedUnlinkButton.click();
  const unlinkDialog=panel.getByRole('group',{name:'Confirm unlink accounts'});
  await expect(unlinkDialog).toBeFocused();
  const initialUnlinkButton=panel.getByRole('button',{name:'Unlink these accounts'});
  await expect(initialUnlinkButton).toHaveAttribute('aria-expanded','true');
  await expect(initialUnlinkButton).toHaveAttribute('aria-controls',await unlinkDialog.getAttribute('id')??'');
  await panel.getByRole('button',{name:'Cancel',exact:true}).click();
  const unlinkButton=panel.getByRole('button',{name:'Unlink these accounts'});
  await expect(unlinkButton).toBeFocused();
  await expect(unlinkButton).toHaveAttribute('aria-expanded','false');
  await unlinkButton.click();
  await expect(panel.getByRole('group',{name:'Confirm unlink accounts'})).toBeFocused();
  await panel.getByRole('button',{name:'Confirm unlink'}).click();
  await expect(panel.getByRole('list',{name:'Active cross-channel identity links'})).toHaveCount(0);
  await panel.getByLabel('Telegram bot token',{exact:true}).fill('123456:telegram-test-secret');
  await panel.getByRole('button',{name:'Verify and save bot token',exact:true}).click();
  await expect(panel.getByLabel('Telegram bot token',{exact:true})).toHaveValue('');
  await expect(panel.getByText('Connected bot: @xaa_test_bot')).toBeVisible();
  expect(requests).toHaveLength(1);
  await panel.getByRole('button',{name:'Generate one-time pairing code',exact:true}).click();
  await expect(panel.getByLabel('Telegram pairing instructions')).toContainText('/pair one-time-pair-code');
  await expect(panel.getByText(/Update 17 · chat 456 · user 456/)).toBeVisible();
  expect(await visibleTextContrastFailures(page)).toEqual([]);
  await panel.getByRole('button',{name:'I checked; retry reply',exact:true}).click();
  const telegramConfirmation=panel.getByRole('group',{name:'Confirm Telegram delivery reconciliation'});
  await expect(telegramConfirmation).toBeFocused();
  const telegramRetry=panel.getByRole('button',{name:'I checked; retry reply',exact:true});
  await expect(telegramRetry).toHaveAttribute('aria-expanded','true');
  await expect(telegramRetry).toHaveAttribute('aria-controls',await telegramConfirmation.getAttribute('id')??'');
  await panel.getByRole('button',{name:'Confirm retry',exact:true}).click();
  await expect(panel.getByText('Unconfirmed replies')).toHaveCount(0);
  await panel.getByRole('button',{name:'Refresh channel status',exact:true}).click();
  await panel.getByRole('button',{name:'Revoke all linked users',exact:true}).click();
  await expect(panel.getByRole('group',{name:'Confirm revoke Telegram links'})).toBeFocused();
  await panel.getByRole('button',{name:'Confirm revoke links',exact:true}).click();
  await expect(panel.getByText(/0 linked user/)).toBeVisible();
  await panel.getByRole('button',{name:'Clear saved token',exact:true}).click();
  await expect(panel.getByText('Telegram bot is not configured')).toBeVisible();
  await panel.getByRole('button',{name:'Create webhook secret',exact:true}).click();
  await expect(panel.getByLabel('New webhook secret')).toContainText('one-time-webhook-secret-which-is-long-enough');
  await panel.getByRole('button',{name:'Disable webhook ingress',exact:true}).click();
  await expect(panel.getByText('Signed webhook ingress is disabled.')).toBeVisible();
  await panel.getByLabel('Route ID').fill('support-inbox');
  await panel.getByLabel('Route name').fill('Support inbox');
  await panel.getByLabel('Owner-selected HTTPS reply callback').fill('https://hooks.example.test/replies');
  await panel.getByRole('button',{name:'Add webhook route',exact:true}).click();
  await expect(panel.getByLabel('New webhook route secret')).toContainText('route-specific-secret-that-is-long-enough');
  await expect(panel.getByRole('list',{name:'Configured webhook routes'})).toContainText('https://hooks.example.test/replies');
  await panel.getByRole('button',{name:'Rotate route secret',exact:true}).click();
  await expect(panel.getByLabel('New webhook route secret')).toContainText('rotated-route-secret-that-is-long-enough');
  await panel.getByRole('button',{name:'Remove route',exact:true}).click();
  await expect(panel.getByRole('list',{name:'Configured webhook routes'})).toHaveCount(0);
  await panel.getByLabel('LINE channel secret').fill('line-channel-secret-that-is-long-enough');
  await panel.getByLabel('LINE channel access token (for media ingress and optional replies)').fill('line-access-token-that-is-long-enough');
  await panel.getByLabel('Authorized LINE user IDs (comma separated)').fill('Uaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa');
  await panel.getByLabel('Authorized LINE group IDs (optional, comma separated)').fill('Cbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb');
  await panel.getByLabel('Authorized LINE multi-person room IDs (optional, comma separated)').fill('Reeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee');
  const lineReplies=panel.getByLabel('Enable one-shot replies to authorized LINE messages');await expect(lineReplies).not.toBeChecked();await lineReplies.check();
  const linePush=panel.getByLabel(/Allow push fallback after LINE rejects/);await expect(linePush).not.toBeChecked();await linePush.check();
  await panel.getByRole('button',{name:'Save LINE settings',exact:true}).click();
  await expect(panel.getByLabel('LINE channel secret')).toHaveValue('');
  await expect(panel.getByLabel('LINE channel access token (for media ingress and optional replies)')).toHaveValue('');
  await expect(panel.getByText(/LINE is configured for 1 allowlisted user\(s\), 1 group\(s\) and 1 multi-person room\(s\).*Replies: enabled/)).toBeVisible();
  await panel.getByRole('button',{name:'Clear LINE credentials',exact:true}).click();
  await expect(panel.getByText('LINE is not configured.')).toBeVisible();
  await panel.getByLabel('Mailbox address').fill('agent@example.test');
  await panel.getByLabel('Mailbox password or app password').fill('email-app-password');
  await panel.getByLabel('IMAP server').fill('imap.example.test');
  await panel.getByLabel('SMTP server').fill('smtp.example.test');
  await panel.getByLabel('Authorized sender addresses (comma separated)').fill('owner@example.test');
  await panel.getByLabel('Receiving mail server authserv-id').fill('mx.example.test');
  await panel.getByRole('button',{name:'Save email settings',exact:true}).click();
  await expect(panel.getByLabel('Mailbox password or app password')).toHaveValue('');
  await expect(panel.getByText('Configured mailbox: agent@example.test')).toBeVisible();
  await expect(panel.getByText(/Message UID 3 · sender owner@example.test/)).toBeVisible();
  await panel.getByRole('button',{name:'I checked; retry email',exact:true}).click();
  const emailConfirmation=panel.getByRole('group',{name:'Confirm email delivery reconciliation'});
  await expect(emailConfirmation).toBeFocused();
  expect(await visibleTextContrastFailures(page)).toEqual([]);
  const emailRetry=panel.getByRole('button',{name:'I checked; retry email',exact:true});
  await expect(emailRetry).toHaveAttribute('aria-expanded','true');
  await expect(emailRetry).toHaveAttribute('aria-controls',await emailConfirmation.getAttribute('id')??'');
  await panel.getByRole('button',{name:'Confirm retry',exact:true}).click();
  await expect(panel.getByText('Unconfirmed email replies')).toHaveCount(0);
  await panel.getByRole('button',{name:'Clear email credentials',exact:true}).click();
  await expect(panel.getByText('Email is not configured')).toBeVisible();
  await panel.getByLabel('ntfy server URL').fill('https://ntfy.example.test');
  await panel.getByLabel('Protected inbound topic').fill('xaa-private');
  await panel.getByLabel('Reply topic (optional; defaults to inbound topic)').fill('xaa-replies');
  await panel.getByLabel('Read token').fill('read-token');await panel.getByLabel('Publish token').fill('publish-token');
  await panel.getByRole('button',{name:'Save ntfy settings'}).click();
  await expect(panel.getByLabel('Read token')).toHaveValue('');await expect(panel.getByLabel('Publish token')).toHaveValue('');
  await expect(panel.getByText('ntfy configured for xaa-private; reply topic xaa-replies.')).toBeVisible();
  await expect(panel.getByText(/Publisher titles are never used as identity/)).toBeVisible();
  await panel.getByRole('button',{name:'I checked; mark delivered',exact:true}).click();
  const ntfyConfirmation=panel.getByRole('group',{name:'Confirm ntfy delivery reconciliation'});
  await expect(ntfyConfirmation).toBeFocused();await panel.getByRole('button',{name:'Confirm delivered',exact:true}).click();
  await expect(panel.getByText('Unconfirmed ntfy replies')).toHaveCount(0);
  await panel.getByRole('button',{name:'Disable ntfy'}).click();
  await expect(panel.getByText('ntfy is not configured.')).toBeVisible();
  await panel.getByLabel('IRC server host').fill('irc.example.test');
  await panel.getByLabel('TLS port').fill('6697');
  await panel.getByLabel('Bot nickname').fill('XaaBot');
  await panel.getByLabel('Bot SASL account').fill('xaa-bot');
  await panel.getByLabel('Bot SASL password').fill('sasl-test-password');
  await panel.getByLabel('Channels to join (comma-separated)').fill('#xaa');
  await panel.getByLabel('Allowed human SASL account names (comma-separated)').fill('alice');
  await panel.getByRole('button',{name:'Save IRC settings'}).click();
  await expect(panel.getByLabel('Bot SASL password')).toHaveValue('');
  await expect(panel.getByText(/IRC reconnecting to irc.example.test:6697/)).toBeVisible();
  await expect(panel.getByRole('region',{name:'IRC replies needing review'})).toBeVisible();
  await panel.getByRole('button',{name:'I checked; mark delivered'}).click();
  const ircConfirmation=panel.getByRole('group',{name:'Confirm IRC delivery reconciliation'});
  await expect(ircConfirmation).toContainText('checked the channel or direct message');
  await ircConfirmation.getByRole('button',{name:'Confirm delivered'}).click();
  await expect(panel.getByRole('region',{name:'IRC replies needing review'})).toHaveCount(0);
  await panel.getByRole('button',{name:'Disable IRC'}).click();
  await expect(panel.getByText('IRC is not configured.')).toBeVisible();
  expect(requests).toHaveLength(4);
  expect(errors).toEqual([]);
});
