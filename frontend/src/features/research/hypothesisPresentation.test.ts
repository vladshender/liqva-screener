import { describe, expect, it } from 'vitest';
import { ApiError } from '../../api/client';
import gbpusd from '../../api/fixtures/hypothesis/summary-gbpusd.json';
import { hypothesisSummary, outcomes } from '../../api/hypotheses';
import * as view from './hypothesisPresentation';

const plain = (text: string) => text.replace(/\u00a0/g, ' ');
const summary = hypothesisSummary(gbpusd);
const refused = (code: string, status = 409, note: string | null = null) => new ApiError(code, status, 0, note);

describe('hypothesis numbers', () => {
  it('shows every step as a share of all zones with its losses', () => {
    expect(view.funnel(summary).map(row => [row.label, row.zones, row.share, row.lost])).toEqual([
      ['Зона FVG', 8200, '100%', 2651], ['Повернення до зони', 5549, '67,7%', 4295], ['Відбиття', 1254, '15,3%', 51],
      ['Ціль визначено', 1203, '14,7%', 636], ['Ціль досягнуто', 567, '6,9%', null]]);
    expect(outcomes.map(key => view.share(summary.terminal[key], summary.candidates))).toEqual(
      ['6,9%', '66,5%', '24,3%', '0,6%', '1,0%', '< 0,1%', '0,7%', '0%']);
  });
  it.each([[0, 0, '—'], [0, 5, '0%'], [5, 5, '100%'], [4, 8200, '< 0,1%'], [5, 10000, '0,1%'], [9994, 10000, '99,9%'], [9995, 10000, '> 99,9%'],
    [1, 8, '12,5%'], [1, 3, '33,3%'], [2, 3, '66,7%']])('share of %i in %i is %s', (part, all, text) => expect(view.share(part, all)).toBe(text));
  it('names the most frequent other end only when it is the only one', () => {
    expect(plain(view.headline(summary))).toBe('Ціна дійшла до цілі у 567 з 8 200 зон (6,9%). Найчастіший інший підсумок — злам зони: 5 450 (66,5%).');
    const tie = {...summary, terminal: {...summary.terminal, expired: 5450}};
    expect(view.headline(tie)).not.toContain('Найчастіший');
    const only = {...summary, candidates: 21, terminal: {...Object.fromEntries(outcomes.map(key => [key, 0])), reached: 21} as typeof summary.terminal};
    expect(view.headline(only)).toBe('Ціна дійшла до цілі у 21 з 21 зони (100%).');
  });
  it.each([['1', '1 бар · 5 хв'], ['3', '3 бари · 15 хв'], ['6', '6 барів · 30 хв'], ['1.75', '1,75 бара · 8,75 хв'], ['2.5', '2,5 бара · 12,5 хв'],
    ['21', '21 бар · 105 хв'], ['11', '11 барів · 55 хв'], ['3.00', '3 бари · 15 хв']])('time %s', (value, text) => expect(view.barsToTarget(value)).toBe(text));
  it.each([[1, '1 зони'], [2, '2 зон'], [5, '5 зон'], [11, '11 зон'], [21, '21 зони'],
    [564, '564 зон'], [8200, '8 200 зон']])('declines %i zones', (n, genitive) => {
    expect(plain(view.zonesGenitive(n))).toBe(genitive);
  });
  it.each([[8178, 566, 'Ціль: 566 з 8 178 (6,9%)'], [564, 0, 'Ціль: 0 з 564 (0%)'], [1, 1, 'Ціль: 1 з 1 (100%)'], [0, 0, 'Зон не знайдено']])(
    'a history line for %i zones, %i reached', (candidates, reached, text) => expect(plain(view.reachedOf({candidates, reached}))).toBe(text));
  const usual = {return_bars: null, rejection_bars: 12, target_bars: 96, swing_left: 2, swing_right: 2, wick_numerator: 1, wick_denominator: 2};
  it.each<[string, 300 | 3600, Partial<Record<keyof typeof usual, number | null>>, string | null]>([
    ['nothing', 300, {}, null], ['the usual return of a 5-minute zone', 300, {return_bars: 48}, null],
    ['the usual return of an hour zone', 3600, {return_bars: 288}, null], ['the return of the other zone', 3600, {return_bars: 48}, 'чекати повернення 48'],
    ['the same return for five minutes', 300, {return_bars: 288}, 'чекати повернення 288'], ['an equal shadow', 300, {wick_numerator: 2, wick_denominator: 4}, null],
    ['two parameters', 300, {target_bars: 48, swing_left: 3, swing_right: 3}, 'чекати цілі 48 · Swing 3 / 3'], ['one side of Swing', 300, {swing_right: 4}, 'Swing 2 / 4'],
    ['the rest', 300, {return_bars: 2880, rejection_bars: 6, wick_numerator: 0}, 'чекати повернення 2 880 · чекати відбиття 6 · тінь від 0/2'],
  ])('names what was changed: %s', (_name, zone_tf_s, changes, text) => {
    const value = view.changedParameters({zone_tf_s, parameters: {...usual, ...changes} as Parameters<typeof view.changedParameters>[0]['parameters']});
    expect(value && plain(value)).toBe(text);
  });
  it('rounds the covered share down and picks the weaker grid', () => {
    const grid = {profile: 'fx-study-bar-admission-v1', release_policy: 'fx-monotone-bar-release-v1', calendar: 'fx-market-calendar-v1',
      gap_rule: 'fx-gap-rule-v1', warmup_start_us: '0'} as const;
    const five = {...grid, timeframe_s: 300 as const, session_bars: 1000, usable_bars: 999}, hour = {...grid, timeframe_s: 3600 as const, session_bars: 1000, usable_bars: 986};
    expect(view.coveredPercent({...five, session_bars: 10000, usable_bars: 9999})).toBe('99,9%');
    expect(view.coveredPercent(view.weakestGrid([five, hour]))).toBe('98,6%');
  });
  it('describes the period and the waits', () => {
    expect(view.periodLabel('1735689600000000', '1767225600000000')).toBe('01.01–31.12.2025');
    expect(view.windowText(48)).toBe('48 свічок · 4 год');
    expect(view.barsDuration(288)).toBe('24 год');
  });
});

