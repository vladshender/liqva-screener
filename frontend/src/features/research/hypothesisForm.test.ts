import { describe, expect, it } from 'vitest';
import { autoSource, M1, parseFxSeries, TICKS, type FxSeries } from '../../api/fxSeries';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import saved from '../../api/fixtures/hypothesis/setups.json';
import final from '../../api/fixtures/hypothesis/final.json';
import several from '../../api/fixtures/hypothesis/years.json';
import longLife from '../../api/fixtures/hypothesis/long-life.json';
import calendar from '../../api/fixtures/hypothesis/calendar.json';
import { FIRST_SETUP, hypothesisBody, parseFinalCheck, parseHypothesisDetail, parseSetups, zonesOf, type EntryTimeframe, type SeriesYears, type Setup, type ZoneTimeframe } from '../../api/hypotheses';
import { changedParameters, chosenYears, defaultHypothesisPeriod, emptyFields, entryFor, fieldsFrom, hypothesisPeriodProblems, hypothesisRequest, isWindow, parameterFields,
  parameterProblem, parameterValue, quoted, resolvedParameters, sameRules, ticksWithGaps, minuteYears, newFields, offeredSetups, openYears, pairFor, yearBase, yearSource, yearSources, yearsPeriod,
  timeframeLabel, yearsProblem, type HypothesisFields } from './hypothesisForm';

const plain = (text: string) => text.replace(/\u00a0/g, ' ');
const setups = parseSetups(saved.setups), [fvg, sweep] = setups;
const fieldOf = (setup: Setup, key: string) => parameterFields(setup).find(field => field.key === key)!;
const us = (date: string) => BigInt(Date.parse(date.length === 10 ? date + 'T00:00:00Z' : date + ':00Z')) * 1000n;
const series = catalog.data.series.map(parseFxSeries);
const [ticks, m1] = [TICKS, M1].map(family => series.find(s => s.series_family === family)!);
const over = (item: FxSeries, start: string, end: string): FxSeries => {
  const minutes = String((us(end) - us(start)) / 60_000_000n);
  return {...item, coverage: {start_us: String(us(start)), end_us: String(us(end)), loaded_minutes: minutes, observed_minutes: minutes}};
};
const dates = (options: FxSeries[]) => {
  const period = defaultHypothesisPeriod(options);
  return period && [period.start, period.end].map(value => new Date(Number(value / 1000n)).toISOString().slice(0, 16));
};
const year = {start: us('2025-01-01'), end: us('2026-01-01')};
const on = <Z extends ZoneTimeframe>(zone_tf_s: Z, observation_tf_s: EntryTimeframe = 300) => ({zone_tf_s, observation_tf_s});

