import { expect, it } from 'vitest';
import dstRun from './fixtures/fx-study/detail-m1-dst.json';
import m1Outcomes from './fixtures/fx-study/outcomes-m1.json';
import m1Stats from './fixtures/fx-study/statistics-m1.json';
import tickRun from './fixtures/fx-study/detail-ticks.json';
import m1Run from './fixtures/fx-study/detail-m1.json';
import tickCheck from './fixtures/fx-study/preflight-ticks.json';
import refused from './fixtures/fx-study/preflight-refused.json';
import release from './fixtures/fx-study/detail-release.json';
import grid from './fixtures/fx-study/release-grid.json';
import fvg from './fvgStudy.fixture.json';
import { parseOutcomePage, parseStreamedDetail, parseStreamedPreflight, parseStreamedStatistics, streamedBody } from './streamedStudy';
import { parseIntent } from '../features/research/studyIntent';
import { fxEdges, fxReleaseTimes } from './fxGrid';
import { barsGenitive, defaultFxPeriod, excludedBarRanges, fxCoverageText, fxCoveredPercent, fxHorizonInput, windowNoun } from '../features/research/fxPresentation';

it('parses backend FX success/refusal and preserves crypto preflight', () => {
  expect(parseStreamedPreflight(tickCheck)).toEqual(tickCheck.data);
  expect(parseStreamedPreflight(refused)).toEqual(refused.data);
  expect(parseStreamedPreflight(fvg.bullish.preflight)).toEqual(fvg.bullish.preflight.data);
  expect(parseStreamedPreflight(fvg.unavailable)).toEqual(fvg.unavailable.data);
  expect(() => parseStreamedPreflight({...refused, data: {...refused.data, message: 'a'.repeat(513)}})).toThrow();
  for (const counts of [{partial_bars: 121}, {session_bars: 0}, {usable_bars: 121}]) {
    expect(() => parseStreamedPreflight({...tickCheck, data: {...tickCheck.data,
      fx_evidence: {...tickCheck.data.fx_evidence, ...counts}}})).toThrow();
  }
});

it('retains exact pinned inputs and excludes required_features from the FX body', () => {
  const {series_id, revision_id, manifest_sha256, family, start_us, end_us, timeframe_s} = tickCheck.data.fx_evidence;
  const {quality_sha256, protocol_id, input_ref_id, source_record_sha256} = tickCheck.data;
  const ref = {series_id, revision_id, manifest_sha256, series_family: family};
  const body = streamedBody({...fvg.bullish.body, ...ref, start_us, end_us, timeframe_s, controls_us: []});
  expect(body).toMatchObject(ref);
  expect(() => streamedBody({...body, required_features: []})).toThrow();
  const intent = {version:'study-intent-streamed-v1', key:tickRun.data.record.id, job_id:null,
    market:'fx', symbol:'EURUSD', sourceMode:series_id, body:{...body, quality_sha256},
    proof:{protocol_id,input_ref_id,source_record_sha256}};
  expect(JSON.stringify(parseIntent(intent).body)).toBe(JSON.stringify(streamedBody(intent.body)));
  expect(() => parseIntent({...intent, sourceMode: 's2_' + 'a'.repeat(64)})).toThrow();
});

it.each([tickRun, m1Run, dstRun])('decodes generated FX detail and rejects mismatched identity, lag, and evidence', wire => {
  const id = wire.data.record.id;
  const detail = parseStreamedDetail(wire, id);
  expect(detail.fx_evidence).toEqual(wire.data.fx_evidence);
  expect(detail.protocol.series.bars.dataset.instrument).toEqual({symbol:'EURUSD', venue:'otc', market:'forex'});
  expect(() => parseStreamedDetail({...wire, data:{...wire.data, quality_scope:'published-source-complete'}}, id)).toThrow();
  expect(() => parseStreamedDetail({...wire, data:{...wire.data, fx_evidence:null}}, id)).toThrow();
  const changed = structuredClone(wire);
  changed.data.protocol.series.bars.lag_us = '0';
  expect(() => parseStreamedDetail(changed, id)).toThrow();
  changed.data.protocol.series.bars.lag_us = wire.data.protocol.series.bars.lag_us;
  changed.data.fx_evidence.manifest_sha256 = 'b'.repeat(64);
  expect(() => parseStreamedDetail(changed, id)).toThrow();
});

