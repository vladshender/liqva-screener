import { describe, expect, it } from 'vitest';
import { ApiError, errorLabel, revisionRecovery, parseBar, parseBars, type Bar, type Series } from './client';
import { safePlot, segments, seconds, utc } from '../features/markets/plot';

const id = '00000000-0000-4000-8000-000000000001';
export const bar: Bar = {
  start_us: '1794873600000000', end_us: '1794873660000000', anchor_us: '1794873600000000',
  open: '100.00000000', high: '102.00000000', low: '100.00000000', close: '102.00000000',
  buy_base: '0.50000000', sell_base: '0.20000000', volume_base: '0.70000000', delta_base: '0.30000000',
  quote_volume: '71.0000000000000000', delta_percent: '42.857142857143', cvd_base: '0.30000000',
  execution_count: '3', aggregate_event_count: null, segment_id: id, partial_start: false,
  unavailable_reason: null, quality_reasons: [], quality: { coverage: 'complete', lifecycle: 'final', integrity: 'ok', baseline: 'not_enabled' },
  e1: { value: null, reason: 'not_enabled' },
};
const series: Series = { series_id: id, revision_id: id, market: 'spot', feed: 'raw', source_profile: 'synthetic_fixture',
  metadata_version: 'fixture-v1', normalizer_version: 'v1', from_us: bar.start_us, to_us: bar.end_us, available: true,
  validation_methods: ['synthetic-v1'], observed_at_us: '1795670000000000' };
const envelope = (rows: Bar[]) => ({ data: rows, meta: { request_id: id, series_id: id, revision_id: id, config_hash: 'a'.repeat(64), next_cursor: null, truncated: false } });

describe('exact runtime DTO boundary', () => {
  it('retains authoritative decimals and epoch strings', () => {
    expect(parseBar(bar)).toEqual(bar);
    expect(parseBars(envelope([bar]), series, bar.start_us, bar.end_us, '1m').data[0].delta_percent).toBe('42.857142857143');
  });
  it.each([
    { volume_base: 0.7 }, { start_us: 1794873600000000 }, { volume_base: 'NaN' }, { delta_base: '1e-8' },
    { close: '100.000000001' }, { execution_count: 3 }, { partial_start: 'false' }, { segment_id: 'bad' },
    { end_us: bar.start_us }, { e1: { value: false, reason: 'not_enabled' } },
  ])('rejects lossy or malformed fields %j', change => expect(() => parseBar({ ...bar, ...change })).toThrow());
  it('rejects wrong revision and noncontiguous range', () => {
    expect(() => parseBars(envelope([bar]), { ...series, revision_id: id.replace(/1$/, '2') }, bar.start_us, bar.end_us, '1m')).toThrow('identity');
    expect(() => parseBars(envelope([bar, { ...bar, start_us: '1794873720000000', end_us: '1794873780000000' }]), series, bar.start_us, '1794873780000000', '1m')).toThrow();
    expect(() => parseBar({ ...bar, quality: { ...bar.quality, coverage: 'unknown' } })).toThrow();
  });
});
describe('display-only chart adapter', () => {
  it('uses bounded seconds only at plotting boundary', () => {
    expect(seconds(bar.start_us)).toBe(1794873600);
    expect(utc(bar.start_us)).toBe('2026-11-17T00:00:00Z');
    expect(() => seconds('1794873600000001')).toThrow();
  });
  it('rejects coordinates that collapse distinct exact prices', () => {
    const first = { ...bar, close: '100000000000000000000000.00000001' };
    const second = { ...bar, start_us: bar.end_us, close: '100000000000000000000000.00000002' };
    expect(safePlot([first, second])).toBe(false);
    expect(safePlot([bar])).toBe(true);
  });
  it('creates distinct CVD paths at a reset even without a missing display slot', () => {
    const next = { ...bar, start_us: bar.end_us, segment_id: id.replace(/1$/, '2') };
    expect(segments([bar, next])).toHaveLength(2);
    expect(segments([{ ...bar, cvd_base: null, segment_id: null }])).toHaveLength(0);
  });
});

describe('M1 review regressions', () => {
  it('detects open/close collision even with distinct high and low', () => {
    expect(safePlot([{ ...bar, open: '1000000000.00000002', high: '1000000001.00000000',
      low: '999999999.00000000', close: '1000000000.00000001' }])).toBe(false);
    expect(safePlot([{ ...bar, open: '100', high: '100.00000000', low: '100.0', close: '100.00' }])).toBe(true);
  });
  it('directs unavailable revisions to an isolated store and states limitations', () => {
    expect(errorLabel(new ApiError('revision_unavailable', 410))).toBe(revisionRecovery);
    expect(revisionRecovery).toContain('Повторний імпорт у цей store не відновлює');
    expect(revisionRecovery).toContain('окремий новий LIQVA_DATA_ROOT');
    expect(revisionRecovery).toContain('Старі revision IDs та історія не переносяться');
    expect(errorLabel(new ApiError('numeric_out_of_domain', 422))).toContain('числова помилка');
  });
});
