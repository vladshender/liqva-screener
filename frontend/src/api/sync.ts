import { request, object, integer, text } from './client';
import { shape, one, pattern, array, uuid, hash, day, nativeIdentity } from './native';

const fail = (): never => { throw Error('invalid_response'); };
const bool = one(true, false), version = one('historical-sync-config-v1');
const market = one('spot', 'usd_m_perpetual'), symbol = one('BTCUSDT', 'ETHUSDT', 'SOLUSDT');
const variant = one('header', 'no-header');
const nullable = <T>(p:(v:unknown)=>T) => (v:unknown):T|null => v===null?null:p(v);
const bounded = (min:bigint,max:bigint) => (v:unknown):string => { const s=integer(v); if(BigInt(s)<min||BigInt(s)>max)fail(); return s; };
const period = (v:unknown):string => { const s=pattern(/^\d{4}-\d{2}(-\d{2})?$/)(v); day(s.length===7?s+'-01':s); return s; };
const instrument = shape({symbol,market,variant,identity:nativeIdentity});
const limits = shape({max_objects:bounded(1n,100n),max_seconds:bounded(1n,3600n),timeout:bounded(1n,30n),
  max_download_bytes:bounded(1n,2147483648n),max_attempts:bounded(1n,10n),retry_seconds:bounded(60n,86400n)});
const config = shape({config_id:uuid,version,fingerprint:hash,start:day,end:day,instruments:array(instrument,6),
  coverage:one('unknown'),limits,refresh_verified:bool});
export type SyncConfig = ReturnType<typeof config>;
export type Summary = {state:'unconfigured';config:null}|{state:'disabled'|'enabled';config:SyncConfig};
export const startBody = shape({config_id:uuid,config_version:version,config_fingerprint:hash});
export type StartBody = ReturnType<typeof startBody>;
export const bodyFor = (c:SyncConfig):StartBody => ({config_id:c.config_id,config_version:c.version,config_fingerprint:c.fingerprint});
export const sameConfig = (a:StartBody,b:StartBody):boolean => a.config_id===b.config_id&&a.config_version===b.config_version&&a.config_fingerprint===b.config_fingerprint;
const planItem = shape({key:text,symbol,market,variant,period});
function checkItem(i:ReturnType<typeof planItem>):void { if(i.key!==[i.symbol,i.market,i.variant,i.period].join('/'))fail(); }
const objectState=one('pending','running','verified','retry','blocked','daily_fallback');
const reason=nullable(one('server_backoff','cancelled_or_deadline','unchanged','not_published','checksum_not_published',
  'rate_limited','http_503','timeout','offline_or_interrupted_download','incomplete_download','run_deadline','ingest_cancelled',
  'writer_busy','source_checksum_mismatch','invalid_checksum_document','identity_conflict','facts_regression','coverage_regression',
  'disk_capacity','disk_free_floor','temporary_disk_limit','download_size_limit','redirect_or_url_forbidden','redirect_limit',
  'interrupted','operator_retry','sync_failed'));
const receiptObject = (v:unknown) => {
  const o=object(v), keys=['key','state','attempts','next_retry','reason','sha256','series_id','revision_id'];
  if(Object.keys(o).some(k=>!keys.includes(k)))fail();
  const parts=text(o.key).split('/'); if(parts.length!==4)fail();
  const item=planItem({key:o.key,symbol:parts[0],market:parts[1],variant:parts[2],period:parts[3]});checkItem(item);
  const r={key:item.key,state:objectState(o.state),attempts:integer(o.attempts),next_retry:integer(o.next_retry),reason:reason(o.reason),
    ...(o.sha256===undefined?{}:{sha256:nullable(hash)(o.sha256)}),
    ...(o.series_id===undefined?{}:{series_id:nullable(pattern(/^s2_[0-9a-f]{64}$/))(o.series_id)}),
    ...(o.revision_id===undefined?{}:{revision_id:nullable(uuid)(o.revision_id)})};
  if(r.state==='verified'&&(!r.sha256||!r.series_id||!r.revision_id))fail();return r;
};
const states=(v:unknown):Record<string,string> => Object.fromEntries(Object.entries(object(v)).map(([k,n])=>[objectState(k),integer(n)]));
const receipt=shape({status:one('ok','bounded','retry','attention','disabled'),coverage:one('unknown'),reason,attempted:integer,states,
  objects:array(receiptObject,100),total_objects:integer,truncated:bool});
const operation=shape({operation_id:uuid,config_id:uuid,config_version:version,config_fingerprint:hash,
  state:one('accepted','running','succeeded','failed','cancelled','interrupted'),cancellation_requested:bool,
  created_at_us:bounded(0n,9223372036854775807n),updated_at_us:bounded(0n,9223372036854775807n),error_code:nullable(text),receipt:nullable(receipt)});
