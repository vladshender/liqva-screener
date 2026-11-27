// Data/Lab reads use v2; mutation/session methods are the explicit BTC v1 adapter.
export { authorize, sources, importSource, job, cancel, request, ApiError, errorLabel, revisionRecovery, object } from './client';
export type { Market, TF, Coverage, Bar, Job, Source, Meta, Pair, PairMeta } from './client';
import * as v1 from './client';

type Obj = Record<string, unknown>;
export interface Instrument {
  identity_version: 'instrument-v2'; provider: string; venue: string; asset_class: 'crypto' | 'forex';
  market: v1.Market | 'forex'; symbol: string; base_currency: string; quote_currency: string; settlement_currency: string | null;
}
export interface CatalogEntry { instrument_id: string; instrument: Instrument; event_kinds: string[]; capabilities: string[]; }
export interface NumericProfile { id: 'decimal38-8-8-v1'; price_scale: '8'; qty_scale: '8'; precision: '38'; }
export interface SeriesIdentity {
  identity_version: 'series-v2'; instrument: Instrument; event_kind: 'trade' | 'agg_trade'; feed: 'raw' | 'agg';
  source_profile: 'synthetic_fixture' | 'vision_archive'; source_profile_version: 'legacy-v1';
  time_profile: 'fixture-epoch-us-v1' | 'fixture-epoch-ms-v1' | 'binance-spot-date-unit-v1' | 'binance-perp-epoch-ms-v1';
  numeric_profile: NumericProfile; instrument_spec_version: 'fixture-v1'; normalizer_version: 'v1'; schema_version: 'v2';
}
export interface Series extends v1.Series {
  v2_series_id: string; instrument_id: string; identity: SeriesIdentity; instrument: Instrument; numeric_profile: NumericProfile;
  query_bounds: { from_us: string; to_us: string }; capabilities: string[]; wire: Obj;
}
const fail = (): never => { throw Error('invalid_response'); };
const obj = v1.object, text = v1.text;
function exact(value: unknown, fields: readonly string[]): Obj {
  const v = obj(value); if (Object.keys(v).sort().join() !== [...fields].sort().join()) fail(); return v;
}
function strings(value: unknown, max = 100): string[] {
  if (!Array.isArray(value) || value.length > max) return fail(); return value.map(text);
}
function same(a: unknown, b: unknown): void { if (canonical(a) !== canonical(b)) throw Error('response_identity_mismatch'); }
function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.entries(value).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([k, v]) => JSON.stringify(k) + ':' + canonical(v)).join(',') + '}';
  return JSON.stringify(value);
}
export async function digest(prefix: 'i2' | 's2', value: unknown): Promise<string> {
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical(value)));
  return prefix + '_' + Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, '0')).join('');
}
async function legacySeriesId(identity: Obj): Promise<string> {
  const namespace = new Uint8Array([0x6b,0xa7,0xb8,0x11,0x9d,0xad,0x11,0xd1,0x80,0xb4,0x00,0xc0,0x4f,0xd4,0x30,0xc8]);
  const name = new TextEncoder().encode(canonical({ market: obj(identity.instrument).market, feed: identity.feed, profile: identity.source_profile, metadata_version: identity.instrument_spec_version, normalizer_version: identity.normalizer_version }));
  const bytes = new Uint8Array(namespace.length + name.length); bytes.set(namespace); bytes.set(name, namespace.length);
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-1', bytes)).slice(0, 16);
  hash[6] = (hash[6] & 15) | 80; hash[8] = (hash[8] & 63) | 128;
  const hex = Array.from(hash, n => n.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}
function uuid(v: unknown): string { const s = text(v); if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(s)) fail(); return s; }
function hash(v: unknown, prefix: string): string { const s = text(v); if (!new RegExp('^' + prefix + '[0-9a-f]{64}$').test(s)) fail(); return s; }
function time(v: unknown, minimum = 0n): string { const s = v1.integer(v); if (BigInt(s) < minimum || BigInt(s) > 4102444800000000n) fail(); return s; }
function bounds(v: unknown, minimum = 0n): { from_us: string; to_us: string } {
  const r = obj(v), from_us = time(r.from_us, minimum), to_us = time(r.to_us, minimum);
  if (BigInt(from_us) >= BigInt(to_us)) fail(); return { from_us, to_us };
}
function meta(v: unknown): Obj {
  const m = obj(v); uuid(m.request_id); if (m.contract_version !== 'v2' || m.truncated !== false) fail(); return m;
}
export function parseInstrument(value: unknown): Instrument {
  const v = exact(value, ['identity_version', 'provider', 'venue', 'asset_class', 'market', 'symbol', 'base_currency', 'quote_currency', 'settlement_currency']);
  if (v.identity_version !== 'instrument-v2') fail();
  if (v.asset_class === 'crypto') {
    if (v.provider !== 'binance' || v.venue !== 'binance' || !['spot', 'usd_m_perpetual'].includes(text(v.market)) || !['BTCUSDT', 'ETHUSDT', 'SOLUSDT'].includes(text(v.symbol)) || v.base_currency !== text(v.symbol).slice(0, -4) || v.quote_currency !== 'USDT' || v.settlement_currency !== (v.market === 'spot' ? null : 'USDT')) fail();
  } else if (v.asset_class !== 'forex' || v.provider !== 'dukascopy' || v.venue !== 'otc' || v.market !== 'forex' || !['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD'].includes(text(v.symbol)) || v.base_currency !== text(v.symbol).slice(0, 3) || v.quote_currency !== text(v.symbol).slice(3) || v.settlement_currency !== null) fail();
  return v as unknown as Instrument;
}
export async function parseCatalog(value: unknown): Promise<CatalogEntry[]> {
  const e = obj(value); meta(e.meta); if (!Array.isArray(e.data) || e.data.length !== 13) return fail();
  const result = await Promise.all(e.data.map(async raw => {
    const v = exact(raw, ['instrument_id', 'instrument', 'event_kinds', 'capabilities', 'qualification', 'reason', 'from_us', 'to_us']);
    const instrument = parseInstrument(v.instrument), fx = instrument.market === 'forex';
    const instrument_id = hash(v.instrument_id, 'i2_'); same(instrument_id, await digest('i2', instrument));
    same(v.event_kinds, fx ? ['quote'] : ['trade', 'agg_trade']); same(v.capabilities, fx ? ['bid_ask_quotes'] : ['executed_volume', 'delta', 'cvd']);
    if (v.qualification !== 'type_catalog_only' || v.reason !== 'not_data_or_model_qualification' || v.from_us !== '0' || v.to_us !== '4102444800000000') fail();
    return { instrument_id, instrument, event_kinds: strings(v.event_kinds), capabilities: strings(v.capabilities) };
  }));
  if (new Set(result.map(i => i.instrument_id)).size !== 13) fail(); return result;
}
export async function parseDataset(value: unknown): Promise<Series> {
  const v = exact(value, ['series_id', 'instrument_id', 'identity', 'legacy', 'data_bounds', 'query_bounds', 'date_count', 'observed_at_us', 'validation_methods', 'exclusions', 'qualification', 'capabilities']);
  const identity = exact(v.identity, ['identity_version', 'instrument', 'event_kind', 'feed', 'source_profile', 'source_profile_version', 'time_profile', 'numeric_profile', 'instrument_spec_version', 'normalizer_version', 'schema_version']);
  const instrument = parseInstrument(identity.instrument);
  // Only these legacy profiles have an implemented reader. Catalog types do not expand it.
  if (instrument.symbol !== 'BTCUSDT' || instrument.asset_class !== 'crypto' || identity.identity_version !== 'series-v2' || identity.schema_version !== 'v2' || identity.source_profile_version !== 'legacy-v1' || identity.normalizer_version !== 'v1' || identity.instrument_spec_version !== 'fixture-v1') fail();
  const market = instrument.market as v1.Market, feed = text(identity.feed);
  if (!['raw', 'agg'].includes(feed) || identity.event_kind !== (feed === 'raw' ? 'trade' : 'agg_trade') || !['vision_archive', 'synthetic_fixture'].includes(text(identity.source_profile))) fail();
  const profile = identity.source_profile === 'vision_archive' ? (market === 'spot' ? 'binance-spot-date-unit-v1' : 'binance-perp-epoch-ms-v1') : (market === 'spot' ? 'fixture-epoch-us-v1' : 'fixture-epoch-ms-v1');
  same(identity.time_profile, profile);
  const numeric_profile = obj(identity.numeric_profile); same(numeric_profile, { id: 'decimal38-8-8-v1', price_scale: '8', qty_scale: '8', precision: '38' });
  const v2_series_id = hash(v.series_id, 's2_'), instrument_id = hash(v.instrument_id, 'i2_');
  same(v2_series_id, await digest('s2', identity)); same(instrument_id, await digest('i2', instrument));
  const legacy = exact(v.legacy, ['series_id', 'revision_id']), data = bounds(v.data_bounds, 1735689600000000n), query_bounds = bounds(v.query_bounds);
  same(uuid(legacy.series_id), await legacySeriesId(identity));
  same(v.query_bounds, { from_us: '1735689600000000', to_us: '4102444800000000', max_days: '31', max_page_rows: '5000', max_pair_rows: '2000', timeframes: ['1m', '5m', '15m'] });
  if (BigInt(data.to_us) > BigInt(query_bounds.to_us) || BigInt(v1.integer(v.date_count)) < 1n) fail();
  same(v.exclusions, market === 'spot' ? [] : [{ from_us: '1794840600000000', to_us: '1794841980000000' }]);
  const q = exact(v.qualification, ['data', 'model', 'rights', 'reason']), available = q.data === 'legacy_snapshot';
  if ((!available && q.data !== 'unavailable') || q.model !== 'not_qualified' || q.rights !== 'research_only' || q.reason !== (available ? 'legacy_compatibility_only' : 'revision_unavailable')) fail();
  const capabilities = strings(v.capabilities); same(capabilities, available ? ['bars', 'delta', 'cvd', 'paired_comparison'] : []);
  return { series_id: uuid(legacy.series_id), revision_id: uuid(legacy.revision_id), v2_series_id, instrument_id, identity: identity as unknown as SeriesIdentity, instrument, numeric_profile: numeric_profile as unknown as NumericProfile, query_bounds, capabilities, wire: v,
    market, feed: feed as 'raw' | 'agg', source_profile: text(identity.source_profile), metadata_version: text(identity.instrument_spec_version), normalizer_version: text(identity.normalizer_version), from_us: data.from_us, to_us: data.to_us, available, observed_at_us: time(v.observed_at_us, 1735689600000000n), validation_methods: strings(v.validation_methods) };
}
async function read(path: string, signal?: AbortSignal): Promise<Obj> { return obj(await v1.request(path, signal, undefined, undefined, 'v2')); }
export async function instruments(signal?: AbortSignal): Promise<CatalogEntry[]> { return parseCatalog(await read('/instruments', signal)); }
export async function series(signal?: AbortSignal): Promise<Series[]> {
  const [catalog, e] = await Promise.all([instruments(signal), read('/datasets', signal)]); const m = meta(e.meta);
  if (!Array.isArray(e.data) || e.data.length > 100) return fail();
  if (m.availability !== (e.data.length ? 'available' : 'unavailable') || m.reason !== (e.data.length ? 'legacy_datasets_listed' : 'no_imported_datasets')) fail();
  const result = await Promise.all(e.data.map(parseDataset));
  if (new Set(result.map(s => s.v2_series_id)).size !== result.length || result.some(s => !catalog.some(i => i.instrument_id === s.instrument_id))) fail(); return result;
}
function pin(actual: Series, expected: Series): void { same(actual.wire, expected.wire); if (!actual.available) fail(); }
function readMeta(m: Obj, s: Series, config: unknown): v1.Meta {
  const summary = obj(m.quality_summary); for (const [k, v] of Object.entries(summary)) { if (!['complete', 'recovered', 'unknown', 'excluded'].includes(k)) fail(); v1.integer(v); }
  return { request_id: uuid(m.request_id), series_id: s.series_id, revision_id: s.revision_id, config_hash: hash(config, ''), next_cursor: m.next_cursor === null ? null : text(m.next_cursor), truncated: false };
}
export async function bars(s: Series, start: string, end: string, tf: v1.TF, signal: AbortSignal): Promise<{data: v1.Bar[]; meta: v1.Meta}> {
  const params = new URLSearchParams({ instrument_id: s.instrument_id, revision_id: s.revision_id, from_us: start, to_us: end, tf, limit: '2000' });
  const e = await read(`/datasets/${s.v2_series_id}/bars?${params}`, signal), m = meta(e.meta); pin(await parseDataset(m.dataset), s);
  const result = v1.parseBars({ data: e.data, meta: readMeta(m, s, m.config_hash) }, s, start, end, tf);
  if (result.meta.next_cursor !== null || result.data[0]?.start_us !== start || result.data.at(-1)?.end_us !== end) throw Error('range_incomplete'); return result;
}
export function compatible(spot: Series, perp: Series): boolean {
  return spot.market === 'spot' && perp.market === 'usd_m_perpetual' && spot.instrument.symbol === perp.instrument.symbol && spot.feed === perp.feed && spot.source_profile === perp.source_profile && canonical(spot.numeric_profile) === canonical(perp.numeric_profile);
}
export async function pairs(spot: Series, perp: Series, start: string, end: string, tf: v1.TF, signal: AbortSignal): Promise<{data: v1.Pair[]; meta: v1.PairMeta}> {
  if (!compatible(spot, perp)) throw Error('incompatible_datasets');
  const p = new URLSearchParams({ spot_series_id: spot.v2_series_id, perp_series_id: perp.v2_series_id, spot_instrument_id: spot.instrument_id, perp_instrument_id: perp.instrument_id, spot_revision_id: spot.revision_id, perp_revision_id: perp.revision_id, from_us: start, to_us: end, tf });
  const e = await read('/pairs?' + p, signal), m = meta(e.meta); pin(await parseDataset(m.spot), spot); pin(await parseDataset(m.perp), perp);
  if (m.mask_version !== 'paired-union-v1' || !Array.isArray(e.data) || e.data.length > 2000) return fail();
  const rows = e.data.map(obj);
  const a = v1.parseBars({ data: rows.map(r => r.spot), meta: readMeta({...m, next_cursor:null}, spot, m.spot_config_hash) }, spot, start, end, tf);
  const b = v1.parseBars({ data: rows.map(r => r.perp), meta: readMeta({...m, next_cursor:null}, perp, m.perp_config_hash) }, perp, start, end, tf);
  const data: v1.Pair[] = rows.map((r, i) => {
    if (r.start_us !== a.data[i].start_us || r.end_us !== a.data[i].end_us || r.start_us !== b.data[i].start_us || r.end_us !== b.data[i].end_us || r.shared_coverage !== a.data[i].quality.coverage || r.shared_coverage !== b.data[i].quality.coverage || (r.opposite_delta !== null && typeof r.opposite_delta !== 'boolean')) fail();
    if (['unknown', 'excluded'].includes(text(r.shared_coverage)) && r.opposite_delta !== null) fail();
    return { start_us: text(r.start_us), end_us: text(r.end_us), spot: a.data[i], perp: b.data[i], shared_coverage: a.data[i].quality.coverage, opposite_delta: r.opposite_delta as boolean | null };
  });
  if (data[0]?.start_us !== start || data.at(-1)?.end_us !== end) throw Error('range_incomplete');
  return { data, meta: { ...a.meta, spot_series_id: spot.series_id, perp_series_id: perp.series_id, spot_revision_id: spot.revision_id, perp_revision_id: perp.revision_id, spot_config_hash: a.meta.config_hash!, perp_config_hash: b.meta.config_hash!, mask_version: 'paired-union-v1' } };
}
