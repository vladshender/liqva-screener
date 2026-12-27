import { afterEach, describe, expect, it, vi } from 'vitest';
import sessions from '../../api/fixtures/hypothesis/sessions.json';
import { checkFiltered, parseCatalogue, parseHypothesisHistory, parseRunsGroups, type RunsFilter } from '../../api/hypotheses';
import type { TradesOverview } from '../../api/hypothesisTrades';
import { triedAtAll } from './hypothesisPresentation';
import { resultCells } from './hypothesisTradesText';
import { localTime } from './presentation';

const {setups} = parseCatalogue(sessions.catalogue);
const us = (iso: string) => String(BigInt(Date.parse(iso)) * 1000n);

describe('the table of runs', () => {
  const row: TradesOverview = {trades: 4659, after_spread: true, mean_r: '-0.160000000000', mean_ci_low_r: '-0.200000000000', mean_ci_high_r: '-0.120000000000',
    difference_r: '0.030000000000', difference_ci_low_r: '-0.010000000000', difference_ci_high_r: '0.070000000000', reserve: null};
  const cells = (changes: Partial<TradesOverview>) => resultCells({candidates: 5000, reached: null, trades: {...row, ...changes}});
  it('tells the mean and the difference, each with its range', () => {
    expect(cells({})).toEqual({trades: expect.stringMatching(/^4\s659$/), mean: ['−0,16R', 'від −0,20R до −0,12R'], against: ['+0,03R', 'від −0,01R до +0,07R'], mark: {text: 'Втрачає', tone: 'negative'}});
    expect(cells({mean_r: '0.160000000000', mean_ci_low_r: '0.120000000000', mean_ci_high_r: '0.200000000000'})).toMatchObject({mark: {text: 'Заробляє', tone: 'positive'}});
  });
  it('a profit that a usual slippage may take is not told as one', () => {
    const above = {mean_r: '0.160000000000', mean_ci_low_r: '0.120000000000', mean_ci_high_r: '0.200000000000'}, mark = (low: string) => cells({...above, reserve: {mean_ci_low_r: low}});
    expect(mark('0.000000000001')).toMatchObject({mark: {text: 'Заробляє', tone: 'positive'}});
    for (const low of ['0.000000000000', '-0.010000000000']) expect(mark(low)).toMatchObject({mean: ['+0,16R', 'від +0,12R до +0,20R'], mark: {text: 'Не видно', tone: 'neutral'}});
    // The other answers do not depend on it.
    expect(cells({reserve: {mean_ci_low_r: '-0.300000000000'}})).toMatchObject({mark: {text: 'Втрачає', tone: 'negative'}});
  });
  it('an edge exactly at zero proves nothing', () => {
    expect(cells({mean_r: '0.100000000000', mean_ci_low_r: '0.000000000000', mean_ci_high_r: '0.200000000000'})).toMatchObject({mean: ['+0,10R', 'від 0R до +0,20R'], mark: {text: 'Не видно', tone: 'neutral'}});
    expect(cells({mean_ci_high_r: '0.000000000000'})).toMatchObject({mark: {text: 'Не видно'}});
  });
  it('says what a range is missing for', () => {
    expect(cells({mean_ci_low_r: null, mean_ci_high_r: null, difference_ci_low_r: null, difference_ci_high_r: null})).toMatchObject(
      {mean: ['−0,16R', 'замало даних'], against: ['+0,03R', 'замало даних'], mark: {text: 'Ще не видно'}});
    expect(cells({difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null})).toMatchObject({against: ['—', 'замало даних']});
  });
  it('a file without the spread has neither a mark nor a difference', () => {
    expect(cells({after_spread: false, mean_ci_low_r: null, mean_ci_high_r: null, difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null}))
      .toEqual({trades: expect.any(String), mean: ['−0,16R', 'до витрат'], against: null, mark: null});
  });
  it('no trades, or none with a known end, is told in words', () => {
    const none = {mean_r: null, mean_ci_low_r: null, mean_ci_high_r: null, difference_r: null, difference_ci_low_r: null, difference_ci_high_r: null};
    expect(cells({trades: 0, ...none})).toEqual({trades: '0', told: 'Угод немає'});
    expect(cells({trades: 3, ...none})).toEqual({trades: '3', told: 'Завершення жодної угоди не відоме, тому результату немає.'});
  });
  it('counts variants, not checks', () => {
    expect([1, 52, 100].map(variants => triedAtAll({variants}).split('.')[0])).toEqual(
      ['Разом перевірено 1 варіант усіх сетапів', 'Разом перевірено 52 варіанти усіх сетапів', 'Разом перевірено 100 варіантів усіх сетапів']);
  });
});

describe('what the filter answers', () => {
  const answer = (data: object) => ({...sessions.history, data});
  const counts = {r: 1, other: 2, damaged: 0}, some = {setups: ['swing-sweep-reclaim-v2', 'gone-idea-v3'], symbols: ['EURUSD'], counts};
  it('reads the choices, a setup the catalogue lost included', () => {
    expect(parseRunsGroups(answer(some))).toEqual(some);
    expect(parseRunsGroups(answer({setups: [], symbols: [], counts})).counts).toEqual(counts);
  });
  it.each([[{setups: ['a-v1', 'a-v1']}], [{setups: ['Bad name']}], [{symbols: ['EUR/USD']}], [{symbols: []}], [{counts: {...counts, r: -1}}], [{counts: {r: 1, other: 2}}], [{extra: 1}]])('refuses %j', changes => {
    expect(() => parseRunsGroups(answer({...some, ...changes}))).toThrow();
  });
  it('a row of another setup, pair or kind is never shown under the filter', () => {
    const page = parseHypothesisHistory(sessions.history, setups, null), [{overview}] = page.runs, own: RunsFilter = {setup: null, symbol: overview!.symbol};
    const planned = {...page, runs: page.runs.filter(row => row.overview?.plan)}, damaged = {...page, runs: [{...page.runs[0], overview: null}]};
    expect(checkFiltered(planned, own, 'r')).toBe(planned);
    expect(() => checkFiltered(planned, own, 'other')).toThrow();
    expect(() => checkFiltered(planned, {...own, symbol: 'USDJPY'}, 'r')).toThrow();
    expect(() => checkFiltered(planned, {...own, setup: 'gone-idea-v3'}, 'r')).toThrow();
    // A file damaged after the server had read it: the row has no numbers and says so.
    expect(checkFiltered(damaged, own, 'r')).toBe(damaged);
  });
});

describe('the time of a run', () => {
  afterEach(() => { vi.unstubAllEnvs(); });
  it.each([
    ['Europe/Kyiv', '2026-12-22T14:55:07Z', '22.12.2026, 16:55:07'], ['Europe/Kyiv', '2026-07-22T14:55:07Z', '22.07.2026, 17:55:07'],
    ['Europe/Kyiv', '2026-12-31T22:30:00Z', '01.01.2027, 00:30:00'], ['America/New_York', '2026-07-01T03:59:59Z', '30.06.2026, 23:59:59'],
    ['Europe/Kyiv', '2026-03-29T00:59:59Z', '29.03.2026, 02:59:59'], ['Europe/Kyiv', '2026-03-29T01:00:00Z', '29.03.2026, 04:00:00'], ['UTC', '2026-12-22T14:55:07Z', '22.12.2026, 14:55:07'],
  ])('is by the clock of the computer: %s, %s', (zone, at, shown) => {
    vi.stubEnv('TZ', zone);
    expect(localTime(us(at))).toBe(shown);
    expect(localTime(String(BigInt(us(at)) + 999_999n))).toBe(shown);
  });
});
