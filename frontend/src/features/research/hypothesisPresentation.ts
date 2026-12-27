import { byCalendar, type Condition, FIRST_SETUP, hundredths, longLife, pointUnits, UnknownSetup, type Direction, type HypothesisBody, type HypothesisComparison, type HypothesisGrid,
  levelRefusals, type HypothesisOverview, type HypothesisSummary, type LevelWindows, type Outcome, type Setup, type Timeframes, type Trials, type EntryTimeframe, type ZoneTimeframe } from '../../api/hypotheses';
import { TICKS } from '../../api/fxSeries';
import { ApiError } from '../../api/client';
import type { ChosenPlan } from '../../api/hypothesisTrades';
import { requestFailure } from './LoadFailure';
import { fxDate } from './fxPresentation';
import { calendarCandles, changedParameters, changedPlan, followsTimeframe, isWindow, parameterValue, planOf, planValue, quoted, shownFields, shownParameters, timeframeLabel, usesOf, usualText,
  type HypothesisFields, type ParameterField } from './hypothesisForm';
import { rulesShort } from './hypothesisEntry';
import { changedLayers } from './hypothesisLayers';
import { count, horizon, plural, readableUtc } from './presentation';

/** «4 год → 15 хв», always both; «вхід 5 хв» when neither the setup nor the target reads the setup timeframe. */
export const timeframesLabel = (setup: Setup | undefined, plan: ChosenPlan | null | undefined, {zone_tf_s: zone, observation_tf_s: entry}: Timeframes) =>
  usesOf(setup, plan?.id ?? null).setup_timeframe ? `${timeframeLabel(zone)} → ${timeframeLabel(entry)}` : `вхід ${timeframeLabel(entry)}`;
export const directionName = (value: Direction) => value === 'long' ? 'Long' : 'Short';
export const directionLabel = (value: Direction) => value === 'long' ? 'Long · вгору' : 'Short · вниз';

/** «01.01–31.12.2025»; the period end is exclusive. */
export function periodLabel(start_us: string, end_us: string): string {
  const from = fxDate(BigInt(start_us)), to = fxDate(BigInt(end_us) - 1n);
  return from === to ? to : `${from.slice(6) === to.slice(6) ? from.slice(0, 5) : from}–${to}`;
}
/** Years in a row are a range: «2023–2025»; the others are listed: «2019, 2021, 2024». */
const yearRuns = (years: number[]) => years.reduce<number[][]>((runs, year) => {
  const last = runs.at(-1);
  if (last?.at(-1) === year - 1) last.push(year); else runs.push([year]);
  return runs;
}, []).map(run => run.length > 1 ? `${run[0]}–${run.at(-1)}` : String(run[0]));
export const yearsText = (years: number[]) => yearRuns(years).join(', ');
export const yearsCount = (n: number) => `${count(n)} ${plural(n, 'рік', 'роки', 'років')}`;
/** For one line of a list; the full text is shown next to it when this one is shorter. */
export function yearsShort(years: number[]): string {
  const runs = yearRuns(years);
  return runs.length <= 4 ? runs.join(', ') : `${runs.slice(0, 2).join(', ')} … ${runs.at(-1)} (${yearsCount(years.length)})`;
}
type Described = Pick<HypothesisBody, 'direction' | keyof Timeframes | 'series_family' | 'start_us' | 'end_us' | 'years'>;
export const runTitle = (symbol: string, setup: Setup | undefined, run: Described & {plan?: ChosenPlan | null}) =>
  `${symbol} · ${directionName(run.direction)} · ${timeframesLabel(setup, run.plan, run)}`;
export const setupOf = (setups: Setup[], id: string = FIRST_SETUP) => setups.find(s => s.id === id);
/** The name from the catalogue, or the id of a setup it no longer has. */
export const EARLIER = 'попередні правила';
/** «ціль 3R»: the short name of a plan with its numbers, or the id of one the catalogue does not have. */
export const planText = (setup: Setup, {id, parameters}: ChosenPlan) =>
  planOf(setup, id)?.short.replace(/\{([^}]*)\}/g, (_, name: string) => count(parameters[name])) ?? id;
