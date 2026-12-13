# Что реализовано

Состояние на 13.12.2026. Ссылки на разделы — по [`TZ.md`](TZ.md).

Проверка состояния:
- `pytest`: 345 тестов, все проходят (~20 с);
- `alembic check`: «No new upgrade operations detected», модели и миграция совпадают;
- Python 3.14.4 в `backend/.venv`.

Покрытие (задача 0.2, `pytest --cov=app --cov-report=term-missing`):
- `app` целиком: **99%** (2011 строк, 18 не покрыто);
- `app/services`: **99%** (1515 строк, 5 не покрыто). Сервисы задач 2.1 и 2.3–2.7 (`catalog.py`, `tournaments.py`, CRUD сезонов и окон в `seasons.py`, `schedule.py`, `protocol.py`) покрыты на 100%.
- Порог `--cov-fail-under=80` для сервисов будет включён в задаче 2.17, когда сервисы будут готовы.

Сводно: этап 1 ТЗ выполнен почти полностью (нет `scripts/seed.py`). Этап 2 выполнен больше половины: готовы команды, игроки, составы, заявки, легионеры, сезоны (включая CRUD сезонов и трансферных окон), турниры и их участники, справочники (дивизионы, площадки, типы наград), расписание лиги, таблица, статистика, чистая логика сетки кубка и протокол матча (составы, события, счёт, закрытие, судьи). Нет хранения и продвижения сетки, суперкубка, статусов турниров и победителей, файлов. Этапы 3–8 не начаты: из API есть только `/health`.

## Этап 1. Каркас backend

### Окружение и конфигурация
- `backend/pyproject.toml`: все зависимости из раздела 12. В dev-зависимостях pytest, pytest-asyncio, pytest-cov, httpx. В `[tool.pytest.ini_options]` задано `addopts = "--cov=app --cov-report=term-missing"` — `pytest` печатает отчёт о покрытии.
- `backend/.env.example`: БД, тестовая БД, JWT, TTL токенов, `MEDIA_DIR`, `PRIVATE_DIR`, `CORS_ORIGINS`, `TIMEZONE`, `DEBUG`. Файл `.env` в `.gitignore`.
- `app/core/config.py`: настройки через pydantic-settings, относительные пути считаются от `backend/`. Есть `timezone` (по умолчанию `Europe/Moscow`) — «дата матча» считается по `scheduled_at` в этом поясе.
- `app/core/db.py`: async engine, `SessionLocal`, зависимость `get_session`, naming convention для ограничений.
- `app/core/errors.py`: `AppError`, `NotFoundError`, `PermissionDeniedError`, `ConflictError`. `register_error_handlers` регистрирует обработчики для `AppError` (свой статус), `RequestValidationError` (422 `VALIDATION_ERROR` со списком `fields`), `StarletteHTTPException` (код по статусу: `NOT_FOUND`, `UNAUTHORIZED`, `FORBIDDEN`, `METHOD_NOT_ALLOWED`, иначе `HTTP_<код>` с сохранением заголовков) и `IntegrityError` (409; известные ограничения БД переводятся в коды ТЗ, остальные — `CONFLICT`). Любой ответ об ошибке — `{"detail": {"code", "message"}}` (ТЗ, раздел 10).
- `app/core/security.py`: bcrypt, генерация пароля через `secrets` (14 символов: строчные, заглавные, цифры), создание и проверка JWT access/refresh с полем `ver` (версия токенов пользователя).
- `app/main.py`: фабрика приложения, CORS, обработчик ошибок, префикс `/api/v1`, раздача `/media` (папка `private` наружу не раздаётся).
- `app/api/deps.py`: `SessionDep = Annotated[AsyncSession, Depends(get_session)]`. Соглашение: эндпоинт, меняющий данные, сам вызывает `await session.commit()` после сервиса (сервисы делают только `flush`). Явный `commit` выбран вместо `commit` в зависимости с `yield`. Соглашение записано в `README.md` (раздел «Структура backend»).
- `app/api/health.py`: `GET /api/v1/health`, `GET /api/v1/health/db` (через `SessionDep`).
- `README.md`: установка PostgreSQL, venv, `.env`, миграции, запуск, тесты. Ссылки на `docs/TZ.md`, `docs/plan.md`, `docs/implemented.md`. Раздел «Соглашения кода»: транзакции, ошибки, аудит.

### Модели и миграция (раздел 9)
Все таблицы раздела 9 описаны в `app/models/`, у всех есть `created_at` и `updated_at`. Перечисления хранятся строками с CHECK-ограничением (`str_enum`).

