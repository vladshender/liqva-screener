import {describe,it,expect,vi,afterEach} from 'vitest';
import {studyBody,parseStudyJob,parsePreflight,minutes,utcInput,studyStart,studyCancel,rejectedBeforeCreation} from './studyJobs';
import {ApiError} from './client';
import {parseIntent,readIntent,saveIntent} from '../features/research/studyIntent';
import fixture from './research.fixture.json';
import stages from './studyStages.fixture.json';
const id='00000000-0000-4000-8000-000000000001';
const body={series_id:'s2_'+'a'.repeat(64),revision_id:id,manifest_sha256:'b'.repeat(64),start_us:'1735689600000000',end_us:'1735690020000000',timeframe_s:'60',left:'1',right:'1',side:'high',horizons_us:['60000000'],controls_us:[],max_delay_us:'0',overlap:'allow'};
const envelope=(data:unknown)=>({data,meta:fixture.availability.meta});
const job={job_id:id,state:'running',stage:'worker',created_us:body.start_us,updated_us:body.start_us,error_code:null,run_id:null};
describe('study intent and actual PR09C wire',()=>{
  it('only proven status/code pairs permit explicit discard',()=>{
    for(const code of ['study_unavailable','revision_conflict']){expect(rejectedBeforeCreation(new ApiError(code,409))).toBe(true);expect(rejectedBeforeCreation(new ApiError(code,503))).toBe(false);}
    for(const code of ['idempotency_conflict','study_ledger_unavailable','invalid_parameters'])expect(rejectedBeforeCreation(new ApiError(code,409))).toBe(false);
    for(const error of [Error('network'),new DOMException('aborted','AbortError'),Error('invalid_response'),{status:409,code:'study_unavailable'}])expect(rejectedBeforeCreation(error)).toBe(false);
  });
  it.each([stages.running_response,stages.cancel_response])('accepts captured actual backend stage $data.stage',response=>{
    expect(parseStudyJob(response,response.data.job_id).stage).toBe(response.data.stage);
    expect(()=>parseStudyJob({...response,data:{...response.data,stage:'future_stage'}},response.data.job_id)).toThrow('invalid_response');
  });
  afterEach(()=>vi.unstubAllGlobals());
  it('converts UTC and fractional minutes exactly',()=>{expect(minutes('0.000001')).toBe('60');expect(utcInput('2025-01-01T00:00')).toBe(body.start_us);expect(()=>utcInput('2025-02-30T00:00')).toThrow();expect(()=>minutes('1e2')).toThrow();});
  it.each([{left:'129'},{start_us:'1735689600000001'},{horizons_us:[]},{horizons_us:['0']},{horizons_us:['60000000','60000000']},{horizons_us:Array(9).fill('1')},{controls_us:Array(257).fill(body.start_us)},{max_delay_us:'60000001'},{timeframe_s:'61'},{end_us:'1735935420000000'}])('rejects contract violation %j',patch=>expect(()=>studyBody({...body,...patch})).toThrow());
  it('accepts qualified preflight despite diagnostic readiness false, bound to revision/hash',()=>{const p={available:true,reason:null,native_research_ready:false,revision_id:id,manifest_sha256:body.manifest_sha256,executor:null};expect(parsePreflight(envelope(p),studyBody(body)).available).toBe(true);expect(()=>parsePreflight(envelope({...p,manifest_sha256:'c'.repeat(64)}),studyBody(body))).toThrow();});
  it.each([{job_id:'invalid'},{state:'completed'},{stage:'percent_99'},{state:'succeeded'},{run_id:id},{updated_us:'0'}])('rejects job state/identity mismatch %j',patch=>expect(()=>parseStudyJob(envelope({...job,...patch}),id)).toThrow());
  it('retains exact frozen body/key on storage roundtrip; rejects corrupt and failed storage',()=>{let raw:string|null=null;const storage={getItem:()=>raw,setItem:(_:string,v:string)=>{raw=v;}} as unknown as Storage;const intent=parseIntent({version:'study-intent-v1',key:id,job_id:null,body});saveIntent(storage,intent);expect(readIntent(storage)).toEqual(intent);raw='x'.repeat(16385);expect(()=>readIntent(storage)).toThrow();expect(()=>saveIntent({setItem:()=>{throw Error('quota');}} as unknown as Storage,intent)).toThrow('quota');});
  it('uncertain POST replays identical body/key and cancel uses actual job ID',async()=>{const fetch=vi.fn().mockRejectedValueOnce(Error('lost response')).mockResolvedValue({ok:true,json:async()=>envelope(job)});vi.stubGlobal('fetch',fetch);const b=studyBody(body),c=new AbortController();await expect(studyStart(b,id,c.signal)).rejects.toThrow();await studyStart(b,id,c.signal);expect(fetch.mock.calls[0][1].body).toBe(fetch.mock.calls[1][1].body);expect(fetch.mock.calls[0][1].headers).toEqual(fetch.mock.calls[1][1].headers);await studyCancel(id,c.signal);expect(fetch.mock.calls[2][0]).toBe('/api/v2/research/jobs/'+id+'/cancel');});
});

describe('E3-pre path request (native only)', () => {
  it('accepts barriers on native bodies, keeps them in the frozen intent and refuses them on legacy', async () => {
    const {streamedBody} = await import('./streamedStudy');
    const native = {...body, path: {upper_bps: '150', lower_bps: '100'}};
    expect(streamedBody(native).path).toEqual({upper_bps: '150', lower_bps: '100'});
    expect(streamedBody({...body, path: {}}).path).toEqual({});
    expect(streamedBody(body)).not.toHaveProperty('path');
    expect(() => studyBody(native)).toThrow();
    for (const path of [{upper_bps: '0'}, {upper_bps: '100001'}, {lower_bps: '10000'}, {upper_bps: 150}, {other: '1'}, null])
      expect(() => streamedBody({...body, path})).toThrow();
  });
});