/** «Зняття ліквідності · ціль 3R»: with a plan the name tells the formation only, the target belongs to the plan. */
export const ruleName = (setup: Setup, plan: ChosenPlan | null | undefined) =>
  plan ? `${(setup.formation ?? setup).name} · ${planText(setup, plan)}` : setup.name;
/** Both versions of a setup have one name, so the earlier one always says that its rules are not the current ones. */
export const versionName = (setup: Setup, plan?: ChosenPlan | null) => setup.current ? ruleName(setup, plan) : `${ruleName(setup, plan)} · ${EARLIER}`;
export const setupName = (setups: Setup[], id: string = FIRST_SETUP, plan?: ChosenPlan | null) => {
  const setup = setupOf(setups, id);
  return setup ? versionName(setup, plan) : [id, plan?.id].filter(Boolean).join(' · ');
};
/** Above everything that was tried with a setup, whatever the plan was. */
export const formationName = (setups: Setup[], id: string) => {
  const setup = setups.find(s => s.id === id);
  return setup?.formation && setup.current ? setup.formation.name : setupName(setups, id);
};
/** The steps of a case. With a plan the setup ends at its entry: the last two steps are about a target of its own. */
export const stepsOf = ({steps}: Setup, planned: boolean) => planned ? steps.slice(0, -2) : steps;
/** The numbers of a run that are not the usual ones: of the setup, of the plan and of the larger timeframes. */
export const changedText = (run: HypothesisOverview, conditions: Condition[]) =>
  [changedParameters(run.setup, run, run.parameters, run.plan?.id ?? null), changedPlan(run.setup, run.plan), changedLayers(run.context, conditions)].filter(Boolean).join(' · ');
/** Under the name of one of the last runs. Whatever makes two runs different stands here, but for which numbers were changed. */
export const latestText = (run: HypothesisOverview, conditions: Condition[]): string[] => [`${runTitle(run.symbol, run.setup, run)} · ${runPeriod(run)}`,
  [rulesShort(run, conditions), changedText(run, conditions) && 'змінено параметри'].filter(Boolean).join(' · ')].filter(Boolean);
export const runPeriod = (run: Described) => run.years ? yearsShort(run.years) : periodLabel(run.start_us, run.end_us);
export const sourceName = (run: Pick<Described, 'series_family'>) => run.series_family === TICKS ? 'тіки' : 'хвилинні бари MT5';

export const noCases = 'Випадків не знайдено';
export const casesText = (n: number) => `${count(n)} ${plural(n, 'випадок', 'випадки', 'випадків')}`;
/** After «з», «від» and «для». */
export const casesGenitive = (n: number) => `${count(n)} ${plural(n, 'випадку', 'випадків', 'випадків')}`;
export const entriesGenitive = (n: number) => `${count(n)} ${plural(n, 'порівняного входу', 'порівняних входів', 'порівняних входів')}`;
export function headline({candidates, reached_state: {tracking}}: HypothesisSummary): string {
  // «З 773» reads as 3 773.
  return `Із ${casesGenitive(candidates)} до входу ${tracking ? `${plural(tracking, 'дійшов', 'дійшли', 'дійшли')} ${count(tracking)}` : 'не дійшов жоден'}`;
}
/** The history line. A share of all cases is shown only for runs without a comparison: it does not compare between setups. */
export function savedSummary({candidates, reached, comparison}: Pick<HypothesisOverview, 'candidates' | 'reached' | 'comparison'>): string {
  if (candidates === 0) return noCases;
  if (reached === null) return '—';
  if (!comparison) return `Ціль: ${count(reached)} з ${casesGenitive(candidates)} (${share(reached, candidates)})`;
  const {compared, difference_pp, difference_ci_low_pp: low, difference_ci_high_pp: high} = comparison;
  if (difference_pp === null) return 'Немає входів для порівняння';
  return `Входів ${count(compared)} · ` + (low === null || high === null ? 'замало днів' :
    `різниця з випадковими ${points(difference_pp)} в. п. (від ${points(low)} до ${points(high)})`);
}

/** A share: one decimal, half-up in integers; «0%» and «100%» only when they are exact. */
export function share(part: number, all: number): string {
  if (all === 0) return '—';
  if (part === 0) return '0%';
  if (part === all) return '100%';
  const tenths = Math.floor((2000 * part + all) / (2 * all));
  if (tenths === 0) return '< 0,1%';
  return tenths >= 1000 ? '> 99,9%' : `${Math.floor(tenths / 10)},${tenths % 10}%`;
}

