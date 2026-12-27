import { describe, expect, it } from 'vitest';
import { ApiError } from '../../api/client';
import attempts from '../../api/fixtures/hypothesis/attempts.json';
import compared from '../../api/fixtures/hypothesis/comparison.json';
import saved from '../../api/fixtures/hypothesis/setups.json';
import several from '../../api/fixtures/hypothesis/years.json';
import longLife from '../../api/fixtures/hypothesis/long-life.json';
import { parseHypothesisDetail, parseSetups, UnknownSetup, type Timeframes } from '../../api/hypotheses';
import { parameterFields } from './hypothesisForm';
import * as view from './hypothesisPresentation';

const plain = (text: string) => text.replace(/\u00a0/g, ' ');
const setups = parseSetups(saved.setups), [fvg] = setups;
const first = parseHypothesisDetail(compared.interval, setups), second = parseHypothesisDetail(saved.sweep, setups);
const refused = (code: string, status = 409, note: string | null = null) => new ApiError(code, status, 0, note);

describe('hypothesis numbers', () => {
  it('shows every step as a share of all cases with its losses, named by the catalogue', () => {
    const {summary, setup} = second;
    const {candidates, reached_state: at} = summary;
    expect(view.funnel(summary, setup).map(row => [row.label, row.cases, row.share, row.lost])).toEqual([
      ['Рівень Swing', candidates, '100%', candidates - at.await_reclaim], ['Рівень знято', at.await_reclaim, view.share(at.await_reclaim, candidates), at.await_reclaim - at.confirmed],
      ['Повернення', at.confirmed, view.share(at.confirmed, candidates), at.confirmed - at.tracking],
      ['Ціль визначено', at.tracking, view.share(at.tracking, candidates), at.tracking - at.reached], ['Ціль досягнуто', at.reached, view.share(at.reached, candidates), null]]);
    expect(view.funnel(first.summary, fvg).map(row => row.label)).toEqual(['Зона FVG', 'Повернення до зони', 'Відбиття', 'Ціль визначено', 'Ціль досягнуто']);
  });
  it.each([[0, 0, '—'], [0, 5, '0%'], [5, 5, '100%'], [4, 8200, '< 0,1%'], [5, 10000, '0,1%'], [9994, 10000, '99,9%'], [9995, 10000, '> 99,9%'],
    [1, 8, '12,5%'], [1, 3, '33,3%'], [2, 3, '66,7%']])('share of %i in %i is %s', (part, all, text) => expect(view.share(part, all)).toBe(text));
  it('says in one line how many cases became entries', () => {
    const line = (candidates: number, tracking: number) => plain(view.headline({...first.summary, candidates, reached_state: {...first.summary.reached_state, tracking}}));
    expect(line(4300, 712)).toBe('Із 4 300 випадків до входу дійшли 712');
    expect(line(21, 1)).toBe('Із 21 випадку до входу дійшов 1');
    expect(line(5, 0)).toBe('Із 5 випадків до входу не дійшов жоден');
  });
  it.each([['1', '1 бар · 5 хв'], ['3', '3 бари · 15 хв'], ['6', '6 барів · 30 хв'], ['1.75', '1,75 бара · 8,75 хв'], ['2.5', '2,5 бара · 12,5 хв'],
    ['21', '21 бар · 105 хв'], ['11', '11 барів · 55 хв'], ['3.00', '3 бари · 15 хв']])('time %s', (value, text) => expect(view.barsToTarget(value, 300)).toBe(text));
  it.each([[60, '7 барів · 7 хв'], [900, '7 барів · 105 хв'], [3600, '7 барів · 7 год']] as const)('time on %i-second candles', (entry, text) => expect(view.barsToTarget('7', entry)).toBe(text));
  it.each([[1, '1 випадку'], [2, '2 випадків'], [11, '11 випадків'], [21, '21 випадку'], [4300, '4 300 випадків']])('declines %i cases', (n, genitive) => {
    expect(plain(view.casesGenitive(n))).toBe(genitive);
  });
  it.each<[string, Parameters<typeof view.savedSummary>[0], string]>([
    ['an older run', {candidates: 4300, reached: 215, comparison: null}, 'Ціль: 215 з 4 300 випадків (5,0%)'],
    ['a run without cases', {candidates: 0, reached: 0, comparison: null}, 'Випадків не знайдено'],
    ['an interval', {candidates: 4300, reached: 215, comparison: {compared: 1705, difference_pp: '-0.840000000000', difference_ci_low_pp: '-2.250000000000', difference_ci_high_pp: '0.660000000000'}},
      'Входів 1 705 · різниця з випадковими −0,8 в. п. (від −2,3 до 0,7)'],
    ['few days', {candidates: 90, reached: 9, comparison: {compared: 12, difference_pp: '5.000000000000', difference_ci_low_pp: null, difference_ci_high_pp: null}}, 'Входів 12 · замало днів'],
    ['nothing to compare', {candidates: 90, reached: 0, comparison: {compared: 0, difference_pp: null, difference_ci_low_pp: null, difference_ci_high_pp: null}}, 'Немає входів для порівняння'],
  ])('a history line for %s', (_name, value, text) => expect(plain(view.savedSummary(value))).toBe(text));
  it.each([['0.000000000000', '0'], ['0.049999999999', '+0,05'], ['-0.049999999999', '−0,05'], ['0.004000000000', '+0,004'], ['0.050000000000', '0,1'], ['-0.050000000000', '−0,1'],
    ['0.000000000001', '+0,000000000001'], ['-1.123188405797', '−1,1'], ['9.950000000000', '10,0'], ['100.000000000000', '100,0'], ['-12.340000000000', '−12,3']])(
    'percentage points %s', (value, text) => expect(view.points(value)).toBe(text));
  it.each([['0.000220000', '0,00022'], ['1.5590', '1,559'], ['0.000000000', '0'], ['10.0', '10'], ['120.500', '120,5']])('exact decimal %s', (value, text) => expect(view.exact(value)).toBe(text));

  const between = (low: string | null, high: string | null, changes = {}) => view.verdict({...first.comparison!, difference_ci_low_pp: low, difference_ci_high_pp: high, ...changes});
  const none = 'Різниці з випадковими входами не видно.';
  it.each<[string, string, string, string]>([
    ['zero inside', '-1.000000000000', '2.000000000000', none], ['zero at the lower edge', '0.000000000000', '2.000000000000', none],
    ['zero at the upper edge', '-2.000000000000', '0.000000000000', none],
    ['a lower edge that only rounds to zero', '0.000000000001', '2.000000000000',
      'Сетап доходив до цілі частіше, ніж випадкові входи. Це ще не доказ переваги: витрати не враховано, а один збіг можливий випадково.'],
    ['an upper edge that only rounds to zero', '-2.000000000000', '-0.000000000001', 'Сетап доходив до цілі рідше, ніж випадкові входи.'],
  ])('concludes from the exact interval: %s', (_name, low, high, text) => expect(between(low, high)).toBe(text));
  it('explains why there is no conclusion', () => {
    expect(between(null, null, {days: 12})).toBe('Замало днів із входами для висновку: 12, потрібно щонайменше 30.');
    expect(between(null, null, {days: 0, compared: 0})).toBe('Немає входів, які можна порівняти.');
    expect(view.verdict(null)).toBe('Цей запуск збережено до появи порівняння. Щоб його побачити, запустіть сетап ще раз.');
  });
  it('rounds the covered share down', () => {
    const grid = {profile: 'fx-study-bar-admission-v1', release_policy: 'fx-monotone-bar-release-v1', calendar: 'fx-market-calendar-v1',
      gap_rule: 'fx-gap-rule-v1', warmup_start_us: '0', timeframe_s: 300} as const;
    expect(view.coveredPercent({...grid, session_bars: 10000, usable_bars: 9999})).toBe('99,9%');
    expect(view.gridText({...grid, session_bars: 1000, usable_bars: 999}).replace(/\s/g, ' ')).toBe('свічки 5 хв: повних 999 з 1 000 (99,9%)');
    expect(view.gridText({...grid, timeframe_s: 604800, session_bars: 52, usable_bars: 48})).toBe('свічки тиждень: придатних 48 з 52');
  });
  it('describes the period and the waits', () => {
    expect(view.periodLabel('1735689600000000', '1767225600000000')).toBe('01.01–31.12.2025');
    expect(view.windowText(48, 300)).toBe('48 свічок · 4 год');
    expect(view.windowText(384, 900)).toBe('384 свічки · 96 год');
    expect(view.windowText(48, 60)).toBe('48 свічок · 48 хв');
    expect(view.barsDuration(288, 300)).toBe('24 год');
  });
  it('names both timeframes, also of a setup the catalogue no longer has', () => {
    const name = (zone_tf_s: Timeframes['zone_tf_s'], observation_tf_s: Timeframes['observation_tf_s']) => view.timeframesLabel(undefined, null, {zone_tf_s, observation_tf_s});
    expect([name(300, 300), name(3600, 300), name(3600, 3600)]).toEqual(['5 хв → 5 хв', '1 год → 5 хв', '1 год → 1 год']);
    expect([name(14400, 900), name(900, 300), name(60, 60), name(3600, 900), name(28800, 3600), name(86400, 300), name(2592000, 3600)]).toEqual(
      ['4 год → 15 хв', '15 хв → 5 хв', '1 хв → 1 хв', '1 год → 15 хв', '8 год → 1 год', 'день → 5 хв', 'місяць → 1 год']);
  });
});

