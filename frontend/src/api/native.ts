// Native metadata, independent of legacy Series and visible UI.
import { request, object, integer, text } from './client';
import { digest, parseInstrument } from './v2';

type Parser<T> = (value: unknown) => T;
type Value<P> = P extends Parser<infer T> ? T : never;
const fail = (): never => { throw Error('invalid_response'); };
function shape<S extends Record<string, Parser<unknown>>>(s: S): Parser<{ [K in keyof S]: Value<S[K]> }> {
  return value => {
    const v = object(value);
    if (Object.keys(v).sort().join() !== Object.keys(s).sort().join()) fail();
    return Object.fromEntries(Object.entries(s).map(([k,p]) => [k,p(v[k])])) as { [K in keyof S]: Value<S[K]> };
  };
}
function one<const T extends readonly (string | boolean | null)[]>(...values: T): Parser<T[number]> {
  return v => values.includes(v as T[number]) ? v as T[number] : fail();
}
function pattern(re: RegExp): Parser<string> { return v => { const s = text(v); return re.test(s) ? s : fail(); }; }
const uuid = pattern(/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/);
const hash = pattern(/^[0-9a-f]{64}$/), series = pattern(/^s2_[0-9a-f]{64}$/), instrumentId = pattern(/^i2_[0-9a-f]{64}$/);
const day = (v: unknown): string => {
  const s = pattern(/^\d{4}-\d{2}-\d{2}$/)(v);
  const d = new Date(s); if (!Number.isFinite(d.getTime()) || d.toISOString().slice(0,10) !== s) fail(); return s;
};
function array<T>(p: Parser<T>, max = 10000): Parser<T[]> { return v => Array.isArray(v) && v.length <= max ? v.map(p) : fail(); }
function record<T>(key: Parser<string>, p: Parser<T>): Parser<Record<string,T>> {
  return v => Object.fromEntries(Object.entries(object(v)).map(([k,x]) => [key(k),p(x)]));
}
const positive: Parser<string> = v => { const s = integer(v); return s === '0' ? fail() : s; };
const instrument = (v: unknown) => {
  const i = parseInstrument(v);
  if (i.asset_class !== 'crypto' || i.market === 'forex') return fail();
  return { ...i, market: i.market };
};
const identity = shape({identity_version:one('series-v2'),instrument,event_kind:one('agg_trade'),feed:one('agg'),
  source_profile:one('vision_archive'),source_profile_version:one('binance-agg-archive-v1'),
  time_profile:one('binance-spot-date-unit-v1','binance-perp-epoch-ms-v1'),
  numeric_profile:shape({id:one('decimal38-8-8-v1'),price_scale:one('8'),qty_scale:one('8'),precision:one('38')}),
  instrument_spec_version:one('unqualified-spec-v1'),normalizer_version:one('v2'),schema_version:one('v2')});
const physicalSchema = shape({source_event_id:one('DECIMAL(38,0)'),trade_time_us:one('BIGINT'),original_timestamp:one('BIGINT'),
  original_precision:one('VARCHAR'),price:one('DECIMAL(38,8)'),qty_base:one('DECIMAL(38,8)'),buyer_is_maker:one('BOOLEAN'),
  first_trade_id:one('DECIMAL(38,0)'),last_trade_id:one('DECIMAL(38,0)'),source_hash:one('VARCHAR'),source_ordinal:one('BIGINT')});
const partition = shape({path:text,sha256:hash,semantic_sha256:hash,rows:positive,coverage:one('unknown'),reasons:array(text)});
const source = shape({sha256:hash,profile:one('binance-agg-archive-v1'),variant:one('header','no-header'),
  period:pattern(/^\d{4}-\d{2}(-\d{2})?$/),range_start_us:integer,range_end_us:integer,series_id:series,
  qualification:one('synthetic-tested-real-source-pending')});
const manifest = shape({version:one('crypto-snapshot-v2'),revision_id:uuid,series_id:series,identity,
  writer:shape({id:one('crypto-agg-zstd-v1'),schema:physicalSchema,compression:one('ZSTD'),level:one('3'),row_group_size:one('122880'),ordering:array(text,2)}),
  partitions:record(day,partition),sources:record(hash,source),coverage:one('unknown'),unobserved_days:one('unknown-not-zero'),
  availability:one('latest-final-not-point-in-time'),observed_at_us:integer});
const dataset = shape({instrument_id:instrumentId,manifest_sha256:hash,manifest,
  availability:shape({metadata:one('readable'),manifest_file:one('matches_metadata'),artifacts:one('not_checked'),integrity:one('not_checked'),rerun:one('unknown')}),
  capabilities:array(one('metadata_only'),0)});
