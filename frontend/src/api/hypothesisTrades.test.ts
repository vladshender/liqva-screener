import { describe, expect, it } from 'vitest';
import recorded from './fixtures/hypothesis/trades.json';
import saved from './fixtures/hypothesis/setups.json';
import * as api from './hypotheses';

// Every answer was recorded from the real API on synthetic data; tests change one thing at a time.
const {setups} = api.parseCatalogue(recorded.catalogue), copy = <T>(value: T): T => structuredClone(value);
type Node = Record<string, any>;
const spoiled = (answer: unknown, change: (data: Node) => void) => { const next = copy(answer) as {data: Node}; change(next.data); return next; };
const read = (answer: unknown) => api.parseHypothesisDetail(answer, setups);

describe('plans in the catalogue', () => {
  it('belong to the setups that offer them', () => {
    const [old,, fvg, sweep] = setups;
    expect(old.plans).toEqual([]);
    expect(fvg.plans.map(p => p.id)).toEqual(['nearest-swing-v1', 'risk-multiple-v1', 'setup-swing-v1']);
    expect(sweep.formation?.name).toBe('Зняття ліквідності');
    expect(sweep.known).toHaveLength(3);
  });
  it('a catalogue without them is read as before', () => {
    expect(api.parseSetups(saved.setups).every(s => !s.plans.length && s.formation === null)).toBe(true);
  });
  it.each([
    ['an unknown plan', (d: Node) => { d.setups[2].plans.push('other-v1'); }], ['a plan twice', (d: Node) => { d.plans.push(d.plans[0]); }],
    ['a name with a number it does not have', (d: Node) => { d.plans[1].short = 'ціль {size}R'; }],
    ['a place of the target with a number it does not have', (d: Node) => { d.plans[1].target_short = '{size}'; }],
    ['words for only some of the numbers', (d: Node) => { d.plans[1].parameters[0].words.pop(); }],
    ['a usual value beyond the limits', (d: Node) => { d.plans[1].parameters[0].default = 11; }],
  ])('refuses %s', (_, change) => { expect(() => api.parseCatalogue(spoiled(recorded.catalogue, change))).toThrow('invalid_response'); });
});

