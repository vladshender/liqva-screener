import { shape } from './native';

export const fail = (): never => { throw Error('invalid_response'); };
export type Parser<T> = (value: unknown) => T;
export const nullable = <T>(parse: Parser<T>): Parser<T | null> => v => v === null ? null : parse(v);
export const between = (min: number, max: number) => (v: unknown) =>
  typeof v === 'number' && Number.isInteger(v) && v >= min && v <= max ? v : fail();
/** Every value must be present and every key known. */
export const tally = <const K extends string, T>(keys: readonly K[], parse: Parser<T>) =>
  shape(Object.fromEntries(keys.map(key => [key, parse])) as Record<K, Parser<T>>);
export const count = between(0, 1_000_000_000);
export const share = shape({numerator: count, denominator: count});
export const unique = (values: string[]) => new Set(values).size === values.length;
/** Exact decimals of one scale as whole numbers: signs, order and zero are decided on these, never on a rounded value. */
export const pointUnits = (value: string) => BigInt(value.replace('.', ''));
export type Interval = {low: string | null; high: string | null; reason: string | null};
/** An interval has both ends in their order, or a reason why there is none. */
export function checkInterval({low, high, reason}: Interval) {
  if ((low === null) !== (high === null) || (low === null) !== (reason !== null) || low !== null && high !== null && pointUnits(low) > pointUnits(high)) fail();
}
