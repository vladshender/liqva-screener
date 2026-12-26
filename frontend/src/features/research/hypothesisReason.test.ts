import { describe, expect, it } from 'vitest';
import recorded from '../../api/fixtures/hypothesis/reasons.json';
import type { CaseRow } from '../../api/hypothesisCases';
import { endingShort, lossNote, tradeReason } from './hypothesisReason';

// The numbers were made by the rules of a trade: `tests/unit/test_trade_reasons.py` checks that they still are.
type Direction = 'long' | 'short';
const examples = recorded as unknown as {name: string; direction: Direction; row: Pick<CaseRow, 'entry' | 'trade'>}[];
const find = (name: string, direction: Direction, spread: string | null) => {
  const found = examples.filter(e => e.name === name && e.direction === direction && e.row.entry!.spread_pips === spread);
  expect(found).toHaveLength(1);
  return found[0];
};
const WHY = 'Чому такий результат', OPENED = 'Хвилина відкрилася вже за стопом', MORE = 'Тому збиток більший за 1R.';
const BOTH = 'У цій хвилині ціна була і на стопі, і на цілі. Що раніше — з хвилинних даних не видно, тому рахуємо стоп.';
const STOP = 'Ціна торкнулася стопа: це −1R.', TARGET = 'Ціна торкнулася цілі.', TIME = 'Ні стопа, ні цілі за відведений час. Вийшли за останньою ціною.';
const CLOSED = 'Ринок закривався, тому вийшли за останньою ціною.', UNKNOWN = 'Немає котирувань понад 5 хв, або дані чи період закінчилися. Результат невідомий.';
const PAID = 'Ще 0,30R забрав спред: стоп 1 піпс, спред 0,3.', OTHER = 'Без спреду угода завершилася б інакше:', SAME = 'Без спреду було б те саме, лише';
const WITHIN = 'Спред уже в цьому результаті: стоп Short спрацьовує за ціною купівлі (Ask).';
const NOT_YET = 'На графіку ціна стопа тоді ще не торкнулася: його зачепив спред.';

const long: [string, string | null, string, string][] = [
  ['beyond the stop', '0.3000', 'Чому −1,80R, а не −1R', `${OPENED}: стоп 1,27090, а ціна 1,27085. ${MORE} ${PAID}`],
  ['beyond the stop, and the target', '0.3000', 'Чому −1,80R, а не −1R', `${OPENED}: стоп 1,27090, а ціна 1,27085. ${MORE} ${PAID}`],
  ['stop and target', '0.3000', 'Чому −1,30R, а не −1R', `${BOTH} ${PAID}`],
  ['stop', '0.3000', 'Чому −1,30R, а не −1R', `${STOP} ${PAID}`],
  ['stop', '0.0000', WHY, STOP],
  ['target', '0.3000', WHY, `${TARGET} Це +2R, 0,30R забрав спред.`],
  ['target', '0.0000', WHY, TARGET],
  ['time', '0.3000', WHY, `${TIME} ${PAID}`],
  ['market closed', '0.3000', WHY, `${CLOSED} ${PAID}`],
  ['unknown', '0.3000', WHY, UNKNOWN],
];
const short: [string, string | null, string, string][] = [
  ['beyond the stop', '0.3000', 'Чому −1,80R, а не −1R', `${OPENED} за ціною купівлі (Ask): стоп 1,27910, а ціна 1,27918. ${MORE}`],
  ['beyond the stop, and the target', '0.3000', 'Чому −1,80R, а не −1R', `${OPENED} за ціною купівлі (Ask): стоп 1,27910, а ціна 1,27918. ${MORE}`],
  ['stop and target', '0.3000', WHY, `${BOTH} ${WITHIN}`],
  ['stop', '0.3000', WHY, `${STOP} ${WITHIN}`],
  ['target', '0.3000', WHY, TARGET],
  ['time', '0.3000', WHY, `${TIME} Ще 0,30R забрав спред.`],
  ['market closed', '0.3000', WHY, `${CLOSED} Ще 0,30R забрав спред.`],
  ['unknown', '0.3000', WHY, UNKNOWN],
  ['target without the spread', '0.3000', WHY, `${STOP} ${WITHIN} ${OTHER} ціль, 21.03.2024, 14:06, +2R. ${NOT_YET}`],
  ['stop without the spread, later', '0.3000', WHY, `${STOP} ${WITHIN} ${SAME} пізніше: стоп, 21.03.2024, 14:06, −1R. ${NOT_YET}`],
  ['time without the spread', '0.3000', WHY, `${STOP} ${WITHIN} ${OTHER} час вийшов, 21.03.2024, 14:19, 0R. ${NOT_YET}`],
  ['unknown without the spread', '0.3000', WHY, `${STOP} ${WITHIN} ${OTHER} невідомо. ${NOT_YET}`],
  ['beyond the stop by Ask alone', '0.3000', 'Чому −1,10R, а не −1R', `${OPENED} за ціною купівлі (Ask): стоп 1,27910, а ціна 1,27911. ${MORE} ${OTHER} час вийшов, 21.03.2024, 14:19, 0R. ${NOT_YET}`],
  ['beyond the stop by Ask, the chart touched it', '0.3000', 'Чому −1,10R, а не −1R', `${OPENED} за ціною купівлі (Ask): стоп 1,27910, а ціна 1,27911. ${MORE}`],
  ['beyond the stop by Ask, the chart touched it later', '0.3000', 'Чому −1,10R, а не −1R', `${OPENED} за ціною купівлі (Ask): стоп 1,27910, а ціна 1,27911. ${MORE} ${OTHER} стоп, 21.03.2024, 14:06, −1R. ${NOT_YET}`],
  ['target met later', '0.3000', WHY, `${TARGET} ${SAME} раніше: ціль, 21.03.2024, 14:03, +2R.`],
  ['time in place of the target', '0.3000', WHY, `${TIME} ${OTHER} ціль, 21.03.2024, 14:03, +2R.`],
];
/** A file without a spread: the same reasons, and not a word about it. */
const bare = (direction: Direction): [string, string | null, string, string][] => {
  const [stop, price] = direction === 'long' ? ['1,27090', '1,27085'] : ['1,27910', '1,27915'], beyond = `${OPENED}: стоп ${stop}, а ціна ${price}. ${MORE}`;
  return [['beyond the stop', null, 'Чому −1,50R, а не −1R', beyond], ['beyond the stop, and the target', null, 'Чому −1,50R, а не −1R', beyond], ['stop and target', null, WHY, BOTH],
    ['stop', null, WHY, STOP], ['target', null, WHY, TARGET], ['time', null, WHY, TIME], ['market closed', null, WHY, CLOSED], ['unknown', null, WHY, UNKNOWN]];
};
const told = [...[...long, ...bare('long')].map(of => ['long', ...of] as const), ...[...short, ...bare('short')].map(of => ['short', ...of] as const)];

