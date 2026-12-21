import { afterEach, expect, it, vi } from 'vitest';
import fixture from './nativeBars.fixture.json';
import { parseDataset } from './native';
import { nativeBars, nativeRange, parseNativeBars, type NativeBarQuery } from './nativeBars';

function queryFor(input: { data: { request: typeof fixture.bars.data.request } }): NativeBarQuery {
  const r = input.data.request;
  const tf = r.timeframe_s === '300' ? '5m' : '1m';
  return { start: r.range_start_us, end: r.range_end_us, asOf: r.as_of_us, tf };
}
const ref = fixture.pin.data.pin, query = queryFor(fixture.bars);
afterEach(() => vi.unstubAllGlobals());

it('preserves actual exact native rows, zero-event slots, and CVD segments around both gaps', async () => {
  const expected = await parseDataset(fixture.pin.data.dataset);
  const result = await parseNativeBars(fixture.bars, ref, query, expected);
  expect(result).toEqual(fixture.bars);
  const bars = result.data.bars;
  expect(bars[0]).toMatchObject({ close: '100.00000000', cvd_base: '1.00000000', partial_start: false, execution_count: null });
  expect(bars[1]).toMatchObject({ coverage: 'unknown', close: null, volume_base: null, cvd_base: null });
  expect(bars[2]).toMatchObject({ partial_start: true, segment_start_us: bars[2].start_us });
  expect(bars[2].segment_id).not.toBe(bars[0].segment_id);
  expect(bars[4]).toMatchObject({ coverage: 'excluded', segment_id: null });
  expect(bars[5].segment_id).not.toBe(bars[2].segment_id);
  expect(bars[7]).toMatchObject({ coverage: 'complete', open: null, volume_base: '0.00000000', aggregate_event_count: '0', cvd_base: '2.00000000' });
});

it('binds cutoff and supports a successful empty window and actual unknown observations', async () => {
  const cutoff = await parseNativeBars(fixture.cutoff, ref, queryFor(fixture.cutoff));
  expect(cutoff.data.bars).toHaveLength(4);
  await expect(parseNativeBars(fixture.cutoff, ref, query)).rejects.toThrow('invalid_response');
  expect((await parseNativeBars(fixture.empty, ref, queryFor(fixture.empty))).data.bars).toEqual([]);
  const unknown = await parseNativeBars(fixture.unknown, fixture.unknown.data.dataset, queryFor(fixture.unknown));
  expect(unknown.data.quality.source_admission).toBeNull();
  expect(unknown.data.bars.every(row => row.coverage === 'unknown' && row.volume_base === null)).toBe(true);
});

it('rejects a wrong revision, series, physical binding or profile', async () => {
  await expect(parseNativeBars(fixture.unknown, ref, query)).rejects.toThrow('response_identity_mismatch');
  await expect(parseNativeBars(fixture.bars, { ...ref, series_id: 's2_' + '0'.repeat(64) }, query)).rejects.toThrow('response_identity_mismatch');
  const expected = await parseDataset(fixture.pin.data.dataset);
  await expect(parseNativeBars(fixture.bars, ref, query, { ...expected, manifest_sha256: '0'.repeat(64) })).rejects.toThrow('response_identity_mismatch');
  const wrong = structuredClone(fixture.bars);
  wrong.data.dataset.identity.instrument.symbol = 'ETHUSDT';
  await expect(parseNativeBars(wrong, ref, query)).rejects.toThrow('invalid_response');
});

