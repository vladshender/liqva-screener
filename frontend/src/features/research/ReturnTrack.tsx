import { percentage, ratioUnits } from './presentation';

const magnitude = (value: bigint) => value < 0n ? -value : value;

export function returnAxis(ratios: (string | null)[]) {
  const max = ratios.reduce((largest, ratio) => {
    const size = ratio === null ? 0n : magnitude(ratioUnits(ratio));
    return size > largest ? size : largest;
  }, 0n);
  if (max === 0n) return 0n;
  const step = 2n * 10n ** BigInt(max.toString().length - 1);
  return (max + step - 1n) / step * step;
}

export function ReturnScale({edge}: {edge: bigint}) {
  const ticks = edge ? [-edge, -edge / 2n, 0n, edge / 2n, edge] : [0n];
  return <div className="research-scale" data-zero={edge === 0n} aria-hidden="true">{ticks.map(value => {
    const digits = magnitude(value).toString().padStart(13, '0');
    const sign = value < 0n ? '−' : '+';
    const full = percentage(`${value < 0n ? '-' : ''}${digits.slice(0, -12)}.${digits.slice(-12)}`);
    const significant = magnitude(value).toString();
    const fraction = significant.slice(1, 3).replace(/0+$/, '');
    const label = full.length <= 12 ? full :
      `${sign}${significant[0]}${fraction ? ',' + fraction : ''}e${significant.length - 11}%`;
    return <span key={String(value)} title={full}>{label}</span>;
  })}</div>;
}

export function ReturnTrack({mean, cohort, edge, interval}: {
  mean: string | null;
  cohort: 'event' | 'control' | 'baseline';
  edge: bigint;
  interval?: {low: string; high: string; insufficient: boolean};
}) {
  const position = (ratio: string) => edge ? Number((ratioUnits(ratio) + edge) * 5000n / edge) / 100 : 50;
  const point = mean === null ? null : position(mean);
  const low = interval ? position(interval.low) : 0;
  const high = interval ? position(interval.high) : 0;
  return <div className="research-track" aria-hidden="true">
    {point !== null && <>
      <span className={`research-stem ${cohort}`} style={{left: `${Math.min(50, point)}%`, width: `${Math.abs(point - 50)}%`}} />
      {interval &&
        <span className={`research-whisker ${interval.insufficient ? 'insufficient' : ''}`}
          style={{left: `${low}%`, width: `${high - low}%`}} />}
      <span className={`research-dot ${cohort}`} style={{left: `${point}%`}} />
    </>}
  </div>;
}
