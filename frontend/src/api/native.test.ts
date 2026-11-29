import { afterEach, expect, it, vi } from 'vitest';
import fixture from './native.fixture.json';
import { parseDataset, nativeDatasets, nativeRevision, nativePins, nativePin, nativeStatus } from './native';
import { ApiError } from './client';
const clone = <T>(v:T):T => structuredClone(v);
function respond(data:unknown) { return vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify(data)))); }
afterEach(()=>vi.unstubAllGlobals());
it('consumes actual backend six identities and preserves complete exact payloads',async()=>{
  respond(fixture.datasets); const page=await nativeDatasets();
  expect(page.items).toEqual(fixture.datasets.data.items); expect(page.items).toHaveLength(6);
  const raw=clone(fixture.datasets.data.items[0]); raw.manifest.observed_at_us='9007199254740993';
  expect((await parseDataset(raw)).manifest.observed_at_us).toBe('9007199254740993');
});
it('resolves old explicit pins and revisions without latest substitution',async()=>{
  respond(fixture.pin); expect(await nativePin(fixture.pin.data.pin.pin_id)).toEqual(fixture.pin.data);
  const d=fixture.pin.data.dataset; respond({...fixture.pin,data:d});
  expect(await nativeRevision(d.manifest.series_id,d.manifest.revision_id)).toEqual(d);
  await expect(nativeRevision(d.manifest.series_id,'00000000-0000-4000-8000-000000000001')).rejects.toThrow();
  respond(fixture.pins); expect((await nativePins()).items).toEqual(fixture.pins.data.items);
});
it.each(['unconfigured','unavailable','corrupt','metadata_readable'])('keeps diagnostic %s',async state=>{
  respond({...fixture.status,data:{state,reason:'diagnostic'}}); expect((await nativeStatus()).state).toBe(state);
});
it.each([
  (d:any)=>d.extra=true,(d:any)=>d.manifest.observed_at_us=1,
  (d:any)=>d.manifest.identity.source_profile_version='legacy-v1',
  (d:any)=>d.manifest.identity.numeric_profile.price_scale='9',
  (d:any)=>d.manifest.identity.time_profile='fixture-epoch-us-v1',
  (d:any)=>d.manifest.version='v3',(d:any)=>d.instrument_id='i2_'+'0'.repeat(64),
  (d:any)=>d.manifest.series_id='s2_'+'0'.repeat(64),
  (d:any)=>d.availability.artifacts='available',(d:any)=>d.capabilities=['bars'],
  (d:any)=>Object.values(d.manifest.partitions).forEach((p:any)=>p.path='../escape'),
  (d:any)=>delete d.manifest.writer.schema.price
])('rejects malformed native success',async mutate=>{
  const d=clone(fixture.datasets.data.items[0]); mutate(d); await expect(parseDataset(d)).rejects.toThrow();
});
it('checks pin linkage and strict envelopes',async()=>{
  const p=clone(fixture.pin); p.data.pin.manifest_sha256='0'.repeat(64); respond(p);
  await expect(nativePin(p.data.pin.pin_id)).rejects.toThrow();
  respond({...fixture.datasets,meta:{...fixture.datasets.meta,contract_version:'v2'}});
  await expect(nativeDatasets()).rejects.toThrow();
  respond({}); await expect(nativeDatasets()).rejects.toThrow();
});
it('enforces page order, unique keys, next_after and requested bounds',async()=>{
  for(const items of [[fixture.datasets.data.items[0],fixture.datasets.data.items[0]],[...fixture.datasets.data.items].reverse()]){
    respond({...fixture.datasets,data:{items,next_after:null}}); await expect(nativeDatasets()).rejects.toThrow();
  }
  const item=fixture.datasets.data.items[0], id=item.manifest.series_id;
  respond({...fixture.datasets,data:{items:[item],next_after:id}});
  expect((await nativeDatasets({limit:1})).next_after).toBe(id);
  await expect(nativeDatasets({after:id,limit:1})).rejects.toThrow();
  await expect(nativeDatasets({limit:2})).rejects.toThrow();
  for(const limit of [0,101,1.5]) await expect(nativeDatasets({limit})).rejects.toThrow();
  await expect(nativePins({after:'../root'})).rejects.toThrow();
  await expect(nativeDatasets({root:'x'} as any)).rejects.toThrow();
});
it.each([503,409,410,404,422,413])('preserves transport ApiError %s',async status=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({error:{code:'explicit_failure'}}),{status,headers:{'Retry-After':'7'}})));
  await expect(nativePin(fixture.pin.data.pin.pin_id)).rejects.toMatchObject(new ApiError('explicit_failure',status,7));
});
it('uses existing GET credentials/routing and propagates AbortError',async()=>{
  respond(fixture.status); const controller=new AbortController(); await nativeStatus(controller.signal);
  expect(fetch).toHaveBeenCalledWith('/api/v2/native/status',expect.objectContaining({method:'GET',credentials:'same-origin',signal:expect.any(AbortSignal)}));
  const signal=(vi.mocked(fetch).mock.calls[0][1] as RequestInit).signal!; controller.abort(); expect(signal.aborted).toBe(true);
  const error=new DOMException('aborted','AbortError'); vi.stubGlobal('fetch',vi.fn().mockRejectedValue(error));
  await expect(nativeStatus(controller.signal)).rejects.toBe(error);
});
