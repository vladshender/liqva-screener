import { describe, expect, it, vi, afterEach } from 'vitest';
import { parseCatalog, parseDataset, digest, bars, pairs, compatible, type Series } from './v2';
import type { Bar } from './client';

const instrument = { identity_version: 'instrument-v2', provider: 'binance', venue: 'binance', asset_class: 'crypto', market: 'spot', symbol: 'BTCUSDT', base_currency: 'BTC', quote_currency: 'USDT', settlement_currency: null };
const identity = { identity_version: 'series-v2', instrument, event_kind: 'trade', feed: 'raw', source_profile: 'synthetic_fixture', source_profile_version: 'legacy-v1', time_profile: 'fixture-epoch-us-v1', numeric_profile: { id: 'decimal38-8-8-v1', price_scale: '8', qty_scale: '8', precision: '38' }, instrument_spec_version: 'fixture-v1', normalizer_version: 'v1', schema_version: 'v2' };
const revision = '00000000-0000-4000-8000-000000000001';
const bar: Bar = {
  start_us: '1794873600000000', end_us: '1794873660000000', anchor_us: '1794873600000000',
  open: '100.00000000', high: '102.00000000', low: '100.00000000', close: '102.00000000',
  buy_base: '0.50000000', sell_base: '0.20000000', volume_base: '0.70000000', delta_base: '0.30000000',
  quote_volume: '71.0000000000000000', delta_percent: '42.857142857143', cvd_base: '0.30000000',
  execution_count: '3', aggregate_event_count: null, segment_id: revision, partial_start: false,
  unavailable_reason: null, quality_reasons: [], quality: { coverage: 'complete', lifecycle: 'final', integrity: 'ok', baseline: 'not_enabled' },
  e1: { value: null, reason: 'not_enabled' },
};
const meta = { request_id: revision, contract_version: 'v2', truncated: false };
async function fixture(): Promise<Record<string, unknown>> {
  return { series_id: await digest('s2', identity), instrument_id: await digest('i2', instrument), identity: structuredClone(identity),
    legacy: { series_id: '7841822b-59c0-5fc1-beb6-b4e5ac2256e1', revision_id: revision }, data_bounds: { from_us: '1794873600000000', to_us: '1794960000000000' },
    query_bounds: { from_us: '1735689600000000', to_us: '4102444800000000', max_days: '31', max_page_rows: '5000', max_pair_rows: '2000', timeframes: ['1m','5m','15m'] },
    date_count: '1', observed_at_us: '1795670000000000', validation_methods: ['hand-reviewed-synthetic-v1'], exclusions: [],
    qualification: { data: 'legacy_snapshot', model: 'not_qualified', rights: 'research_only', reason: 'legacy_compatibility_only' }, capabilities: ['bars','delta','cvd','paired_comparison'] };
}
afterEach(() => vi.unstubAllGlobals());
describe('v2 runtime identity and compatibility boundary', () => {
  it('checks independent Python UUID/hash mapping and exact profiles', async () => {
    const s = await parseDataset(await fixture());
    expect(s.series_id).toBe('7841822b-59c0-5fc1-beb6-b4e5ac2256e1');
    expect(s.v2_series_id).toBe('s2_2fa611330bf079d835230ceae54b74a54608a56dc183bc8df6abddb62b96e0e7');
    expect(s.instrument.base_currency).toBe('BTC');
    expect(s.numeric_profile.price_scale).toBe('8');
  });
  it.each([
    ['series_id','../source'], ['series_id', revision], ['instrument_id', 'i2_'+'0'.repeat(64)], ['date_count',1], ['observed_at_us',1795670000000000],
    ['legacy',{series_id:'9007199254740993',revision_id:revision}], ['legacy',{series_id:'00000000-0000-4000-8000-000000000002',revision_id:revision}],
    ['query_bounds',{from_us:'0',to_us:'4102444800000000'}], ['capabilities',['bid_ask_quotes']], ['exclusions',[{from_us:'1',to_us:'2'}]],
  ])('rejects malformed/lossy %s', async (key, value) => { await expect(parseDataset({...await fixture(),[key]:value})).rejects.toThrow(); });
  it.each([
    { feed:'agg' }, { time_profile:'fixture-epoch-ms-v1' }, { instrument:{...instrument,symbol:'ETHUSDT',base_currency:'ETH'} },
    { numeric_profile:{id:'decimal38-8-8-v1',price_scale:'9',qty_scale:'8',precision:'38'} },
    { numeric_profile:{id:'decimal38-8-8-v1',price_scale:8,qty_scale:8,precision:38} }, { source_profile:'dukascopy_bi5' },
  ])('rejects substituted identity/profile %j', async change => {
    const f = await fixture(), altered = {...identity,...change};
    await expect(parseDataset({...f,identity:altered,series_id:await digest('s2',altered)})).rejects.toThrow();
  });
  it('keeps unavailable revisions explicit and denies capability inflation', async () => {
    const f = await fixture(), qualification = {data:'unavailable',model:'not_qualified',rights:'research_only',reason:'revision_unavailable'};
    expect((await parseDataset({...f,qualification,capabilities:[]})).available).toBe(false);
    await expect(parseDataset({...f,qualification})).rejects.toThrow();
  });
  it('rejects response revision substitutions, lossy values and preserves the v2 request pin', async () => {
    const wire=await fixture(), s=await parseDataset(wire);
    const response = {data:[bar],meta:{...meta,dataset:wire,config_hash:'a'.repeat(64),quality_summary:{complete:'1'},next_cursor:null}};
    const fetcher=vi.fn(async () => new Response(JSON.stringify(response),{status:200})); vi.stubGlobal('fetch',fetcher);
    expect((await bars(s,bar.start_us,bar.end_us,'1m',new AbortController().signal)).data[0].volume_base).toBe('0.70000000');
    expect(fetcher.mock.calls[0]).toBeDefined();
    const called = (fetcher.mock.calls as unknown as [string][])[0][0];
    expect(called).toContain('/api/v2/datasets/s2_'); expect(called).toContain('revision_id='+revision);
    response.meta.dataset={...wire,legacy:{series_id:s.series_id,revision_id:'00000000-0000-4000-8000-000000000002'}};
    await expect(bars(s,bar.start_us,bar.end_us,'1m',new AbortController().signal)).rejects.toThrow('identity');
    response.meta.dataset=wire; response.data=[{...bar,execution_count:9007199254740993 as unknown as string}];
    await expect(bars(s,bar.start_us,bar.end_us,'1m',new AbortController().signal)).rejects.toThrow();
  });
  it('blocks incompatible paired feeds before a request and preserves standalone identity', async () => {
    const spot=await parseDataset(await fixture());
    const perp={...spot,market:'usd_m_perpetual',feed:'agg'} as Series;
    expect(compatible(spot,perp)).toBe(false);
    const fetcher=vi.fn(); vi.stubGlobal('fetch',fetcher);
    await expect(pairs(spot,perp,bar.start_us,bar.end_us,'1m',new AbortController().signal)).rejects.toThrow('incompatible'); expect(fetcher).not.toHaveBeenCalled();
  });
  it('distinguishes catalog quotes from executions and rejects phantom qualification', async () => {
    const entries=[];
    for (const symbol of ['BTCUSDT','ETHUSDT','SOLUSDT']) for (const market of ['spot','usd_m_perpetual']) {
      const i={...instrument,symbol,market,base_currency:symbol.slice(0,-4),settlement_currency:market==='spot'?null:'USDT'};
      entries.push({instrument_id:await digest('i2',i),instrument:i,event_kinds:['trade','agg_trade'],capabilities:['executed_volume','delta','cvd'],qualification:'type_catalog_only',reason:'not_data_or_model_qualification',from_us:'0',to_us:'4102444800000000'});
    }
    for (const symbol of ['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','USDCHF','NZDUSD']) {
      const i={...instrument,provider:'dukascopy',venue:'otc',asset_class:'forex',market:'forex',symbol,base_currency:symbol.slice(0,3),quote_currency:symbol.slice(3)};
      entries.push({instrument_id:await digest('i2',i),instrument:i,event_kinds:['quote'],capabilities:['bid_ask_quotes'],qualification:'type_catalog_only',reason:'not_data_or_model_qualification',from_us:'0',to_us:'4102444800000000'});
    }
    expect(await parseCatalog({data:entries,meta})).toHaveLength(13);
    entries[6].capabilities=['executed_volume']; await expect(parseCatalog({data:entries,meta})).rejects.toThrow();
  });
});
