import {expect,test} from '@playwright/test';
import {navigateMainSection,selectLocalModel} from './navigation';

test('create, inspect, pause and resume a durable local schedule',async({page})=>{
  const errors:string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  const requests:any[]=[];
  const scheduleAttempts:{body:any;key:string|undefined}[]=[];
  const schedules:any[]=[];
  const linkedUsers=['123456','654321'];
  let activeBotId='bot-42';
  await page.route('http://127.0.0.1:8765/**',async route=>{
    const request=route.request(),url=new URL(request.url()),path=url.pathname;
    const headers={'access-control-allow-origin':'http://127.0.0.1:5173','access-control-allow-headers':'authorization,content-type,idempotency-key,last-event-id','access-control-allow-methods':'GET,POST,PUT,DELETE,OPTIONS'};
    if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
    expect(request.headers()['authorization']).toBe(`Bearer ${'x'.repeat(32)}`);
    if(path==='/models')return route.fulfill({json:[{id:'fixture/model'}],headers});
    if(path==='/providers')return route.fulfill({json:[{id:'lm-studio',status:'connected'}],headers});
    if(path==='/providers/lm-studio/config')return route.fulfill({json:{endpoint:'http://127.0.0.1:1234',selected_model:'fixture/model'},headers});
    if(path==='/providers/lm-studio/credential')return route.fulfill({json:{configured:false},headers});
    if(path==='/runs/latest-unfinished')return route.fulfill({json:null,headers});
    if(path==='/runs')return route.fulfill({json:{items:[],next_cursor:null},headers});
    if(path==='/memory'||path==='/memory/export')return route.fulfill({json:[],headers});
    if(path.startsWith('/execution/'))return route.fulfill({json:[],headers});
    if(path==='/schedules'&&request.method()==='GET')return route.fulfill({json:schedules,headers});
    if(path==='/channels/telegram/linked-users')return route.fulfill({json:{bot_account_id:activeBotId,users:linkedUsers.map(user_id=>({user_id}))},headers});
    if(path==='/channels/email')return route.fulfill({json:{configured:true,address:'agent@example.test',processed_messages:0,authorized_senders:['owner@example.test'],deliveries:{},unknown_deliveries:[]},headers});
    if(path==='/schedules'&&request.method()==='POST'){
      const body=request.postDataJSON();
      const key=request.headers()['idempotency-key'];
      scheduleAttempts.push({body,key});
      if(scheduleAttempts.length>1){
        expect(key).toBe(scheduleAttempts[0].key);
        expect(body).toEqual(scheduleAttempts[0].body);
        requests.push(body);
        return route.fulfill({status:201,json:schedules[0],headers});
      }
      const saved={id:'schedule-1',name:body.name??body.objective.slice(0,200),job_id:null,objective:body.objective,recurrence:{frequency:body.frequency,...(body.cron_expression?{cron_expression:body.cron_expression}:{}),next_at:body.start_at,workspace:body.workspace,model:body.model},mode:body.mode,timezone:body.timezone,missed_run_policy:body.missed_run_policy,overlap_policy:'skip',quiet_hours:body.quiet_hours??null,delivery_destination:body.telegram_user_id?'telegram:bot-42:'+body.telegram_user_id:null,failure_notification_destination:body.telegram_failure_user_id?'telegram:bot-42:'+body.telegram_failure_user_id:null,enabled:true,created_at:'2026-11-05T00:00:00Z',updated_at:'2026-11-05T00:00:00Z',executions:[{id:'execution-1',occurrence_id:'schedule-1:2026-11-05T12:00',run_id:'run-1',state:'completed',delivery_evidence:'retrying',delivery_destination:'telegram:bot-42:'+body.telegram_user_id,delivery_message_id:'<xaa-result@example.test>',delivery_attempt_count:2,delivery_next_attempt_at:'2026-11-05T12:00:10+00:00',created_at:'2026-11-05T12:00:00Z',completed_at:'2026-11-05T12:00:01Z'},{id:'execution-2',occurrence_id:'schedule-1:2026-11-06T12:00',run_id:'run-2',state:'completed',delivery_evidence:'unknown',delivery_destination:'telegram:bot-42:'+body.telegram_failure_user_id,delivery_message_id:null,delivery_attempt_count:2,delivery_next_attempt_at:null,created_at:'2026-11-06T12:00:00Z',completed_at:'2026-11-06T12:00:01Z'}]};
      schedules.unshift(saved);
      return route.fulfill({status:503,json:{detail:'Simulated response loss after durable schedule creation.'},headers});
    }
    if(path==='/schedules/schedule-1/executions/execution-2/delivery/reconcile'&&request.method()==='POST'){
      expect(request.postDataJSON()).toEqual({resolution:'retry',confirmed_destination_checked:true});
      schedules[0].executions.find((execution:any)=>execution.id==='execution-2').delivery_evidence='pending';
      return route.fulfill({json:schedules[0],headers});
    }
    if(path==='/schedules/schedule-1/enabled'&&request.method()==='PUT'){
      schedules[0].enabled=request.postDataJSON().enabled;schedules[0].updated_at='2026-11-05T00:01:00Z';
      return route.fulfill({json:schedules[0],headers});
    }
    if(path==='/schedules/schedule-1/delivery'&&request.method()==='PUT'){
      const body=request.postDataJSON();requests.push(body);
      schedules[0].delivery_destination=body.telegram_user_id?'telegram:bot-42:'+body.telegram_user_id:null;
      schedules[0].failure_notification_destination=body.telegram_failure_user_id?'telegram:bot-42:'+body.telegram_failure_user_id:null;
      return route.fulfill({json:schedules[0],headers});
    }
    return route.fulfill({json:{status:'ok'},headers});
  });
  await page.goto('/');
  await page.getByLabel('Engine token').fill('x'.repeat(32));
  await page.getByRole('button',{name:'Connect',exact:true}).click();
  await selectLocalModel(page,'fixture/model');
  await page.getByLabel('Workspace path').fill('C:\\fixture-project');
  await navigateMainSection(page,'Automations');
  const panel=page.getByRole('region',{name:'Automations',exact:true});
  const browserTimezone=await page.evaluate(()=>Intl.DateTimeFormat().resolvedOptions().timeZone);
  await panel.getByLabel('Schedule name (optional)',{exact:true}).fill('Daily health review');
  await panel.getByLabel('Scheduled objective',{exact:true}).fill('Review repository health');
  await panel.getByLabel('Timezone (IANA)',{exact:true}).fill('Invalid/Timezone');
  await panel.getByRole('button',{name:'Create schedule',exact:true}).click();
  await expect(panel.getByRole('alert')).toContainText('Choose a valid IANA timezone');
  expect(requests).toHaveLength(0);
  await panel.getByLabel('Timezone (IANA)',{exact:true}).fill(browserTimezone);
  await panel.getByLabel('Authorize recurring file changes in this workspace',{exact:true}).check();
  await panel.getByLabel('Repeat',{exact:true}).selectOption('cron');
  await expect(panel.getByLabel('Cron expression',{exact:true})).toHaveValue('*/15 * * * *');
  const firstOccurrence=await panel.getByLabel('First occurrence (local time)',{exact:true}).inputValue();
  expect(Number(firstOccurrence.slice(-2))%15).toBe(0);
  await panel.getByLabel('Cron expression',{exact:true}).fill('* * * * * 17');
  const secondPrecisionPicker=panel.getByLabel('First occurrence (local time)',{exact:true});
  await expect(secondPrecisionPicker).toHaveAttribute('step','1');
  await expect(secondPrecisionPicker).toHaveAttribute('value',`${firstOccurrence}:00`);
  await panel.getByLabel('Cron expression',{exact:true}).fill('*/15 * * * *');
  await expect(secondPrecisionPicker).toHaveAttribute('step','60');
  await expect(secondPrecisionPicker).toHaveValue(firstOccurrence);
  await panel.getByLabel('Cron expression',{exact:true}).fill('* * * * * 17');
  await expect(secondPrecisionPicker).toHaveAttribute('step','1');
  await secondPrecisionPicker.fill(`${firstOccurrence}:17`);
  expect(await secondPrecisionPicker.inputValue()).toBe(`${firstOccurrence}:17`);
  await panel.getByLabel('If the engine was closed at the scheduled time',{exact:true}).selectOption('run_once');
  await panel.getByLabel('Delivery quiet hours start (optional, local schedule time)',{exact:true}).fill('22:00');
  await panel.getByLabel('Delivery quiet hours end',{exact:true}).fill('07:00');
  await panel.getByLabel('Telegram result destination (optional)',{exact:true}).selectOption('123456');
  await panel.getByLabel('Telegram failure notification destination (optional)',{exact:true}).selectOption('654321');
  await panel.getByRole('button',{name:'Create schedule',exact:true}).click();
  await expect(panel.getByRole('alert')).toContainText('local engine is unavailable');
  await panel.getByRole('button',{name:'Create schedule',exact:true}).click();
  await expect(panel.getByText('Daily health review',{exact:true})).toBeVisible();
  await expect(panel.getByText('Review repository health',{exact:true})).toBeVisible();
  await expect(panel.getByText('Authorized automation · Workspace changes permitted',{exact:true})).toBeVisible();
  const scheduleCard=panel.locator('.automation-schedule-card').filter({hasText:'Daily health review'});
  await expect(scheduleCard).toContainText('Cron · * * * * * 17');
  const scheduledTime=scheduleCard.locator('time');
  const expectedWallTime=await page.evaluate(value=>new Intl.DateTimeFormat(undefined,{timeZone:'UTC',weekday:'short',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'}).format(new Date(`${value}Z`)),requests[0].start_at);
  await expect(scheduledTime).toHaveText(expectedWallTime);
  await expect(scheduledTime).toHaveAttribute('datetime',requests[0].start_at);
  await expect(scheduleCard.getByText('Next run in',{exact:false})).toBeVisible();
  await expect(scheduleCard).toContainText('Telegram destination user 123456');
  await expect(scheduleCard).toContainText('Telegram failure user 654321');
  await panel.getByText('Execution history',{exact:true}).click();
  await expect(panel.getByText(/Delivery message ID/)).toBeVisible();
  await expect(panel.locator('code').getByText('<xaa-result@example.test>',{exact:true})).toBeVisible();
  await expect(panel.getByText(/send attempts 2\/3 · retry after 2026-11-05T12:00:10\+00:00/)).toBeVisible();
  await expect(panel.getByText(/Telegram destination user 654321/).first()).toBeVisible();
  const closedScheduleRetry=panel.getByRole('button',{name:'I checked; retry scheduled message',exact:true});
  const scheduleTargetId=await closedScheduleRetry.getAttribute('aria-controls');
  expect(scheduleTargetId).toBeTruthy();
  const scheduleTarget=panel.locator(`#${scheduleTargetId}`);
  await expect(scheduleTarget).toBeAttached();
  await expect(scheduleTarget).toBeHidden();
  await closedScheduleRetry.click();
  const scheduleConfirmation=panel.getByRole('group',{name:'Confirm scheduled delivery reconciliation'});
  await expect(scheduleConfirmation).toBeFocused();
  const scheduleRetry=panel.getByRole('button',{name:'I checked; retry scheduled message',exact:true});
  await expect(scheduleRetry).toHaveAttribute('aria-expanded','true');
  await expect(scheduleRetry).toHaveAttribute('aria-controls',await scheduleConfirmation.getAttribute('id')??'');
  await panel.getByRole('button',{name:'Confirm retry',exact:true}).click();
  await expect(panel.getByText(/delivery pending/)).toBeVisible();
  await panel.getByRole('button',{name:'Change Telegram recipients',exact:true}).click();
  await expect(panel.getByText('Recipient changes apply to future occurrences. Existing executions keep their saved destination.')).toBeVisible();
  await panel.getByLabel('Telegram result destination',{exact:true}).selectOption('bot-42:654321');
  await panel.getByLabel('Telegram failure notification destination',{exact:true}).selectOption('bot-42:123456');
  await panel.getByRole('button',{name:'Save recipients',exact:true}).click();
  await expect(scheduleCard).toContainText('Telegram destination user 654321');
  await expect(scheduleCard).toContainText('Telegram failure user 123456');
  await expect(panel.getByText(/Telegram destination user 654321/).first()).toBeVisible();
  expect(requests).toHaveLength(2);
  expect(scheduleAttempts).toHaveLength(2);
  expect(scheduleAttempts[0].key).toBeTruthy();
  expect(requests[0]).toMatchObject({name:'Daily health review',objective:'Review repository health',workspace:'C:\\fixture-project',mode:'authorized_automation',frequency:'cron',cron_expression:'* * * * * 17',missed_run_policy:'run_once',model:'fixture/model',timezone:browserTimezone,telegram_user_id:'123456',telegram_failure_user_id:'654321',quiet_hours:'22:00-07:00'});
  expect(requests[0].start_at).toMatch(/T\d{2}:\d{2}:17$/);
  expect(requests[1]).toEqual({telegram_user_id:'654321',telegram_failure_user_id:'123456'});
  linkedUsers.splice(0,1);
  await panel.getByRole('button',{name:'Refresh schedules',exact:true}).click();
  await panel.getByRole('button',{name:'Change Telegram recipients',exact:true}).click();
  await expect(panel.getByRole('status').filter({hasText:'no longer authorized'})).toBeVisible();
  await expect(panel.getByLabel('Telegram failure notification destination',{exact:true}).locator('option:disabled')).toHaveText('Previously saved destination bot-42:123456 (unavailable)');
  await expect(panel.getByRole('button',{name:'Save recipients',exact:true})).toBeDisabled();
  await panel.getByLabel('Telegram failure notification destination',{exact:true}).selectOption({label:'Use result destination for failures, if selected'});
  await panel.getByRole('button',{name:'Save recipients',exact:true}).click();
  await expect(panel.getByText(/Enabled/)).toBeVisible();
  expect(requests[2]).toEqual({telegram_user_id:'654321',telegram_failure_user_id:null});
  await panel.getByRole('button',{name:'Pause schedule',exact:true}).click();
  await expect(panel.getByRole('button',{name:'Resume schedule',exact:true})).toBeVisible();
  await panel.getByRole('button',{name:'Resume schedule',exact:true}).click();
  await expect(panel.getByRole('button',{name:'Pause schedule',exact:true})).toBeVisible();
  expect(errors).toEqual([]);
});

test('create and change a scheduled email destination from authorized senders',async({page})=>{
  const emailRequests:any[]=[];
  let saved:any;
  await page.route('http://127.0.0.1:8765/**',async route=>{
    const request=route.request(),url=new URL(request.url()),path=url.pathname;
    const headers={'access-control-allow-origin':'http://127.0.0.1:5173','access-control-allow-headers':'authorization,content-type,idempotency-key,last-event-id','access-control-allow-methods':'GET,POST,PUT,DELETE,OPTIONS'};
    if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
    if(path==='/models')return route.fulfill({json:[{id:'fixture/model'}],headers});
    if(path==='/providers')return route.fulfill({json:[{id:'lm-studio',status:'connected'}],headers});
    if(path==='/providers/lm-studio/config')return route.fulfill({json:{endpoint:'http://127.0.0.1:1234',selected_model:'fixture/model'},headers});
    if(path==='/providers/lm-studio/credential')return route.fulfill({json:{configured:false},headers});
    if(path==='/runs/latest-unfinished')return route.fulfill({json:null,headers});
    if(path==='/runs')return route.fulfill({json:{items:[],next_cursor:null},headers});
    if(path==='/memory'||path==='/memory/export')return route.fulfill({json:[],headers});
    if(path.startsWith('/execution/'))return route.fulfill({json:[],headers});
    if(path==='/schedules'&&request.method()==='GET')return route.fulfill({json:saved?[saved]:[],headers});
    if(path==='/channels/telegram/linked-users')return route.fulfill({json:{bot_account_id:null,users:[]},headers});
    if(path==='/channels/email')return route.fulfill({json:{configured:true,address:'agent@example.test',processed_messages:2,authorized_senders:['owner@example.test','ops@example.test'],deliveries:{},unknown_deliveries:[]},headers});
    if(path==='/schedules'&&request.method()==='POST'){
      const body=request.postDataJSON();
      expect(body.email_user_address).toBe('owner@example.test');
      expect(body.telegram_user_id).toBeUndefined();
      saved={id:'email-schedule',name:body.name??body.objective.slice(0,200),job_id:null,objective:body.objective,recurrence:{frequency:body.frequency,next_at:body.start_at,workspace:body.workspace,model:body.model},mode:body.mode,timezone:body.timezone,missed_run_policy:body.missed_run_policy,overlap_policy:'skip',quiet_hours:null,delivery_destination:'email:agent@example.test:owner@example.test',failure_notification_destination:null,enabled:true,created_at:'2026-12-01T00:00:00Z',updated_at:'2026-12-01T00:00:00Z',executions:[]};
      return route.fulfill({status:201,json:saved,headers});
    }
    if(path==='/schedules/email-schedule/delivery'&&request.method()==='PUT'){
      const body=request.postDataJSON();emailRequests.push(body);
      saved.email_user_address=body.email_user_address;
      saved.delivery_destination=body.email_user_address?`email:agent@example.test:${body.email_user_address}`:null;
      saved.failure_notification_destination=body.email_failure_address?`email:agent@example.test:${body.email_failure_address}`:null;
      return route.fulfill({json:saved,headers});
    }
    return route.fulfill({json:{status:'ok'},headers});
  });
  await page.goto('/');
  await page.getByLabel('Engine token').fill('x'.repeat(32));
  await page.getByRole('button',{name:'Connect',exact:true}).click();
  await selectLocalModel(page,'fixture/model');
  await page.getByLabel('Workspace path').fill('C:\\fixture-project');
  await navigateMainSection(page,'Automations');
  const panel=page.getByRole('region',{name:'Automations',exact:true});
  await panel.getByLabel('Scheduled objective',{exact:true}).fill('Send a scheduled email report');
  await panel.getByLabel('Email result destination (optional)',{exact:true}).selectOption('owner@example.test');
  await panel.getByRole('button',{name:'Create schedule',exact:true}).click();
  const card=panel.locator('.automation-schedule-card').filter({hasText:'Send a scheduled email report'});
  await expect(card).toContainText('Email destination owner@example.test');
  await card.getByRole('button',{name:'Change email recipients',exact:true}).click();
  await panel.getByLabel('Email result destination',{exact:true}).selectOption('ops@example.test');
  await panel.getByRole('button',{name:'Save recipients',exact:true}).click();
  await expect(card).toContainText('Email destination ops@example.test');
  expect(emailRequests).toEqual([{email_user_address:'ops@example.test',email_failure_address:null}]);
});