describe('default period: the last calendar year with data, 2025 at the latest', () => {
  it('uses minute bars alone', () => {
    expect(dates([over(m1, '2020-01-01', '2026-01-01T10:30')])).toEqual(['2025-01-01T00:00', '2025-12-31T22:00']);
  });
  it.each([['yearly files of three years', '2022-12-31T22:05', '2025-12-31T22:00', '2025-01-01', '2025-12-31T22:00'],
    ['only a past year', '2022-12-31T22:05', '2024-12-31T22:00', '2024-01-01', '2024-12-31T22:00'],
    ['an hour of the next year', '2023-01-01', '2025-01-01T01:00', '2024-01-01', '2024-12-31T22:00'],
    ['the whole reserved year', '2023-01-01', '2026-12-31T22:00', '2025-01-01', '2025-12-31T22:00'],
    ['a year not finished yet', '2023-01-01', '2025-06-15T10:35', '2025-01-01', '2025-06-15T00:00']])(
    'ends where the market closes for the New Year: %s', (_name, from, to, start, end) => {
      expect(dates([over(m1, from, to)])).toEqual([start + 'T00:00', end]);
    });
  it('offers nothing when only the reserved year is loaded', () => {
    expect(defaultHypothesisPeriod([over(m1, '2026-01-01', '2026-12-31T22:00')])).toBeNull();
  });
  it('prefers the longest period of one series over shorter ticks', () => {
    const options = [over(ticks, '2025-06-01', '2026-02-01'), over(m1, '2024-01-01', '2026-01-01')];
    expect(dates(options)).toEqual(['2025-01-01T00:00', '2025-12-31T22:00']);
    expect(autoSource(options, m1.profile.symbol, year).source?.series_family).toBe(M1);
  });
  it('takes the later year when the series end in different ones', () => {
    // A leap year is a day longer, and still the earlier one.
    for (const options of [[over(ticks, '2023-01-01', '2026-01-01'), over(m1, '2023-01-01', '2025-01-01')],
      [over(ticks, '2023-01-01', '2025-01-01'), over(m1, '2023-01-01', '2026-01-01')]]) {
      expect(dates(options)).toEqual(['2025-01-01T00:00', '2025-12-31T22:00']);
    }
  });
  it('does not merge the bounds of two series', () => {
    expect(dates([over(ticks, '2025-07-01', '2026-01-01'), over(m1, '2025-01-01', '2025-07-02')])).toEqual(['2025-07-01T00:00', '2025-12-31T22:00']);
  });
  it('starts from the first full day when there is less than a year', () => {
    expect(dates([over(m1, '2025-10-05T21:05', '2026-01-10T03:00')])).toEqual(['2025-10-06T00:00', '2025-12-31T22:00']);
  });
  it('stays inside the calendar year when the data end in February', () => {
    expect(dates([over(m1, '2020-01-01', '2024-02-29')])).toEqual(['2024-01-01T00:00', '2024-02-29T00:00']);
    expect(dates([over(m1, '2020-01-01', '2025-02-28')])).toEqual(['2025-01-01T00:00', '2025-02-28T00:00']);
  });
  it('falls back to whole hours below one day and to nothing without data', () => {
    expect(dates([over(m1, '2025-03-10T04:05', '2025-03-10T09:35')])).toEqual(['2025-03-10T05:00', '2025-03-10T09:00']);
    expect(defaultHypothesisPeriod([])).toBeNull();
  });
});

describe('ticks loaded with gaps', () => {
  const whole = over(ticks, '2025-01-01', '2026-01-01');
  const gapped = {...whole, coverage: {...whole.coverage, loaded_minutes: '500000', observed_minutes: '370000'}};
  it('are offered only when they cover the period', () => {
    expect(autoSource([gapped], ticks.profile.symbol, year).source).toBeNull();
    expect(ticksWithGaps([gapped], year)).toBe(gapped);
    expect(ticksWithGaps([gapped], {...year, start: year.start - 60_000_000n})).toBeNull();
    expect(ticksWithGaps([whole], year)).toBeNull();
    expect(ticksWithGaps([{...over(m1, '2025-01-01', '2026-01-01'), coverage: gapped.coverage}], year)).toBeNull();
  });
});