/** Percentage points: one decimal, half-up. A value that would look like zero is told by its first digit that is not one, with its sign: «+0,05». */
export function points(value: string): string {
  const units = pointUnits(value), size = units < 0n ? -units : units, sign = units < 0n ? '−' : '';
  if (units === 0n) return '0';
  // The units are twelve decimals.
  const rounded = (digits: number) => { const step = 10n ** BigInt(12 - digits); return (2n * size + step) / (2n * step); };
  let digits = 1;
  while (rounded(digits) === 0n) digits++;
  const shown = rounded(digits), scale = 10n ** BigInt(digits);
  return `${digits > 1 && !sign ? '+' : sign}${shown / scale},${String(shown % scale).padStart(digits, '0')}`;
}
/** What the comparison says, decided on the exact values of the answer. */
export function verdict(comparison: HypothesisComparison | null): string {
  if (!comparison) return 'Цей запуск збережено до появи порівняння. Щоб його побачити, запустіть сетап ще раз.';
  const {compared, days, difference_ci_low_pp: low, difference_ci_high_pp: high} = comparison;
  if (compared === 0) return 'Немає входів, які можна порівняти.';
  if (low === null || high === null) return `Замало днів із входами для висновку: ${count(days)}, потрібно щонайменше 30.`;
  if (pointUnits(low) > 0n) return 'Сетап доходив до цілі частіше, ніж випадкові входи. Це ще не доказ переваги: витрати не враховано, а один збіг можливий випадково.';
  if (pointUnits(high) < 0n) return 'Сетап доходив до цілі рідше, ніж випадкові входи.';
  return 'Різниці з випадковими входами не видно.';
}
/** How the years agree with each other, in counts only and on the exact values. */
export function yearsVerdict(rows: {comparison: HypothesisComparison | null}[]): string {
  const having = (key: 'difference_pp' | 'difference_ci_low_pp' | 'difference_ci_high_pp', fits: (units: bigint) => boolean) =>
    count(rows.filter(({comparison}) => { const value = comparison?.[key] ?? null; return value !== null && fits(pointUnits(value)); }).length);
  return `Різниця додатна в ${having('difference_pp', v => v > 0n)} з ${count(rows.length)} років, 95% інтервал вище нуля — ` +
    `в ${having('difference_ci_low_pp', v => v > 0n)}, нижче нуля — в ${having('difference_ci_high_pp', v => v < 0n)}.`;
}
/** An exact decimal of the answer, without the zeros at its end. */
export const exact = (value: string) => value.replace(/\.?0+$/, '').replace('.', ',') || '0';

const decimal = (value: bigint) => {
  const part = String(value % 100n).padStart(2, '0').replace(/0+$/, '');
  return `${count(Number(value / 100n))}${part ? ',' + part : ''}`;
};
/** «3 бари · 15 хв»: one bar is an entry candle; minutes stay minutes above an hour, and hours are hours. */
export function barsToTarget(value: string, entry: EntryTimeframe): string {
  const bars = hundredths(value), whole = Number(bars / 100n);
  const noun = bars % 100n ? 'бара' : plural(whole, 'бар', 'бари', 'барів');
  return `${decimal(bars)} ${noun} · ${entry === 3600 ? `${decimal(bars)} год` : `${decimal(bars * BigInt(entry / 60))} хв`}`;
}
export const windowText = (bars: number, entry: ZoneTimeframe) =>
  `${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')} · ${barsDuration(bars, entry)}`;
/** One parameter of a run, as the form names it. */
export const parameterText = (field: ParameterField, values: Record<string, number>, pair: Timeframes) => {
  const value = values[field.whole.name];
  return field.denominator ? `${value}/${values[field.denominator.name]}` : isWindow(field) ? waitText(field, value, pair) : count(value);
};
const calendarUnits: Partial<Record<ZoneTimeframe, [string, string, string]>> = {
  86400: ['торговий день', 'торгові дні', 'торгових днів'], 604800: ['тиждень', 'тижні', 'тижнів'], 2592000: ['місяць', 'місяці', 'місяців'],
};
/** «24 свічки · 24 год торгів»: a wait in setup candles counts only the hours of an open market; «12 свічок · 12 тижнів» by the calendar. */
const waitText = ({whole: {unit}}: ParameterField, bars: number, {zone_tf_s, observation_tf_s}: Timeframes) =>
  unit === 'setup' && calendarUnits[zone_tf_s] ? `${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')} · ${count(bars)} ${plural(bars, ...calendarUnits[zone_tf_s])}` :
    unit === 'setup' ? `${windowText(bars, zone_tf_s)} торгів` : windowText(bars, observation_tf_s);
