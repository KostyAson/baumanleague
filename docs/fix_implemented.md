# Что реализовано из плана исправлений

Состояние на 16.12.2026. Основа — [`fix_plan.md`](fix_plan.md). Формат: этап → задача → что сделано и чем проверено.

## Этап 0. Окружение и основная БД — выполнен

### 0.1 Вернуть `.env` к основной и тестовой БД — готово
- `backend/.env`: `DATABASE_URL` → `bauman_league`, `TEST_DATABASE_URL` → `bauman_league_test`.
- `JWT_SECRET` сгенерирован заново (64 байта, `secrets.token_urlsafe(64)`, 86 символов).
- Резервные копии обеих БД (`pg_dump -Fc`) сняты до любых изменений и лежат вне репозитория:
  `/home/ason/backups/bauman_league/bauman_league_2026-12-16.dump`,
  `/home/ason/backups/bauman_league/bauman_league_test_2026-12-16.dump`.
- Проверка: `alembic current` смотрит в `bauman_league`, `pytest` — в `bauman_league_test`.

### 0.2 Привести основную БД к ревизиям репозитория — готово
- Миграции `13c3801a5dcb` и кода импорта в репозитории нет (поиск по всему проекту не дал совпадений).
  В основной БД стояла именно эта неизвестная ревизия, из-за неё `alembic current/check/stamp` падали
  с «Can't locate revision identified by '13c3801a5dcb'».
- Схема основной БД на момент проверки уже совпадала с моделями (включая `match.referee_name` и индексы
  из `e9644721ea6c`), поэтому сделано `alembic stamp head`: значение `alembic_version` переписано на `e9644721ea6c`.
- Проверка: `alembic current` → `e9644721ea6c (head)`, `alembic check` → «No new upgrade operations detected».

### 0.3 Убрать `archive_player_stat` — готово
- Таблица не используется кодом (поиск по `app/`, `tests/`, `scripts/` — совпадений нет).
- Дамп таблицы до удаления: `/home/ason/backups/bauman_league/archive_player_stat_2026-12-16.dump`.
- Таблица удалена из обеих БД (`DROP TABLE archive_player_stat` в `bauman_league` и `bauman_league_test`).
- Проверка: в обеих БД 20 таблиц — все из моделей плюс `alembic_version`, таблиц вне моделей нет.

### 0.4 Очистить тестовую БД — готово
- `bauman_league_test` содержала копию импорта (19 сезонов, 2367 матчей) и стояла на ревизии `4265decb53e6`.
- Схема пересоздана: `DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION btree_gist;`,
  затем `alembic -x db_url=.../bauman_league_test upgrade head` → `e9644721ea6c (head)`.
- Проверка: `pytest` — 758 тестов, все проходят (~107 с), покрытие 98.61%; основная БД при прогоне не затрагивается.

### 0.5 Данные основной БД — по согласованию с заказчиком основная БД очищена
- План предполагал «довести данные до согласованного состояния» (закрыть 1714 активных членств сезонов 1–18,
  сделать текущим сезон «Осень 2026», рассчитать статусы турниров через `finish_tournament`).
  При проверке выяснилось, что у 5 турниров (id 8, 13, 15, 26, 37 — кубки и лиги сезонов 3, 5, 6, 10, 14)
  есть незакрытые матчи (`status = scheduled`, у части нет даты), поэтому `finish_tournament` не дал бы
  им победителя. Код импорта, из которого эти данные пришли, в репозитории отсутствует.
- Решение заказчика: данные импорта не нужны, основную БД можно очистить полностью.
- Сделано: `DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION btree_gist;`,
  затем `alembic upgrade head` → `e9644721ea6c (head)`. `alembic check` — «No new upgrade operations detected».
- Итог: основная БД пустая и чистая, на ревизии head; данные появятся при импорте архива.
  Для наполнения демо-данными есть `python -m scripts.seed` и `python -m scripts.create_admin`.
- Резервная копия прежних данных сохранена (см. 0.1), при необходимости её можно восстановить.

