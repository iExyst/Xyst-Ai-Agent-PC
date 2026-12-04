import {useEffect,useRef,useState} from 'react';
import type {EngineClient,Schedule} from './api/client.ts';
import {InlineConfirmation} from './InlineConfirmation.tsx';

function availableTimeZones():string[] {
  try {
    const values=(Intl as typeof Intl&{supportedValuesOf?:(key:'timeZone')=>string[]}).supportedValuesOf?.('timeZone')??[];
    return [...new Set(['UTC',...values])].sort((left,right)=>left.localeCompare(right));
  } catch {return ['UTC'];}
}
const TIME_ZONES=availableTimeZones();

function localDateTime(value:Date,includeSeconds=false) {
  const pad=(part:number)=>String(part).padStart(2,'0');
  const minuteValue=`${value.getFullYear()}-${pad(value.getMonth()+1)}-${pad(value.getDate())}T${pad(value.getHours())}:${pad(value.getMinutes())}`;
  return includeSeconds?`${minuteValue}:${pad(value.getSeconds())}`:minuteValue;
}

function cronUsesSeconds(value:string) {return value.trim().split(/\s+/).length===6;}

function localDateTimePrecision(value:string,includeSeconds:boolean) {
  const minuteValue=value.slice(0,16);
  if(!includeSeconds)return minuteValue;
  return value.length>=19?value.slice(0,19):`${minuteValue}:00`;
}

function nextQuarterHour(value:string) {
  const match=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if(!match)return value;
  const [,year,month,day,hour,minute]=match;
  const wallTime=new Date(Date.UTC(Number(year),Number(month)-1,Number(day),Number(hour),Number(minute)));
  wallTime.setUTCMinutes((Math.floor(wallTime.getUTCMinutes()/15)+1)*15,0,0);
  const pad=(part:number)=>String(part).padStart(2,'0');
  return `${wallTime.getUTCFullYear()}-${pad(wallTime.getUTCMonth()+1)}-${pad(wallTime.getUTCDate())}T${pad(wallTime.getUTCHours())}:${pad(wallTime.getUTCMinutes())}`;
}

