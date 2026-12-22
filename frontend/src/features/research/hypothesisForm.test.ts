import { describe, expect, it } from 'vitest';
import { autoSource, M1, parseFxSeries, TICKS, type FxSeries } from '../../api/fxSeries';
import catalog from '../../api/fixtures/fx-study/catalog.json';
import { hypothesisBody } from '../../api/hypotheses';
import { defaultHypothesisPeriod, emptyFields, fieldsFrom, hypothesisPeriodProblems, hypothesisRequest, parameterProblem, parameterValue,
  quoted, ticksWithGaps, typicalParameters } from './hypothesisForm';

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

describe('default period: the last available year', () => {
  it('uses minute bars alone', () => {
    expect(dates([over(m1, '2020-01-01', '2026-01-01T10:30')])).toEqual(['2025-01-01T00:00', '2026-01-01T00:00']);
  });
  it('prefers the longest period of one series over shorter ticks', () => {
    const options = [over(ticks, '2025-06-01', '2026-02-01'), over(m1, '2024-01-01', '2026-01-01')];
    expect(dates(options)).toEqual(['2025-01-01T00:00', '2026-01-01T00:00']);
    expect(autoSource(options, m1.profile.symbol, year).source?.series_family).toBe(M1);
  });
  it('takes the later end when both series hold a year', () => {
    expect(dates([over(ticks, '2023-01-01', '2026-03-01'), over(m1, '2023-01-01', '2026-01-01')])).toEqual(['2025-03-01T00:00', '2026-03-01T00:00']);
    // 366 days of a leap year are not longer than 365.
    expect(dates([over(ticks, '2023-01-01', '2026-01-01'), over(m1, '2023-01-01', '2024-06-01')])).toEqual(['2025-01-01T00:00', '2026-01-01T00:00']);
  });
  it('does not merge the bounds of two series', () => {
    expect(dates([over(ticks, '2025-07-01', '2026-01-01'), over(m1, '2025-01-01', '2025-07-02')])).toEqual(['2025-07-01T00:00', '2026-01-01T00:00']);
  });
  it('starts from the first full day when there is less than a year', () => {
    expect(dates([over(m1, '2025-10-05T21:05', '2026-01-10T03:00')])).toEqual(['2025-10-06T00:00', '2026-01-10T00:00']);
  });
  it('starts on 1 March when the data end on 29 February', () => {
    expect(dates([over(m1, '2020-01-01', '2024-02-29')])).toEqual(['2023-03-01T00:00', '2024-02-29T00:00']);
    expect(dates([over(m1, '2020-01-01', '2025-02-28')])).toEqual(['2024-02-28T00:00', '2025-02-28T00:00']);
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
  const bounds = {start: us('2024-01-01'), end: us('2026-02-01T10:35')};
  const problems = (start: string, end: string, zone: 300 | 3600 = 300) =>
    hypothesisPeriodProblems({start: us(start), end: us(end)}, zone, bounds, 'GBPUSD').map(({field, text}) => [field, text]);
  it('names the wrong field', () => {
    expect(problems('2025-01-01', '2026-01-01')).toEqual([]);
    expect(problems('2025-01-01', '2025-01-01')).toEqual([['end', 'Кінець періоду має бути пізніше за початок.']]);
    expect(problems('2025-01-01', '2026-01-01T00:05')).toEqual([['end', 'Гіпотеза рахується щонайбільше за один рік.']]);
    expect(problems('2024-02-29', '2025-02-28')).toEqual([]);
    expect(problems('2024-02-29', '2025-03-01')).toHaveLength(1);
    expect(problems('2025-01-01T10:03', '2025-02-01T10:05')).toEqual([['start', 'Час має ділитися на 5 хв, наприклад 10:05.']]);
    expect(problems('2025-01-01T10:05', '2025-02-01T10:05', 3600)).toEqual([
      ['start', 'Для зони 1 год вкажіть цілу годину, наприклад 10:00.'], ['end', 'Для зони 1 год вкажіть цілу годину, наприклад 10:00.']]);
    expect(problems('2025-06-01', '2026-03-01')).toEqual([['end', 'Дані GBPUSD закінчуються 01.02.2026. Виберіть кінець не пізніше 01.02.2026, 10:35 (UTC).']]);
    expect(problems('2023-12-31', '2024-06-01')).toEqual([['start', 'Дані GBPUSD починаються 01.01.2024. Виберіть початок не раніше 01.01.2024, 00:00 (UTC).']]);
  });
  it('offers fixes that satisfy the zone timeframe', () => {
    const [outside] = hypothesisPeriodProblems({start: us('2025-06-01'), end: us('2026-03-01')}, 3600, bounds, 'GBPUSD');
    expect(outside.fix?.end).toBe(us('2026-02-01T10:00'));
    const [long] = hypothesisPeriodProblems({start: us('2024-02-29'), end: us('2025-06-01')}, 300, bounds, 'GBPUSD');
    expect(long.fix).toEqual({label: 'Скоротити до року', end: us('2025-02-28')});
  });
});

describe('parameters', () => {
  it.each([['returnBars', '1', '2880', '0', '2881'], ['rejectionBars', '1', '2880', '', '1.5'], ['targetBars', '1', '2880', '-1', 'abc'],
    ['swingLeft', '1', '32', '0', '33'], ['swingRight', '1', '32', '2 2', '33'], ['wick', '0/1', '1/1', '3/2', '1/1001']] as const)(
    '%s accepts its limits only', (field, low, high, below, above) => {
      expect([low, high].map(value => parameterProblem(field, value))).toEqual([null, null]);
      for (const value of [below, above]) expect(parameterProblem(field, value)).toMatch(/^Введіть (ціле число від 1 до (2 880|32)\.|частку від 0\/1 до 1\/1, наприклад 1\/2\.)$/);
    });
  it('names wrong fields in one line', () => expect(quoted(['start', 'targetBars', 'wick'])).toBe('«Від», «Чекати цілі», «Тінь»'));
  it.each(['1', '1/0', '1/2/3', '/2', '0,5'])('rejects the shadow share %s', value => expect(parameterProblem('wick', value)).not.toBeNull());
});

describe('request from the form', () => {
  const build = (fields: Partial<typeof emptyFields>) => hypothesisRequest({...emptyFields, ...fields}, m1, year);
  it('is accepted by the request parser and names the chosen series', () => {
    const body = build({direction: 'short'})!;
    expect(hypothesisBody(body)).toEqual(body);
    expect(body).toMatchObject({series_id: m1.series_id, direction: 'short', zone_tf_s: 300, observation_tf_s: 300, start_us: String(year.start)});
  });
  it('sends return_bars only after it was changed, and keeps it for another zone', () => {
    expect(build({})!.parameters).not.toHaveProperty('return_bars');
    expect(build({zone: 3600})!.parameters).not.toHaveProperty('return_bars');
    expect(parameterValue({...emptyFields, zone: 300}, 'returnBars')).toBe('48');
    expect(parameterValue({...emptyFields, zone: 3600}, 'returnBars')).toBe('288');
    for (const zone of [300, 3600] as const) expect(build({returnBars: '60', zone})!.parameters.return_bars).toBe(60);
    expect(build({...{returnBars: '60'}, ...typicalParameters})!.parameters).not.toHaveProperty('return_bars');
  });
  it('does not exist while a parameter is wrong', () => {
    for (const wrong of [{returnBars: ''}, {rejectionBars: '0'}, {targetBars: '2881'}, {swingLeft: '33'}, {swingRight: 'x'}, {wick: '2/1'}]) expect(build(wrong)).toBeNull();
  });
  it('returns to the same request from a stored one', () => {
    for (const fields of [{}, {returnBars: '60', wick: '0/1', zone: 3600 as const}]) {
      const body = build(fields)!;
      expect(hypothesisRequest(fieldsFrom(body), m1, year)).toEqual(body);
    }
  });
});