it.each([
  ['numeric unknown', (v: any) => { v.data.bars[1].volume_base = '0.00000000'; }],
  ['numeric excluded', (v: any) => { v.data.bars[4].cvd_base = '0.00000000'; }],
  ['number in exact field', (v: any) => { v.data.bars[0].close = 100; }],
  ['invalid scale', (v: any) => { v.data.bars[0].close = '100.00'; }],
  ['numeric zero-event OHLC', (v: any) => { v.data.bars[7].open = '100.00000000'; }],
  ['future slot', (v: any) => { v.data.bars[0].algorithm_available_at_us = v.data.bars[1].end_us; }],
  ['missing slot', (v: any) => { v.data.bars.splice(1, 1); }],
  ['oversized response', (v: any) => { v.data.bars = Array(2001).fill(v.data.bars[0]); }],
  ['wrong TF', (v: any) => { v.data.request.timeframe_s = '300'; }],
  ['wrong boundary', (v: any) => { v.data.request.range_end_us = v.data.bars[0].end_us; }],
  ['wrong anchor', (v: any) => { v.data.request.anchor_us = v.data.bars[0].end_us; }],
  ['warmup', (v: any) => { v.data.request.warmup = 'from-anchor'; }],
  ['false restart', (v: any) => { v.data.bars[2].partial_start = false; }],
  ['segment carries across gap', (v: any) => { v.data.bars[2].segment_id = v.data.bars[0].segment_id; }],
  ['extra legacy fields', (v: any) => { v.data.bars[0].e1 = { value: null }; }],
  ['missing admission', (v: any) => { v.data.quality.source_admission = null; }],
  ['foreign admission range', (v: any) => { v.data.quality.source_admission.range.start_us = v.data.bars[1].start_us; }],
  ['invalid admission hash', (v: any) => { v.data.quality.source_admission.quality_sha256 = 'x'; }],
])('rejects %s', async (_, change) => {
  const value = structuredClone(fixture.bars);
  change(value);
  await expect(parseNativeBars(value, ref, query)).rejects.toThrow('invalid_response');
});

it('sends only the pinned route and exact parameters, preserving Retry-After', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: 'capacity_busy' } }),
    { status: 429, headers: { 'Retry-After': '3' } }));
  vi.stubGlobal('fetch', fetch);
  const c = new AbortController();
  await expect(nativeBars(ref, query, c.signal)).rejects.toMatchObject({ status: 429, retryAfter: 3 });
  const [path, options] = fetch.mock.calls[0];
  const url = new URL(path, 'http://local.test');
  expect(url.pathname).toBe(`/api/v2/native/datasets/${ref.series_id}/revisions/${ref.revision_id}/bars`);
  expect(Object.fromEntries(url.searchParams)).toEqual({ from_us: query.start, to_us: query.end, as_of_us: query.asOf, tf: '1m' });
  c.abort();
  expect(options.signal.aborted).toBe(true);
  await expect(nativeBars(ref, query, c.signal)).rejects.toMatchObject({ name: 'AbortError' });
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('discards an old response even if the transport resolves after cancellation', async () => {
  const c = new AbortController();
  let finish!: (response: Response) => void;
  const promise = new Promise<Response>(resolve => { finish = resolve; });
  vi.stubGlobal('fetch', vi.fn().mockReturnValue(promise));
  const response = nativeBars(ref, query, c.signal);
  c.abort();
  finish(new Response(JSON.stringify(fixture.bars)));
  await expect(response).rejects.toMatchObject({ name: 'AbortError' });
});

it('allows 1970–2100 UTC and rejects invalid or oversize windows before HTTP', async () => {
  expect(nativeRange('0', '60000000', '1m')).not.toBeNull();
  expect(nativeRange('4102444740000000', '4102444800000000', '1m')).not.toBeNull();
  expect(nativeRange('0', '120000000000', '1m')).not.toBeNull();
  expect(nativeRange('0', '120000000001', '1m')).toBeNull();
  expect(nativeRange('00', '60000000', '1m')).toBeNull();
  expect(nativeRange('0', '60000000', '1s')).toBeNull();
  // LQA-05: native higher timeframes keep the same 2 000-slot bound.
  for (const [tf, step] of [['1h', 3600000000n], ['4h', 14400000000n], ['1d', 86400000000n]] as const) {
    expect(nativeRange('0', (step * 2000n).toString(), tf)).toEqual({ start: '0', end: (step * 2000n).toString(), tf });
    expect(nativeRange('0', (step * 2000n + 1n).toString(), tf)).toBeNull();
  }
  for (const tf of ['2h', '1w', 'toString', '__proto__']) expect(nativeRange('0', '60000000', tf)).toBeNull();
  expect(nativeRange('4102444740000000', '4102444800000001', '1m')).toBeNull();
  const fetch = vi.fn();
  vi.stubGlobal('fetch', fetch);
  await expect(nativeBars(ref, { ...query, end: query.start }, new AbortController().signal)).rejects.toThrow();
  expect(fetch).not.toHaveBeenCalled();
});
