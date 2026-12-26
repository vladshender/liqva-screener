import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../api/client';
import { cancelImport, canImport, cannotImport, importFiles, importJob, isOver, startImport, type ImportJob, type Listing } from '../../api/fxImport';
import { M1, streamedFxSeries } from '../../api/fxSeries';
import { hypothesisYears } from '../../api/hypotheses';
import { reservedYear } from '../research/hypothesisForm';
import { EXAMPLE, fileDates, filesCount, fileSize, importProblem, jobPlace, jobSummary, loadedYearsText, newFiles, refusedFile, requestProblem, rowText,
  wasRefused } from './mt5Presentation';

type Loaded = {id: string; symbol: string; server: string; whole: string; partial: string};
/** The years come from the form of hypotheses, so both screens always say the same. */
async function readLoaded(signal: AbortSignal): Promise<Loaded[]> {
  const [series, listed] = await Promise.all([streamedFxSeries(signal), hypothesisYears(signal)]);
  return series.filter(s => s.series_family === M1).map(({series_id: id, profile: {symbol, server}}) => {
    const years = listed.find(s => s.series_id === id)?.years ?? [];
    return {id, symbol, server, whole: loadedYearsText(years, true), partial: loadedYearsText(years, false)};
  })
    .sort((a, b) => a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : a.server < b.server ? -1 : 1);
}

