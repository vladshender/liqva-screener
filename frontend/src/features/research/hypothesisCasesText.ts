import type { Condition, HypothesisDetail, Outcome, Setup } from '../../api/hypotheses';
import { matches, type CaseCount, type CaseFilter, type CaseGroup, type CaseOrder, type CaseRow, type Moment } from '../../api/hypothesisCases';
import type { ChosenPlan } from '../../api/hypothesisTrades';
import { timeframeLabel } from './hypothesisForm';
import { groupNames, layerName } from './hypothesisLayers';
import { outcomeLabels, outcomeNote } from './hypothesisPresentation';
import { beyondStop, shownSide } from './hypothesisReason';
import { endNames, inPips, inR, reasonText } from './hypothesisTradesText';
import { readableUtc } from './presentation';

export const caseGroups: Record<CaseGroup, {name: string; ending: string; every: string; empty: string}> = {
  trade: {name: 'Угоди', ending: 'Чим завершилася', every: 'Усі', empty: 'Жоден випадок не став угодою.'},
  no_trade: {name: 'Дійшли до входу, але не стали угодою', ending: 'Причина', every: 'Усі причини', empty: 'Входів, які не стали угодою, немає.'},
  entered: {name: 'Випадки', ending: 'Чим завершився', every: 'Усі', empty: 'Жоден випадок не дійшов до входу.'},
  no_entry: {name: 'Не дійшли до входу', ending: 'Де зупинився', every: 'Усі кроки й причини', empty: 'Випадків, які зупинилися до входу, немає.'},
};
export const CASES_NOTE = 'Список лише для перегляду. Вибирати окремі угоди після перегляду — це підгонка під минуле: на нових даних такий відбір не працює.';
const ORDERS = {date: {name: 'Від найдавнішої', line: 'від найдавнішої', note: null},
  worst: {name: 'Від найгіршої', line: 'від найгіршої', note: 'Лише щоб знайти угоду. Правило за найгіршими — теж підгонка.'},
  best: {name: 'Від найкращої', line: 'від найкращої', note: 'Лише щоб знайти угоду. Правило за найкращими — теж підгонка.'}} as const;
export type OrderKey = keyof typeof ORDERS;
export const orderKeys = Object.keys(ORDERS) as OrderKey[], orderOf = (order: CaseOrder | undefined) => ORDERS[order ?? 'date'];
export const REPEATED = 'Цей випадок є у списку двічі: він чекав крізь невибраний рік, і результат рахує його в обох роках.';
export const WINNER_UNKNOWN = 'Його немає в цьому запуску: він з’явився до початку періоду або року, тому ціни не показуємо.';

/** A price as it is quoted, with all its digits. */
export const priceText = (value: string | null) => value === null ? '—' : value.replace('.', ',');
/** The clock of the server is written by the server: no time zone is known here. */
export function serverTime({server}: Moment): string {
  const [date, clock] = server.split('T'), [year, month, day] = date.split('-');
  return `${day}.${month}.${year}, ${clock.endsWith(':00') ? clock.slice(0, 5) : clock}`;
}
export const utcTime = ({us}: Moment) => readableUtc(us);
/** «1,10340» or «1,10340–1,10420». */
export const originText = ({level, zone}: Pick<CaseRow, 'level' | 'zone'>) =>
  zone ? `${priceText(zone.lower)}–${priceText(zone.upper)}` : priceText(level);

const isOutcome = (key: string): key is Outcome => Object.hasOwn(outcomeLabels, key);
const outcomeName = (key: string) => isOutcome(key) ? outcomeLabels[key].name : key;
export const stepName = (setup: Setup, state: string) => setup.steps.find(s => s.state === state)?.name ?? outcomeName(state);
export function endingName(setup: Setup, plan: ChosenPlan | undefined, group: CaseGroup, reason: string): string {
  if (group === 'trade') return Object.hasOwn(endNames, reason) ? endNames[reason as keyof typeof endNames].name : reason;
  return group === 'no_trade' && plan ? reasonText(setup, plan, reason) : outcomeName(reason);
}

