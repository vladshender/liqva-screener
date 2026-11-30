import { object } from '../../api/client';
import { uuid } from '../../api/native';
import { startBody, type StartBody } from '../../api/sync';

export const INTENT_STORAGE = 'liqva.manual-sync.v1';
export interface Intent { body:StartBody; key:string|null; operation_id:string|null; }
export function parseIntent(value:unknown):Intent {
  const v=object(value);
  if(Object.keys(v).sort().join()!=='body,key,operation_id')throw Error('invalid_sync_intent');
  const body=startBody(v.body), key=v.key===null?null:uuid(v.key), operation_id=v.operation_id===null?null:uuid(v.operation_id);
  if(!key&&!operation_id)throw Error('invalid_sync_intent');return {body,key,operation_id};
}
export function readIntent(storage:Storage):Intent|null {
  const raw=storage.getItem(INTENT_STORAGE);if(raw===null)return null;
  if(raw.length>2048)throw Error('invalid_sync_intent');return parseIntent(JSON.parse(raw));
}
export function saveIntent(storage:Storage,value:Intent):void {
  const raw=JSON.stringify(parseIntent(value));storage.setItem(INTENT_STORAGE,raw);
  if(storage.getItem(INTENT_STORAGE)!==raw)throw Error('sync_intent_not_saved');
}
