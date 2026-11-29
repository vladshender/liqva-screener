#### CI-T01 — bounded pytest budget та timeout receipt

29.11.2026 · Branch `fix/ci-t01-check-timeouts` від actual origin/main `4e686219613101c3872061bb3cd0c9616db18c76`: PR #11 / UI-R02 focused independent PASS на `65b5d29`, merged. Code `f0712a89b6325d755cee4abc67c4764eca3e2949`. R1 tooling; один PR, targeted harness review після required CI; без merge/API-UI-01/UI-R03.

##### F-01 remediation · PR #12

Independent review: **harness PASS, overall NEEDS FIX** на `dff8c3d`. Push run46245034338 Windows browser assertion failure не був timeout: selected Spot отримав capacity_busy після empty Perpetual → immediate reload. Initial PR run SUCCESS не скасовує push failure. Saved reviewer artifacts у companion `research/operations/ci-t01-review-20261129/` лишаються незмінними.

Narrow E2E delta встановлює observable boundary: контрольовано утриманий selection bars request → release → actual200/finished → selected Spot chart/empty Perp/loading=false → diagnostics heavy_busy=false → healthy reload. URL/TF/history/cursor assertions збережені. Немає arbitrary sleeps, fake success, assertion skips або product lock changes. Trace доводить порядок для керованого сценарію; точний holder історичного failure без trace не доведений. Regression/required push+PR CI та remediation SHA — у PR delivery. NEEDS FIX зберігається до focused independent re-review; self-tests/CI його не закривають.

##### Причина зміни та межі

У UI-R01 та UI-R02 Windows pytest двічі перевищив uniform180s і `TimeoutExpired` завершив runner без `checks.json`; успішні exact-head runs тривали153.64/154.35s. Причина повільніших runs невідома; це не доказ provider outage або product defect. UI-R02 PR run46241619607: initial Windows timeout, один targeted rerun SUCCESS; Linux SUCCESS. Попередні receipts збережені у власному scope.

Лише Windows `python -m pytest` має bounded360s; усі інші commands/платформи —180s, portable command set незмінний. Runner друкує команду/budget перед запуском, додає elapsed/budget/timed_out. Timeout зберігає попередні results та partial stdout/stderr (bytes/str/None), ненульовий exit, pass=false і не запускає наступний крок. Звичайний nonzero продовжує наступні checks як раніше. `subprocess.run` зберігає direct-child timeout kill/wait; управління descendant process trees не додається. Existing receipt keys збережено.

##### Actual checks

`.venv/Scripts/python -B -m pytest -q tests/test_check_harness.py` — 6 PASS; `.venv/Scripts/python -B -m ruff check scripts/check.py tests/test_check_harness.py` та `ruff format --check` — PASS. Tests перевіряють success/звичайний failure/timeout після success із partial output і зупинкою, budget Windows/Linux та portable selection. Початковий тестовий mock взаємодіяв із Windows `platform.platform()` і отримав StopIteration; стабілізація platform у test fixture виправила test, не product code. Final local `.venv/Scripts/python -B scripts/check.py --receipt tmp/ci-t01/checks-final.json` на code f0712a8 — exit0/PASS:374pytest/5physical-symlinkSKIP,49Vitest,9Playwright, static/build/pip/child stop+reap. Pytest elapsed95.20s із budget360s; інші budgets180s. [Actual receipt](ci-t01/checks.json). Перша спроба full runner була перервана зовнішньо без receipt; відновлено один раз на незмінному коді. Required CI/final HEAD — у PR delivery; pending не є PASS.

Не змінювалися backend/UI/fixtures/oracles/workflow/dependencies. User Store, downloads і deployment не використовуються. CI success не засвідчує production performance, root cause timeout або незалежний review.

Targeted final E2E: `.venv/Scripts/python -B scripts/smoke.py --browser` — 9PASS/43.1s, actual fixture imports, loopback child stopped/reaped. [Controlled boundary trace](ci-t01/healthy-reload-boundary.json). Full local pipeline не повторюється: delta лише E2E test synchronization; required CI перевіряє full suite на delivered SHA.

Перший remediation HEAD `17e6966`: F-01 selection/history case PASS у push+PR, але push46259593192 отримав інший browser failure — healthy reload після stale-response test, line611 exact-spot absent; pytest exit0, browser8PASS/1FAIL. PR46259599481 SUCCESS не приховує цю failure. Actual failed ZIP15309538833 digest `a67cbe444168dcf7287cd51c6ce6fcd2966d4e9e6f227f759665629ea5e6b0eb` перевірено, receipt збережено у ignored `tmp/ci-t01-f01/ci/`. Додаткова narrow test delta замінює наявний sleep100ms на held-response delivered promise, чекає route handlers, loading=false і actual worker quiescence перед цим reload. No rerun failed SHA; новий code/CI після виправлення. Independent NEEDS FIX лишається до re-review.
