import type { Outcome, Setup } from '../../api/hypotheses';
import { matches, type CaseCount, type CaseFilter, type CaseGroup, type CaseRow, type CaseSide, type Moment } from '../../api/hypothesisCases';
import type { ChosenPlan } from '../../api/hypothesisTrades';
import { outcomeLabels, outcomeNote } from './hypothesisPresentation';
import { endNames, inPips, inR, reasonText } from './hypothesisTradesText';
import { readableUtc } from './presentation';

export const caseGroups: Record<CaseGroup, {name: string; ending: string; every: string; empty: string}> = {
  trade: {name: 'Угоди', ending: 'Завершення', every: 'Усі завершення', empty: 'Жоден випадок не став угодою.'},
  no_trade: {name: 'Вхід без угоди', ending: 'Причина', every: 'Усі причини', empty: 'Входів, які не стали угодою, немає.'},
  entered: {name: 'З входом', ending: 'Завершення', every: 'Усі завершення', empty: 'Жоден випадок не дійшов до входу.'},
  no_entry: {name: 'Без входу', ending: 'Де зупинився', every: 'Усі кроки й причини', empty: 'Випадків, які зупинилися до входу, немає.'},
};
export const CASES_NOTE = 'Список лише для перегляду. Вибирати окремі угоди після перегляду — це підгонка під минуле: на нових даних такий відбір не працює.';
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
export const sideText = (side: CaseSide) => `${inR(side.r)} · ${endNames[side.end].name.toLowerCase()}`;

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
export type CaseStep = {name: string; note: string; at: Moment | null; candle: Moment | null; price: string | null};
/** The whole way of a case. A trade ends by its plan: the steps of the setup go only up to its signal. */
export function caseSteps(setup: Setup, plan: ChosenPlan | undefined, row: CaseRow, afterSpread: boolean | null): CaseStep[] {
  const steps: CaseStep[] = row.steps.map(({state, candle, known, close}) => {
    const told = setup.steps.find(s => s.state === state);
    return {name: stepName(setup, state), note: told?.note ?? (isOutcome(state) ? outcomeNote(setup, state) : ''), at: known, candle, price: close};
  });
  if (row.group === 'no_trade' && row.entry) steps.push({name: 'Вхід без угоди', note: endingName(setup, plan, row.group, row.reason), at: row.entry.at, candle: null, price: row.entry.price});
  if (row.trade && row.entry) {
    const side = afterSpread && row.trade.net || row.trade.gross, {name, note} = endNames[side.end];
    steps.push({name: 'Вхід', note: 'Угоду відкрито', at: row.entry.at, candle: null, price: row.entry.price},
      {name: `Вихід: ${name.toLowerCase()}`, note, at: side.at, candle: null, price: side.price});
  }
  // The end of a period is not an event of the case: nothing happened to it.
  if (row.reason === 'censored') steps.push({...outcomeLabels.censored, at: null, candle: null, price: null});
  return steps;
}
/** Only what the case has. */
export function caseFacts(row: CaseRow, afterSpread: boolean | null): [string, string][] {
  const facts: [string, string][] = [], {entry, trade} = row, add = (name: string, text: string) => { facts.push([name, text]); };
  if (trade) {
    if (trade.net) add('R після спреду', sideText(trade.net));
    add(afterSpread ? 'R до витрат' : 'R до витрат, спреду в даних немає', sideText(trade.gross));
    if (trade.net && (trade.net.end !== trade.gross.end || trade.net.at.us !== trade.gross.at.us)) add('Вихід, якби спреду не було', `${utcTime(trade.gross.at)} UTC · ${serverTime(trade.gross.at)} MT5`);
  }
  if (entry?.spread_pips != null) add('Спред на вході, піпси', inPips(entry.spread_pips));
  if (trade) {
    add('Ночей', String(trade.nights));
    if (trade.net?.doubtful || trade.gross.doubtful) add('Стоп і ціль в одній хвилині', 'Так, зараховано як стоп');
  }
  if (row.window) add('Години рівня', `${utcTime(row.window.start)} – ${utcTime(row.window.end)} UTC · ${serverTime(row.window.start)} – ${serverTime(row.window.end)} MT5`);
  if (row.pivot) add('Свічка рівня', `${utcTime(row.pivot)} UTC · ${serverTime(row.pivot)} MT5`);
  if (row.merged_into) add('Цей вхід узяв інший рівень', row.merged_into.listed ? originText(row.merged_into) : WINNER_UNKNOWN);
  return facts;
}
