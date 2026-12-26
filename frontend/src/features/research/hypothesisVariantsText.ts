import type { Condition, Setup } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import type { Change, Variant, VariantComparison } from '../../api/hypothesisVariants';
import { pointUnits } from '../../api/wire';
import { hoursText, requiredText, WHOLE_DAY } from './hypothesisEntry';
import { parameterFields, planOf, timeframeLabel } from './hypothesisForm';
import { formationName, parameterText, planText, share, type HypothesisProblem } from './hypothesisPresentation';
import { answers, between, extraLabel, inPips, inR, place, type Answer } from './hypothesisTradesText';
import { requestFailure } from './LoadFailure';
import { count, plural } from './presentation';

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
const needed = ({unit}: VariantComparison, was: number, became: number) =>
  `${unit === 'weeks' ? 'Тижнів' : 'Днів'} з угодами: було ${count(was)}, стало ${count(became)}; потрібно щонайменше по ${NEEDED}.`;
const plain = {tone: 'neutral', range: null} as const;
/** The range decides, as the server saved it: an end that is exactly zero has zero inside. */
export function betterAnswer(value: VariantComparison): Answer {
  const question = 'Чи стало краще?', {verdict, difference: {difference_r, difference_ci_low_r: low, difference_ci_high_r: high, was, became}} = value;
  // Trades that are the same are known without a spread and without enough days.
  if (value.unchanged) return {...plain, question, answer: 'Ця зміна нічого не змінила', text: `${tradesAll(value.became.trades.trades)}, з тим самим результатом. Кількість перевірених варіантів усе одно зросла.`};
  if (verdict === null) {
    const years = [...new Set([value.was, value.became].flatMap(run => run.trades.yearsWithoutSpread))].sort((a, b) => a - b);
    return {...plain, question, answer: 'Висновку немає', text: `У файлі немає спреду${years.length ? ` за роки: ${years.join(', ')}` : ''}. Результату після витрат порахувати не можна, тому нижче лише числа до витрат.`};
  }
  const apart = difference_r === null ? '' : `«Стало» мінус «Було»: ${inR(difference_r)} на угоду. `, by = `${apart}З урахуванням випадковості різниця`, range = between(low, high);
  return {question, range: null, ...{
    better: {answer: 'Так, на цій історії', tone: 'positive', text: `${by} вище нуля: ${range}.`},
    worse: {answer: 'Ні, стало гірше', tone: 'negative', text: `${by} нижче нуля: ${range}.`},
    no_difference: {answer: 'Різниці не видно', tone: 'neutral', text: `${by} лежить десь ${range}. Більше число саме по собі не робить варіант кращим.`},
    not_enough: {answer: 'Ще не видно', tone: 'neutral', text: `${apart}${needed(value, was, became)}`},
  }[verdict] as Pick<Answer, 'answer' | 'tone' | 'text'>};
}
const tradesAll = (n: number) => n === 1 ? 'Єдина угода та сама' : `Усі ${count(n)} ${plural(n, 'угода', 'угоди', 'угод')} ті самі`;
/** Better is not yet profitable: what the later run is alone, in the words of its own result. */
export function ownAnswer({became: {trades}}: VariantComparison): Answer | null {
  const told = answers(trades);
  return typeof told === 'string' ? trades.net && {...plain, question: OWN, answer: 'Невідомо', text: told} : {...told[0], question: OWN, range: null};
}
const OWN = 'Чи заробляє сам варіант «Стало»?';
export function againstAnswer(value: VariantComparison): Answer | null {
  const {difference_r: mean, difference_ci_low_r: low, difference_ci_high_r: high, was, became} = value.against, range = between(low, high);
  if (mean === null) return null;
  return {...plain, question: 'Перевага над випадковими входами', ...{
    above: {answer: 'Зросла', text: `${inR(mean)}, ${range}.`}, below: {answer: 'Зменшилася', text: `${inR(mean)}, ${range}.`},
    zero: {answer: 'Зміни не видно', text: low === high ? `${inR(mean)}.` : `${inR(mean)}, десь ${range}.`}, none: {answer: 'Ще не видно', text: `${inR(mean)}. ${needed(value, was, became)}`},
  }[place(low, high)]};
}
export const triedText = 'Що більше варіантів перебрано, то легше найкращому з них виграти випадково.';

// ---- the table
const noSpread = 'немає спреду';
type Row = [string, string, string];
/** The five numbers to look at first, and the others; no interval is in either. `after` is false when one of the runs has no spread. */
export function tableRows({after, was, became, sum_r}: VariantComparison): {main: Row[]; others: Row[]} {
  type Side = NonNullable<Trades['net']>;
  const side = (t: Trades) => after ? t.net! : t.gross, when = after ? 'після спреду' : 'до витрат';
  const line = (name: string, text: (trades: Trades) => string): Row => [name, text(was.trades), text(became.trades)];
  const net = (name: string, text: (side: Side) => string) => line(name, t => t.net ? text(t.net) : noSpread);
  const reserve = (t: Trades) => { const v = side(t).break_even_pips; return v === null ? '—' : pointUnits(v) <= 0n ? NONE : inPips(v); };
  const extra = (name: string, pips: string) => net(name, s => inR(s.extra_costs.find(cost => cost.pips === pips)?.mean_r ?? null));
  const costs = (was.trades.net ?? became.trades.net)?.extra_costs.slice(1).map(({pips}) => pips) ?? [], one = after ? costs.find(pips => Number(pips) === 1) : undefined;
  return {
    main: [
      line('Угод', t => count(t.trades)), line(`Середній результат ${when}`, t => inR(side(t).mean_r)),
      ...(after ? [net('Проти випадкових входів', s => inR(s.against.difference_r))] : []),
      line(`Прибуткових угод ${when}`, t => share(side(t).profitable.numerator, side(t).profitable.denominator)),
      ...(one ? [extra('Якщо додати 1 піпс витрат на угоду', one)] : []),
    ],
    others: [
      line(`Із невідомим кінцем, ${when}`, t => count(side(t).ends.unknown)),
      ...(after ? [line('Середній R до витрат', t => inR(t.gross.mean_r))] : costs.length ? [net('Середній R після спреду', s => inR(s.mean_r))] : []),
      ...costs.filter(pips => pips !== one).map(pips => extra(extraLabel(pips), pips)),
      line(after ? 'Запас на витрати понад спред, піпси' : 'Запас на всі витрати, піпси', reserve),
      line(`Медіана R ${when}`, t => inR(side(t).median_r)), line('Медіана стопа, піпси', t => inPips(t.median_stop_pips)),
      [`Сума R ${when}`, inR(sum_r.was), inR(sum_r.became)],
    ],
  };
}
export const groupsShort = ({common, removed, added}: VariantComparison['groups']) => `спільних ${count(common.trades)} · прибрано ${count(removed.trades)} · додано ${count(added.trades)}`;
export function yearsBetter({rows, compared, better}: NonNullable<VariantComparison['years']>): string {
  return `«Стало» краще у ${count(better)} з ${count(compared)} років.` + (compared < rows.length ? ' Решту порівняти не можна: немає угод із відомим кінцем.' : '');
}
