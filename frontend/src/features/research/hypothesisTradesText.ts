import type { Setup } from '../../api/hypotheses';
import type { ChosenPlan, TradeDivision, TradeEnd, Trades, TradesOverview } from '../../api/hypothesisTrades';
import { pointUnits } from '../../api/wire';
import { gateText, noTradesText } from './hypothesisEntry';
import { planOf } from './hypothesisForm';
import { casesGenitive, exact } from './hypothesisPresentation';
import { count, plural } from './presentation';

/**
 * R, half-up: two decimals, three below 0.01, and the first digit that is not zero when three would show none: «−0,0003R».
 * The sign is always there, except for an exact zero. The report rounds the same way.
 */
export function inR(value: string | null): string {
  if (value === null) return '—';
  const units = pointUnits(value), size = units < 0n ? -units : units;
  if (units === 0n) return '0R';
  // The units are twelve decimals.
  const rounded = (digits: number) => { const step = 10n ** BigInt(12 - digits); return (2n * size + step) / (2n * step); };
  let digits = size >= 10_000_000_000n ? 2 : 3;
  while (rounded(digits) === 0n) digits++;
  const shown = rounded(digits), scale = 10n ** BigInt(digits);
  return `${units < 0n ? '−' : '+'}${count(Number(shown / scale))},${String(shown % scale).padStart(digits, '0')}R`;
}
/** Pips with two decimals at most, half-up, whatever the scale of the answer is. */
export function inPips(value: string | null): string {
  if (value === null) return '—';
  const scale = 10n ** BigInt(value.split('.')[1]?.length ?? 0), units = pointUnits(value), size = units < 0n ? -units : units;
  const cents = (200n * size + scale) / (2n * scale);
  return `${units < 0n && cents ? '−' : ''}${exact(`${cents / 100n}.${String(cents % 100n).padStart(2, '0')}`)}`;
}
export const between = (low: string | null, high: string | null) => low === null || high === null ? null : `від ${inR(low)} до ${inR(high)}`;
export const place = (low: string | null, high: string | null) => low === null || high === null ? 'none' :
  pointUnits(low) > 0n ? 'above' : pointUnits(high) < 0n ? 'below' : 'zero';
/** After «замало»: what an interval is made of. */
export const unitsOf = ({interval_unit}: Trades) => interval_unit === 'weeks' ? 'тижнів' : 'днів';
const NEEDED = 30;