const pin = shape({version:one('dataset-pin-v1'),pin_id:uuid,series_id:series,revision_id:uuid,manifest_sha256:hash,created_at_us:integer});
const status = shape({state:one('unconfigured','unavailable','corrupt','metadata_readable'),reason:text});
export type NativeDataset = Value<typeof dataset>;
export type NativeReference = { series_id: string; revision_id: string };
export type NativePin = Value<typeof pin>;
export type NativeStatus = Value<typeof status>;
export interface Page<T> { items:T[]; next_after:string|null; }
export interface PageParams { after?:string; limit?:number; }
function envelope(v: unknown): unknown {
  const e = shape({data:(x:unknown)=>x,meta:shape({request_id:uuid,truncated:one(false),contract_version:one('native-metadata-v1')})})(v);
  return e.data;
}
export async function validateNativeIdentity(i: Value<typeof identity>, instrument: string, series: string): Promise<void> {
  if (instrument !== await digest('i2',i.instrument) || series !== await digest('s2',i)) fail();
  if (i.time_profile !== (i.instrument.market === 'spot' ? 'binance-spot-date-unit-v1' : 'binance-perp-epoch-ms-v1')) fail();
}
export async function parseDataset(value:unknown):Promise<NativeDataset> {
  const d = dataset(value), m = d.manifest, i = m.identity;
  await validateNativeIdentity(i, d.instrument_id, m.series_id);
  if (JSON.stringify(m.writer.ordering) !== JSON.stringify(['trade_time_us','source_event_id']) || !Object.keys(m.partitions).length) fail();
  for (const [date,p] of Object.entries(m.partitions)) {
    const match = /^revision-([0-9a-f-]{36})\/(\d{4}-\d{2}-\d{2})\.parquet$/.exec(p.path);
    if (!match || uuid(match[1]) !== match[1] || match[2] !== date) fail();
  }
  for (const s of Object.values(m.sources)) if (s.series_id !== m.series_id || BigInt(s.range_start_us) >= BigInt(s.range_end_us)) fail();
  return d;
}
function params(p:PageParams, id:Parser<string>):{after:string;limit:number} {
  if (Object.keys(p).some(k=>!['after','limit'].includes(k))) fail();
  const after = p.after === undefined ? '' : id(p.after), limit = p.limit ?? 20;
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) fail(); return {after,limit};
}
async function page<T>(value:unknown,p:PageParams,id:Parser<string>,parse:(v:unknown)=>T|Promise<T>,key:(v:T)=>string):Promise<Page<T>> {
  const q = params(p,id), raw = shape({items:array((v:unknown)=>v,q.limit),next_after:(v:unknown)=>v===null?null:id(v)})(envelope(value));
  const items = await Promise.all(raw.items.map(parse)); let last = q.after;
  for (const item of items) { const k=key(item); if(k<=last) fail(); last=k; }
  if (raw.next_after !== null && (items.length !== q.limit || raw.next_after !== last)) fail();
  return {items,next_after:raw.next_after};
}
export const nativeGet = (path:string,signal?:AbortSignal) => request('/native'+path,signal,undefined,undefined,'v2');
export function nativeRevisionPath(s: string, r: string): string {
  return `/datasets/${series(s)}/revisions/${uuid(r)}`;
}
// Shared strict metadata primitives; sync consumes the same native profile contract.
export { shape, one, pattern, array, uuid, hash, day, series as nativeSeriesId, instrumentId as nativeInstrumentId, identity as nativeIdentity };
export async function nativeStatus(signal?:AbortSignal):Promise<NativeStatus> { return status(envelope(await nativeGet('/status',signal))); }
export async function nativeDatasets(p:PageParams={},signal?:AbortSignal):Promise<Page<NativeDataset>> {
  const q=params(p,series); return page(await nativeGet('/datasets?'+new URLSearchParams({after:q.after,limit:String(q.limit)}),signal),p,series,parseDataset,d=>d.manifest.series_id);
}
export async function nativeRevision(s:string,r:string,signal?:AbortSignal):Promise<NativeDataset> {
  const d=await parseDataset(envelope(await nativeGet(nativeRevisionPath(s,r),signal)));
  if(d.manifest.series_id!==s || d.manifest.revision_id!==r) throw Error('response_identity_mismatch');
  return d;
}
export async function nativePins(p:PageParams={},signal?:AbortSignal):Promise<Page<NativePin>> {
  const q=params(p,uuid); return page(await nativeGet('/pins?'+new URLSearchParams({after:q.after,limit:String(q.limit)}),signal),p,uuid,pin,p=>p.pin_id);
}
export async function nativePin(id:string,signal?:AbortSignal):Promise<{pin:NativePin;dataset:NativeDataset}> {
  uuid(id); const raw=shape({pin,dataset:(v:unknown)=>v})(envelope(await nativeGet('/pins/'+encodeURIComponent(id),signal))), d=await parseDataset(raw.dataset), p=raw.pin;
  if(p.pin_id!==id || p.series_id!==d.manifest.series_id || p.revision_id!==d.manifest.revision_id || p.manifest_sha256!==d.manifest_sha256) fail();
  return {pin:p,dataset:d};
}