/** Under a field of the form: what its number means, and the note of the catalogue. */
export const parameterHint = (field: ParameterField, value: string, pair: Timeframes) => {
  const candles = calendarCandles[pair.zone_tf_s];
  const note = (candles ? field.whole.note.replace('свічок {setup}', `${candles} свічок`) : field.whole.note)
    .replace('{setup}', timeframeLabel(pair.zone_tf_s)).replace('{entry}', timeframeLabel(pair.observation_tf_s));
  return !isWindow(field) ? note : field.whole.unit === 'setup' ? `${waitText(field, Number(value), pair)}. ${note}` :
    `= ${barsDuration(Number(value), pair.observation_tf_s)} · ${note}`;
};
/** «48 свічок по 5 хв (4 год)»: a usual value outside its field, where nothing else tells the candle. */
function usualPhrase(field: ParameterField, pair: Timeframes): string {
  const text = usualText(field, pair), bars = Number(text), setup = field.whole.unit === 'setup', tf = setup ? pair.zone_tf_s : pair.observation_tf_s;
  if (!isWindow(field)) return text;
  const candles = `${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')}`, calendar = setup && calendarUnits[tf];
  return calendar ? `${candles} (${count(bars)} ${plural(bars, ...calendar)})` : `${candles} по ${timeframeLabel(tf)} (${barsDuration(bars, tf)}${setup ? ' торгів' : ''})`;
}
/** The line of the data that is always in sight, and what stands inside the block. */
export const partialShort = (years: number[]) => `${yearsText(years)} ${years.length === 1 ? 'рік неповний' : 'роки неповні'}, запускати можна`;
export const PARTIAL = 'Запуск сам перевірить свічки. Якщо повних менше 90%, він зупиниться ще до розрахунку.';
/** Whether the file has a spread is known only after the run, so the line does not promise it. */
export const spreadText = (planned: boolean) => planned ? 'спред ураховано, якщо він є у файлі' : 'спред не враховано';
const lowerFirst = (text: string) => text[0].toLowerCase() + text.slice(1);
/** «чекати повернення 48 свічок по 5 хв (4 год)»: the usual values that follow the timeframes, for the collapsed line; null without any. */
export const followingUsual = (setup: Setup, fields: HypothesisFields): string | null => {
  const shown = shownFields(fields, setup);
  return shownParameters(setup, fields.plan).filter(field => followsTimeframe(field) && parameterValue(shown, field) === usualText(field, shown))
    .map(field => `${lowerFirst(field.label)} ${usualPhrase(field, shown)}`).join(' · ') || null;
};
/** Everything a choice moved besides itself, in one line: nothing in the form changes silently. `chosen` is the timeframe the user chose. */
export function movedText(setups: Setup[], before: HypothesisFields, next: HypothesisFields, chosen?: keyof Timeframes): string {
  const find = (id: string) => setups.find(s => s.id === id), old = find(before.setup), setup = find(next.setup), lines: string[] = [];
  if (!old || !setup) return '';
  const was = shownFields(before, old), now = shownFields(next, setup), entry = timeframeLabel(next.observation_tf_s), zone = timeframeLabel(next.zone_tf_s);
  if (chosen !== 'observation_tf_s' && next.observation_tf_s !== before.observation_tf_s) lines.push(before.observation_tf_s > now.zone_tf_s ?
    `Таймфрейм входу зменшено до ${entry}: він не може бути більшим за таймфрейм сетапу.` : `Таймфрейм входу тепер ${entry}: ${timeframeLabel(before.observation_tf_s)} тут недоступний.`);
  if (chosen !== 'zone_tf_s' && usesOf(setup, next.plan).setup_timeframe && next.zone_tf_s !== before.zone_tf_s) lines.push(before.zone_tf_s < next.observation_tf_s ?
    `Таймфрейм сетапу збільшено до ${zone}: він не може бути меншим за таймфрейм входу.` : `Таймфрейм сетапу зменшено до ${zone}: більший для цього сетапу недоступний.`);
  // The numbers of another setup are its own; what the user typed for the last one does not go with it.
  const moved = old !== setup ? [] : shownParameters(setup, next.plan).filter(({key}) => now.parameters[key] === undefined)
    .filter(field => usualText(field, was) !== usualText(field, now)).map(field => [field.label, `${usualPhrase(field, now)}, було ${usualPhrase(field, was)}`]);
  if (moved.length === 1) lines.push(`Типове ${quoted([moved[0][0]])} тепер ${moved[0][1]}.`);
  else if (moved.length) lines.push(`Типові значення тепер інші: ${moved.map(([label, text]) => `${lowerFirst(label)} — ${text}`).join('; ')}.`);
  const reset = [
    ...old === setup ? [] : shownParameters(old, before.plan).filter(field => parameterValue(was, field) !== usualText(field, was)).map(field => field.label),
    ...old !== setup && old.level_hours && JSON.stringify(before.level) !== JSON.stringify(old.level_hours) ? [LEVEL_HOURS] : [],
    ...(planOf(old, before.plan)?.parameters ?? []).filter(p => next.planParameters !== before.planParameters && planValue(before, p) !== String(p.default)).map(p => p.label),
  ];
  if (reset.length) lines.push(`Змінені вами значення скинуто: ${quoted(reset)}.`);
  return lines.join(' ');
}
export const barsDuration = (bars: number, entry: ZoneTimeframe) => horizon(String(BigInt(bars) * BigInt(entry) * 1_000_000n));

