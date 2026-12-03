#### PIV-05 / PR10A — Research history та exact results

03.12.2026 · **candidate; STOP focused R1 UI/state/DTO review + PO visual acceptance**.
Branch `feat/piv-05-pr10a-research-history`, worktree `pr10a`.
Base fetched `origin/main=d8d442200bfa08d036a291644166c3b82bdcdbc6` після merged PR #29;
прямий launch підтверджує accepted `cd04429` / CI47117869834 SUCCESS та independent closure.
Code/tests/screenshots: `e9a025c5d38b8c323941b7a48ae161f70fa98d4f`.
Final delivery HEAD і PR — у PR metadata. Original `app` dirty screenshot і concurrent worktrees збережені.

##### Поставлено

- Strict GET availability/history/show через shared session/envelope/error/AbortSignal, actual wire schema,
  bounded arrays/strings/enums/numerics та record↔manifest↔output identity. Summary counters у backend wire —
  bounded JSON integers; після strict validation UI отримує exact strings. UTC μs/ціни/ratios не округлюються.
- Research sidebar/header/heading, UUID deep link, reload/back/forward, copy link та actual parent link.
  History — UUID ascending keyset, 25/page, explicit refresh, без total/newest-first/eager detail reads.
- Saved protocol/revision/TF/range/horizons/fixed controls/basis/overlap, backend mean/denominators,
  event/control cohorts, censored/excluded/overlap subsets і reasons. Zero та null різні.
  Outcomes 20/page; input refs лише після expansion, 10/page. Source/physical paths не рендеряться.
- Loading/empty/unknown/unconfigured/invalid/missing/corrupt/session states, abort + stale completion guards.
  401 locks session та unmounts pending reads. Data import owner/polling і mounted Inspector збережені.

##### Actual checks

Команди з `pr10a`; frontend команди з `pr10a/frontend`. Pinned existing Python/node_modules/browser cache
reused; isolated temporary owner/inbox roots, без PO Store чи production research launches.

| Check | Результат |
|---|---|
| `PYTHONPATH=backend python scripts/research_ui_fixture.py` | actual secured HTTP capture empty/history/parent/child після isolated `example_result` persistence; fixture tests-only |
| `npm test -- src/api/research.test.ts src/app/navigation.test.ts` | final **45 PASS**: actual fixture, zero/null, malformed/oversize/numeric/identity, keyset/null cursor, invalid URL, abort/stale |
| Earlier combined native/v2/sync/research/navigation Vitest | **125 PASS** на попередньому parser test set; 84 unchanged native/v2/sync cases не дублювались після research-only additions |
| `npm run build` | final TypeScript/Vite **PASS**; nonblocking bundle-size advisory ~510 kB, без нових dependencies |
| `python tmp/browser_acceptance.py research.spec.ts` | final **4 PASS**: mocked HTTP from actual capture, copy/parent/direct/reload/history, pagination/257 refs cap, stale/errors/session, keyboard, responsive/DPR2/reduced motion |
| Same disposable server harness, `research.spec.ts lab.spec.ts` | **8 existing Lab/Data regressions PASS**; new Research transitions preserve mounted chart/range/cursor/selection, no extra bars reads, active import remains owned. Research test locator/mock setup failures fixed; final4 PASS above |
| `python -m ruff check scripts/research_ui_fixture.py`; `ruff format --check` | **PASS** |
| `git diff --check` | **PASS** |

`tmp/browser_acceptance.py` — ignored local harness: existing `provision`/`provision_chart`, own loopback child,
readiness probe, targeted Playwright invocation, EOF shutdown + wait, scratch cleanup. CI uses unchanged
`scripts/smoke.py --browser` for the checked-in specs. Full local Python/CI runner не дублювався.

##### Screenshots / design differences

Reference: versioned Paper v1.1 package `research/eventResults/eventDetails/lineage`, states та responsive sheets;
existing Paper tokens/components/system-font fallback reused. No new Penpot edits.

- [Saved result 1440](PR10A-evidence/research-result-1440.png), [1280](PR10A-evidence/research-result-1280.png),
  [1024 stacked](PR10A-evidence/research-result-1024.png), [1280 DPR2](PR10A-evidence/research-result-1280-dpr2.png).
- [Empty / unconfigured](PR10A-evidence/research-empty-1440.png), [missing](PR10A-evidence/research-error-not_found.png),
  [corrupt/unavailable](PR10A-evidence/research-error-study_unavailable.png), [invalid response](PR10A-evidence/research-error-invalid.png).

Це actual browser screenshots **test-only synthetic capture / mock HTTP**, не real-source qualification.
No page horizontal overflow у golden widths; exact long values wrap або лишаються у scrollable tables.
Макетні Create/Run/Compare/aggregate cards, histogram/median/bootstrap/CI/charts/export не перенесені:
backend цього read slice їх не повертає. Усі mean/outcomes — backend descriptive ratios, без frontend stats.
Synthetic/latest-final/not-PIT та limitations видимі; reproduction availability не оголошена підтвердженим rerun.

##### CI / handoff

Один required Windows full + Linux portable PR run на final candidate; status читається один раз після публікації.
[Candidate CI runs](https://github.com/vladshender/liqva-screener/actions?query=branch%3Afeat%2Fpiv-05-pr10a-research-history).
Pending → resumable handoff без polling/artifact downloads/hashes; actual run/source/status у PR Checks і final handoff.
Self-tests/CI не independent review PASS. Next: focused R1 UI/state/DTO review та PO visual acceptance;
рекомендація **6.1 Sol Medium / Standard**, visual review **6.1 Terra High** за потребою, без blanket R2 engine audit.

**PIV-04/PIV-05 In Progress.** PR10B setup/preflight/start/status/cancel не launched. Native quality/source,
FX/PIT/rights/resources/engine gates OPEN. Без merge/quality bridge/PO data/downloads/config/backups/deployment.
