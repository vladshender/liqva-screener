#### DEV-08 — Dataset-to-screen vertical slice, 26.11.2026

Branch `feat/dev-08-historical-lab`, parent DEV-07 `6d50d96`. Implementation SHA `2152fc5` (`2152fc5956be5085d78ff0b65843e60158787f09`). Локальний self-review; remote/PR/merge відсутні. Після цієї задачі STOP для незалежного Technical Review.

#### Реалізація

Data: registered source preview (market/feed/date/schema/hash/qualification), actual import, progress/cancel/retry, committed dataset selection і sanitized diagnostics. Local bootstrap fragment стирається перед fetch; CSRF зберігається лише в пам’яті, session HttpOnly. Після reload cookie відновлює доступ, після очищення cookie UI пояснює новий launcher bootstrap. Одноразовий token exchange серіалізований навіть за concurrent requests.

Lab: рівноправні standalone Spot/Perpetual, raw/agg/profile/precision/revision/config/qualification та actual observed_at, окремі OHLC/Volume/Delta/CVD panes, exact details і bounded keyboard-accessible table. UTC selection canonical, Kyiv тільки display. Shared cursor, явний pan/zoom toggle, resize/stacked <1100px. Query/series/TF у URL, reload зберігає range. Response generation identity + abort не дають старій відповіді або chart range підмінити новий query. Missing/unknown/excluded/covered zero/loading/failed/empty відмінні.

Backend `/pairs`: independent source/revision pins, shared union eligibility mask, CVD recalculation з prefix до viewport, opposite_delta true/false/null. Pair responses містять обидві revisions/config hashes/mask version; standalone ніколи не змінюються. Current configs UTC-day built-in; custom config IDs до DEV-09 unsupported. Shared30s request budget на обидві native reads, cancellation не звільняє slot перед close.

Chart adapter зберігає exact strings, Number лише на plotting boundary. Distinct adjacent exact values, що collapse в Number, або >64 CVD segments дають explicit numeric-table fallback. CVD physically окремі LineSeries для кожного segment; unknown/excluded мають hatched overlays і текст. Lightweight Charts exact5.3.0 + lock/inventory/LICENSE/NOTICE/TradingView attribution. Декоративний дизайн не фіналізувався; Penpot лишається окремою роботою.

#### Tests та self-review

`.venv\Scripts\python scripts/check.py --receipt documents/07-Implementation/dev-08-checks.json`:

- **53 pytest**, pip check, Ruff lint/format, strict mypy PASS.
- **16 Vitest**, TypeScript strict + Vite production build PASS.
- **4 Playwright E2E** PASS: actual browser bootstrap/import/API/screen, one market empty, tri-state pair, exact values, gaps, UI TF validation, shared UTC/Kyiv, paired/standalone independence, busy429/revision410 одного ринку, stale response reorder, reload range/session і cleared-cookie recovery.
- Chart smoke: 2×1440 slots на1280/1600 CSS px × DPR1/2; resize, pan, zoom, sync on/off, shared range assertion, 3 physical CVD segments; також stacked1000px. [Measured receipt](dev-08/chart-smoke.json). Це functional smoke, не p95/PC qualification DEV-17A.
- Backend pair tests: golden true/zero/null, wrong identity/range/config, viewport-prefix equality, accepted16.11 Perp mask із незміненим standalone Spot, synthetic unknown/excluded reset.

[Commands/stdout](dev-08-checks.json), [actual OpenAPI](dev-08-openapi.json), [actual pair JSON](dev-08-pairs.json). [Catalogue](dev-08/data-catalogue.png), [one market](dev-08/one-market.png), [paired](dev-08/paired-lab.png), [1280 DPR1](dev-08/chart-1280-dpr1.png), [1600 DPR2](dev-08/chart-1600-dpr2.png), [stacked](dev-08/stacked-1000.png). Representative screenshots переглянуті візуально; матриця viewports/DPR додатково перевірена E2E.

Self-review: AC, exact numeric/namespace/quality/prefix/mask semantics, strict HTTP/client validation, source containment, bounded rendering/query, query-generation race, native lifecycle, local token/session handling, licence provenance. Під час visual QA виправлено стиснуті lower panes, overlay stacking та reuse старого15-slot logical range після1440-slot query. Curated staging і [Git hygiene PASS](dev-08-git-hygiene.json): 104 portable links,16 ignore probes, no forbidden index/history/runtime/research/secret paths; великі blobs відсутні. Два історичні DEV-01 installer logs не переписувалися.

#### Відомі межі

Лише M1 historical research. E1/config events, interval/zone/bins, journal/export, backup/restore/retention і live не реалізовані цим slice. Full-day raw/Kline reconciliation, native RSS/throughput, p95 targets, physical disk/power-loss durability, restore та PO utility/release gates відкриті. Conservative disk admission може відхиляти великі archives. Process-exit fault injection не доводить physical power-loss durability. Power outage під час сесії не втратила commits; `git fsck --no-reflogs` не знайшов corrupt objects, збережені DEV-08 edits перевірені повторно.

Starlette testclient/httpx deprecation warning та npm NO_COLOR warning не блокують PASS; dependency downgrade не робився. Session launcher мінімальний; production operations — DEV-13. Наступна дія — незалежний Technical Review; DEV-06/09 чи реорганізацію матеріалів не починати автоматично.