function formatLocalSchedule(value:unknown,timezone:string):string {
  if(typeof value!=='string'||!value)return 'Not scheduled';
  const match=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(value);
  if(!match)return value;
  const [,year,month,day,hour,minute,second]=match;
  const localWallTime=new Date(Date.UTC(Number(year),Number(month)-1,Number(day),Number(hour),Number(minute),Number(second??0)));
  try{return new Intl.DateTimeFormat(undefined,{timeZone:'UTC',weekday:'short',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',...(second?{second:'2-digit'}:{})}).format(localWallTime);}
  catch{return `${value} (${timezone})`;}
}

function recurrenceLabel(recurrence:Schedule['recurrence']):string {
  if(recurrence.frequency==='cron'&&typeof recurrence.cron_expression==='string')return `Cron · ${recurrence.cron_expression}`;
  return String(recurrence.frequency??'schedule');
}

function recipientKey(destination:string|null|undefined) {
  if(!destination)return '';
  const [,accountId,userId]=destination.split(':');
  if(destination.startsWith('email:'))return userId??'';
  return accountId&&userId?`${accountId}:${userId}`:'';
}

function deliveryLabel(destination:string|null|undefined,kind:'result'|'failure'|'destination'='destination') {
  if(!destination)return '';
  const parts=destination.split(':');
  if(parts[0]==='email'&&parts[2])return `Email ${kind==='destination'?'destination':kind} ${parts[2]}`;
  if(parts[0]==='ntfy'&&parts[2])return `ntfy ${kind==='destination'?'destination':kind} topic ${parts[2]}`;
  if(parts[0]==='telegram'&&parts[2])return `Telegram ${kind==='destination'?'destination':kind} user ${parts[2]}`;
  return `${kind} destination configured`;
}

export function AutomationsPanel({client,model,workspace}:{client:EngineClient;model:string;workspace:string}) {
  const [items,setItems]=useState<Schedule[]>([]);
  const [name,setName]=useState('');
  const [objective,setObjective]=useState('');
  const [startAt,setStartAt]=useState(()=>localDateTime(new Date(Date.now()+15*60_000)));
  const [frequency,setFrequency]=useState<'once'|'daily'|'weekly'|'cron'>('once');
  const [cronExpression,setCronExpression]=useState('*/15 * * * *');
  const secondsCron=frequency==='cron'&&cronUsesSeconds(cronExpression);
  const [timezone,setTimezone]=useState(()=>Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC');
  const [missedRunPolicy,setMissedRunPolicy]=useState<'skip'|'run_once'>('skip');
  const [authorizedWorkspaceWrites,setAuthorizedWorkspaceWrites]=useState(false);
  const [quietStart,setQuietStart]=useState('');
  const [quietEnd,setQuietEnd]=useState('');
  const [telegramUsers,setTelegramUsers]=useState<string[]>([]);
  const [emailUsers,setEmailUsers]=useState<string[]>([]);
  const [telegramBotAccountId,setTelegramBotAccountId]=useState<string|null>(null);
  const [telegramDeliveryUser,setTelegramDeliveryUser]=useState('');
  const [telegramFailureUser,setTelegramFailureUser]=useState('');
  const [emailDeliveryUser,setEmailDeliveryUser]=useState('');
  const [emailFailureUser,setEmailFailureUser]=useState('');
  const [scheduleReconcileChoice,setScheduleReconcileChoice]=useState<{scheduleId:string;executionId:string;resolution:'delivered'|'retry'}>();
  const [editingRecipients,setEditingRecipients]=useState<{scheduleId:string;channel:'telegram'|'email';resultUser:string;failureUser:string}>();
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const pendingCreate=useRef<{payload:string;key:string}|undefined>(undefined);

  async function refresh() {
    setError('');
    try {
      const [schedules,users,email]=await Promise.all([client.schedules(),client.telegramLinkedUsers(),client.emailStatus().catch(()=>null)]);
      setItems(schedules);setTelegramBotAccountId(users.bot_account_id);setTelegramUsers(users.users.map(user=>user.user_id));
      setEmailUsers(Array.isArray(email?.authorized_senders)?email.authorized_senders:[]);
      if(!users.users.some(user=>user.user_id===telegramDeliveryUser))setTelegramDeliveryUser('');
      if(!users.users.some(user=>user.user_id===telegramFailureUser))setTelegramFailureUser('');
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not refresh schedules or Telegram destinations.');}
  }
  useEffect(()=>{let live=true;void Promise.all([client.schedules(),client.telegramLinkedUsers(),client.emailStatus().catch(()=>null)]).then(([schedules,users,email])=>{if(live){setItems(schedules);setTelegramBotAccountId(users.bot_account_id);setTelegramUsers(users.users.map(user=>user.user_id));setEmailUsers(Array.isArray(email?.authorized_senders)?email.authorized_senders:[]);}}).catch(failure=>{if(live)setError(String(failure));});return()=>{live=false;};},[client]);

  function recipientIsLinkedHere(value:string) {
    if(!value)return true;
    const [accountId,userId]=value.split(':');
    return Boolean(telegramBotAccountId&&accountId===telegramBotAccountId&&userId&&telegramUsers.includes(userId));
  }

  function recipientAvailable(value:string,channel:'telegram'|'email') {
    return channel==='email'?(!value||emailUsers.includes(value)):recipientIsLinkedHere(value);
  }

  async function create() {
    setBusy(true);setError('');
    try {
      try{new Intl.DateTimeFormat(undefined,{timeZone:timezone});}
      catch{throw new Error('Choose a valid IANA timezone, such as America/New_York.');}
      if(frequency==='cron'&&!cronExpression.trim())throw new Error('Enter a cron expression.');
      if(Boolean(quietStart)!==Boolean(quietEnd))throw new Error('Set both quiet-hours times or leave both empty.');
      if(quietStart&&quietStart===quietEnd)throw new Error('Quiet hours must have different start and end times.');
      if((telegramDeliveryUser||telegramFailureUser)&&(emailDeliveryUser||emailFailureUser))throw new Error('Choose Telegram or email for scheduled delivery.');
      const quietHours=quietStart&&quietEnd?`${quietStart}-${quietEnd}`:undefined;
      const input:Parameters<EngineClient['createSchedule']>[0]={...(name.trim()?{name:name.trim()}:{}),objective,acceptance_criteria:[],workspace:workspace||null,mode:authorizedWorkspaceWrites?'authorized_automation':'observe',model,start_at:startAt,frequency,...(frequency==='cron'?{cron_expression:cronExpression.trim()}:{}),timezone,missed_run_policy:missedRunPolicy,max_iterations:8,max_seconds:900,...(quietHours?{quiet_hours:quietHours}:{}),...(telegramDeliveryUser?{telegram_user_id:telegramDeliveryUser}:{}),...(telegramFailureUser?{telegram_failure_user_id:telegramFailureUser}:{}),...(emailDeliveryUser?{email_user_address:emailDeliveryUser}:{}),...(emailFailureUser?{email_failure_address:emailFailureUser}:{})};
      const requestPayload=JSON.stringify(input);
      if(pendingCreate.current?.payload!==requestPayload)pendingCreate.current={payload:requestPayload,key:crypto.randomUUID()};
      const schedule=await client.createSchedule(input,pendingCreate.current.key);
      pendingCreate.current=undefined;
      setItems(current=>[schedule,...current]);setName('');setObjective('');setAuthorizedWorkspaceWrites(false);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not create the schedule.');}
    finally {setBusy(false);}
  }

  async function toggle(item:Schedule) {
    setBusy(true);setError('');
    try {const updated=await client.setScheduleEnabled(item.id,!item.enabled);setItems(current=>current.map(value=>value.id===item.id?updated:value));}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not update the schedule.');}
    finally {setBusy(false);}
  }

  async function saveRecipients() {
    if(!editingRecipients)return;
    setBusy(true);setError('');
    try {
      if(!recipientAvailable(editingRecipients.resultUser,editingRecipients.channel)||!recipientAvailable(editingRecipients.failureUser,editingRecipients.channel))throw new Error(editingRecipients.channel==='email'?'Choose an authorized email sender or clear that recipient.':'Choose a linked Telegram destination for the current bot or clear that recipient.');
      const destinations=editingRecipients.channel==='email'?{email_user_address:editingRecipients.resultUser||null,email_failure_address:editingRecipients.failureUser||null}:{telegram_user_id:editingRecipients.resultUser.split(':')[1]||null,telegram_failure_user_id:editingRecipients.failureUser.split(':')[1]||null};
      const updated=await client.setScheduleDeliveryDestinations(editingRecipients.scheduleId,destinations);
      setItems(current=>current.map(item=>item.id===updated.id?updated:item));setEditingRecipients(undefined);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not update Telegram recipients.');}
    finally {setBusy(false);}
  }

  async function reconcileScheduleDelivery() {
    if(!scheduleReconcileChoice)return;
    setBusy(true);setError('');
    try {
      const updated=await client.reconcileScheduleDelivery(scheduleReconcileChoice.scheduleId,scheduleReconcileChoice.executionId,scheduleReconcileChoice.resolution);
      setItems(current=>current.map(item=>item.id===updated.id?updated:item));
      setScheduleReconcileChoice(undefined);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the scheduled Telegram delivery.');}
    finally {setBusy(false);}
  }

  return <section aria-labelledby="automations-title">
    <h2 id="automations-title">Automations</h2>
    <p>Scheduled objectives run through the same coordinator and appear in run history. They default to read-only Observe mode. You can separately authorize recurring file changes in the selected workspace; this does not grant shell commands, browser writes or MCP write tools. Scheduled delivery is optional and supports an already linked Telegram user or an authenticated, allowlisted email sender.</p>
    <label htmlFor="schedule-name">Schedule name (optional)</label>
    <input id="schedule-name" value={name} onChange={event=>setName(event.target.value)} maxLength={200} disabled={busy}/>
    <label htmlFor="schedule-objective">Scheduled objective</label>
    <textarea id="schedule-objective" value={objective} onChange={event=>setObjective(event.target.value)} maxLength={10000} disabled={busy}/>
    <label className="procedure-permission"><input type="checkbox" checked={authorizedWorkspaceWrites} disabled={busy||!workspace} onChange={event=>setAuthorizedWorkspaceWrites(event.target.checked)}/>Authorize recurring file changes in this workspace</label>
    <p>This grants scheduled runs file creation, edits, and reviewed deletions within the selected workspace. It does not grant command execution or writes to web sites, channels, or MCP servers. Leave this off for read-only schedules.</p>
    <label htmlFor="schedule-start">First occurrence (local time)</label>
    <input id="schedule-start" type="datetime-local" step={secondsCron?1:60} value={localDateTimePrecision(startAt,secondsCron)} onChange={event=>setStartAt(event.target.value)} disabled={busy}/>
    <label htmlFor="schedule-timezone">Timezone (IANA)</label>
    <input id="schedule-timezone" list="schedule-timezone-options" value={timezone} onChange={event=>setTimezone(event.target.value)} disabled={busy}/>
    <datalist id="schedule-timezone-options">{[...new Set([timezone,...TIME_ZONES])].map(zone=><option key={zone} value={zone}/>)}</datalist>
    <p>Choose a named timezone for the run and its daylight-saving rules. Start times are interpreted as wall time in this zone.</p>
    <label htmlFor="schedule-frequency">Repeat</label>
    <select id="schedule-frequency" value={frequency} onChange={event=>{const value=event.target.value as 'once'|'daily'|'weekly'|'cron';setFrequency(value);if(value==='cron')setStartAt(current=>nextQuarterHour(current.slice(0,16)));}} disabled={busy}>
      <option value="once">Once</option><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="cron">Custom cron</option>
    </select>
    {frequency==='cron'&&<>
      <label htmlFor="schedule-cron-expression">Cron expression</label>
      <input id="schedule-cron-expression" value={cronExpression} onChange={event=>{const value=event.target.value;setCronExpression(value);setStartAt(current=>localDateTimePrecision(current,cronUsesSeconds(value)));}} maxLength={128} required disabled={busy}/>
      <p>Use five fields (minute hour day month weekday), such as <code>*/15 * * * *</code>, or six fields with seconds last, such as <code>* * * * * */2</code>. The first occurrence must match the expression in the selected timezone; for six fields, choose the seconds in the first-occurrence picker too.</p>
    </>}
    <label htmlFor="schedule-missed">If the engine was closed at the scheduled time</label>
    <select id="schedule-missed" value={missedRunPolicy} onChange={event=>setMissedRunPolicy(event.target.value as 'skip'|'run_once')} disabled={busy}>
      <option value="skip">Skip missed work</option><option value="run_once">Run the latest missed occurrence once</option>
    </select>
    <label htmlFor="quiet-hours-start">Delivery quiet hours start (optional, local schedule time)</label>
    <input id="quiet-hours-start" type="time" value={quietStart} onChange={event=>setQuietStart(event.target.value)} disabled={busy}/>
    <label htmlFor="quiet-hours-end">Delivery quiet hours end</label>
    <input id="quiet-hours-end" type="time" value={quietEnd} onChange={event=>setQuietEnd(event.target.value)} disabled={busy}/>
    <label htmlFor="schedule-telegram-destination">Telegram result destination (optional)</label>
    <select id="schedule-telegram-destination" value={telegramDeliveryUser} onChange={event=>setTelegramDeliveryUser(event.target.value)} disabled={busy}>
      <option value="">Do not send Telegram messages</option>
      {telegramUsers.map(userId=><option key={userId} value={userId}>Linked Telegram account {userId}</option>)}
    </select>
    <label htmlFor="schedule-telegram-failure-destination">Telegram failure notification destination (optional)</label>
    <select id="schedule-telegram-failure-destination" value={telegramFailureUser} onChange={event=>setTelegramFailureUser(event.target.value)} disabled={busy}>
      <option value="">Use result destination for failures, if selected</option>
      {telegramUsers.map(userId=><option key={userId} value={userId}>Linked Telegram account {userId}</option>)}
    </select>
    <label htmlFor="schedule-email-destination">Email result destination (optional)</label>
    <select id="schedule-email-destination" value={emailDeliveryUser} onChange={event=>setEmailDeliveryUser(event.target.value)} disabled={busy}>
      <option value="">Do not send email results</option>{emailUsers.map(address=><option key={address} value={address}>{address}</option>)}
    </select>
    <label htmlFor="schedule-email-failure-destination">Email failure notification destination (optional)</label>
    <select id="schedule-email-failure-destination" value={emailFailureUser} onChange={event=>setEmailFailureUser(event.target.value)} disabled={busy}>
      <option value="">Use result destination for failures, if selected</option>{emailUsers.map(address=><option key={address} value={address}>{address}</option>)}
    </select>
    {emailUsers.length===0&&<p>No authorized email recipients are linked. Configure Email and receive an authenticated message from an allowlisted sender before selecting email delivery.</p>}
    <p>Quiet hours defer authorized result or failure messages; they do not delay the scheduled run. Set a start and end to cover a local daily window, including overnight windows. Daylight-saving gaps are skipped; repeated wall-clock times run once at the earlier offset. Overlapping runs are skipped. Choose a local model above before scheduling.</p>
    <button type="button" onClick={()=>void create()} disabled={busy||!objective.trim()||!model||!startAt||!timezone.trim()}>Create schedule</button>
    {items.length>0&&<ul className="automation-schedule-list">{items.map(item=><li key={item.id} className="automation-schedule-card">
      <header><div><p className="eyebrow">SCHEDULED OBJECTIVE</p><h3>{item.name}</h3></div><span className={`automation-schedule-state ${item.enabled?'is-enabled':'is-paused'}`}>{item.enabled?'Enabled':'Disabled'}</span></header>
      <p className="automation-schedule-mode">{item.objective}</p>
      <p className="automation-schedule-mode">{item.mode==='authorized_automation'?'Authorized automation · Workspace changes permitted':'Observe · Read only'}</p>
      <p className="automation-schedule-next"><span>{recurrenceLabel(item.recurrence)}</span><span>Next run in {item.timezone}: <time dateTime={String(item.recurrence.next_at??'')}>{formatLocalSchedule(item.recurrence.next_at,item.timezone)}</time></span>{item.quiet_hours&&<span>Delivery quiet hours {item.quiet_hours}</span>}{item.delivery_destination&&<span>{deliveryLabel(item.delivery_destination)}</span>}{item.failure_notification_destination&&<span>{deliveryLabel(item.failure_notification_destination,'failure')}</span>}</p>
      <button type="button" disabled={busy} onClick={()=>void toggle(item)}>{item.enabled?'Pause schedule':'Resume schedule'}</button>
      {editingRecipients?.scheduleId===item.id?<div className="controls">
        <p>Recipient changes apply to future occurrences. Existing executions keep their saved destination.</p>
        {([editingRecipients.resultUser,editingRecipients.failureUser].some(value=>!recipientAvailable(value,editingRecipients.channel)))&&<p role="status">A saved recipient is no longer authorized. Choose an available recipient or clear it before saving.</p>}
        <label htmlFor={`schedule-edit-result-${item.id}`}>{editingRecipients.channel==='email'?'Email':'Telegram'} result destination</label>
        <select id={`schedule-edit-result-${item.id}`} value={editingRecipients.resultUser} onChange={event=>setEditingRecipients({...editingRecipients,resultUser:event.target.value})} disabled={busy}>
          {editingRecipients.resultUser&&!recipientAvailable(editingRecipients.resultUser,editingRecipients.channel)&&<option value={editingRecipients.resultUser}>Previously saved destination {editingRecipients.resultUser} (unavailable)</option>}
          <option value="">Do not send {editingRecipients.channel} result messages</option>{editingRecipients.channel==='email'?emailUsers.map(address=><option key={address} value={address}>{address}</option>):telegramUsers.map(userId=><option key={userId} value={`${telegramBotAccountId}:${userId}`} disabled={!telegramBotAccountId}>Linked Telegram account {userId}</option>)}
        </select>
        <label htmlFor={`schedule-edit-failure-${item.id}`}>{editingRecipients.channel==='email'?'Email':'Telegram'} failure notification destination</label>
        <select id={`schedule-edit-failure-${item.id}`} value={editingRecipients.failureUser} onChange={event=>setEditingRecipients({...editingRecipients,failureUser:event.target.value})} disabled={busy}>
          {editingRecipients.failureUser&&!recipientAvailable(editingRecipients.failureUser,editingRecipients.channel)&&<option value={editingRecipients.failureUser} disabled>Previously saved destination {editingRecipients.failureUser} (unavailable)</option>}
          <option value="">Use result destination for failures, if selected</option>{editingRecipients.channel==='email'?emailUsers.map(address=><option key={address} value={address}>{address}</option>):telegramUsers.map(userId=><option key={userId} value={`${telegramBotAccountId}:${userId}`} disabled={!telegramBotAccountId}>Linked Telegram account {userId}</option>)}
        </select>
        <button type="button" disabled={busy||[editingRecipients.resultUser,editingRecipients.failureUser].some(value=>!recipientAvailable(value,editingRecipients.channel))} onClick={()=>void saveRecipients()}>Save recipients</button>
        <button type="button" disabled={busy} onClick={()=>setEditingRecipients(undefined)}>Cancel</button>
      </div>:<button type="button" disabled={busy} onClick={()=>setEditingRecipients({scheduleId:item.id,channel:item.delivery_destination?.startsWith('email:')||item.failure_notification_destination?.startsWith('email:')?'email':'telegram',resultUser:recipientKey(item.delivery_destination),failureUser:recipientKey(item.failure_notification_destination)})}>Change {item.delivery_destination?.startsWith('email:')||item.failure_notification_destination?.startsWith('email:')?'email':'Telegram'} recipients</button>}
      {item.executions.length>0&&<details><summary>Execution history</summary><ul>{item.executions.map(execution=><li key={execution.id}>
        {execution.state}{execution.run_id?` · run ${execution.run_id}`:''}{execution.delivery_evidence?` · delivery ${execution.delivery_evidence}`:''}{execution.delivery_destination?` · ${deliveryLabel(execution.delivery_destination)}`:''}{execution.delivery_attempt_count!==null?` · send attempts ${execution.delivery_attempt_count}/3`:''}{execution.delivery_next_attempt_at?` · retry after ${execution.delivery_next_attempt_at}`:''} · {execution.created_at}
        {execution.delivery_message_id&&<div>Delivery message ID <code>{execution.delivery_message_id}</code></div>}
        {execution.delivery_evidence==='unknown'&&<>
          <p>Check the scheduled delivery destination before resolving this uncertain send.</p>
          <div className="controls">
            <button type="button" disabled={busy} onClick={()=>setScheduleReconcileChoice({scheduleId:item.id,executionId:execution.id,resolution:'delivered'})} aria-expanded={scheduleReconcileChoice?.scheduleId===item.id&&scheduleReconcileChoice.executionId===execution.id} aria-controls={`schedule-delivery-confirmation-${execution.id}`}>I checked; mark delivered</button>
            <button type="button" disabled={busy||execution.delivery_attempt_count===null||execution.delivery_attempt_count>=3} onClick={()=>setScheduleReconcileChoice({scheduleId:item.id,executionId:execution.id,resolution:'retry'})} aria-expanded={scheduleReconcileChoice?.scheduleId===item.id&&scheduleReconcileChoice.executionId===execution.id} aria-controls={`schedule-delivery-confirmation-${execution.id}`}>I checked; retry scheduled message</button>
          </div>
          {execution.delivery_attempt_count!==null&&execution.delivery_attempt_count>=3&&<p>The three-attempt limit has been reached; retry is unavailable.</p>}
          <InlineConfirmation id={`schedule-delivery-confirmation-${execution.id}`} open={scheduleReconcileChoice?.scheduleId===item.id&&scheduleReconcileChoice.executionId===execution.id} label="Confirm scheduled delivery reconciliation">
            <p>{scheduleReconcileChoice?.resolution==='retry'?'Retrying may send a duplicate if the first message was accepted.':'This records that you found the scheduled message at its destination.'} Confirm that you checked the destination.</p>
            <button type="button" disabled={busy} onClick={()=>void reconcileScheduleDelivery()}>Confirm {scheduleReconcileChoice?.resolution==='retry'?'retry':'delivered'}</button>
            <button type="button" disabled={busy} onClick={()=>setScheduleReconcileChoice(undefined)}>Cancel</button>
          </InlineConfirmation>
        </>}
      </li>)}</ul></details>}
    </li>)}</ul>}
    <button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh schedules</button>
    {error&&<p role="alert">{error}</p>}
  </section>;
}
