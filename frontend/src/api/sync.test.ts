import { afterEach, expect, it, vi } from 'vitest';
import f from './sync.fixture.json';
import * as sync from './sync';
import { ApiError } from './client';

const clone=<T>(v:T):T=>structuredClone(v);
const respond=(v:unknown)=>vi.stubGlobal('fetch',vi.fn().mockImplementation(()=>Promise.resolve(new Response(JSON.stringify(v)))));
const c=f.config.data.config,b=sync.bodyFor(c as sync.SyncConfig);
afterEach(()=>vi.unstubAllGlobals());
it('consumes actual config states, exact caps and current native identities',async()=>{
  for(const fixture of [f.config,f.disabled,f.unconfigured]){respond(fixture);expect(await sync.syncConfig()).toEqual(fixture.data);}
  expect(c.instruments[0].identity.source_profile_version).toBe('binance-agg-archive-v1');
});
it('consumes actual manually paged plan and rejects changed registration',async()=>{
  respond(f.config);const summary=await sync.syncConfig();if(!summary.config)throw Error();
  for(const after of ['0','1']){const v=after==='0'?f.plan0:f.plan1;respond(v);expect(await sync.syncPlan(summary.config,after,1)).toEqual(v.data);}
  respond(f.plan0);await expect(sync.syncPlan({...summary.config,fingerprint:'0'.repeat(64)},'0',1)).rejects.toThrow('response_identity_mismatch');
});
it('start/detail/cancel bind exact body, key and operation ID using actual receipt',async()=>{
  const id=f.succeeded.data.operation_id;respond(f.succeeded);
  expect(await sync.syncStart(b,'original-key')).toEqual(f.succeeded.data);
  const [,options]=(fetch as ReturnType<typeof vi.fn>).mock.calls[0];
  expect(options.headers['Idempotency-Key']).toBe('original-key');expect(JSON.parse(options.body)).toEqual(b);
  expect(await sync.syncOperation(id,b)).toEqual(f.succeeded.data);expect(await sync.syncCancel(id,b)).toEqual(f.succeeded.data);
  await expect(sync.syncOperation('00000000-0000-4000-8000-000000000000',b)).rejects.toThrow('response_identity_mismatch');
  await expect(sync.syncCancel(id,{...b,config_fingerprint:'f'.repeat(64)})).rejects.toThrow('response_identity_mismatch');
});
it('preserves exact values beyond Number safe range and receipt truncation',()=>{
  const o=clone(f.succeeded.data);o.created_at_us='9007199254740993';o.updated_at_us='9007199254740994';o.receipt.attempted='9007199254740993';
  expect(sync.parseOperation(o).receipt?.attempted).toBe('9007199254740993');
  expect(sync.parseOperation(o).created_at_us).toBe('9007199254740993');
});
it.each([
  (v:any)=>v.extra=true,(v:any)=>v.config=null,(v:any)=>v.config.limits.max_objects=1,
  (v:any)=>v.config.limits.timeout='0',(v:any)=>v.config.instruments[0].identity.source_profile_version='legacy-v1',
  (v:any)=>v.config.instruments[0].identity.time_profile='binance-perp-epoch-ms-v1',
  (v:any)=>v.config.instruments[0].symbol='SOLUSDT',(v:any)=>v.config.start='2025-02-30',
  (v:any)=>v.config.instruments.push(v.config.instruments[0]),(v:any)=>v.state='unknown'
])('rejects malformed config successes',async mutate=>{const v=clone(f.config);mutate(v.data);respond(v);await expect(sync.syncConfig()).rejects.toThrow();});
it.each([
  (v:any)=>v.state='future',(v:any)=>v.updated_at_us=1,(v:any)=>v.config_version='latest',
  (v:any)=>v.receipt.coverage='complete',(v:any)=>v.receipt.objects[0].key='../private',
  (v:any)=>v.receipt.objects[0].attempts=0,(v:any)=>v.receipt.objects[0].sha256=null,
  (v:any)=>v.receipt.objects[0].extra='path',(v:any)=>v.receipt.status='maybe',
  (v:any)=>v.receipt.objects[0].reason='private error',(v:any)=>v.receipt.truncated=true,
  (v:any)=>v.receipt=null,(v:any)=>v.receipt.states.future='1',(v:any)=>v.receipt.objects.push(v.receipt.objects[0]),
  (v:any)=>v.state='running'
])('rejects unknown/malformed success without empty fallback',mutate=>{const v=clone(f.succeeded.data);mutate(v);expect(()=>sync.parseOperation(v)).toThrow();});
it('validates bounded history without treating UUID order as chronological latest',async()=>{
  respond(f.history);expect(await sync.syncOperations()).toEqual(f.history.data);
  respond({...f.history,data:{...f.history.data,next_after:f.history.data.items[0].operation_id}});await expect(sync.syncOperations()).rejects.toThrow();
});
it('preserves server codes/retry-after/abort and rejects malformed envelopes',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({error:{code:'capacity_busy'}}),{status:429,headers:{'Retry-After':'7'}})));
  await expect(sync.syncStart(b,'original-key')).rejects.toEqual(new ApiError('capacity_busy',429,7));
  const e=new DOMException('cancelled','AbortError');vi.stubGlobal('fetch',vi.fn().mockRejectedValue(e));await expect(sync.syncConfig(new AbortController().signal)).rejects.toBe(e);
  respond({...f.config,meta:{...f.config.meta,truncated:true}});await expect(sync.syncConfig()).rejects.toThrow();
});
it.each([
  (v:any)=>v.total=2,(v:any)=>v.next_after='0',(v:any)=>v.items[0].symbol='SOLUSDT',
  (v:any)=>v.availability='verified',(v:any)=>v.items[0].period='2025-02-30'
])('rejects malformed plan pages',async mutate=>{const v=clone(f.plan0);mutate(v.data);respond(v);await expect(sync.syncPlan(c as sync.SyncConfig,'0',1)).rejects.toThrow();});