describe('attempts and the final check', () => {
  const tried = {variants: 12, checks: 30, above_zero: 2, below_zero: 1, includes_zero: 20, no_interval: 7, finals: 1};
  it('counts variants and checks in one line', () => {
    expect(view.COUNTED_INTERVAL).toBe(attempts.interval);
    expect(view.trialsLine(tried)).toBe('Перевірено 12 варіантів, 30 перевірок. Інтервал вище нуля — 2, нижче — 1.');
    expect(view.trialsLine({...tried, variants: 1, checks: 1, above_zero: 0, below_zero: 0})).toBe('Перевірено 1 варіант, 1 перевірка. Інтервал вище нуля — 0, нижче — 0.');
    expect(view.setupTrials(tried)).toBe('12 варіантів, 30 перевірок · вище нуля — 2, нижче — 1, нуль усередині — 20, без інтервалу — 7 · фінальних — 1');
    expect(view.setupTrials({variants: 0, checks: 0, above_zero: 0, below_zero: 0, includes_zero: 0, no_interval: 0, finals: 0})).toBe('Ще не перевіряли');
    expect([1, 3, 13].map(view.triedVariants)).toEqual(['Перевірено 1 варіант цього сетапу.', 'Перевірено 3 варіанти цього сетапу.', 'Перевірено 13 варіантів цього сетапу.']);
  });
  it('trusts a repeated look at the same year less', () => {
    expect(view.rankText(1)).toBe('Перша фінальна перевірка цього сетапу.');
    expect(view.rankText(2)).toBe('Перевірка №2 цього сетапу. Період уже бачили, тому довіри до результату менше.');
  });
  it.each<[string, string, view.HypothesisAction[]]>([
    ['final_data_incomplete', 'Немає даних за весь 2026 рік.', ['origin']], ['final_no_interval', 'У цьому запуску немає інтервалу, тому фінальну перевірку не запускаємо.', ['origin']],
    ['final_origin_unavailable', 'Цей запуск не підходить для фінальної перевірки.', ['origin']], ['study_unavailable', 'Дані цього запуску змінилися або недоступні.', ['origin']],
    ['final_exists', 'Її вже виконано для цих правил або для інших, що дають на історії ті самі угоди. Новий запуск не створено.', ['origin']], ['job_busy', 'Запуск не створено, параметри збережено.', ['repeat', 'origin']],
    ['study_job_limit', 'Досягнуто 1 000 запусків. Нові недоступні, збережені результати відкриваються як раніше.', ['origin']],
    ['fx_study_insufficient_coverage', 'Недостатньо повних даних за період.', ['origin']], ['invalid_parameters', 'Сервер не прийняв параметри.', ['origin']],
  ])('a refused final check has nothing to correct: %s', (code, text, actions) => expect(view.rejectedFinal(refused(code))).toMatchObject({text, actions, code}));
  it('leads to the check that already exists', () => {
    expect(view.rejectedFinal(new ApiError('final_exists', 409, 0, null, '10000000-0000-4000-8000-000000000001')).actions).toEqual(['existing', 'origin']);
  });
  it('never offers another period after an ended final check', () => {
    for (const code of ['study_timeout', 'fx_study_insufficient_coverage', 'cancelled', 'process_interrupted', 'other']) expect(view.endedFinal(code, null).actions).toEqual(['origin']);
    expect(view.endedFinal('study_timeout', null).text).not.toContain('період');
  });
});

