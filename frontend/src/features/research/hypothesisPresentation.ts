import { defaultReturnBars, hundredths, type Direction, type HypothesisBody, type HypothesisGrid, type HypothesisSummary, type Outcome, type SavedRules,
  type Step, outcomes, steps, type ZoneTimeframe } from '../../api/hypotheses';
import { TICKS } from '../../api/fxSeries';
import { requestFailure } from './LoadFailure';
import { fxDate } from './fxPresentation';
import { typicalParameters } from './hypothesisForm';
import { count, horizon, plural } from './presentation';

export const zoneLabel = (zone: ZoneTimeframe) => zone === 3600 ? '1 год' : '5 хв';
export const directionName = (value: Direction) => value === 'long' ? 'Long' : 'Short';
export const directionLabel = (value: Direction) => value === 'long' ? 'Long · вгору' : 'Short · вниз';

/** «01.01–31.12.2025»; the period end is exclusive. */
export function periodLabel(start_us: string, end_us: string): string {
  const from = fxDate(BigInt(start_us)), to = fxDate(BigInt(end_us) - 1n);
  return from === to ? to : `${from.slice(6) === to.slice(6) ? from.slice(0, 5) : from}–${to}`;
}
type Described = Pick<HypothesisBody, 'direction' | 'zone_tf_s' | 'series_family' | 'start_us' | 'end_us'>;
export const runTitle = (symbol: string, run: Described) =>
  `${symbol} · ${directionName(run.direction)} · зона ${zoneLabel(run.zone_tf_s)}`;
export const runPeriod = (run: Described) => periodLabel(run.start_us, run.end_us);
export const sourceName = (run: Pick<Described, 'series_family'>) => run.series_family === TICKS ? 'тіки' : 'хвилинні бари MT5';

/** Only what differs from the usual parameters; null when nothing does. */
export function changedParameters({zone_tf_s, parameters: p}: {zone_tf_s: ZoneTimeframe; parameters: SavedRules}): string | null {
  const usual = typicalParameters, [n, d] = usual.wick.split('/').map(Number);
  const changed = [
    p.return_bars !== null && p.return_bars !== defaultReturnBars(zone_tf_s) && `чекати повернення ${count(p.return_bars)}`,
    p.rejection_bars !== Number(usual.rejectionBars) && `чекати відбиття ${count(p.rejection_bars)}`,
    p.target_bars !== Number(usual.targetBars) && `чекати цілі ${count(p.target_bars)}`,
    (p.swing_left !== Number(usual.swingLeft) || p.swing_right !== Number(usual.swingRight)) && `Swing ${p.swing_left} / ${p.swing_right}`,
    p.wick_numerator * d !== p.wick_denominator * n && `тінь від ${p.wick_numerator}/${p.wick_denominator}`,
  ].filter(text => text !== false);
  return changed.length ? changed.join(' · ') : null;
}

export const noZones = 'Зон не знайдено';
/** The history line: how many of all zones reached the target. */
export const reachedOf = ({candidates, reached}: {candidates: number; reached: number}) =>
  candidates === 0 ? noZones : `Ціль: ${count(reached)} з ${count(candidates)} (${share(reached, candidates)})`;
/** After «з», «від» and «для». */
export const zonesGenitive = (n: number) => `${count(n)} ${plural(n, 'зони', 'зон', 'зон')}`;

/** A share of all zones: one decimal, half-up in integers; «0%» and «100%» only when they are exact. */
export function share(part: number, all: number): string {
  if (all === 0) return '—';
  if (part === 0) return '0%';
  if (part === all) return '100%';
  const tenths = Math.floor((2000 * part + all) / (2 * all));
  if (tenths === 0) return '< 0,1%';
  return tenths >= 1000 ? '> 99,9%' : `${Math.floor(tenths / 10)},${tenths % 10}%`;
}

const decimal = (value: bigint) => {
  const part = String(value % 100n).padStart(2, '0').replace(/0+$/, '');
  return `${count(Number(value / 100n))}${part ? ',' + part : ''}`;
};
/** «3 бари · 15 хв»: one bar is a five-minute candle; minutes stay minutes above an hour. */
export function barsToTarget(value: string): string {
  const bars = hundredths(value), whole = Number(bars / 100n);
  const noun = bars % 100n ? 'бара' : plural(whole, 'бар', 'бари', 'барів');
  return `${decimal(bars)} ${noun} · ${decimal(bars * 5n)} хв`;
}
export const windowText = (bars: number) =>
  `${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')} · ${barsDuration(bars)}`;
export const barsDuration = (bars: number) => horizon(String(BigInt(bars) * 300_000_000n));

