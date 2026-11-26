#### M1 Technical Review Remediation — 26.11.2026

Локальний issue **M1-TR-REMEDIATION**. Пряма авторизація PO: виправлення F1–F8 реалізованого M1, без нових features; порядок F1/F2 → F4/F5 → F6 → F3/F7/F8. Baseline `087b06771746d284c1b5a111bc86bebdb1f98ff0`, Git root `D:/projects/liqva screener/app`, початковий branch `chore/workspace-separation`, чисте working tree, remotes відсутні. Branch **`fix/m1-review-remediation`**, implementation commit **`228f198816387c06a1c3b7875f747c6e03142ca0`**. Цей receipt/control/evidence фіксуються наступним локальним commit; його SHA — `git log -1 --grep='record M1 remediation'`.

Review input прочитаний read-only: sibling `research/operations/INDEPENDENT_TECHNICAL_REVIEW_M1_2026-11-26.md`; стандартні тести його не читають. Review report/originals/datasets/backups не змінювалися. Попередні receipts залишені історією. Remote/PR/push/merge, market API, Penpot і DEV-06/09+ не виконувалися.

##### Findings → зміна → evidence

| Finding | Стан | Зміна та regression evidence |
|---|---|---|
| F1 | fixed local | Disk-backed semantic anti-join у кожному раніше verified complete interval до publication. Дві дати, shortened replacement → facts_regression, snapshot/old facts/інша дата незмінні; valid extension проходить. Faults native/before rename/after rename/before commit і cancel не публікують partial result. `test_replacement_preserves_verified_facts_and_other_date`; inherited conflict/atomic/100k tests теж PASS. |
| F2 | fixed local | Query mask також для missing partitions, усі TF; excluded priority, одночасні unknown/excluded, null metrics і paired Spot union; standalone Spot незалежний. `test_missing_partition_preserves_known_exclusion[60/300/900]` з exact half-open boundaries та іншою датою; inherited segment/prefix regressions PASS. |
| F3 | fixed local | Збережені hash reconciliation, explicit410 та no fallback. UI/README/Operations описують новий isolated store, повторний import у unavailable store не є recovery; retry-button для цього job прибрано. `test_unavailable_store_requires_isolated_reimport`, Vitest guidance, Playwright alert/no retry; [screenshot](m1-remediation/unavailable-recovery-guidance.png). Synthetic corruption confined to test store; старі artifact bytes після drill збережені. |
| F4 | fixed local | Явний signed DECIMAL(38,8) CVD output; exact context100 окремо. Import validates trades/products/materialized bars, read validates actual cumulative prefix/anchor/shared mask. Overflow →422 numeric_out_of_domain, не internal500 і не missing quality. Дві buy trades qty6e29/price1e-8 у різних15m buckets: standalone/pair/full+viewport prefix/manual service anchor та HTTP tests PASS. `test_cvd_output_domain_prefix_anchor_and_pairs`, `test_numeric_api_error_is_422_not_missing_data`. |
| F5 | fixed local | Один heavy slot для pin/read/read/shared-mask/CVD/cleanup, без nested acquire. Shared QueryControl/deadline; pair читає raw bars без standalone CVD до union mask. `test_pair_owns_slot_until_worker_exit[success/exception/cancel/deadline]` і `test_pair_http_lifecycle_retains_slot[disconnect/http_cancel]`; capacity_busy та доступність lightweight metadata PASS. |
| F6 | fixed local | JSON до256KiB до loads, registry≤100, spans≤1440 до Span. ZIP handle≤2GiB, bounded tail/end+central-entry preflight до ZipFile у catalogue/parser/worker; directory≤64KiB/one entry. Tiny adversarial constructor spies, count/size/directory guards і fixed ZIP64 positive case PASS. `test_json_bounds_and_span_limit_before_derivation`, `test_zip_preflight_precedes_constructor_in_parser_and_worker`, `test_zip_directory_bound_and_zip64`; inherited CRC/line/expanded/path guards PASS. RSS не вимірювався. |
| F7 | fixed local | Усі OHLC пари, включно open/close; exact equal values з різним trailing-zero formatting допустимі. Review collision → existing exact-table fallback, DTO незмінні. Vitest `M1 review regressions`, actual Playwright fallback/no chart/exact value; [screenshot](m1-remediation/precision-fallback.png). |
| F8 | fixed local | Handoff Economics/Rights і Decision Register посилаються на curated documents. Підтримуваний development — Vite build + backend static8765; dev proxy/HMR не налаштований, --dev лише Origin allowlist. Нового proxy/послаблень security немає. Default security test тепер відхиляє5173; actual built-UI bootstrap/session/import/read та hostile Host/Origin/CSRF tests PASS. |

