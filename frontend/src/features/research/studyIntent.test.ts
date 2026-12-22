import { describe, expect, it } from 'vitest';
import qualified from '../../api/qualifiedStudy.fixture.json';
import fvg from '../../api/fvgStudy.fixture.json';
import tickCheck from '../../api/fixtures/fx-study/preflight-ticks.json';
import { clearIntent, readIntent, saveIntent, STUDY_INTENT, type StudyIntent } from './studyIntent';

const key = '10000000-0000-4000-8000-000000000001';
const jobId = '10000000-0000-4000-8000-000000000002';
function memoryStorage() {
  let raw: string | null = null;
  return {
    getItem: (name: string) => name === STUDY_INTENT ? raw : null,
    setItem: (name: string, value: string) => { if (name === STUDY_INTENT) raw = value; },
    removeItem: (name: string) => { if (name === STUDY_INTENT) raw = null; },
  } as Storage;
}

const rules = {swing: qualified.frozen_body, fvg: fvg.bullish.body};
const extras = {
  plain: {},
  path: {path: {upper_bps: '150', lower_bps: '100'}},
  baseline: {baseline: true as const},
};
// The same construction order as StudySetup.start(): `version` first, form fields before the proof.
function launched(market: 'fx' | 'crypto', rule: keyof typeof rules, extra: keyof typeof extras): StudyIntent {
  const {series_id, revision_id, manifest_sha256, family, start_us, end_us, timeframe_s} = tickCheck.data.fx_evidence;
  const {quality_sha256, protocol_id, input_ref_id} = tickCheck.data;
  const {quality_sha256: _, ...base} = {quality_sha256: '', ...rules[rule]};
  const body = {...base, controls_us: [], ...extras[extra], quality_sha256};
  const version = 'study-intent-streamed-v1' as const;
  return (market === 'fx' ? {
    version, body: {...body, series_id, revision_id, manifest_sha256, start_us, end_us, timeframe_s, series_family: family},
    key, job_id: null, market, symbol: 'EURUSD', sourceMode: 'auto', proof: {protocol_id, input_ref_id, source_record_sha256: null},
  } : {
    version, body, key, job_id: null, proof: {protocol_id, input_ref_id, source_record_sha256: 'b'.repeat(64)},
  }) as StudyIntent;
}
const cases = (['fx', 'crypto'] as const).flatMap(market => (['swing', 'fvg'] as const).flatMap(rule =>
  (['plain', 'path', 'baseline'] as const).map(extra => [market, rule, extra] as const)));

describe('leaving a finished launch', () => {
  it.each(cases)('clears the %s %s %s launch with the very object that was saved', (market, rule, extra) => {
    const storage = memoryStorage();
    const accepted = {...launched(market, rule, extra), job_id: jobId};
    saveIntent(storage, accepted);
    clearIntent(storage, accepted);
    expect(readIntent(storage)).toBeNull();
  });

  it.each(cases)('keeps a %s %s %s launch that changed in storage', (market, rule, extra) => {
    const accepted = {...launched(market, rule, extra), job_id: jobId};
    const changes: StudyIntent[] = [
      {...accepted, key: '10000000-0000-4000-8000-000000000003'},
      {...accepted, job_id: '10000000-0000-4000-8000-000000000004'},
      {...accepted, job_id: null},
      {...accepted, body: {...accepted.body, max_delay_us: '1'}} as StudyIntent,
    ];
    for (const changed of changes) {
      const storage = memoryStorage();
      saveIntent(storage, changed);
      expect(() => clearIntent(storage, accepted)).toThrow('intent_changed');
      expect(() => clearIntent(storage, null)).toThrow('intent_changed');
      expect(readIntent(storage)).toEqual(changed);
    }
  });

  it('does nothing when no launch was saved and refuses a launch missing from storage', () => {
    const storage = memoryStorage();
    clearIntent(storage, null);
    expect(() => clearIntent(storage, launched('fx', 'fvg', 'plain'))).toThrow('intent_changed');
  });
});
