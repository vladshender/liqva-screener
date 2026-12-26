import { afterEach, describe, expect, it, vi } from 'vitest';
import traded from './fixtures/hypothesis/trades.json';
import recorded from './fixtures/hypothesis/variants.json';
import { parseSetups, UnknownSetup } from './hypotheses';
import { hypothesisVariants, parseComparable, parseVariants } from './hypothesisVariants';

// The answers were recorded from the real API on synthetic data.
const setups = parseSetups(traded.catalogue), id = (n: number) => `00000000-0000-0000-0000-00000000000${n}`;
const pairs = {years: [id(2), id(4)], setups: [id(6), id(7)], bare: [id(2), id(3)]} as Record<string, [string, string]>;
type Json = Record<string, any>;
const changed = (name: 'years' | 'setups' | 'bare', change: (comparison: Json) => void) => {
  const answer: Json = structuredClone(recorded[name]);
  change(answer.data.comparison);
  return () => parseVariants(answer, setups, pairs[name]);
};
afterEach(() => vi.unstubAllGlobals());

describe('two saved runs next to each other', () => {
  it('are read as the server put them, whichever was asked for first', () => {
    const {reason, comparison} = parseVariants(recorded.years, setups, [id(4), id(2)]);
    expect(reason).toBeNull();
    expect(comparison).toMatchObject({verdict: 'no_difference', after: true, unit: 'days', was: {id: id(2)}, became: {id: id(4)},
      difference: {difference_r: '-0.027282565466', was: 590, became: 518}, groups: {common: {trades: 819}, removed: {trades: 283}, added: {trades: 0}}});
    expect(comparison!.changes.map(({field, name, was, became}) => [field, name, was, became])).toEqual([['parameter', 'sweep_bars', 24, 8], ['plan_parameter', 'multiple', 2, 3]]);
  });
  it('are read without an interval, without years and without a spread', () => {
    expect(parseVariants(recorded.setups, setups, pairs.setups).comparison).toMatchObject({verdict: 'not_enough', years: null, groups: {common: {trades: 0, was_mean_r: null}}});
    expect(parseVariants(recorded.bare, setups, pairs.bare).comparison).toMatchObject({verdict: null, after: false, difference: {difference_r: null}, sum_r: {was: '-4.035087719298'}});
  });
  it('may have the same trades', () => {
    const same = changed('bare', c => { c.unchanged = true; c.became.result = c.was.result; c.became.trades.mean_r = c.was.trades.mean_r; c.sum_r.became = c.sum_r.was; c.groups.common.became_mean_r = c.groups.common.was_mean_r; });
    expect(same().comparison).toMatchObject({unchanged: true, verdict: null});
  });
  it('are not compared, with a reason', () => {
    expect(parseVariants(recorded.refused, setups, [id(6), id(2)])).toEqual({reason: 'other_period', comparison: null});
    expect(() => parseVariants({...recorded.refused, data: {reason: null, comparison: null}}, setups, [id(6), id(2)])).toThrow('invalid_response');
  });
  it.each<[string, () => unknown]>([
    ['a verdict its interval does not give', changed('years', c => { c.verdict = 'better'; })],
    ['a verdict without a spread', changed('bare', c => { c.verdict = 'no_difference'; })],
    ['the two runs in the other order', changed('years', c => { [c.was, c.became] = [c.became, c.was]; })],
    ['a difference of other means', changed('years', c => { c.difference.difference_r = '0.027282565466'; })],
    ['a trade that is in no group', changed('years', c => { c.groups.removed.trades -= 1; })],
    ['a year that is missing', changed('years', c => { c.years.rows.pop(); })],
    ['years counted wrong', changed('years', c => { c.years.better = 0; })],
    ['no years for runs on years', changed('years', c => { c.years = null; })],
    ['another result of the later run', changed('years', c => { c.became.result = c.was.result; })],
    ['another interval of the later run alone', changed('years', c => { c.became_interval = 'above_zero'; })],
    ['runs on two instruments', changed('years', c => { c.was.symbol = 'GBPUSD'; })],
    ['nothing changed', changed('years', c => { c.changes = []; })],
    ['a change to the same value', changed('years', c => { c.changes[0].became = 24; })],
    ['another setup among the attempts', changed('years', c => { c.tried[0].setup = 'swing-sweep-reclaim-v1'; })],
    ['one more field', changed('years', c => { c.winner = 'became'; })],
    ['the same trades that are not the same', changed('years', c => { c.unchanged = true; })],
    ['the same trades with another mean', changed('bare', c => { c.unchanged = true; })],
    ['no word about the same trades', changed('years', c => { delete c.unchanged; })],
    ['another run than was asked for', () => parseVariants(recorded.years, setups, [id(4), id(3)])],
  ])('are refused with %s', (_name, read) => expect(read).toThrow('invalid_response'));
  it('say which setup the catalogue does not have', () => {
    expect(() => parseVariants(recorded.setups, setups.filter(s => !s.id.startsWith('fvg')), pairs.setups)).toThrow(UnknownSetup);
  });
  it('are asked for by known ids only', async () => {
    const fetch = vi.fn(async (_url: string) => Response.json(recorded.years)), signal = new AbortController().signal;
    vi.stubGlobal('fetch', fetch);
    await expect(hypothesisVariants(setups, id(4), id(2), signal)).resolves.toMatchObject({reason: null});
    expect(fetch.mock.calls[0][0]).toBe(`/api/v2/research/hypotheses/history/${id(4)}/comparison/${id(2)}`);
    await expect(hypothesisVariants(setups, id(4), '../jobs', signal)).rejects.toThrow('invalid_response');
    expect(fetch).toHaveBeenCalledOnce();
  });
});

describe('the runs to compare with', () => {
  it('keep the order of the server', () => {
    expect(parseComparable(recorded.listed, setups, id(2)).runs.map(run => run.id)).toEqual([id(4), id(3), id(5)]);
  });
  it.each<[string, (data: Json) => void]>([
    ['the run itself', data => { data.runs[0].id = id(2); }], ['a run twice', data => { data.runs[1] = data.runs[0]; }],
    ['runs next to a reason', data => { data.reason = 'final'; }], ['a run without a plan', data => { data.runs[0] = traded.history.data.runs[2]; }],
  ])('are refused with %s', (_name, change) => {
    const answer = structuredClone(recorded.listed);
    change(answer.data);
    expect(() => parseComparable(answer, setups, id(2))).toThrow('invalid_response');
  });
});
