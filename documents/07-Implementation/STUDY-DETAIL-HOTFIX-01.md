#### STUDY-DETAIL-HOTFIX-01 · збережені результати Study

База `8c6eeac`. Код і тести `a3e16e81d1d960d987eafdd24fef904329557106`.
Гілка `fix/study-detail-fx-evidence`, R1.

Після PR #56 API detail повертає `fx_evidence` у кожній відповіді.
Строгий `shape` відхиляв цей ключ і блокував відкриття збережених
результатів. Парсер тепер вимагає `fx_evidence: null` для crypto та
synthetic. Фікстури detail і Playwright-моки відтворюють цей контракт.
Підтримка FX detail належить L1.

##### Перевірки

- `npm test` — 265 пройшли, з них один новий. Регресійний тест
  відтворив `invalid_response` на базі й перевірив прийняття `null`
  та відмову для відсутнього ключа й об’єкта.
- `npm run build` пройшла. Playwright
  `research.spec.ts` і `study-jobs.spec.ts` — 25 пройшли.
  `study-native-pilot.spec.ts` — один skip, оскільки цей сценарій
  потребує збереженого BTCUSDT pilot, а перевірка використовувала
  синтетичні дані. Окремий offline sync сценарій harness пройшов.
- По одному запиту через TestClient на синтетичній установці.
  Crypto preflight повернув HTTP 200 з додатковими `message` і
  `fx_evidence`, які строгий `parseStreamedPreflight` відхиляє.
  У перевіреній відповіді statistics ключі верхнього рівня і
  `record` збіглися з парсером. Розбіжність preflight зафіксовано
  окремо від хотфіксу detail.

Required CI запускається при відкритті PR. Статус одного запиту
після публікації фіксується при передачі. Далі — R1 review.
