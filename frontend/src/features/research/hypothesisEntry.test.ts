import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/conditions.json';
import traded from '../../api/fixtures/hypothesis/trades.json';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { parseFxSeries } from '../../api/fxSeries';
import { hypothesisBody, parseCatalogue, parseHypothesisDetail, parseRow, type EntryHours, type HypothesisBody } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import { parseVariants } from '../../api/hypothesisVariants';
import { gateSteps, hoursHint, hoursProblem, hoursText, noTradesText, randomText, rulesFacts, rulesShort, rulesText, wayText } from './hypothesisEntry';
import { fieldsFrom, hypothesisRequest, newFields, sameRules, usualHours, type HypothesisFields } from './hypothesisForm';
import { answers, reasonText } from './hypothesisTradesText';
import { changeText } from './hypothesisVariantsText';

const plain = (text: string | null) => text?.replace(/\u00a0/g, ' ') ?? null;
const {setups, conditions} = parseCatalogue(traded.catalogue);
const ruled = parseHypothesisDetail(recorded.ruled, setups), none = parseHypothesisDetail(recorded.none, setups);
const london: EntryHours = {city: 'london', start: '08:00', end: '17:00'}, night: EntryHours = {city: 'new_york', start: '19:00', end: '03:00'};
const wire = (value: typeof ruled): HypothesisBody => {
  const {parameters: _, ...rest} = value.request;
  return hypothesisBody({...rest, setup: value.setup.id, parameters: {}});
};
const copy = <T,>(value: T, change: (copy: any) => void): T => { const next = structuredClone(value); change(next); return next; };

describe('the answers of the server', () => {
  it('have the rules, no groups and the candles of a required layer', () => {
    expect(ruled.request).toMatchObject({hours: london, context_required: true});
    expect([ruled.context, ruled.tradesContext]).toEqual([null, null]);
    expect(ruled.requiredContext).toMatchObject({both: null, layers: [{timeframe_s: 14400, condition: 'trend', bars: 20}]});
    expect(none.requiredContext!.layers).toHaveLength(2);
    expect(recorded.history.data.runs.map(row => parseRow(setups)(row).overview!.hours?.city)).toEqual(['new_york', 'london', undefined]);
  });
  it('are refused when the rules and the numbers disagree', () => {
    const wrong = (change: (data: any) => void) => () => parseHypothesisDetail(copy(recorded.ruled, value => change(value.data)), setups);
    expect(wrong(() => {})).not.toThrow();
    // Groups where the layers do not divide, layers that divide without groups, and rules without what they need.
    for (const change of [(d: any) => { d.context.both = {}; }, (d: any) => { d.context.layers[0].groups = {}; }, (d: any) => { delete d.request.context_required; },
      (d: any) => { delete d.request.context; }, (d: any) => { d.request.context_required = false; }, (d: any) => { d.request.hours.city = 'tokyo'; },
      (d: any) => { d.request.hours.end = '08:00'; }, (d: any) => { d.request.hours.end = '24:00'; }, (d: any) => { delete d.request.plan; }]) expect(wrong(change)).toThrow();
  });
});

describe('the form', () => {
  const [series] = catalog.data.series.map(parseFxSeries), setup = setups.find(s => s.id === ruled.setup.id)!, period = {start: 1_735_689_600_000_000n, end: 1_738_368_000_000_000n};
  const body = (change: Partial<HypothesisFields>) => hypothesisRequest({...newFields(setups), setup: setup.id, plan: setup.plans[1].id, ...change}, setup, series, period, undefined, conditions);
  const layers = [{timeframe_s: 14400 as const, condition: 'trend', bars: null}];
  it('sends nothing new until the user asks for it', () => {
    expect(Object.keys(body({})!)).not.toEqual(expect.arrayContaining(['hours']));
    expect(body({layers})).not.toHaveProperty('context_required');
    expect(body({required: true})).not.toHaveProperty('context_required');
    expect(body({plan: null, hours: {...usualHours, city: 'london'}, layers, required: true})).not.toHaveProperty('hours');
  });
  it('sends the hours of a city and the required layer, and shows them again', () => {
    const asked = body({hours: {...usualHours, city: 'london'}, layers, required: true})!;
    expect(asked).toMatchObject({hours: london, context_required: true});
    expect(fieldsFrom(asked, setups)).toMatchObject({hours: london, required: true});
    expect(fieldsFrom(body({})!, setups)).toMatchObject({hours: usualHours, required: false});
  });
  it('names a wrong window and never sends it', () => {
    const of = (start: string, end: string, entry = 300) => hoursProblem({city: 'london', start, end}, entry);
    expect([of('08:00', '17:00'), of('23:00', '01:00'), of('08:00', '08:05'), of('23:58', '00:03')]).toEqual([null, null, null, null]);
    for (const wrong of ['', '8:00', '24:00', '08:60', '0800']) expect(of(wrong, '17:00')).toEqual({field: 'start', text: 'Введіть час від 00:00 до 23:59, наприклад 08:00.'});
    expect(of('08:00', '08:00')).toEqual({field: 'end', text: 'Початок і кінець мають відрізнятися.'});
    expect(of('08:00', '08:14', 900)).toEqual({field: 'end', text: 'Вікно не може бути коротшим за свічку входу, 15 хв.'});
    expect(body({hours: {city: 'london', start: '08:00', end: '08:04'}})).toBeNull();
    // Without a city the times do not matter.
    expect(body({hours: {city: null, start: '', end: ''}})).not.toBeNull();
  });
  it('a final check keeps the rules', () => {
    const own = wire(ruled);
    expect(sameRules(own, ruled)).toBe(true);
    const {hours: _, ...allDay} = own, {context_required: __, ...divided} = own;
    for (const other of [allDay, divided, {...own, hours: {...london, end: '16:00'}}]) expect(sameRules(other, ruled)).toBe(false);
  });
});

