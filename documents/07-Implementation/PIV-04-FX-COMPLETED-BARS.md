#### PIV-04 · Завершені свічки FX · receipt

##### FX-BARS-F01 / P2 · 16.12.2026

PR #39, reviewed HEAD `2275ed5`. **NEEDS FIX до незалежного focused re-review.**
RED на тому самому звичайному pinned BI5 ref: без декларації бар мав
`unknown` і порожні OHLC. Передання `FXFixtureQuality` змінило статус на
`complete` і заповнило OHLC. Тест впав на порівнянні цих двох результатів.
GREEN: публічний `iter_bars` відхиляє `fixture_quality` з `TypeError`.
Звичайний виклик повертає `unknown` з порожніми OHLC і кількістю котирувань.
Оракули Bid/Ask/Mid викликають спільне ядро агрегації з тестовою політикою
через окремий helper у тестах. Чинна BI5 схема, календар і математичні правила збережені.

На ізольованому worktree і pinned Python 3.13.17 regression дав **1 failed → 1 passed**.
Цільовий набір дав **123 passed, 1 skipped**, з них 19 перевірок свічок.
Існуючий hardlink-кейс пропущено через sandbox WinError 5, окремо поза sandbox
він дав **1 passed**. Ruff check/format 112 файлів, mypy 50 модулів,
офлайн-приклад `unknown / declared_closed` і `git diff --check` пройшли.
Новий HEAD та одноразовий стан required Windows/Linux CI наведено в PR і research checkpoint.

```powershell
$fxPython = '../../../../pr08a/.venv/Scripts/python.exe'
& $fxPython -m pytest -q tests/integration/test_sdk_fx_bars.py::test_native_bi5_ref_cannot_take_fixture_coverage --basetemp=../../../tmp/fx-bars-f01-green --tb=short
& $fxPython -m pytest -q -rs tests/integration/test_sdk_fx_bars.py tests/integration/test_sdk_fx.py tests/unit/test_fx_calendar.py tests/unit/test_fx.py --basetemp=../../../tmp/fx-bars-f01-final --tb=short
& $fxPython -m pytest -q -rs tests/unit/test_fx.py::test_hardlink_rejected --basetemp=../../../tmp/fx-bars-f01-hardlink --tb=short
```

**STOP для focused R2 re-review FX-BARS-F01 перед merge.** Нижче збережено
початковий receipt для reviewed HEAD. Команди статичних перевірок і прикладу
ті самі. Реальний BI5 FX-Q4 BLOCKED.

##### Початкова доставка · 15.12.2026

База `origin/main=e4fe1e09f180a557b0b7e878d58c6f38bdd36f9f`, merge PR #38.
Гілка `feat/piv-04-fx-completed-bars` в окремому worktree. Точний candidate
SHA та одноразовий стан required Windows/Linux CI наведено в PR і research checkpoint.

##### Реалізація й перевірки

- Read-only pinned шлях BI5 → ingest → frozen FX ref → reader → Bid/Ask/Mid OHLC.
  [Контракт SDK](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#piv-04--завершені-свічки-fx-v1).
- Незалежні очікувані значення EURUSD і USDJPY перевіряють half-tick, відмінність Mid extrema
  від середніх Bid/Ask extrema, однакові timestamps на межі фрагментів, межі 1/5/15 хв,
  close+lag, майбутній суфікс, різні розміри пакетів і точність за зміненої ambient
  Decimal precision. Окремі випадки перевіряють quarantine/untimed, gap, unknown,
  exclusion, раннє календарне закриття, конфлікт, обрив та пошкодження потоку.
- **122 passed, 1 skipped** у targeted запуску, з них 18 нових параметризованих
  перевірок свічок. Sandbox повернув WinError 5 під час створення контрольного
  hardlink. Той самий кейс поза sandbox дав **1 passed**. Перед фінальним прогоном
  виправлено шлях pytest basetemp. Ранні setup errors були від відсутньої батьківської
  директорії. Пінований runtime — Python 3.13.17, DuckDB 1.4.5, tzdata 2025.2.
- Ruff check і format **112 файлів**, mypy **50 модулів**, синтетичний
  `sdk_fx_example.py` і `git diff --check` пройшли.

З worktree `app/tmp/worktrees/fx-completed-bars`:

```powershell
$fxPython = '../../../../pr08a/.venv/Scripts/python.exe'
$fxRuff = '../../../.venv/Scripts/ruff.exe'
& $fxPython -m pytest -q -rs tests/integration/test_sdk_fx_bars.py tests/integration/test_sdk_fx.py tests/unit/test_fx_calendar.py tests/unit/test_fx.py --basetemp=../../../tmp/fx-bars-final --tb=short
& $fxPython -m pytest -q -rs tests/unit/test_fx.py::test_hardlink_rejected --basetemp=../../../tmp/fx-bars-hardlink --tb=short
& $fxRuff check backend scripts tests
& $fxRuff format --check backend scripts tests
& $fxPython -m mypy backend
& $fxPython scripts/sdk_fx_example.py
git diff --check
```

##### Передача

**STOP для незалежного focused R2 до merge.** Перевірити математику, UTC
межі, збереження порядку, відмову при поверненні в оброблений слот,
класифікацію календаря та вивільнення reader. Точні
OHLC кваліфіковані на явно задекларованих синтетичних вікнах. FX-Q2
PARTIAL і реальний BI5 FX-Q4 BLOCKED. Для EURUSD Event Study окремо потрібні
оригінальний BI5 зі звіркою з pinned reader і доказ придатного покриття сесії.