describe('period checks before any request', () => {
  const bounds = {start: us('2024-01-01'), end: us('2025-11-01T10:35')}, loaded = {start: us('2024-01-01'), end: us('2027-01-01')};
  const problems = (start: string, end: string, zone: ZoneTimeframe = 300, entry: EntryTimeframe = 300) =>
    hypothesisPeriodProblems({start: us(start), end: us(end)}, on(zone, entry), bounds, 'GBPUSD').map(({field, text}) => [field, text]);
  it('names the wrong field', () => {
    expect(problems('2025-01-01', '2025-11-01')).toEqual([]);
    expect(problems('2025-01-01', '2025-01-01')).toEqual([['end', 'Кінець періоду має бути пізніше за початок.']]);
    expect(problems('2024-10-01', '2025-10-01T00:05')).toEqual([['end', 'Свій період може тривати щонайбільше один рік.']]);
    expect(problems('2024-02-29', '2025-02-28')).toEqual([]);
    expect(problems('2024-02-29', '2025-03-01')).toHaveLength(1);
    expect(problems('2025-01-01T10:03', '2025-02-01T10:05')).toEqual([['start', 'Час має ділитися на 5 хв, наприклад 10:05.']]);
    expect(problems('2025-01-01T10:05', '2025-02-01T10:05', 3600)).toEqual([
      ['start', 'Для таймфрейму 1 год вкажіть цілу годину, наприклад 10:00.'], ['end', 'Для таймфрейму 1 год вкажіть цілу годину, наприклад 10:00.']]);
    expect(problems('2025-06-01', '2025-12-01')).toEqual([['end', 'Дані GBPUSD закінчуються 01.11.2025. Виберіть кінець не пізніше 01.11.2025, 10:35 (UTC).']]);
    expect(problems('2023-12-31', '2024-06-01')).toEqual([['start', 'Дані GBPUSD починаються 01.01.2024. Виберіть початок не раніше 01.01.2024, 00:00 (UTC).']]);
  });
  it('asks for whole entry candles, and for whole hours from the setup of one hour', () => {
    expect(problems('2025-01-01T10:01', '2025-02-01T10:07', 60, 60)).toEqual([]);
    expect(problems('2025-01-01T10:05', '2025-02-01', 900, 300)).toEqual([]);
    expect(problems('2025-01-01T10:05', '2025-02-01', 900, 900)).toEqual([['start', 'Час має ділитися на 15 хв, наприклад 10:15.']]);
    expect(problems('2025-01-01T10:15', '2025-02-01', 14400, 900)).toEqual([['start', 'Для таймфрейму 4 год вкажіть цілу годину, наприклад 10:00.']]);
    expect(problems('2025-01-01T09:00', '2025-02-01', 28800, 3600)).toEqual([]);
  });
  it('offers fixes that satisfy the zone timeframe', () => {
    const [outside] = hypothesisPeriodProblems({start: us('2025-06-01'), end: us('2025-12-01')}, on(3600), bounds, 'GBPUSD');
    expect(outside.fix?.end).toBe(us('2025-11-01T10:00'));
    const [long] = hypothesisPeriodProblems({start: us('2024-02-29'), end: us('2025-06-01')}, on(300), bounds, 'GBPUSD');
    expect(long.fix).toEqual({label: 'Скоротити до року', end: us('2025-02-28')});
  });
  it.each([300, 3600] as const)('keeps 2026 closed whatever data are loaded, zone %i', zone => {
    const check = (start: string, end: string, data = loaded) => hypothesisPeriodProblems({start: us(start), end: us(end)}, on(zone), data, 'GBPUSD');
    expect(check('2025-01-01', '2026-01-01')).toEqual([]);
    const label = 'Поставити 31.12.2025', end = us('2025-12-31T22:00'), start = us('2025-01-01');
    for (const data of [loaded, bounds]) for (const [from, to, fix] of [['2025-02-01', '2026-01-01T00:05', {label, end}], ['2025-02-01', '2026-06-01', {label, end}],
      ['2026-01-01', '2026-12-31T22:00', {label, end, start}], ['2025-12-31T22:00', '2026-01-02', {label, end, start}]] as const) {
      expect(check(from, to, data)).toEqual([{field: 'end', title: 'Період зачіпає 2026 рік',
        text: '2026 рік відкладено для фінальної перевірки. Виберіть кінець не пізніше 31.12.2025.', fix}]);
      const fixed = {start: 'start' in fix ? fix.start : us(from), end: fix.end};
      expect(hypothesisPeriodProblems(fixed, on(zone), loaded, 'GBPUSD')).toEqual([]);
    }
  });
});

