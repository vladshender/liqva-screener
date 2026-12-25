#### Liqva — Personal Trading Research Laboratory

Локальна Windows/Python3.13/React платформа персональних historical досліджень. Нова концепція: Python Event Study/Strategy Backtest, Crypto+Forex, reproducible runs і реальний Journal. **Поки реалізовано M1 BTC Data/Lab inspector; targetmodules ще не implemented.**

Єдине джерело вимог — [Documentation Index](documents/README.md). [Current status](documents/00-Project/PROJECT_STATUS.md), [Pivot audit](documents/08-Pivot-20261127/AUDIT.md), [Roadmap](documents/05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md). Localbaselinef0192f1/code 53d3d49, PR2merged; pivotdocs не productimplementation. Independent Final Audit завершено: readiness PIV-01 PR01 PASS; F-01 docs fix пройшов focused review PASS. Наступний launch PIV-01 PR01 окремо після documentation delivery.

ProductGitroot=`app`; sibling`research` — historicalinputs/PoC/evidence, не builddependency. Primarysource/tests/scripts/locks не змінено pivot task. Repo/package name покиliqva-screener; historicalreceipts preserved. NoLiveTrading/Replay/SaaS. Source data/secrets/localconfigs не stage; [notices](NOTICE.md).

#### Locked install

У terminal з CWD `app`:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install --only-binary=:all: -r requirements.lock
npm.cmd ci --prefix frontend
Set-Location frontend
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Split-Path $PWD -Parent) '.cache/ms-playwright'
npx.cmd playwright install chromium
Set-Location ..
```

Потрібен саме Python3.13 x64. Після перенесення використовувати відтворене `app/.venv`, не старі activation scripts з archive. Lockfiles: `requirements.lock`, `frontend/package-lock.json`; точні direct pins у manifests. [Licences/attribution](NOTICE.md). Повний DEV-08 checks збережений як історія; нові checks його не переписують.

#### Локальний запуск synthetic demo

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

Launcher відкриває одноразове `http://127.0.0.1:8765/bootstrap#token=…`; UI прибирає fragment перед fetch і створює HttpOnly cookie. Без `--open` URL показується лише інтерактивному оператору; не копіювати token у logs/docs. Дані → імпортувати Spot raw → Lab → UTC17.11.2026 [00:00,00:05), TF1m; потім Perpetual raw для paired comparison.00:01 covered zero,00:02 unknown,00:03 новий CVD segment. Це synthetic correctness demo, не ринкове свідчення.

Port8765 має бути вільним. Зупинка Ctrl+C. Restart з тими самими paths зберігає та перевіряє committed artifacts; cleared/expired cookie потребує нового launcher bootstrap. Exact Host/Origin127.0.0.1:8765, не `localhost`. Health — liveness процесу, не qualification даних. Private keys/orders/live adapters відсутні.

Хвилинні бари MT5: покласти файли «Export Bars» в одну папку й перед запуском задати її абсолютний шлях у `LIQVA_MT5_INBOX`; далі — «Дані» → «Хвилинні бари MT5».

#### Недоступна revision

`410 revision_unavailable` після hash reconciliation означає, що pinned/current artifacts недоступні. Повторний імпорт у цей самий store зараз також завершується `revision_unavailable` і не відновлює dataset. Зупиніть launcher (Ctrl+C), збережіть старий store без змін та використайте окремий **новий порожній** root:

```powershell
$taskRecoveryRoot = Join-Path $PWD 'data/recovery-m1-new'
if (Test-Path -LiteralPath $taskRecoveryRoot) {
    throw 'Оберіть інший новий порожній root; старі stores не видаляйте.'
}
$env:PYTHONPATH = 'backend'
# LIQVA_INBOX має вказувати на перевірене справне managed source + qualification.
$env:LIQVA_DATA_ROOT = $taskRecoveryRoot
.venv/Scripts/python -m liqva --open
```

Імпортуйте справне джерело через Дані, перевірте статус succeeded та exact bars у Lab. Synthetic regression перевіряє corruption → restart →410 → failed reimport у старому store → import/read у новому, зі збереженням старих artifact bytes. Це новий dataset: старі revision IDs, jobs та історія не переносяться; відсутні справні джерела не відновлюються. Не редагуйте artifacts/SQLite на місці. Повний rebuild/backup restore залишається PIV-03.

#### Development startup

Підтримуваний M1 development використовує `npm.cmd --prefix frontend run build` і той самий launcher на `http://127.0.0.1:8765`, як synthetic demo вище. Після зміни frontend повторіть build і reload; backend changes потребують зупинки та нового запуску launcher. Vite dev server/HMR/proxy workflow не налаштований. `--dev` лише додає backend Origin5173 до allowlist, не налаштовує proxy; для наведеного workflow він не потрібний. Host/Origin/session/CSRF/CSP не послаблюються.

#### Перевірки

```powershell
.venv/Scripts/python scripts/check.py
.venv/Scripts/python scripts/repository_hygiene.py --check
```

Check runner: pip check, Ruff lint/format, strict mypy, pytest, frontend tsc/Vite, Vitest і actual loopback Playwright. За замовчуванням receipt `tmp/checks.json`; browser evidence `frontend/test-results/evidence`, без mutation DEV receipts. `--part K/N` запускає одну частину основного набору pytest, `--part rest` — усе інше; так працює CI ([CI-T04](documents/07-Implementation/CI-T04.md)). Для нового окремого receipt є `--receipt`; `LIQVA_E2E_EVIDENCE` може задати окремий evidence directory. Harness має isolated synthetic inbox/store, token передається в пам’яті/stdin, owned child завершується/reaps у finally. Research не потрібен. Optional real parser tool приймає explicit `--research-root`, не входить у standard checks і не запускається автоматично.


#### Робочі середовища

VSCode відкриває `D:/projects/liqva screener/app`, Work — `D:/projects/liqva screener/research`. [Agent launch template](documents/CODEX_START_PROMPT.md) лише після gates. Не запускати новіPIVcommands як уже реалізовані: dailyheadlesssync/engine/backuprestore наразі planned. Existingdemo вище synthetic і не свідчення tradingutility. Product tests стандартно не потребуютьresearch. Globalconfig/Windowspermissions не змінювались; поточний documentation delivery авторизує лише docs-гілку/commit/push/PR, без merge чи product launch.
