import { useContext, type RefObject } from 'react';
import { MAX_LAYERS, type LayerTimeframe, type ZoneTimeframe } from '../../api/hypotheses';
import { Choice } from './HypothesisChoice';
import { rulesText } from './hypothesisEntry';
import { timeframeLabel } from './hypothesisForm';
import { Conditions, layerBars, layerHint, layerProblem, nextLayer, offeredLayers, type LayerField } from './hypothesisLayers';

export const layerInput = (place: number) => `layer-${place}`;
/** The collapsed block of the form: up to two larger timeframes that every entry is asked about. */
export function LayersField({layers, zone, dropped, choose, required, require, block, inputs}: {
  layers: LayerField[]; zone: ZoneTimeframe; dropped: string; choose: (layers: LayerField[]) => void;
  /** Whether an entry needs the layers; null for a setup without a plan, which has no trades to refuse. */
  required: boolean | null; require: (required: boolean) => void;
  block: RefObject<HTMLDetailsElement | null>; inputs: RefObject<Record<string, HTMLElement | null>>;
}) {
  const conditions = useContext(Conditions), next = nextLayer(conditions, zone, layers);
  const wrong = layers.some(layer => layerProblem(layer, conditions));
  const change = (place: number, value: Partial<LayerField>) => choose(layers.map((layer, i) => i === place ? {...layer, ...value} : layer));
  return <>
    <details ref={block} className="study-advanced hypothesis-section hypothesis-parameters hypothesis-layers"><summary><strong>Старший таймфрейм</strong>
      {wrong ? <span className="study-field-error">Виправте кількість свічок</span> : <span>{layers.length ? rulesText({context: layers.map(layer => ({...layer, bars: 0})), ...(required ? {context_required: true} : {})}, conditions) : 'Не використовувати'}</span>}</summary>
      {layers.length > 0 && required !== null && <Choice label="Що робити з умовою" value={required ? 'require' : 'compare'} values={['compare', 'require']}
        name={value => value === 'require' ? 'Входити лише за умови' : 'Порівняти входи'} choose={value => require(value === 'require')} />}
      <p className="hypothesis-hint">{layers.length > 0 && required ? `Угода буде лише там, де в момент входу ${layers.length > 1 ? 'обидві умови виконано' : 'умову виконано'}. Невідомо — входу немає. Випадкові входи виконують те саме.` :
        'Входи сетапу лишаються ті самі. Для кожного дивимося, що було відомо на старшому таймфреймі в момент входу, і порівнюємо входи, де умову виконано, з рештою.'}</p>
      {layers.map((layer, place) => {
        const others = layers.filter(other => other !== layer), known = conditions.find(c => c.id === layer.condition), problem = layerProblem(layer, conditions);
        const name = layers.length > 1 ? `Шар ${place + 1}` : 'Шар', note = `hypothesis-${layerInput(place)}-note`;
        return <div key={place} role="group" aria-label={name} className="hypothesis-layer-field">
          <div className="hypothesis-parameter-grid">
            <label>Таймфрейм<select value={layer.timeframe_s} onChange={e => change(place, {timeframe_s: Number(e.target.value) as LayerTimeframe, bars: null})}>
              {(known ? offeredLayers(known, zone, others) : [layer.timeframe_s]).map(tf => <option key={tf} value={tf}>{timeframeLabel(tf)}</option>)}</select></label>
            <label>Умова<select value={layer.condition} onChange={e => change(place, {condition: e.target.value, bars: null})}>
              {!known && <option value={layer.condition}>{layer.condition}</option>}
              {conditions.filter(c => c === known || offeredLayers(c, zone, others).includes(layer.timeframe_s)).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label>{known?.bars.label ?? 'Кількість свічок'}<input ref={node => { inputs.current[layerInput(place)] = node; }} inputMode="numeric" value={layerBars(layer, conditions)}
              aria-invalid={!!problem} aria-describedby={note} onChange={e => change(place, {bars: e.target.value})} /></label></div>
          <p id={note} className={problem ? 'study-field-error' : 'hypothesis-hint'}>{problem ?? `${layerHint(layer, conditions)}.`}</p>
          {known && <p className="hypothesis-hint">{known.description}</p>}
          <button type="button" className="research-text-button" onClick={() => choose(others)}>Прибрати{layers.length > 1 && ` шар ${place + 1}`}</button></div>;
      })}
      {next ? <button type="button" className="hypothesis-add-layer" onClick={() => choose([...layers, next])}>{layers.length ? 'Додати другий шар' : 'Додати старший таймфрейм'}</button> :
        layers.length < MAX_LAYERS && <p className="hypothesis-hint">Більшого таймфрейму вже немає.</p>}
    </details>
    <p role="status" className="hypothesis-lowered">{dropped}</p></>;
}
