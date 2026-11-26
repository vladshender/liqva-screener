#### Archive traceability — app current / research historical

`app/documents` — єдина authoritative current version PRD/Scope/Architecture/Data/API/Indicators/UX/Testing/Operations/Backlog/control та implementation receipts. Попередній documents tree збережений без змін у sibling `research/documents`; усі назви Current/Approved/Checkpoint там означають frozen snapshot до міграції. Це не друга актуальна версія.

#### Mapping старих paths

| Старий container-relative path | Нове розміщення |
|---|---|
| `documents/...` research/history/evidence | `../research/documents/...` від app root |
| `documents/...` current product contract/receipt | `documents/...` у app; archive copy є frozen |
| `backups/...` | `../research/backups/legacy/...` |
| `imports/...` | `../research/imports/...` |
| `.codex/config.toml` | `../research/.codex/config.toml`; оригінал у backup, stale additional root прибрано |
| `tmp/...` | `../research/scratch/...` |
| `.venv`, `.venv-fresh` | `../research/toolchains/old-root/`; робоче `.venv` відтворене в app |
| `.git`, code/tests/scripts/locks/data/browser cache | перенесено в app зі збереженням Git identity та runtime bytes |

#### Опційні архівні докази

- [R1–R8](../../research/documents/01-Research/Phase-1/R1-R8/R8%20-%20Product%20Prioritization%20and%20MVP%20Recommendations.md).
- [Прийнята маска й working model](../../research/documents/01-Research/Phase-2/P2-W2/P2-W2_Accepted_Exclusion_and_Working_Model_2026-11-25.md).
- [Qualification cards](../../research/documents/01-Research/Phase-2/P2-W2/CURRENT_DATA_QUALIFICATION_CARDS.md).
- [Pre-development audit](../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT.md).
- [Technology research](../../research/documents/04-Architecture/TECHNOLOGY_RESEARCH.md).
- Повний SHA inventory, backup verification, restored Git bundle і relocation map — локально `../research/backups/workspace-separation-20261126/`, `../research/operations/move-plan.json`. [Деталі міграції](REPOSITORY_MIGRATION_REPORT.md).

Research relative layout збережено: скрипти, які читають `documents/...` від CWD, запускаються з research. Абсолютні paths у старих JSON/logs/receipts не переписуються, бо це provenance. Mapping застосовується до їхнього читання, не змінює старих hashes. Новий output має новий receipt.

#### Незалежність продуктового checkout

Стандартні pytest/build/Vitest/Playwright використовують лише committed tiny synthetic `tests/golden/v1` та generated isolated inbox. Real-source `scripts/qualify_parser.py` — опційний operator tool із mandatory `--research-root`, не dependency CI. Browser cache/dependencies інсталюються з app lockfiles. Test receipts за замовчуванням пишуться в ignored `tmp/` і `frontend/test-results`, не переписують історичні DEV receipts.

Markdown links до sibling research є явно опційними: локальний migration audit перевіряє їхню наявність; standalone checkout може не мати sibling archive. Внутрішні app links завжди мають вести до committed files. Жоден archived dataset, backup, local config чи secret не входить у app Git.
