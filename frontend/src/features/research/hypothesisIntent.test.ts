import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/recorded.json';
import { clearHypothesisIntent, discardHypothesisIntent, HYPOTHESIS_INTENT, readHypothesisIntent, saveHypothesisIntent, type HypothesisIntent } from './hypothesisIntent';
import { STUDY_INTENT } from './studyIntent';

function memory(initial: Record<string, string> = {}): Storage {
  const values = new Map(Object.entries(initial));
  return {getItem: key => values.get(key) ?? null, setItem: (key, value) => { values.set(key, value); }, removeItem: key => { values.delete(key); },
    clear: () => values.clear(), key: () => null, get length() { return values.size; }};
}
const intent = {
  version: 'hypothesis-intent-v1', key: '10000000-0000-4000-8000-000000000001', symbol: 'EURUSD', job_id: null,
  body: {...recorded.body, parameters: {rejection_bars: 12, target_bars: 96, swing_left: 2, swing_right: 2, wick_numerator: 1, wick_denominator: 2}},
} as HypothesisIntent;

describe('stored hypothesis request', () => {
  it('survives a reload with the same body and key', () => {
    const storage = memory();
    expect(readHypothesisIntent(storage)).toBeNull();
    saveHypothesisIntent(storage, intent);
    expect(readHypothesisIntent(storage)).toEqual(intent);
    const named = {...intent, job_id: recorded.started.json.data.job_id};
    saveHypothesisIntent(storage, named);
    expect(readHypothesisIntent(storage)).toEqual(named);
  });
  it('keeps a request of any setup, before and without the catalogue', () => {
    const storage = memory(), other = {...intent, body: {...intent.body, setup: 'swing-sweep-reclaim-v1', parameters: {sweep_bars: 288}}};
    saveHypothesisIntent(storage, other);
    expect(readHypothesisIntent(storage)).toEqual(other);
    expect(() => clearHypothesisIntent(storage, intent)).toThrow();
    // A request stored by the previous version of the screen, in its own order of fields.
    const {return_bars, ...rest} = {return_bars: 60, ...intent.body.parameters};
    const raw = JSON.stringify({...intent, body: {...intent.body, parameters: {return_bars, ...rest}}});
    expect(readHypothesisIntent(memory({[HYPOTHESIS_INTENT]: raw}))?.body).toEqual({...intent.body, parameters: {...rest, return_bars}});
  });
  it('keeps a final check with the run it came from, on the whole reserved year only', () => {
    const storage = memory(), year = {start_us: '1767225600000000', end_us: '1798754400000000'}, final_of = '20000000-0000-4000-8000-000000000001';
    const checked = {...intent, body: {...intent.body, ...year, final_of}};
    saveHypothesisIntent(storage, checked);
    expect(readHypothesisIntent(storage)).toEqual(checked);
    expect(() => clearHypothesisIntent(storage, {...checked, body: {...intent.body, ...year}})).toThrow();
    for (const wrong of [{end_us: '1798761600000000'}, {start_us: intent.body.start_us, end_us: intent.body.end_us}, {final_of: 'x'}, {final_of: null}]) {
      const raw = JSON.stringify({...checked, body: {...checked.body, ...wrong}});
      expect(() => readHypothesisIntent(memory({[HYPOTHESIS_INTENT]: raw}))).toThrow();
    }
  });
  it('lives apart from the Study request', () => {
    const storage = memory({[STUDY_INTENT]: 'study'});
    saveHypothesisIntent(storage, intent);
    clearHypothesisIntent(storage, intent);
    expect(HYPOTHESIS_INTENT).not.toBe(STUDY_INTENT);
    expect(storage.getItem(STUDY_INTENT)).toBe('study');
    expect(storage.getItem(HYPOTHESIS_INTENT)).toBeNull();
  });
  it('compares by content, not by field order, and never clears another request', () => {
    const storage = memory();
    saveHypothesisIntent(storage, intent);
    expect(() => clearHypothesisIntent(storage, {...intent, key: '10000000-0000-4000-8000-000000000002'})).toThrow();
    expect(readHypothesisIntent(storage)).toEqual(intent);
    clearHypothesisIntent(storage, Object.fromEntries(Object.entries(intent).reverse()) as HypothesisIntent);
    expect(readHypothesisIntent(storage)).toBeNull();
  });
  it.each(['', '{', '{}', JSON.stringify({...intent, version: 'study-intent-v1'}), JSON.stringify({...intent, key: 'x'}),
    JSON.stringify({...intent, body: {...intent.body, end_us: intent.body.start_us}}), JSON.stringify({...intent, body: {...intent.body, setup: 'X'}}),
    JSON.stringify({...intent, body: {...intent.body, parameters: {target_bars: '96'}}}), JSON.stringify(intent) + ' '.repeat(5000)])('refuses damaged content %#', raw => {
    const storage = memory({[HYPOTHESIS_INTENT]: raw});
    expect(() => readHypothesisIntent(storage)).toThrow();
    discardHypothesisIntent(storage);
    expect(readHypothesisIntent(storage)).toBeNull();
  });
  it('reports a storage that silently drops the request', () => {
    expect(() => saveHypothesisIntent({...memory(), setItem: () => undefined, getItem: () => null} as Storage, intent)).toThrow('hypothesis_intent_not_saved');
  });
});
