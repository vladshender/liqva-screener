import { describe, expect, it } from 'vitest';
import { fxEdges } from '../../api/fxGrid';
import { historyTime } from './presentation';
import { DAY_US, horizonProblem, periodOrder, studyLimit } from './studyChecks';

const us = (date: string) => BigInt(Date.parse(date + 'Z')) * 1000n;
const start = us('2025-01-01T00:00');
const minutes = (n: number) => ({start, end: start + BigInt(n) * 60_000_000n});
// `Intl` separates thousands with a no-break space.
const plain = (text?: string) => text?.replace(/\u00a0/g, ' ');

describe('study period checks', () => {
  it.each([true, false])('accepts 20 480 bars and rejects the next one, FX %s', fx => {
    expect(studyLimit(minutes(20_480), '60', fx)).toBeNull();
    expect(plain(studyLimit(minutes(20_481), '60', fx)?.text)).toBe(
      'У вибраному періоді 20 481 свічка, дослідження приймає до 20 480. Скоротіть період до 14 днів або виберіть таймфрейм 5 хв.');
  });
  it('counts weekends and offers the narrowest timeframe that fits a year', () => {
    const problem = studyLimit({start, end: us('2026-01-01T00:00')}, '60', true)!;
    expect(problem).toMatchObject({field: 'tf', title: 'Забагато свічок для таймфрейму 1 хв', fixes: [
      {label: 'Скоротити до 14 днів', end: us('2025-01-15T00:00')}, {label: 'Вибрати 1 год', timeframe: '3600'}]});
    expect(plain(problem.text)).toContain('525 600 свічок');
    for (const fix of problem.fixes) {
      expect(studyLimit({start, end: fix.end ?? us('2026-01-01T00:00')}, fix.timeframe ?? '60', true)).toBeNull();
    }
    expect(studyLimit({start, end: us('2025-04-01T00:00')}, '300', false)!.fixes[0].label).toBe('Скоротити до 71 дня');
    expect(studyLimit({start: 0n, end: 30_000n * DAY_US}, '86400', false)!.fixes).toHaveLength(1);
  });
  it('limits FX, not Crypto, to 400 days on every timeframe', () => {
    const days = (n: bigint) => ({start, end: start + n * DAY_US});
    expect(studyLimit(days(400n), '3600', true)).toBeNull();
    expect(studyLimit(days(401n), '3600', false)).toBeNull();
    for (const tf of ['60', '3600']) expect(studyLimit(days(401n), tf, true)).toEqual({field: 'end', title: 'Задовгий період',
      text: 'Дослідження FX приймає до 400 днів.', fixes: [{label: 'Скоротити до 400 днів', end: start + 400n * DAY_US}]});
  });
  it.each([['86400', '2024-07-01T21:00'], ['14400', '2024-07-01T21:00'], ['86400', '2024-01-01T22:00'], ['14400', '2024-01-01T22:00']])(
    'cuts %s s bars from %s at a session boundary', (tf, from) => {
      const begin = us(from), end = studyLimit({start: begin, end: begin + 500n * DAY_US}, tf, true)!.fixes[0].end!;
      expect(fxEdges({start: begin, end}, tf).at(-1)).toBe(end);
      expect(end - begin).toBeGreaterThan(398n * DAY_US);
    });
  it('names an empty and a reversed period', () => {
    expect(periodOrder({start, end: start})?.title).toBe('Початок і кінець збігаються');
    expect(periodOrder({start, end: start - 1n})?.title).toBe('Кінець раніше за початок');
    expect(periodOrder(minutes(1))).toBeNull();
    expect(studyLimit({start, end: start}, '60', true)).toBeNull();
  });
});

describe('evaluation times', () => {
  const day = {start, end: start + DAY_US};
  it.each([
    ['', 'Вкажіть хоча б один час оцінки, наприклад 1, 4.'], [' , ', 'Вкажіть хоча б один час оцінки, наприклад 1, 4.'],
    ['1, abc', '«abc» — не час. Введіть число годин або додайте «хв»: 1, 4 або 30 хв.'],
    ['1,', '«1,» — не час. Введіть число годин або додайте «хв»: 1, 4 або 30 хв.'],
    ['0, 1', 'Час оцінки має бути більшим за 0.'], ['0 хв', 'Час оцінки має бути більшим за 0.'],
    ['4, 1', 'Розташуйте часи за зростанням, без повторів.'], ['1, 60 хв', 'Розташуйте часи за зростанням, без повторів.'],
    ['24, 25', 'Час оцінки не може бути довшим за період дослідження.'],
    ['1,2,3,4,5,6,7,8,9', 'Можна вказати не більше 8 часів оцінки.'],
    ['30 хв, 1, 1.5, 24', null], ['1,2,3,4,5,6,7,8', null],
  ])('FX %j', (value, text) => expect(horizonProblem(value, true, day)).toBe(text));
  it('reads Crypto as minutes and leaves an unreadable period to its own message', () => {
    expect(horizonProblem('5, 1440', false, day)).toBeNull();
    expect(horizonProblem('5, 1441', false, day)).toBe('Час оцінки не може бути довшим за період дослідження.');
    expect(horizonProblem('30 хв', false, day)).toBe('«30 хв» — не час. Введіть число хвилин: 5, 15.');
    expect(horizonProblem('999', true, null)).toBeNull();
    expect(horizonProblem('1', true, {start, end: start})).toBeNull();
  });
});

it('history time always shows seconds', () => {
  expect(historyTime(String(us('2026-12-22T12:26:00')))).toBe('22.12.2026, 12:26:00');
  expect(historyTime(String(us('2026-12-22T12:26:42') + 7n))).toBe('22.12.2026, 12:26:42');
});
