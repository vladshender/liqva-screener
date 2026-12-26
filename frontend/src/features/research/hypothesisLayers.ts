import { createContext } from 'react';
import { contextStates, layerKey, layerTimeframes, MAX_LAYERS, pointUnits, type Condition, type Division, type HypothesisContext, type Layer, type LayerTimeframe,
  type ZoneTimeframe } from '../../api/hypotheses';
import { calendarCandles, timeframeLabel } from './hypothesisForm';
import { count, plural } from './presentation';

/** The conditions of the catalogue, for every place that names a layer. */
export const Conditions = createContext<Condition[]>([]);
const conditionOf = (conditions: Condition[], id: string) => conditions.find(c => c.id === id);
/** «4 год: у зоні FVG»; a condition the catalogue no longer has is named by its id. */
export const layerName = ({timeframe_s, condition}: Pick<Layer, 'timeframe_s' | 'condition'>, conditions: Condition[]) =>
  `${timeframeLabel(timeframe_s)}: ${conditionOf(conditions, condition)?.short ?? condition}`;
/** «+ 4 год: у зоні FVG», after the setup; null without layers. */
export const layersText = (layers: Pick<Layer, 'timeframe_s' | 'condition'>[] | undefined, conditions: Condition[]) =>
  layers?.length ? '+ ' + layers.map(layer => layerName(layer, conditions)).join(' + ') : null;
/** Everything a run asked of a larger timeframe: «Ціна в зоні FVG · Життя зони: 20 свічок». */
export function layerRule({condition, bars}: Layer, conditions: Condition[]): string {
  const known = conditionOf(conditions, condition), size = `${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')}`;
  return known ? `${known.name} · ${known.bars.label}: ${size}` : `${condition} · ${size}`;
}

/** «Життя зони (4 год) 30»: the numbers of candles that are not the usual ones; null when all are. */
export const changedLayers = (layers: Layer[] | undefined, conditions: Condition[]) => (layers ?? []).flatMap(({timeframe_s, condition, bars}) => {
  const known = conditionOf(conditions, condition)?.bars;
  return known && known.default[timeframe_s] !== bars ? [`${known.label} (${timeframeLabel(timeframe_s)}) ${count(bars)}`] : [];
}).join(' · ') || null;

// ---- the form
/** `bars` holds text as typed, or null for the usual number of its timeframe. */
export type LayerField = {timeframe_s: LayerTimeframe; condition: string; bars: string | null};
export const layerFields = (layers: Layer[] | undefined): LayerField[] => (layers ?? []).map(layer => ({...layer, bars: String(layer.bars)}));
/** Larger than the setup, and not the timeframe of another layer. */
export const offeredLayers = (condition: Condition, zone: ZoneTimeframe, others: LayerField[]) =>
  layerTimeframes(condition).filter(tf => tf > zone && !others.some(other => other.timeframe_s === tf));
/** One more layer, or null when no timeframe is left for it. */
export function nextLayer(conditions: Condition[], zone: ZoneTimeframe, layers: LayerField[]): LayerField | null {
  if (layers.length >= MAX_LAYERS) return null;
  for (const condition of conditions) {
    const [timeframe_s] = offeredLayers(condition, zone, layers);
    if (timeframe_s !== undefined) return {timeframe_s, condition: condition.id, bars: null};
  }
  return null;
}
/** What a new setup timeframe leaves, and what it takes away. */
export const keptLayers = (layers: LayerField[], zone: ZoneTimeframe) =>
  ({kept: layers.filter(l => l.timeframe_s > zone), dropped: layers.filter(l => l.timeframe_s <= zone)});
/** `entry`: nothing reads the setup timeframe, so the layers are larger than the entry one. */
export const droppedText = (dropped: LayerField[], zone: ZoneTimeframe, of: 'setup' | 'entry' = 'setup') => !dropped.length ? '' :
  `Прибрано ${dropped.map(l => timeframeLabel(l.timeframe_s)).join(' і ')}: старший таймфрейм має бути більшим за таймфрейм ${of === 'setup' ? 'сетапу' : 'входу'}, ${timeframeLabel(zone)}.`;
export const layerBars = ({timeframe_s, condition, bars}: LayerField, conditions: Condition[]) =>
  bars ?? String(conditionOf(conditions, condition)?.bars.default[timeframe_s] ?? '');
function parsedBars(layer: LayerField, conditions: Condition[]): number | null {
  const known = conditionOf(conditions, layer.condition)?.bars, most = known?.maximum[layer.timeframe_s], text = layerBars(layer, conditions).trim();
  return known && most !== undefined && /^\d{1,10}$/.test(text) && Number(text) >= known.minimum && Number(text) <= most ? Number(text) : null;
}
export function layerProblem(layer: LayerField, conditions: Condition[]): string | null {
  if (parsedBars(layer, conditions) !== null) return null;
  const known = conditionOf(conditions, layer.condition)?.bars, most = known?.maximum[layer.timeframe_s];
  return known && most !== undefined ? `Введіть ціле число від ${count(known.minimum)} до ${count(most)}.` : 'Цієї умови більше немає. Виберіть іншу.';
}
/** From the largest, as the server asks; null while any number is wrong. */
export function requestLayers(layers: LayerField[], conditions: Condition[]): Layer[] | null {
  const found = layers.flatMap(layer => { const bars = parsedBars(layer, conditions); return bars === null ? [] : [{...layer, bars}]; });
  return found.length === layers.length ? found.sort((a, b) => b.timeframe_s - a.timeframe_s) : null;
}
export const sameLayers = (a: Layer[] | undefined, b: Layer[] | undefined) => (a ?? []).map(layerKey).join() === (b ?? []).map(layerKey).join();
/** Under the number of candles, in the words of the catalogue. */
export function layerHint(layer: LayerField, conditions: Condition[]): string {
  const candles = calendarCandles[layer.timeframe_s], note = conditionOf(conditions, layer.condition)?.bars.note ?? '';
  return (candles ? note.replace('свічок {layer}', `${candles} свічок`) : note).replace('{layer}', timeframeLabel(layer.timeframe_s));
}

// ---- the result
export const groupNames: Record<typeof contextStates[number], string> = {match: 'Умову виконано', other: 'Не виконано', unknown: 'Невідомо'};
/** One conclusion about a layer, decided on the exact interval between the two known groups. */
export function layerVerdict({groups: {match, other}, match_minus_other: {difference_ci_low_pp: low, difference_ci_high_pp: high}}: Division): string {
  if (low === null || high === null) return `Замало днів для висновку: із виконаною умовою ${count(match.days)}, без неї ${count(other.days)}, потрібно щонайменше по 30.`;
  if (pointUnits(low) > 0n) return 'Допомагає: з виконаною умовою різниця з випадковими входами більша, ніж без неї. Це ще не доказ переваги: один збіг можливий випадково.';
  if (pointUnits(high) < 0n) return 'Заважає: з виконаною умовою різниця з випадковими входами менша, ніж без неї.';
  return 'Різниці не видно.';
}
/** How many larger candles of the period could be used; there is no lower limit for them. */
export const candlesText = ({timeframe_s, candles: {usable, silent, gap, not_loaded}}: Pick<HypothesisContext['layers'][number], 'timeframe_s' | 'candles'>) =>
  `Свічки ${timeframeLabel(timeframe_s)} за цей час: придатних ${count(usable)}, непридатних ${count(silent + gap)}, не завантажено ${count(not_loaded)}.`;
