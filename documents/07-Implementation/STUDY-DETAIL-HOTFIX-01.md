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

##### R1 · crypto preflight

Код `c55cf7f53b86b5190524cdfac1edbcfb6dc677c5` у тому самому PR #60. Обидві форми crypto preflight
вимагають `message: null` і `fx_evidence: null`. Регресійні тести
покривають прийняття `null` і відхилення відсутнього або ненульового
поля. Захоплені відповіді та e2e-моки оновлено.

Один прохід TestClient із синтетичним native FX запуском підтвердив
склад ключів `POST /jobs` (202), `GET /jobs/{id}` (200) та
`GET /history` (200), включно з `Run.summary`. Відповідь 409
`idempotency_conflict` містить `code`, `message`, `details` і
`request_id`. Спільний HTTP-клієнт читає `error.code`, а
`message` є текстом. Інших розбіжностей із полем, яке завжди
дорівнює `null`, у перевірених відповідях не виявлено.

Пройшли 267 Vitest, 25 Playwright у `research.spec.ts` і
`study-jobs.spec.ts` та збірка. Offline sync сценарій harness також
пройшов. Наступний крок — R1 delta review.
