import type { HypothesisDetail } from '../../api/hypotheses';
import type { Trades } from '../../api/hypothesisTrades';
import { usesOf, timeframeLabel } from './hypothesisForm';
import { casesText, directionName, runPeriod, shortHistory, yearsText } from './hypothesisPresentation';
import { inR } from './hypothesisTradesText';
import { count, plural } from './presentation';

/** Said before the first number in R. */
export const R_MEANING = 'ризик на угоду, відстань від входу до стопа. Вихід на стопі — це −1R; якщо ціль удвічі далі за стоп, вихід на ній — +2R. Спред ще трохи забирає.';
export const RANGE_MEANING = 'показує, де лежить середній результат з урахуванням випадковості. Це 95% інтервал. Він про середнє, а не про окремі угоди.';
export const NOT_IN_R = 'Цей запуск рахує, як часто ціна доходила до цілі, без спреду. З результатами в R не порівнювати. Щоб отримати результат у R, запустіть сетап знову з ціллю.';

export const tradesText = (n: number) => `${count(n)} ${plural(n, 'угода', 'угоди', 'угод')}`;
/** Under the title: what was run, and how many trades came of it. */
export const DISCLAIMER = 'Описовий результат на історичних даних. Не прогноз і не порада.';
export function runLine({setup, request, source, trades}: HypothesisDetail): string {
  const entry = `вхід ${timeframeLabel(request.observation_tf_s)}`;
  return [source.profile.symbol, directionName(request.direction),
    usesOf(setup, request.plan?.id ?? null).setup_timeframe ? `сетап ${timeframeLabel(request.zone_tf_s)}, ${entry}` : entry,
    request.years ? `${request.years.length > 1 ? 'роки' : 'рік'} ${yearsText(request.years)}` : runPeriod(request), ...(trades ? [tradesText(trades.trades)] : [])].join(' · ');
}
const inYears = (years: number[]) => `${years.length > 1 ? 'роки' : 'рік'} ${yearsText(years)}`;
/** What changes the meaning of the numbers: one sentence for each, and nothing when there is nothing to say. */
export function warnings({summary, years, historyFrom, request, trades}: Pick<HypothesisDetail, 'summary' | 'years' | 'historyFrom' | 'request' | 'trades'>): string[] {
  const said: string[] = [], late = (years ?? []).filter(row => row.historyFrom !== null).map(row => row.year);
  if (historyFrom !== null) said.push(shortHistory(historyFrom, request.start_us));
  if (late.length) said.push(`Даних до початку періоду бракує (${inYears(late)}): випадки, що почалися раніше, сюди не ввійшли.`);
  const side = trades && (trades.net ?? trades.gross);
  if (side && side.ends.unknown) said.push(`Угод із невідомим кінцем: ${count(side.ends.unknown)}. У середнє їх не враховано${
    side.unknown_as_loss_r === null ? '.' : `; якби кожна була −1R, середнє було б ${inR(side.unknown_as_loss_r)}.`}`);
  const gaps = summary.long?.long_gaps.cases ?? 0, where = (years ?? []).filter(row => row.summary.long?.long_gaps.cases).map(row => row.year);
  if (gaps) said.push(`Випадків із пропуском котирувань понад 5 хв: ${count(gaps)} із ${count(summary.candidates)}${where.length ? ` (${inYears(where)})` : ''}.`);
  return said;
}
/** A run that divides its entries shows, and counts as, one variant for the whole and one for every division. */
export function dividedText(layers: number): string {
  return layers > 1 ? 'Тут чотири результати: увесь сетап, сетап за кожною з двох умов і за обома разом. Тому запуск рахується за чотири варіанти, а не за один. Якщо сетап без умов уже рахувався, додаються лише три варіанти з умовами.' :
    'Тут два результати: увесь сетап і сетап за умови. Тому запуск рахується за два варіанти, а не за один. Якщо сетап без умови вже рахувався, додається лише умова.';
}
/** «772 випадки → 462 угоди». */
export const pathShort = (candidates: number, {trades}: Trades) => `${casesText(candidates)} → ${tradesText(trades)}`;