describe('the reason of a result', () => {
  it.each(told)('%s · %s · spread %s', (direction, name, spread, title, text) => {
    expect(tradeReason(find(name, direction, spread))).toEqual({title, text});
  });
  it('is told for every recorded trade', () => { expect(told).toHaveLength(examples.length); });
  it('a loss that is shown as 1R is not called larger, and a pip is counted in its own form', () => {
    const {row: {entry, trade}} = find('stop', 'long', '0.3000');
    const near = {direction: 'long' as const, row: {entry: {...entry!, stop_pips: '5.0000', spread_pips: '0.0200'}, trade: {...trade!, net: {...trade!.net!, r: '-1.004000000000'}}}};
    expect(tradeReason(near)).toEqual({title: WHY, text: `${STOP} Ще 0,004R забрав спред: стоп 5 піпсів, спред 0,02.`});
  });
  it('prices are compared by their digits, whatever their length is', () => {
    const {row: {entry, trade}} = find('stop', 'long', null), row = (price: string, stop: string) => ({entry: {...entry!, stop}, trade: {...trade!, gross: {...trade!.gross, price}}});
    expect(endingShort({direction: 'long', row: row('9.99', '10.0')})).toBe('Стоп · ціна відкрилася за ним');
    expect(endingShort({direction: 'long', row: row('1.2709', '1.27090')})).toBe('Стоп');
    expect(endingShort({direction: 'short', row: row('10.0', '9.99')})).toBe('Стоп · ціна відкрилася за ним');
  });
});

describe('the list', () => {
  it('names an unusual stop in the row', () => {
    for (const direction of ['long', 'short'] as const) {
      const names = Object.fromEntries(examples.filter(e => e.direction === direction && e.row.entry!.spread_pips === '0.3000').map(e => [e.name, endingShort(e)]));
      expect(names).toMatchObject({'beyond the stop': 'Стоп · ціна відкрилася за ним', 'beyond the stop, and the target': 'Стоп · ціна відкрилася за ним', 'stop and target': 'Стоп і ціль в одній хвилині',
        stop: 'Стоп', target: 'Ціль', time: 'Час вийшов', 'market closed': 'Ринок закрився', unknown: 'Невідомо'});
    }
  });
  it('blames the spread only where it can be the reason', () => {
    expect(lossNote('long', true)).toBe('Збиток більший за 1R буває, коли ціна відкрилася за стопом або коли спред великий порівняно зі стопом. Причину видно в кожній угоді.');
    for (const note of [lossNote('short', true), lossNote('long', false)]) expect(note).toBe('Збиток більший за 1R буває, коли ціна відкрилася за стопом. Причину видно в кожній угоді.');
  });
});
