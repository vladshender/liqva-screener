import { ApiError, integer, object, request } from './client';
import { array, hash, one, pattern, shape, uuid } from './native';
import { FVG_RULE, fvgDirection, studyTimeframe } from './research';
const fail = (): never => {throw Error('invalid_response');};
const time = (v: unknown) => {const s=integer(v); if(BigInt(s)>4102444800000000n)fail();return s;};
const sourceFields = {series_id:pattern(/^s2_[0-9a-f]{64}$/),revision_id:uuid,manifest_sha256:hash,start_us:time,end_us:time,
  timeframe_s:studyTimeframe};
const outcomeFields = {horizons_us:array(time,8),max_delay_us:time,controls_us:array(time,256),overlap:one('allow','reject')};
const swingFields = {left:integer,right:integer,side:one('high','low')};
const parseSwingBody = shape({...sourceFields,...swingFields,...outcomeFields});
const parseFvgBody = shape({...sourceFields,rule:one(FVG_RULE),direction:fvgDirection,...outcomeFields});
// E3-pre: opt-in path outcomes, native requests only; barrier keys are sent only when set.
const upperBps=pattern(/^[1-9][0-9]{0,5}$/),lowerBps=pattern(/^[1-9][0-9]{0,3}$/);
export const parsePathRequest=(v:unknown)=>{
  const raw=object(v),keys=Object.keys(raw);
  if(keys.some(k=>k!=='upper_bps'&&k!=='lower_bps'))fail();
  const path:{upper_bps?:string;lower_bps?:string}={};
  if('upper_bps' in raw){path.upper_bps=upperBps(raw.upper_bps);if(Number(path.upper_bps)>100000)fail();}
  if('lower_bps' in raw)path.lower_bps=lowerBps(raw.lower_bps);
  return path;
};
export type PathRequest=ReturnType<typeof parsePathRequest>;
function parseBody<T extends ReturnType<typeof parseSwingBody> | ReturnType<typeof parseFvgBody>>(
  v: unknown, maxBars: number, parse: (v: unknown) => T, allowPath = false, fx = false,
) {
  const raw=object(v),{quality_sha256,path,...base}=raw;
  if('path' in raw&&!allowPath)fail();
  const b=parse(base);
  const start=BigInt(b.start_us),end=BigInt(b.end_us),step=BigInt(b.timeframe_s)*1000000n;
  if(start>=end||(!fx&&(start%step||end%step||(end-start)/step>BigInt(maxBars)))||BigInt(b.max_delay_us)>step||!b.horizons_us.length)fail();
  if('side' in b&&[b.left,b.right].some(x=>BigInt(x)<1n||BigInt(x)>128n))fail();
  for(const list of [b.horizons_us,b.controls_us])if(list.some((x,i)=>i>0&&BigInt(x)<=BigInt(list[i-1])))fail();
  if(b.horizons_us.some(x=>BigInt(x)===0n||BigInt(x)>end-start)||b.controls_us.some(x=>BigInt(x)<start||BigInt(x)>=end))fail();
  return {...b,...('path' in raw?{path:parsePathRequest(path)}:{}),...('quality_sha256' in raw?{quality_sha256:hash(quality_sha256)}:{})} as T&{path?:PathRequest;quality_sha256?:string};
}
export const parseStudyBody = (v: unknown, maxBars: number, allowPath = false) => parseBody(v,maxBars,parseSwingBody,allowPath);
export const parseFvgStudyBody = (v: unknown, maxBars: number) => parseBody(v,maxBars,parseFvgBody,true);
export const parseFxStudyBody = (v: unknown, fvg: boolean) => fvg
  ? parseBody(v, 0, parseFvgBody, true, true) : parseBody(v, 0, parseSwingBody, true, true);
