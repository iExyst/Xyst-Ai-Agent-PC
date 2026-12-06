import {useEffect,useState} from 'react';
import {EngineRequestError,EngineClient,type WebhookDelivery} from './api/client.ts';

function isWebhookDelivery(value:unknown):value is WebhookDelivery {
  if(!value||typeof value!=='object')return false;
  const item=value as Record<string,unknown>;
  return typeof item.run_id==='string'&&typeof item.route_id==='string'&&
    ['awaiting_review','pending','sending','sent','unknown','failed','cancelled'].includes(String(item.state))&&
    (item.response_status===null||typeof item.response_status==='number')&&
    (item.error===null||typeof item.error==='string')&&
    (item.resolution===null||item.resolution==='confirmed_delivered'||item.resolution==='confirmed_not_delivered')&&
    (item.resolved_at===null||typeof item.resolved_at==='string')&&
    typeof item.created_at==='string'&&typeof item.updated_at==='string';
}

export function WebhookDeliveryPanel({client,runId,runState}:{client:EngineClient;runId:string;runState:string}) {
  const [delivery,setDelivery]=useState<WebhookDelivery>();
  const [missing,setMissing]=useState(false);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [confirmedDelivered,setConfirmedDelivered]=useState(false);
  const [confirmedNotDelivered,setConfirmedNotDelivered]=useState(false);
  const [error,setError]=useState('');
  useEffect(()=>{
    let current=true;
    setLoading(true);setError('');setMissing(false);setDelivery(undefined);
    void client.webhookDelivery(runId).then(value=>{if(current){if(isWebhookDelivery(value))setDelivery(value);else setError('The engine returned an invalid callback status.');}}).catch(failure=>{
      if(!current)return;
      if(failure instanceof EngineRequestError&&failure.status===404)setMissing(true);
      else setError(String(failure));
    }).finally(()=>{if(current)setLoading(false);});
    return()=>{current=false;};
  },[client,runId]);
  async function reconcile(resolution:'confirmed_delivered'|'confirmed_not_delivered'){
    setBusy(true);setError('');
    try{const value=await client.reconcileWebhookDelivery(runId,resolution);if(!isWebhookDelivery(value))throw new Error('The engine returned an invalid callback status.');setDelivery(value);setConfirmedDelivered(false);setConfirmedNotDelivered(false);}
    catch(failure){setError(String(failure));}
    finally{setBusy(false);}
  }
  if(loading)return <section aria-label="Webhook delivery" className="task-review"><h2>Webhook reply</h2><p role="status">Checking whether this run has a configured callback…</p></section>;
  if(missing&&!error)return null;
  return <section aria-label="Webhook delivery" className="task-review"><h2>Webhook reply</h2>
    {delivery&&<>
      <p>Route: <code>{delivery.route_id}</code> · Status: <strong>{delivery.state.replaceAll('_',' ')}</strong></p>
      {delivery.response_status!==null&&<p>Receiver returned HTTP {delivery.response_status}.</p>}
      {delivery.error&&<p role={delivery.state==='unknown'||delivery.state==='failed'?'alert':'status'}>{delivery.error}</p>}
      {delivery.resolution==='confirmed_delivered'&&<p role="status">You confirmed that the receiver got this reply.</p>}
      {delivery.resolution==='confirmed_not_delivered'&&<p role="status">You confirmed the previous attempt was not delivered and authorized one retry. Check the status below to see whether that retry was confirmed.</p>}
      {(delivery.state==='unknown'||delivery.state==='failed')&&runState==='completed'&&<div>
        <p>Check the receiving service before you choose. A timeout or HTTP error can happen after a receiver has already processed a reply. X.A.A. never retries automatically.</p>
        <label><input type="checkbox" checked={confirmedDelivered} disabled={busy} onChange={event=>{setConfirmedDelivered(event.target.checked);if(event.target.checked)setConfirmedNotDelivered(false);}}/>I checked the receiver and confirmed it got this reply.</label>
        <button type="button" disabled={busy||!confirmedDelivered} onClick={()=>void reconcile('confirmed_delivered')}>Mark as delivered</button>
        <label><input type="checkbox" checked={confirmedNotDelivered} disabled={busy} onChange={event=>{setConfirmedNotDelivered(event.target.checked);if(event.target.checked)setConfirmedDelivered(false);}}/>I checked the receiver and confirmed it did not get this reply.</label>
        <button type="button" disabled={busy||!confirmedNotDelivered} onClick={()=>void reconcile('confirmed_not_delivered')}>{busy?'Reconciling…':'Confirm and retry once'}</button>
      </div>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
