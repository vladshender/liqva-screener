import { useEffect, useRef, useState } from 'react';
import { CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, createChart, type AutoscaleInfo, type IChartApi, type Logical, type LogicalRange, type Time } from 'lightweight-charts';
import type { Instrument } from '../../api/v2';
import { plotValue, safePlot, seconds, segments, utc, type ChartRow } from './plot';

interface Props {
  rows: ChartRow[]; selected: string; onSelect: (time: string) => void; sync?: boolean;
  range?: LogicalRange | null; onRange?: (range: LogicalRange) => void; market: string; instrument: Instrument;
  retainRangeOnResize?: boolean;
}
export function Chart({ rows, selected, onSelect, sync = false, range, onRange, market, instrument, retainRangeOnResize = false }: Props) {
  const host = useRef<HTMLDivElement>(null), chart = useRef<IChartApi | null>(null);
  const selection = useRef(onSelect), rangeCallback = useRef(onRange), guard = useRef(false), enabled = useRef(sync);
  // Programmatic callbacks may arrive after setVisibleLogicalRange returns.
  // Only the surface receiving a user gesture may publish range changes.
  const interaction = useRef(false);
  const [cursorX, setCursorX] = useState<number | null>(null), [gaps, setGaps] = useState<{ x: number; width: number; label: string }[]>([]);
  const [geometry, setGeometry] = useState({ right: 80, bottom: 26, tops: [0, 194, 252, 324] });
  const [resets, setResets] = useState<{ x: number; time: string }[]>([]), [hovering, setHovering] = useState(false);
  selection.current = onSelect; rangeCallback.current = onRange; enabled.current = sync;
  const paths = segments(rows), allowed = safePlot(rows) && paths.length <= 64;
  useEffect(() => {
    if (!host.current || !rows.length || !allowed) return;
    const css = getComputedStyle(host.current), color = (name: string) => css.getPropertyValue(`--${name}`).trim();
    const tick = (value: number) => Math.abs(value) >= 1e12 ? value.toExponential(3) : value.toLocaleString('en-US', { maximumFractionDigits: 8, useGrouping: true });
    const c = createChart(host.current, { autoSize: true,
      layout: { background: { type: ColorType.Solid, color: color('surface') }, textColor: color('muted'), fontFamily: css.getPropertyValue('--font-mono').trim(), fontSize: 12, attributionLogo: true,
        panes: { separatorColor: color('border'), separatorHoverColor: color('border'), enableResize: false } },
      rightPriceScale: { minimumWidth: 80, entireTextOnly: true, borderColor: color('grid') }, timeScale: { timeVisible: true, secondsVisible: false, borderColor: color('grid'), minBarSpacing: 0.05, lockVisibleTimeRangeOnResize: retainRangeOnResize, tickMarkFormatter: (t: Time) => typeof t === 'number' ? new Date(t * 1000).toISOString().slice(11, 16) : '' },
      crosshair: { mode: CrosshairMode.Normal, vertLine: { visible: false, labelVisible: true }, horzLine: { color: color('accent'), style: LineStyle.Solid, width: 1 } },
      grid: { vertLines: { visible: false }, horzLines: { color: color('grid') } },
      localization: { locale: 'uk-UA', timeFormatter: (t: Time) => typeof t === 'number' ? new Date(t * 1000).toISOString().slice(11, 16) + ' UTC' : '' } });
    chart.current = c;
    const common = { priceLineVisible: false, lastValueVisible: false, priceFormat: { type: 'custom' as const, formatter: tick, minMove: 0.00000001 } };
    const candles = c.addSeries(CandlestickSeries, { ...common, upColor: color('chart-up'), downColor: color('chart-down'), wickUpColor: color('chart-up'), wickDownColor: color('chart-down'), borderVisible: false });
    candles.setData(rows.map(b => b.open === null ? { time: seconds(b.start_us) } : {
      time: seconds(b.start_us), open: plotValue(b.open), high: plotValue(b.high!), low: plotValue(b.low!), close: plotValue(b.close!) }));
    candles.priceScale().applyOptions({ scaleMargins: { top: .19, bottom: .11 } });
    const volume = c.addSeries(HistogramSeries, { ...common, color: color('chart-volume') }, 1);
    volume.setData(rows.map(b => b.volume_base === null ? { time: seconds(b.start_us) } : { time: seconds(b.start_us), value: plotValue(b.volume_base) }));
    const delta = c.addSeries(HistogramSeries, { ...common, autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
      const info = original();
      if (info?.priceRange) { const bound = Math.max(Math.abs(info.priceRange.minValue), Math.abs(info.priceRange.maxValue), 0.00000001); info.priceRange = { minValue: -bound, maxValue: bound }; }
      return info;
    } }, 2);
    delta.setData(rows.map(b => b.delta_base === null ? { time: seconds(b.start_us) } : { time: seconds(b.start_us), value: plotValue(b.delta_base), color: b.delta_base.startsWith('-') ? color('chart-down') : color('chart-up') }));
    delta.createPriceLine({ price: 0, color: color('muted'), lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: false });
    volume.priceScale().applyOptions({ scaleMargins: { top: .35, bottom: 0 } });
    delta.priceScale().applyOptions({ scaleMargins: { top: .28, bottom: .12 } });
    // Separate physical series per segment: whitespace alone does not guarantee a line break.
    c.addPane(true);
    for (const segment of segments(rows)) {
      const line = c.addSeries(LineSeries, { ...common, color: color('chart-cvd'), lineWidth: 2, crosshairMarkerVisible: false, pointMarkersVisible: segment.length === 1 }, 3);
      line.setData(segment.map(b => ({ time: seconds(b.start_us), value: plotValue(b.cvd_base!) })));
      line.priceScale().applyOptions({ scaleMargins: { top: .35, bottom: .16 } });
    }
    c.panes().forEach((pane, i) => pane.setStretchFactor([46, 15, 19, 20][i]));
    c.timeScale().setVisibleLogicalRange({ from: -.5, to: rows.length - .5 });
    const drawGaps = () => {
      const logical = c.timeScale().getVisibleLogicalRange();
      if (logical && host.current) {
        host.current.dataset.rangeFrom = String(logical.from);
        host.current.dataset.rangeTo = String(logical.to);
      }
      const groups: { first: ChartRow; last: ChartRow; label: string }[] = [];
      for (const b of rows) if (b.quality.coverage === 'unknown' || b.quality.coverage === 'excluded') {
        const last = groups.at(-1);
        if (last && last.last.end_us === b.start_us && last.label === b.quality.coverage) last.last = b;
        else groups.push({ first: b, last: b, label: b.quality.coverage });
      }
      const scale = c.timeScale();
      const left = scale.logicalToCoordinate(0 as Logical), next = scale.logicalToCoordinate(1 as Logical);
      const spacing = left === null || next === null ? 0 : next - left;
      const heights = c.panes().map(p => p.getHeight()), tops = heights.map((_, i) => heights.slice(0, i).reduce((a, b) => a + b, 0));
      setGeometry({ right: host.current ? host.current.clientWidth - c.paneSize(0).width : 80, bottom: c.timeScale().height(), tops });
      setResets(segments(rows).filter(segment => segment[0].start_us !== rows[0].start_us || segment[0].partial_start).flatMap(segment => {
        const x = scale.timeToCoordinate(seconds(segment[0].start_us)); return x === null ? [] : [{ x, time: utc(segment[0].start_us).slice(11, 16) }];
      }));
      setGaps(groups.flatMap(g => {
        const x = scale.timeToCoordinate(seconds(g.first.start_us)), end = scale.timeToCoordinate(seconds(g.last.start_us));
        if (x === null || end === null) return [];
        const width = Math.max(2, end - x + spacing);
        return [{ x: (x + end - width) / 2, width, label: g.label }];
      }));
    };
    let frame = 0;
    const queueDraw = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(drawGaps); };
    c.subscribeCrosshairMove(p => { if (typeof p.time === 'number') selection.current((BigInt(p.time) * 1000000n).toString()); });
    c.timeScale().subscribeVisibleLogicalRangeChange(value => {
      queueDraw();
      if (value && enabled.current && interaction.current && !guard.current) rangeCallback.current?.(value);
    });
    const observer = new ResizeObserver(queueDraw); observer.observe(host.current);
    queueDraw();
    return () => { cancelAnimationFrame(frame); observer.disconnect(); c.remove(); chart.current = null; };
  }, [rows, allowed, retainRangeOnResize]);
  useEffect(() => {
    if (!chart.current || !sync || !range) return;
    const current = chart.current.timeScale().getVisibleLogicalRange();
    if (current && Math.abs(current.from - range.from) < 0.01 && Math.abs(current.to - range.to) < 0.01) return;
    interaction.current = false;
    guard.current = true; chart.current.timeScale().setVisibleLogicalRange(range); guard.current = false;
  }, [range, sync]);
  useEffect(() => {
    const c = chart.current;
    if (!c || !selected) return;
    setCursorX(c.timeScale().timeToCoordinate(seconds(selected)));
  }, [selected, gaps]);
  if (!allowed) return <p className="quality-note" role="status">Графік недоступний через точність координат або кількість сегментів. Використайте точну таблицю.</p>;
  const row = rows.find(b => b.start_us === selected);
  const { base_currency: base, quote_currency: quote } = instrument;
  const missing = row?.quality.coverage === 'unknown' || row?.quality.coverage === 'excluded';
  const unavailable = row?.quality.coverage === 'excluded' ? 'Виключено' : 'Невідомо';
  const legend = [
    [`OHLC · ${quote}/${base}`, row?.close ?? (missing ? unavailable : '—')],
    [`Volume · ${base}`, row?.volume_base ?? (missing ? unavailable : '—')],
    [`Delta · ${base}`, row?.delta_base ?? (missing ? unavailable : '—')],
    [`CVD · ${base}`, row?.cvd_base ?? (missing ? 'Розрив' : '—')],
  ];
  return <div className="chart-wrap" data-testid={`chart-${market}`} data-slots={rows.length} data-segments={paths.length} onPointerDownCapture={() => { interaction.current = true; }} onWheelCapture={() => { interaction.current = true; }} onMouseEnter={() => setHovering(true)} onMouseLeave={() => setHovering(false)}>
    <div className="chart" ref={host} role="img" aria-label={`Ціна ${quote}/${base}, Volume ${base}, Delta ${base}, сегментований CVD ${base}. Точні значення в таблиці.`} />
    <div className="pane-labels" aria-hidden="true">{legend.map(([label, value], i) => <div key={label} style={{ top: geometry.tops[i] + 5 }}>
      <span>{label}</span><strong className={missing ? 'warning' : ''} title={value}>{value}</strong>
    </div>)}</div>
    <div className="gap-layer" style={{ right: geometry.right, bottom: geometry.bottom }} aria-hidden="true">{gaps.map((g, i) => <div className="gap" data-testid="gap" data-coverage={g.label} key={i} style={{ left: g.x, width: g.width }} />)}
      {resets.map((r, i) => <span className="reset-marker" data-testid="reset-marker" key={i} style={{ left: r.x }}>↳ {r.time}</span>)}
      {cursorX !== null && <div className={`time-cursor ${missing ? 'warning' : ''}`} style={{ left: cursorX }}>
        {missing && <span>{row.quality.coverage === 'excluded' ? 'Виключено' : 'Пропуск'}</span>}
      </div>}</div>
    {hovering && row && <div className="chart-tooltip" role="tooltip"><span>{utc(row.start_us)}</span><br />C {row.close ?? '—'} {quote}/{base}<br />V {row.volume_base ?? '—'} {base}<br />Δ {row.delta_base ?? '—'} {base}{row.delta_percent !== null && ` (${row.delta_percent}%)`}<br />CVD {row.cvd_base ?? '—'} {base}</div>}
  </div>;
}