export const stepLabels: Record<Step, string> = {
  await_return: 'Зона FVG', await_rejection: 'Повернення до зони', confirmed: 'Відбиття', tracking: 'Ціль визначено', reached: 'Ціль досягнуто',
};
export const outcomeLabels: Record<Outcome, {name: string; note: string}> = {
  reached: {name: 'Ціль досягнуто', note: 'Ціна дійшла до вибраного Swing'},
  invalidated: {name: 'Злам зони', note: 'Свічка закрилася за дальньою межею зони'},
  expired: {name: 'Час вийшов', note: 'Наступний крок не стався за відведені свічки'},
  no_target: {name: 'Без цілі', note: 'Відбиття було, але придатного Swing немає'},
  market_closed: {name: 'Ринок закрився', note: 'Зона не переходить через закриття ринку'},
  ambiguous: {name: 'Неоднозначно', note: 'Порядок руху всередині свічки невідомий'},
  unknown: {name: 'Невідомо', note: 'Бракує даних для висновку'},
  censored: {name: 'Обірвано', note: 'Період закінчився раніше за зону'},
};
export const resultLimits = [
  'Немає контрольної групи: невідомо, як часто ціна доходить до таких рівнів без цієї послідовності.',
  'Спред і виконання угод не враховано.',
  'Прибуток не обчислюється.',
  'Зони можуть перетинатися в часі, тож це не окремі незалежні випадки.',
];

export function funnel({candidates, reached_state}: HypothesisSummary) {
  return steps.map((step, i) => {
    const zones = reached_state[step], next = steps[i + 1];
    return {step, label: stepLabels[step], zones, share: share(zones, candidates), lost: next ? zones - reached_state[next] : null};
  });
}
export function headline({candidates, terminal}: HypothesisSummary): string {
  const first = `Ціна дійшла до цілі у ${count(terminal.reached)} з ${zonesGenitive(candidates)} (${share(terminal.reached, candidates)}).`;
  const others = outcomes.filter(key => key !== 'reached');
  const most = Math.max(...others.map(key => terminal[key])), leaders = others.filter(key => terminal[key] === most);
  if (most === 0 || leaders.length > 1) return first;
  const name = outcomeLabels[leaders[0]].name;
  return `${first} Найчастіший інший підсумок — ${name[0].toLowerCase()}${name.slice(1)}: ${count(most)} (${share(most, candidates)}).`;
}

/** Rounded down, so 90% on screen is never less than 90% in the data. */
export function coveredPercent({usable_bars, session_bars}: HypothesisGrid): string {
  const tenths = Math.floor(1000 * usable_bars / session_bars);
  return `${Math.floor(tenths / 10)},${tenths % 10}%`;
}
export const weakestGrid = (grids: HypothesisGrid[]) => grids.reduce((least, grid) =>
  grid.usable_bars * least.session_bars < least.usable_bars * grid.session_bars ? grid : least);

// ---- problems: title, text and the actions offered next to them
export type HypothesisAction = 'recheck' | 'repeat' | 'form' | 'period' | 'm1' | 'ticks' | 'catalog' | 'history' | 'refresh-history' | 'reload' | 'first-page';
export type HypothesisProblem = {
  title: string; text: string; tone: 'error' | 'warning' | 'neutral'; code: string | null; actions: HypothesisAction[];
};
const COVERAGE = 'fx_study_insufficient_coverage';
const problem = (title: string, text: string, code: string | null, actions: HypothesisAction[],
  tone: HypothesisProblem['tone'] = 'error'): HypothesisProblem => ({title, text, tone, code, actions});
const coverageProblem = (note: string | null, actions: HypothesisAction[]) =>
  problem('Забагато пропусків у даних', note ? /[.!?]$/.test(note) ? note : note + '.' : 'Недостатньо повних даних за період.',
    COVERAGE, actions, 'warning');
const changedData = (code: string, actions: HypothesisAction[]) =>
  problem('Дані змінилися або недоступні', 'Оновіть список даних і перевірте період ще раз.', code, actions, 'warning');
const invalidParameters = (actions: HypothesisAction[]) =>
  problem('Параметри не прийнято', 'Сервер не прийняв параметри. Перевірте період і додаткові параметри.', 'invalid_parameters', actions);
const codeOf = (error: unknown) => {
  const {code, message} = requestFailure(error);
  return {code: code ?? null, message, note: error instanceof Object && 'note' in error && typeof error.note === 'string' ? error.note : null};
};

export const gappedTicks = problem('Тіки завантажено з проміжками', 'Між файлами тіків є проміжки, тому це джерело не вибрано автоматично. ' +
  'Де даних бракує, зона отримає стан «Невідомо».', null, ['ticks'], 'warning');