describe('parameters', () => {
  it('come from the catalogue, two halves of a share as one field', () => {
    expect(parameterFields(fvg).map(f => [f.key, f.label])).toEqual([['return_bars', 'Чекати повернення'], ['rejection_bars', 'Чекати відбиття'],
      ['wick_numerator', 'Тінь'], ['target_bars', 'Чекати цілі'], ['swing_left', 'Swing: свічок до'], ['swing_right', 'Swing: свічок після']]);
    expect(parameterFields(sweep).filter(isWindow).map(f => f.key)).toEqual(['sweep_bars', 'reclaim_bars', 'target_bars']);
  });
  it.each([[fvg, 'return_bars', '1', '20000', '0', '20001'], [fvg, 'rejection_bars', '1', '20000', '', '1.5'], [fvg, 'target_bars', '1', '20000', '-1', 'abc'],
    [fvg, 'swing_left', '1', '32', '0', '33'], [fvg, 'swing_right', '1', '32', '2 2', '33'], [fvg, 'wick_numerator', '0/1', '1/1', '3/2', '1/1001'],
    [sweep, 'sweep_bars', '1', '20000', '0', '20001'], [sweep, 'reclaim_bars', '1', '20000', '0', '20001']] as const)(
    '%# accepts its limits only: %s', (setup, key, low, high, below, above) => {
      const field = fieldOf(setup, key);
      expect([low, high].map(value => parameterProblem(field, value, on(300)))).toEqual([null, null]);
      for (const value of [below, above]) expect(plain(parameterProblem(field, value, on(300))!))
        .toMatch(/^Введіть (ціле число від 1 до (20 000|32)\.|частку від 0\/1 до 1\/1, наприклад 1\/2\.)$/);
    });
  it('have the usual values of each pair from the catalogue', () => {
    const shown = (setup: Setup, zone: ZoneTimeframe, entry: EntryTimeframe) => parameterFields(setup).filter(isWindow).map(field => parameterValue({...on(zone, entry), parameters: {}}, field));
    expect(shown(fvg, 14400, 900)).toEqual(['384', '12', '96']);
    expect(shown(sweep, 14400, 900)).toEqual(['384', '16', '96']);
    expect(shown(sweep, 60, 60)).toEqual(['288', '3', '96']);
    expect(changedParameters(sweep, on(14400, 900), {sweep_bars: 384, reclaim_bars: null, target_bars: 96, swing_left: 2, swing_right: 2})).toBeNull();
    expect(changedParameters(sweep, on(14400, 900), {sweep_bars: 288, reclaim_bars: null, target_bars: 96, swing_left: 2, swing_right: 2})).toBe('Чекати зняття 288');
  });
  it('an entry is lowered only when the setup became shorter', () => {
    expect([[14400, 900], [900, 900], [300, 900], [60, 3600], [60, 60], [900, 3600]].map(([zone, entry]) => entryFor(fvg, zone as ZoneTimeframe, entry as EntryTimeframe)))
      .toEqual([900, 900, 300, 60, 60, 900]);
    expect(([60, 300, 900, 3600, 14400, 28800] as const).map(timeframeLabel)).toEqual(['1 хв', '5 хв', '15 хв', '1 год', '4 год', '8 год']);
  });
  it('names wrong fields in one line', () => expect(quoted(['Від', 'Чекати цілі', 'Тінь'])).toBe('«Від», «Чекати цілі», «Тінь»'));
  it.each(['1', '1/0', '1/2/3', '/2', '0,5'])('rejects the shadow share %s', value => expect(parameterProblem(fieldOf(fvg, 'wick_numerator'), value, on(300))).not.toBeNull());
  const usual = {return_bars: null, rejection_bars: 12, target_bars: 96, swing_left: 2, swing_right: 2, wick_numerator: 1, wick_denominator: 2};
  it.each<[string, 300 | 3600, Partial<Record<keyof typeof usual, number | null>>, string | null]>([
    ['nothing', 300, {}, null], ['the usual return of 5 minutes', 300, {return_bars: 48}, null], ['the usual return of an hour', 3600, {return_bars: 288}, null],
    ['the return of the other timeframe', 3600, {return_bars: 48}, 'Чекати повернення 48'], ['the same return for five minutes', 300, {return_bars: 288}, 'Чекати повернення 288'],
    ['an equal shadow', 300, {wick_numerator: 2, wick_denominator: 4}, null], ['two parameters', 300, {target_bars: 48, swing_left: 3}, 'Чекати цілі 48 · Swing: свічок до 3'],
    ['the rest', 300, {return_bars: 2880, rejection_bars: 6, wick_numerator: 0}, 'Чекати повернення 2 880 · Чекати відбиття 6 · Тінь 0/2'],
  ])('names what was changed: %s', (_name, zone, changes, text) => {
    const value = changedParameters(fvg, on(zone), {...usual, ...changes});
    expect(value && plain(value)).toBe(text);
  });
});

