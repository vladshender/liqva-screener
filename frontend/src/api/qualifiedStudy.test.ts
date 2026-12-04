import {describe,it,expect} from 'vitest';
import fixture from './qualifiedStudy.fixture.json';
import legacy from './qualifiedStudyLegacy.fixture.json';
import {studyBody,parsePreflight} from './studyJobs';
import {parseResult} from './research';
import {parseIntent,readIntent,saveIntent} from '../features/research/studyIntent';

describe('actual backend synthetic qualified resolver journey',()=>{
  it('keeps the previously captured historical result readable',()=>{
    const result=parseResult(legacy.result,legacy.result.data.record.id);
    const proof=JSON.parse(result.output.protocol.series.bars.dataset.provenance_json).source_qualification;
    expect(proof.quality_sha256).toMatch(/^[a-f0-9]{64}$/);
    expect(proof.range).toEqual(result.output.protocol.range);
  });
  it('parses preflight and result from the real SDK/HTTP/worker without an availability stub',()=>{
    expect(fixture.label).toContain('SYNTHETIC');
    const initial=studyBody(fixture.body),permit=parsePreflight(fixture.preflight,initial);
    expect(permit.available).toBe(true);
    expect(permit.quality_scope).toBe('published-source-complete');
    const frozen=studyBody({...initial,quality_sha256:permit.quality_sha256});
    expect(frozen).toEqual(studyBody(fixture.frozen_body));
    const result=parseResult(fixture.result,fixture.result.data.record.id);
    const proof=JSON.parse(result.output.protocol.series.bars.dataset.provenance_json).source_qualification;
    expect(proof).not.toHaveProperty('quality_sha256');
    expect(proof).not.toHaveProperty('range');
    expect(proof.record_sha256).toMatch(/^[a-f0-9]{64}$/);
    expect(result.output.protocol.range).toEqual({start_us:frozen.start_us,end_us:frozen.end_us});
    expect(proof.record.witness).toBe('synthetic-fixture');
    expect(result.manifest.provenance.synthetic).toBe(true);
    expect(result.output.protocol.series.bars.quality.profile_id).toBe('published-source-complete-v1');
  });
  it('persists the same proof hash with body/key and rejects proof drift or arbitrary proof JSON',()=>{
    const frozen=studyBody(fixture.frozen_body),key='00000000-0000-4000-8000-000000000001';
    let raw:string|null=null;
    const storage={getItem:()=>raw,setItem:(_:string,v:string)=>{raw=v;}} as unknown as Storage;
    const intent=parseIntent({version:'study-intent-v1',body:frozen,key,job_id:null});
    saveIntent(storage,intent);expect(readIntent(storage)).toEqual(intent);
    expect(()=>parsePreflight(fixture.preflight,{...frozen,quality_sha256:'a'.repeat(64)})).toThrow();
    expect(()=>studyBody({...fixture.body,proof:{complete:true}})).toThrow();
    expect(studyBody(fixture.body)).not.toHaveProperty('quality_sha256');
  });
});
