import {useEffect,useRef,useState} from 'react';
import {open} from '@tauri-apps/plugin-dialog';
import type {A2AListenerStatus,A2AOutboundPeer,A2AOutboundTask,ChannelIdentityBinding,EmailChannelStatus,EngineClient,IrcChannelStatus,LineChannelStatus,NtfyChannelStatus,TelegramChannelStatus,WebhookChannelStatus,WebhookRoute} from './api/client.ts';
import {InlineConfirmation} from './InlineConfirmation.tsx';

function canCancelA2ATask(task:A2AOutboundTask): boolean {
  const status=(task.remote_task?.status as {state?:unknown}|undefined)?.state;
  return typeof status!=='string'||!['TASK_STATE_COMPLETED','TASK_STATE_CANCELED','TASK_STATE_FAILED','TASK_STATE_REJECTED'].includes(status);
}

export function ChannelsPanel({client}:{client:EngineClient}) {
  const [status,setStatus]=useState<TelegramChannelStatus>();
  const [token,setToken]=useState('');
  const [telegramAllowedGroups,setTelegramAllowedGroups]=useState('');
  const [pairing,setPairing]=useState<{code:string;expires_at:string}>();
  const [busy,setBusy]=useState(false);
  const [confirmRevoke,setConfirmRevoke]=useState(false);
  const [reconcileChoice,setReconcileChoice]=useState<{updateId:number;resolution:'delivered'|'retry'}>();
  const [emailReconcileChoice,setEmailReconcileChoice]=useState<{uidValidity:string;uid:string;resolution:'delivered'|'retry'}>();
  const [error,setError]=useState('');
  const [email,setEmail]=useState<EmailChannelStatus>();
  const [ntfy,setNtfy]=useState<NtfyChannelStatus>();
  const [irc,setIrc]=useState<IrcChannelStatus>();
  const [ircReconcileChoice,setIrcReconcileChoice]=useState<{messageId:string;resolution:'delivered'|'retry'}>();
  const [ircServer,setIrcServer]=useState('irc.libera.chat');
  const [ircPort,setIrcPort]=useState('6697');
  const [ircNickname,setIrcNickname]=useState('');
  const [ircSaslAccount,setIrcSaslAccount]=useState('');
  const [ircSaslPassword,setIrcSaslPassword]=useState('');
  const [ircChannels,setIrcChannels]=useState('');
  const [ircAllowedAccounts,setIrcAllowedAccounts]=useState('');
  const [ntfyServer,setNtfyServer]=useState('https://ntfy.sh');
  const [ntfyTopic,setNtfyTopic]=useState('');
  const [ntfyPublishTopic,setNtfyPublishTopic]=useState('');
  const [ntfyReadToken,setNtfyReadToken]=useState('');
  const [ntfyPublishToken,setNtfyPublishToken]=useState('');
  const [ntfyReconcileChoice,setNtfyReconcileChoice]=useState<{messageId:string;resolution:'delivered'|'retry'}>();
  const [webhook,setWebhook]=useState<WebhookChannelStatus>();
  const [lineStatus,setLineStatus]=useState<LineChannelStatus>();
  const [webhookRoutes,setWebhookRoutes]=useState<WebhookRoute[]>([]);
  const [webhookRouteId,setWebhookRouteId]=useState('');
  const [webhookRouteName,setWebhookRouteName]=useState('');
  const [webhookCallbackUrl,setWebhookCallbackUrl]=useState('');
  const [webhookRouteSecret,setWebhookRouteSecret]=useState('');
  const [a2a,setA2a]=useState<{configured:boolean}>();
  const [a2aListener,setA2aListener]=useState<A2AListenerStatus>();
  const [a2aSecret,setA2aSecret]=useState('');
  const [a2aNetwork,setA2aNetwork]=useState(false);
  const [a2aPort,setA2aPort]=useState('8766');
  const [a2aTlsCertPath,setA2aTlsCertPath]=useState('');
  const [a2aTlsKeyPath,setA2aTlsKeyPath]=useState('');
  const [a2aOutboundPeers,setA2aOutboundPeers]=useState<A2AOutboundPeer[]>([]);
  const [a2aPeerName,setA2aPeerName]=useState('');
  const [a2aPeerCardUrl,setA2aPeerCardUrl]=useState('');
  const [a2aPeerToken,setA2aPeerToken]=useState('');
  const [a2aPeerCredentialEdits,setA2aPeerCredentialEdits]=useState<Record<string,string>>({});
  const [a2aSelectedPeerId,setA2aSelectedPeerId]=useState('');
  const [a2aOutboundText,setA2aOutboundText]=useState('');
  const [a2aOutboundImage,setA2aOutboundImage]=useState('');
  const [a2aOutboundImageName,setA2aOutboundImageName]=useState('');
  const [a2aOutboundDocument,setA2aOutboundDocument]=useState('');
  const [a2aOutboundDocumentName,setA2aOutboundDocumentName]=useState('');
  const [a2aOutboundAudio,setA2aOutboundAudio]=useState('');
  const [a2aOutboundAudioName,setA2aOutboundAudioName]=useState('');
  const [a2aImageReading,setA2aImageReading]=useState(false);
  const a2aOutboundImageInput=useRef<HTMLInputElement>(null);
  const a2aOutboundDocumentInput=useRef<HTMLInputElement>(null);
  const a2aOutboundAudioInput=useRef<HTMLInputElement>(null);
  const [a2aOutboundKey,setA2aOutboundKey]=useState(()=>crypto.randomUUID().replaceAll('-',''));
  const [a2aOutboundTasks,setA2aOutboundTasks]=useState<A2AOutboundTask[]>([]);
  const [a2aSelectedTask,setA2aSelectedTask]=useState<A2AOutboundTask>();
  const [identityBindings,setIdentityBindings]=useState<ChannelIdentityBinding[]>([]);
  const [identitySource,setIdentitySource]=useState('');
  const [identityTarget,setIdentityTarget]=useState('');
  const [sharedHistoryBinding,setSharedHistoryBinding]=useState('');
  const [identityAddSelections,setIdentityAddSelections]=useState<Record<string,string>>({});
  const [identityMergeSelections,setIdentityMergeSelections]=useState<Record<string,string>>({});
  const [confirmIdentityMerge,setConfirmIdentityMerge]=useState<{targetLinkId:string;sourceLinkId:string}>();
  const [confirmIdentityRevoke,setConfirmIdentityRevoke]=useState('');
  const [webhookSecret,setWebhookSecret]=useState('');
  const [lineChannelSecret,setLineChannelSecret]=useState('');
  const [lineChannelAccessToken,setLineChannelAccessToken]=useState('');
  const [lineReplyEnabled,setLineReplyEnabled]=useState(false);
  const [linePushFallbackEnabled,setLinePushFallbackEnabled]=useState(false);
  const [lineReplyToReconcile,setLineReplyToReconcile]=useState<string>();
  const [lineAllowedUserIds,setLineAllowedUserIds]=useState('');
  const [lineAllowedGroupIds,setLineAllowedGroupIds]=useState('');
  const [lineAllowedRoomIds,setLineAllowedRoomIds]=useState('');
  const [emailAddress,setEmailAddress]=useState('');
  const [emailPassword,setEmailPassword]=useState('');
  const [imapHost,setImapHost]=useState('');
  const [smtpHost,setSmtpHost]=useState('');
  const [allowedSenders,setAllowedSenders]=useState('');
  const [authservId,setAuthservId]=useState('');

  async function refresh() {
    try {
      const currentTelegram=await client.telegramStatus();setStatus(currentTelegram);setTelegramAllowedGroups((currentTelegram.allowed_group_ids??[]).join(', '));setWebhook(await client.webhookStatus());const currentLine=await client.lineStatus();setLineStatus(currentLine);setLineReplyEnabled(currentLine.reply_enabled);setLinePushFallbackEnabled(currentLine.push_fallback_enabled);setWebhookRoutes(await client.webhookRoutes());setA2a(await client.a2aStatus());
      const listener=await client.a2aListenerStatus();setA2aListener(listener);setA2aNetwork(listener.allow_network);setA2aPort(String(listener.port));setA2aTlsCertPath(listener.tls_cert_path??'');setA2aTlsKeyPath(listener.tls_key_path??'');
      const peers=await client.a2aOutboundPeers();setA2aOutboundPeers(peers);setA2aSelectedPeerId(current=>peers.some(peer=>peer.id===current)?current:(peers[0]?.id??''));setA2aOutboundTasks(await client.a2aOutboundTasks());
      setIdentityBindings(await client.channelIdentityBindings());setError('');
    }
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not read Telegram status.');}
  }
  useEffect(()=>{void refresh();void client.emailStatus().then(setEmail).catch(failure=>setError(String(failure)));void client.ntfyStatus().then(value=>{setNtfy(value);if(value.configured){setNtfyServer(value.server_url??'https://ntfy.sh');setNtfyTopic(value.topic??'');setNtfyPublishTopic(value.publish_topic??'');}}).catch(failure=>setError(String(failure)));void client.ircStatus().then(value=>{setIrc(value);if(value.configured){setIrcServer(value.server??'');setIrcPort(String(value.port??6697));setIrcNickname(value.nickname??'');setIrcSaslAccount(value.sasl_account??'');setIrcChannels(value.channels.join(', '));setIrcAllowedAccounts(value.allowed_accounts.join(', '));}}).catch(failure=>setError(String(failure)));},[client]);

  async function saveToken() {
    setBusy(true);setError('');
    try {setStatus(await client.setTelegramToken(token));setToken('');setPairing(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not verify or save the Telegram bot token.');}
    finally {setBusy(false);}
  }

  async function clearToken() {
    setBusy(true);setError('');
    try {setStatus(await client.clearTelegramToken());setPairing(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear the Telegram bot token.');}
    finally {setBusy(false);}
  }
  async function makePairing() {
    setBusy(true);setError('');
    try {setPairing(await client.telegramPairing());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not create a pairing code.');}
    finally {setBusy(false);}
  }

  async function saveTelegramGroups() {
    const ids=telegramAllowedGroups.split(',').map(value=>value.trim()).filter(Boolean);
    setBusy(true);setError('');
    try {setStatus(await client.setTelegramAllowedGroups(ids));}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save Telegram group allowlist.');}
    finally {setBusy(false);}
  }

  async function revokeLinks() {
    setBusy(true);setError('');
    try {await client.revokeTelegramLinks();setStatus(await client.telegramStatus());setPairing(undefined);setConfirmRevoke(false);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not revoke Telegram links.');}
    finally {setBusy(false);}
  }

  async function reconcileTelegramDelivery() {
    if(!reconcileChoice)return;
    setBusy(true);setError('');
    try {setStatus(await client.reconcileTelegramDelivery(reconcileChoice.updateId,reconcileChoice.resolution));setReconcileChoice(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the Telegram delivery.');}
    finally {setBusy(false);}
  }

  async function reconcileEmailDelivery() {
    if(!emailReconcileChoice)return;
    setBusy(true);setError('');
    try {setEmail(await client.reconcileEmailDelivery(emailReconcileChoice.uidValidity,emailReconcileChoice.uid,emailReconcileChoice.resolution));setEmailReconcileChoice(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the email reply.');}
    finally {setBusy(false);}
  }

  async function linkChannelIdentities() {
    if(!identitySource||!identityTarget||identitySource===identityTarget||!sharedHistoryBinding)return;
    setBusy(true);setError('');
    try {await client.createChannelIdentityLink([identitySource,identityTarget],sharedHistoryBinding);setIdentitySource('');setIdentityTarget('');setSharedHistoryBinding('');await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not link these channel identities.');}
    finally {setBusy(false);}
  }

  async function unlinkChannelIdentities(linkId:string) {
    setBusy(true);setError('');
    try {await client.revokeChannelIdentityLink(linkId);setConfirmIdentityRevoke('');await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not unlink these channel identities.');}
    finally {setBusy(false);}
  }

  async function addChannelIdentity(linkId:string) {
    const bindingId=identityAddSelections[linkId];
    if(!bindingId)return;
    setBusy(true);setError('');
    try {await client.addChannelIdentityLinkMember(linkId,bindingId);setIdentityAddSelections(current=>({...current,[linkId]:''}));await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not add this account to the linked conversation.');}
    finally {setBusy(false);}
  }

  async function mergeChannelIdentities() {
    if(!confirmIdentityMerge)return;
    setBusy(true);setError('');
    try {await client.mergeChannelIdentityLinks(confirmIdentityMerge.targetLinkId,confirmIdentityMerge.sourceLinkId);setConfirmIdentityMerge(undefined);setIdentityMergeSelections(current=>({...current,[confirmIdentityMerge.targetLinkId]:''}));await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not merge these channel identity groups.');}
    finally {setBusy(false);}
  }

  async function saveEmail() {
    setBusy(true);setError('');
    try {setEmail(await client.setEmailAccount({address:emailAddress,password:emailPassword,imap_host:imapHost,smtp_host:smtpHost,allowed_senders:allowedSenders.split(',').map(value=>value.trim()).filter(Boolean),imap_port:993,smtp_port:587,smtp_security:'starttls',authserv_id:authservId}));setEmailPassword('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save email settings.');}
    finally {setBusy(false);}
  }

  async function saveLineChannel() {
    setBusy(true);setError('');
    try {
      const saved=await client.setLineChannel({channel_secret:lineChannelSecret,channel_access_token:lineChannelAccessToken.trim()||null,allowed_user_ids:lineAllowedUserIds.split(',').map(value=>value.trim()).filter(Boolean),allowed_group_ids:lineAllowedGroupIds.split(',').map(value=>value.trim()).filter(Boolean),allowed_room_ids:lineAllowedRoomIds.split(',').map(value=>value.trim()).filter(Boolean),reply_enabled:lineReplyEnabled,push_fallback_enabled:lineReplyEnabled&&linePushFallbackEnabled});setLineStatus(saved);setLineReplyEnabled(saved.reply_enabled);setLinePushFallbackEnabled(saved.push_fallback_enabled);
      setLineChannelSecret('');setLineChannelAccessToken('');
    }
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save LINE settings.');}
    finally {setBusy(false);}
  }

  async function clearLineChannel() {
    setBusy(true);setError('');
    try {setLineStatus(await client.clearLineChannel());setLineChannelSecret('');setLineChannelAccessToken('');setLineAllowedUserIds('');setLineAllowedGroupIds('');setLineAllowedRoomIds('');setLineReplyEnabled(false);setLinePushFallbackEnabled(false);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear LINE settings.');}
    finally {setBusy(false);}
  }

  async function reconcileLineReply() {
    if(!lineReplyToReconcile)return;
    setBusy(true);setError('');
    try {setLineStatus(await client.reconcileLineReply(lineReplyToReconcile));setLineReplyToReconcile(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the LINE reply.');}
    finally {setBusy(false);}
  }

  async function clearEmail() {
    setBusy(true);setError('');
    try {setEmail(await client.clearEmailAccount());setEmailPassword('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear email settings.');}
    finally {setBusy(false);}
  }

  async function saveNtfy() {
    setBusy(true);setError('');
    try {setNtfy(await client.setNtfyAccount({server_url:ntfyServer,topic:ntfyTopic,publish_topic:ntfyPublishTopic||null,read_token:ntfyReadToken,publish_token:ntfyPublishToken}));setNtfyReadToken('');setNtfyPublishToken('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save ntfy settings.');}
    finally {setBusy(false);}
  }

  async function clearNtfy() {
    setBusy(true);setError('');
    try {setNtfy(await client.clearNtfyAccount());setNtfyReadToken('');setNtfyPublishToken('');setNtfyTopic('');setNtfyPublishTopic('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear ntfy settings.');}
    finally {setBusy(false);}
  }

  async function saveIrc() {
    const port=Number(ircPort);
    if(!Number.isInteger(port)||port<1||port>65535){setError('Choose an IRC TLS port from 1 through 65535.');return;}
    const channels=ircChannels.split(',').map(value=>value.trim()).filter(Boolean);
    const allowed_accounts=ircAllowedAccounts.split(',').map(value=>value.trim()).filter(Boolean);
    setBusy(true);setError('');
    try {setIrc(await client.setIrcAccount({server:ircServer,port,nickname:ircNickname,sasl_account:ircSaslAccount,sasl_password:ircSaslPassword,channels,allowed_accounts}));setIrcSaslPassword('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save IRC settings.');}
    finally {setBusy(false);}
  }

  async function clearIrc() {
    setBusy(true);setError('');
    try {setIrc(await client.clearIrcAccount());setIrcSaslPassword('');setIrcNickname('');setIrcSaslAccount('');setIrcChannels('');setIrcAllowedAccounts('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear IRC settings.');}
    finally {setBusy(false);}
  }

  async function reconcileIrcDelivery() {
    if(!ircReconcileChoice)return;
    setBusy(true);setError('');
    try {setIrc(await client.reconcileIrcDelivery(ircReconcileChoice.messageId,ircReconcileChoice.resolution));setIrcReconcileChoice(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the IRC reply.');}
    finally {setBusy(false);}
  }

  async function reconcileNtfyDelivery() {
    if(!ntfyReconcileChoice)return;
    setBusy(true);setError('');
    try {setNtfy(await client.reconcileNtfyDelivery(ntfyReconcileChoice.messageId,ntfyReconcileChoice.resolution));setNtfyReconcileChoice(undefined);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not reconcile the ntfy reply.');}
    finally {setBusy(false);}
  }

  async function rotateWebhookSecret() {
    setBusy(true);setError('');
    try {const result=await client.createWebhookCredential();setWebhook({configured:result.configured});setWebhookSecret(result.secret);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not create the webhook secret.');}
    finally {setBusy(false);}
  }

  async function clearWebhook() {
    setBusy(true);setError('');
    try {setWebhook(await client.clearWebhookCredential());setWebhookSecret('');}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not disable webhook ingress.');}
    finally {setBusy(false);}
  }

  async function createWebhookRoute() {
    setBusy(true);setError('');
    try {
      const route=await client.createWebhookRoute({id:webhookRouteId.trim(),name:webhookRouteName.trim(),callback_url:webhookCallbackUrl.trim()});
      setWebhookRouteSecret(route.secret);setWebhookRouteId('');setWebhookRouteName('');setWebhookCallbackUrl('');setWebhookRoutes(await client.webhookRoutes());
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not create the webhook route.');}
    finally {setBusy(false);}
  }

  async function deleteWebhookRoute(routeId:string) {
    setBusy(true);setError('');
    try {await client.deleteWebhookRoute(routeId);setWebhookRoutes(await client.webhookRoutes());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not remove the webhook route.');}
    finally {setBusy(false);}
  }

  async function rotateWebhookRouteCredential(routeId:string) {
    setBusy(true);setError('');
    try {const route=await client.rotateWebhookRouteCredential(routeId);setWebhookRouteSecret(route.secret);setWebhookRoutes(await client.webhookRoutes());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not rotate the webhook route secret.');}
    finally {setBusy(false);}
  }

  async function createA2ACredential() {
    setBusy(true);setError('');
    try {const result=await client.createA2ACredential();setA2a({configured:result.configured});setA2aSecret(result.secret);}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not create the A2A peer credential.');}
    finally {setBusy(false);}
  }

  async function clearA2ACredential() {
    setBusy(true);setError('');
    try {await client.clearA2ACredential();setA2a({configured:false});setA2aSecret('');await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear the A2A peer credential.');}
    finally {setBusy(false);}
  }

  async function saveA2AListener(enabled:boolean) {
    const port=Number(a2aPort);
    if(!Number.isInteger(port)||port<1024||port>65535){setError('Choose an A2A port from 1024 through 65535.');return;}
    setBusy(true);setError('');
    try {setA2aListener(await client.updateA2AListener({enabled,bind_address:a2aNetwork?'0.0.0.0':'127.0.0.1',port,allow_network:a2aNetwork,tls_cert_path:a2aTlsCertPath||null,tls_key_path:a2aTlsKeyPath||null}));}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not update the A2A listener.');}
    finally {setBusy(false);}
  }

  async function chooseA2aTlsCert() {
    try {
      const selected=await open({directory:false,multiple:false,title:'Select A2A TLS certificate',filters:[{name:'PEM certificate',extensions:['pem','crt','cer']}]});
      if(typeof selected==='string')setA2aTlsCertPath(selected);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not select the A2A TLS certificate.');}
  }

  async function chooseA2aTlsKey() {
    try {
      const selected=await open({directory:false,multiple:false,title:'Select A2A TLS private key',filters:[{name:'PEM private key',extensions:['pem','key']}]});
      if(typeof selected==='string')setA2aTlsKeyPath(selected);
    } catch(failure) {setError(failure instanceof Error?failure.message:'Could not select the A2A TLS private key.');}
  }

  async function createA2AOutboundPeer() {
    setBusy(true);setError('');
    try {const peer=await client.createA2AOutboundPeer({name:a2aPeerName,agent_card_url:a2aPeerCardUrl,bearer_token:a2aPeerToken});setA2aPeerName('');setA2aPeerCardUrl('');setA2aPeerToken('');setA2aSelectedPeerId(peer.id);await refresh();}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not save the A2A peer.');}
    finally {setBusy(false);}
  }

  async function rotateA2AOutboundCredential(peerId:string) {
    const value=a2aPeerCredentialEdits[peerId]??'';if(!value.trim())return;
    setBusy(true);setError('');
    try {const peer=await client.setA2AOutboundPeerCredential(peerId,value);setA2aPeerCredentialEdits(current=>({...current,[peerId]:''}));setA2aOutboundPeers(current=>current.map(item=>item.id===peer.id?peer:item));}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not update the A2A peer credential.');}
    finally {setBusy(false);}
  }

  async function clearA2AOutboundCredential(peerId:string) {
    setBusy(true);setError('');
    try {await client.clearA2AOutboundPeerCredential(peerId);setA2aOutboundPeers(current=>current.map(peer=>peer.id===peerId?{...peer,configured:false}:peer));}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not clear the A2A peer credential.');}
    finally {setBusy(false);}
  }

  async function sendA2AOutboundTask() {
    if(!a2aSelectedPeerId||!a2aOutboundText.trim())return;
    setBusy(true);setError('');
    try {const task=await client.sendA2AOutboundTask(a2aSelectedPeerId,a2aOutboundText,a2aOutboundKey,a2aOutboundImage||undefined,a2aOutboundDocument||undefined,a2aOutboundDocumentName||undefined,a2aOutboundAudio||undefined,a2aOutboundAudioName||undefined);setA2aSelectedTask(task);setA2aOutboundTasks(await client.a2aOutboundTasks());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not submit the A2A task.');}
    finally {setBusy(false);}
  }

  function selectA2AOutboundImage(file:File|undefined) {
    if(!file){setA2aOutboundImage('');setA2aOutboundImageName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));return;}
    setA2aOutboundDocument('');setA2aOutboundDocumentName('');if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';
    setA2aOutboundAudio('');setA2aOutboundAudioName('');if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';
    if(file.size<1||file.size>3*1024*1024||!['image/png','image/jpeg','image/gif','image/webp'].includes(file.type)){
      setA2aOutboundImage('');setA2aOutboundImageName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';setError('Choose a PNG, JPEG, GIF or WebP image no larger than 3 MiB.');return;
    }
    setA2aImageReading(true);
    const reader=new FileReader();
    reader.onerror=()=>{setA2aImageReading(false);setA2aOutboundImage('');setA2aOutboundImageName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';setError('The selected A2A image could not be read.');};
    reader.onload=()=>{
      setA2aImageReading(false);
      if(typeof reader.result!=='string'||!reader.result.startsWith(`data:${file.type};base64,`)){setA2aOutboundImage('');setA2aOutboundImageName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';setError('The selected A2A image could not be encoded.');return;}
      setA2aOutboundImage(reader.result);setA2aOutboundImageName(file.name);setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));setError('');
    };
    reader.readAsDataURL(file);
  }

  function selectA2AOutboundDocument(file:File|undefined) {
    if(!file){setA2aOutboundDocument('');setA2aOutboundDocumentName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));return;}
    setA2aOutboundImage('');setA2aOutboundImageName('');if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';
    setA2aOutboundAudio('');setA2aOutboundAudioName('');if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';
    const lower=file.name.toLowerCase();
    const types:Record<string,string>={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','.csv':'text/csv','.md':'text/markdown','.txt':'text/plain'};
    const extension=Object.keys(types).find(item=>lower.endsWith(item));
    const mediaType=extension?(types[extension]??''):file.type;
    if(file.size<1||file.size>4*1024*1024||!Object.values(types).includes(mediaType)){
      setA2aOutboundDocument('');setA2aOutboundDocumentName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';setError('Choose a PDF, DOCX, XLSX, CSV, Markdown or UTF-8 text document no larger than 4 MiB.');return;
    }
    setA2aImageReading(true);
    const reader=new FileReader();
    reader.onerror=()=>{setA2aImageReading(false);setA2aOutboundDocument('');setA2aOutboundDocumentName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';setError('The selected A2A document could not be read.');};
    reader.onload=()=>{setA2aImageReading(false);if(typeof reader.result!=='string'||!reader.result.startsWith(`data:${mediaType};base64,`)){setA2aOutboundDocument('');setA2aOutboundDocumentName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';setError('The selected A2A document could not be encoded.');return;}setA2aOutboundDocument(reader.result);setA2aOutboundDocumentName(file.name);setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));setError('');};
    reader.readAsDataURL(new File([file],file.name,{type:mediaType}));
  }

  function selectA2AOutboundAudio(file:File|undefined) {
    if(!file){setA2aOutboundAudio('');setA2aOutboundAudioName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));return;}
    setA2aOutboundImage('');setA2aOutboundImageName('');if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';
    setA2aOutboundDocument('');setA2aOutboundDocumentName('');if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';
    if(file.size<1||file.size>4*1024*1024||!(file.type==='audio/wav'||file.name.toLowerCase().endsWith('.wav'))){
      setA2aOutboundAudio('');setA2aOutboundAudioName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';setError('Choose a PCM WAV audio file no larger than 4 MiB.');return;
    }
    setA2aImageReading(true);
    const reader=new FileReader();
    reader.onerror=()=>{setA2aImageReading(false);setA2aOutboundAudio('');setA2aOutboundAudioName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';setError('The selected A2A audio could not be read.');};
    reader.onload=()=>{setA2aImageReading(false);if(typeof reader.result!=='string'||!reader.result.startsWith('data:audio/wav;base64,')){setA2aOutboundAudio('');setA2aOutboundAudioName('');setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';setError('The selected A2A audio could not be encoded.');return;}setA2aOutboundAudio(reader.result);setA2aOutboundAudioName(file.name);setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));setError('');};
    reader.readAsDataURL(new File([file],file.name,{type:'audio/wav'}));
  }

  async function refreshA2AOutboundTask(taskId:string) {
    setBusy(true);setError('');
    try {const task=await client.refreshA2AOutboundTask(taskId);setA2aSelectedTask(task);setA2aOutboundTasks(await client.a2aOutboundTasks());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not refresh the A2A task.');}
    finally {setBusy(false);}
  }

  async function cancelA2AOutboundTask(taskId:string) {
    if(!window.confirm('Ask the remote agent to stop this task?'))return;
    setBusy(true);setError('');
    try {const task=await client.cancelA2AOutboundTask(taskId);setA2aSelectedTask(task);setA2aOutboundTasks(await client.a2aOutboundTasks());}
    catch(failure) {setError(failure instanceof Error?failure.message:'Could not cancel the remote A2A task.');}
    finally {setBusy(false);}
  }

  return <section aria-labelledby="channels-title">
    <h2 id="channels-title">Messaging channels</h2>
    <h3>Cross-channel identity links</h3>
    <p>Link only accounts you control. Linking shares the selected account's saved conversation history and future conversation context with both accounts. The other account's previous history is not merged. Unlinking starts separate empty conversations; the shared history stays available in local session history.</p>
    {(()=>{
      const available=identityBindings.filter(binding=>binding.identity_link_id===null&&binding.authorized);
      const source=available.find(binding=>binding.id===identitySource);
      const targets=available.filter(binding=>binding.id!==identitySource&&binding.channel!==source?.channel);
      const groups=new Map<string,ChannelIdentityBinding[]>();
      for(const binding of identityBindings)if(binding.identity_link_id){groups.set(binding.identity_link_id,[...(groups.get(binding.identity_link_id)??[]),binding]);}
      return <>
        <label htmlFor="identity-link-source">First authorized account</label>
        <select id="identity-link-source" value={identitySource} onChange={event=>{setIdentitySource(event.target.value);setIdentityTarget('');setSharedHistoryBinding(event.target.value);}} disabled={busy}>
          <option value="">Choose an account</option>
          {available.map(binding=><option key={binding.id} value={binding.id}>{binding.channel} · {binding.external_identity} · account {binding.account_id}</option>)}
        </select>
        <label htmlFor="identity-link-target">Second account from another channel</label>
        <select id="identity-link-target" value={identityTarget} onChange={event=>setIdentityTarget(event.target.value)} disabled={busy||!source}>
          <option value="">Choose a different channel account</option>
          {targets.map(binding=><option key={binding.id} value={binding.id}>{binding.channel} · {binding.external_identity} · account {binding.account_id}</option>)}
        </select>
        {identitySource&&identityTarget&&<fieldset><legend>Conversation history to share</legend>
          {[identitySource,identityTarget].map(id=>{const binding=available.find(item=>item.id===id);return binding?<label key={id}><input type="radio" name="shared-history" value={id} checked={sharedHistoryBinding===id} onChange={()=>setSharedHistoryBinding(id)} disabled={busy}/>{binding.channel} · {binding.external_identity} · {binding.title??'saved session'}</label>:null;})}
        </fieldset>}
        <button type="button" onClick={()=>void linkChannelIdentities()} disabled={busy||!identitySource||!identityTarget||!sharedHistoryBinding}>Link accounts and share selected history</button>
        {groups.size>0&&<ul aria-label="Active cross-channel identity links">{[...groups].map(([linkId,members])=>{
          const memberChannels=new Set(members.map(binding=>binding.channel));
          const additions=available.filter(binding=>!memberChannels.has(binding.channel));
          const mergeSources=members.every(binding=>binding.authorized)?[...groups].filter(([sourceId,sourceMembers])=>sourceId!==linkId&&sourceMembers.every(binding=>binding.authorized)&&sourceMembers.every(binding=>!memberChannels.has(binding.channel))):[];
          const addLabel=`Account to add to ${members.map(binding=>binding.external_identity).join(' and ')}`;
          return <li key={linkId}>
            <span>{members.map(binding=>`${binding.channel}: ${binding.external_identity}${binding.authorized?'':' (not currently authorized)'}`).join(' ↔ ')} · shared history from {members[0]?.session_channel}</span>
            {additions.length>0&&<div><label htmlFor={`identity-add-${linkId}`}>{addLabel}</label><select id={`identity-add-${linkId}`} value={identityAddSelections[linkId]??''} onChange={event=>setIdentityAddSelections(current=>({...current,[linkId]:event.target.value}))} disabled={busy}><option value="">Choose another channel account</option>{additions.map(binding=><option key={binding.id} value={binding.id}>{binding.channel} · {binding.external_identity} · account {binding.account_id}</option>)}</select><button type="button" onClick={()=>void addChannelIdentity(linkId)} disabled={busy||!identityAddSelections[linkId]}>Add account to linked conversation</button></div>}
            {mergeSources.length>0&&<div><label htmlFor={`identity-merge-${linkId}`}>Other identity group to add to this group's history</label><select id={`identity-merge-${linkId}`} value={identityMergeSelections[linkId]??''} onChange={event=>setIdentityMergeSelections(current=>({...current,[linkId]:event.target.value}))} disabled={busy}><option value="">Choose another identity group</option>{mergeSources.map(([sourceId,sourceMembers])=><option key={sourceId} value={sourceId}>{sourceMembers.map(binding=>`${binding.channel}: ${binding.external_identity}`).join(' ↔ ')}</option>)}</select><button type="button" onClick={()=>setConfirmIdentityMerge({targetLinkId:linkId,sourceLinkId:identityMergeSelections[linkId]??''})} disabled={busy||!identityMergeSelections[linkId]} aria-expanded={confirmIdentityMerge?.targetLinkId===linkId} aria-controls={`identity-merge-confirmation-${linkId}`}>Merge into this group's history</button></div>}
            <InlineConfirmation id={`identity-merge-confirmation-${linkId}`} open={confirmIdentityMerge?.targetLinkId===linkId} label="Confirm identity group merge"><p>This group’s selected history will stay active. The other group’s members will continue in it, and that group’s earlier session will remain in local session history without being combined. Both groups must still be authorized.</p><button type="button" onClick={()=>void mergeChannelIdentities()} disabled={busy}>Confirm merge into this history</button><button type="button" onClick={()=>setConfirmIdentityMerge(undefined)} disabled={busy}>Cancel</button></InlineConfirmation>
            <button type="button" onClick={()=>setConfirmIdentityRevoke(linkId)} disabled={busy||confirmIdentityRevoke===linkId} aria-expanded={confirmIdentityRevoke===linkId} aria-controls={`identity-unlink-confirmation-${linkId}`}>Unlink these accounts</button>
            <InlineConfirmation id={`identity-unlink-confirmation-${linkId}`} open={confirmIdentityRevoke===linkId} label="Confirm unlink accounts"><p>All linked accounts will get separate new conversations. The shared session remains in local history.</p><button type="button" onClick={()=>void unlinkChannelIdentities(linkId)} disabled={busy}>Confirm unlink</button><button type="button" onClick={()=>setConfirmIdentityRevoke('')} disabled={busy}>Cancel</button></InlineConfirmation>
          </li>;
        })}</ul>}
      </>;
    })()}
    <h3>Agent-to-agent (A2A)</h3>
    <p>A2A requests use the shared coordinator in Observe mode with no workspace or tool grants. The peer secret is stored in Windows Credential Manager and shown once when created.</p>
    <div className="controls">
      {!a2a?.configured&&<button type="button" onClick={()=>void createA2ACredential()} disabled={busy}>Create A2A peer credential</button>}
      {a2a?.configured&&<button type="button" onClick={()=>void clearA2ACredential()} disabled={busy}>Clear A2A peer credential</button>}
    </div>
    {a2aSecret&&<section aria-label="New A2A peer credential"><p>Copy this secret to the connecting peer now. X.A.A. will not show it again.</p><code>{a2aSecret}</code></section>}
    {a2a?.configured&&<>
      <label htmlFor="a2a-listener-port">A2A listener port</label>
      <input id="a2a-listener-port" type="number" min={1024} max={65535} value={a2aPort} onChange={event=>setA2aPort(event.target.value)} disabled={busy}/>
      <label htmlFor="a2a-tls-cert">A2A TLS certificate (PEM)</label>
      <div className="controls"><input id="a2a-tls-cert" type="text" value={a2aTlsCertPath} onChange={event=>setA2aTlsCertPath(event.target.value)} disabled={busy} /><button type="button" onClick={()=>void chooseA2aTlsCert()} disabled={busy}>Choose certificate</button></div>
      <label htmlFor="a2a-tls-key">A2A TLS private key (PEM)</label>
      <div className="controls"><input id="a2a-tls-key" type="text" value={a2aTlsKeyPath} onChange={event=>setA2aTlsKeyPath(event.target.value)} disabled={busy} /><button type="button" onClick={()=>void chooseA2aTlsKey()} disabled={busy}>Choose private key</button></div>
      <label htmlFor="a2a-network-access"><input id="a2a-network-access" type="checkbox" checked={a2aNetwork} onChange={event=>setA2aNetwork(event.target.checked)} disabled={busy}/> Allow TLS connections from other devices on this network</label>
      <p>Network access requires a matching certificate and private key. Peers must trust the certificate and use a hostname or IP address listed in it. The listener encrypts peer credentials and task contents; only the Agent Card and A2A task endpoint are reachable, while the owner API stays on loopback. Protect the private-key file and keep Windows Firewall rules scoped.</p>
      <div className="controls">
        <button type="button" onClick={()=>void saveA2AListener(true)} disabled={busy}>{a2aListener?.listening?'Apply A2A listener settings':'Enable A2A listener'}</button>
        {a2aListener?.enabled&&<button type="button" onClick={()=>void saveA2AListener(false)} disabled={busy}>Disable A2A listener</button>}
      </div>
      {a2aListener&&<p role="status">A2A listener {a2aListener.listening?'is listening':'is stopped'} · {a2aListener.bind_address}:{a2aListener.port}</p>}
    </>}
    <h4>Authorized outbound peers</h4>
      <p>Only a peer you add here can receive an outbound task. Text and one attached image, document or WAV audio file are sent only when you press the send button. Images are limited to 3 MiB; documents and audio are limited to 4 MiB. The peer must advertise support for the selected media type. HTTPS certificates are verified; an unclear delivery is marked for review and is never resent automatically.</p>
    <label htmlFor="a2a-peer-name">Peer name</label>
    <input id="a2a-peer-name" maxLength={80} value={a2aPeerName} onChange={event=>setA2aPeerName(event.target.value)} disabled={busy}/>
    <label htmlFor="a2a-peer-card-url">HTTPS Agent Card URL</label>
    <input id="a2a-peer-card-url" type="url" maxLength={2048} placeholder="https://agent.example/.well-known/agent-card.json" value={a2aPeerCardUrl} onChange={event=>setA2aPeerCardUrl(event.target.value)} disabled={busy}/>
    <label htmlFor="a2a-peer-token">Peer bearer token</label>
    <input id="a2a-peer-token" type="password" autoComplete="new-password" maxLength={512} value={a2aPeerToken} onChange={event=>setA2aPeerToken(event.target.value)} disabled={busy}/>
    <button type="button" onClick={()=>void createA2AOutboundPeer()} disabled={busy||!a2aPeerName.trim()||!a2aPeerCardUrl.trim()||a2aPeerToken.length<32}>Add authorized peer</button>
    {a2aOutboundPeers.length>0&&<>
      <label htmlFor="a2a-outbound-peer">Send task to</label>
      <select id="a2a-outbound-peer" value={a2aSelectedPeerId} onChange={event=>setA2aSelectedPeerId(event.target.value)} disabled={busy}>
        <option value="">Choose an authorized peer</option>
        {a2aOutboundPeers.map(peer=><option key={peer.id} value={peer.id}>{peer.name}{peer.configured?'':' · credential missing'}</option>)}
      </select>
      {a2aOutboundPeers.map(peer=><details key={peer.id}>
        <summary>{peer.name} · {peer.configured?'credential saved':'credential missing'}</summary>
        <p>{peer.agent_card_url}</p>
        <label htmlFor={`a2a-peer-token-${peer.id}`}>Replace bearer token</label>
        <input id={`a2a-peer-token-${peer.id}`} type="password" autoComplete="new-password" maxLength={512} value={a2aPeerCredentialEdits[peer.id]??''} onChange={event=>setA2aPeerCredentialEdits(current=>({...current,[peer.id]:event.target.value}))} disabled={busy}/>
        <div className="controls"><button type="button" onClick={()=>void rotateA2AOutboundCredential(peer.id)} disabled={busy||(a2aPeerCredentialEdits[peer.id]??'').length<32}>Save replacement token</button>{peer.configured&&<button type="button" onClick={()=>void clearA2AOutboundCredential(peer.id)} disabled={busy}>Clear saved token</button>}</div>
      </details>)}
      <label htmlFor="a2a-outbound-text">Task text</label>
      <textarea id="a2a-outbound-text" maxLength={10000} value={a2aOutboundText} onChange={event=>{setA2aOutboundText(event.target.value);setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));}} disabled={busy}/>
      <label htmlFor="a2a-outbound-image">Optional image</label>
      <input ref={a2aOutboundImageInput} id="a2a-outbound-image" type="file" accept="image/png,image/jpeg,image/gif,image/webp" onChange={event=>selectA2AOutboundImage(event.currentTarget.files?.[0])} disabled={busy||a2aImageReading}/>
      {a2aOutboundImageName&&<p role="status">Attached image: {a2aOutboundImageName}</p>}
      <label htmlFor="a2a-outbound-document">Optional document (PDF, DOCX, XLSX, CSV, Markdown or text; up to 4 MiB)</label>
      <input ref={a2aOutboundDocumentInput} id="a2a-outbound-document" type="file" accept="application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv,text/markdown,text/plain,.pdf,.docx,.xlsx,.csv,.md,.txt" onChange={event=>selectA2AOutboundDocument(event.currentTarget.files?.[0])} disabled={busy||a2aImageReading}/>
      {a2aOutboundDocumentName&&<p role="status">Attached document: {a2aOutboundDocumentName}</p>}
      <label htmlFor="a2a-outbound-audio">Optional audio (PCM WAV; up to 4 MiB and 10 minutes)</label>
      <input ref={a2aOutboundAudioInput} id="a2a-outbound-audio" type="file" accept="audio/wav,.wav" onChange={event=>selectA2AOutboundAudio(event.currentTarget.files?.[0])} disabled={busy||a2aImageReading}/>
      {a2aOutboundAudioName&&<p role="status">Attached audio: {a2aOutboundAudioName}</p>}
      <div className="controls"><button type="button" onClick={()=>void sendA2AOutboundTask()} disabled={busy||a2aImageReading||!a2aSelectedPeerId||!a2aOutboundText.trim()||!a2aOutboundPeers.find(peer=>peer.id===a2aSelectedPeerId)?.configured}>Send task to selected peer</button><button type="button" onClick={()=>{setA2aOutboundText('');setA2aOutboundImage('');setA2aOutboundImageName('');setA2aOutboundDocument('');setA2aOutboundDocumentName('');setA2aOutboundAudio('');setA2aOutboundAudioName('');setA2aSelectedTask(undefined);setA2aOutboundKey(crypto.randomUUID().replaceAll('-',''));if(a2aOutboundImageInput.current)a2aOutboundImageInput.current.value='';if(a2aOutboundDocumentInput.current)a2aOutboundDocumentInput.current.value='';if(a2aOutboundAudioInput.current)a2aOutboundAudioInput.current.value='';}} disabled={busy||a2aImageReading}>New task</button></div>
      {a2aOutboundTasks.length>0&&<section aria-label="Saved outbound A2A tasks"><h5>Saved outbound tasks</h5><ul>{a2aOutboundTasks.map(task=><li key={task.id}><button type="button" onClick={()=>setA2aSelectedTask(task)} disabled={busy}>{a2aOutboundPeers.find(peer=>peer.id===task.peer_id)?.name??'Peer'} · {task.state} · {task.remote_task_id??'remote task not confirmed'}</button><button type="button" onClick={()=>void refreshA2AOutboundTask(task.id)} disabled={busy||!task.remote_task_id}>Refresh remote task</button>{task.remote_task_id&&task.cancel_state!=='sent'&&canCancelA2ATask(task)&&<button type="button" onClick={()=>void cancelA2AOutboundTask(task.id)} disabled={busy||task.cancel_state==='sending'}>{task.cancel_state==='unknown'?'Retry remote cancellation':'Cancel remote task'}</button>}</li>)}</ul></section>}
      {a2aSelectedTask&&<section aria-label="Selected outbound A2A task"><h5>Outbound task result</h5><p>Delivery state: {a2aSelectedTask.state}{a2aSelectedTask.remote_task?.status?` · Remote state: ${String((a2aSelectedTask.remote_task.status as {state?:unknown}).state??'unknown')}`:''}</p><p>Cancellation: {a2aSelectedTask.cancel_state}{a2aSelectedTask.cancel_error?` · ${a2aSelectedTask.cancel_error}`:''}</p>{a2aSelectedTask.error&&<p role="status">{a2aSelectedTask.error}</p>}<pre>{JSON.stringify(a2aSelectedTask.remote_task,null,2)}</pre></section>}
    </>}
    <h3>Telegram (private chats and approved groups)</h3>
    <p>Connect a bot token from BotFather. X.A.A. stores it in Windows Credential Manager. A paired private Telegram account can submit objectives as Observe-mode runs and receive their final answers.</p>
    <p>Pair privately before sending from an approved group. Group access is off until you list a group ID; group messages are text-only and replies stay in the originating forum topic. Media, unpaired users, and groups outside this list are ignored. An unclear send result is recorded without automatic retry.</p>
    <label htmlFor="telegram-token">Telegram bot token</label>
    <input id="telegram-token" type="password" autoComplete="new-password" maxLength={512} value={token} onChange={event=>setToken(event.target.value)} disabled={busy}/>
    <div className="controls">
      <button type="button" onClick={()=>void saveToken()} disabled={busy||!token.trim()}>Verify and save bot token</button>
      {status?.configured&&<button type="button" onClick={()=>void clearToken()} disabled={busy}>Clear saved token</button>}
      <button type="button" onClick={()=>void refresh()} disabled={busy}>Refresh channel status</button>
    </div>
    {status&&<p role="status">{status.configured?<>Connected bot: @{status.bot_username??'username unavailable'}</>:'Telegram bot is not configured'} · {status.linked_users} linked user(s) · {status.processed_updates} processed update(s)</p>}
    {status?.configured&&<>
      <button type="button" onClick={()=>void makePairing()} disabled={busy}>Generate one-time pairing code</button>
      <label htmlFor="telegram-allowed-groups">Approved Telegram group IDs (comma separated, negative IDs)</label>
      <input id="telegram-allowed-groups" value={telegramAllowedGroups} onChange={event=>setTelegramAllowedGroups(event.target.value)} placeholder="-1001234567890" disabled={busy}/>
      <div className="controls"><button type="button" onClick={()=>void saveTelegramGroups()} disabled={busy}>Save group allowlist</button></div>
      {status.linked_users>0&&<div className="controls">
        <button type="button" onClick={()=>setConfirmRevoke(true)} disabled={busy||confirmRevoke} aria-expanded={confirmRevoke} aria-controls="telegram-revoke-confirmation">Revoke all linked users</button>
        <InlineConfirmation id="telegram-revoke-confirmation" open={confirmRevoke} label="Confirm revoke Telegram links"><p>This prevents {status.linked_users} linked user(s) from submitting new objectives and cancels queued scheduled messages. A send already in progress cannot be recalled; saved runs remain available.</p><button type="button" onClick={()=>void revokeLinks()} disabled={busy}>Confirm revoke links</button><button type="button" onClick={()=>setConfirmRevoke(false)} disabled={busy}>Keep links</button></InlineConfirmation>
      </div>}
      {pairing&&<div aria-label="Telegram pairing instructions"><p>Within five minutes, send this exact command in a private chat with @{status.bot_username??'your bot'}:</p><code>/pair {pairing.code}</code><p>Expires {new Date(pairing.expires_at).toLocaleString()}.</p></div>}
      {status.deliveries&&Object.keys(status.deliveries).length>0&&<p>Delivery records: {Object.entries(status.deliveries).map(([state,count])=>`${state}: ${count}`).join(' · ')}</p>}
      {(status.unknown_deliveries??[]).length>0&&<section aria-label="Telegram deliveries needing review">
        <h4>Unconfirmed replies</h4>
        <p>Check the listed Telegram chat and forum topic before choosing an action. X.A.A. never retries an unclear send automatically.</p>
        <ul>{(status.unknown_deliveries??[]).map(delivery=><li key={delivery.update_id}>
          <span>Update {delivery.update_id} · chat {delivery.chat_id??'unknown'}{delivery.topic_id?` · topic ${delivery.topic_id}`:''} · user {delivery.user_id??'unknown'} · run {delivery.run_id??'unavailable'} · {new Date(delivery.updated_at).toLocaleString()}</span>
          <div className="controls">
            <button type="button" onClick={()=>setReconcileChoice({updateId:delivery.update_id,resolution:'delivered'})} disabled={busy} aria-expanded={reconcileChoice?.updateId===delivery.update_id} aria-controls={`telegram-delivery-confirmation-${delivery.update_id}`}>I checked; mark delivered</button>
            <button type="button" onClick={()=>setReconcileChoice({updateId:delivery.update_id,resolution:'retry'})} disabled={busy} aria-expanded={reconcileChoice?.updateId===delivery.update_id} aria-controls={`telegram-delivery-confirmation-${delivery.update_id}`}>I checked; retry reply</button>
          </div>
          <InlineConfirmation id={`telegram-delivery-confirmation-${delivery.update_id}`} open={reconcileChoice?.updateId===delivery.update_id} label="Confirm Telegram delivery reconciliation">
            <p>{reconcileChoice?.resolution==='retry'?'Retrying can send a duplicate if the first reply actually arrived.':'This records that you found the reply in Telegram.'} Confirm that you checked the destination chat.</p>
            <button type="button" onClick={()=>void reconcileTelegramDelivery()} disabled={busy}>Confirm {reconcileChoice?.resolution==='retry'?'retry':'delivered'}</button>
            <button type="button" onClick={()=>setReconcileChoice(undefined)} disabled={busy}>Cancel</button>
          </InlineConfirmation>
        </li>)}</ul>
      </section>}
    </>}
    <h3>Generic webhook (signed text ingress)</h3>
    <p>Configure named routes with an owner-selected HTTPS reply destination. Each route gets its own Windows Credential Manager secret. Signed events create Observe-mode runs without workspace or tool grants; replies go only to the saved callback after you accept the final run response. Event text cannot choose a destination. Sign the exact request body with HMAC-SHA256 over <code>timestamp.event-id.body</code>.</p>
    <div className="controls"><button type="button" onClick={()=>void rotateWebhookSecret()} disabled={busy}>{webhook?.configured?'Rotate webhook secret':'Create webhook secret'}</button>{webhook?.configured&&<button type="button" onClick={()=>void clearWebhook()} disabled={busy}>Disable webhook ingress</button>}</div>
    {webhook&&<p role="status">{webhook.configured?'Signed webhook ingress is configured.':'Signed webhook ingress is disabled.'}</p>}
    {webhookSecret&&<div aria-label="New webhook secret"><p>Copy this secret to the configured sender now. It is shown only once; rotate it if lost.</p><code>{webhookSecret}</code><button type="button" onClick={()=>void navigator.clipboard.writeText(webhookSecret).catch(()=>setError('Clipboard access failed; copy the displayed secret manually.'))} disabled={busy}>Copy secret</button></div>}
    <label htmlFor="webhook-route-id">Route ID</label><input id="webhook-route-id" value={webhookRouteId} onChange={event=>setWebhookRouteId(event.target.value)} placeholder="support-inbox" disabled={busy}/>
    <label htmlFor="webhook-route-name">Route name</label><input id="webhook-route-name" value={webhookRouteName} onChange={event=>setWebhookRouteName(event.target.value)} placeholder="Support inbox" disabled={busy}/>
    <label htmlFor="webhook-callback-url">Owner-selected HTTPS reply callback</label><input id="webhook-callback-url" type="url" value={webhookCallbackUrl} onChange={event=>setWebhookCallbackUrl(event.target.value)} placeholder="https://example.com/xaa-replies" disabled={busy}/>
    <div className="controls"><button type="button" onClick={()=>void createWebhookRoute()} disabled={busy||!webhookRouteId.trim()||!webhookRouteName.trim()||!webhookCallbackUrl.trim()}>Add webhook route</button></div>
    {webhookRoutes.length>0&&<ul aria-label="Configured webhook routes">{webhookRoutes.map(route=><li key={route.id}><strong>{route.name}</strong> ({route.id}) — {route.callback_url} <span>{route.configured?'credential ready':'credential missing'}</span> <button type="button" onClick={()=>void rotateWebhookRouteCredential(route.id)} disabled={busy}>Rotate route secret</button> <button type="button" onClick={()=>void deleteWebhookRoute(route.id)} disabled={busy}>Remove route</button></li>)}</ul>}
    {webhookRouteSecret&&<div aria-label="New webhook route secret"><p>Copy this route secret to its sender now; it is shown once.</p><code>{webhookRouteSecret}</code><button type="button" onClick={()=>void navigator.clipboard.writeText(webhookRouteSecret).catch(()=>setError('Clipboard access failed; copy the displayed route secret manually.'))} disabled={busy}>Copy route secret</button></div>}
    <h3>LINE (signed text, location, sticker, and attachment ingress)</h3>
    <p>Only allowlisted LINE users can start Observe-mode runs. Group or multi-person room messages also require that conversation ID to be allowlisted. Optional LINE-hosted images require a channel access token and a vision-capable selected model; supported documents are limited to 4 MiB and extracted locally. Both media types are stored with the run as untrusted input. Replies are off until enabled below. When enabled, X.A.A. sends one text reply to the originating authorized event, never falls back to a push message, and marks uncertain sends for review without retrying. Secrets and IDs are not read back, so re-enter the complete settings when changing them. Configure your LINE webhook to reach <code>/webhooks/line</code> through an owner-managed HTTPS reverse proxy that exposes only this path; X.A.A. does not provide a public relay.</p>
    <label htmlFor="line-channel-secret">LINE channel secret</label><input id="line-channel-secret" type="password" autoComplete="new-password" value={lineChannelSecret} onChange={event=>setLineChannelSecret(event.target.value)} disabled={busy}/>
    <label htmlFor="line-channel-access-token">LINE channel access token (for media ingress and optional replies)</label><input id="line-channel-access-token" type="password" autoComplete="new-password" value={lineChannelAccessToken} onChange={event=>setLineChannelAccessToken(event.target.value)} disabled={busy}/>
    <label htmlFor="line-allowed-user-ids">Authorized LINE user IDs (comma separated)</label><input id="line-allowed-user-ids" value={lineAllowedUserIds} onChange={event=>setLineAllowedUserIds(event.target.value)} placeholder="U followed by 32 lowercase hexadecimal characters" disabled={busy}/>
    <label htmlFor="line-allowed-group-ids">Authorized LINE group IDs (optional, comma separated)</label><input id="line-allowed-group-ids" value={lineAllowedGroupIds} onChange={event=>setLineAllowedGroupIds(event.target.value)} placeholder="C followed by 32 lowercase hexadecimal characters" disabled={busy}/>
    <label htmlFor="line-allowed-room-ids">Authorized LINE multi-person room IDs (optional, comma separated)</label><input id="line-allowed-room-ids" value={lineAllowedRoomIds} onChange={event=>setLineAllowedRoomIds(event.target.value)} placeholder="R followed by 32 lowercase hexadecimal characters" disabled={busy}/>
    <label><input type="checkbox" checked={lineReplyEnabled} onChange={event=>{setLineReplyEnabled(event.target.checked);if(!event.target.checked)setLinePushFallbackEnabled(false);}} disabled={busy}/> Enable one-shot replies to authorized LINE messages</label>
    <label><input type="checkbox" checked={linePushFallbackEnabled} onChange={event=>setLinePushFallbackEnabled(event.target.checked)} disabled={busy||!lineReplyEnabled}/> Allow push fallback after LINE rejects an expired or used reply token (may count toward your message quota)</label>
    <div className="controls"><button type="button" onClick={()=>void saveLineChannel()} disabled={busy||!lineChannelSecret||!lineAllowedUserIds.trim()}>Save LINE settings</button>{lineStatus?.configured&&<button type="button" onClick={()=>void clearLineChannel()} disabled={busy}>Clear LINE credentials</button>}</div>
    {lineStatus&&<p role="status">{lineStatus.configured?`LINE is configured for ${lineStatus.allowed_user_count} allowlisted user(s), ${lineStatus.allowed_group_count} group(s) and ${lineStatus.allowed_room_count} multi-person room(s). Media ingress token: ${lineStatus.media_ingress_configured?'configured':'not configured'}. Replies: ${lineStatus.reply_enabled?'enabled':'disabled'}. Push fallback: ${lineStatus.push_fallback_enabled?'enabled':'disabled'}. Delivery records: ${Object.entries(lineStatus.reply_delivery_counts??{}).map(([state,count])=>`${state}: ${count}`).join(' · ')||'none'}. Webhook path: ${lineStatus.webhook_path}`:'LINE is not configured.'}</p>}
    {(lineStatus?.unknown_replies??[]).length>0&&<section aria-label="LINE replies needing review"><h4>Unconfirmed LINE replies</h4><p>Check the originating LINE conversation. The reply token is single-use, so X.A.A. will not retry. Mark delivered only after finding the reply.</p><ul>{(lineStatus?.unknown_replies??[]).map(reply=><li key={reply.event_key}><span>Run {reply.run_id} · {new Date(reply.updated_at).toLocaleString()}</span><button type="button" onClick={()=>setLineReplyToReconcile(reply.event_key)} disabled={busy}>I checked; mark delivered</button><InlineConfirmation id={`line-reply-confirmation-${reply.event_key}`} open={lineReplyToReconcile===reply.event_key} label="Confirm LINE reply reconciliation"><p>This records your confirmation that the reply appeared in LINE. No retry is available.</p><button type="button" onClick={()=>void reconcileLineReply()} disabled={busy}>Confirm delivered</button><button type="button" onClick={()=>setLineReplyToReconcile(undefined)} disabled={busy}>Cancel</button></InlineConfirmation></li>)}</ul></section>}
    <h3>Email (authorized senders)</h3>
    <p>Email uses IMAP over verified TLS and SMTP STARTTLS. Only exact allowed senders with a passing DMARC result from the configured receiving mail server can start Observe-mode runs. Replies are text only; ambiguous SMTP outcomes are never retried automatically.</p>
    <label htmlFor="email-address">Mailbox address</label><input id="email-address" type="email" autoComplete="username" value={emailAddress} onChange={event=>setEmailAddress(event.target.value)} disabled={busy}/>
    <label htmlFor="email-password">Mailbox password or app password</label><input id="email-password" type="password" autoComplete="new-password" value={emailPassword} onChange={event=>setEmailPassword(event.target.value)} disabled={busy}/>
    <label htmlFor="email-imap-host">IMAP server</label><input id="email-imap-host" value={imapHost} onChange={event=>setImapHost(event.target.value)} placeholder="imap.example.com" disabled={busy}/>
    <label htmlFor="email-smtp-host">SMTP server</label><input id="email-smtp-host" value={smtpHost} onChange={event=>setSmtpHost(event.target.value)} placeholder="smtp.example.com" disabled={busy}/>
    <label htmlFor="email-allowed-senders">Authorized sender addresses (comma separated)</label><input id="email-allowed-senders" value={allowedSenders} onChange={event=>setAllowedSenders(event.target.value)} placeholder="you@example.com" disabled={busy}/>
    <label htmlFor="email-authserv-id">Receiving mail server authserv-id</label><input id="email-authserv-id" value={authservId} onChange={event=>setAuthservId(event.target.value)} placeholder="mx.example.com" disabled={busy}/>
    <div className="controls"><button type="button" onClick={()=>void saveEmail()} disabled={busy||!emailAddress||!emailPassword||!imapHost||!smtpHost||!allowedSenders.trim()||!authservId.trim()}>Save email settings</button>{email?.configured&&<button type="button" onClick={()=>void clearEmail()} disabled={busy}>Clear email credentials</button>}</div>
    {email&&<>
      <p role="status">{email.configured?`Configured mailbox: ${email.address}`:'Email is not configured'} · {email.processed_messages} processed message(s){email.deliveries&&Object.keys(email.deliveries).length?` · ${Object.entries(email.deliveries).map(([state,count])=>`${state}: ${count}`).join(' · ')}`:''}</p>
      {email.configured&&(email.unknown_deliveries??[]).length>0&&<section aria-label="Email replies needing review">
        <h4>Unconfirmed email replies</h4>
        <p>Check the configured mailbox's Sent folder and the authorized sender's reply before choosing an action. A retry can send a duplicate if SMTP accepted the first message.</p>
        <ul>{(email.unknown_deliveries??[]).map(delivery=><li key={`${delivery.uid_validity}:${delivery.uid}`}>
          <span>Message UID {delivery.uid} · sender {delivery.sender??'unknown'} · run {delivery.run_id??'unavailable'} · {new Date(delivery.updated_at).toLocaleString()}</span>
          <div className="controls">
            <button type="button" onClick={()=>setEmailReconcileChoice({uidValidity:delivery.uid_validity,uid:delivery.uid,resolution:'delivered'})} disabled={busy} aria-expanded={emailReconcileChoice?.uid===delivery.uid&&emailReconcileChoice.uidValidity===delivery.uid_validity} aria-controls={`email-delivery-confirmation-${delivery.uid_validity}-${delivery.uid}`}>I checked; mark email delivered</button>
            <button type="button" onClick={()=>setEmailReconcileChoice({uidValidity:delivery.uid_validity,uid:delivery.uid,resolution:'retry'})} disabled={busy} aria-expanded={emailReconcileChoice?.uid===delivery.uid&&emailReconcileChoice.uidValidity===delivery.uid_validity} aria-controls={`email-delivery-confirmation-${delivery.uid_validity}-${delivery.uid}`}>I checked; retry email</button>
          </div>
          <InlineConfirmation id={`email-delivery-confirmation-${delivery.uid_validity}-${delivery.uid}`} open={emailReconcileChoice?.uid===delivery.uid&&emailReconcileChoice.uidValidity===delivery.uid_validity} label="Confirm email delivery reconciliation">
            <p>{emailReconcileChoice?.resolution==='retry'?'Retrying may send a duplicate if the SMTP server accepted the first reply.':'This records that you found the reply in the Sent folder.'} Confirm that you checked the mailbox and reply destination.</p>
            <button type="button" onClick={()=>void reconcileEmailDelivery()} disabled={busy}>Confirm {emailReconcileChoice?.resolution==='retry'?'retry':'delivered'}</button>
            <button type="button" onClick={()=>setEmailReconcileChoice(undefined)} disabled={busy}>Cancel</button>
          </InlineConfirmation>
        </li>)}</ul>
      </section>}
    </>}
    <section aria-label="IRC channel settings">
      <h3>IRC (TLS and SASL)</h3>
      <p>Connections require valid TLS certificates, SASL login, and server-provided account tags plus stable message IDs. Only listed SASL accounts can submit untrusted Observe-mode runs. Nicknames alone never authorize a user. Replies are split to IRC line limits; a connection loss during a reply is recorded for review and is not automatically replayed. Credentials are stored in Windows Credential Manager.</p>
      <label htmlFor="irc-server">IRC server host</label><input id="irc-server" value={ircServer} maxLength={253} onChange={event=>setIrcServer(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-port">TLS port</label><input id="irc-port" type="number" min={1} max={65535} value={ircPort} onChange={event=>setIrcPort(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-nickname">Bot nickname</label><input id="irc-nickname" value={ircNickname} maxLength={30} onChange={event=>setIrcNickname(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-sasl-account">Bot SASL account</label><input id="irc-sasl-account" value={ircSaslAccount} maxLength={64} onChange={event=>setIrcSaslAccount(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-sasl-password">Bot SASL password</label><input id="irc-sasl-password" type="password" autoComplete="new-password" value={ircSaslPassword} maxLength={256} onChange={event=>setIrcSaslPassword(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-channels">Channels to join (comma-separated)</label><input id="irc-channels" value={ircChannels} maxLength={1400} placeholder="#xaa" onChange={event=>setIrcChannels(event.target.value)} disabled={busy}/>
      <label htmlFor="irc-allowed-accounts">Allowed human SASL account names (comma-separated)</label><input id="irc-allowed-accounts" value={ircAllowedAccounts} maxLength={6500} placeholder="your-registered-account" onChange={event=>setIrcAllowedAccounts(event.target.value)} disabled={busy}/>
      <div className="controls"><button type="button" onClick={()=>void saveIrc()} disabled={busy||!ircServer||!ircNickname||!ircSaslAccount||!ircSaslPassword||!ircChannels||!ircAllowedAccounts}>Save IRC settings</button>{irc?.configured&&<button type="button" onClick={()=>void clearIrc()} disabled={busy}>Disable IRC</button>}</div>
      {irc&&<p role="status">{irc.configured?`IRC ${irc.connected?'connected':'reconnecting'} to ${irc.server}:${irc.port} as ${irc.nickname}; joined ${irc.channels.length} channel(s); allowlisted ${irc.allowed_accounts.length} account(s).`:'IRC is not configured.'}{Object.keys(irc.deliveries??{}).length>0?` · Replies: ${Object.entries(irc.deliveries??{}).map(([state,count])=>`${state}: ${count}`).join(' · ')}`:''}</p>}
      {(irc?.unknown_deliveries??[]).length>0&&<section aria-label="IRC replies needing review"><h4>Unconfirmed IRC replies</h4><p>Check the channel or direct message before choosing. X.A.A. never retries an unclear send automatically. Retrying may create a duplicate if the first reply arrived.</p><ul>{(irc?.unknown_deliveries??[]).map(delivery=><li key={delivery.message_id}><span>Message {delivery.message_id} · run {delivery.run_id??'unavailable'} · {new Date(delivery.updated_at).toLocaleString()}</span><div className="controls"><button type="button" onClick={()=>setIrcReconcileChoice({messageId:delivery.message_id,resolution:'delivered'})} disabled={busy}>I checked; mark delivered</button><button type="button" onClick={()=>setIrcReconcileChoice({messageId:delivery.message_id,resolution:'retry'})} disabled={busy}>I checked; retry reply</button></div><InlineConfirmation id={`irc-delivery-confirmation-${delivery.message_id}`} open={ircReconcileChoice?.messageId===delivery.message_id} label="Confirm IRC delivery reconciliation"><p>{ircReconcileChoice?.resolution==='retry'?'Retrying may send a duplicate if the first reply arrived.':'This records your confirmation that the reply reached its destination.'} Confirm that you checked the channel or direct message.</p><button type="button" onClick={()=>void reconcileIrcDelivery()} disabled={busy}>Confirm {ircReconcileChoice?.resolution==='retry'?'retry':'delivered'}</button><button type="button" onClick={()=>setIrcReconcileChoice(undefined)} disabled={busy}>Cancel</button></InlineConfirmation></li>)}</ul></section>}
    </section>
    <section aria-label="ntfy channel settings">
      <h3>ntfy (protected shared topic)</h3>
      <p>ntfy does not authenticate individual publishers. Protect the inbound topic with server-side read access and limit who can publish; X.A.A. treats topic messages as untrusted and starts Observe-mode runs. Publisher titles are never used as identity. Separate read and publish tokens are stored in Windows Credential Manager.</p>
      <label htmlFor="ntfy-server">ntfy server URL</label><input id="ntfy-server" type="url" value={ntfyServer} onChange={event=>setNtfyServer(event.target.value)} disabled={busy}/>
      <label htmlFor="ntfy-topic">Protected inbound topic</label><input id="ntfy-topic" value={ntfyTopic} onChange={event=>setNtfyTopic(event.target.value)} maxLength={64} disabled={busy}/>
      <label htmlFor="ntfy-publish-topic">Reply topic (optional; defaults to inbound topic)</label><input id="ntfy-publish-topic" value={ntfyPublishTopic} onChange={event=>setNtfyPublishTopic(event.target.value)} maxLength={64} disabled={busy}/>
      <label htmlFor="ntfy-read-token">Read token</label><input id="ntfy-read-token" type="password" autoComplete="new-password" value={ntfyReadToken} onChange={event=>setNtfyReadToken(event.target.value)} disabled={busy}/>
      <label htmlFor="ntfy-publish-token">Publish token</label><input id="ntfy-publish-token" type="password" autoComplete="new-password" value={ntfyPublishToken} onChange={event=>setNtfyPublishToken(event.target.value)} disabled={busy}/>
      <div className="controls"><button type="button" onClick={()=>void saveNtfy()} disabled={busy||!ntfyServer||!ntfyTopic||!ntfyReadToken||!ntfyPublishToken}>Save ntfy settings</button>{ntfy?.configured&&<button type="button" onClick={()=>void clearNtfy()} disabled={busy}>Disable ntfy</button>}</div>
      {ntfy&&<p role="status">{ntfy.configured?`ntfy configured for ${ntfy.topic}; reply topic ${ntfy.publish_topic}.`:'ntfy is not configured.'}{Object.keys(ntfy.deliveries??{}).length>0?` · Delivery records: ${Object.entries(ntfy.deliveries??{}).map(([state,count])=>`${state}: ${count}`).join(' · ')}`:''}</p>}
      {(ntfy?.unknown_deliveries??[]).length>0&&<section aria-label="ntfy replies needing review"><h4>Unconfirmed ntfy replies</h4><p>Check the reply topic before resolving an unclear send. Retrying may create a duplicate; X.A.A. never retries an ambiguous publish automatically.</p><ul>{(ntfy?.unknown_deliveries??[]).map(delivery=><li key={delivery.message_id}><span>Message {delivery.message_id} · run {delivery.run_id??'unavailable'} · {new Date(delivery.updated_at).toLocaleString()}</span><div className="controls"><button type="button" onClick={()=>setNtfyReconcileChoice({messageId:delivery.message_id,resolution:'delivered'})} disabled={busy}>I checked; mark delivered</button><button type="button" onClick={()=>setNtfyReconcileChoice({messageId:delivery.message_id,resolution:'retry'})} disabled={busy}>I checked; retry reply</button></div><InlineConfirmation id={`ntfy-delivery-confirmation-${delivery.message_id}`} open={ntfyReconcileChoice?.messageId===delivery.message_id} label="Confirm ntfy delivery reconciliation"><p>{ntfyReconcileChoice?.resolution==='retry'?'Retrying may publish a duplicate if the first message arrived.':'This records that you found the reply on ntfy.'} Confirm that you checked the configured destination.</p><button type="button" onClick={()=>void reconcileNtfyDelivery()} disabled={busy}>Confirm {ntfyReconcileChoice?.resolution==='retry'?'retry':'delivered'}</button><button type="button" onClick={()=>setNtfyReconcileChoice(undefined)} disabled={busy}>Cancel</button></InlineConfirmation></li>)}</ul></section>}
    </section>
    {error&&<p role="alert">{error}</p>}
  </section>;
}
