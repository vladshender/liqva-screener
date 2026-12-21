import { afterEach, describe, expect, it, vi } from 'vitest';
import fixture from './research.fixture.json';
// Actual secured backend child/history capture, main@08e6ff2, FSR-01 audit.
import perp from './researchPerp.fixture.json';
import { parseAvailability, parseHistory, parseResult, parseStudyOutcome, parseStudyPath, parseStudyProtocol, researchHistory, researchResult } from './research';
import { settleRead } from '../features/research/read';
import { utc } from '../features/research/presentation';

const id = fixture.child.data.record.id;
describe('research source time-profile matrix', () => {
  it.each([fixture.child, perp])('accepts actual synthetic Spot/Perp capture %# without timestamp conversion', wire => {
    const result = parseResult(wire, wire.data.record.id);
    expect(result.output.protocol.series.bars.dataset.identity_json).toBe(wire.data.output.protocol.series.bars.dataset.identity_json);
    expect(result.output.outcomes[0].event_time_us).toBe(wire.data.output.outcomes[0].event_time_us);
  });
  it.each([
    ['spot', 'synthetic_fixture', 'fixture-epoch-us-v1', true],
    ['usd_m_perpetual', 'synthetic_fixture', 'fixture-epoch-ms-v1', true],
    ['spot', 'vision_archive', 'binance-spot-date-unit-v1', true],
    ['usd_m_perpetual', 'vision_archive', 'binance-perp-epoch-ms-v1', true],
    ['spot', 'synthetic_fixture', 'fixture-epoch-ms-v1', false],
    ['usd_m_perpetual', 'synthetic_fixture', 'fixture-epoch-us-v1', false],
    ['spot', 'vision_archive', 'binance-perp-epoch-ms-v1', false],
    ['usd_m_perpetual', 'vision_archive', 'binance-spot-date-unit-v1', false],
    ['spot', 'synthetic_fixture', 'unknown-v1', false],
    ['usd_m_perpetual', 'synthetic_fixture', null, false],
    ['usd_m_perpetual', 'vision_archive', 'fixture-epoch-ms-v1', false],
    ['spot', 'synthetic_fixture', 'binance-spot-date-unit-v1', false],
  ])('validates %s/%s/%s', (market, source, profile, accepted) => {
    // Coherent mirrored protocol change ensures negatives exercise identity validation,
    // rather than merely failing the existing manifest/output equality guard.
    const wire = structuredClone(market === 'spot' ? fixture.child : perp);
    for (const protocol of [wire.data.output.protocol, wire.data.manifest.protocol]) {
      const identity = JSON.parse(protocol.series.bars.dataset.identity_json);
      identity.source_profile = source; identity.time_profile = profile;
      protocol.series.bars.dataset.identity_json = JSON.stringify(identity);
      if (source === 'vision_archive') protocol.series.bars.dataset.revision_id = '00000000-0000-4000-8000-000000000001';
    }
    wire.data.manifest.provenance.synthetic = source === 'synthetic_fixture';
    if (accepted) expect(() => parseResult(wire, wire.data.record.id)).not.toThrow();
    else expect(() => parseResult(wire, wire.data.record.id)).toThrow('invalid_response');
  });
});
describe('actual isolated backend research wire fixture', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('accepts both retained history versions and rejects an unsupported version', () => {
    const v2 = structuredClone(fixture.child);
    v2.data.manifest.format = 'completed-study-history-v2';
    const legacy = parseResult(fixture.child, id);
    const current = parseResult(v2, id);
    expect(current.manifest.format).toBe('completed-study-history-v2');
    expect(current.output).toEqual(legacy.output);
    v2.data.manifest.format = 'completed-study-history-v3';
    expect(() => parseResult(v2, id)).toThrow('invalid_response');
  });
  it('reads immutable identity, exact zero and censored null without conflation', () => {
    const r = parseResult(fixture.child, id);
    expect(r.output.summaries[0].mean_return).toBe('0.000000000000');
    expect(r.output.summaries[0].anchors).toBe('2');
    expect(r.output.outcomes.find(o => o.reason === 'missing_end')?.return_ratio).toBeNull();
    expect(r.output.outcomes.find(o => o.return_ratio === '0.000000000000')?.reason).toBeNull();
    expect(r.manifest.parent_run_id).toBe(fixture.parent.data.record.id);
    expect(parseAvailability(fixture.availability).reason).toBe('native_store_unconfigured');
    expect(utc('1735689840000007')).toBe('2025-01-01T00:04:00.000007Z');
  });
  it.each([
    (r: any) => {r.data.output.outcomes[0].cohort = 'trade';},
    (r: any) => {r.data.output.outcomes[0].return_ratio = 0;},
    (r: any) => {r.data.output.outcomes[0].return_ratio = 'NaN';},
    (r: any) => {r.data.output.outcomes[0].return_ratio = '1e-12';},
    (r: any) => {r.data.output.outcomes[0].start.price = '-1';},
    (r: any) => {r.data.output.outcomes[0].start.price = '1.123456789';},
    (r: any) => {r.data.output.outcomes[0].start.price = '1'.repeat(38) + '.1';},
    (r: any) => {r.data.output.outcomes[0].reason = 'unknown';},
    (r: any) => {r.data.output.outcomes[0].available_at_us = '9007199254740993';},
    (r: any) => {r.data.output.summaries[0].anchors = '2';},
    (r: any) => {r.data.output.summaries[0].eligible = 1.5;},
    (r: any) => {r.data.output.summaries[0].mean_return = null;},
    (r: any) => {r.data.output.summaries[0].censored_reasons = {unexpected: 1};},
    (r: any) => {r.data.manifest.run_id = fixture.parent.data.record.id;},
    (r: any) => {r.data.manifest.result_id = 'study-result_' + '0'.repeat(64);},
    (r: any) => {r.data.manifest.output_sha256 = '0'.repeat(64);},
    (r: any) => {r.data.manifest.protocol.horizons_us = ['1'];},
    (r: any) => {r.data.output.summaries.pop();},
    (r: any) => {r.data.output.outcomes = Array(2049).fill(r.data.output.outcomes[0]);},
    (r: any) => {r.data.output.outcomes[0].input_refs = Array(258).fill({});},
    (r: any) => {r.data.manifest.provenance.synthetic = 'true';},
    (r: any) => {r.data.manifest.provenance.synthetic = false;},
    (r: any) => {r.data.manifest.provenance.dependency_lock_sha256 = '0'.repeat(64);},
    (r: any) => {r.meta.truncated = true;},
    (r: any) => {delete r.data.record.parent_id;},
  ])('rejects malformed wire shape, enums, exact values, identities and caps %#', change => {
    const bad = structuredClone(fixture.child); change(bad);
    expect(() => parseResult(bad, id)).toThrow('invalid_response');
  });
  it('keeps actual availability states distinct and fails closed on invented readiness', () => {
    const unknown = structuredClone(fixture.availability); unknown.data.reason = 'native_coverage_unknown';
    expect(parseAvailability(unknown).reason).toBe('native_coverage_unknown');
    expect(() => parseAvailability({...unknown, data: {...unknown.data, available: true}})).toThrow('invalid_response');
  });
  it('uses stable UUID keysets with null initial cursor and no invented next/total DTO', () => {
    const rows = parseHistory(fixture.history, null, 2);
    expect(rows.map(r => r.id)).toEqual(fixture.history.data.map(r => r.id));
    expect(parseHistory({...fixture.history, data: []}, rows[1].id)).toEqual([]);
    expect(() => parseHistory(fixture.history, rows[0].id)).toThrow('invalid_response');
    expect(() => parseHistory(fixture.history, null, 1)).toThrow('invalid_response');
    expect(() => parseHistory({...fixture.history, data: {items: [], next_after: null}})).toThrow('invalid_response');
    expect(() => parseHistory({...fixture.history, data: [...fixture.history.data].reverse()})).toThrow('invalid_response');
    expect(() => parseHistory(fixture.history, '')).toThrow('invalid_response');
    expect(() => parseResult(fixture.child, fixture.parent.data.record.id)).toThrow('invalid_response');
  });
  it('uses shared session transport, bounded query and AbortSignal; invalid ID never fetches', async () => {
    const fetch = vi.fn().mockResolvedValue({ok: true, json: async () => fixture.history}); vi.stubGlobal('fetch', fetch);
    const c = new AbortController(); await researchHistory(null, c.signal);
    const [url, init] = fetch.mock.calls[0]; expect(url).toBe('/api/v2/research/history?limit=25');
    expect(init.credentials).toBe('same-origin'); expect(init.method).toBe('GET');
    c.abort(); expect(init.signal.aborted).toBe(true);
    await expect(researchResult('../../secret')).rejects.toThrow('invalid_response'); expect(fetch).toHaveBeenCalledTimes(1);
  });
  it.each(['resolve', 'reject'])('ignores late %s after selection/navigation/session abort', async mode => {
    let finish!: (v?: any) => void;
    const deferred = new Promise<string>((resolve, reject) => {finish = mode === 'resolve' ? resolve : reject;});
    const old = new AbortController(), accepted = vi.fn(), failed = vi.fn();
    const pending = settleRead(() => deferred, old.signal, accepted, failed);
    old.abort(); await settleRead(async () => 'current', new AbortController().signal, accepted, failed);
    finish(mode === 'resolve' ? 'obsolete' : Error('old failure')); await pending;
    expect(accepted.mock.calls).toEqual([['current']]); expect(failed).not.toHaveBeenCalled();
  });
});

