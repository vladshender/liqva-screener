import type { Condition, Setup } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import type { Change, Variant, VariantComparison, Verdict } from '../../api/hypothesisVariants';
import { pointUnits } from '../../api/wire';
import { hoursText, requiredText, WHOLE_DAY } from './hypothesisEntry';
import { parameterFields, planOf, timeframeLabel } from './hypothesisForm';
import { formationName, parameterText, planText, share, type HypothesisProblem } from './hypothesisPresentation';
import { answers, between, extraLabel, inPips, inR, place, unitsOf } from './hypothesisTradesText';
import { requestFailure } from './LoadFailure';
import { count } from './presentation';

const NEEDED = 30;

/** Why two runs, or one of them, cannot be compared. */
export function refusalText(reason: string): string {
  switch (reason) {
    case 'final': return 'Фінальну перевірку не порівнюємо: 2026 рік не для вибору варіанта.';
    case 'no_plan': return 'Порівнюємо лише запуски з планом угоди: без нього немає результату в R.';
    case 'other_instrument': return 'Запуски на різних інструментах.';
    case 'other_direction': return 'Запуски в різні боки: один Long, другий Short.';
    case 'other_period': return 'Запуски за різні періоди.';
    case 'other_data': return 'Запуски на різних даних: інше джерело або інша версія файлів.';
    case 'same_variant': return 'Це той самий варіант: сетап, план, параметри, таймфрейми й умови входу однакові. Старший таймфрейм, який лише ділить входи, угод не змінює, тому порівнювати нічого.';
    default: return 'Ці запуски порівняти не можна.';
  }
}
export const nothingToCompare = 'Потрібен ще один збережений запуск із планом угоди: той самий інструмент, напрям і період, ті самі дані, але інший сетап, план, ' +
  'параметр, таймфрейм або умова входу. Змініть щось одне у формі й запустіть ще раз.';

const failures: Record<string, string> = {
  hypothesis_variants_mismatch: 'Числа, пораховані з угод одного із запусків, не збігаються з його збереженим результатом, тому порівняння немає.',
  study_unavailable: 'Файли одного із запусків відсутні або пошкоджені, тому порівняння немає.',
  not_found: 'Одного із запусків не знайдено.',
  unknown_setup: 'Сетап одного із запусків невідомий застосунку. Без його опису чисел не показуємо.',
};
export function variantsProblem(error: unknown): HypothesisProblem {
  const {code, message} = error instanceof Error && error.message === 'unknown_setup' ? {code: error.message, message: ''} : requestFailure(error);
  return {title: 'Порівняння не показано', text: (code && failures[code]) || message, tone: 'error', code: code ?? null, actions: ['reload']};
}
export function comparableProblem(error: unknown): HypothesisProblem {
  const {code, message} = requestFailure(error);
  return {title: 'Не вдалося знайти запуски для порівняння', text: code === 'study_unavailable' ? 'Файли цього запуску відсутні або пошкоджені.' : message,
    tone: 'error', code: code ?? null, actions: ['reload']};
}

// ---- what was changed
const NONE = 'немає';
/** One line of the changes; the names and the units come from the catalogue. */
export function changeText(change: Change, setups: Setup[], one: Variant, two: Variant, conditions: Condition[]): [string, string, string] {
  if (change.field === 'hours') { const text = (hours: typeof change.was) => hours ? hoursText(hours) : WHOLE_DAY; return ['Години входу', text(change.was), text(change.became)]; }
  if (change.field === 'level_hours') { const text = (hours: typeof change.was) => hours ? hoursText(hours) : NONE; return ['Години рівня', text(change.was), text(change.became)]; }
  if (change.field === 'context') {
    const text = (layers: typeof change.was) => layers ? requiredText(layers, conditions) : 'не обов’язковий';
    return ['Старший таймфрейм як умова входу', text(change.was), text(change.became)];
  }
  const {field, name, was, became} = change;
  const line = (label: string, text: (value: string | number, run: Variant) => string): [string, string, string] =>
    [label, was === null ? NONE : text(was, one), became === null ? NONE : text(became, two)];
  const setupsOf = [two.overview.setup, one.overview.setup];
  switch (field) {
    case 'setup': return line('Сетап', value => formationName(setups, String(value)));
    case 'zone_tf_s': return line('Таймфрейм сетапу', (_, run) => timeframeLabel(run.overview.zone_tf_s));
    case 'observation_tf_s': return line('Таймфрейм входу', (_, run) => timeframeLabel(run.overview.observation_tf_s));
    case 'plan': return line('План угоди', (_, run) => planText(run.overview.setup, run.plan));
    case 'plan_parameter': return line([two, one].flatMap(run => planOf(run.overview.setup, run.plan.id)?.parameters ?? []).find(p => p.name === name)?.label ?? name!,
      value => count(Number(value)));
    case 'parameter': return line(setupsOf.flatMap(setup => setup.parameters).find(p => p.name === name)?.label ?? name!, (value, {overview}) => {
      const known = parameterFields(overview.setup).find(p => p.key === name && !p.denominator);
      return known ? parameterText(known, {[name!]: Number(value)}, overview) : count(Number(value));
    });
  }
}