// ---- the filter: every number is a sum of the counts of the answer, so they always agree with each other
export type Option = {value: string; label: string; cases: number};
const sum = (counts: CaseCount[]) => counts.reduce((all, c) => all + c.cases, 0);
const inYear = (counts: CaseCount[], year: number | null) => counts.filter(c => year === null || c.year === year);
export const groupCases = (counts: CaseCount[], group: CaseGroup, year: number | null) => sum(inYear(counts, year).filter(c => c.group === group));
export const optionKey = ({step, reason}: Pick<CaseFilter, 'step' | 'reason'>) => reason === null && step === null ? '' : `${step ?? ''}|${reason ?? ''}`;
export function optionOf(key: string): Pick<CaseFilter, 'step' | 'reason'> {
  const [step, reason] = key.split('|');
  return {step: step || null, reason: reason || null};
}
/** Endings and reasons of a group in the order of the result; cases without an entry are asked by a step first. */
export function endingOptions(counts: CaseCount[], setup: Setup, plan: ChosenPlan | undefined, group: CaseGroup, year: number | null): Option[] {
  const mine = counts.filter(c => c.group === group), cases = (filter: Pick<CaseFilter, 'step' | 'reason'>) =>
    sum(inYear(mine, year).filter(c => matches(c, {group, year, ...filter})));
  // The server names them by ids only: the order of steps is that of the setup, of endings that of the result.
  const states = setup.steps.map(s => s.state), endings = Object.keys(outcomeLabels), sorted = <T,>(values: T[], order: T[]) =>
    [...new Set(values)].sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const option = (filter: Pick<CaseFilter, 'step' | 'reason'>, label: string) => ({value: optionKey(filter), label, cases: cases(filter)});
  return sorted<string | null>(mine.map(c => c.step), states).flatMap(step => [
    ...(step === null ? [] : [option({step, reason: null}, `${stepName(setup, step)}: усі`)]),
    ...sorted(mine.filter(c => c.step === step).map(c => c.reason), group === 'trade' ? Object.keys(endNames) : endings).map(reason => {
      const name = endingName(setup, plan, group, reason);
      return option({step, reason}, step === null ? name : `${stepName(setup, step)}: ${name.toLowerCase()}`);
    }),
  ]);
}
export const yearOptions = (counts: CaseCount[], filter: CaseFilter): Option[] => [...new Set(counts.map(c => c.year))].sort((a, b) => a - b).map(year =>
  ({value: String(year), label: String(year), cases: sum(counts.filter(c => c.year === year && matches(c, filter)))}));

