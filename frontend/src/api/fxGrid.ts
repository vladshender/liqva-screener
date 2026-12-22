import { MINUTE_US, type FxPeriod } from './fxSeries';

const HOUR_US = 60n * MINUTE_US;
const DAY_US = 24n * HOUR_US;
const MAX_BARS = 20_480;
export const FX_LEGACY_LAG = '2460000000';
const nyHour = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'America/New_York', hour: '2-digit', hourCycle: 'h23',
});

// Daily and four-hour FX buckets open relative to New York 17:00, including DST.
function sessionStart(day: bigint) {
  const probe = day + 17n * HOUR_US;
  return probe + BigInt(17 - Number(nyHour.format(new Date(Number(probe / 1000n))))) * HOUR_US;
}

export function fxEdges({start, end}: FxPeriod, timeframe: string): bigint[] {
  const step = BigInt(timeframe) * 1_000_000n;
  if (end <= start || end - start > 400n * DAY_US) throw Error('invalid_response');
  const edges: bigint[] = [];
  if (step < 4n * HOUR_US) {
    if (start % step || end % step || (end - start) / step > BigInt(MAX_BARS)) throw Error('invalid_response');
    for (let edge = start; edge <= end; edge += step) edges.push(edge);
  } else {
    for (let day = start / DAY_US * DAY_US - DAY_US; day <= end; day += DAY_US) {
      const opening = sessionStart(day);
      const closing = sessionStart(day + DAY_US);
      for (let edge = opening; edge < closing && edge <= end; edge += step) {
        if (edge >= start) edges.push(edge);
        if (step === DAY_US) break;
      }
    }
  }
  if (edges[0] !== start || edges.at(-1) !== end || edges.length < 2) throw Error('invalid_response');
  return edges;
}

export function fxReleaseTimes(edges: bigint[], lag: string, delays?: [string, string][]): bigint[] {
  const lagUs = BigInt(lag);
  const releases = edges.slice(1).map(edge => edge + lagUs);
  let previous = -1;
  for (const [slot, value] of delays ?? []) {
    const index = Number(slot);
    const delay = BigInt(value);
    if (index <= previous || index >= releases.length || delay <= 0n || delay > BigInt(FX_LEGACY_LAG)) {
      throw Error('invalid_response');
    }
    releases[index] += delay;
    if (releases[index] > 9223372036854775807n) throw Error('invalid_response');
    previous = index;
  }
  if (releases.some((value, i) => i > 0 && value < releases[i - 1])) throw Error('invalid_response');
  return releases;
}