it('reads actual FX statistics and paged observations for a saved run', () => {
  const detail = parseStreamedDetail(m1Run, m1Run.data.record.id);
  expect(parseStreamedStatistics(m1Stats, detail).record.id).toBe(detail.record.id);
  expect(parseOutcomePage(m1Outcomes, detail, null, 5).rows).toHaveLength(5);
});

it('accepts variable FX release and rejects inconsistent versions, schedules and rows', () => {
  const wire = release.detail, id = wire.data.record.id;
  const detail = parseStreamedDetail(wire, id);
  expect(parseStreamedPreflight(release.preflight)).toEqual(release.preflight.data);
  expect(parseOutcomePage(release.outcomes, detail, null, 5).rows).toHaveLength(5);
  const badVersion = structuredClone(wire);
  badVersion.data.fx_evidence.release_policy = 'foreign-v1';
  expect(() => parseStreamedDetail(badVersion, id)).toThrow();
  const badSchedule = structuredClone(wire);
  badSchedule.data.protocol.fx_release_delays = [['0', '120000000']];
  expect(() => parseStreamedDetail(badSchedule, id)).toThrow();
  const badRow = structuredClone(release.outcomes);
  const row = badRow.data.rows.find(item => item.start !== null)!;
  row.start!.available_at_us = String(BigInt(row.start!.available_at_us) + 1n);
  expect(() => parseOutcomePage(badRow, detail, null, 5)).toThrow();
});

it.each(grid)('matches the backend $timeframe-second grid and releases on the $transition transition', v => {
  const edges = fxEdges({start: BigInt(v.start), end: BigInt(v.end)}, v.timeframe);
  expect(edges.map(String)).toEqual(v.edges);
  expect(fxReleaseTimes(edges, '0', v.release_delays.map(([index, delay]) => [index, delay])).map(String)).toEqual(v.releases);
});

it('keeps the crypto zero-lag rule and rejects FX evidence in crypto detail', () => {
  const wire = fvg.bullish.detail;
  const id = wire.data.record.id;
  expect(parseStreamedDetail(wire, id).fx_evidence).toBeNull();
  expect(() => parseStreamedDetail({...wire, data:{...wire.data, fx_evidence:tickRun.data.fx_evidence}}, id)).toThrow();
  expect(() => parseStreamedDetail({...wire, data:{...wire.data, quality_scope:'fx-session-bar-coverage'}}, id)).toThrow();
  const changed = structuredClone(wire);
  changed.data.protocol.series.bars.lag_us = '2460000000';
  expect(() => parseStreamedDetail(changed, id)).toThrow();
});

it('rounds coverage conservatively and inflects bars and windows', () => {
  const detail = parseStreamedDetail(m1Run, m1Run.data.record.id);
  const evidence = {...detail.fx_evidence!, usable_bars:479, session_bars:480, gap_affected_detection_windows:2};
  expect(fxCoveredPercent(evidence)).toBe('99,7');
  expect(fxCoverageText(evidence, true)).toBe('Неповні дані: 1 з 480 барів виключено (0,3%) · 2 вікна виявлення не оцінено');
  expect([1,11,21,480].map(barsGenitive)).toEqual(['бару','барів','бару','барів']);
  expect([1,2,5,11,21].map(windowNoun)).toEqual(['вікно','вікна','вікон','вікон','вікно']);
  expect(['90000000', '1800003600'].map(fxHorizonInput)).toEqual(['1.5 хв','30.00006 хв']);
});

it('coalesces absent bars and displays at most 20 ranges', () => {
  const range = (a: number, b: number) => ({start_us:String(a),end_us:String(b)});
  expect(excludedBarRanges(range(0,10), [{range:range(7,8)}, {range:range(0,1)}, {range:range(8,9)}])).toEqual({
    ranges:[range(1,7),range(9,10)],remaining:0,
  });
  const spans = Array.from({length:22}, (_, i) => ({range:range(i*2,i*2+1)}));
  const excluded = excludedBarRanges(range(0,44), spans);
  expect(excluded.ranges).toHaveLength(20);
  expect(excluded.remaining).toBe(2);
});

it('defaults to four complete UTC weeks and uses all available data for a shorter range', () => {
  const us = (iso: string) => BigInt(Date.parse(iso)) * 1000n;
  const period = {start:us('2025-01-01'), end:us('2025-03-06')};
  expect(defaultFxPeriod(period)).toEqual({start:us('2025-02-03'),end:us('2025-03-03')});
  const short = {...period, start:us('2025-03-01')};
  expect(defaultFxPeriod(short)).toEqual(short);
});