| Таблица | Файл |
|---|---|
| `season`, `transfer_window` | `models/season.py` |
| `division`, `tournament`, `tournament_team` | `models/tournament.py` |
| `venue` | `models/venue.py` |
| `team` | `models/team.py` |
| `player` | `models/player.py` |
| `squad_membership` | `models/squad.py` |
| `squad_application`, `application_document` | `models/application.py` |
| `match`, `match_lineup`, `match_event`, `match_referee` | `models/match.py` |
| `award_type`, `player_award` | `models/award.py` |
| `user`, `audit_log` | `models/user.py` |

Сверх ТЗ добавлено `user.token_version`: увеличивается при смене или сбросе пароля, чтобы старые refresh-токены переставали действовать. Также добавлено `match.referee_name` — ФИО судьи для архивных матчей без аккаунта (ТЗ, вопрос 5).

Все ограничения БД из раздела 9 реализованы:
- уникальные (year, half) у сезона и (season_id, division_id) у турнира;
- один кубок и один суперкубок на сезон, один текущий сезон (частичные индексы);
- `home_team_id <> away_team_id`;
- непересекающиеся периоды членства (`EXCLUDE USING gist`, полуинтервал `[joined_on, left_on)`);
- одна нерассмотренная заявка на игрока;
- CHECK на поля заявок `transfer`, `return`, `new_player`;
- один вратарь на команду в матче;
- уникальные `team.captain_player_id`, `user.team_id`, `user.login`;
- `team_id` заполнен тогда и только тогда, когда роль `captain`.

Дополнительно: порядок дат, минута события 1–60, ассистент только у голов и не равен автору, неотрицательный счёт, уникальный слот сетки `(tournament_id, round, bracket_slot)`, статусы `awaiting_consent`/`consent_declined` только у `transfer`. Индексы для протокола: `match (tournament_id, round)` и `match_lineup (team_id, match_id)`.

Миграции: `migrations/versions/2026_12_12_0411-4265decb53e6_initial_schema.py` (все таблицы, создаёт `btree_gist`) и `migrations/versions/2026_12_13_2048-e9644721ea6c_match_referee_name_and_schedule_indexes.py` (`match.referee_name`, индексы `match` и `match_lineup`). `migrations/env.py` принимает `-x db_url=...`.

### Скрипты
- `scripts/create_admin.py`: создание первого админа. Пароль вводится без эха, берётся из `ADMIN_PASSWORD` или генерируется. Пишется в аудит.
- `scripts/seed.py` (тестовые данные): **не реализован**.

## Этап 2. Сервисы бизнес-логики

Все сервисы делают `flush` без `commit`, транзакцией управляет вызывающий код. Изменения пишутся в `audit_log` через `services/audit.py::log_action`.

### Команды и аккаунты — `services/teams.py` (4.1, 4.2)
- `create_team`: команда и аккаунт `captain` в одной транзакции. Логин `team-<транслит short_name>`, при совпадении `-2`, `-3` и т.д. Логин и пароль возвращаются один раз (`TeamCredentials`).
- `set_captain`: назначение, смена, снятие капитана. Игрок не обязан состоять в команде. Ошибка `PLAYER_ALREADY_CAPTAIN`.
- `reset_team_password`: новый пароль и `token_version += 1`.
- `set_account_active`: блокировка и разблокировка аккаунта.
- `update_team`: правка `name` и `short_name` (только админ). Логин аккаунта не меняется: он выводится из короткого названия при создании команды (ТЗ, 4.1).

### Игроки — `services/players.py` (4.3, 5 п. 7, 6.2)
- `get_player` и `create_player` перенесены из `services/squads.py`, `find_duplicate_players` — из `services/applications.py`.
- `create_player`: создание игрока админом без заявки. Дубли по ФИО и дате рождения не блокируют создание, а возвращаются вместе с игроком (`CreatedPlayer.duplicates`).
- `update_player(player_id, data, *, team_id=None)`: правка ФИО и даты рождения. При `team_id` (аккаунт команды) разрешена только для игрока текущего состава этой команды (`PLAYER_NOT_IN_TEAM`). `is_legionnaire` и прочие поля через эту функцию не меняются (`VALIDATION_ERROR`); признак «легионер» — только через `legionnaires.set_legionnaire`.
- `set_shirt_number(membership_id, number)`: номер в заявке команды (ТЗ, раздел 5, п. 7), диапазон 0–999.