export const outcomeLabels: Record<Outcome, {name: string; note: string}> = {
  reached: {name: 'Ціль досягнуто', note: 'Ціна дійшла до вибраного Swing'},
  invalidated: {name: 'Скасовано', note: 'Спрацювала умова скасування сетапу'},
  expired: {name: 'Час вийшов', note: 'Наступний крок не стався за відведені свічки'},
  no_target: {name: 'Без цілі', note: 'Умови входу виконано, але придатного Swing немає'},
  market_closed: {name: 'Ринок закрився', note: 'Випадок не переходить через закриття ринку'},
  ambiguous: {name: 'Неоднозначно', note: 'Порядок руху всередині свічки невідомий'},
  unknown: {name: 'Невідомо', note: 'Бракує даних для висновку'},
  merged: {name: 'Об’єднано', note: 'Той самий рух уже дав вхід від іншого рівня'},
  censored: {name: 'Обірвано', note: 'Період закінчився раніше за випадок'},
};

/** A setup with a long life waits through a closure, so only its open trade is ended by one. */
export const outcomeNote = (setup: Setup, key: Outcome) =>
  key === 'market_closed' && longLife(setup) ? 'Ринок закрився, коли вхід був відкритий' : outcomeLabels[key].note;

/** What a long life adds to a result; a line that would say zero is left out. */
export const lifeFacts = ({long}: HypothesisSummary): [string, number][] => !long ? [] : ([
  ['Перейшло з минулого періоду', long.carried_in], ['З пропуском котирувань понад 5 хв', long.long_gaps.cases],
] as [string, number][]).filter(([, n]) => n > 0);
const withoutLevel: Record<typeof levelRefusals[number], string> = {
  closed: 'частину годин ринок закритий', gap: 'пропуск котирувань понад 5 хв', not_loaded: 'дані не завантажено', no_quotes: 'не було котирувань',
};
/** «Вікон 518 — рівнів 510 — без рівня 8: частину годин ринок закритий — 8»; every window is in it. */
export function windowsText({total, levels, without}: LevelWindows): string {
  const why = levelRefusals.filter(key => without[key]).map(key => `${withoutLevel[key]} — ${count(without[key])}`).join(', ');
  return `Вікон ${count(total)} — рівнів ${count(levels)} — без рівня ${count(total - levels)}${why && `: ${why}`}`;
}
/** Why hours gave no level at all; null when there is one. */
export const noLevels = ({total, levels}: LevelWindows): string | null => levels ? null : total ? 'Жодні з цих годин не дали рівня, тому нових випадків немає.' :
  'За цей час задані години жодного разу не закінчилися, поки ринок був відкритий.';
