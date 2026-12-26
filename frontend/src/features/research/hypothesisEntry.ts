import type { Condition, Direction, EntryHours, EntryRules, HypothesisBody, Layer, LevelCity, LevelHours } from '../../api/hypotheses';
import { minuteOf } from '../../api/hypotheses';
import { samePlan, type Trades } from '../../api/hypothesisTrades';
import { timeframeLabel, usualHours, type HoursField } from './hypothesisForm';
import { layerName, layerRule, layersText, sameLayers } from './hypothesisLayers';
import { count } from './presentation';

/** What an entry needs besides its setup, in the words of the form, the results and the comparison. */
export const cityNames: Record<LevelCity, string> = {london: 'Лондон', new_york: 'Нью-Йорк', tokyo: 'Токіо'};
const cityOf: Record<LevelCity, string> = {london: 'Лондона', new_york: 'Нью-Йорка', tokyo: 'Токіо'};
export const WHOLE_DAY = 'Весь день';
const overMidnight = ({start, end}: Pick<EntryHours, 'start' | 'end'>) => end !== '00:00' && end < start;
/** «Лондон, 08:00–17:00»; the report says the same. */
export const hoursText = (hours: LevelHours) => `${cityNames[hours.city]}, ${hours.start}–${hours.end}${overMidnight(hours) ? ' наступного дня' : ''}`;

type Rules = EntryRules & {context?: Layer[]; level_hours?: LevelHours};
/** Which price of the hours is the level. */
const levelPrice = (direction: Direction) => direction === 'long' ? 'низ' : 'верх';
/** One line after the name of a run; null when nothing but the setup decides. */
export function rulesText({context, context_required, hours, level_hours: level}: Rules, conditions: Condition[]): string | null {
  const layers = context_required ? `Умова входу: ${context!.map(layer => layerName(layer, conditions)).join(' + ')}` : layersText(context, conditions);
  return [level && `Години рівня: ${hoursText(level)}`, hours && `Години входу: ${hoursText(hours)}`, layers].filter(Boolean).join(' · ') || null;
}
/** What limits the entries, for a short line of a list: «вхід 08:00–17:00, Лондон · 4 год: у зоні FVG». */
export const conditionsShort = ({hours, context, context_required}: Rules, conditions: Condition[]): string | null =>
  [hours && `вхід ${hours.start}–${hours.end}, ${cityNames[hours.city]}`, ...(context_required ? context!.map(layer => layerName(layer, conditions)) : [])].filter(Boolean).join(' · ') || null;
/** The same as facts of a run: one for each rule. */
export const rulesFacts = ({context = [], context_required, hours, level_hours: level, direction}: Rules & {direction: Direction}, conditions: Condition[]): [string, string][] => [
  ...(level ? [['Години рівня', `${hoursText(level)}, місцевий час; рівень — ${levelPrice(direction)} цих годин`] as [string, string]] : []),
  ...(hours ? [['Години входу', `${hoursText(hours)}, місцевий час`] as [string, string]] : []),
  ...context.map((layer): [string, string] => [`Старший таймфрейм: ${timeframeLabel(layer.timeframe_s)}`, layerRule(layer, conditions)]),
  ...(context_required ? [['Старший таймфрейм', 'обов’язкова умова входу'] as [string, string]] : [])];
/** Names alone would hide another number of candles. */
export const requiredText = (layers: Layer[], conditions: Condition[]) => layers.map(layer => `${layerName(layer, conditions)}, ${count(layer.bars)} св.`).join(' + ');
type Asked = Pick<HypothesisBody, 'plan'> & Rules;
/** Two runs trade the same entries of one setup, from the same levels and by the same plan. */
export const sameTrades = (a: Asked, b: Asked) => sameLayers(a.context, b.context) && samePlan(a.plan, b.plan) &&
  a.context_required === b.context_required && JSON.stringify(a.hours) === JSON.stringify(b.hours) &&
  JSON.stringify(a.level_hours) === JSON.stringify(b.level_hours);

// ---- the form
export const hoursField = (hours: EntryHours | undefined): HoursField => hours ?? usualHours;
type Wrong = {field: 'start' | 'end'; text: string};
const times = ({start, end}: Pick<LevelHours, 'start' | 'end'>) => [['start', start], ['end', end]] as const;
function clockProblem(hours: Pick<LevelHours, 'start' | 'end'>): Wrong | null {
  for (const [field, time] of times(hours)) if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return {field, text: 'Введіть час від 00:00 до 23:59, наприклад 08:00.'};
  return hours.start === hours.end ? {field: 'end', text: 'Початок і кінець мають відрізнятися.'} : null;
}
/** The server has the same limits; the first wrong field is named. */
export function hoursProblem({city, start, end}: HoursField, entry_s: number): Wrong | null {
  if (city === null) return null;
  return clockProblem({start, end}) ?? (((minuteOf(end) - minuteOf(start) + 1440) % 1440) * 60 < entry_s ? {field: 'end', text: `Вікно не може бути коротшим за свічку входу, ${entry_s / 60} хв.`} : null);
}
export const requestHours = ({city, start, end}: HoursField): EntryHours | null => city && {city, start, end};
export const hoursHint = ({city, start, end}: HoursField) =>
  `Це місцевий час ${cityOf[city!]}: літній час ураховується сам.${start && end && overMidnight({start, end}) ? ' Вікно закінчується наступного дня.' : ''}`;
/** Hours made of whole entry candles are never shorter than one of them. */
export function levelProblem(hours: LevelHours, entry_s: number): Wrong | null {
  const wrong = clockProblem(hours), split = wrong ? undefined : times(hours).find(([, time]) => minuteOf(time) * 60 % entry_s);
  return split ? {field: split[0], text: entry_s === 3600 ? 'Для входу 1 год вкажіть цілу годину, наприклад 08:00.' :
    `Час має ділитися на свічку входу, ${entry_s / 60} хв, наприклад 08:${String(entry_s / 60).padStart(2, '0')}.`} : wrong;
}
export const levelHint = ({city, start, end}: LevelHours, direction: Direction) => `Рівень — ${levelPrice(direction)} цих годин. Це місцевий час ${cityOf[city]}: ` +
  `${city === 'tokyo' ? 'там годинник не переводять' : 'літній час ураховується сам'}.${start && end && overMidnight({start, end}) ? ' Години закінчуються наступного дня.' : ''}`;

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