### Составы — `services/squads.py` (6.4, 6.5)
- `lock_team`: `SELECT … FOR UPDATE` строки команды.
- `get_active_membership`, `has_unresolved_application`, `open_membership`, `close_membership` (создание игрока — в `players.create_player`).
- `release_player`: исключение (`left_via = release`) без окна и подтверждения. Убирает игрока из незакрытых составов команды на матчи `scheduled`/`postponed`. Ожидающие `transfer` из этой команды превращает в `return`/`pending`. Отметку капитана не трогает.
- `undo_release`: отмена исключения, если игрок ещё свободен, с проверкой лимита легионеров.
- `add_player_to_team`, `transfer_player`: прямые операции админа и проведение заявок, лимит легионеров по фактическому составу.

### Заявки — `services/applications.py` (6.1–6.3, 6.8)
- `submit_application` для `new_player`, `return`, `transfer`. Проверки: трансферное окно (`TRANSFER_WINDOW_CLOSED`; до начала сезона окно не нужно), одна заявка на игрока (`PLAYER_HAS_PENDING_APPLICATION`), статус игрока (`PLAYER_NOT_FREE_AGENT`, `PLAYER_IS_FREE_AGENT`, `SAME_TEAM`), лимит легионеров (`LEGIONNAIRE_LIMIT`). `check_window=False` — для админа и импорта.
- Дубли при `new_player`: свободный агент → `PLAYER_NOT_FREE_AGENT` с подсказкой подать `return`; игрок в команде → `PLAYER_ALREADY_IN_TEAM` с подсказкой подать `transfer`.
- Дубли для админа ищет `players.find_duplicate_players` (ФИО и дата рождения без учёта регистра).
- `cancel_application`: отмена своей командой, пока нет решения.

### Решения по заявкам — `services/application_decisions.py` (6.3, 6.5)
- `approve_application`, `reject_application` (админ): `new_player`/`return` из `pending`, `transfer` из `awaiting_consent`/`consent_declined`, иначе `APPLICATION_ALREADY_DECIDED`.
- `consent_transfer`: согласие прежней команды сразу проводит переход, заполняет `consent_*` и `reviewed_*`. Ошибка `NOT_SOURCE_TEAM`. Работает и после закрытия окна.
- `decline_transfer`: отказ с комментарием, статус `consent_declined`.
- Проведение блокирует команду и заново проверяет лимит легионеров. Если игрок уже не в прежней команде — `PLAYER_NOT_IN_SOURCE_TEAM`.

### Легионеры — `services/legionnaires.py` (6.8)
- `get_legionnaire_slot`: данные для `GET /captain/team/legionnaire-slot` (`has_legionnaire`, `has_pending_application`, `can_apply`).
- `ensure_can_apply_for_legionnaire` (при подаче), `ensure_roster_has_room` (при проведении).
- `set_legionnaire`: админ отмечает легионера с проверкой лимита.

### Сезоны — `services/seasons.py` (2.1, 3.1, 6.2, 6.7)
- `get_current_season`, `get_season` (по id), `get_previous_season` (сезон, начавшийся непосредственно перед данным).
- `is_transfer_window_open`, `ensure_transfer_window_open`.
- CRUD сезонов: `default_season_name` (имя по умолчанию «Весна 2026» / «Осень 2026»), `create_season`, `update_season`, `delete_season`. Уникальность `(year, half)` → `SEASON_EXISTS`; удаление разрешено только для пустого сезона → `SEASON_NOT_EMPTY`.
- CRUD трансферных окон: `create_transfer_window`, `update_transfer_window`, `delete_transfer_window`, `get_transfer_window`. Окно внутри дат сезона → `WINDOW_OUTSIDE_SEASON`; окна сезона не пересекаются → `WINDOWS_OVERLAP`.
- `open_season`: делает сезон текущим, закрывает активные членства прошлого сезона его датой окончания (`season_end`), открывает `carried_over` в новом. Свободные агенты не переносятся.