export type Operation = ReturnType<typeof operation>;
export const isTerminal = (o:Operation):boolean => !['accepted','running'].includes(o.state);
export function parseOperation(v:unknown, expected?:StartBody, id?:string):Operation {
  const o=operation(v), r=o.receipt;
  if(id&&o.operation_id!==id||expected&&!sameConfig(o,expected))throw Error('response_identity_mismatch');
  if(BigInt(o.updated_at_us)<BigInt(o.created_at_us))fail();
  if(r&&(BigInt(r.total_objects)<BigInt(r.objects.length)||r.truncated!==(BigInt(r.total_objects)>BigInt(r.objects.length))||r.truncated&&r.objects.length!==100||new Set(r.objects.map(x=>x.key)).size!==r.objects.length))fail();
  if(o.state==='succeeded'&&(!r||!['ok','bounded'].includes(r.status)||o.error_code!==null))fail();
  if(!isTerminal(o)&&(r!==null||o.error_code!==null))fail();
  return o;
}
function envelope(v:unknown):unknown { return shape({data:(v:unknown)=>v,meta:shape({request_id:uuid,series_id:one(null),revision_id:one(null),config_hash:one(null),next_cursor:one(null),truncated:one(false),quality_summary:one(null)})})(v).data; }
const call = async (path:string,signal?:AbortSignal,body?:object,key?:string) => envelope(await request('/sync'+path,signal,body,key,'v2'));
export async function syncConfig(signal?:AbortSignal):Promise<Summary> {
  const s=shape({state:one('unconfigured','disabled','enabled'),config:nullable(config)})(await call('/config',signal));
  if(s.state==='unconfigured'){if(s.config!==null)fail();return {state:s.state,config:null};}
  const c=s.config;if(!c||c.start>=c.end||!c.instruments.length) return fail();
  if(new Set(c.instruments.map(i=>i.symbol+'/'+i.market)).size!==c.instruments.length)fail();
  for(const i of c.instruments)if(i.identity.instrument.symbol!==i.symbol||i.identity.instrument.market!==i.market||i.identity.time_profile!==(i.market==='spot'?'binance-spot-date-unit-v1':'binance-perp-epoch-ms-v1'))fail();
  return {state:s.state,config:c};
}
const pageSize=(n:number):number => {if(!Number.isInteger(n)||n<1||n>100)fail();return n;};
export async function syncPlan(c:SyncConfig,after='0',limit=5,signal?:AbortSignal) {
  bounded(0n,60000n)(after);pageSize(limit);
  const p=shape({config_id:uuid,config_fingerprint:hash,coverage:one('unknown'),availability:one('unprobed'),total:bounded(0n,60000n),
    items:array(planItem,limit),next_after:nullable(bounded(0n,60000n))})(await call('/plan?'+new URLSearchParams({config_id:c.config_id,after,limit:String(limit)}),signal));
  if(p.config_id!==c.config_id||p.config_fingerprint!==c.fingerprint)throw Error('response_identity_mismatch');
  const end=BigInt(after)+BigInt(p.items.length),total=BigInt(p.total);
  if(end>total&&p.items.length||p.next_after!==(BigInt(after)+BigInt(limit)<total?(BigInt(after)+BigInt(limit)).toString():null)||p.items.length!==Number(total>BigInt(after)?(total-BigInt(after)>BigInt(limit)?BigInt(limit):total-BigInt(after)):0n))fail();
  for(const i of p.items){checkItem(i);if(!c.instruments.some(x=>x.symbol===i.symbol&&x.market===i.market&&x.variant===i.variant)||i.period<c.start.slice(0,i.period.length)||i.period>=c.end)fail();}
  if(new Set(p.items.map(x=>x.key)).size!==p.items.length)fail();return p;
}
export type Plan = Awaited<ReturnType<typeof syncPlan>>;
export async function syncStart(body:StartBody,key:string,signal?:AbortSignal):Promise<Operation> {
  const b=startBody(body);pattern(/^[!-~]{1,128}$/)(key);return parseOperation(await call('/operations',signal,b,key),b);
}
export async function syncOperation(id:string,body:StartBody,signal?:AbortSignal):Promise<Operation> {
  uuid(id);return parseOperation(await call('/operations/'+id,signal),body,id);
}
export async function syncCancel(id:string,body:StartBody,signal?:AbortSignal):Promise<Operation> {
  uuid(id);return parseOperation(await call('/operations/'+id+'/cancel',signal,{}),body,id);
}
export async function syncOperations(after='',limit=5,signal?:AbortSignal) {
  if(after)uuid(after);pageSize(limit);
  const p=shape({items:array((v:unknown)=>parseOperation(v),limit),next_after:nullable(uuid)})(await call('/operations?'+new URLSearchParams({after,limit:String(limit)}),signal));
  let last=after;for(const o of p.items){if(o.operation_id<=last)fail();last=o.operation_id;}
  if(p.next_after!==null&&(p.items.length!==limit||p.next_after!==last))fail();return p;
}