/** A preflight refusal; `m1` when minute bars cover the period the ticks do not. */
export function refusalProblem(reason: string, message: string | null, m1: boolean): HypothesisProblem {
  if (reason === COVERAGE) return coverageProblem(message, m1 ? ['period', 'm1'] : ['period']);
  if (reason === 'fx_m1_revision_unavailable' || reason === 'study_unavailable') return changedData(reason, ['catalog']);
  return problem('Запуск недоступний', 'Сервер не дозволив запуск для вибраних даних.', reason, ['recheck'], 'warning');
}
export function checkProblem(error: unknown, m1: boolean): HypothesisProblem {
  const {code, message, note} = codeOf(error);
  if (code === 'job_busy') return problem('Сервер досліджень зайнятий', 'Повторіть перевірку пізніше.', code, ['recheck'], 'warning');
  if (code === 'invalid_parameters') return invalidParameters([]);
  if (code === COVERAGE || code === 'fx_m1_revision_unavailable' || code === 'study_unavailable') return refusalProblem(code, note, m1);
  return problem('Дані не перевірено', message, code, ['reload']);
}
/** The launch was refused before anything was created. */
export function rejectedLaunch(error: unknown, m1: boolean): HypothesisProblem {
  const {code, message, note} = codeOf(error);
  switch (code) {
    case 'job_busy': return problem('Сервер досліджень зайнятий', 'Запуск не створено, параметри збережено.', code, ['repeat', 'form'], 'warning');
    case COVERAGE: return coverageProblem(note, m1 ? ['period', 'm1'] : ['period']);
    case 'study_unavailable': return changedData(code, ['catalog', 'form']);
    case 'study_job_limit': return problem('Вичерпано ліміт запусків', 'Досягнуто 1 000 запусків гіпотез. ' +
      'Нові недоступні, збережені результати відкриваються як раніше.', code, ['form']);
    case 'disk_capacity': case 'disk_free_floor':
      return problem('Замало вільного місця на диску', 'Звільніть місце й повторіть запуск.', code, ['repeat', 'form']);
    case 'invalid_parameters': return invalidParameters(['form']);
    default: return problem('Запуск не створено', message, code, ['repeat', 'form']);
  }
}
export const conflictingLaunch = problem('Збережений запит не збігається', 'Збережений запит не збігається з тим, що отримав сервер. ' +
  'Другий запуск не створено.', 'idempotency_conflict', ['refresh-history', 'form']);
export const damagedRequest = problem('Збережений запит пошкоджено', 'Стан запуску відновити не вдалося. Нічого не надіслано. ' +
  'Якщо запуск був створений, його результат з’явиться в історії.', null, ['form']);
export const unknownLaunch = (error: unknown) => problem('Невідомо, чи запуск створено',
  'Повторіть той самий запит. Якщо запуск уже є, другий не з’явиться.', error === null ? null : codeOf(error).code, ['repeat'], 'warning');

/** A run that ended without a result. */
export function endedRun(code: string | null, message: string | null, m1: boolean): HypothesisProblem {
  switch (code) {
    case COVERAGE: return coverageProblem(message, m1 ? ['period', 'm1'] : ['period']);
    case 'study_timeout': return problem('Розрахунок зупинено', 'Він тривав понад хвилину, тому сервер його зупинив. ' +
      'Виберіть коротший період.', code, ['period']);
    case 'cancelled': return problem('Запуск скасовано', 'Результат не збережено.', code, ['form'], 'neutral');
    case 'process_interrupted': return problem('Запуск перервано', 'Застосунок закрили під час розрахунку. Результат не збережено.', code, ['form'], 'warning');
    case 'restored_interrupted': return problem('Запуск перервано', 'Дані відновлено з копії, зробленої під час розрахунку. ' +
      'Результат не збережено.', code, ['form'], 'warning');
    case 'disk_capacity': case 'disk_free_floor':
      return problem('Замало вільного місця на диску', 'Звільніть місце й повторіть запуск.', code, ['form']);
    default: return problem('Гіпотезу не пораховано', 'Сервер зупинив розрахунок через помилку. Результат не збережено.', code, ['form']);
  }
}
export function resultProblem(error: unknown): HypothesisProblem {
  const {code, message} = codeOf(error);
  if (code === 'study_unavailable') return problem('Результат недоступний', 'Файли цього запуску відсутні або пошкоджені, тому чисел не ' +
    'показуємо. Гіпотезу можна запустити ще раз.', code, ['history', 'reload']);
  if (code === 'not_found') return problem('Результат не знайдено', 'Збережений запуск не знайдено.', code, ['history']);
  return problem('Не вдалося показати результат', code === 'invalid_response' ? message + ' Чисел не показуємо.' : message, code, ['history', 'reload']);
}
export function historyProblem(error: unknown): HypothesisProblem {
  const {code, message} = codeOf(error);
  if (code === 'invalid_cursor') return problem('Не вдалося завантажити історію', 'Сторінка історії застаріла.', code, ['first-page'], 'warning');
  return problem('Не вдалося завантажити історію', code === 'invalid_response' || code === 'study_unavailable' || code === 'internal_error'
    ? 'Збережені результати не змінено. Повторіть запит.' : message, code, ['reload']);
}