describe('final check', () => {
  const origin = final.available.data.request.final_of, request = parseFinalCheck(final.available, origin).request!, value = parseHypothesisDetail(final.origin, setups);
  it('keeps the rules of its first run, with the values the server chooses', () => {
    expect(sameRules(request, value)).toBe(true);
    expect(resolvedParameters(sweep, request)).toEqual(value.spec.parameters);
    expect(sameRules({...request, revision_id: '10000000-0000-4000-8000-000000000001'}, value)).toBe(true);
    expect(sameRules({...request, parameters: {...request.parameters, reclaim_bars: 3}}, value)).toBe(true);
  });
  it.each([{direction: 'short' as const}, {zone_tf_s: 3600 as const}, {series_id: 's2_' + 'a'.repeat(64)}, {series_family: TICKS as typeof TICKS}, {setup: undefined},
    {parameters: {...request.parameters, reclaim_bars: 4}}, {parameters: {...request.parameters, target_bars: 95}}, {parameters: {...request.parameters, wick: 1}}])(
    'notices another rule %#', change => expect(sameRules({...request, ...change}, value)).toBe(false));
});

describe('request from the form', () => {
  const build = (setup: Setup, fields: Partial<HypothesisFields> = {}) => hypothesisRequest({...emptyFields, setup: setup.id, ...fields}, setup, m1, year);
  const {series_family, series_id, revision_id, manifest_sha256} = m1;
  const common = {series_family, series_id, revision_id, manifest_sha256, start_us: String(year.start), end_us: String(year.end), direction: 'long',
    zone_tf_s: 300, observation_tf_s: 300};
  const shared = {swing_left: 2, swing_right: 2, target_bars: 96};
  it('has the exact body of both setups; the first one is not named', () => {
    expect(build(fvg)).toStrictEqual({...common, parameters: {rejection_bars: 12, ...shared, wick_numerator: 1, wick_denominator: 2}});
    expect(build(sweep, {zone_tf_s: 3600, direction: 'short'})).toStrictEqual({...common, zone_tf_s: 3600, direction: 'short', setup: 'swing-sweep-reclaim-v1',
      parameters: {sweep_bars: 288, ...shared}});
    for (const setup of setups) expect(hypothesisBody(build(setup))).toEqual(build(setup));
  });
  it('names both timeframes and leaves to the server what it always chose itself', () => {
    const body = build(sweep, on(14400, 900))!;
    expect(body).toMatchObject({...on(14400, 900), parameters: {sweep_bars: 384, ...shared}});
    expect(body.parameters).not.toHaveProperty('reclaim_bars');
    expect(fieldsFrom(body, setups)).toMatchObject({...on(14400, 900), parameters: {}});
    expect(hypothesisRequest(fieldsFrom(body, setups), sweep, m1, year)).toEqual(body);
  });
  it.each([[fvg, 'return_bars', '48', '288'], [sweep, 'reclaim_bars', '3', '12']] as const)(
    'sends a value that depends on the timeframe only after it was changed: %#', (setup, key, five, hour) => {
      const field = fieldOf(setup, key);
      expect(parameterValue({...emptyFields, zone_tf_s: 300}, field)).toBe(five);
      expect(parameterValue({...emptyFields, zone_tf_s: 3600}, field)).toBe(hour);
      for (const zone of [300, 3600] as const) {
        expect(build(setup, {zone_tf_s: zone})!.parameters).not.toHaveProperty(key);
        expect(build(setup, {zone_tf_s: zone, parameters: {[key]: '60'}})!.parameters[key]).toBe(60);
        expect(build(setup, {zone_tf_s: zone, parameters: {[key]: five}})!.parameters[key]).toBe(Number(five));
      }
    });
  it('does not exist while a parameter is wrong', () => {
    for (const [key, value] of [['return_bars', ''], ['rejection_bars', '0'], ['target_bars', '20001'], ['swing_left', '33'], ['swing_right', 'x'], ['wick_numerator', '2/1']]) {
      expect(build(fvg, {parameters: {[key]: value}})).toBeNull();
    }
  });
  it('returns to the same request from a stored one', () => {
    for (const [setup, fields] of [[fvg, {}], [fvg, {parameters: {return_bars: '48', wick_numerator: '0/1'}, zone_tf_s: 3600}], [fvg, {parameters: {wick_numerator: '2/4'}}],
      [sweep, {}], [sweep, {parameters: {reclaim_bars: '12', sweep_bars: '100'}}]] as [Setup, Partial<HypothesisFields>][]) {
      const body = build(setup, fields)!, restored = fieldsFrom(body, setups);
      expect(restored.parameters).toEqual(fields.parameters ?? {});
      expect(hypothesisRequest(restored, setup, m1, year)).toEqual(body);
    }
  });
  it('keeps the name of a setup the catalogue no longer has', () => {
    expect(fieldsFrom({...build(sweep)!, setup: 'old-idea-v1'}, setups)).toMatchObject({setup: 'old-idea-v1', parameters: {}});
    expect(emptyFields.setup).toBe(FIRST_SETUP);
  });
  it('works for a setup that only the catalogue knows, both halves of a share left to the server', () => {
    const [first, ...rest] = fvg.parameters, by = {...first.default, 300: {...first.default[300], 300: 1}, 3600: {...first.default[3600], 300: 2}};
    const third: Setup = {...fvg, id: 'third-v1', parameters: [{...first, name: 'x_bars', label: 'X'}, ...rest.map(p => p.name === 'wick_numerator' ? {...p, default: by} : p)]};
    expect(build(third)!.parameters).not.toHaveProperty('x_bars');
    expect(build(third)!.parameters).not.toHaveProperty('wick_numerator');
    expect(parameterValue({...emptyFields, zone_tf_s: 3600}, fieldOf(third, 'wick_numerator'))).toBe('2/2');
    expect(build(third, {parameters: {x_bars: '7'}})).toMatchObject({setup: 'third-v1', parameters: {x_bars: 7, target_bars: 96}});
  });
});

