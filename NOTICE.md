#### Сторонні залежності

Liqva Screener використовує Python/FastAPI/Pydantic/Starlette/Uvicorn/DuckDB та React/TypeScript/Vite. Точні встановлені версії, ліцензійні metadata й шляхи до збережених текстів: [inventory](documents/07-Implementation/license-inventory.json). Тексти LICENSE/NOTICE встановлених пакетів збережені в `documents/07-Implementation/licenses/`; скрипт `scripts/notices.py` відновлює inventory із locked environment. Npm optional packages для інших платформ є в lock inventory, але їхні тексти слід додати при розповсюдженні відповідного platform build.

Зберігати copyright, license та NOTICE тексти при розповсюдженні залежностей. MIT/BSD/ISC потребують збереження відповідних повідомлень; Apache-2.0 також LICENSE/NOTICE і відміток змін; MPL-2.0 certifi має file-level source obligations. Інвентар включає development tools; він не є blanket дозволом на будь-яке використання даних.

Lightweight Charts ще не встановлено. Перед його використанням треба додати locked license/NOTICE та потрібну атрибуцію і TradingView link за ADR-004. Власну open-source ліцензію проєкту PO не обирав; DEV-01 не надає дозволу на публікацію або relicensing.