describe('hypothesis problems', () => {
  const words = ({title, text, actions}: view.HypothesisProblem) => [title, text, actions];
  it('explains insufficient coverage and answers without a known code', () => {
    const coverage = refused('fx_study_insufficient_coverage', 409, 'Недостатньо повних даних за період (84% з потрібних 90%)');
    expect(words(view.rejectedLaunch(coverage, true))).toEqual(['Забагато пропусків у даних', 'Недостатньо повних даних за період (84% з потрібних 90%).', ['period', 'm1']]);
    expect(view.rejectedLaunch(coverage, false).actions).toEqual(['period']);
  });
  it.each<[string, string, view.HypothesisAction[]]>([
    ['job_busy', 'Запуск не створено, параметри збережено.', ['repeat', 'form']],
    ['study_unavailable', 'Оновіть список даних і перевірте період ще раз.', ['catalog', 'form']],
    ['study_job_limit', 'Досягнуто 1 000 запусків. Нові недоступні, збережені результати відкриваються як раніше.', ['form']],
    ['disk_capacity', 'Звільніть місце й повторіть запуск.', ['repeat', 'form']], ['disk_free_floor', 'Звільніть місце й повторіть запуск.', ['repeat', 'form']],
    ['invalid_parameters', 'Сервер не прийняв параметри. Перевірте період і додаткові параметри.', ['form']],
  ])('explains a refused launch: %s', (code, text, actions) => {
    expect(view.rejectedLaunch(refused(code), false)).toMatchObject({text, actions, code});
  });
  it('keeps an unknown launch repeatable only', () => {
    expect(view.unknownLaunch(refused('internal_error', 500))).toMatchObject({title: 'Невідомо, чи запуск створено', actions: ['repeat'], code: 'internal_error'});
    expect(view.unknownLaunch(null).code).toBeNull();
    expect(view.conflictingLaunch.text).toBe('Збережений запит не збігається з тим, що отримав сервер. Другий запуск не створено.');
  });
  it.each<[string, string, string]>([
    ['study_unavailable', 'Запуск не пораховано', 'Сервер зупинив розрахунок через помилку. Результат не збережено.'],
    ['study_timeout', 'Розрахунок зупинено', 'Він тривав понад хвилину, тому сервер його зупинив. Виберіть коротший період.'],
    ['process_interrupted', 'Запуск перервано', 'Застосунок закрили під час розрахунку. Результат не збережено.'],
    ['restored_interrupted', 'Запуск перервано', 'Дані відновлено з копії, зробленої під час розрахунку. Результат не збережено.'],
    ['cancelled', 'Запуск скасовано', 'Результат не збережено.'],
  ])('explains an ended run: %s', (code, title, text) => expect(view.endedRun(code, null, false)).toMatchObject({title, text}));
  it('names the longer limit of minute entries and a calculation that grew too large', () => {
    expect(view.endedRun('study_timeout', null, false, false, {zone_tf_s: 3600, observation_tf_s: 60}).text).toContain('понад 5 хвилин');
    expect(view.endedRun('study_timeout', null, false, true, {zone_tf_s: 86400, observation_tf_s: 3600}).text).toContain('понад 5 хвилин');
    expect(view.endedFinal('study_timeout', null, {zone_tf_s: 60, observation_tf_s: 60}).text).toContain('понад 5 хвилин');
    for (const code of ['hypothesis_active_limit', 'hypothesis_artifact_limit'])
      expect(view.endedRun(code, 'Забагато випадків', false)).toMatchObject({title: 'Розрахунок завеликий', text: 'Забагато випадків. Результат не збережено.', actions: ['form']});
  });
  it('explains a result and a history that cannot be shown', () => {
    expect(words(view.resultProblem(refused('study_unavailable')))).toEqual(['Результат недоступний',
      'Файли цього запуску відсутні або пошкоджені, тому чисел не показуємо. Перевірку можна запустити ще раз.', ['history', 'reload']]);
    expect(view.resultProblem(refused('not_found', 404))).toMatchObject({text: 'Збережений запуск не знайдено.', actions: ['history']});
    expect(view.resultProblem(Error('invalid_response')).text).toContain('Чисел не показуємо.');
    expect(view.resultProblem(new UnknownSetup('old-idea-v1'))).toMatchObject({title: 'Цей сетап невідомий застосунку', code: 'old-idea-v1', actions: ['history']});
    expect(view.setupsProblem(refused('internal_error', 500)).actions).toEqual(['reload']);
    expect(view.historyProblem(refused('invalid_cursor', 400))).toMatchObject({text: 'Сторінка списку застаріла.', actions: ['first-page']});
    expect(view.historyProblem(refused('internal_error', 500)).text).toBe('Збережені результати не змінено. Повторіть запит.');
  });
});

