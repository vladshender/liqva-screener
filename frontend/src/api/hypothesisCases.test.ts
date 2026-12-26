import { afterEach, describe, expect, it, vi } from 'vitest';
import recorded from './fixtures/hypothesis/cases.json';
import { hypothesisCases, parseHypothesisCases, type CaseFilter } from './hypothesisCases';

// The answers were recorded from the real API on synthetic data.
const run = '00000001-0000-4000-8000-000000000000', every: CaseFilter = {group: null, step: null, reason: null, year: null};
const {first, second, targets, no_entry, no_trade, entered} = recorded;
const changed = (data: object) => ({...first, data: {...first.data, ...data}});
const [one, ...others] = first.data.rows, row = (changes: object) => changed({rows: [{...one, ...changes}, ...others]});
afterEach(() => { vi.unstubAllGlobals(); });

describe('the cases of a run', () => {
  it('are read as they were written', () => {
    expect(parseHypothesisCases(first, every).rows).toEqual(first.data.rows);
    expect(parseHypothesisCases(second, {...every, group: 'trade'}).next_cursor).toBeNull();
    expect(parseHypothesisCases(targets, {...every, group: 'trade', reason: 'target', year: 2025}).total).toBe(3);
    expect(parseHypothesisCases(no_entry, {group: 'no_entry', step: 'confirmed', reason: 'merged', year: 2024}).rows[0].merged_into).not.toBeNull();
    expect(parseHypothesisCases(no_trade, {...every, group: 'no_trade', reason: 'spread', year: 2024}).rows[0].trade).toBeNull();
    expect(parseHypothesisCases(entered, {...every, group: 'entered', reason: 'expired', year: 2025}).after_spread).toBeNull();
  });
  it.each<[string, unknown]>([
    ['another total', changed({total: 60})], ['a lost row', changed({rows: others})], ['no next page', changed({next_cursor: null})],
    ['another order', changed({rows: [...others, one]})], ['a group the run has not', changed({groups: ['no_trade', 'no_entry']})],
    ['a plan without its kind of result', changed({after_spread: null})], ['one more field', changed({mean_r: '0'})],
    ['a repeated count', changed({counts: [...first.data.counts, first.data.counts[0]]})],
    ['a row of another group', row({group: 'no_trade'})], ['a trade without a result', row({trade: null})], ['an ending that is not of its trade', row({reason: 'time'})],
    ['a listed winner without a level', row({merged_into: {listed: true, level: null, zone: null}})], ['a level of an unknown winner', row({merged_into: {listed: false, level: '1.1', zone: null}})],
    ['a time without the clock of the server', row({at: {us: one.at.us, server: '2024'}})], ['a price that is not a number', row({level: 'NaN'})],
  ])('are not shown with %s', (_name, value) => {
    expect(() => parseHypothesisCases(value, every)).toThrow('invalid_response');
  });
  it('are not shown when they answer another question', () => {
    expect(() => parseHypothesisCases(first, {...every, group: 'no_trade'})).toThrow('invalid_response');
    expect(() => parseHypothesisCases(targets, {...every, group: 'trade'})).toThrow('invalid_response');
  });
  it('in the order of the result have the unknown ones last', () => {
    const asked = {...every, group: 'trade' as const, order: 'worst' as const}, r = (row: typeof one) => Number(row.trade!.net!.r);
    const told = (rows: unknown[]) => ({...first, data: {...first.data, rows}}), sorted = [...first.data.rows].sort((a, b) => r(a) - r(b));
    const unknown = {...sorted[0], reason: 'unknown', trade: {...sorted[0].trade!, net: {...sorted[0].trade!.net!, end: 'unknown', r: null, price: null}}};
    expect(parseHypothesisCases(told(sorted), asked).rows).toEqual(sorted);
    expect(parseHypothesisCases(told([...sorted.slice(1), unknown]), asked).rows).toHaveLength(sorted.length);
    expect(parseHypothesisCases(told([...sorted].reverse()), {...asked, order: 'best'}).rows).toHaveLength(sorted.length);
    for (const [rows, order] of [[sorted, 'best'], [[...sorted].reverse(), 'worst'], [[unknown, ...sorted.slice(1)], 'worst'], [[unknown, ...sorted.slice(1).reverse()], 'best'], [first.data.rows, 'worst']] as const)
      expect(() => parseHypothesisCases(told(rows as unknown[]), {...asked, order})).toThrow('invalid_response');
  });
  it('are asked only by what was chosen', async () => {
    const fetch = vi.fn(async (_url: string, _init: RequestInit) => Response.json(first)), {signal} = new AbortController();
    vi.stubGlobal('fetch', fetch);
    await hypothesisCases(run, every, null, signal);
    await hypothesisCases(run, {...every, group: 'trade'}, 'a:b', signal);
    await hypothesisCases(run, {...every, group: 'trade', order: null}, null, signal);
    expect(fetch.mock.calls.map(([url]) => url.slice(url.indexOf('/cases')))).toEqual(['/cases', '/cases?group=trade&cursor=a%3Ab', '/cases?group=trade']);
    await expect(hypothesisCases('../jobs', every, null, signal)).rejects.toThrow('invalid_response');
  });
});