describe('E3-pre path outcomes (opt-in)', () => {
  const outcome = () => structuredClone(fixture.child.data.output.outcomes.find(o => o.reason === null)!) as Record<string, unknown>;
  const path = {mfe_ratio: '0.050000000000', mae_ratio: '-0.010000000000', touch: 'upper', touch_available_at_us: '1', reason: null};
  it('keeps legacy rows unchanged and accepts a consistent path', () => {
    expect(parseStudyOutcome(outcome())).not.toHaveProperty('path');
    expect(parseStudyOutcome({...outcome(), path}).path).toEqual(path);
    expect(parseStudyPath({...path, touch: 'none', touch_available_at_us: null}).touch).toBe('none');
    expect(parseStudyPath({mfe_ratio: null, mae_ratio: null, touch: null, touch_available_at_us: null, reason: 'outcome_unavailable'}).reason)
      .toBe('outcome_unavailable');
  });
  it.each([
    {mfe_ratio: '-0.010000000000'}, {mae_ratio: '0.010000000000'}, {touch: 'sideways'},
    {touch: 'none'}, {touch_available_at_us: null}, {reason: 'outcome_unavailable'}, {extra: 1},
  ])('rejects inconsistent path %o', change => {
    expect(() => parseStudyOutcome({...outcome(), path: {...path, ...change}})).toThrow();
  });
  it('validates protocol barriers only when present', () => {
    const protocol = structuredClone(fixture.child.data.output.protocol) as Record<string, unknown>;
    const parse = (v: unknown) => parseStudyProtocol(x => x, x => x as {timeframe_s: string}, v);
    expect(parse(protocol)).not.toHaveProperty('path_barriers');
    expect(parse({...protocol, path_barriers: {upper_bps: '500', lower_bps: null}}).path_barriers).toEqual({upper_bps: '500', lower_bps: null});
    for (const bad of [{upper_bps: '0', lower_bps: null}, {upper_bps: null, lower_bps: '10000'}, {upper_bps: 5, lower_bps: null}, {}])
      expect(() => parse({...protocol, path_barriers: bad})).toThrow();
  });
});