describe('the rules in words', () => {
  it('name the window and the condition', () => {
    expect([hoursText(london), hoursText(night), hoursText({...night, end: '00:00'})]).toEqual(['08:00–17:00, час Лондона', '19:00–03:00 наступного дня, час Нью-Йорка', '19:00–00:00, час Нью-Йорка']);
    expect(rulesText(ruled.request, conditions)).toBe('Години входу: 08:00–17:00, час Лондона · Умова входу: 4 год: рух у бік входу');
    expect(rulesText({context: ruled.request.context}, conditions)).toBe('+ 4 год: рух у бік входу');
    expect(rulesShort(ruled.request, conditions)).toBe('вхід 08:00–17:00, час Лондона · умова входу: 4 год: рух у бік входу');
    expect(rulesText({}, conditions)).toBeNull();
    expect(rulesFacts(ruled.request, conditions).map(([name]) => name)).toEqual(['Години входу', 'Старший таймфрейм: 4 год', 'Старший таймфрейм']);
    expect(hoursHint({...usualHours, city: 'london'})).toBe('Це місцевий час Лондона: літній час ураховується сам.');
    expect(hoursHint(night)).toContain('наступного дня');
    expect(randomText({})).toBe('Випадковий вхід — інша свічка тієї самої години UTC, той самий бік, план і відстані до стопа й цілі, спред її власної хвилини.');
    expect(randomText(ruled.request)).toMatch(/тієї самої години за часом Лондона, .*години входу і старший таймфрейм\.$/);
  });
  it('lead from the entries to the trades and lose none', () => {
    const value = ruled.trades!, steps = gateSteps(value);
    expect(plain(wayText(value))).toBe('Входів 414 → поза годинами 262 → умову не виконано 72 → умова невідома 0 → немає угоди за планом 13 → угод 67');
    expect(steps.map(([, n]) => n)).toEqual([152, 80]);
    expect(wayText(parseHypothesisDetail(traded.one, setups).trades!)).toBeNull();
    expect(reasonText(ruled.setup, ruled.request.plan!, 'outside_hours')).toBe('поза годинами входу');
  });
  it('say why there are no trades', () => {
    const value = none.trades!, told = (no_trade: Record<string, number>) => noTradesText({...value, entries: 5, trades: 0, no_trade} as Trades);
    expect(answers(value)).toBe('Угод немає: частину входів не пропустили умови, решта не стали угодами за планом.');
    expect(told({outside_hours: 5, spread: 0})).toBe('Угод немає: години входу не пропустили жодного входу.');
    expect(told({condition_not_met: 4, condition_unknown: 1, spread: 0})).toBe('Угод немає: умова старшого таймфрейму не пропустила жодного входу.');
    expect(told({outside_hours: 3, condition_not_met: 2, condition_unknown: 0})).toBe('Угод немає: години входу й умова старшого таймфрейму не пропустили жодного входу.');
    expect([told({spread: 5}), told({outside_hours: 0, spread: 5})]).toEqual([null, null]);
  });
  it('name what differs between two runs', () => {
    const {was, became} = recorded.comparison.data.comparison, parse = (value: unknown) => parseVariants(value, setups, [was.id, became.id]).comparison!, value = parse(recorded.comparison);
    expect(value.changes.map(change => changeText(change, setups, value.was, value.became, conditions))).toEqual([
      ['Години входу', 'Весь день', '08:00–17:00, час Лондона'], ['Старший таймфрейм як умова входу', 'не обов’язковий', '4 год: рух у бік входу, 20 св.']]);
    for (const change of [(c: any) => { c.changes[0].became = null; }, (c: any) => { c.changes[1].became = []; }, (c: any) => { c.changes[0].name = 'city'; }])
      expect(() => parse(copy(recorded.comparison, next => change(next.data.comparison)))).toThrow();
  });
});