describe('several years', () => {
  it.each<[number[], string, string]>([
    [[2024], '2024', '2024'], [[2023, 2024, 2025], '2023–2025', '2023–2025'], [[2019, 2021, 2024], '2019, 2021, 2024', '2019, 2021, 2024'],
    [[2006, 2007, 2008, 2012, 2020, 2021], '2006–2008, 2012, 2020–2021', '2006–2008, 2012, 2020–2021'],
    [[2005, 2007, 2009, 2011, 2013], '2005, 2007, 2009, 2011, 2013', '2005, 2007 … 2013 (5 років)'],
    [[2001, 2003, 2005, 2006, 2008, 2010, 2012, 2013], '2001, 2003, 2005–2006, 2008, 2010, 2012–2013', '2001, 2003 … 2012–2013 (8 років)'],
  ])('%j is «%s»', (years, full, short) => {
    expect(view.yearsText(years)).toBe(full);
    expect(view.yearsShort(years)).toBe(short);
    expect(view.runPeriod({...first.request, years})).toBe(short);
  });
  const row = (difference: string | null, low: string | null = null, high: string | null = null) =>
    ({comparison: {...first.comparison!, difference_pp: difference, difference_ci_low_pp: low, difference_ci_high_pp: high}});
  it('counts the signs on the exact values', () => {
    const rows = [row('0.000000000001', '0.000000000000', '1.000000000000'), row('2.000000000000', '0.000000000001', '4.000000000000'), row('0.000000000000', '-1.000000000000', '1.000000000000'),
      row('-2.000000000000', '-4.000000000000', '-0.000000000001'), row('-1.000000000000', '-4.000000000000', '0.000000000000'), row('3.000000000000'), row(null)];
    expect(view.yearsVerdict(rows)).toBe('Різниця додатна в 3 з 7 років, 95% інтервал вище нуля — в 1, нижче нуля — в 1.');
  });
  it('says nothing the counts do not', () => {
    const {years} = parseHypothesisDetail(several.twenty, setups);
    expect(view.yearsVerdict(years!)).toMatch(/^Різниця додатна в \d+ з 20 років, 95% інтервал вище нуля — в \d+, нижче нуля — в \d+\.$/);
    expect(view.yearsVerdict(years!)).not.toMatch(/стабільн|перева|прибут/i);
  });
  it('leads back to the years after a refusal or a stop', () => {
    const {error_code, message} = several.incomplete.data;
    const gaps = view.endedRun(error_code, message, false, true);
    expect(gaps.text).toBe(message + '.');
    expect(gaps.text).toMatch(/2005 \(\d+%\)/);
    expect(gaps.actions).toEqual(['years']);
    expect(view.endedRun(error_code, message, true, true).actions).toEqual(['years', 'm1']);
    expect(view.endedRun('study_timeout', null, false, true).text).toContain('Один із років рахувався понад хвилину');
    expect(view.endedRun('study_timeout', null, false).actions).toEqual(['period']);
    const missing = view.rejectedLaunch(refused('years_not_loaded', 409, '2002, 2003'), false);
    expect([missing.text, missing.actions]).toEqual(['Немає даних за 2002, 2003. Оновіть список даних і виберіть роки ще раз.', ['catalog', 'years']]);
    expect(view.rejectedLaunch(refused('years_not_loaded'), false).text).toBe('Оновіть список даних і виберіть роки ще раз.');
  });
});

