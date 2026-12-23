/** What the MT5 card of «Дані» reads when nothing is configured or loaded; null for any other path. */
export function emptyMt5Card(path: string) {
  const answers: Record<string, unknown> = {
    '/api/v2/fx/m1-import/files': {folder: 'unconfigured', servers: ['MetaQuotes-Demo'], files: []},
    '/api/v2/fx/m1-import/job': {job: null},
    '/api/v2/research/streamed/fx-series': {series: []},
    '/api/v2/research/hypotheses/years': {series: []},
  };
  if (!Object.hasOwn(answers, path)) return null;
  const meta = {request_id: '00000000-0000-4000-8000-000000000009', truncated: false};
  const study = {series_id: null, revision_id: null, config_hash: null, next_cursor: null, quality_summary: null};
  return {data: answers[path], meta: path.includes('/streamed/') ? {...meta, ...study} : meta};
}
