import type { Ref } from 'react';
import type { StudyResult } from '../../api/research';
import type { StreamedDetail } from '../../api/streamedStudy';
import { specRule } from '../../api/studyRules';
import { Copy } from './Copy';
import { excludedBarRanges, fxSourceLabel } from './fxPresentation';
import { horizon, readableUtc, utc } from './presentation';

export function RunRuleDetails({spec}: {spec: StreamedDetail['protocol']['series']['spec']}) {
  return <>{spec.algorithm} · {spec.timeframe_s} с · {specRule(spec).describe(spec)}</>;
}

export function FxRunDetails({detail, href}: {
  detail: Extract<StreamedDetail, {quality_scope: 'fx-session-bar-coverage'}>; href: string;
}) {
  const {fx_evidence: evidence, protocol, record} = detail;
  const {dataset, quality} = protocol.series.bars;
  const excluded = excludedBarRanges(protocol.range, quality.spans);
  return <>
  <Copy label="Посилання на результат" value={location.origin + location.pathname + href} />
  <div className="research-protocol"><dl>
    <dt>Максимальна затримка входу</dt><dd>{horizon(protocol.max_delay_us)}</dd>
    <dt>Перетин спостережень</dt><dd>{protocol.overlap === 'allow' ? 'Дозволено' : 'Відхиляти'}</dd>
  </dl></div>
  <details className="research-exact">
    <summary>Технічні деталі</summary>
    <div className="research-protocol"><div><h4>Джерело</h4><dl>
      <dt>Дані</dt><dd>{fxSourceLabel(evidence.family)} · {evidence.profile.server}</dd>
      <dt>Час сервера</dt><dd>{evidence.profile.server_profile.zone}</dd>
      <dt>Родина серії</dt><dd>{evidence.family}</dd>
      <dt>Правило пропусків</dt><dd>{evidence.gap_rule}</dd>
      <dt>Календар</dt><dd>{evidence.market_calendar}</dd>
      {'release_policy' in evidence && <><dt>Політика доступності</dt><dd>{evidence.release_policy}</dd></>}
    </dl>
    <Copy label="Серія" value={dataset.series_id} />
    <Copy label="Ревізія" value={dataset.revision_id} />
    <Copy label="Маніфест SHA-256" value={dataset.manifest_sha256} />
    <Copy label="Запуск" value={record.id} />
    </div><div><h4>Покриття</h4><dl>
      <dt>Бари сесії</dt><dd>{evidence.session_bars}</dd>
      <dt>Повні</dt><dd>{evidence.usable_bars}</dd>
      <dt>З неточними high/low</dt><dd>{evidence.partial_bars}</dd>
      <dt>Вікна виявлення без оцінки</dt><dd>{evidence.gap_affected_detection_windows}</dd>
    </dl></div></div>
    <h4>Виключені бари</h4>
    {excluded.ranges.length ? <ul>{excluded.ranges.map(range => <li key={range.start_us}>
      {readableUtc(range.start_us)} — {readableUtc(range.end_us)} UTC
    </li>)}</ul> : <p>Виключених барів немає.</p>}
    {excluded.remaining>0&&<p>… ще {excluded.remaining}</p>}
  </details>
  </>;
}