/** The first moment of the loaded history, or nothing of it at all when that is the start of the period. */
export const shortHistory = (from: string, start_us: string) => (from === start_us ? 'Даних до початку періоду немає' :
  `Дані до періоду є лише з ${readableUtc(from)} (UTC)`) + '. Випадки, що почалися раніше, сюди не ввійшли.';

export function funnel({candidates, reached_state}: HypothesisSummary, {steps}: Setup) {
  return steps.map(({state: step, name}, i) => {
    const cases = reached_state[step], next = steps[i + 1]?.state;
    return {step, label: name, cases, share: share(cases, candidates), lost: next ? cases - reached_state[next] : null};
  });
}
/** «свічки тиждень: придатних 48 з 52»: a large candle may lose a little, so it is usable rather than whole, and needs no share. */
export const gridText = (grid: HypothesisGrid) => `свічки ${timeframeLabel(grid.timeframe_s)}: ` + (byCalendar(grid.timeframe_s) ?
  `придатних ${count(grid.usable_bars)} з ${count(grid.session_bars)}` : `повних ${count(grid.usable_bars)} з ${count(grid.session_bars)} (${coveredPercent(grid)})`);
/** Rounded down, so 90% on screen is never less than 90% in the data. */
export function coveredPercent({usable_bars, session_bars}: HypothesisGrid): string {
  const tenths = Math.floor(1000 * usable_bars / session_bars);
  return `${Math.floor(tenths / 10)},${tenths % 10}%`;
}

// ---- how much was tried, and the final check
export const FINAL_MARK = 'Фінальна перевірка · 2026';
const variantsText = (n: number) => `${count(n)} ${plural(n, 'варіант', 'варіанти', 'варіантів')}`;
type Tried = Omit<Trials['total'], 'unreadable'>;
const triedText = ({variants, checks}: Tried) => `${variantsText(variants)}, ${count(checks)} ${plural(checks, 'перевірка', 'перевірки', 'перевірок')}`;
export const triedVariants = (variants: number) => `Перевірено ${variantsText(variants)} цього сетапу.`;
/** Under «Запустити»: every new variant is one more chance for luck. */
export const triedBefore = (variants: number) => variants === 0 ? 'Цей сетап ще не перевіряли.' :
  `Уже перевірено ${variantsText(variants)} цього сетапу. Кожен новий варіант збільшує шанс випадкової удачі.`;
/** Above the list of all runs, whatever is chosen in it. */
export const triedAtAll = ({variants}: Pick<Tried, 'variants'>) =>
  `Разом перевірено ${variantsText(variants)} усіх сетапів. Що більше спроб, то легше найкращій виграти випадково.`;
/** Without a word on how many checks there were: one in twenty is wrong by the way an interval is made. */
export const CHANCE = 'Навіть якщо сетап нічого не дає, приблизно 1 перевірка з 20 випадково покаже різницю.';
/** Which interval the counter speaks of; the report says the same. */
export const COUNTED_INTERVAL = 'Інтервал запусків із планом угоди — різниця з випадковими входами в R. Інтервал решти — різниця в тому, як часто ціна доходила до цілі.';
export const LAYERS_COUNT = 'Якщо старший таймфрейм лише ділить входи, запуск рахується за кілька варіантів: сам сетап, кожна умова окремо, а якщо умов дві, то й обидві разом.';
export const trialsLine = (total: Tried) =>
  `Перевірено ${triedText(total)}. Інтервал вище нуля — ${count(total.above_zero)}, нижче — ${count(total.below_zero)}.`;
export const setupTrials = (tried: Tried) => tried.checks + tried.finals === 0 ? 'Ще не перевіряли' :
  `${triedText(tried)} · вище нуля — ${count(tried.above_zero)}, нижче — ${count(tried.below_zero)}, нуль усередині — ${count(tried.includes_zero)}, ` +
  `без інтервалу — ${count(tried.no_interval)} · фінальних — ${count(tried.finals)}`;
export const rankText = (rank: number) => rank === 1 ? 'Перша фінальна перевірка цього сетапу.' :
  `Перевірка №${count(rank)} цього сетапу. Період уже бачили, тому довіри до результату менше.`;
