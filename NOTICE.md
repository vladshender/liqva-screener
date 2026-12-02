#### Сторонні залежності

Liqva Screener використовує Python/FastAPI/Pydantic/Starlette/Uvicorn/DuckDB та React/TypeScript/Vite. Точні встановлені версії, ліцензійні metadata й шляхи до збережених текстів: [inventory](documents/07-Implementation/license-inventory.json). Тексти LICENSE/NOTICE встановлених пакетів збережені в `documents/07-Implementation/licenses/`; скрипт `scripts/notices.py` відновлює inventory із locked environment. Npm optional packages для інших платформ є в lock inventory, але їхні тексти слід додати при розповсюдженні відповідного platform build.

Зберігати copyright, license та NOTICE тексти при розповсюдженні залежностей. MIT/BSD/ISC потребують збереження відповідних повідомлень; Apache-2.0 також LICENSE/NOTICE і відміток змін; MPL-2.0 certifi має file-level source obligations. Інвентар включає development tools; він не є blanket дозволом на будь-яке використання даних.

DEV-08 використовує exact pinned Lightweight Charts 5.3.0 (Apache-2.0) і fancy-canvas 2.1.0 (MIT). License/NOTICE збережені в inventory; upstream tag sources і SHA256 — [receipt](documents/07-Implementation/dev-08-license-sources.json). UI містить атрибуцію, logo та TradingView link. TradingView Lightweight Charts™ — Copyright (с) 2025 TradingView, Inc. <https://www.tradingview.com/>. Власну open-source ліцензію проєкту PO не обирав; локальна реалізація не надає дозволу на публікацію або relicensing.

PR08A: tzdata2025.2 (IANA2025b), Apache-2.0 та bundled IANA notices: [inventory](documents/07-Implementation/license-inventory.json). Packaged rules використовуються явно для однакового Windows/Linux session conversion; system timezone settings не змінюються.
