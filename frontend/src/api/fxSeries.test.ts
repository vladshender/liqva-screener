import { describe, expect, it } from 'vitest';
import catalog from './fixtures/fx-study/catalog.json';
import { autoSource, contiguous, M1, parseFxSeries, seriesBounds, TICKS } from './fxSeries';
import { fxEdges } from './fxGrid';

const [ticks, m1] = catalog.data.series.map(parseFxSeries);
const period = seriesBounds(ticks);
const minute = 60_000_000n;
const select = (series: typeof ticks[], range = period) => autoSource(series, 'EURUSD', range);

describe('FX catalog and source selection', () => {
  it('parses actual synthetic tick and M1 catalog responses', () => {
    expect(ticks.series_family).toBe(TICKS);
    expect(m1.series_family).toBe(M1);
  });

  it.each([
    {...ticks, series_family: 'unknown'}, {...ticks, extra: true}, {...ticks, series_id: 's2_123'},
    {...ticks, revision_id: 'latest'}, {...ticks, manifest_sha256: 'a'},
    {...ticks, profile: {...ticks.profile, symbol: 'eurusd'}},
    {...ticks, profile: {...ticks.profile, server: ''}},
    {...ticks, coverage: {...ticks.coverage, loaded_minutes: '121'}},
    {...ticks, coverage: {...ticks.coverage, loaded_minutes: 120}},
    {...ticks, coverage: {...ticks.coverage, start_us: ticks.coverage.end_us}},
    {...ticks, volume_unavailable_reason: null},
  ])('rejects malformed catalog entries', value => {
    expect(() => parseFxSeries(value)).toThrow('invalid_response');
  });

  it('prefers covering ticks and falls back to a covering M1 even with an internal gap', () => {
    const gappedM1 = {...m1, coverage: {...m1.coverage, loaded_minutes: '119'}};
    expect(select([m1, ticks]).source).toBe(ticks);
    expect(select([gappedM1]).source).toBe(gappedM1);
    expect(select([], period).source).toBeNull();
    expect(select([ticks, m1], {...period, end: period.end + 1n}).source).toBeNull();
  });

  it('reports partial and internally gapped ticks without merging series', () => {
    const partial = {...ticks, coverage: {...ticks.coverage, start_us: String(period.start + minute), loaded_minutes: '119'}};
    const gapped = {...ticks, coverage: {...ticks.coverage, loaded_minutes: '119'}};
    expect(contiguous(partial)).toBe(true);
    expect(contiguous(gapped)).toBe(false);
    for (const entry of [partial, gapped]) {
      expect(select([entry, m1])).toEqual({source:m1, m1, partial:entry, partialTicks:true});
    }
  });

  it('uses the first series ID in either family independent of order and previous calls', () => {
    const firstTicks = {...ticks, series_id: 's2_' + '0'.repeat(64), profile: {...ticks.profile, server: 'Synthetic A'}};
    const firstM1 = {...m1, series_id: 's2_' + '1'.repeat(64), profile: {...m1.profile, server: 'Synthetic B'}};
    expect(select([ticks, m1, firstTicks, firstM1]).source).toBe(firstTicks);
    expect(select([m1, firstM1]).source).toBe(firstM1);
    expect(select([firstM1, firstTicks, m1, ticks]).source).toBe(firstTicks);
    expect(select([firstM1, m1]).source).toBe(firstM1);
  });
});

it('uses the New York FX day across the DST transition', () => {
  const us = (iso: string) => BigInt(Date.parse(iso)) * 1000n;
  const start = us('2025-03-08T22:00Z'), end = us('2025-03-10T21:00Z');
  const rollover = us('2025-03-09T21:00Z');
  expect(fxEdges({start, end}, '86400')).toEqual([start, rollover, end]);
  expect(fxEdges({start, end}, '14400').slice(5, 8)).toEqual([
    us('2025-03-09T18:00Z'), rollover, us('2025-03-10T01:00Z'),
  ]);
});
