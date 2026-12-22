import { fxEdges } from '../../api/fxGrid';
import type { FxPeriod } from '../../api/fxSeries';
import { MAX_STUDY_BARS } from '../../api/streamedStudy';
import { minutes } from '../../api/studyJobs';
import { timeframeLabels } from './fxPresentation';
import { count, plural } from './presentation';

const HOUR_US = 3_600_000_000n;
export const DAY_US = 24n * HOUR_US;
const FX_MAX_DAYS = 400n;
const width = (timeframe: string) => BigInt(timeframe) * 1_000_000n;

export type PeriodFix = {label: string; end?: bigint; timeframe?: string};
export type PeriodProblem = {field: 'end' | 'tf'; title: string; text: string; fixes: PeriodFix[]};

export function periodOrder({start, end}: FxPeriod): PeriodProblem | null {
  return end > start ? null : {field: 'end', fixes: [], text: 'Кінець періоду має бути пізніше за початок.',
    title: end === start ? 'Початок і кінець збігаються' : 'Кінець раніше за початок'};
}

/** FX bars of 4 hours and a day open at 17:00 New York, so the cut end may have to step back to the grid. */
function fxLimitEnd(start: bigint, timeframe: string) {
  const end = start + FX_MAX_DAYS * DAY_US;
  if (width(timeframe) <= HOUR_US) return end;
  for (let back = 0n; back < DAY_US; back += HOUR_US) {
    try { fxEdges({start, end: end - back}, timeframe); return end - back; } catch { /* not a bar boundary */ }
  }
  return end;
}

/** The server divides the calendar period by the bar width, so weekends count too. */
export function studyLimit(period: FxPeriod, timeframe: string, fx: boolean): PeriodProblem | null {
  const {start, end} = period, length = end - start;
  if (length <= 0n) return null;
  if (fx && length > FX_MAX_DAYS * DAY_US) return {
    field: 'end', title: 'Задовгий період', text: `Дослідження FX приймає до ${FX_MAX_DAYS} днів.`,
    fixes: [{label: `Скоротити до ${FX_MAX_DAYS} днів`, end: fxLimitEnd(start, timeframe)}],
  };
  const max = BigInt(MAX_STUDY_BARS), step = width(timeframe);
  if (length <= max * step) return null;
  const bars = Number((length + step - 1n) / step), days = max * step / DAY_US;
  const wider = Object.keys(timeframeLabels).find(tf => length <= max * width(tf));
  const shorter = `до ${count(Number(days))} ${plural(Number(days), 'дня', 'днів', 'днів')}`;
  return {
    field: 'tf', title: `Забагато свічок для таймфрейму ${timeframeLabels[timeframe]}`,
    text: `У вибраному періоді ${count(bars)} ${plural(bars, 'свічка', 'свічки', 'свічок')}, дослідження приймає до ${count(MAX_STUDY_BARS)}. ` +
      `Скоротіть період ${shorter}${wider ? ` або виберіть таймфрейм ${timeframeLabels[wider]}` : ''}.`,
    fixes: [{label: `Скоротити ${shorter}`, end: start + days * DAY_US},
      ...(wider ? [{label: `Вибрати ${timeframeLabels[wider]}`, timeframe: wider}] : [])],
  };
}

/** FX: a bare number is hours, «30 хв» is minutes. Crypto: always minutes. */
export function studyHorizon(value: string, fx: boolean) {
  if (!fx) return minutes(value.trim());
  const match = /^(.*?)(?:\s+(хв|год))?$/.exec(value.trim())!;
  const amount = minutes(match[1]);
  return match[2] === 'хв' ? amount : String(BigInt(amount) * 60n);
}

export function horizonProblem(value: string, fx: boolean, period: FxPeriod | null): string | null {
  if (!value.replaceAll(',', '').trim()) return 'Вкажіть хоча б один час оцінки, наприклад 1, 4.';
  const horizons: bigint[] = [];
  for (const item of value.split(',')) {
    try { horizons.push(BigInt(studyHorizon(item, fx))); }
    catch {
      return `«${item.trim() || value.trim()}» — не час. ` +
        (fx ? 'Введіть число годин або додайте «хв»: 1, 4 або 30 хв.' : 'Введіть число хвилин: 5, 15.');
    }
  }
  if (horizons.some(h => h === 0n)) return 'Час оцінки має бути більшим за 0.';
  if (horizons.some((h, i) => i > 0 && h <= horizons[i - 1])) return 'Розташуйте часи за зростанням, без повторів.';
  if (period && period.end > period.start && horizons.at(-1)! > period.end - period.start) {
    return 'Час оцінки не може бути довшим за період дослідження.';
  }
  return horizons.length > 8 ? 'Можна вказати не більше 8 часів оцінки.' : null;
}
