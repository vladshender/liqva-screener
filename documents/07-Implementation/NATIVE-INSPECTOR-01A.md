#### NATIVE-INSPECTOR-01A · передача на focused independent R2 · 16.12.2026

Гілка `feat/native-inspector-01a` від `origin/main=0e1a3f3` після merge PR #39.
Код і тести `8c19c6b35d2ebc08d2729986e751631cdfbc72e2`. Окремий PR до
`main` містить [HTTP-контракт](../04-Architecture/API_SPECIFICATION.md#native-inspector-01a--нативні-завершені-свічки-crypto).
Точний delivery HEAD і одноразовий знімок Windows/Linux CI наведено під час передачі PR.

GET читає задану immutable crypto-ревізію з наявного native root.
Якір CVD — перша повна свічка вікна, без warmup. SDK зберігає точні значення,
null, сегменти й докази покриття. Відповідь видається після вичерпання
потоку та native close. Локальні тести перевірили розрив з’єднання до й
під час native close, повторне читання після cleanup та зайняті блокування.

##### Перевірки

- `python -m pytest -q -rs` для `test_native_bars_api.py`, `test_native_metadata.py`,
  `test_api_v2.py`, `test_api.py`, `test_api_lifecycle.py`, `test_sdk_bars.py`
  і `test_qualified_prefix.py` — 69 passed, 3 skips у Windows sandbox.
  У 69 пройдених входять 12 нових HTTP-кейсів. Окремий запуск трьох
  штатних hardlink-кейсів поза обмеженням sandbox — 3 passed.
- Одна звірка BTCUSDT Spot 2018-07-21 00:00–00:03 UTC на ізольованій копії
  збереженого `pilot-01/run-002/native`. API і прямий SDK повернули ідентичні
  3 eligible свічки, admission і SHA маніфесту. Байти оригінального Store
  звірено до й після. Локальний helper `tmp/native-inspector-01a/compare_pilot.py`.
- `ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
  `mypy backend`, `git diff --check` і `scripts/repository_hygiene.py --check` —
  PASS. Для mypy використано вже закріплений `tzdata==2025.2` у тимчасовому
  каталозі, бо він був відсутній у локальному venv.

##### Межі та наступний крок

Pilot підтверджує три свічки одного прийнятого об’єкта. Загальні source,
coverage, PIT і FX gates лишаються відкритими. **STOP для focused independent
R2 review** exact revision, scan bounds, CVD, quality provenance і lifetime.
01B очікує приймання API та окремого launch.
