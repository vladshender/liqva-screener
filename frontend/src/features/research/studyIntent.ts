import { shape, one, uuid } from '../../api/native';
import { studyBody } from '../../api/studyJobs';
export const STUDY_INTENT='liqva.study-intent.v1';
export const parseIntent=shape({version:one('study-intent-v1'),body:studyBody,key:uuid,job_id:(v:unknown)=>v===null?null:uuid(v)});
export type StudyIntent=ReturnType<typeof parseIntent>;
export function readIntent(storage:Storage){const raw=storage.getItem(STUDY_INTENT);if(raw===null)return null;if(raw.length>16384)throw Error('invalid_study_intent');return parseIntent(JSON.parse(raw));}
export function saveIntent(storage:Storage,value:StudyIntent){const raw=JSON.stringify(parseIntent(value));if(raw.length>16384)throw Error('invalid_study_intent');storage.setItem(STUDY_INTENT,raw);if(storage.getItem(STUDY_INTENT)!==raw)throw Error('study_intent_not_saved');}