describe('hypothesis problems', () => {
  const words = ({title, text, actions}: view.HypothesisProblem) => [title, text, actions];
  it('explains a refused check', () => {
    expect(words(view.checkProblem(refused('job_busy'), false))).toEqual(['Сервер досліджень зайнятий', 'Повторіть перевірку пізніше.', ['recheck']]);
    expect(words(view.refusalProblem('fx_study_insufficient_coverage', 'Недостатньо повних даних за період (84% з потрібних 90%)', true)))
      .toEqual(['Забагато пропусків у даних', 'Недостатньо повних даних за період (84% з потрібних 90%).', ['period', 'm1']]);
    expect(words(view.refusalProblem('fx_m1_revision_unavailable', null, false)))
      .toEqual(['Дані змінилися або недоступні', 'Оновіть список даних і перевірте період ще раз.', ['catalog']]);
    expect(view.checkProblem(refused('invalid_parameters', 422), false).text).toBe('Сервер не прийняв параметри. Перевірте період і додаткові параметри.');
    expect(view.checkProblem(new ApiError('rate_limited', 429, 7), false)).toMatchObject({text: 'Сервер зайнятий, повторіть через 7 с.', actions: ['reload']});
    expect(view.checkProblem(new DOMException('late', 'TimeoutError'), false).text).toBe('Сервер не відповів вчасно. Повторіть запит.');
  });
  it.each<[string, string, view.HypothesisAction[]]>([
    ['job_busy', 'Запуск не створено, параметри збережено.', ['repeat', 'form']],
    ['study_unavailable', 'Оновіть список даних і перевірте період ще раз.', ['catalog', 'form']],
    ['study_job_limit', 'Досягнуто 1 000 запусків гіпотез. Нові недоступні, збережені результати відкриваються як раніше.', ['form']],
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
    ['study_unavailable', 'Гіпотезу не пораховано', 'Сервер зупинив розрахунок через помилку. Результат не збережено.'],
    ['study_timeout', 'Розрахунок зупинено', 'Він тривав понад хвилину, тому сервер його зупинив. Виберіть коротший період.'],
    ['process_interrupted', 'Запуск перервано', 'Застосунок закрили під час розрахунку. Результат не збережено.'],
    ['restored_interrupted', 'Запуск перервано', 'Дані відновлено з копії, зробленої під час розрахунку. Результат не збережено.'],
    ['cancelled', 'Запуск скасовано', 'Результат не збережено.'],
  ])('explains an ended run: %s', (code, title, text) => expect(view.endedRun(code, null, false)).toMatchObject({title, text}));
  it('explains a result and a history that cannot be shown', () => {
    expect(words(view.resultProblem(refused('study_unavailable')))).toEqual(['Результат недоступний',
      'Файли цього запуску відсутні або пошкоджені, тому чисел не показуємо. Гіпотезу можна запустити ще раз.', ['history', 'reload']]);
    expect(view.resultProblem(refused('not_found', 404))).toMatchObject({text: 'Збережений запуск не знайдено.', actions: ['history']});
    expect(view.resultProblem(Error('invalid_response')).text).toContain('Чисел не показуємо.');
    expect(view.historyProblem(refused('invalid_cursor', 400))).toMatchObject({text: 'Сторінка історії застаріла.', actions: ['first-page']});
    expect(view.historyProblem(refused('internal_error', 500)).text).toBe('Збережені результати не змінено. Повторіть запит.');
  });
});
