import type { City, Condition, EntryHours, EntryRules, HypothesisBody, Layer } from '../../api/hypotheses';
import { samePlan, type Trades } from '../../api/hypothesisTrades';
import { timeframeLabel, usualHours, type HoursField } from './hypothesisForm';
import { layerName, layerRule, layersText, sameLayers } from './hypothesisLayers';
import { count } from './presentation';

/** What an entry needs besides its setup, in the words of the form, the results and the comparison. */
export const cityNames: Record<City, string> = {london: 'Лондон', new_york: 'Нью-Йорк'};
const cityOf: Record<City, string> = {london: 'Лондона', new_york: 'Нью-Йорка'};
export const WHOLE_DAY = 'Весь день';
const overMidnight = ({start, end}: Pick<EntryHours, 'start' | 'end'>) => end !== '00:00' && end < start;
/** «Лондон, 08:00–17:00»; the report says the same. */
export const hoursText = (hours: EntryHours) => `${cityNames[hours.city]}, ${hours.start}–${hours.end}${overMidnight(hours) ? ' наступного дня' : ''}`;

type Rules = EntryRules & {context?: Layer[]};
/** One line after the name of a run; null when nothing but the setup decides. */
export function rulesText({context, context_required, hours}: Rules, conditions: Condition[]): string | null {
  const layers = context_required ? `Умова входу: ${context!.map(layer => layerName(layer, conditions)).join(' + ')}` : layersText(context, conditions);
  return [hours && `Години входу: ${hoursText(hours)}`, layers].filter(Boolean).join(' · ') || null;
}
/** The same as facts of a run: one for each rule. */
export const rulesFacts = ({context = [], context_required, hours}: Rules, conditions: Condition[]): [string, string][] => [
  ...(hours ? [['Години входу', `${hoursText(hours)}, місцевий час`] as [string, string]] : []),
  ...context.map((layer): [string, string] => [`Старший таймфрейм: ${timeframeLabel(layer.timeframe_s)}`, layerRule(layer, conditions)]),
  ...(context_required ? [['Старший таймфрейм', 'обов’язкова умова входу'] as [string, string]] : [])];
/** Names alone would hide another number of candles. */
export const requiredText = (layers: Layer[], conditions: Condition[]) => layers.map(layer => `${layerName(layer, conditions)}, ${count(layer.bars)} св.`).join(' + ');
type Asked = Pick<HypothesisBody, 'plan'> & Rules;
/** Two runs trade the same entries of one setup by the same plan. */
export const sameTrades = (a: Asked, b: Asked) => sameLayers(a.context, b.context) && samePlan(a.plan, b.plan) &&
  a.context_required === b.context_required && JSON.stringify(a.hours) === JSON.stringify(b.hours);

// ---- the form
export const hoursField = (hours: EntryHours | undefined): HoursField => hours ?? usualHours;
const minutes = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));
/** The server has the same limits; the first wrong field is named. */
export function hoursProblem({city, start, end}: HoursField, entry_s: number): {field: 'start' | 'end'; text: string} | null {
  if (city === null) return null;
  for (const [field, time] of [['start', start], ['end', end]] as const) if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return {field, text: 'Введіть час від 00:00 до 23:59, наприклад 08:00.'};
  if (start === end) return {field: 'end', text: 'Початок і кінець мають відрізнятися.'};
  return ((minutes(end) - minutes(start) + 1440) % 1440) * 60 < entry_s ? {field: 'end', text: `Вікно не може бути коротшим за свічку входу, ${entry_s / 60} хв.`} : null;
}
export const requestHours = ({city, start, end}: HoursField): EntryHours | null => city && {city, start, end};
export const hoursHint = ({city, start, end}: HoursField) =>
  `Це місцевий час ${cityOf[city!]}: літній час ураховується сам.${start && end && overMidnight({start, end}) ? ' Вікно закінчується наступного дня.' : ''}`;

// ---- the result
const gates: Record<string, string> = {
  outside_hours: 'поза годинами входу', condition_not_met: 'умову старшого таймфрейму не виконано', condition_unknown: 'умова старшого таймфрейму невідома: замало даних',
};
export const gateText = (reason: string): string | undefined => gates[reason];
type Counted = Pick<Trades, 'entries' | 'trades' | 'no_trade'>;
/** How many entries each rule left, in the order they are asked; empty for a run without them. */
export function gateSteps({entries, no_trade: {outside_hours: outside, condition_not_met: other, condition_unknown: unknown}}: Counted): [string, number][] {
  const inside = entries - (outside ?? 0), steps: [string, number][] = [];
  if (outside !== undefined) steps.push(['Вхід у вибрані години', inside]);
  if (other !== undefined) steps.push(['Умову старшого таймфрейму виконано', inside - other - (unknown ?? 0)]);
  return steps;
}
/** «Входів 120 → поза годинами 60 → … → угод 25»; null without such rules. */
export function wayText(value: Counted): string | null {
  const {outside_hours: outside, condition_not_met: other, condition_unknown: unknown, ...plan} = value.no_trade;
  if (outside === undefined && other === undefined) return null;
  return [`Входів ${count(value.entries)}`, outside !== undefined && `поза годинами ${count(outside)}`,
    other !== undefined && `умову не виконано ${count(other)}`, other !== undefined && `умова невідома ${count(unknown ?? 0)}`,
    `немає угоди за планом ${count(Object.values(plan).reduce((sum, n) => sum + n, 0))}`, `угод ${count(value.trades)}`].filter(Boolean).join(' → ');
}
/** Why there is no trade at all, when the rules have a part in it. */
export function noTradesText(value: Counted): string | null {
  const steps = gateSteps(value), {outside_hours: hours, condition_not_met: layers} = value.no_trade;
  if (value.trades || !value.entries || !steps.length) return null;
  const who = hours === undefined ? 'Умова старшого таймфрейму не пропустила' : layers === undefined ? 'Години входу не пропустили' : 'Години входу й умова старшого таймфрейму не пропустили';
  const left = steps.at(-1)![1];
  return left === value.entries ? null : left ? 'Угод немає: частину входів не пропустили умови, решта не стали угодами за планом.' :
    `Угод немає: ${who.replace(/^./, first => first.toLowerCase())} жодного входу.`;
}
/** Which candles random entries are taken from. */
export const randomText = ({hours, context_required}: EntryRules) => `Випадковий вхід — інша свічка тієї самої ${hours ? `місцевої години (${cityNames[hours.city]})` : 'години UTC'}, той самий бік, ` +
  `план і відстані до стопа й цілі, спред її власної хвилини.${hours || context_required ? ` Вона виконує ті самі умови: ${[hours && 'години входу', context_required && 'старший таймфрейм'].filter(Boolean).join(' і ')}.` : ''}`;