Backend regression file: `tests/integration/test_m1_remediation.py` (16 cases). Frontend: `frontend/src/api/client.test.ts`, `frontend/e2e/lab.spec.ts`; F8 security: `tests/integration/test_api.py`. Data/API/Operations contracts і README оновлені у implementation commit.

##### Фактична валідація та ізоляція

Один фінальний full `scripts/check.py` виконано **у standalone source export**, щоб не дублювати той самий pipeline в app. [Повний machine receipt](m1-remediation/checks.json), [export manifest](m1-remediation/export-manifest.json), [source match](m1-remediation/source-match.json). Source отриманий `git archive 087b067` + explicit overlay авторизованих змінених файлів і нового regression file; 257 files.207 byte-identical із workspace,50 відрізняються лише Git archive CRLF/LF normalization; інших відмінностей немає. Executable code відповідає implementation commit228f198.

| Місце / команда | Фактичний результат |
|---|---|
| App: `.venv/Scripts/python.exe -m pytest tests/integration/test_m1_remediation.py -q` | 16 PASS; попередні точкові запуски застосовувалися під час виправлень, не замінюють фінальний full |
| App: `npm.cmd --prefix frontend test`, Ruff/format/mypy/build | 18 Vitest PASS; lint/format/type/build PASS перед export |
| Export: `../venv/Scripts/python.exe scripts/check.py --receipt ../checks.json` | PASS: pip check; Ruff; format32 files; strict mypy15 files; **69 pytest (35.30s),18 Vitest,4 Playwright (16.1s)**; frontend tsc/Vite build |
| Export actual loopback | Health + built UI PASS; bootstrap/import/pairs/read/reload/error/security flows PASS; owned child stopped/reaped |
| Export visual evidence | F3/F7 screenshots оглянуто; читабельний guidance й точні різні OHLC значення у fallback. Inherited2×1440 viewport/DPR smoke PASS; [measurements](m1-remediation/chart-smoke.json), не performance qualification |
| App Git hygiene / self-review | Curated dry-run/staging, diff --check, code/AC/numeric/atomic/security/provenance review PASS; фінальний index/history/link audit — [receipt](m1-remediation/git-hygiene.json) |

Export root `app/tmp/m1-remediation-20261126/source`; його sibling research відсутній. Окремі копії `.venv`, node_modules, Chromium cache; нові залежності не встановлювалися. Runtime root `../runtime`, TEMP/TMP `../temp`, browser cache `../cache/ms-playwright`, npm cache `../cache/npm`, E2E output `../evidence`, backend import path фактично `source/backend/liqva`; DuckDB із copied venv. Pytest/mypy/Ruff/Vite outputs усередині export, не робочого runtime. Full app pipeline вдруге не запускався. Після checks додаються лише control/receipt/evidence документи.

Проміжну помилку кодування PowerShell/Python виправлено до фінального export; усі змінені text files strict UTF-8, без replacement chars/question-mark runs. У фінальному pytest один inherited Starlette/httpx deprecation warning; lock/dependencies не змінювалися. Playwright NO_COLOR warning не впливав на результат.

##### Межі та наступна дія

CVD out-of-domain запит повертає typed error навіть якщо окремі bars валідні; output domain не розширено й не округлюється. Current pair anchor лише UTC-day; standalone service manual anchor тестований. F3 isolated reimport не відновлює старі revisions/jobs/history; full backup/restore — DEV-13. ZIP adapter тепер явно single-disk, fixed ZIP64 end, no prepended/trailing data; extensible ZIP64 end records unsupported. Metadata bounds не є виміряною RSS гарантією.

Fresh lock install/remote CI, full-day reconciliation/throughput/RSS/p95, power loss/physical failure, full product restore, rights/live reliability та PO utility/release gates цим task не закриті. Git hygiene має high-confidence secret patterns, не універсальну гарантію; історичні installer logs не переписувалися. Самостійний code/visual review не замінює independent review.

**Готово до focused independent re-review F1–F8 на228f198 + receipt commit. STOP.** Не починати DEV-06/09+ автоматично; нові features, publication/remote/push/merge потребують окремої авторизації.