export function Mt5Import({visible, sessionLost}: {visible: boolean; sessionLost: (error: unknown) => void}) {
  const [listing, setListing] = useState<Listing | null>(null), [loaded, setLoaded] = useState<Loaded[] | null>(null);
  const [reading, setReading] = useState(false), [error, setError] = useState(''), [loadedError, setLoadedError] = useState('');
  const [picked, setPicked] = useState(''), [chosen, setChosen] = useState<string[] | null>(null);
  const [job, setJob] = useState<ImportJob | null>(null), [sending, setSending] = useState(false);
  const controller = useRef<AbortController | null>(null), gate = useRef(false);
  // An answer that was lost proves nothing, so the same choice is sent again under the same key.
  const attempt = useRef<{key: string; choice: string} | null>(null);
  const followed = useRef<string | null>(null);

  const failed = useCallback((cause: unknown, show: (message: string) => void) => {
    if (cause instanceof ApiError && cause.status === 401) sessionLost(cause);
    else show(requestProblem(cause));
  }, [sessionLost]);
  const refresh = useCallback(async () => {
    controller.current?.abort();
    const c = controller.current = new AbortController();
    const guarded = async <T,>(read: Promise<T>, done: (value: T) => void, show: (message: string) => void) => {
      try { const value = await read; if (!c.signal.aborted) { done(value); show(''); } }
      catch (cause) { if (!c.signal.aborted) failed(cause, show); }
    };
    setReading(true);
    await Promise.all([guarded(importFiles(c.signal), setListing, setError), guarded(readLoaded(c.signal), setLoaded, setLoadedError)]);
    if (!c.signal.aborted) setReading(false);
  }, [failed]);

  // Nothing is read before the first visit. A job started before a reload of the page is found again.
  const [visited, setVisited] = useState(visible);
  if (visible && !visited) setVisited(true);
  useEffect(() => {
    if (!visited) return;
    const c = new AbortController();
    void refresh();
    importJob(c.signal).then(found => { if (!c.signal.aborted && found) setJob(now => now ?? found); }, () => { /* The list shows its own error. */ });
    return () => { c.abort(); controller.current?.abort(); };
  }, [visited, refresh]);

  const running = job !== null && !isOver(job);
  useEffect(() => {
    if (!running || !visible) return;
    const c = new AbortController(); let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try { const now = await importJob(c.signal); if (c.signal.aborted) return; setJob(now); setError(''); timer = setTimeout(poll, 500); }
      catch (cause) { if (!c.signal.aborted) { failed(cause, setError); timer = setTimeout(poll, 2000); } }
    };
    timer = setTimeout(poll, 300);
    return () => { c.abort(); clearTimeout(timer); };
  }, [running, visible, failed]);
  useEffect(() => {
    if (job && !isOver(job)) followed.current = job.job_id;
    else if (job && followed.current === job.job_id) { followed.current = null; setChosen([]); void refresh(); }
  }, [job, refresh]);

  const servers = listing?.servers ?? [], server = servers.length === 1 ? servers[0] : servers.includes(picked) ? picked : '';
  const files = listing?.files.filter(canImport) ?? [], refused = listing?.files.filter(cannotImport) ?? [];
  const fresh = listing ? newFiles(listing, server).map(f => f.file_id) : [];
  const selected = files.map(f => f.file_id).filter(id => (chosen ?? fresh).includes(id)), busy = running || sending;

  const start = async () => {
    if (gate.current || !server || !selected.length) return;
    gate.current = true; setSending(true); setError('');
    const choice = JSON.stringify([server, selected]);
    if (attempt.current?.choice !== choice) attempt.current = {key: crypto.randomUUID(), choice};
    try {
      const started = await startImport(server, selected, attempt.current.key);
      attempt.current = null; followed.current = started.job_id; setJob(started);
    } catch (cause) {
      if (wasRefused(cause)) {
        attempt.current = null;
        const {code} = cause as ApiError;
        if (code === 'mt5_files_changed') await refresh();
        if (code === 'job_busy') await importJob(new AbortController().signal).then(setJob, () => {});
      }
      failed(cause, setError);
    } finally { gate.current = false; setSending(false); }
  };
  const cancel = () => { if (job) cancelImport(job.job_id).then(setJob, cause => failed(cause, setError)); };
  const toggle = (id: string) => setChosen(selected.includes(id) ? selected.filter(other => other !== id) : [...selected, id]);
  const place = job && jobPlace(job);

  return <><section className="data-card" aria-labelledby="mt5-loaded-title">
    <h3 id="mt5-loaded-title">Уже завантажено</h3>
    {loadedError ? <p role="alert" className="error">Не вдалося показати завантажені роки. {loadedError}</p> : !loaded ? <p role="status">Завантажуємо…</p> :
      !loaded.length ? <p className="muted">Ще нічого.</p> :
        <table className="mt5-loaded"><thead><tr><th scope="col">Пара</th><th scope="col">Повні роки</th><th scope="col">Неповні роки</th><th scope="col">Сервер MT5</th></tr></thead>
          <tbody>{loaded.map(({id, symbol, server, whole, partial}) => <tr key={id}><th scope="row">{symbol}</th><td>{whole}</td><td>{partial}</td><td>{server}</td></tr>)}</tbody></table>}
  </section>

  <section className="data-card mt5-import" aria-labelledby="mt5-title">
    <div className="mt5-heading"><h3 id="mt5-title">Додати хвилинні бари MT5</h3><button disabled={reading || busy} onClick={() => void refresh()}>Оновити список файлів</button></div>
    {error && <p role="alert" className="error">{error}</p>}
    {!listing && !error && <p role="status">Читаємо папку. Уперше це може тривати кілька секунд…</p>}
    {listing && listing.folder !== 'ready' && <div className="empty"><strong>{listing.folder === 'unconfigured' ? 'Папку для файлів MT5 не налаштовано' : 'Папку для файлів MT5 не знайдено'}</strong>
      <p>Створіть папку, вкажіть повний шлях до неї у змінній <code>LIQVA_MT5_INBOX</code> і перезапустіть застосунок.</p><HowToExport /></div>}
    {listing?.folder === 'ready' && !listing.files.length && <div className="empty"><strong>У папці ще немає файлів</strong><HowToExport /></div>}
    {!!listing?.files.length && <>
      <fieldset disabled={busy}><legend className="sr-only">Вибір файлів</legend>
        <div className="mt5-choice">
          <label>Сервер MT5 <select value={server} onChange={e => { setPicked(e.target.value); setChosen(null); }}>
            {servers.length !== 1 && <option value="">Виберіть сервер</option>}{servers.map(name => <option key={name}>{name}</option>)}</select></label>
          <button type="button" disabled={!fresh.length} onClick={() => setChosen(null)}>Вибрати нові</button></div>
        <p className="muted">Сервер, з якого зроблено експорт. У самому файлі його назви немає.</p>
        <ul className="mt5-files" aria-label="Файли">
          {files.map(file => <li key={file.name}><label>
            <input type="checkbox" checked={selected.includes(file.file_id)} onChange={() => toggle(file.file_id)} />
            <span><strong>{file.symbol} · {fileDates(file)}</strong> <span className="badge">{file.loaded.includes(server) ? 'Завантажено' : 'Новий'}</span>
              <small>{file.name} · {fileSize(file.size)}</small>
              {file.reserved && <small className="mt5-reserved">{reservedYear}. Імпортуйте файл, лише якщо справді потрібно: звичайні запуски на ньому закриті.</small>}</span></label></li>)}
          {refused.map(({name, size, reason}) => <li key={name} className="mt5-refused"><span><strong>{refusedFile[reason].title}</strong>
            <small>{name} · {fileSize(size)}</small><small>{refusedFile[reason].fix}</small></span></li>)}
        </ul>
      </fieldset>
      <div className="mt5-start"><button className="primary" disabled={busy || !server || !selected.length} onClick={() => void start()}>Імпортувати</button>
        <span className="muted">{!server ? 'Спершу виберіть сервер' : `Вибрано ${filesCount(selected.length)}`}</span></div>
    </>}

    {job && place && <div className="mt5-job">
      {running ? <div className="mt5-progress"><p role="status"><strong>Файл {place.number} із {place.total}</strong> {place.name}</p>
        <button disabled={job.state === 'cancel_requested'} onClick={cancel}>Скасувати</button>
        {job.state === 'cancel_requested' && <p className="muted">Скасовуємо. Розпочатий файл буде завершено.</p>}</div> :
        <h4 role="status">{jobSummary(job)}</h4>}
      <ul aria-label="Результат імпорту">{job.files.map(row => <li key={row.file_id} data-state={row.state}>
        <strong>{row.name}</strong><span>{rowText(row)}</span>{row.error && <span>{importProblem(row.error).fix}</span>}
        {(row.result || row.error) && <details><summary>Технічні деталі</summary><dl>
          {row.error && <><dt>Код</dt><dd>{row.error.code}</dd></>}
          <dt>Сервер</dt><dd>{job.server}</dd><dt>SHA256 файла</dt><dd>{row.sha256}</dd>
          {row.result && <>{row.result.source_rows !== null && <><dt>Рядків у файлі</dt><dd>{row.result.source_rows}</dd></>}
            <dt>Рядків з обсягом (не зберігається)</dt><dd>{row.result.volume_rows}</dd><dt>Серія</dt><dd>{row.result.series_id}</dd>
            {row.result.revision_id && <><dt>Ревізія</dt><dd>{row.result.revision_id}</dd><dt>Маніфест</dt><dd>{row.result.manifest_sha256}</dd></>}</>}
        </dl></details>}</li>)}</ul>
    </div>}
  </section></>;
}

function HowToExport() {
  return <><p>Як отримати файл у MT5:</p><ol><li>«Вигляд» → «Символи» → вкладка «Бари».</li><li>Виберіть пару, таймфрейм M1 і один рік, натисніть «Запросити».</li>
    <li>Натисніть «Експорт барів» і збережіть файл у цю папку, не змінюючи назви, наприклад {EXAMPLE}.</li><li>Поверніться сюди й натисніть «Оновити список файлів».</li></ol></>;
}
