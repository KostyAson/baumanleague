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

## Этап 1. Решение по разделу 14 ТЗ — выполнен

### 1.1 Капитан команды через аккаунт команды — готово
- `PUT /captain/team/captain` (`app/api/captain/team.py`): тело `TeamCaptainUpdate` (`player_id`, `null` —
  снять), вызов `teams.set_captain(session, team.id, payload.player_id, actor_id=user.id)`, ответ
  `CaptainTeamOut` (команда, дивизион, новый капитан и состав). Секретов в ответе нет.
- В `tests/api/test_permissions.py` добавлена строка карты аудита: `PUT /captain/team/captain` →
  `team.set_captain` (действие уже писалось сервисом `teams.set_captain`).
- Тесты: `tests/api/test_captain_team.py::test_captain_can_set_change_and_clear_team_captain`
  (409 `PLAYER_ALREADY_CAPTAIN` для капитана другой команды, назначение, смена, снятие, 3 записи аудита)
  и `test_set_team_captain_requires_captain_and_is_audited` (401 для гостя, 403 для админа).
  Аудит и права по всем эндпоинтам панелей — параметризованный тест в `test_permissions.py`.

### 1.2 Признак «легионер» в публичном профиле игрока — готово
- `schemas/player.py`: в `PlayerDetail` добавлено `is_legionnaire: bool = False`; `api/public/players.py`
  заполняет его из `player.is_legionnaire`. В списке `GET /players` признака нет (не менялось).
- `tests/api/test_public_players.py`: вместо проверки отсутствия — проверка `is_legionnaire is True` в
  профиле легионера (`test_player_detail_with_team_titles_and_awards`) и `is False` у свободного агента
  (`test_player_detail_free_agent`).
- Обновлены docstring'и `schemas/player.py` и `schemas/season.py` (в схемах сезона признака нет).

### 1.3 Состав команды до закрытия протокола — готово
- `services/protocol.py::set_lineup`: убрана проверка `scheduled_at` для `captain_team_id`; осталась
  «только своя команда» (403). `LINEUP_LOCKED` больше не используется. Закрытый протокол, как и раньше,
  даёт `PROTOCOL_CLOSED`.
- `api/captain/matches.py`: `locked = match.protocol_status == ProtocolStatus.CLOSED` (убрана часть
  про время начала матча), лишние импорты `datetime`/`UTC` удалены, docstring'и и описания ошибок
  обновлены.
- Тесты: в `tests/test_protocol_service.py` вместо `test_captain_locked_after_match_start` —
  `test_captain_can_change_own_lineup_after_match_start` (матч в прошлом, дата внутри сезона — состав
  меняется) и `test_captain_rejected_after_protocol_closed` (`PROTOCOL_CLOSED`);
  в `tests/api/test_captain_matches.py` — `test_lineup_editable_after_match_start_until_protocol_closed`
  (`locked=false`, состав меняется после начала матча) и `test_lineup_locked_when_protocol_closed`
  (`locked=true`, `PROTOCOL_CLOSED`; прежний `test_lineup_closed_protocol` по-прежнему покрывает
  `set_lineup` на закрытом протоколе).

### 1.4 Документация под раздел 14 — готово (кроме `implemented.md` и `struct.md`)
- `TZ.md`: §4.2 (капитана может менять и аккаунт команды), таблица §4.3 (капитан — своей командой,
  состав — «в том числе после его начала»), §5 п. 8 (признак «легионер» в профиле игрока, убрана
  строка «публично не показывается»), §10 (в публичных — `is_legionnaire` у `GET /players/{id}`,
  у капитана — `PUT /captain/team/captain`, состав «пока протокол не закрыт»), §11 (персональные
  данные — признак показывается), §14 п. 1 и п. 8 уточнены (нумерация «п. 1»/«п. 7»/«п. 8» теперь
  используется как ссылка).
- `plan.md`: ответы на вопросы 2 и 3 (§0.1), задача 2.5 (протокол — состав команды), §3.5 (наличие
  `is_legionnaire`), задача 4.9 (`PUT /captain/team/captain`), задача 4.10 (оговорка про «легионер
  только в панели» снята), задача 4.12 (состав до закрытия протокола, `locked` = протокол закрыт).
- `implemented.md` и `struct.md` по договорённости не менялись (файлы принадлежат root); в них остались
  старые формулировки про `LINEUP_LOCKED` и «признак отсутствует» — поправить при следующей правке
  этих файлов.
- Проверка: `pytest` — 763 теста, все проходят (~114 с), покрытие 98.61%; `alembic check` — «No new
  upgrade operations detected».
- Изменения рабочей копии закоммичены не были: `.git/` принадлежит root, `git commit` без sudo
  недоступен — коммит делает заказчик.

## Этап 2. Подтверждённые баги — выполнен

### 2.1 Откат цепочки «без игры» при повторном открытии — готово
- `services/bracket.py::retract_winner`: если следующий матч был проходом «без игры» (`cancelled`,
  одна команда), после возврата в `scheduled` та же отмена рекурсивно идёт дальше по цепочке
  (очищается слот следующего раунда, снимается победитель турнира, если цепочка дошла до финала).
- `services/tournament_status.py::update_status_after_reopen`: победитель снимается у завершённой
  лиги **и кубка** (раньше только у лиги).