/** Why the final check of a saved run cannot be started. */
/** The same words for the same variant and for its twin: the server names the run in both cases. */
const FINAL_DONE = 'Її вже виконано для цих правил або для інших, що дають на історії ті самі угоди';
export function finalReason(code: string): string {
  switch (code) {
    case 'final_data_incomplete': return 'Немає даних за весь 2026 рік.';
    case 'final_no_interval': return 'У цьому запуску немає інтервалу, тому фінальну перевірку не запускаємо.';
    case 'final_exists': return `${FINAL_DONE}.`;
    case 'study_unavailable': return 'Дані цього запуску змінилися або недоступні.';
    default: return 'Цей запуск не підходить для фінальної перевірки.';
  }
}

// ---- problems: title, text and the actions offered next to them
export type HypothesisAction = 'repeat' | 'form' | 'period' | 'years' | 'm1' | 'ticks' | 'catalog' | 'history' | 'refresh-history' | 'reload' | 'first-page' |
  'origin' | 'existing';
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
  'Де даних бракує, випадок отримає стан «Невідомо».', null, ['ticks'], 'warning');

/** The launch was refused before anything was created. */
export function rejectedLaunch(error: unknown, m1: boolean): HypothesisProblem {
  const {code, message, note} = codeOf(error);
  switch (code) {
    case 'job_busy': return problem('Сервер досліджень зайнятий', 'Запуск не створено, параметри збережено.', code, ['repeat', 'form'], 'warning');
    case COVERAGE: return coverageProblem(note, m1 ? ['period', 'm1'] : ['period']);
    case 'study_unavailable': return changedData(code, ['catalog', 'form']);
    case 'years_not_loaded': return problem('Вибраних років немає в даних', `${note ? `Немає даних за ${note}. ` : ''}Оновіть список даних і виберіть роки ще раз.`,
      code, ['catalog', 'years'], 'warning');
    case 'study_job_limit': return problem('Вичерпано ліміт запусків', 'Досягнуто 1 000 запусків. ' +
      'Нові недоступні, збережені результати відкриваються як раніше.', code, ['form']);
    case 'disk_capacity': case 'disk_free_floor':
      return problem('Замало вільного місця на диску', 'Звільніть місце й повторіть запуск.', code, ['repeat', 'form']);
    case 'invalid_parameters': return invalidParameters(['form']);
    default: return problem('Запуск не створено', message, code, ['repeat', 'form']);
  }
}
/** A final check has no fields to correct, so it leads back to the run it came from. */
export function rejectedFinal(error: unknown): HypothesisProblem {
  const {code} = codeOf(error);
  if (code === 'final_exists') return problem('Фінальна перевірка вже є', `${FINAL_DONE}. Новий запуск не створено.`, code,
    error instanceof ApiError && error.runId ? ['existing', 'origin'] : ['origin'], 'warning');
  if (code === 'reserved_period' || code === 'study_unavailable' || code?.startsWith('final_'))
    return problem('Фінальну перевірку не запущено', finalReason(code), code, ['origin'], 'warning');
  const refused = rejectedLaunch(error, false);
  return {...refused, actions: refused.actions.includes('repeat') ? ['repeat', 'origin'] : ['origin'],
    ...(code === 'invalid_parameters' ? {text: 'Сервер не прийняв параметри.'} : {})};
}
export const conflictingLaunch = problem('Збережений запит не збігається', 'Збережений запит не збігається з тим, що отримав сервер. ' +
  'Другий запуск не створено.', 'idempotency_conflict', ['refresh-history', 'form']);
export const damagedRequest = problem('Збережений запит пошкоджено', 'Стан запуску відновити не вдалося. Нічого не надіслано. ' +
  'Якщо запуск був створений, його результат з’явиться в «Усіх запусках».', null, ['form']);
export const unknownLaunch = (error: unknown) => problem('Невідомо, чи запуск створено',
  'Повторіть той самий запит. Якщо запуск уже є, другий не з’явиться.', error === null ? null : codeOf(error).code, ['repeat'], 'warning');

