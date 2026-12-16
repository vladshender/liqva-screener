#### NATIVE-INSPECTOR-01B · передача на незалежний review і приймання PO · 16.12.2026

Гілка `feat/native-inspector-01b` від `origin/main=d9f1a77` після merge PR #40.
Перевірений frontend і тести `bfa50ed3d1be028b3bedcde1510f779907ed7db2`.
Data Hub відкриває точну серію/ревізію або pin в окремому режимі Market
Inspector. Посилання зберігає UTC-вікно і TF. Нативний режим скасовує
запити legacy. Після повернення відновлюються налаштування порівняння,
синхронізації та відображення київського часу. Якість, розриви CVD і
точні поля читаються з [контракту 01A](../04-Architecture/API_SPECIFICATION.md#native-inspector-01a--нативні-завершені-свічки-crypto).

##### Перевірки

- `npm.cmd --prefix frontend test -- src/api/nativeBars.test.ts src/api/native.test.ts src/api/client.test.ts src/api/v2.test.ts src/app/navigation.test.ts src/features/markets src/features/import/NativeData.test.ts` — 113 passed, зокрема 30 нових кейсів. Перевірено pinned binding, cutoff, null/zero, сегменти, 1970–2100 UTC, URL, abort та Retry-After.
- Playwright `native-inspector.spec.ts native.spec.ts lab.spec.ts` через
  локальний loopback harness — 12 passed. Три нові сценарії на захоплених
  HTTP-відповідях синтетичного Store пройшли разом із регресіями legacy та
  метаданих. Покрито pin, втрату/зміну ревізії або діапазону, reload і
  історію, точне копіювання, курсор, resize, pan/zoom та busy retry.
- `npm.cmd --prefix frontend run build` пройшов TypeScript і Vite.
  Vite повідомив про JS chunk понад 500 kB. `git diff --check` і
  `scripts/repository_hygiene.py --check` пройшли.

##### Скриншоти для PO

Ізольована копія збереженого pilot Store, справжній accepted API 01A.
BTCUSDT Spot `45a6f41b-044e-4c4c-9141-1f9d5582ecc8`, 21.07.2018
00:00–00:30 UTC. Відображено 30/30 перевірених свічок. Перше значення
close `7331.51000000`; копіювання вибраного слота збіглося з API.
Видимий UTC-діапазон збережено під час resize. Байти вихідного Store
звірено до та після. [1440 px](native-inspector-01b/pilot-1440.png) ·
[1024 px](native-inspector-01b/pilot-1024.png)

**STOP для focused independent R2/R1 review і PO visual acceptance.**
Точний delivery HEAD і одноразовий стан required Windows/Linux CI
наведено в передачі PR. Загальна кваліфікація джерел/покриття, PIT і FX
лишається відкритою.
