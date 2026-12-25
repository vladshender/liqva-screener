import { request } from './client';
import { one, pattern, shape, uuid } from './native';

export interface HypothesisReport { fileName: string; markdown: string }
/** The server reads every event of the run, up to 256 MiB a year, so this takes longer than other answers. */
const TIMEOUT = 180_000;
// The contract limit is 200 KB of UTF-8, so there are never more characters than that.
const markdown = (value: unknown) => {
  if (typeof value !== 'string' || !value.startsWith('# ') || value.length > 200_000) throw Error('invalid_response');
  return value;
};
const answer = shape({data:shape({file_name:pattern(/^liqva-[A-Za-z0-9-]{1,120}\.md$/), markdown}), meta:shape({request_id:uuid, truncated:one(false)})});

export function parseHypothesisReport(value: unknown): HypothesisReport {
  const {data} = answer(value);
  return {fileName:data.file_name, markdown:data.markdown};
}
export async function hypothesisReport(id: string, signal: AbortSignal) {
  return parseHypothesisReport(await request(`/research/hypotheses/history/${uuid(id)}/report`, signal, undefined, undefined, 'v2', TIMEOUT));
}
