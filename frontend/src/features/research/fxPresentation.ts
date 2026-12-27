import type { FxEvidence } from '../../api/streamedStudy';
import { RESERVED_START } from '../../api/hypotheses';
import { TICKS, seriesBounds, type FxPeriod, type FxSeries } from '../../api/fxSeries';
import { utc } from './presentation';

export const fxLimitations = 'Лише ціни Bid · обсяг угод недоступний · спред і Ask у дослідженні не враховуються';
/** For a run with a plan: its trades are counted before and after the spread of the file. */
export const tradeLimitations = 'Ціни Bid · обсяг угод недоступний · спред — із файлу MT5, найменший за хвилину: його віднято від результату угоди, а без спреду у файлі результат лише до витрат · комісію, прослизання й своп не враховано';
export const fxSourceLabel = (family: FxSeries['series_family']) =>
  family === TICKS ? 'Тіки (Bid)' : 'Хвилинні бари MT5 (Bid)';
export const timeframeLabels: Record<string, string> = {
  '60': '1 хв', '300': '5 хв', '900': '15 хв', '3600': '1 год', '14400': '4 год', '86400': '1 день',
};

// Study inputs express whole hours as a bare number, anything else as minutes with up to six decimals.
export function fxHorizonInput(us: string) {
  if (BigInt(us) % 3_600_000_000n === 0n) return String(BigInt(us) / 3_600_000_000n);
  const microMinutes = BigInt(us) / 60n;
  const fraction = String(microMinutes % 1_000_000n).padStart(6, '0').replace(/0+$/, '');
  return `${microMinutes / 1_000_000n}${fraction ? '.' + fraction : ''} хв`;
}

const DAY_US = 86_400_000_000n;
const WEEK_US = 7n * DAY_US;
// Monday 00:00 UTC relative to the Unix epoch (a Thursday).
const MONDAY = 4n * DAY_US;
export function defaultFxPeriod(bounds: FxPeriod): FxPeriod {
  const end = (bounds.end + WEEK_US - MONDAY) / WEEK_US * WEEK_US - WEEK_US + MONDAY;
  const start = end - 4n * WEEK_US;
  return start >= bounds.start ? {start, end} : bounds;
}

export function allSeriesBounds(options: FxSeries[]): FxPeriod | null {
  if (!options.length) return null;
  return options.slice(1).reduce((bounds, series) => {
    const {start, end} = seriesBounds(series);
    return {start: start < bounds.start ? start : bounds.start, end: end > bounds.end ? end : bounds.end};
  }, seriesBounds(options[0]));
}

/** The part before the reserved year. Data that lie wholly after it stay as they are: the server refuses them. */
export function openFxBounds(bounds: FxPeriod): FxPeriod {
  return bounds.start < RESERVED_START && bounds.end > RESERVED_START ? {...bounds, end: RESERVED_START} : bounds;
}

export function fxInput(us: bigint) {
  const iso = utc(String(us));
  return iso.slice(17, 19) === '00' ? iso.slice(0, 16) : iso.slice(0, 19);
}

export function fxDate(us: bigint, year = true) {
  const [y, m, d] = utc(String(us)).slice(0, 10).split('-');
  return year ? `${d}.${m}.${y}` : `${d}.${m}`;
}

const tenths = (n: number) => `${Math.floor(n / 10)},${n % 10}`;
export function fxCoveredPercent({usable_bars: usable, session_bars: session}: FxEvidence) {
  return tenths(Math.floor(1000 * usable / session));
}
export function barsGenitive(n: number) {
  return n % 10 === 1 && n % 100 !== 11 ? 'бару' : 'барів';
}
const plurals = new Intl.PluralRules('uk');
export function windowNoun(n: number) {
  const form = plurals.select(n);
  return form === 'one' ? 'вікно' : form === 'few' ? 'вікна' : 'вікон';
}
export function fxCoverageText(evidence: FxEvidence, result = false) {
  const {session_bars: session, usable_bars: usable, gap_affected_detection_windows: windows} = evidence;
  const excluded = session - usable;
  return [
    excluded > 0 && `Неповні дані: ${excluded} з ${session} ${barsGenitive(session)} виключено (${tenths(Math.ceil(1000 * excluded / session))}%)`,
    result && windows > 0 && `${windows} ${windowNoun(windows)} виявлення не оцінено`,
  ].filter(Boolean).join(' · ');
}

type Range = {start_us: string; end_us: string};
export function excludedBarRanges(range: Range, spans: {range: Range}[]) {
  const ordered = spans.map(s => s.range).sort((a, b) =>
    BigInt(a.start_us) < BigInt(b.start_us) ? -1 : BigInt(a.start_us) > BigInt(b.start_us) ? 1 : 0);
  const end = BigInt(range.end_us);
  let cursor = BigInt(range.start_us), count = 0;
  const ranges: Range[] = [];
  const append = (start: bigint, finish: bigint) => {
    if (count < 20) ranges.push({start_us: String(start), end_us: String(finish)});
    count++;
  };
  for (const span of ordered) {
    const start = BigInt(span.start_us), finish = BigInt(span.end_us);
    if (start >= end) break;
    if (start > cursor) append(cursor, start);
    if (finish > cursor) cursor = finish;
  }
  if (cursor < end) append(cursor, end);
  return {ranges, remaining: count - ranges.length};
}