describe('a run with a plan', () => {
  it('is read with its trades and without the old comparison', () => {
    const one = read(recorded.one), {trades} = recorded.one.data;
    expect(one.request.plan).toEqual({id: 'risk-multiple-v1', parameters: {multiple: 3}});
    expect([one.comparison, one.context]).toEqual([null, null]);
    expect(one.trades?.net?.mean_r).toBe(trades.net.mean_r);
    expect(one.trades?.net?.against.difference_r).toBe(trades.net.against_random.difference_r);
    expect(one.trades?.net?.units).toBe(trades.net.days);
    expect(one.tradesContext?.layers.map(l => l.groups.match.trades)).toEqual(recorded.one.data.context.layers.map(l => l.groups.match.trades));
    const years = read(recorded.years);
    expect(years.years?.map(y => y.trades?.trades)).toEqual(recorded.years.data.years.map(y => y.trades.trades));
    // The same setup without a plan stays as it was.
    const old = read(recorded.old);
    expect([old.trades, old.request.plan]).toEqual([null, undefined]);
    expect(old.comparison?.compared).toBe(recorded.old.data.comparison.compared);
  });
  it('has a reserve and two numbers of random entries only by the current rules', () => {
    const current = (d: Node) => [d.trades, ...d.years.map((y: Node) => y.trades)].forEach((t: Node) => {
      const {mean_ci_low_r} = t.net;
      Object.assign(t, {random_per_trade: 1000, random_at_least: 100});
      t.net.reserve = {pips: '0.5', mean_ci_low_r};
    });
    const old = read(recorded.years).trades!, now = read(spoiled(recorded.years, current)).trades!;
    expect([old.random_per_trade, old.random_at_least, old.net!.reserve]).toEqual([100, 100, null]);
    expect([now.random_per_trade, now.random_at_least, now.net!.reserve]).toEqual([1000, 100, {pips: '0.5', mean_ci_low_r: old.net!.mean_ci_low_r}]);
    for (const spoil of [(t: Node) => { delete t.net.reserve; }, (t: Node) => { delete t.random_at_least; }, (t: Node) => { t.random_at_least = 1001; },
      (t: Node) => { t.net.reserve.mean_ci_low_r = t.net.mean_ci_low_r === null ? '0.100000000000' : null; }, (t: Node) => { t.net.reserve.more = 1; }])
      expect(() => read(spoiled(recorded.years, d => { current(d); spoil(d.trades); }))).toThrow('invalid_response');
  });
  it('may have no spread, and then nothing after it', () => {
    const bare = (t: Node) => { t.net = null; t.net_reason = 'no_spread'; };
    const value = read(spoiled(recorded.years, d => { bare(d.trades); d.trades.years_without_spread = [2024]; bare(d.years[1].trades); }));
    expect(value.trades).toMatchObject({net: null, yearsWithoutSpread: [2024]});
    expect(value.years?.[0].trades?.net).not.toBeNull();
  });
  it('may have a plan the catalogue has no more', () => {
    const value = read(spoiled(recorded.one, d => { d.request.plan = {id: 'gone-v1', parameters: {size: 4}}; }));
    expect(value.request.plan).toEqual({id: 'gone-v1', parameters: {size: 4}});
  });
  it.each<[string, (data: Node) => void]>([
    ['no trades', d => { delete d.trades; }], ['both ways of counting', d => { d.comparison = recorded.old.data.comparison; }],
    ['trades without a plan', d => { delete d.request.plan; }], ['a number of the plan beyond its limits', d => { d.request.plan.parameters.multiple = 11; }],
    ['a lost entry', d => { d.trades.entries--; }], ['a lost reason', d => { d.trades.no_trade.spread--; }], ['a lost end', d => { d.trades.net.ends.stop--; }],
    ['a share of another number', d => { d.trades.gross.profitable.denominator++; }], ['a mean of nothing', d => { d.trades.net.mean_r = null; }],
    ['a rounded number', d => { d.trades.net.mean_r = '-0.43'; }], ['a number that is not text', d => { d.trades.net.mean_r = -0.43; }],
    ['an interval the wrong way round', d => { const n = d.trades.net; [n.mean_ci_low_r, n.mean_ci_high_r] = [n.mean_ci_high_r, n.mean_ci_low_r]; }],
    ['half of an interval', d => { d.trades.net.against_random.difference_ci_low_r = null; }],
    ['no result after the spread and no reason', d => { d.trades.net = null; }], ['a lost quarter', d => { d.trades.gross.quarters.pop(); }],
    ['weeks where days are named', d => { d.trades.interval_unit = 'weeks'; }], ['a group with another entry', d => { d.context.layers[0].groups.match.trades++; }],
    ['an unknown field', d => { d.trades.net.swap = 0; }],
  ])('refuses %s', (_, change) => { expect(() => read(spoiled(recorded.one, change))).toThrow(); });
  it('refuses years that do not add up', () => {
    for (const change of [(d: Node) => { d.years.pop(); }, (d: Node) => { delete d.years[0].trades; },
      (d: Node) => { const g = d.years[0].trades.gross; g.ends.stop--; g.ends.target++; }]) expect(() => read(spoiled(recorded.years, change))).toThrow();
  });
});

describe('history and requests', () => {
  const page = (change = (_: Node) => {}) => api.parseHypothesisHistory(spoiled(recorded.history, change), setups, null).runs;
  it('keeps runs of both kinds side by side', () => {
    const [years, one, old] = page().map(row => row.overview);
    expect(years).toMatchObject({plan: {id: 'setup-swing-v1', parameters: {}}, reached: null, trades: {trades: 232, after_spread: true}});
    expect(one?.plan?.parameters).toEqual({multiple: 3});
    expect([old?.plan, old?.trades]).toEqual([undefined, undefined]);
    expect(old?.comparison?.compared).toBe(76);
  });
  it.each<[string, (row: Node) => void]>([
    ['trades without a plan', r => { delete r.plan; }], ['a plan without trades', r => { delete r.trades; }], ['a share of targets', r => { r.reached = 3; }],
    ['a difference without a spread', r => { r.trades.after_spread = false; }],
  ])('refuses a row with %s', (_, change) => { expect(() => page(d => change(d.runs[1]))).toThrow('invalid_response'); });
  it('a request names its plan in one order', () => {
    const {parameters: _, ...body} = recorded.one.data.request;
    const plan = api.hypothesisBody({...body, parameters: {}, plan: {parameters: {b: 2, a: 1}, id: 'two-v1'}});
    expect(JSON.stringify(plan.plan)).toBe('{"id":"two-v1","parameters":{"a":1,"b":2}}');
    for (const wrong of [{id: 'two-v1'}, {id: 'two', parameters: {}}, {id: 'two-v1', parameters: {a: 1.5}}, {id: 'two-v1', parameters: {}, more: 1}])
      expect(() => api.hypothesisBody({...body, parameters: {}, plan: wrong})).toThrow();
  });
});
