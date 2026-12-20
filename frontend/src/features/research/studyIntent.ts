import { object } from '../../api/client';
import { hash, shape, one, uuid } from '../../api/native';
import { parseProofRefs, streamedBody } from '../../api/streamedStudy';
import { studyBody } from '../../api/studyJobs';

export type StudyFormat = 'legacy' | 'streamed';
export const STUDY_INTENT = 'liqva.study-intent.v1';
const keyAndJob = {key: uuid, job_id: (v: unknown) => v === null ? null : uuid(v)};
const legacyIntent = shape({version: one('study-intent-v1'), body: studyBody, ...keyAndJob});
const nativeIntent = shape({
  version: one('study-intent-streamed-v1'), body: streamedBody, proof: parseProofRefs, ...keyAndJob,
});

export function parseIntent(value: unknown) {
  if (object(value).version !== 'study-intent-streamed-v1') return legacyIntent(value);
  const intent = nativeIntent(value);
  hash(intent.body.quality_sha256);
  return intent;
}
export type StudyIntent = ReturnType<typeof parseIntent>;
export type NativeStudyIntent = Extract<StudyIntent, {version: 'study-intent-streamed-v1'}>;
export function studyFormat(intent: StudyIntent): StudyFormat {
  return intent.version === 'study-intent-v1' ? 'legacy' : 'streamed';
}
export function readIntent(storage: Storage) {
  const raw = storage.getItem(STUDY_INTENT);
  if (raw === null) return null;
  if (raw.length > 16384) throw Error('invalid_study_intent');
  return parseIntent(JSON.parse(raw));
}
export function saveIntent(storage: Storage, value: StudyIntent) {
  const raw = JSON.stringify(parseIntent(value));
  if (raw.length > 16384) throw Error('invalid_study_intent');
  storage.setItem(STUDY_INTENT, raw);
  if (storage.getItem(STUDY_INTENT) !== raw) throw Error('study_intent_not_saved');
}
export function clearIntent(storage: Storage, intent: StudyIntent | null) {
  if (JSON.stringify(readIntent(storage)) !== JSON.stringify(intent)) throw Error('intent_changed');
  storage.removeItem(STUDY_INTENT);
  if (storage.getItem(STUDY_INTENT) !== null) throw Error('intent_not_removed');
}
