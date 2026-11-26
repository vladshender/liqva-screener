#### DEV-04 → DEV-05 → DEV-07 → DEV-08 — консолідований звіт

26.11.2026 · M1 локально реалізовано та self-reviewed. **Зупинено після DEV-08 для незалежного Technical Review.** DEV-01–03 не повторювались. Remote, PR, merge, publication/deploy і market calls не виконувались. Documents/imports/backups/.codex не переміщувались і не видалялись; фінальний дизайн Penpot — окрема робота.

#### Функціональність і commits

| Задача | Результат | Локальний commit |
|---|---|---|
| DEV-04 | Immutable Parquet snapshots, SQLite atomic job/pointer, bounded disk-backed dedup/sort, cross-date conflicts, queue/cancel/restart/admission | `bef01eb` |
| DEV-05 | Exact1m/5m/15m OHLC/Buy/Sell/V/Delta/quote, quality propagation, segmented prefix CVD | `098048a` |
| DEV-07 | Secured versioned M1 API, bootstrap/session/CSRF, bound cursors/limits, native cancellation | `6d50d96` |
| DEV-08 | Functional Data/Lab, actual import→API→screen, independent markets, shared cursor, paired masks/CVD/tri-state comparison | `git log --grep='complete DEV-08'` |

Додатковий documentation commit `281fbce` виправляє UTF-8 CHECKPOINT і фіксує SHA DEV-04/05. Після implementation DEV-08 окремий checkpoint commit записує його фактичний SHA.

#### Результати перевірок

| Checkpoint | pytest | Інші перевірки |
|---|---:|---|
| [DEV-04](DEV-04.md) | 38 PASS | Ruff, strict mypy, pip check, frontend build/Vitest/browser smoke |
| [DEV-05](DEV-05.md) | 42 PASS | Frozen exact oracle, prefix/resample/mask/overflow + full checks |
| [DEV-07](DEV-07.md) | 48 PASS | Security/API/cursor/native lifecycle + full checks |
| [DEV-08](DEV-08.md) | **53 PASS** | **16 Vitest, 4 Playwright**, tsc/Vite, Ruff/mypy/pip check PASS |

Final command: `.venv\Scripts\python scripts/check.py --receipt documents/07-Implementation/dev-08-checks.json`. [Повний stdout](dev-08-checks.json). Storage cases включають100002 rows без day-sized Python set, actual subprocess exit до/після SQLite commit, native query/import interrupt і held slot до cleanup. UI matrix2×1440 slots:1280/1600 px × DPR1/2, resize/pan/zoom, synchronized UTC/range, explicit gaps/resets, stacked1000px, busy/failed counterpart, stale response/reload/cookie recovery. [Chart smoke receipt](dev-08/chart-smoke.json); це не PC p95 benchmark.

[Git hygiene PASS](dev-08-git-hygiene.json):104 portable links,16 ignore probes, manifests/locks/secret-pattern/index/history checks; no forbidden runtime/research paths. Історичні receipts та DEV-01 installer-log history не переписувалися.

#### Локальний запуск

Windows, підготовлені Python3.13/Node24 і locked dependencies. У корені репозиторію:

```powershell
if (-not (Test-Path data/demo-inbox/sources.json)) {
    .venv/Scripts/python scripts/provision_fixture.py data/demo-inbox
}
npm.cmd --prefix frontend run build
$env:PYTHONPATH = 'backend'
$env:LIQVA_INBOX = Join-Path $PWD 'data/demo-inbox'
$env:LIQVA_DATA_ROOT = Join-Path $PWD 'data/research-runtime'
.venv/Scripts/python -m liqva --open
```

Data → імпортувати Spot raw → Lab → UTC17.11.2026 [00:00,00:05), TF1m. Імпортувати Perpetual raw та ввімкнути Paired comparison для двох ринків. Fixture:00:01 covered zero,00:02 unknown,00:03 новий segment. Browser не читає research originals і не надсилає path/URL. Порт127.0.0.1:8765, зупинка Ctrl+C. Повний install, session/restart details — [README](../../README.md).

#### Скриншоти та контракти

- [Каталог / імпорт](dev-08/data-catalogue.png).
- [Одна панель, counterpart empty](dev-08/one-market.png).
- [Paired Lab і exact details](dev-08/paired-lab.png).
- [1440×2,1280px/DPR1](dev-08/chart-1280-dpr1.png), [1600px/DPR2](dev-08/chart-1600-dpr2.png).
- [Stacked1000px / unknown ≠ zero](dev-08/stacked-1000.png).
- [OpenAPI](dev-08-openapi.json), [sample pairs JSON](dev-08-pairs.json), [licence sources/hashes](dev-08-license-sources.json).

#### Обмеження та наступна дія

UI функціональний, фінальне оформлення не виконувалось. E1/config events, zones/bins, journal/export, backup/restore/retention і live залишаються наступними задачами. Full-day reconciliation/RSS/throughput/p95, physical power-loss durability, restore drill і PO utility/release gates відкриті. Conservative disk admission може відхиляти великі archives; >64 CVD segments або precision-collapse використовують явну numeric-table fallback. Deprecation warning Starlette/httpx та NO_COLOR warning не блокують перевірки. Exact tests не доводять trading utility/edge.

[Актуальний CHECKPOINT](../00-Project/CHECKPOINT.md), [TASK_QUEUE](../00-Project/TASK_QUEUE.md). Наступна дія — незалежний Technical Review; наступні функціональні задачі та реорганізація матеріалів автоматично не починаються.
