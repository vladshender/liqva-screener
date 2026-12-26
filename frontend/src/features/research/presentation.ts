const SECOND = 1_000_000n;
const MINUTE = 60n * SECOND;
const HOUR = 60n * MINUTE;

/** «30 хв», «1 год», «1 год 30 хв»; the one format of a duration in every view. */
export function horizon(value: string): string {
  const us = BigInt(value);
  const hours = us / HOUR;
  const minutes = us % HOUR / MINUTE;
  const remainder = us % MINUTE;
  const fraction = (remainder % SECOND).toString().padStart(6, '0').replace(/0+$/, '');
  const seconds = `${remainder / SECOND}${fraction ? ',' + fraction : ''}`;
  return [hours && `${hours} год`, minutes && `${minutes} хв`,
    (remainder || us === 0n) && `${seconds} с`].filter(Boolean).join(' ');
}

// The wire field has 12 decimal places. The scaled integer preserves its full sign and magnitude.
export function ratioUnits(value: string): bigint {
  return BigInt(value.replace('.', ''));
}

export function percentage(value: string | null): string {
  if (value === null) return 'Недоступно';
  const units = ratioUnits(value);
  if (units === 0n) return '0%';
  const sign = units < 0n ? '−' : '+';
  const magnitude = units < 0n ? -units : units;
  // Four places after multiplying the ratio by 100, rounded half-up for display only.
  const rounded = (magnitude + 500_000n) / 1_000_000n;
  if (rounded === 0n) return `${sign}0,${magnitude.toString().padStart(10, '0').replace(/0+$/, '')}%`;
  const parts = (rounded % 10_000n).toString().padStart(4, '0').replace(/0+$/, '');
  return `${sign}${rounded / 10_000n}${parts ? ',' + parts : ''}%`;
}

/** A share of evaluated points with one decimal, rounded half-up: «56,7%». */
export function sharePercentage(value: string): string {
  const tenths = (ratioUnits(value) + 500_000_000n) / 1_000_000_000n;
  return `${tenths / 10n},${tenths % 10n}%`;
}

// Date is presentation only. Keep the exact microseconds in the expanded details.
export function utc(value: string): string {
  const t = BigInt(value);
  return new Date(Number(t / 1000n)).toISOString().slice(0, 19) + '.' +
    (t % SECOND).toString().padStart(6, '0') + 'Z';
}

export function readableUtc(value: string): string {
  const iso = utc(value);
  const [year, month, day] = iso.slice(0, 10).split('-');
  const clock = iso.slice(11, 19);
  return `${day}.${month}.${year}, ${clock.endsWith(':00') ? clock.slice(0, 5) : clock}`;
}

/** History rows always carry seconds, so equal minutes stay distinguishable. */
export function historyTime(value: string): string {
  const readable = readableUtc(value);
  return readable + (readable.length === 17 ? ':00' : '');
}

/** When a run was saved, by the clock of this computer: it is about the user's day, not about the market. */
export function localTime(value: string): string {
  const at = new Date(Number(BigInt(value) / 1000n)), two = (n: number) => String(n).padStart(2, '0');
  return `${two(at.getDate())}.${two(at.getMonth() + 1)}.${at.getFullYear()}, ${two(at.getHours())}:${two(at.getMinutes())}:${two(at.getSeconds())}`;
}
export const LOCAL_CLOCK = 'Час запуску — за годинником цього комп’ютера.';

const whole = new Intl.NumberFormat('uk');
export const count = (value: number): string => whole.format(value);
const forms = new Intl.PluralRules('uk');
export function plural(value: number, one: string, few: string, many: string): string {
  const form = forms.select(value);
  return form === 'one' ? one : form === 'few' ? few : many;
}

export function displayTime(value: string, withDate: boolean): string {
  const readable = readableUtc(value);
  return withDate ? readable : readable.split(', ')[1];
}

const rules = {high: 'Swing High', low: 'Swing Low',
  bullish: 'FVG Bullish (формування)', bearish: 'FVG Bearish (формування)'};
export const studyRule = (rule: keyof typeof rules): string => rules[rule];

const day = (us: bigint) => readableUtc(String(us)).slice(0, 10);

/** «FVG Bearish · 13.01–25.01.2025 · через 30 хв, 2 год»; the period end is exclusive. */
export function runParameters({rule, start_us, end_us, horizons_us}: {
  rule: keyof typeof rules; start_us: string; end_us: string; horizons_us: string[];
}): string {
  const from = day(BigInt(start_us)), to = day(BigInt(end_us) - 1n);
  const start = from.slice(6) === to.slice(6) ? from.slice(0, 5) : from;
  return [studyRule(rule).replace(' (формування)', ''), from === to ? to : `${start}–${to}`,
    'через ' + horizons_us.map(horizon).join(', ')].join(' · ');
}

const reasons: Record<string, string> = {
  overlap_rejected: 'Перетин з іншим спостереженням',
  excess_start_delay: 'Початкова ціна з’явилася запізно',
  excess_end_delay: 'Кінцева ціна з’явилася запізно',
  missing_prefix: 'Бракує початкових даних',
  gap: 'Пропуск у даних',
  unknown: 'Покриття даних невідоме',
  excluded: 'Інтервал виключено правилами якості',
  empty_ohlc: 'Свічка без ціни',
  coverage_not_proven: 'Покриття не підтверджено',
  horizon_outside_range: 'Горизонт виходить за межі дослідження',
  missing_end: 'Бракує кінцевої ціни',
};

export function reasonLabel(reason: string | null): string {
  return reason === null ? 'Враховано' : reasons[reason] ?? reason;
}