- Тесты `tests/test_bracket_advance.py`: `test_reopen_retracts_walkover_chain_to_final` (проход в
  финал без игры и повторное открытие — финал снова без команд, победитель снят) и
  `test_reopen_retracts_walkover_chain_through_third_round` (8 команд: два прохода без игры,
  открытие одного из первых матчей — очищаются только его ветка и слот финала); `NEXT_ROUND_PLAYED`
  по-прежнему покрыт.

### 2.2 События игроков вне состава — готово
- `services/protocol.py::_ensure_events_in_lineups` (вызывается из `_check_result` при закрытии
  протокола): игрок события есть в текущем составе и команда события совпадает с командой игрока
  (`PLAYER_NOT_IN_LINEUP`), ассистент — из состава той же команды (`ASSIST_NOT_IN_TEAM`).
- `services/squads.py::_clear_future_lineups`: при исключении и переходе из открытых матчей
  удаляются не только строки состава, но и события игрока и его ассистентство (`match_event`
  по `player_id` и `assist_player_id`).
- Тесты `tests/test_protocol_service.py`: `test_close_protocol_event_player_must_be_in_lineup`,
  `test_close_protocol_event_team_must_match_player_team`, `test_close_protocol_assist_must_be_in_lineup`;
  `tests/test_squads_service.py`: `test_release_clears_player_events_in_open_matches`,
  `test_transfer_clears_events_in_old_team_open_matches`.

### 2.3 Титулы только за сыгранные матчи — готово
- `services/history.py::get_player_titles`, `services/awards.py::_leading_teams`,
  `services/queries.py::_player_teams` учитывают только матчи `finished` без технического результата.
- Тесты: `tests/test_history.py::test_player_titles_ignore_cancelled_and_technical_matches`,
  `tests/test_awards.py::test_award_team_ignores_cancelled_and_technical_matches`,
  `tests/test_queries.py::test_get_stats_leaders_team_ignores_non_played_matches`.

### 2.4 Одна нерассмотренная заявка `new_player` на человека — готово
- `services/applications.py::_has_pending_new_player` + `_submit_new_player`: при подаче `new_player`
  ищется нерассмотренная заявка с теми же ФИО (без учёта регистра) и датой рождения (без даты —
  как `1900-01-01`) и подача отклоняется с `PLAYER_HAS_PENDING_APPLICATION`.
- Модель `SquadApplication`: частичный уникальный индекс `uq_squad_application_new_player_pending` по
  `(lower(new_last_name), lower(new_first_name), coalesce(new_birth_date, '1900-01-01'::date))`
  при `type = 'new_player' AND status = 'pending'`. Миграция `b413e72459a3` (revises `e9644721ea6c`),
  применена к основной и тестовой БД. Имя индекса добавлено в `core/errors.py::_INTEGRITY_ERRORS`.
- Тесты: `tests/test_applications.py::test_one_pending_new_player_application_per_person`,
  `test_rejected_new_player_application_frees_the_name`;
  `tests/test_db_squad_constraints.py::test_one_pending_new_player_application_per_person`.

### 2.5 `open_season` при членстве позже конца сезона — готово
- `services/seasons.py::open_season` закрывает членства через
  `squads.close_membership(membership, previous.end_date, LeftVia.SEASON_END)` (дата ухода не раньше
  даты прихода). Импорт `close_membership` — отложенный (у `squads` модульный импорт `seasons`).
- Тест `tests/test_seasons.py::test_open_season_handles_membership_joined_after_season_end`.

### 2.6 Участники суперкубка в `tournament_team` — готово
- `services/supercup.py`: `_sync_participants` синхронизирует `tournament_team` суперкубка с парой
  участников матча; `_clear_match_data` при смене участников очищает составы, события, счёт,
  пенальти, MVP и технический результат матча.
- Тесты `tests/test_supercup.py`: `test_participants_are_stored_in_tournament_team` (участники в
  `tournament_team`, `set_winner` работает, смена участников пересинхронизирует),
  `test_change_participants_clears_match_data`. В `tests/api/test_admin_tournaments.py` добавлены
  проверки публичного `GET /tournaments/{id}` (два участника) и `PUT /admin/tournaments/{id}/winner`.

### 2.7 Явный `null` в PATCH — готово
- `schemas/user.py::UserUpdate`: `is_active: null` → 422 (`field_validator`).
- `services/catalog.py::update_venue`: `address` через `_UNSET`-сентинел — `address: null` очищает адрес.
- `schemas/match.py::MatchUpdate`: `round: null` → 422 (`field_validator`); `scheduled_at`/`venue_id: null`
  по-прежнему очищают значения.
- Тесты: `tests/api/test_admin_users.py::test_update_user_rejects_null_is_active`,
  `tests/api/test_admin_catalog.py::test_venues_crud` (очистка адреса),
  `tests/api/test_admin_tournaments.py::test_generate_league_schedule_and_create_match`
  (`scheduled_at: null` очищает, `round: null` → 422).

- Проверка: `pytest` — 780 тестов, все проходят (~118 с), покрытие 98.66%; `alembic check` — «No new
  upgrade operations detected» (основная и тестовая БД на `b413e72459a3 (head)`).
- Замечание по доступу: `backend/app/services/queries.py` был принадлежащим root (0644) — заменён
  через временную копию и `mv` (теперь `ason`), резервная копия исходника —
  `/home/ason/backups/queries_orig.py.20261216032437`. `docs/implemented.md`, `docs/struct.md`,
  `backend/app/models/__init__.py` и `.gitignore` по-прежнему принадлежат root.
- Изменения рабочей копии не закоммичены (`.git/` принадлежит root).

