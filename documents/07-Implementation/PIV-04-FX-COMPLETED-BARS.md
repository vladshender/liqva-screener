#### PIV-04 · Завершені свічки FX · receipt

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