### Турниры и участники — `services/tournaments.py` (2.1, 3.3–3.5)
- `create_league` / `create_cup` / `create_supercup` (общий `create_tournament`). Лига требует дивизион (`DIVISION_REQUIRED`), у кубка и суперкубка дивизион запрещён (`DIVISION_NOT_ALLOWED`). Имя по умолчанию: лига — имя дивизиона, кубок — «Кубок специалистов», суперкубок — «Суперкубок».
- Уникальность в сезоне: одна лига на дивизион (`LEAGUE_EXISTS`), один кубок (`CUP_EXISTS`), один суперкубок (`SUPERCUP_EXISTS`); `rounds_count ≥ 1`.
- `update_tournament`: правка `name`, `rounds_count`, `status`.
- `add_tournament_team`, `remove_tournament_team`, `update_tournament_team` (правка `tiebreak_override`, `seed`, `has_bye`), `get_tournament_team`. Команда не может быть в двух лигах сезона (`TEAM_ALREADY_IN_LEAGUE`, ТЗ 3.3), повторное добавление → `TEAM_ALREADY_IN_TOURNAMENT`.
- `add_all_league_teams_to_cup`: добавляет в кубок все команды лиг сезона, уже добавленные пропускает; только для кубка (`NOT_A_CUP`).

### Расписание — `services/schedule.py` (3.7)
- Чистая `round_robin(team_ids, rounds_count)`: круговое расписание методом кругов. При нечётном числе команд добавляется фиктивная команда (её пара — выходной). Хозяева чередуются, во втором круге команды меняются местами.
- `generate_league_schedule(tournament_id, *, start_at=None, interval_days=7, replace=False)`: только для лиги (`NOT_A_LEAGUE`); команды берутся из `tournament_team`, число туров — из `tournament.rounds_count`. При существующих матчах — `SCHEDULE_EXISTS`; `replace=True` удаляет старое расписание, пока не сыгран ни один матч. `start_at=None` — матчи создаются без даты.
- `update_match` (дата, площадка, тур), `postpone_match` → `postponed`, `cancel_match` → `cancelled`. Для закрытого протокола — `PROTOCOL_CLOSED`.

### Протокол матча — `services/protocol.py` (2.5–2.7, раздел 8)
- `set_lineup(match_id, team_id, players, *, actor_id=None, captain_team_id=None)`: полная замена состава одной команды (`players` — `(player_id, shirt_number, is_goalkeeper)`). Проверки: протокол открыт (`PROTOCOL_CLOSED`), матч не отменён (`MATCH_CANCELLED`), команда участвует в матче (`TEAM_NOT_IN_MATCH`), каждый игрок состоит в команде на дату матча (`PLAYER_NOT_IN_TEAM`), ровно один вратарь (`GOALKEEPER_REQUIRED`), игроки не повторяются (`DUPLICATE_PLAYERS`). «Дата матча» — дата `scheduled_at` в `settings.timezone` (без даты — сегодняшняя). При `captain_team_id` аккаунт команды меняет только свой состав (403) и только до `scheduled_at` (`LINEUP_LOCKED`, вопрос 3 ТЗ).
- `set_events(match_id, events, *, actor_id=None)`: полная замена событий (`EventInput`: `type`, `player_id`, `assist_player_id?`, `minute?`). Игрок и ассистент — из состава своей команды (`PLAYER_NOT_IN_LINEUP`, `ASSIST_NOT_IN_TEAM`); ассистент только для `goal`/`penalty_goal` (`ASSIST_NOT_ALLOWED`) и не автор гола; минута 1–60. `team_id` события берётся из состава; у автогола хранится команда игрока, а гол идёт сопернику.
- `set_result(match_id, *, home_score, away_score, home_penalties=None, away_penalties=None, mvp_player_id=None)`: счёт, пенальти и MVP. Снимает технический результат.
- `set_technical_result(match_id, result | None)`: `home_win`/`away_win` → счёт 5:0/0:5, `both_lose` → поле счёта не заполняется, результат считает таблица (`to_result`); `None` снимает технический результат и автосчёт.
- `close_protocol(match_id, *, actor_id=None)`: проверки раздела 8 (счёт по событиям с учётом автоголов `SCORE_MISMATCH`, вратарь в обоих составах `GOALKEEPER_REQUIRED`, MVP из состава `MVP_NOT_IN_LINEUP`, пенальти — в лиге не заполняются `PENALTIES_NOT_ALLOWED`, в кубке при ничьей обязательны и не ничейные `PENALTIES_REQUIRED`), затем `status = finished`, `protocol_status = closed`. При техническом результате составы и события необязательны. Продвижение по сетке и статус турнира — отдельно (задачи 2.9, 2.11).
- `reopen_protocol(match_id, *, actor_id=None)`: открывает протокол заново (`protocol_status = open`, `status = scheduled`). `NEXT_ROUND_PLAYED` и очистка слота следующего раунда — задача 2.9.
- Судьи: `assign_referee` (только роль `referee` — `NOT_A_REFEREE`; повторно `REFEREE_ALREADY_ASSIGNED`), `unassign_referee` (`REFEREE_NOT_ASSIGNED`), `ensure_referee_assigned` (иначе 403 `NOT_ASSIGNED_REFEREE`).

