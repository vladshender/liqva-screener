#### UI-1 — Penpot M1 implementation PASS local, PR/CI pending

27.11.2026 · Прямий PO launch затвердив D3.2 frames11–16/anatomy10. [Issue1](https://github.com/vladshender/liqva-screener/issues/1), branch `feat/ui-01-penpot-m1` від перевіреного `origin/main5800c61`; локальний main/refs/history збережені. [Єдиний UI-1 receipt](../07-Implementation/UI-1.md), [final checks](../07-Implementation/ui-1/checks.json):69 pytest/20 Vitest/6 actual-loopback Playwright, pip/Ruff/format/mypy/tsc/build PASS; strict/noUnused PASS. Built app1440/1280/1024 DPR1/2, exact keyboard/copy, query identity/reload, states/gaps/precision перевірено; screenshots і actual/manual межі у receipt.

Shell/Data/Lab/charts/exact integration завершена; backend/API/security/locks/fixtures не змінювалися. Curated commit/push/PR та actual GitHub Actions status фіксуються після delivery. Після цього **STOP для independent UI/code review**. Merge/public/deployment, DEV-06/09+, full-day performance/full restore/PO utility та A/B release gates не закриті. Нижчі checkpoints/receipts — історія.

#### Private GitHub setup — CI PASS, STOP

26.11.2026 · Private GitHub setup завершено: [vladshender/liqva-screener](https://github.com/vladshender/liqva-screener), visibility PRIVATE, origin `https://github.com/vladshender/liqva-screener.git`, default remote branch `main`. Code HEAD **`d9039116ef2c74a06a58ebd8a995880ff4c08721`**, [actual CI SUCCESS Windows+Linux](https://github.com/vladshender/liqva-screener/actions/runs/45865672038): Windows69pytest/18Vitest/4Playwright/actual startup+cleanup; Linux portable69pytest/18Vitest; lint/format/type/build PASS. Фінальний doc-only HEAD: `git log -1 --grep='record private GitHub'`; commit `[skip ci]` не змінює перевірений executable source/workflow/locks. Локальна гілка `chore/github-setup`; локальний main збережений наc891f479bdbe71bd9e75aca3e3802852b6f24f7c, інші refs/history збережені.

Accepted3fcf592 focused independent re-review16 PASS за повідомленням PO. Під час CI виправлені platform guards, cancellation commit-before-interrupt та harness shutdown/UTF-8/gesture ordering; [setup receipt](../07-Implementation/GITHUB-SETUP.md), обидва історичні installer logs перевірені: credentials не знайдено, history не переписано. Ручний PO smoke **відкладений**, performance/full restore/utility/release gates відкриті; це не завершений реліз Historical Trade Lab. Наступний етап **Penpot за окремим launch**, після setup **STOP**. DEV-06/09+, redesign/deployment не починати.

#### Liqva Screener — актуальний продуктовий стан

26.11.2026 · **M1 Technical Review F1–F8: fixed local, готово до focused independent re-review; STOP.** Branch `fix/m1-review-remediation`, implementation `228f198`; [receipt](../07-Implementation/M1-REVIEW-REMEDIATION.md), [checks](../07-Implementation/m1-remediation/checks.json), [checkpoint](CHECKPOINT.md), [черга](TASK_QUEUE.md).69 pytest/18 Vitest/4 actual Playwright і full Windows checks PASS у source export без research. Контрольний evidence commit: `git log -1 --grep='record M1 remediation'`. Міграція та DEV-01–05/07/08 залишаються попередніми завершеними slices; release не авторизований.

| Зріз | Стан |
|---|---|
| M0 | Exact Windows foundation і незалежні golden fixtures PASS |
| M1 | Managed import → immutable snapshot → exact bars API → functional independent Spot/Perpetual Lab та paired masks/CVD PASS |
| DEV-08 implementation | `2152fc5`; checkpoint `6bad9aa`; self-reviewed local |
| Repository migration | App/research фізично розділені; підсумкові tests/hashes/commit у migration report |
| Незалежний Technical Review | NEEDS FIX на087b067; F1–F8 remediated у228f198, focused re-review NEXT; self-review його не замінює |
| UI Design | Окремо у Penpot після review; фінального дизайну немає |
| DEV-06/09/10/12/13 | Не починалися; E1/config, zones/bins, journal/export, backup/restore/retention поза поточним M1 |
| A / B-S release | Gates OPEN: full-day performance/reconciliation, restore, utility; B-S додатково rights/live reliability |

Research archive збережений у sibling `research`; старі заголовки Current/Approved там є історичними. [Чинні рішення](../02-Decisions/CURRENT_DECISION_REGISTER.md), [Scope](../03-PRD/MVP_SCOPE.md), [archive traceability](../ARCHIVE_TRACEABILITY.md). Нових market calls, paid services, remote/push/merge/deploy немає. Private non-production research не є дозволом на trading-support/publication; mathematical PASS не доводить edge.
