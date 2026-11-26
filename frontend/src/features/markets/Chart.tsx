import { useEffect, useRef, useState } from 'react';
import { CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type IChartApi, type LogicalRange, type Time } from 'lightweight-charts';
import type { Bar } from '../../api/client';
import { plotValue, safePlot, seconds, segments } from './plot';

interface Props {
  rows: Bar[]; selected: string; onSelect: (time: string) => void; sync: boolean;
  range: LogicalRange | null; onRange: (range: LogicalRange) => void; market: string;
}
export function Chart({ rows, selected, onSelect, sync, range, onRange, market }: Props) {
  const host = useRef<HTMLDivElement>(null), chart = useRef<IChartApi | null>(null);
  const selection = useRef(onSelect), rangeCallback = useRef(onRange), guard = useRef(false), enabled = useRef(sync);
  const [cursorX, setCursorX] = useState<number | null>(null), [gaps, setGaps] = useState<{ x: number; width: number; label: string }[]>([]);
  selection.current = onSelect; rangeCallback.current = onRange; enabled.current = sync;
  const paths = segments(rows), allowed = safePlot(rows) && paths.length <= 64;
  useEffect(() => {
    if (!host.current || !rows.length || !allowed) return;
    const c = createChart(host.current, { autoSize: true, height: 470,
      layout: { background: { type: ColorType.Solid, color: '#151b24' }, textColor: '#d9e2ef', fontSize: 12, attributionLogo: true },
      rightPriceScale: { minimumWidth: 90 }, timeScale: { timeVisible: true, secondsVisible: false, borderColor: '#425064', minBarSpacing: 0.05 },
      grid: { vertLines: { color: '#253040' }, horzLines: { color: '#253040' } },
      localization: { locale: 'uk-UA', timeFormatter: (t: Time) => typeof t === 'number' ? new Date(t * 1000).toISOString().slice(11, 16) + ' UTC' : '' } });
    chart.current = c;
    const common = { priceLineVisible: false, lastValueVisible: false, priceFormat: { type: 'price' as const, precision: 8, minMove: 0.00000001 } };
    const candles = c.addSeries(CandlestickSeries, { ...common, upColor: '#64cbb4', downColor: '#efae78', wickUpColor: '#64cbb4', wickDownColor: '#efae78', borderVisible: false });
    candles.setData(rows.map(b => b.open === null ? { time: seconds(b.start_us) } : {
      time: seconds(b.start_us), open: plotValue(b.open), high: plotValue(b.high!), low: plotValue(b.low!), close: plotValue(b.close!) }));
    const volume = c.addSeries(HistogramSeries, { ...common, color: '#82aedd' }, 1);
    volume.setData(rows.map(b => b.volume_base === null ? { time: seconds(b.start_us) } : { time: seconds(b.start_us), value: plotValue(b.volume_base) }));
    const delta = c.addSeries(HistogramSeries, common, 2);
    delta.setData(rows.map(b => b.delta_base === null ? { time: seconds(b.start_us) } : { time: seconds(b.start_us), value: plotValue(b.delta_base), color: b.delta_base.startsWith('-') ? '#efae78' : '#64cbb4' }));
    // Separate physical series per segment: whitespace alone does not guarantee a line break.
    c.addPane(true);
    for (const segment of segments(rows)) {
      const line = c.addSeries(LineSeries, { ...common, color: '#a9b7f5', lineWidth: 2, pointMarkersVisible: segment.length === 1 }, 3);
      line.setData(segment.map(b => ({ time: seconds(b.start_us), value: plotValue(b.cvd_base!) })));
    }
    c.panes().forEach((pane, i) => pane.setStretchFactor(i === 0 ? 2.25 : 1));
    c.timeScale().setVisibleLogicalRange({ from: -.5, to: rows.length - .5 });
    const drawGaps = () => {
      const logical = c.timeScale().getVisibleLogicalRange();
      if (logical && host.current) {
        host.current.dataset.rangeFrom = String(logical.from);
        host.current.dataset.rangeTo = String(logical.to);
      }
      const groups: { first: Bar; last: Bar; label: string }[] = [];
      for (const b of rows) if (b.quality.coverage === 'unknown' || b.quality.coverage === 'excluded') {
        const last = groups.at(-1);
        if (last && last.last.end_us === b.start_us && last.label === b.quality.coverage) last.last = b;
        else groups.push({ first: b, last: b, label: b.quality.coverage });
      }
      const scale = c.timeScale();
      setGaps(groups.flatMap(g => {
        const x = scale.timeToCoordinate(seconds(g.first.start_us)), end = scale.timeToCoordinate(seconds(g.last.start_us));
        const space = c.options().timeScale.barSpacing;
        if (x === null || end === null) return [];
        return [{ x: x - space / 2, width: Math.max(2, end - x + space), label: g.label }];
      }));
    };
    let frame = 0;
    const queueDraw = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(drawGaps); };
    c.subscribeCrosshairMove(p => { if (typeof p.time === 'number') selection.current((BigInt(p.time) * 1000000n).toString()); });
    c.timeScale().subscribeVisibleLogicalRangeChange(value => {
      queueDraw();
      if (value && enabled.current && !guard.current) rangeCallback.current(value);
    });
    const observer = new ResizeObserver(queueDraw); observer.observe(host.current);
    queueDraw();
    return () => { cancelAnimationFrame(frame); observer.disconnect(); c.remove(); chart.current = null; };
  }, [rows, allowed]);
  useEffect(() => {
    if (!chart.current || !sync || !range) return;
    const current = chart.current.timeScale().getVisibleLogicalRange();
    if (current && Math.abs(current.from - range.from) < 0.01 && Math.abs(current.to - range.to) < 0.01) return;
    guard.current = true; chart.current.timeScale().setVisibleLogicalRange(range); guard.current = false;
  }, [range, sync]);
  useEffect(() => {
    const c = chart.current;
    if (!c || !selected) return;
    setCursorX(c.timeScale().timeToCoordinate(seconds(selected)));
  }, [selected, gaps]);
  if (!allowed) return <p className="quality-note" role="status">Графік недоступний через точність координат або кількість сегментів. Використайте точну таблицю.</p>;
  return <div className="chart-wrap" data-testid={`chart-${market}`} data-slots={rows.length} data-segments={paths.length}>
    <div className="chart" ref={host} role="img" aria-label="Ціна USDT/BTC, Volume BTC, Delta BTC, segmented CVD BTC. Точні значення в таблиці." />
    <div className="pane-labels" aria-hidden="true"><span>Ціна · USDT/BTC</span><span>V · BTC</span><span>Δ · BTC</span><span>CVD · BTC</span></div>
    <div className="gap-layer" aria-hidden="true">{gaps.map((g, i) => <div className="gap" data-testid="gap" key={i} style={{ left: g.x, width: g.width }}><span>{g.label === 'excluded' ? 'Виключено' : 'Unknown'}</span></div>)}
      {cursorX !== null && <div className="time-cursor" style={{ left: cursorX }} />}</div>
  </div>;
}