### Справочники — `services/catalog.py` (2.1)
- Дивизионы: `create_division`, `update_division`, `delete_division`. Уникальность `level` (`DIVISION_LEVEL_EXISTS`), удаление при использовании в турнирах → `IN_USE`.
- Площадки: `create_venue`, `update_venue`, `delete_venue`. Удаление при использовании в матчах → `IN_USE`.
- Типы наград: `create_award_type`, `update_award_type`, `delete_award_type`. Уникальность названия (`AWARD_TYPE_EXISTS`), удаление при использовании в наградах игроков → `IN_USE`.

### Таблица лиги — `services/standings.py` (3.3, 3.6)
- Чистая `build_standings`: очки → мини-таблица личных встреч (очки, разница, забитые) с пересчётом для оставшихся равных → общая разница → забитые → `tiebreak_override` → id. Форма — последние 5 матчей по дате.
- `to_result`: технические результаты 5:0 и «поражение обеим» (0 очков, 0:5 каждой).
- `get_standings(session, tournament_id)`: загрузка из БД.

### Статистика — `services/stats.py` (раздел 7)
- `compute_stats`: игры, голы (`goal`, `penalty_goal`), передачи, жёлтые, красные (`red` + `second_yellow`), MVP, пропущенные и сухие матчи вратаря. Только `finished` без технического результата. Разрез (игрок, турнир), фильтры по сезону и турниру.
- `get_player_stats`: итог и разбивка по турнирам.
- `get_leaders`, `rank_players`: рейтинги по `goals`, `assists`, `goal_contributions`, `mvp`, `clean_sheets`, `yellow_cards`, `red_cards`, `games`. Равные значения делят место, нули не попадают, есть `limit`/`offset`.

### Сетка кубка — `services/bracket.py` (3.4), только чистая логика без БД
- `bracket_size`: P — степень двойки не меньше N.
- `slot_seed_order`: схема 1–P, 2–(P−1); номера 1 и 2 встречаются только в финале.
- `rating_key`: посев по дивизиону текущего сезона, затем по дивизиону и месту прошлого. Новички последние в своём дивизионе.
- `pick_bye_teams`: места без игры по приоритету, без дублей и неучастников. Если списка не хватает, места получают сильнейшие по посеву.
- `plan_bracket`: план матчей всех раундов; команды без игры сразу стоят в слотах второго раунда.

## Тесты (`backend/tests/`)
- `conftest.py`: тестовая БД пересоздаётся из метаданных; каждый тест во внешней транзакции с откатом; фикстура `client` (httpx + ASGI).
- `factories.py`: фабрики сезонов, дивизионов, команд, игроков, членств, турниров, матчей, пользователей, окон, площадок, типов наград и наград игроков. `helpers.py`: `expect_integrity_error`.
- Покрыто: ограничения БД (`test_db_*`), безопасность, health, команды и аккаунты, игроки (`test_players_service.py`), составы, заявки, решения по заявкам, легионеры, сезоны (включая CRUD сезонов и окон — `test_seasons.py`), турниры и участники (`test_tournaments_service.py`), расписание (`test_schedule_service.py`), протокол матча (`test_protocol_service.py`), справочники (`test_catalog.py`), таблица (чистая, технические результаты, из БД), статистика и фильтры, сетка, единый формат ошибок (`test_errors.py` — временный роутер на реальном приложении).

## Чего нет
- API кроме `/health`: публичные эндпоинты, авторизация, панели капитана, судьи, админа.
- Pydantic-схемы (`app/schemas/` пустая).
- Сохранение сетки в БД, данные посева из прошлого сезона, правка сетки, продвижение победителя.
- Суперкубок (участники и победитель), завершение турниров и определение победителей.
- История перемещений, титулы, профили команды и игрока.
- Загрузка изображений и документов.
- Импорт архива, `scripts/seed.py`.
- Порог покрытия `--cov-fail-under=80` для сервисов (задача 2.17); само покрытие уже измеряется.
- Frontend и развёртывание.

## Замеченные несоответствия
- ТЗ 3.3 («команда играет только в одном дивизионе за сезон») закрыто в задаче 2.1: проверяется в `tournaments.add_tournament_team`.
- ТЗ 11: покрытие сервисного слоя ≥ 80% — фактическое покрытие сервисов 99%, но порог `--cov-fail-under` ещё не включён (задача 2.17).
