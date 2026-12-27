import type { HypothesisOverview, Setup } from '../../api/hypotheses';
import type { ChosenPlan, TradeDivision, TradeEnd, Trades, TradesOverview } from '../../api/hypothesisTrades';
import { pointUnits } from '../../api/wire';
import { gateText, noTradesText } from './hypothesisEntry';
import { planOf } from './hypothesisForm';
import { casesGenitive, CHANCE, exact, noCases, share } from './hypothesisPresentation';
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
type Mean = {mean_ci_low_r: string | null; mean_ci_high_r: string | null; reserve: {mean_ci_low_r: string | null} | null};
/** Where the mean lies. It is `thin` when it is above zero only until the reserve is taken off; runs of the first rules have no reserve. */
const placeOfMean = ({mean_ci_low_r: low, mean_ci_high_r: high, reserve}: Mean) => {
  const where = place(low, high);
  return where === 'above' && reserve?.mean_ci_low_r != null && pointUnits(reserve.mean_ci_low_r) <= 0n ? 'thin' : where;
};
/** After «замало»: what an interval is made of. */
export const unitsOf = ({interval_unit}: Trades) => interval_unit === 'weeks' ? 'тижнів' : 'днів';
const NEEDED = 30;

/** `range` is what the ruler draws; only «Так» and «Ні» have a colour. */
export type Answer = {question: string; answer: string; text: string; tone: 'positive' | 'negative' | 'neutral'; range: {low: string; mean: string; high: string} | null};
/** Below it a mean is told as «біля нуля». A choice of words, not statistics: the answer does not depend on it. */
const NEAR_ZERO = 50_000_000_000n;
const unknownEnds = 'Завершення жодної угоди не відоме, тому результату немає.';
const YES = 'Так, на цій історії';
const toneOf = {above: 'positive', thin: 'neutral', below: 'negative', zero: 'neutral', none: 'neutral'} as const;
/** Two different questions: whether anything is left after the spread, and whether it is more than by chance. */
export function answers(trades: Trades): Answer[] | string {
  const {net, yearsWithoutSpread: years} = trades;
  if (trades.trades === 0) return noTradesText(trades) ?? 'Угод немає, тому результату немає.';
  if (!net) return `У файлі немає спреду${years.length ? ` за роки: ${years.join(', ')}` : ''}. Результату після витрат і порівняння з випадковими входами порахувати не можна.`;
  if (net.known === 0) return unknownEnds;
  const few = (n: number, what: string) => `Для висновку замало ${unitsOf(trades)} з ${what}: ${count(n)}, потрібно щонайменше ${NEEDED}.`;
  const told = <P extends keyof typeof toneOf>(question: string, where: P, low: string | null, mean: string | null, high: string | null, texts: Record<P, () => [string, string]>): Answer => {
    const [answer, text] = texts[where]();
    return {question, answer, text, tone: toneOf[where], range: low === null || mean === null || high === null ? null : {low, mean, high}};
  };
  const {mean_ci_low_r: low, mean_ci_high_r: high} = net, mean = inR(net.mean_r), range = between(low, high), more = net.reserve && `ще ${inPips(net.reserve.pips)} піпса витрат на кожну угоду`;
  const own = told('Чи заробляє після спреду?', placeOfMean(net), low, net.mean_r, high, {
    above: () => [YES, `У середньому ${mean} на угоду. З урахуванням випадковості середнє вище нуля: ${range}. ${more ?
      `Воно лишається вище нуля, навіть якщо додати ${more}. Комісію, своп і прослизання в цих числах не враховано.` : 'Комісію, своп і прослизання не враховано.'}`],
    thin: () => ['Не видно', `Плюс є: у середньому ${mean} на угоду, з урахуванням випадковості ${range}. Але звичайне прослизання може його забрати: якщо додати ${more}, плюсу вже не видно.`],
    below: () => ['Ні, втрачає', `У середньому ${mean} на угоду. Навіть з урахуванням випадковості середнє нижче нуля: ${range}.`],
    zero: () => {
      const units = pointUnits(net.mean_r!);
      return ['Не видно', units < NEAR_ZERO && units > -NEAR_ZERO ? `Середнє біля нуля: ${mean} на угоду. З урахуванням випадковості воно лежить десь ${range}.` :
        `Поки в ${units < 0n ? 'мінусі' : 'плюсі'}: у середньому ${mean} на угоду. Але за цими угодами це не відрізнити від випадковості: середнє лежить десь ${range}.`];
    },
    none: () => ['Ще не видно', few(net.units, 'угодами')],
  });
  const {against} = net, question = 'Чи кращий за випадкові входи?', apart = inR(against.difference_r), space = between(against.difference_ci_low_r, against.difference_ci_high_r);
  const chance: Answer = against.pairs === 0 ? {question, answer: 'Невідомо', text: 'Жодну угоду немає з чим порівняти.', tone: 'neutral', range: null} :
    told(question, place(against.difference_ci_low_r, against.difference_ci_high_r), against.difference_ci_low_r, against.difference_r, against.difference_ci_high_r, {
      above: () => [YES, `У середньому на ${apart} на угоду. З урахуванням випадковості різниця вище нуля: ${space}.`],
      below: () => ['Ні, гірший', `Різниця ${apart} на угоду, увесь діапазон нижче нуля: ${space}.`],
      zero: () => ['Не видно', `Різниця ${apart} на угоду, але її може дати й випадковість: вона лежить десь ${space}.`],
      none: () => ['Ще не видно', few(against.units, 'порівняними угодами')],
    });
  // Better than chance is not good news while nothing is left after the spread.
  return [own, chance.answer === YES && own.answer !== YES ? {...chance, tone: 'neutral'} : chance];
}
/** Under the answers with a «Так»: how easily luck gives one. `checks` are all the checks of the setup, null while they are not known. */
export function luckText(told: ReturnType<typeof answers>, checks: number | null): string | null {
  if (typeof told === 'string' || !told.some(({answer}) => answer === YES)) return null;
  return checks !== null && checks > 1 ? `Перевірок цього сетапу вже ${count(checks)}. Навіть якщо сетап нічого не дає, приблизно 1 з 20 випадково покаже різницю.` : CHANCE;
}
/** How much more a trade may cost before nothing is left. A mean without a range says nothing yet, so its reserve does not either. */
export function reserve({net}: Trades): string | null {
  if (!net || net.break_even_pips === null || net.mean_ci_low_r === null) return null;
  return pointUnits(net.break_even_pips) <= 0n ? 'Запасу на комісію немає: після спреду сетап уже не в плюсі.' :
    `Запас понад спред — ${inPips(net.break_even_pips)} піпса на угоду, далі середній результат стає нульовим.`;
}
/** What one more pip of costs does to the mean; null when it was not counted. */
export function onePip({net}: Trades): string | null {
  const mean = net?.extra_costs.find(({pips}) => Number(pips) === 1)?.mean_r;
  return mean == null ? null : `Комісія й прослизання разом 1 піпс на угоду — і середній результат стає ${inR(mean)}.`;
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
  return `Із ${casesGenitive(candidates)} до входу ${entries ? `${plural(entries, 'дійшов', 'дійшли', 'дійшли')} ${count(entries)}, угод — ${count(trades)}` : 'не дійшов жоден'}`;
}
const positiveYears = (rows: Trades[], of: (net: NonNullable<Trades['net']>) => string | null) => {
  const known = rows.flatMap(({net}) => net ? [of(net)] : []);
  return `${count(known.filter(v => v !== null && pointUnits(v) > 0n).length)} з ${count(known.length)} ${plural(known.length, 'року', 'років', 'років')}`;
};
/** How many years are above zero, in counts only. */
export const tradeYearsText = (rows: Trades[]): string => rows.every(({net}) => !net) ? 'У файлі немає спреду, тому результату після спреду за роками немає.' :
  `Після спреду в плюсі ${positiveYears(rows, net => net.mean_r)}. Окремий рік — ще не висновок.`;