describe('years to choose from', () => {
  const list = (item: FxSeries, from: number, to: number, partial: number[] = []): SeriesYears => ({series_id: item.series_id, revision_id: item.revision_id,
    years: Array.from({length: to - from + 1}, (_, i) => ({year: from + i, whole: !partial.includes(from + i), reserved: from + i >= 2026}))});
  const other = {...m1, series_id: 's2_' + 'd'.repeat(64)}, options = [ticks, m1, other];
  const range = (from: number, to: number) => Array.from({length: to - from + 1}, (_, i) => from + i);
  it('come from one series and are never put together', () => {
    const sources = yearSources(options, [list(m1, 2010, 2015), list(other, 2014, 2026)]), base = yearBase(sources)!;
    expect(base.series).toBe(other);
    expect(chosenYears(null, base)).toEqual(range(2014, 2025));
    expect(chosenYears([2010, 2015, 2026], base)).toEqual([2015]);
    // Both have 2014 and 2015 whole; no choice of years ever needs two of them.
    expect(yearSource(sources, base, [2014, 2016]).series).toBe(other);
  });
  it('use ticks only when they have every chosen year whole', () => {
    const sources = yearSources(options, [list(ticks, 2023, 2025, [2023]), list(m1, 2006, 2025, [2006])]), base = yearBase(sources)!;
    expect(base.series).toBe(m1);
    expect(yearSource(sources, base, [2024, 2025]).series).toBe(ticks);
    expect(yearSource(sources, base, [2023, 2025]).series).toBe(m1);
    expect(yearSource(sources, base, [2006, 2024]).series).toBe(m1);
    expect(minuteYears(sources, [2024, 2025])).toBe(m1);
    expect(minuteYears(sources, [2005])).toBeNull();
  });
  it('leave out a series that has changed since and an empty one', () => {
    expect(yearSources(options, [{...list(m1, 2020, 2025), revision_id: several.succeeded.data.job_id}, {...list(other, 2020, 2025), years: []}])).toEqual([]);
    expect(yearBase([])).toBeNull();
  });
  it('are 30 at most, the latest ones unless chosen', () => {
    const base = {series: m1, years: list(m1, 1980, 2026).years}, all = openYears(base);
    expect(all).toHaveLength(46);
    expect(chosenYears(null, base)).toEqual(range(1996, 2025));
    expect(yearsProblem(chosenYears(null, base))).toBeNull();
    expect(yearsProblem(all)).toBe('Виберіть щонайбільше 30 років.');
    expect(yearsProblem([])).toBe('Виберіть хоча б один рік.');
  });
  it('make a request that comes back to the form as it was', () => {
    const fields: HypothesisFields = {...emptyFields, setup: sweep.id, years: [2019, 2021]};
    const body = hypothesisRequest(fields, sweep, m1, yearsPeriod([2019, 2021]), [2019, 2021])!;
    expect(body).toMatchObject({years: [2019, 2021], start_us: String(us('2019-01-01')), end_us: String(us('2021-12-31T22:00'))});
    expect(hypothesisBody(JSON.parse(JSON.stringify(body)))).toEqual(body);
    expect(fieldsFrom(body, setups)).toEqual(fields);
    const {years: _, ...single} = {...body, start_us: String(us('2021-01-01'))};
    expect(fieldsFrom(single, setups)).toMatchObject({by: 'period', years: null, start: '2021-01-01T00:00', end: '2021-12-31T22:00'});
  });
});