export type Answer = {question: string; answer: string; text: string};
/** Two different questions: whether anything is left after the spread, and whether it is more than by chance. */
export function answers(trades: Trades): Answer[] | string {
  const {net, yearsWithoutSpread: years} = trades;
  if (trades.trades === 0) return noTradesText(trades) ?? 'Угод немає, тому результату немає.';
  if (!net) return `У файлі немає спреду${years.length ? ` за роки: ${years.join(', ')}` : ''}. Результату після витрат і порівняння з випадковими входами порахувати не можна.`;
  if (net.known === 0) return 'Завершення жодної угоди не відоме, тому результату немає.';
  const {against} = net, few = (n: number) => `Для висновку замало ${unitsOf(trades)}: ${count(n)}, потрібно щонайменше ${NEEDED}.`;
  const mean = `у середньому ${inR(net.mean_r)} на угоду`, apart = `${inR(against.difference_r)} на угоду`;
  const own = {
    above: ['Так', `${mean}, 95% інтервал вище нуля.`], below: ['Ні', `${mean}, 95% інтервал нижче нуля.`],
    zero: ['Не видно', `${mean}, але 95% інтервал містить нуль.`], none: ['Ще не видно', `${mean}. ${few(net.units)}`],
  }[place(net.mean_ci_low_r, net.mean_ci_high_r)];
  const chance = against.pairs === 0 ? ['Невідомо', 'жодну угоду немає з чим порівняти.'] : {
    above: ['Так', `на ${apart}, 95% інтервал вище нуля.`], below: ['Ні, гірший', `різниця ${apart}, 95% інтервал нижче нуля.`],
    zero: ['Не видно', `різниця ${apart}, але 95% інтервал містить нуль.`], none: ['Ще не видно', `різниця ${apart}. ${few(against.units)}`],
  }[place(against.difference_ci_low_r, against.difference_ci_high_r)];
  return [{question: 'Чи прибутковий після спреду?', answer: own[0], text: own[1]}, {question: 'Чи кращий за випадкові входи?', answer: chance[0], text: chance[1]}];
}
/** How much more a trade may cost before nothing is left. */
export function reserve({net}: Trades): string | null {
  if (!net || net.break_even_pips === null) return null;
  return pointUnits(net.break_even_pips) <= 0n ? 'Запасу на комісію немає: після спреду сетап уже не в плюсі.' :
    `Понад спред сетап витримує ще ${inPips(net.break_even_pips)} піпса витрат на угоду, далі середній результат стає нульовим.`;
}
export const endNames: Record<TradeEnd, {name: string; note: string}> = {
  target: {name: 'Ціль', note: 'Ціна торкнулася цілі'}, stop: {name: 'Стоп', note: 'Ціна торкнулася стопа або відкрилася за ним'},
  time: {name: 'Час вийшов', note: 'Вихід за останньою ціною перед кінцем строку'},
  market_closed: {name: 'Ринок закрився', note: 'Вихід за останньою ціною перед закриттям'},
  unknown: {name: 'Невідомо', note: 'Немає даних понад 5 хв, або дані чи період закінчилися'},
};
export const reasonText = (setup: Setup, plan: ChosenPlan, reason: string) => gateText(reason) ?? planOf(setup, plan.id)?.reasons[reason] ?? reason;
export const extraLabel = (pips: string) => `Ще +${exact(pips)} ${Number(pips) === 1 ? 'піпс' : 'піпса'}`;
export function tradesHeadline(candidates: number, {entries, trades}: Trades): string {
  return `З ${casesGenitive(candidates)} до входу ${entries ? `${plural(entries, 'дійшов', 'дійшли', 'дійшли')} ${count(entries)}, угод — ${count(trades)}` : 'не дійшов жоден'}`;
}
/** How many years are above zero, in counts only. */
export function tradeYearsText(rows: Trades[]): string {
  const positive = (of: (t: Trades) => string | null | undefined) => count(rows.filter(t => { const v = of(t); return v != null && pointUnits(v) > 0n; }).length);
  return `Після спреду в плюсі ${positive(t => t.net?.mean_r)} з ${count(rows.length)} років, кращий за випадкові — у ${positive(t => t.net?.against.difference_r)}.`;
}
export function layerAnswer({groups: {match, other}, match_minus_other: {difference_ci_low_r: low, difference_ci_high_r: high}}: TradeDivision, whole: Trades): string {
  if (!whole.net) return 'У файлі немає спреду, тому групи порівняти не можна.';
  return {
    none: `Замало ${unitsOf(whole)} для висновку: із виконаною умовою ${count(match.net?.against.units ?? 0)}, без неї ${count(other.net?.against.units ?? 0)}, потрібно щонайменше по ${NEEDED}.`,
    above: 'Допомагає: з виконаною умовою різниця з випадковими входами більша, ніж без неї. Це ще не доказ переваги: один збіг можливий випадково.',
    below: 'Заважає: з виконаною умовою різниця з випадковими входами менша, ніж без неї.', zero: 'Різниці не видно.',
  }[place(low, high)];
}
/** One line of the history. */
export function tradesSummary({trades, after_spread, mean_r, difference_r, difference_ci_low_r: low, difference_ci_high_r: high}: TradesOverview): string {
  if (!trades) return 'Угод немає';
  const mean = `Угод ${count(trades)} · у середньому ${inR(mean_r)} ${after_spread ? 'після спреду' : 'до витрат, спреду у файлі немає'}`;
  return !after_spread ? mean : `${mean} · різниця з випадковими ${inR(difference_r)} (${between(low, high) ?? 'замало даних для інтервалу'})`;
}
