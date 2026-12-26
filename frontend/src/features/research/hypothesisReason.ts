import type { Direction } from '../../api/hypotheses';
import type { CaseRow, CaseSide } from '../../api/hypothesisCases';
import { pointUnits } from '../../api/wire';
import { exact } from './hypothesisPresentation';
import { priceText, serverTime } from './hypothesisCasesText';
import { endNames, inPips, inR } from './hypothesisTradesText';
import { plural } from './presentation';

/** Why a trade ended as it did: only its direction, prices and spread decide, never the setup. */
type Priced = {direction: Direction; row: Pick<CaseRow, 'entry' | 'trade'>};
const ONE = 10n ** 12n;

/** The side that the list shows. */
export const shownSide = ({trade}: Pick<CaseRow, 'trade'>): CaseSide | null => trade && (trade.net ?? trade.gross);

/** Prices of one row are compared as they are written, digit by digit. */
function above(a: string, b: string): boolean {
  const [x, y] = [a, b].map(value => value.split('.')), scale = Math.max(x[1]?.length ?? 0, y[1]?.length ?? 0);
  const [m, n] = [x, y].map(([whole, part = '']) => BigInt(whole + part.padEnd(scale, '0')));
  return m > n;
}
export function beyondStop({direction, row}: Priced): boolean {
  const side = shownSide(row), stop = row.entry?.stop ?? null;
  if (side?.end !== 'stop' || side.price === null || stop === null) return false;
  return direction === 'long' ? above(stop, side.price) : above(side.price, stop);
}
/** «Стоп · ціна відкрилася за ним»: the ending of a row with what makes it unusual. */
export function endingShort(of: Priced): string {
  const side = shownSide(of.row);
  if (!side) return '—';
  return beyondStop(of) ? 'Стоп · ціна відкрилася за ним' : side.end === 'stop' && side.doubtful ? 'Стоп і ціль в одній хвилині' : endNames[side.end].name;
}
/** A whole number of R is written without its zeros: «+2R». */
const told = (r: string) => { const units = pointUnits(r); return units !== 0n && units % ONE === 0n ? `${units < 0n ? '−' : '+'}${exact(r.replace('-', ''))}R` : inR(r); };
const pips = (value: string) => { const text = inPips(value); return `${text} ${text.includes(',') ? 'піпса' : plural(Number(text), 'піпс', 'піпси', 'піпсів')}`; };

export type Reason = {title: string; text: string};
export function tradeReason(of: Priced): Reason | null {
  const {direction, row: {entry, trade}} = of, side = shownSide(of.row);
  if (!entry || !trade || !side) return null;
  const long = direction === 'long', beyond = beyondStop(of), both = !beyond && side.doubtful;
  const r = side.r === null ? null : pointUnits(side.r), shown = inR(side.r);
  // A loss that is one R on the screen needs no other title.
  const large = side.end === 'stop' && r !== null && r < -ONE && shown !== '−1,00R';
  const title = large ? `Чому ${shown}, а не −1R` : 'Чому такий результат';
  const main = {
    stop: beyond ? `Хвилина відкрилася вже за стопом${!long && trade.net ? ' за ціною купівлі (Ask)' : ''}: стоп ${priceText(entry.stop)}, а ціна ${priceText(side.price)}. Тому збиток більший за 1R.` :
      both ? 'У цій хвилині ціна була і на стопі, і на цілі. Що раніше — з хвилинних даних не видно, тому рахуємо стоп.' : 'Ціна торкнулася стопа: це −1R.',
    target: 'Ціна торкнулася цілі.', time: 'Ні стопа, ні цілі за відведений час. Вийшли за останньою ціною.', market_closed: 'Ринок закривався, тому вийшли за останньою ціною.',
    unknown: 'Немає котирувань понад 5 хв, або дані чи період закінчилися. Результат невідомий.',
  }[side.end];
  return {title, text: [main, ...(trade.net ? spreadText(long, entry, trade.gross, trade.net) : [])].join(' ')};
}
/** A Long is closed by the price of the chart, so its spread only costs. A Short is closed by Ask: its spread may change the exit itself. */
function spreadText(long: boolean, entry: NonNullable<CaseRow['entry']>, gross: CaseSide, net: CaseSide): string[] {
  const other = gross.end !== net.end || gross.at.us !== net.at.us;
  // Both results are parts of one risk, so equal ones are written with the same digits.
  const same = gross.end === net.end && gross.r !== null && gross.r === net.r, later = BigInt(gross.at.us) > BigInt(net.at.us);
  // Ask met the stop, so the loss of a Short is one risk with the spread already in it.
  const within = !long && net.end === 'stop' && net.r !== null && pointUnits(net.r) === -ONE ? ['Спред уже в цьому результаті: стоп Short спрацьовує за ціною купівлі (Ask).'] : [];
  if (!long && other) return [
    ...within,
    `Без спреду ${same ? `було б те саме, лише ${later ? 'пізніше' : 'раніше'}` : 'угода завершилася б інакше'}: ${gross.end === 'unknown' ? 'невідомо' : `${endNames[gross.end].name.toLowerCase()}, ${serverTime(gross.at)}, ${told(gross.r!)}`}.`,
    ...(net.end === 'stop' && later ? ['На графіку ціна стопа тоді ще не торкнулася: його зачепив спред.'] : [])];
  if (gross.r === null || net.r === null || !long && (net.end === 'stop' || net.end === 'target')) return within;
  const paid = pointUnits(gross.r) - pointUnits(net.r);
  if (paid <= 0n) return [];
  const amount = inR(`${paid / ONE}.${String(paid % ONE).padStart(12, '0')}`).slice(1);
  if (net.end === 'target') return [`Це ${told(gross.r)}, ${amount} забрав спред.`];
  // Of a Short it is the spread of the exit; the row knows only that of the entry.
  return [long && entry.stop_pips !== null && entry.spread_pips !== null ? `Ще ${amount} забрав спред: стоп ${pips(entry.stop_pips)}, спред ${inPips(entry.spread_pips)}.` : `Ще ${amount} забрав спред.`];
}

/** Under the list: where a loss above 1R comes from. */
export const lossNote = (direction: Direction, afterSpread: boolean) => 'Збиток більший за 1R буває, коли ціна відкрилася за стопом' +
  `${direction === 'long' && afterSpread ? ' або коли спред великий порівняно зі стопом' : ''}. Причину видно в кожній угоді.`;
