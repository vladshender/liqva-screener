import { fxSymbol } from '../../api/fxSeries';
import { hypothesisBody } from '../../api/hypotheses';
import { one, shape, uuid } from '../../api/native';

export const HYPOTHESIS_INTENT = 'liqva.hypothesis-intent.v1';
const MAX_LENGTH = 4096;
/** `job_id: null` means the launch request was sent (or about to be) and its answer has not been seen. */
const parse = shape({
  version: one('hypothesis-intent-v1'), body: hypothesisBody, key: uuid, symbol: fxSymbol,
  job_id: (v: unknown) => v === null ? null : uuid(v),
});
export type HypothesisIntent = ReturnType<typeof parse>;

// The parser fixes the field order, so equal requests are equal strings whatever object they came from.
export const sameIntent = (a: HypothesisIntent | null, b: HypothesisIntent | null) =>
  JSON.stringify(a && parse(a)) === JSON.stringify(b && parse(b));

export function readHypothesisIntent(storage: Storage): HypothesisIntent | null {
  const raw = storage.getItem(HYPOTHESIS_INTENT);
  if (raw === null) return null;
  if (raw.length > MAX_LENGTH) throw Error('invalid_hypothesis_intent');
  return parse(JSON.parse(raw));
}
export function saveHypothesisIntent(storage: Storage, value: HypothesisIntent) {
  const raw = JSON.stringify(parse(value));
  storage.setItem(HYPOTHESIS_INTENT, raw);
  if (storage.getItem(HYPOTHESIS_INTENT) !== raw) throw Error('hypothesis_intent_not_saved');
}
/** Removes only the expected request: another tab state must never be dropped by accident. */
export function clearHypothesisIntent(storage: Storage, expected: HypothesisIntent) {
  if (!sameIntent(readHypothesisIntent(storage), expected)) throw Error('hypothesis_intent_changed');
  storage.removeItem(HYPOTHESIS_INTENT);
}
/** Unreadable content cannot be compared; the user asks for its removal explicitly. */
export function discardHypothesisIntent(storage: Storage) {
  storage.removeItem(HYPOTHESIS_INTENT);
}