describe('versions of a setup', () => {
  const both = parseSetups(longLife.setups), [old,, fvg2] = both;
  it('a new form offers the current ones only', () => {
    expect(newFields(both).setup).toBe(fvg2.id);
    expect(offeredSetups(both, newFields(both)).map(s => s.setup.id)).toEqual(both.slice(2).map(s => s.id));
  });
  it('a form filled from an earlier run keeps its version', () => {
    const {parameters: _, setup: __, ...body} = longLife.detail.data.request;
    const fields = fieldsFrom(hypothesisBody({...body, parameters: {}}), both);
    expect(fields.setup).toBe(FIRST_SETUP);
    expect(offeredSetups(both, fields).map(s => s.setup.id)).toEqual([old.id, ...both.slice(2).map(s => s.id)]);
  });
});

describe('setups of days, weeks and months', () => {
  const setups = parseSetups(calendar.setups), [old,, now] = setups, wait = parameterFields(now)[0];
  it('are offered by the current versions only, under one name each', () => {
    expect(zonesOf(now.parameters[0]).slice(-3).map(timeframeLabel)).toEqual(['день', 'тиждень', 'місяць']);
    expect(zonesOf(old.parameters[0]).at(-1)).toBe(28800);
  });
  it('keep an entry that fits and lower one that does not', () => {
    expect([86400, 604800, 2592000].map(zone => entryFor(now, zone as ZoneTimeframe, 3600))).toEqual([3600, 3600, 3600]);
    expect(entryFor(now, 300, 3600)).toBe(300);
    expect(pairFor(now, on(604800, 900))).toEqual(on(604800, 900));
    expect(pairFor(old, on(604800, 900))).toEqual(on(28800, 900));
  });
  it('have a smaller limit where a candle is longer', () => {
    const problem = (zone: ZoneTimeframe, value: string) => parameterProblem(wait, value, on(zone, 900));
    expect([problem(86400, '500'), problem(604800, '104'), problem(2592000, '24')]).toEqual([null, null, null]);
    expect([problem(86400, '501'), problem(604800, '105'), problem(2592000, '25')]).toEqual([500, 104, 24].map(most => `Введіть ціле число від 1 до ${most}.`));
    expect(([86400, 604800, 2592000] as const).map(zone => parameterValue({...on(zone, 900), parameters: {}}, wait))).toEqual(['20', '12', '6']);
  });
});