// ---- one case
/** `closing`: the price of a step of a setup is the close of its candle; an entry and an exit have the price of the trade. */
export type CaseStep = {name: string; note: string; at: Moment | null; candle: Moment | null; price: string; caption: string | null};
/** The whole way of a case. A trade ends by its plan: the steps of the setup go only up to its signal. */
export function caseSteps(setup: Setup, plan: ChosenPlan | undefined, row: CaseRow, direction: HypothesisDetail['request']['direction']): CaseStep[] {
  // A step without a close stands at the level or the zone of the case, when there is one.
  const origin = row.zone || row.level !== null ? {price: originText(row), caption: row.zone ? 'зона' : 'рівень'} : {price: '—', caption: null};
  const steps: CaseStep[] = row.steps.map(({state, candle, known, close}) => {
    const told = setup.steps.find(s => s.state === state);
    return {name: stepName(setup, state), note: told?.note ?? (isOutcome(state) ? outcomeNote(setup, state) : ''), at: known, candle, ...(close === null ? origin : {price: priceText(close), caption: 'закриття свічки'})};
  }), own = {candle: null, caption: null}, side = shownSide(row);
  if (row.group === 'no_trade' && row.entry) steps.push({...own, name: 'Вхід без угоди', note: endingName(setup, plan, row.group, row.reason), at: row.entry.at, price: priceText(row.entry.price)});
  if (side && row.entry) {
    const {name, note} = endNames[side.end];
    steps.push({...own, name: 'Вхід', note: 'Угоду відкрито', at: row.entry.at, price: priceText(row.entry.price)},
      {...own, name: `Вихід: ${name.toLowerCase()}`, note: side.end !== 'stop' ? note : beyondStop({direction, row}) ? 'Хвилина відкрилася вже за стопом' : 'Ціна торкнулася стопа', at: side.at, price: priceText(side.price)});
  }
  // The end of a period is not an event of the case: nothing happened to it.
  if (row.reason === 'censored') steps.push({...own, ...outcomeLabels.censored, at: null, price: '—'});
  return steps;
}
/** A candle of the same day needs no date of its own. */
export function candleTime({at, candle}: CaseStep): string {
  if (!candle) return '—';
  const shown = serverTime(candle);
  return at?.server.slice(0, 10) === candle.server.slice(0, 10) ? shown.slice(12) : shown;
}
/** Only what the case has. */
export function caseFacts(row: CaseRow, conditions: Condition[]): [string, string][] {
  const facts: [string, string][] = [], {entry, trade} = row, add = (name: string, text: string) => { facts.push([name, text]); };
  if (trade) {
    add(trade.net ? 'До витрат' : 'До витрат, спреду у файлі немає', inR(trade.gross.r));
    if (trade.net) add('Після спреду', inR(trade.net.r));
  }
  if (entry?.spread_pips != null) add('Спред на вході, піпси', inPips(entry.spread_pips));
  if (entry?.stop_pips != null) add('Стоп, піпси', inPips(entry.stop_pips));
  if (trade) {
    add('Ночей', String(trade.nights));
    if (trade.net?.doubtful || trade.gross.doubtful) add('Стоп і ціль в одній хвилині', 'Так, зараховано як стоп');
  }
  if (row.level !== null || row.zone) add(row.zone ? 'Зона' : 'Рівень', originText(row));
  if (row.window) add('Години рівня', `${serverTime(row.window.start)} – ${serverTime(row.window.end)}`);
  if (row.pivot) add('Свічка рівня', serverTime(row.pivot));
  if (row.merged_into) add('Цей вхід узяв інший рівень', row.merged_into.listed ? originText(row.merged_into) : WINNER_UNKNOWN);
  for (const layer of row.layers ?? []) add(layerName(layer, conditions), groupNames[layer.state]);
  return facts;
}
/** Where to look at an entry; a case without one has nothing to check. */
export function whereToFind({entry, steps, trade}: CaseRow, {request, source}: Pick<HypothesisDetail, 'request' | 'source'>): string | null {
  const last = entry && steps.filter(step => BigInt(step.known.us) <= BigInt(entry.at.us)).at(-1);
  if (!last) return null;
  return `Відкрийте ${source.profile.symbol}, ${timeframeLabel(request.observation_tf_s)}, у MT5 цього самого сервера й перейдіть на ${serverTime(last.candle)}.` +
    (request.direction === 'short' && trade?.net ? ' MT5 малює ціну продажу (Bid), а Short закривають за ціною купівлі (Ask), тому виходу на стопі на графіку може не бути видно.' : '');
}
/** The same moments in UTC, for whoever checks the files. */
export function utcFacts(steps: CaseStep[], row: CaseRow): [string, string][] {
  const {trade, window, pivot} = row, facts = steps.flatMap(({name, at}): [string, string][] => at ? [[name, utcTime(at)]] : []);
  if (trade?.net && (trade.net.end !== trade.gross.end || trade.net.at.us !== trade.gross.at.us)) facts.push(['Вихід, якби спреду не було', utcTime(trade.gross.at)]);
  if (window) facts.push(['Години рівня', `${utcTime(window.start)} – ${utcTime(window.end)}`]);
  if (pivot) facts.push(['Свічка рівня', utcTime(pivot)]);
  return facts;
}