// ---- the conclusion
const verdicts: Record<Verdict, {title: string; text: string}> = {
  better: {title: 'Стало краще', text: 'Увесь 95% інтервал різниці вище нуля.'},
  worse: {title: 'Стало гірше', text: 'Увесь 95% інтервал різниці нижче нуля.'},
  no_difference: {title: 'Різниці не видно', text: '95% інтервал різниці містить нуль. Більше число саме по собі не робить варіант кращим.'},
  not_enough: {title: 'Замало даних', text: 'Інтервалу немає, тому сказати, який варіант кращий, не можна.'},
};
const needed = ({unit}: VariantComparison, was: number, became: number) =>
  `${unit === 'weeks' ? 'Тижнів' : 'Днів'} з угодами: було ${count(was)}, стало ${count(became)}; потрібно щонайменше по ${NEEDED}.`;
export function verdictText(value: VariantComparison): {title: string; text: string} {
  if (value.verdict === null) {
    const years = [...new Set([value.was, value.became].flatMap(run => run.trades.yearsWithoutSpread))].sort((a, b) => a - b);
    return {title: 'Висновку немає', text: `У файлі немає спреду${years.length ? ` за роки: ${years.join(', ')}` : ''}. Результату після витрат порахувати не можна, тому нижче лише числа до витрат.`};
  }
  const {title, text} = verdicts[value.verdict];
  return {title, text: value.verdict === 'not_enough' ? `${text} ${needed(value, value.difference.was, value.difference.became)}` : text};
}
/** The interval, or why there is none unless the conclusion above has just said the same. */
export const intervalText = (value: VariantComparison, {difference_ci_low_r: low, difference_ci_high_r: high, was, became}: VariantComparison['difference']) => {
  const text = between(low, high), {difference, verdict} = value;
  return text ? `95% інтервал ${text}` : verdict === 'not_enough' && was === difference.was && became === difference.became ? 'інтервалу немає' :
    `інтервалу немає. ${needed(value, was, became)}`;
};
/** Better is not yet profitable: what the later run is alone. */
export function ownAnswer({became: {trades}}: VariantComparison): {answer: string; text: string} {
  const told = answers(trades), {net} = trades;
  if (typeof told === 'string' || !net) return {answer: 'Невідомо', text: String(told)};
  const mean = `у середньому ${inR(net.mean_r)} на угоду`;
  const [answer, text] = {
    above: ['Так', `${mean}, 95% інтервал вище нуля.`], below: ['Ні', `${mean}, 95% інтервал нижче нуля.`], zero: ['Не видно', `${mean}, але 95% інтервал містить нуль.`],
    none: ['Ще не видно', `${mean}. Для висновку замало ${unitsOf(trades)}: ${count(net.units)}, потрібно щонайменше ${NEEDED}.`],
  }[place(net.mean_ci_low_r, net.mean_ci_high_r)];
  return {answer, text};
}
export const triedText = 'Що більше варіантів перебрано, то легше найкращому з них виграти випадково.';

// ---- the table
const noSpread = 'немає спреду';
type Line = [string, (trades: Trades) => string];
/** The numbers of each run without intervals; `after` is false when one of them has no spread. */
export function tableRows({after, was, became, sum_r}: VariantComparison): [string, string, string][] {
  const side = (t: Trades) => after ? t.net! : t.gross, when = after ? 'після спреду' : 'до витрат';
  const net = (t: Trades, text: (side: NonNullable<Trades['net']>) => string) => t.net ? text(t.net) : noSpread;
  const reserve = (t: Trades) => { const v = side(t).break_even_pips; return v === null ? '—' : pointUnits(v) <= 0n ? NONE : inPips(v); };
  const extra = (was.trades.net ?? became.trades.net)?.extra_costs.slice(1) ?? [];
  const lines: Line[] = [
    ['Угод', t => count(t.trades)], [`Із невідомим кінцем, ${when}`, t => count(side(t).ends.unknown)],
    ['Середній R до витрат', t => inR(t.gross.mean_r)], ['Середній R після спреду', t => net(t, s => inR(s.mean_r))],
    ...extra.map(({pips}): Line => [extraLabel(pips), t => net(t, s => inR(s.extra_costs.find(cost => cost.pips === pips)?.mean_r ?? null))]),
    [after ? 'Запас на витрати понад спред, піпси' : 'Запас на всі витрати, піпси', reserve],
    [`Медіана R ${when}`, t => inR(side(t).median_r)], [`Прибуткових ${when}`, t => share(side(t).profitable.numerator, side(t).profitable.denominator)],
    ['Медіана стопа, піпси', t => inPips(t.median_stop_pips)],
  ];
  return [...lines.map(([name, text]): [string, string, string] => [name, text(was.trades), text(became.trades)]), [`Сума R ${when}`, inR(sum_r.was), inR(sum_r.became)]];
}
export function yearsBetter({rows, compared, better}: NonNullable<VariantComparison['years']>): string {
  return `«Стало» краще у ${count(better)} з ${count(compared)} років.` + (compared < rows.length ? ' Решту порівняти не можна: немає угод із відомим кінцем.' : '');
}
