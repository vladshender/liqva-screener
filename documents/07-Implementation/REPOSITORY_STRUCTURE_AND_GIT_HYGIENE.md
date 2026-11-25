#### Repository Structure & Git Hygiene Review — PASS

Гілка `chore/repository-hygiene`, parent `b2492d2` (DEV-03). DEV-01 `e4f730d`, DEV-02 `36e3bb3`, DEV-03 `b2492d2` не перевиконувались. Qualification, dependency install, реальний archive parser/research/import не запускались повторно. Scope — структура, Git hygiene та regression після перенесення файлів. Implementation commit: `07aab41b2d5f1e8adeae13dfa15b21d146170681`; точна контрольна точка в `documents/00-Project/CHECKPOINT.md`.

#### Структура та зміни

- Python `backend/liqva/{api,domain,ingest}` — packages; `storage/services` ще не створені. Exact domain залишається без HTTP/storage dependencies.
- Unit тести в `tests/unit`, integration в `tests/integration`, synthetic fixtures в `tests/golden/v1`. Browser E2E у `frontend/e2e`; frontend health helper і unit test — `frontend/src/api`.
- `liqva.ingest` — canonical operator CLI; `liqva.catalogue` — compatibility entry point для історичних DEV-03 команд. Виправлено relative static build path після зміни package depth і шлях golden fixtures після переміщення тесту.
- Runtime в gitignored `data/`; originals `documents/01-Research`, `documents/06-Data-Evidence`, `imports`, `backups` та local `.codex` збережені на місці. Тимчасовий index export створений тільки в `tmp/`, containment перевірено, export очищено.
- Curated Git містить потрібні чинні scope/UX/formula/API/architecture/authorization/launch contracts. Primary research та історичні research receipts у Git не додавались. Вісім посилань на виключені локальні матеріали позначені plain paths «поза Git». README містить фактичну структуру; handoff/backlog узгоджені.
- `.gitattributes` фіксує LF для hashes; PNG binary. Ignore rules доповнені research/processed evidence, local config, installer logs; curated stage без `git add .`.

#### Фактичні перевірки

[Git audit JSON](repository-hygiene.json) перевіряє worktree та фактичні staged blobs, усі reachable local commits, filenames, великі blobs, high-confidence secret patterns, 16 ignore probes, portable Markdown targets, golden/license manifests і Python/npm exact lock consistency. Первинна перевірка охопила всі 4 попередні commits. Заборонених даних/секретних patterns/blobs понад 1MiB не знайдено. Remote відсутній.

[Structure checks JSON](repository-structure-checks.json): Ruff check/format, strict mypy (6 modules), три цільові regression tests (health, catalogue, golden manifest), frontend tsc/build/Vitest і actual Playwright browser smoke — PASS. Експорт саме index: 27 tests collected, усі 8 golden input/expected SHA256 збігаються, canonical/legacy CLI повертають однакові 3 synthetic sources, startup catalogue+health PASS. Експорт не залежить від workspace-only research чи runtime; нових dependencies не встановлено.

Hygiene script initial `--stdin` ignore probes на Windows додавали CR до filenames через Python text-mode pipe. Direct `git check-ignore -v` довів чинність правил; script переведений на UTF-8 byte input без CR translation. Це помилка нового audit tooling, не витік даних і не привід повторювати DEV-01–03.

#### Зайві матеріали в історії — повідомлення

У DEV-01 commit `e4f730d` були два зайві generated installer logs: `fresh-npm-install.log` і `fresh-python-install.log` під `documents/07-Implementation`. Вони прибрані **лише з поточного index**, локальні файли збережені й ignored. Вони залишаються у старій Git-історії; історію не переписано. Research datasets, backups/import ZIP, runtime, private keys та `.codex` у commits не знайдені. Notices/screenshot/structured receipts — потрібні невеликі технічні докази.

#### Межі та наступна дія

Secret scan обмежений явно названими high-confidence patterns і review складу файлів; universal detection не заявляється. Зовнішні web links і hosted/Linux CI тут не перевірялись; Starlette TestClient deprecation warning лишається відомим. Git audit PASS стосується локального index/history, не product release readiness.

Наступна ready issue — DEV-04. Цей commit завершує repository review; DEV-04 code не розпочато. Немає remote creation, PR, merge, deployment або market requests.
