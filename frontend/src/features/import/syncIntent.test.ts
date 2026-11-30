import { expect, it } from 'vitest';
import { INTENT_STORAGE, parseIntent, readIntent, saveIntent } from './syncIntent';
import { outcome } from './ManualSync';
import { bodyFor, parseOperation, type SyncConfig } from '../../api/sync';
import f from '../../api/sync.fixture.json';

it('stores only one bounded exact intent, preserving key/body across reload reads',()=>{
  const values=new Map<string,string>();const storage={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>values.set(k,v)} as unknown as Storage;
  expect(readIntent(storage)).toBeNull();
  const value={key:'00000000-0000-4000-8000-000000000001',operation_id:null,body:bodyFor(f.config.data.config as SyncConfig)};
  saveIntent(storage,value);expect(readIntent(storage)).toEqual(value);expect(values.size).toBe(1);
  saveIntent(storage,{...value,operation_id:f.succeeded.data.operation_id});expect(readIntent(storage)?.key).toBe(value.key);
  expect(()=>parseIntent({...value,path:'C:/private'})).toThrow();expect(()=>parseIntent({...value,key:null})).toThrow();
  values.set(INTENT_STORAGE,'x'.repeat(2049));expect(()=>readIntent(storage)).toThrow();
});
it('fails closed on unavailable storage and never manufactures a new attempt',()=>{
  const storage={getItem:()=>null,setItem:()=>{throw Error('quota');}} as unknown as Storage;
  expect(()=>saveIntent(storage,{key:'00000000-0000-4000-8000-000000000001',operation_id:null,body:bodyFor(f.config.data.config as SyncConfig)})).toThrow('quota');
});
it('keeps cancelled-requested, bounded success, historical cancellation and failed receipts distinct',()=>{
  const base=f.succeeded.data;
  const running=parseOperation({...base,state:'running',receipt:null,error_code:null,cancellation_requested:true});
  expect(outcome(running)).toContain('ресурс ще може бути зайнятий');
  expect(outcome(parseOperation(base))).toContain('не підтверджує');
  const retry=parseOperation({...base,state:'failed',error_code:'sync_retry',receipt:{...base.receipt,status:'retry',objects:base.receipt.objects.map(o=>({...o,reason:'ingest_cancelled'}))}});
  expect(outcome(retry)).toContain('потребує повтору');expect(outcome(retry)).not.toContain('зупинено');
  expect(outcome(parseOperation({...retry,receipt:{...retry.receipt,status:'attention'}}))).toContain('Потрібна увага');
  expect(outcome(parseOperation({...base,state:'interrupted',receipt:null,error_code:'process_interrupted'}))).toContain('Автоматичного повтору немає');
});