export function RunDetails({value, href, select, dialog}: {
  value: StudyResult; href: (id: string) => string; select: (id: string | null) => void;
  dialog: Ref<HTMLDialogElement>;
}) {
  const {record, output: o, manifest: m} = value, p = o.protocol, bars = p.series.bars;
  return <dialog ref={dialog} className="research-dialog" aria-labelledby="run-details-title">
    <form method="dialog" className="section-heading"><h3 id="run-details-title">Дані запуску</h3><button autoFocus aria-label="Закрити дані запуску">×</button></form>
    <p className="muted">Точні значення, параметри та походження збереженого Event Study.</p>
    <Copy label="Run UUID" value={record.id} /><Copy label="Revision" value={bars.dataset.revision_id} />
    <Copy label="Посилання на результат" value={location.origin + location.pathname + href(record.id)} />
    <details className="research-exact">
      <summary>Точний протокол і підсумки</summary>
    <div className="research-protocol"><div><h4>Протокол</h4><dl>
      <dt>Правило і таймфрейм</dt><dd className="mono"><RunRuleDetails spec={p.series.spec} /></dd>
      <dt>Діапазон / UTC</dt><dd className="mono">{utc(p.range.start_us)} → {utc(p.range.end_us)} (exclusive)</dd>
      <dt>Горизонти / μs</dt><dd className="mono">{p.horizons_us.join(' / ')}</dd>
      <dt>Basis / overlap</dt><dd>{p.basis} / {p.overlap}</dd><dt>Max delay / lag / μs</dt><dd className="mono">{p.max_delay_us} / {bars.lag_us}</dd>
      <dt>Якість</dt><dd>{bars.quality.profile_id} · latest-final-not-point-in-time</dd>
    </dl></div><div><h4>Зафіксований input</h4><Copy label="Series ID" value={bars.dataset.series_id} />
      <details><summary>Задані точки · точні UTC та межі</summary>{p.controls_us.length ? p.controls_us.map(t => <Copy key={t} label="Control UTC μs" value={t} />) : <p>Контрольні anchors не задано.</p>}
        <Copy label="Range start μs" value={p.range.start_us} /><Copy label="Range end μs" value={p.range.end_us} /></details></div></div>
    <h4>Описові середні та denominators</h4>
    <p className="muted research-caption">Censored включає excluded та overlap rejected; ці підмножини не додаються повторно. Mean — збережений ratio.</p>
    <div className="research-scroll" tabIndex={0} aria-label="Підсумки за cohort"><table className="research-table"><caption className="sr-only">Backend summaries / exact ratios</caption><thead><tr>
      {['Cohort', 'Горизонт / μs', 'Anchors', 'Eligible / N', 'Censored', 'Excluded', 'Overlap rejected', 'Mean / ratio'].map(h => <th scope="col" key={h}>{h}</th>)}
    </tr></thead><tbody>{o.summaries.map(s => <tr key={s.cohort + s.horizon_us}><th scope="row">{s.cohort === 'event' ? 'Події' : 'Контроль'}</th><td>{s.horizon_us}</td><td>{s.anchors}</td><td>{s.eligible} / {s.mean_denominator}</td><td>{s.censored}</td><td>{s.excluded}</td><td>{s.overlap_rejected}</td><td>{s.mean_return ?? 'Недоступно'}</td></tr>)}</tbody></table></div>
    <details className="research-reasons"><summary>Причини censoring за cohort / горизонтом</summary>{o.summaries.map(s => <p key={s.cohort + s.horizon_us} className="mono">{s.cohort} / {s.horizon_us} μs: {Object.entries(s.censored_reasons).map(([r, n]) => `${r}: ${n}`).join('; ') || 'немає'}</p>)}</details>
    </details>
    <details className="research-provenance"><summary>Ідентифікатори та SHA-256</summary>
      {record.parent_id ? <p>Батьківський запуск <a href={href(record.parent_id)} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) {e.preventDefault(); select(record.parent_id!);} }}>{record.parent_id}</a></p> : <p>Батьківський запуск не задано.</p>}
      <Copy label="Created UTC μs" value={record.created_us} />
      {[['Result ID', o.result_id], ['Protocol ID', o.protocol_id], ['Input ref ID', o.input_ref_id], ['Instrument ID', bars.dataset.instrument_id], ['Input manifest SHA256', bars.dataset.manifest_sha256], ['Manifest SHA256', record.manifest_sha256], ['Output SHA256', record.output_sha256], ['Source SHA256', record.source_sha256], ['Dependency lock SHA256', m.provenance.dependency_lock_sha256]].map(([label, v]) => <Copy key={label} label={label} value={v} />)}
    </details>
    <details className="research-exact"><summary>Джерела та відтворення</summary>
      <p className="mono">{o.algorithm} · {o.numeric_profile}</p><p>App {m.provenance.application_version} · Python {m.provenance.python} · {m.provenance.platform}</p>
      <p>{m.provenance.quality_spec}</p><p>{m.provenance.calendar_cost_engine}</p><p>{m.provenance.reproduction}</p>
      <p>Source/lock збережені; environment і дані не bundled. Наявність артефактів не підтверджує повторне відтворення.</p>
      <details><summary>Хеші файлів джерела</summary>{Object.entries(m.provenance.source_hashes).map(([file, hash]) => <Copy key={file} label={`${file} SHA256`} value={hash} />)}</details>
    </details>
  </dialog>;
}
