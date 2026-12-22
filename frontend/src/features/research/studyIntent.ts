import { object } from '../../api/client';
import { hash, nativeSeriesId, shape, one, uuid } from '../../api/native';
import { parseFxProofRefs, parseProofRefs, streamedBody } from '../../api/streamedStudy';
import { studyBody } from '../../api/studyJobs';

import { fxSymbol } from '../../api/fxSeries';

export type StudyFormat = 'legacy' | 'streamed';
export const STUDY_INTENT = 'liqva.study-intent.v1';
const keyAndJob = {key: uuid, job_id: (v: unknown) => v === null ? null : uuid(v)};
const legacyIntent = shape({version: one('study-intent-v1'), body: studyBody, ...keyAndJob});
const nativeIntent = shape({
  version: one('study-intent-streamed-v1'), body: streamedBody, proof: parseProofRefs, ...keyAndJob,
});

const fxSelection = {
  market: one('fx'), symbol: fxSymbol, sourceMode: (v: unknown) => v === 'auto' ? 'auto' : nativeSeriesId(v),
};
const fxIntent = shape({
  version: one('study-intent-streamed-v1'), body: streamedBody, proof: parseFxProofRefs, ...keyAndJob, ...fxSelection,
});
const draftKey = 'liqva.study-source.v1';
const parseSourceDraft = (v: unknown) => object(v).market === 'fx'
  ? shape({...fxSelection, symbol: v => v === '' ? '' : fxSymbol(v)})(v)
  : shape({market: one('crypto')})(v);
export type StudySourceDraft = ReturnType<typeof parseSourceDraft>;
export function readStudySource(storage: Storage): StudySourceDraft {
  const raw = storage.getItem(draftKey);
  if (raw === null || raw.length > 512) return {market: 'fx', symbol: '', sourceMode: 'auto'};
  return parseSourceDraft(JSON.parse(raw));
}
export function saveStudySource(storage: Storage, draft: StudySourceDraft) {
  storage.setItem(draftKey, JSON.stringify(parseSourceDraft(draft)));
}

export function parseIntent(value: unknown) {
  if (object(value).version !== 'study-intent-streamed-v1') return legacyIntent(value);
  if ('series_family' in object(object(value).body)) {
    const intent = fxIntent(value);
    hash(intent.body.quality_sha256);
    if (intent.sourceMode !== 'auto' && intent.sourceMode !== intent.body.series_id) throw Error('invalid_response');
    return intent;
  }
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
  // Both sides go through the parser: the caller's object may list the same fields in another order.
  const current = intent === null ? null : parseIntent(intent);
  if (JSON.stringify(readIntent(storage)) !== JSON.stringify(current)) throw Error('intent_changed');
  storage.removeItem(STUDY_INTENT);
  if (storage.getItem(STUDY_INTENT) !== null) throw Error('intent_not_removed');
}