export const yearsAgainstText = (rows: Trades[]): string | null => rows.every(({net}) => !net) ? null : `Кращий за випадкові входи в ${positiveYears(rows, net => net.against.difference_r)}.`;
/** The conclusion about a layer in two words, for its folded line. */
export const layerShort = ({match_minus_other: {difference_ci_low_r: low, difference_ci_high_r: high}}: TradeDivision, whole: Trades): string => !whole.net ? 'немає спреду' :
  {none: `замало ${unitsOf(whole)} для висновку`, above: 'допомагає', below: 'заважає', zero: 'різниці не видно'}[place(low, high)];
/** «стоп 287 · ціль 169 · інше 6». */
export function endsShort({gross, net}: Trades): string {
  const {stop, target, time, market_closed, unknown} = (net ?? gross).ends, rest = time + market_closed + unknown;
  return [`стоп ${count(stop)}`, `ціль ${count(target)}`, ...(rest ? [`інше ${count(rest)}`] : [])].join(' · ');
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
const marks = {above: 'Заробляє', thin: 'Не видно', below: 'Втрачає', zero: 'Не видно', none: 'Ще не видно'} as const;
/** The result of a run in one line. The mark is the answer of the result screen to «Чи заробляє після спреду?», by the same saved range. */
export function resultShort({trades: row, candidates, reached}: Pick<HypothesisOverview, 'candidates' | 'reached'> & {trades?: TradesOverview}):
  {text: string; mark: {text: string; tone: Answer['tone']} | null} {
  // The result screen counts its share of the compared entries, which the list does not have, so the numbers stand next to this one.
  if (!row) return {text: !candidates || reached === null ? noCases : `Доходила до цілі: ${count(reached)} з ${casesGenitive(candidates)} (${share(reached, candidates)}) · не в R`, mark: null};
  if (!row.trades) return {text: NO_TRADES, mark: null};
  if (row.mean_r === null) return {text: unknownEnds, mark: null};
  if (!row.after_spread) return {text: `${inR(row.mean_r)} на угоду до витрат`, mark: null};
  const where = placeOfMean(row);
  return {text: `${inR(row.mean_r)} на угоду`, mark: {text: marks[where], tone: toneOf[where]}};
}
const NO_TRADES = 'Угод немає';
const FEW = 'замало даних';
/** The same result in the columns of the table. A range is never left out: without it a difference reads as a proven one. */
export type ResultCells = {trades: string} & ({told: string} | {told?: undefined; mean: [string, string]; against: [string, string] | null; mark: ReturnType<typeof resultShort>['mark']});
export function resultCells(overview: Parameters<typeof resultShort>[0]): ResultCells {
  const {trades: row} = overview, {text, mark} = resultShort(overview), trades = row ? count(row.trades) : '—';
  if (!row?.trades || row.mean_r === null) return {trades, told: text};
  if (!row.after_spread) return {trades, mean: [inR(row.mean_r), 'до витрат'], against: null, mark};
  return {trades, mean: [inR(row.mean_r), between(row.mean_ci_low_r, row.mean_ci_high_r) ?? FEW],
    against: [inR(row.difference_r), between(row.difference_ci_low_r, row.difference_ci_high_r) ?? FEW], mark};
}
export function tradesSummary({trades, after_spread, mean_r, difference_r, difference_ci_low_r: low, difference_ci_high_r: high}: TradesOverview): string {
  if (!trades) return NO_TRADES;
  const mean = `Угод ${count(trades)} · у середньому ${inR(mean_r)} ${after_spread ? 'після спреду' : 'до витрат, спреду у файлі немає'}`;
  return !after_spread ? mean : `${mean} · різниця з випадковими ${inR(difference_r)} (${between(low, high) ?? 'замало даних для інтервалу'})`;
}