export const studyBody = (v: unknown) => parseStudyBody(v,4096);
export type StudyBody=ReturnType<typeof studyBody>;
// Accepted backend checks the same key before these pre-INSERT failures.
// All other outcomes retain the unresolved intent, including other 409/5xx errors.
export const rejectedBeforeCreation=(e:unknown):boolean=>e instanceof ApiError&&e.status===409&&['study_unavailable','revision_conflict'].includes(e.code);
const nullable=<T>(p:(v:unknown)=>T)=>(v:unknown)=>v===null?null:p(v);
export const unwrapStudy=(v:unknown)=>shape({data:(x:unknown)=>x,meta:shape({request_id:uuid,series_id:one(null),revision_id:one(null),config_hash:one(null),next_cursor:one(null),truncated:one(false),quality_summary:one(null)})})(v).data;
export const parseJobData=(v:unknown,id?:string)=>{
  const j=shape({job_id:uuid,state:one('queued','running','cancel_requested','committing','succeeded','failed','cancelled','interrupted'),
    stage:one('queued','running','cancel_requested','preparing','worker','validating','committing','succeeded','failed','cancelled','interrupted'),created_us:time,updated_us:time,error_code:nullable(pattern(/^[a-z][a-z_]{0,127}$/)),run_id:nullable(uuid)})(v);
  if((id!==undefined&&j.job_id!==id)||(j.state==='succeeded'?(j.run_id===null||j.error_code!==null):j.run_id!==null)||BigInt(j.updated_us)<BigInt(j.created_us))fail();return j;
};
export const parseStudyJob=(v:unknown,id?:string)=>parseJobData(unwrapStudy(v),id);
export type StudyJob=ReturnType<typeof parseStudyJob>;
export const terminal=(j:StudyJob)=>['succeeded','failed','cancelled','interrupted'].includes(j.state);
export function parsePreflight(v:unknown,body:StudyBody){
  const {quality_sha256,quality_scope,...base}=object(unwrapStudy(v));
  const p={...shape({available:one(true,false),reason:nullable(one('native_store_unconfigured','native_coverage_unknown','native_revision_unavailable','native_evidence_changed')),
    native_research_ready:one(false),revision_id:nullable(uuid),manifest_sha256:nullable(hash),executor:nullable(one('built-in-study-executor-v1'))})(base),
    quality_sha256:quality_sha256===undefined?null:nullable(hash)(quality_sha256),
    quality_scope:quality_scope===undefined?null:nullable(one('published-source-complete'))(quality_scope)};
  if((p.quality_sha256===null)!==(p.quality_scope===null)||p.available&&body.quality_sha256!==undefined&&p.quality_sha256!==body.quality_sha256)fail();
  if(p.available?(p.reason!==null||p.revision_id!==body.revision_id||p.manifest_sha256!==body.manifest_sha256):p.reason===null)fail();
  if(p.revision_id!==null&&p.revision_id!==body.revision_id||p.manifest_sha256!==null&&p.manifest_sha256!==body.manifest_sha256)fail();return p;
}
export async function studyPreflight(body:StudyBody,signal:AbortSignal){const b=studyBody(body);return parsePreflight(await request('/research/preflight',signal,b,undefined,'v2'),b);}
export async function studyStart(body:StudyBody,key:string,signal:AbortSignal){uuid(key);return parseStudyJob(await request('/research/jobs',signal,studyBody(body),key,'v2'));}
export async function studyStatus(id:string,signal:AbortSignal){uuid(id);return parseStudyJob(await request('/research/jobs/'+id,signal,undefined,undefined,'v2'),id);}
export async function studyCancel(id:string,signal:AbortSignal){uuid(id);return parseStudyJob(await request('/research/jobs/'+id+'/cancel',signal,{},undefined,'v2'),id);}
// User-facing minutes and UTC microseconds are converted without float arithmetic.
export function minutes(v:string){if(!/^(0|[1-9][0-9]*)(\.[0-9]{1,6})?$/.test(v))fail();const [a,b='']=v.split('.');return ((BigInt(a)*1000000n+BigInt(b.padEnd(6,'0')))*60n).toString();}
export function utcInput(v:string){if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?$/.test(v))fail();const normalized=v.length===16?v+':00':v;const ms=Date.parse(normalized+'Z');if(!Number.isFinite(ms)||new Date(ms).toISOString().slice(0,19)!==normalized)fail();return (BigInt(ms)*1000n).toString();}