describe('a long life', () => {
  const both = parseSetups(longLife.setups), [, , fvg2, sweep2] = both, pair: Timeframes = {zone_tf_s: 3600, observation_tf_s: 300};
  it('shows a wait in setup candles as hours of an open market', () => {
    const [wait, next] = parameterFields(fvg2);
    expect(view.parameterHint(wait, '24', pair)).toBe('24 свічки · 24 год торгів. Скільки свічок 1 год зона чекає на повернення ціни');
    expect(view.parameterHint(next, '12', pair)).toMatch(/^= 1 год · /);
    expect(view.parameterText(parameterFields(sweep2)[0], {sweep_bars: 288}, {zone_tf_s: 300, observation_tf_s: 60})).toBe('288 свічок · 24 год торгів');
  });
  it('shows a wait of days, weeks and months by the calendar', () => {
    const [wait] = parameterFields(fvg2), text = (zone_tf_s: Timeframes['zone_tf_s'], bars: number) => view.parameterText(wait, {return_bars: bars}, {zone_tf_s, observation_tf_s: 900});
    expect([text(86400, 20), text(604800, 12), text(2592000, 6)]).toEqual(['20 свічок · 20 торгових днів', '12 свічок · 12 тижнів', '6 свічок · 6 місяців']);
    expect([text(86400, 1), text(604800, 3), text(2592000, 1)]).toEqual(['1 свічка · 1 торговий день', '3 свічки · 3 тижні', '1 свічка · 1 місяць']);
  });
  it('says what a wait counts in natural words, and in the earlier ones up to 8 hours', () => {
    const hint = (setup: typeof fvg2, zone_tf_s: Timeframes['zone_tf_s']) => view.parameterHint(parameterFields(setup)[0], '20', {zone_tf_s, observation_tf_s: 900}).split('. ')[1];
    expect(([28800, 86400, 604800, 2592000] as const).map(tf => hint(fvg2, tf))).toEqual(['8 год', 'денних', 'тижневих', 'місячних'].map((name, i) =>
      `Скільки ${i ? `${name} свічок` : `свічок ${name}`} зона чекає на повернення ціни`));
    expect(([28800, 86400, 604800, 2592000] as const).map(tf => hint(sweep2, tf))).toEqual(['8 год', 'денних', 'тижневих', 'місячних'].map((name, i) =>
      `Скільки ${i ? `${name} свічок` : `свічок ${name}`} рівень чекає на ціну`));
  });
  it('names an earlier version and only it', () => {
    expect(both.map(setup => view.versionName(setup)).map(name => name.endsWith('попередні правила'))).toEqual([true, true, false, false]);
  });
  it('says only what is not zero, and where the history begins', () => {
    const {summary, historyFrom, request} = parseHypothesisDetail(longLife.detail, both);
    expect(view.lifeFacts(summary)).toEqual([['Перейшло з минулого періоду', 2], ['З пропуском котирувань понад 5 хв', 14]]);
    expect(view.lifeFacts({...summary, long: {carried_in: 0, long_gaps: {cases: 0, entries: 0}}})).toEqual([]);
    expect(view.lifeFacts(first.summary)).toEqual([]);
    expect(view.shortHistory(historyFrom!, request.start_us)).toMatch(/^Дані до періоду є лише з 18\.12\.2024/);
    expect(view.shortHistory(request.start_us, request.start_us)).toMatch(/^Даних до початку періоду немає\./);
  });
  it('is ended by a closure only after the entry', () => {
    expect(view.outcomeNote(fvg2, 'market_closed')).toBe('Ринок закрився, коли вхід був відкритий');
    expect(view.outcomeNote(fvg, 'market_closed')).toBe('Випадок не переходить через закриття ринку');
  });
});