/** The field with the hours of the level, as the form names it. */
export const LEVEL_HOURS = 'Години, з яких беремо рівень';
const usualPair: Timeframes = {zone_tf_s: 300, observation_tf_s: 300};
/** The limit of one period on the server; minute entries and setups of a day and longer have more time. */
const timeLimit = ({zone_tf_s, observation_tf_s}: Timeframes) => observation_tf_s === 60 || byCalendar(zone_tf_s) ? 'понад 5 хвилин' : 'понад хвилину';
/** A run that ended without a result. */
export function endedRun(code: string | null, message: string | null, m1: boolean, years = false, pair: Timeframes = usualPair): HypothesisProblem {
  const change = years ? 'years' : 'period';
  switch (code) {
    case COVERAGE: return coverageProblem(message, m1 ? [change, 'm1'] : [change]);
    case 'study_timeout': return years ? problem('Розрахунок зупинено', `Один із років рахувався ${timeLimit(pair)}, тому сервер зупинив увесь запуск. ` +
      'Результат не збережено.', code, ['form']) :
      problem('Розрахунок зупинено', `Він тривав ${timeLimit(pair)}, тому сервер його зупинив. Виберіть коротший період.`, code, ['period']);
    case 'hypothesis_active_limit': case 'hypothesis_artifact_limit':
      return problem('Розрахунок завеликий', `${message ?? 'Сервер зупинив розрахунок'}. Результат не збережено.`, code, ['form']);
    case 'cancelled': return problem('Запуск скасовано', 'Результат не збережено.', code, ['form'], 'neutral');
    case 'process_interrupted': return problem('Запуск перервано', 'Застосунок закрили під час розрахунку. Результат не збережено.', code, ['form'], 'warning');
    case 'restored_interrupted': return problem('Запуск перервано', 'Дані відновлено з копії, зробленої під час розрахунку. ' +
      'Результат не збережено.', code, ['form'], 'warning');
    case 'disk_capacity': case 'disk_free_floor':
      return problem('Замало вільного місця на диску', 'Звільніть місце й повторіть запуск.', code, ['form']);
    default: return problem('Запуск не пораховано', 'Сервер зупинив розрахунок через помилку. Результат не збережено.', code, ['form']);
  }
}
export function endedFinal(code: string | null, message: string | null, pair: Timeframes = usualPair): HypothesisProblem {
  const ended = endedRun(code, message, false, false, pair);
  return {...ended, actions: ['origin'], ...(code === 'study_timeout' ? {text: `Він тривав ${timeLimit(pair)}, тому сервер його зупинив. Результат не збережено.`} : {})};
}
export const unknownSetup = 'Цей сетап невідомий застосунку';
export function resultProblem(error: unknown): HypothesisProblem {
  if (error instanceof UnknownSetup) return problem(unknownSetup, 'Без його опису чисел не показуємо.', error.id, ['history'], 'warning');
  const {code, message} = codeOf(error);
  if (code === 'study_unavailable') return problem('Результат недоступний', 'Файли цього запуску відсутні або пошкоджені, тому чисел не ' +
    'показуємо. Перевірку можна запустити ще раз.', code, ['history', 'reload']);
  if (code === 'not_found') return problem('Результат не знайдено', 'Збережений запуск не знайдено.', code, ['history']);
  return problem('Не вдалося показати результат', code === 'invalid_response' ? message + ' Чисел не показуємо.' : message, code, ['history', 'reload']);
}
export function setupsProblem(error: unknown): HypothesisProblem {
  const {code, message} = codeOf(error);
  return problem('Не вдалося завантажити сетапи', `${message} Без них не показуємо ні форми, ні чисел.`, code, ['reload']);
}
export const damagedRun = {name: 'Результат пошкоджено', text: 'Параметри цього запуску прочитати не вдалося'};
/** The numbers of runs and the choices of the filters; the lists are read apart from them. */
export function groupsProblem(error: unknown): HypothesisProblem {
  return problem('Не вдалося прочитати кількість запусків', 'Списки можуть бути неповними. Збережені результати не змінено.', codeOf(error).code, ['reload']);
}
export function historyProblem(error: unknown): HypothesisProblem {
  const {code, message} = codeOf(error);
  if (code === 'invalid_cursor') return problem('Не вдалося завантажити запуски', 'Сторінка списку застаріла.', code, ['first-page'], 'warning');
  return problem('Не вдалося завантажити запуски', code === 'invalid_response' || code === 'study_unavailable' || code === 'internal_error'
    ? 'Збережені результати не змінено. Повторіть запит.' : message, code, ['reload']);
}
