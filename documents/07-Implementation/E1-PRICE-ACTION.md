#### E1 — Price Action Research

##### E1-A · Доменний детектор · 20.12.2026

База `origin/main` після PR #50 — `374a7a4c278909eb9bae19af551df4eeb01c28a8`.
Гілка `feat/e1-price-action-research`, worktree `tmp/worktrees/e1-price-action-research`
відносно основного checkout. Перевірений код і тести — `73270a9d514b3058a45d4599489ad547eae67434`.
Launch — `E1_PRICE_ACTION_MASTER_PROMPT.md`, розділ E1-A.

`strict-three-candle-fvg-v1` має окремі spec, series і config ID для bullish
та bearish. Точна зона утворюється за тінями трьох суміжних придатних свічок.
Маркер — початок C2, підтвердження — кінець C3 плюс lag. `False` описує
перевірене вікно без формації. Недоступне вікно дає `None` із причиною,
непідтверджений хвіст також має `available_at = None`. Робоче вікно має три
свічки. [Канонічні правила](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#e1-a--формування-fvg-за-трьома-свічками-v1).

##### Локальна перевірка

- Windows, Python 3.13.17, `python -m pytest -q -rs` із окремим `--basetemp`
  `tmp/e1-a-pytest-700d13b9`. Набори `tests/unit/test_{fvg,features,completed_bars,event_study,event_study_stream,study_artifact,study_statistics}.py`
  і `tests/integration/test_{sdk_features,event_study_example,streamed_study_history}.py`
  передано явним списком. **254 пройшли, 9 пропущено** за 69,73 с, зокрема
  **54 нові FVG-кейси пройшли**. Пропуски стосуються фізичних symlink,
  hardlink і junction без потрібних дозволів Windows. В одному попередньому
  прогоні pytest не зміг створити `--basetemp` без батьківського каталогу.
  Фінальний прогін використав створений каталог і новий ізольований шлях.
  Ручні оракули охоплюють обидва напрями, дотик, перекриття, один тик,
  пропуски, cutoffs біля close і close+lag, розбиття на пакети, порядок,
  скасування та чужі ідентичності. Фіксовані Swing config, protocol,
  input і result ID взято з базового коміту.
- `python -m ruff check backend scripts tests`, `python -m ruff format --check backend scripts tests`
  (128 файлів), `python -m mypy backend` (58 модулів) пройшли.
- `git diff --check` і `python scripts/repository_hygiene.py` перевірили
  підготовлені зміни. Дані тестів синтетичні й ізольовані від робочого сховища.

##### STOP · наступний launch E1-B

`StudyProtocol` і `_events` ще приймають тільки Swing. `sdk_features.py`,
job contract і worker також очікують `SwingSpec`, а artifact codec перевіряє
посилання через `left/right` і не має полів зони. У E1-B потрібні явна
диспетчеризація за типом правила, прив’язка FVG spec/direction до протоколу
й окрема перевірка сумісності legacy Swing. Для точної зони в історії
потрібне доступне pinned джерело або окреме рішення щодо формату артефакту.
Кандидат E1-A має локальні докази. Незалежний R2 review і native
end-to-end проходять у відповідних наступних етапах. PIV-04/05 In Progress.
Подальша робота лише за прямим launch, у цій самій гілці й worktree.

##### E1-B · Native streamed execution, API та історія · 20.12.2026

Старт із checkpoint E1-A `9c19bb3afc4416322aed2e41098a11470c23afa0`
в наявній гілці `feat/e1-price-action-research`. Код і тести E1-B — `9c6b53f17308f32d0df57e05cea161a76939cf0e`.
Запит FVG має явні `rule` і `direction`, окремі версії frozen job та
підготовленого входу child. Протокол зв’язує правило й напрям із
кваліфікованою ревізією. Звичайну зміну ціни обчислює чинний kernel від
дозволеного close у момент підтвердження або пізніше.
[Контракт API](../04-Architecture/API_SPECIFICATION.md#e1-b--fvg-formation-у-native-streamed-event-study).

Чинний формат артефакту містить версію правила в protocol і три
`input_refs` у FVG outcomes. Межі зони відтворюються з доступної
кваліфікованої ревізії. SQLite schema і формат артефакту збережено,
раніше записані Swing job та source bundles читаються через їхні точні
контракти. Ліміти застосовано і до FVG. Перевищення дає помилку job
без committed run. Код детектора включено в нові source bundles.

##### Перевірки E1-B

- `python -m pytest -q -rs --tb=short` для `tests/unit/test_{event_study,event_study_stream,study_artifact,study_statistics}.py`
  і `tests/integration/test_{research_streamed_api,streamed_study_history}.py`
  з явним переліком файлів — **109 пройшли, 9 пропущено** за 114,37 с.
  Пропуски стосуються дозволів Windows на фізичні symlink, hardlink і
  junction. Три нові тести перевірили
  точні outcomes, стабільні artifact ID для batch 1/2/7, версії входу,
  overlap, цензурування, змішані й невалідні запити, zero-event, ідемпотентність,
  скасування, межу anchors і Backup A. Синтетичний HTTP-тест використовує
  ізольовану копію коду й окремий тестовий trust anchor.
- `tests/integration/test_study_stream_transport.py` з
  `-k 'large_worker_matches or full_bar_count_boundary or streamed_job_mixed_backup or streamed_ledger_cross_mode or streamed_job_actual_process_exit or streamed_job_cancel_validation'`
  — **12 пройшли**, 31 поза вибіркою, за 104,53 с.
- Ruff чеки й форматування (128 файлів), mypy (58 модулів), `git diff --check`
  і `python scripts/repository_hygiene.py` пройшли.
- Реальний локальний BTCUSDT Spot, ревізія `45a6f41b-044e-4c4c-9141-1f9d5582ecc8`,
  21.07.2018 00:00–00:30 UTC, 4 262 факти та 30 свічок. Незалежний оракул
  DuckDB із Parquet та `Fraction` збігся з усіма рядками й середніми з API.
  Bullish `dd44c960-486e-44e8-be9e-9682b9e54a98` — 1 outcome,
  bearish `5fd0898c-0f11-4751-9e87-952b061a2c13` — 5, усі придатні.
  Деталі, сторінку та статистику обох FVG і попереднього Swing
  `4dd3be34-2cdb-432f-8f41-a38e5a5e5bf7` прочитано повторно після
  restart без підключення native Store. Хеші оригіналів збіглися до й після.
  Локальні докази `tmp/e1-b-pilot-a927a644-7309-4882-9f5c-4ef0efdec31f/evidence.json`,
  команда `python -B tmp/e1-b-pilot.py` з `PYTHONPATH=backend;.`.
  Фінальний прогін використовував незмінний під час запуску source і
  створений тільки у копії native lock-файл.

##### STOP · наступний launch E1-C

У E1-C підключити нову форму запиту та напрям до Research UI і відображати
маркер, підтвердження та посилання на свічки. Межі зони показувати лише
за доступної кваліфікованої ревізії. Незалежний R2 та інтегрований
Windows PR rehearsal залишаються в епіку. Новий native HTTP-тест
додає роботу до Windows профілю, тож виміряти його повний час у E1-D
перед публікацією. PIV-04/05 In Progress. Поставка E1-B локальна.
