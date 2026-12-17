# Что реализовано

Состояние на 14.12.2026. Ссылки на разделы — по [`TZ.md`](TZ.md).

Проверка состояния:
- `pytest`: 758 тестов, все проходят (~108 с); печатается отчёт о покрытии, включён порог `--cov-fail-under=80`;
- `alembic check`: «No new upgrade operations detected», модели и миграция совпадают;
- Python 3.14.4 в `backend/.venv`;
- `python -m scripts.seed` наполняет БД за ~16 с (30 команд, 406 игроков); `python -m scripts.perf_seed --reset --yes` — данные для замеров (20 сезонов, 3299 матчей, ~3 мин).

Покрытие (задача 0.2, `pytest --cov=app --cov-report=term-missing`):
- `app` целиком: **99%** (5019 строк, 70 не покрыто); порог `--cov-fail-under=80` включён (задача 2.17).
- `app/services`: **98.6%** (2839 строк, 41 не покрыто). На 100% покрыты `audit.py`, `auth.py`, `catalog.py`, `players.py`, `seasons.py`, `users.py`, `application_decisions.py`; роутеры панели админа (`app/api/admin/*`) — 100% (кроме `tournaments.py` — 97%: защитные ветки); роутеры панелей капитана и судьи (`app/api/captain/*`, `app/api/referee/*`) — 98–99%. Схемы — 100%. Чуть ниже: `stats.py` (99%), `protocol.py` (99%), `squads.py` (99%), `standings.py` (99%), `teams.py` (99%), `tournaments.py` (99%), `awards.py` (98%), `history.py` (97%), `queries.py` (98%), `bracket.py` (97%), `applications.py` (98%), `files.py` (98%), `legionnaires.py` (98%), `schedule.py` (98%), `tournament_status.py` (98%), `supercup.py` (94%). Непокрытые строки — защитные ветки (несуществующий турнир, недостижимые состояния).

Сводно: этап 1 ТЗ выполнен полностью. Этап 2 завершён: команды, игроки, составы, заявки, легионеры, сезоны (включая CRUD сезонов и трансферных окон), турниры и их участники, справочники (дивизионы, площадки, типы наград), расписание лиги, таблица, статистика, сетка кубка (формирование в БД, продвижение победителя, повторное открытие), суперкубок, статусы турниров и победители, протокол матча (составы, события, счёт, закрытие, судьи), история перемещений, титулы (1–3 места в лигах) и трофеи, личные награды (вычисляемые «на лету» и ручные), публичные выборки для страниц, загрузка изображений и документов, пробелы в готовых сервисах (2.15), тестовые данные `scripts/seed.py` (2.16), порог покрытия и сквозной сценарий сезона (2.17), титулы за 2–3 места и автоматические личные награды (2.18). Этап 3: выполнены задача 3.1 — инфраструктура публичного API (переопределение `get_session` в тестах, фикстура `api`, схемы `Page` и `ErrorResponse`, зависимость `Pagination`) и эндпоинты сезонов `GET /seasons`, `GET /seasons/{id}`; задачи 3.2–3.4 — публичные эндпоинты турниров, матчей и команд (турнир с участниками, таблица лиги, сетка кубка, лидеры турнира; расписание/результаты с фильтрами и страница матча; список команд, профиль команды, заявка на сезон и матчи команды) с сервисными выборками в `queries.py` и тестами API. Задачи 3.5–3.6 — публичные эндпоинты игроков (список с поиском по ФИО и фильтром «свободный агент»; профиль игрока с текущей командой или свободным агентом, капитанством, титулами и личными наградами; статистика за всё время, по сезонам и по турнирам; последние матчи с пагинацией; история перемещений) и статистика с главной (`GET /stats/leaders` — рейтинг по показателю с фильтрами сезон/турнир и пагинацией; `GET /home` одним запросом отдаёт сезон (текущий, иначе последний), ближайшие матчи, последние результаты и краткие таблицы дивизионов — топ-5 каждой лиги) с сервисными выборками в `queries.py` и тестами API. Задача 3.7 — производительность публичных запросов: скрипты `scripts/perf_seed.py` (20 сезонов, 3299 матчей) и `scripts/perf_check.py` (замер p95). После точечной оптимизации профиля игрока (`GET /players/{id}`) все 21 публичный эндпоинт укладываются в цель 300 мс (см. таблицу ниже). Этап 4 начат: задача 4.1 — авторизация (вход, refresh, профиль, смена пароля, зависимости прав и ограничение частоты входа); задачи 4.2–4.3 — панель админа (аккаунты судей и админов и журнал аудита; сезоны и трансферные окна, дивизионы, площадки). Задачи 4.4–4.8 — команды и аккаунты, игроки и прямые операции с составами, заявки, турниры/расписание/сетка/суперкубок, протоколы/судьи/награды. Задачи 4.9–4.12 — панель капитана (команда, состав и капитан, логотип и общее фото, правка игроков и их фото, исключение; заявки, документы, лимит легионеров, поиск игроков, входящие переходы с согласием/отказом; матчи команды и состав на матч) и панель судьи (назначенные матчи, протокол с заявками обеих команд, составы, события, счёт, пенальти, MVP, технический результат, закрытие). Задача 4.13 — проверка прав по всему API: параметризованный тест по всем маршрутам панелей из `app.routes` (гость — 401, чужая роль — 403, своя роль проходит авторизацию) и проверка покрытия аудитом (карта «изменяющий эндпоинт → действия аудита», сверенная с вызовами `log_action` в сервисах). Этапы 1–4 ТЗ закрыты; этапы 5–8 не начаты.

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
- `scripts/seed.py` (тестовые данные, задача 2.16): 3 дивизиона, 30 команд с аккаунтами, 406 игроков (по 12–15 на команду), 3 площадки, судья. Прошлый сезон (Весна 2026) полностью сыгран (три лиги, кубок и суперкубок с победителями), текущий (Осень 2026) идёт: расписание, часть туров, сетка кубка. Данные создаются через сервисы, есть флаги `--reset` (очистка таблиц с подтверждением, `--yes` — без вопроса) и вывод логинов/паролей команд в `seed_credentials.csv` (файл в `.gitignore`).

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
- `close_protocol(match_id, *, actor_id=None)`: проверки раздела 8 (счёт по событиям с учётом автоголов `SCORE_MISMATCH`, вратарь в обоих составах `GOALKEEPER_REQUIRED`, MVP из состава `MVP_NOT_IN_LINEUP`, пенальти — в лиге не заполняются `PENALTIES_NOT_ALLOWED`, в кубке при ничьей обязательны и не ничейные `PENALTIES_REQUIRED`), затем `status = finished`, `protocol_status = closed`. При техническом результате составы и события необязательны. После фиксации результата выполняется продвижение по сетке кубка (2.9), определение победителя суперкубка (2.10) и обновление статуса турнира (2.11).
- `reopen_protocol(match_id, *, actor_id=None)`: открывает протокол заново (`protocol_status = open`, `status = scheduled`). Перед открытием отменяется продвижение по сетке (`bracket.retract_winner`): если следующий матч закрыт — `NEXT_ROUND_PLAYED`, иначе слот следующего раунда очищается; для суперкубка снимается победитель; статус турнира возвращается в `ongoing`.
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

### Сетка кубка — `services/bracket.py` (3.4, задачи 2.8, 2.9)
Чистая логика (без БД) и рядом — функции работы с базой, как в `standings.py`.
- `bracket_size`: P — степень двойки не меньше N.
- `slot_seed_order`: схема 1–P, 2–(P−1); номера 1 и 2 встречаются только в финале.
- `rating_key`: посев по дивизиону текущего сезона, затем по дивизиону и месту прошлого. Новички последние в своём дивизионе.
- `pick_bye_teams`: места без игры по приоритету, без дублей и неучастников. Если списка не хватает, места получают сильнейшие по посеву.
- `plan_bracket`: план матчей всех раундов; команды без игры сразу стоят в слотах второго раунда.
- `load_cup_teams(cup_id)`: участники кубка, их дивизион в текущем сезоне (через лигу команды) и дивизион с местом в прошлом сезоне (`get_previous_season` + `get_standings`). Команда без лиги считается слабейшей.
- `bye_priority(season)`: приоритет мест без игры прошлого сезона — победитель Лиги инженеров (лига дивизиона `level = 1`), победитель Кубка, затем таблица Лиги инженеров.
- `generate_bracket(cup_id)`: `plan_bracket` + запись `tournament_team.seed`/`has_bye` и матчей с `bracket_slot`. Повторная генерация разрешена, пока не сыгран/не закрыт ни один матч 1-го раунда (`BRACKET_LOCKED`); прежние матчи удаляются.
- `update_bracket_slot(match_id, home_team_id, away_team_id)`: правка пары админом до начала 1-го раунда (`BRACKET_LOCKED`); `NOT_A_BRACKET_MATCH`, `VALIDATION_ERROR` при равных командах, команды должны участвовать в кубке.
- `match_winner(match)`: победитель по счёту, при ничьей по пенальти, при техническом результате; `both_lose` и несыгранный матч — никто.
- `advance_winner(match)` (из `close_protocol`): победитель слота `s` идёт в слот `ceil(s/2)` следующего раунда — на позицию хозяев при нечётном `s`, иначе гостей; финал → `winner_team_id`, `status = finished`. При `both_lose` слот остаётся пустым; когда обе пары решены, матч следующего раунда с одной командой получает `status = cancelled`, и команда проходит дальше той же логикой (рекурсивно); оба `both_lose` → пустой `cancelled`-матч.
- `retract_winner(match)` (из `reopen_protocol`): если следующий матч закрыт — `NEXT_ROUND_PLAYED`, иначе слот очищается; для финала снимается победитель.

### Суперкубок — `services/supercup.py` (3.5, задача 2.10)
- `determine_supercup_participants(season_id)`: победитель Кубка и победитель Лиги инженеров; если это одна команда — вторым играет 2-е место Лиги инженеров. Лига и кубок должны быть `finished` (иначе `TOURNAMENTS_NOT_FINISHED`). Турнир суперкубка создаётся автоматически, если его нет; матч создаётся или обновляется.
- `set_supercup_participants(season_id, home_team_id, away_team_id)`: ручная правка админом (закрытый протокол → `PROTOCOL_CLOSED`).
- `record_supercup_winner(match)` (из `close_protocol`): победитель в `winner_team_id`, `status = finished`; `retract_supercup_winner(match)` — при повторном открытии.

### Статус турниров и победители — `services/tournament_status.py` (3.3–3.5, задача 2.11)
- `update_status_after_close(match)` (из `close_protocol`): `planned → ongoing`; лига → `finished`, когда все матчи `finished`/`cancelled`, победитель — 1-е место таблицы.
- `update_status_after_reopen(match)` (из `reopen_protocol`): возвращает `ongoing`, у лиги снимает победителя.
- `finish_tournament(id)` — ручное завершение админом с определением победителя (таблица лиги, финал кубка, матч суперкубка); `set_winner(id, team_id)` — ручное назначение (`TOURNAMENT_TEAM_NOT_FOUND`, если команда не участник).

### История перемещений и титулы — `services/history.py` (6.6, 7, задача 2.12)
- `get_player_history(player_id)` — события из членства: `joined` («Заявлен в команду»), `transfer` («Переход: X → Y», X берётся через `previous_membership_id`), `released` («Покинул команду X»), `returned` («Вернулся в лигу»). Перенос в новый сезон (`carried_over`) и завершение сезона (`season_end`) события не создают, вторая половина перехода (`left_via = transfer`) — тоже. Ответ — список `{date, type, from_team, to_team}` (команды — `{id, name, short_name}`), текст формирует фронтенд; сортировка от старых к новым.
- `get_player_titles(player_id)` — призовые места команды, за которую игрок выходил на поле (`match_lineup`): в лигах 1–3 места по таблице (`Trophy.place`), в кубке и суперкубке — только победа. `get_team_trophies(team_id)` — те же призовые места команды.
- Личные награды админа: `create_player_award` / `update_player_award` / `delete_player_award` (проверка типа награды, сезона, игрока, турнира, команды), выборки `get_player_awards`, `get_season_awards` (записи `player_award`).

### Автоматические личные награды — `services/awards.py` (7, задача 2.18)
- `AwardCategory` (`goals` / `assists` / `goal_contributions`) — три категории: лучший бомбардир, лучший ассистент, лучший по «гол+пас».
- `get_tournament_awards(tournament_id)`, `get_season_awards(season_id)`, `get_player_awards(player_id)` возвращают `AutoAward` (турнир, сезон, игрок, команда, категория, значение, число игр). Награды **не хранятся** в БД, а считаются «на лету» из `compute_stats` + `rank_players` (при равном показателе выше игрок с меньшим числом игр). Выдаются только за завершённые лигу и кубок и только при ненулевом показателе. Название турнира и сезона приходят как есть, текст (включая падеж) формирует фронтенд.

### Публичные выборки — `services/queries.py` (3.3, 3.7, 5, 7, задача 2.13)
- `list_matches(...)`: фильтры сезон, турнир, тур, команда, `date_from`/`date_to`, статус; сортировка по дате матча (без даты — в конце), `limit`/`offset` и общее число записей. Фильтр по датам считается по дате `scheduled_at` в `settings.timezone`.
- `get_team_upcoming_matches` и `get_team_recent_matches` — ближайшие и последние матчи команды; `get_player_recent_matches` — последние 10 сыгранных матчей игрока.
- `get_team_squad(team_id, season_id)`: для текущего сезона — активные членства, для прошлого — все, кто состоял в команде в этом сезоне.
- `get_team_current_division`, `get_player_current_team` (или `None` — свободный агент), `get_player_captain_of`.
- `get_team_tournament_stats(team_id, tournament_id)`: строка таблицы и лучшие бомбардиры и ассистенты команды; `list_free_agents`. В `compute_stats` добавлен необязательный фильтр `team_id`.

### Файлы — `services/files.py` (6.9, 6.10, задача 2.14)
- Изображения (`JPG/PNG/WebP`, до 5 МБ): тип проверяется по содержимому через Pillow, имя — `secrets.token_hex`, путь `media/teams/...` или `media/players/...`. Функции `set_team_logo`, `set_team_photo`, `delete_team_photo`, `set_player_photo`, `set_application_photo` (фото заявки `new_player`). При замене сервис возвращает путь прежнего файла, вызывающий код удаляет его после `commit` (`delete_media`).
- Документы заявок (`PDF/JPG/PNG`, до 10 МБ, до 5 на заявку): `add_application_document` — тип по сигнатуре (`%PDF-`), размер проверяется по мере чтения потока; файлы в `private/applications/{id}/`, в БД путь относительно `PRIVATE_DIR`. `list_application_documents`, `get_document_for_download(document_id, user)` — только админ или подавшая команда.
- Лимиты — в `config.py`: `image_max_bytes`, `document_max_bytes`, `max_application_documents` (продублированы в `.env.example`).

### Пробелы в готовых сервисах (задача 2.15)
- `squads.undo_release`: если игрока исключили в прошлом сезоне, а текущий сезон уже открыт, закрытое членство прошлого сезона **не переоткрывается** (иначе появлялось бы активное членство «чужого» сезона). Вместо этого в текущем сезоне создаётся новое членство той же команды со способом прихода `return` и датой начала сезона; старое исключение остаётся в истории (ТЗ, 6.4, 6.7). Покрыто тестом. Отмену исключения выполняет только админ (ТЗ, 6.4).
- Заявка на игрока, который является капитаном другой команды, разрешена (ТЗ, 4.2): добавлен тест-подтверждение — капитан-свободный агент принимается заявкой `return`, капитан, состоящий в третьей команде, — заявкой `transfer`.
- Вопрос 7 ТЗ: срока ответа прошлой команды на переход нет, поэтому `expire_transfer_requests` не нужен (не реализуется).

### Тестовые данные и сквозной сценарий (задачи 2.16, 2.17)
- `scripts/seed.py` — тестовые данные через сервисы (см. «Скрипты»).
- `tests/test_season_flow.py` — сквозной сценарий: открыть сезон → расписание лиги → протоколы всех матчей → завершение лиги и победитель → сетка кубка → полное проигрывание кубка → суперкубок → открытие следующего сезона; проверяются перенос составов (`get_team_squad`) и места без игры в кубке нового сезона по победителям прошлого.

## Этап 3. Публичное API

### Инфраструктура и сезоны (задача 3.1)
- `app/schemas/common.py`: `Page[T]` — единый постраничный ответ списка (`items`, `total`, `limit`, `offset`); `ErrorResponse` (с `ErrorDetail`/`ErrorField`) — формат ошибки для описания в OpenAPI (`responses=`).
- `app/api/deps.py`: зависимость `Pagination` (`limit` 1..100, по умолчанию 20; `offset` ≥ 0) — `PaginationDep`; рядом с прежней `SessionDep`.
- `app/api/public/seasons.py` (подключён в `app/api/router.py`):
  - `GET /seasons` — список сезонов от новых к старым, с пагинацией (`schemas/season.py: SeasonListItem`);
  - `GET /seasons/{id}` — сезон, его турниры с дивизионом и победителем и личные награды сезона (`SeasonDetail`); несуществующий сезон → 404 `SEASON_NOT_FOUND`.
- `app/schemas/season.py`: `SeasonListItem`, `SeasonDetail`, `SeasonTournament`, `SeasonAward` и краткие ссылки `TeamRef`, `DivisionRef`, `TournamentRef`, `PlayerRef` (ФИО по частям). Признак «легионер» отсутствует (вопрос 2 ТЗ).
- `app/services/queries.py` дополнен выборками страницы сезона: `list_seasons` (список + всего), `get_season_tournaments` (турнир сезона с дивизионом и победителем), `get_season_awards_overview` (личные награды сезона одним списком: автоматические из `services/awards.py` и ручные `player_award` из `services/history.py`, в рамках турнира автоматические идут первыми; датаклассы `SeasonTournament`, `SeasonAward`, перечисление `AwardSource`).
- Тесты: `tests/api/test_public_seasons.py` — список (сортировка, пагинация, валидация `limit`/`offset`), страница сезона (турниры, дивизион, победитель), слияние автоматических и ручных наград, 404. В `tests/test_queries.py` — тесты сервисных функций.
- Тестовая инфраструктура: `tests/conftest.py` переопределяет `get_session` приложения на сессию теста (`app.dependency_overrides`), поэтому фикстура `client` ходит в тестовую БД и видит данные фабрик; добавлена фикстура `api` (клиент + сессия теста).

### Турниры, матчи и команды (задачи 3.2–3.4)
- `app/services/queries.py` дополнен выборками для публичных страниц: `list_teams` (поиск по названию и короткому названию, пагинация), `get_team_captain`, `list_tournament_teams` (участники с посевом и `has_bye`), `get_bracket_matches` (матчи сетки по раундам и слотам), `get_tournament_leaders` (лидеры по голам, передачам и «гол+пас» одним расчётом статистики), `collect_match_rows` (догрузка турнира, команд и площадки для списков), `get_match_detail` (составы, события, судьи, MVP), `load_teams`. Новые датаклассы: `TournamentTeamEntry`, `LeaderLine`, `TournamentLeaders`, `MatchRow`, `MatchLineupEntry`, `MatchEventEntry`, `MatchDetail`.
- `app/schemas/tournament.py`: `TournamentDetail` (тип, дивизион, статус, победитель, участники `TournamentTeamItem`), `StandingRowOut` (колонки раздела 3.3: место, команда, И, В, Н, П, забитые, пропущенные, разница, очки, форма), `BracketMatchOut`/`BracketRoundOut`/`TournamentBracket`, `LeaderEntry`/`TournamentStats`.
- `app/api/public/tournaments.py`: `GET /tournaments/{id}`; `GET /tournaments/{id}/standings` (у не-лиги → 400 `NOT_A_LEAGUE`); `GET /tournaments/{id}/bracket` (у не-кубка → 400 `NOT_A_CUP`; матч со статусом `cancelled` и одной командой — проход без игры); `GET /tournaments/{id}/stats` (лидеры по `goals`, `assists`, `goal_contributions`; параметр `limit`).
- `app/schemas/match.py`: `MatchListItem` (турнир, команды, счёт, пенальти, технический результат, дата, площадка, статус), `VenueRef`, `MatchDetail` (плюс `protocol_status`, `referee_name`, `referees`, `lineups` по командам с отметкой вратаря, `events` с ассистентами и минутами, `mvp`), а также `MatchLineupPlayer`, `MatchTeamLineup`, `MatchEventOut`, `RefereeOut`.
- `app/api/public/matches.py`: `GET /matches` (фильтры `season`, `tournament`, `round`, `team`, `date_from`, `date_to`, `status`; пагинация схемой `Page`), `GET /matches/{id}`. Общий маппер `to_match_item` для списков матчей.
- `app/schemas/team.py`: `TeamListItem` (список), `TeamDetail` (логотип, общее фото, капитан, текущий дивизион, `TrophyOut`), `SquadPlayer`/`TeamSquad` (заявка с номерами; `birth_date` отдаётся, только если заполнена), `TeamMatches` (последние и ближайшие).
- `app/api/public/teams.py`: `GET /teams` (поиск по названию, пагинация), `GET /teams/{id}` (капитан, дивизион текущего сезона, трофеи из `history.get_team_trophies`), `GET /teams/{id}/squad?season=` (по умолчанию текущий сезон; без текущего сезона — 409 `NO_CURRENT_SEASON`), `GET /teams/{id}/matches` (последние и ближайшие, фильтр по сезону, параметр `limit`).
- Роутеры подключены в `app/api/router.py`. Ошибки — единый формат раздела 10: несуществующий турнир/команда/матч/сезон → 404 (`TOURNAMENT_NOT_FOUND`, `TEAM_NOT_FOUND`, `MATCH_NOT_FOUND`, `SEASON_NOT_FOUND`).
- Тесты: `tests/api/test_public_tournaments.py`, `tests/api/test_public_matches.py`, `tests/api/test_public_teams.py`; в `tests/test_queries.py` добавлены тесты сервисных выборок.

### Игроки, статистика и главная (задачи 3.5–3.6)
- `app/services/queries.py` дополнен выборками: `list_players` (поиск по ФИО, фильтр `free_agent` — игроки без активного членства, пагинация; `list_free_agents` теперь вызывает её), `list_player_matches` (последние сыгранные матчи игрока, `limit`/`offset` и всего; `get_player_recent_matches` оставлен обёрткой), `get_player_stats_report` (итог, по сезонам и по турнирам из `compute_stats`), `get_player_awards_overview` (автоматические и ручные награды игрока одним списком — общий `_merge_awards` с наградами сезона), `get_stats_leaders` (рейтинг по показателю с фильтром сезон/турнир и командой игрока), `list_recent_matches` и `list_upcoming_matches` (матчи сезона для главной), `get_home_season` (текущий сезон, иначе последний). `_player_teams` обобщён на фильтр сезон/турнир. Новые датаклассы `PlayerStatsReport`, `PlayerSeasonStats`, `PlayerTournamentStats`.
- `app/schemas/player.py`: `PlayerListItem`, `PlayerDetail` (команда или свободный агент, `captain_of`, титулы `TrophyOut`, награды `SeasonAward`), `PlayerStatsOut`/`PlayerSeasonStatsOut`/`PlayerTournamentStatsOut`/`PlayerStatsReport`, `HistoryEventOut`. `app/schemas/home.py`: `HomeOut`, `HomeLeagueStandings`.
- `app/api/public/players.py`: `GET /players` (поиск по ФИО, `free_agent=true`, пагинация), `GET /players/{id}` (ФИО, фото, дата рождения, команда или свободный агент, `captain_of`, титулы, награды), `GET /players/{id}/stats` (за всё время, по сезонам и по турнирам), `GET /players/{id}/matches` (последние 10 по умолчанию, пагинация), `GET /players/{id}/history` (история перемещений). Признак «легионер» в схемах отсутствует.
- `app/api/public/stats.py`: `GET /stats/leaders?season=&tournament=&metric=` (место, игрок, команда, значение, игры; неизвестный показатель → 400 `UNKNOWN_METRIC`).
- `app/api/public/home.py`: `GET /home` одним запросом — сезон (текущий, иначе последний; при отсутствии сезонов `season=null` и пустые списки), ближайшие матчи, последние результаты и топ-5 таблиц каждой лиги сезона.
- Роутеры подключены в `app/api/router.py`. Ошибки — единый формат раздела 10: несуществующий игрок → 404 `PLAYER_NOT_FOUND`.
- Тесты: `tests/api/test_public_players.py`, `tests/api/test_public_stats.py`, `tests/api/test_public_home.py`; в `tests/test_queries.py` добавлены тесты сервисных выборок (список игроков, статистика игрока, награды игрока, лидеры, матчи сезона, сезон главной).

### Производительность публичных запросов (задача 3.7)
- `scripts/perf_seed.py`: данные для замеров — 20 сезонов (2017 весна … 2026 осень), 30 команд, 406 игроков, **3299 матчей** (51 632 строки составов, 19 935 событий). Прошлые сезоны доиграны полностью (три лиги, кубок, суперкубок), текущий (осень 2026) идёт: часть туров сыграна, остальные стоят в расписании на будущее. Данные создаются через сервисы, как в `seed.py`; есть флаги `--reset`, `--yes`, `--seasons`. Запуск: `python -m scripts.perf_seed --reset --yes` (~3 мин).
- `scripts/perf_check.py`: последовательный замер публичных эндпоинтов через httpx (по 20 запросов на эндпоинт, считается p50/p95/max в мс). Идентификаторы для путей берутся из БД. Режимы: `--base-url` (по умолчанию `http://127.0.0.1:8000` — запросы к запущенному серверу) и `--in-process` (напрямую через ASGI, без сети). Цель из ТЗ (раздел 11) — p95 < 300 мс.
- Замеры на живом сервере uvicorn (p95 в мс; значения in-process ASGI отличаются в пределах шума):

| Эндпоинт | p50 | p95 | max |
|---|---|---|---|
| `GET /health` | 0.7 | 0.9 | 1.0 |
| `GET /home` | 13.4 | 48.6 | 55.0 |
| `GET /seasons` | 4.0 | 6.9 | 7.0 |
| `GET /seasons/{id}` | 4.9 | 5.2 | 5.3 |
| `GET /tournaments/{id}` | 3.4 | 3.7 | 3.7 |
| `GET /tournaments/{id}/standings` | 4.9 | 6.6 | 6.8 |
| `GET /tournaments/{id}/bracket` | 3.9 | 4.1 | 4.3 |
| `GET /tournaments/{id}/stats` | 13.7 | 21.3 | 28.9 |
| `GET /matches` | 5.4 | 11.6 | 12.4 |
| `GET /matches` (фильтры) | 5.7 | 13.5 | 15.8 |
| `GET /matches/{id}` | 6.1 | 9.1 | 9.9 |
| `GET /teams` | 3.8 | 5.1 | 5.9 |
| `GET /teams/{id}` | 32.2 | 35.4 | 36.6 |
| `GET /teams/{id}/squad` | 3.5 | 3.9 | 4.0 |
| `GET /teams/{id}/matches` | 6.1 | 7.7 | 7.9 |
| `GET /players` | 3.6 | 6.3 | 6.7 |
| `GET /players/{id}` | 213.4 | 236.7 | 253.1 |
| `GET /players/{id}/stats` | 17.9 | 26.7 | 27.6 |
| `GET /players/{id}/matches` | 9.2 | 12.9 | 13.8 |
| `GET /players/{id}/history` | 4.2 | 8.3 | 8.3 |
| `GET /stats/leaders` (без фильтров) | 223.5 | 231.8 | 241.5 |

- **Итог: все 21 публичных эндпоинта укладываются в 300 мс.** Самый «тяжёлый» — `GET /players/{id}` (профиль игрока), p95 ≈ 237 мс; затем `GET /stats/leaders` без фильтров (p95 ≈ 232 мс).
- **Оптимизация профиля игрока (по следам задачи 3.7).** Время складывалось в основном из наград: `awards.get_player_awards` пересчитывал лидеров всех турниров всех сезонов игрока (≈20 вызовов `compute_stats(season)` — фактически вся БД), даже когда игрок ни в одной категории не лидирует. Сделано:
  - `stats._eligible_matches` при заданном `player_id` ограничивает матчи только теми, где игрок выходил на поле (вне их у него нет ни игр, ни событий, ни MVP) — ускоряет `compute_stats(player_id)` и `GET /players/{id}/stats`;
  - `awards.get_player_awards` берёт только завершённые лиги и кубок, где игрок играл, и считает лидеров один раз на турнир и **только по категориям с ненулевым показателем игрока** (лидером с нулём стать нельзя — `rank_players` отбрасывает нули). Результат тот же, но без работы по «чужим» турнирам и без полного пересчёта, когда наград нет.
  - Итог замеров: `GET /players/{id}` p95 434 → 237 мс, `GET /players/{id}/stats` p95 105 → 27 мс. Тесты: добавлен `tests/test_awards.py::test_player_awards_skip_zero_and_absent_players`, всего 499 тестов, покрытие 98.6%.
- На будущее (если объём вырастет): `GET /stats/leaders` без фильтров (~232 мс) и `GET /teams/{id}` (~35 мс) можно ускорить SQL-агрегацией `compute_stats` и кешированием таблиц/статистики закрытых турниров — раздел 9 ТЗ это допускает. Материализация наград и титулов в БД пока не делалась: текущих вычислений достаточно.

## Этап 4. Авторизация и панели

### Авторизация — `services/auth.py`, `api/auth.py`, `api/deps.py`, `core/rate_limit.py` (задача 4.1)
- `app/services/auth.py` (flush без commit): `get_user_by_login`, `get_user`; `issue_tokens(user)` — пара access/refresh с текущим `ver` и `expires_in` (время жизни access в секундах); `authenticate(session, login, password)` — неверный логин/пароль → 401 `INVALID_CREDENTIALS`, заблокированный аккаунт → 403 `ACCOUNT_BLOCKED`; `change_password(session, user, old_password=, new_password=, actor_id=)` — проверка старого пароля (`INVALID_CREDENTIALS`), длина нового ≥ `min_password_length` (`VALIDATION_ERROR`, 422), новый bcrypt-хеш, `token_version += 1`, запись в аудит `user.change_password` (без пароля).
- `app/core/rate_limit.py`: `LoginRateLimiter` — счётчик неудачных попыток входа в памяти (ключ «IP клиента + логин», скользящее окно; методы `is_blocked`, `register_failure`, `reset`, `clear`), общий экземпляр `login_rate_limiter`. Параметры — `login_rate_limit_attempts` (5) и `login_rate_limit_window_seconds` (300) в `config.py` (продублированы в `.env.example`).
- `app/core/config.py`: добавлены `login_rate_limit_attempts`, `login_rate_limit_window_seconds`, `min_password_length` (8).
- `app/schemas/auth.py`: `LoginRequest`, `RefreshRequest`, `ChangePasswordRequest`, `TokenPair` (`access_token`, `refresh_token`, `token_type="bearer"`, `expires_in`), `CurrentUserOut` (`id`, `login`, `full_name`, `role`, `team_id`, `is_active`).
- `app/api/deps.py`: `get_current_user` (Bearer-токен через `HTTPBearer(auto_error=False)`): нет/битый/не тот тип токена → 401 `UNAUTHORIZED`, пользователь не найден → 401, `is_active = false` → 403 `ACCOUNT_BLOCKED`, `ver != token_version` → 401 `TOKEN_REVOKED` (access-токен тоже проверяет `ver`). `CurrentUser`, `require_role(*roles)` (иначе 403 `FORBIDDEN`), `get_captain_team`/`CaptainTeam` (команда аккаунта-капитана, для задач 4.9+).
- `app/api/auth.py` (роутер `/auth`, подключён в `app/api/router.py`):
  - `POST /auth/login` — вход, ограничение частоты по паре (IP, логин); успех сбрасывает счётчик, превышение → 429 `TOO_MANY_ATTEMPTS`;
  - `POST /auth/refresh` — проверяет тип токена (`refresh`), `is_active` и `ver == token_version`, иначе 401;
  - `GET /auth/me` — профиль текущего пользователя;
  - `POST /auth/change-password` — 204 No Content; после смены пароля старые access- и refresh-токены отозваны, клиент входит заново.
- Конвенция: эндпоинт, меняющий данные (`change-password`), сам вызывает `await session.commit()`.
- Тесты: `tests/test_auth_service.py` (сервис) и `tests/api/test_auth.py` (API) — вход, неверный пароль/логин, блокировка, ограничение частоты, refresh, в т.ч. после смены пароля, неверный тип токена, `me`, смена пароля.


### Пользователи и аудит — `services/users.py`, `services/audit.py`, `api/admin/users.py`, `api/admin/audit.py` (задача 4.2)
- `app/services/users.py` (новый; flush без commit): `get_staff_user` — штатный аккаунт (`admin`/`referee`), иначе 404 `USER_NOT_FOUND` (аккаунты команд недоступны, ими занимается задача 4.4); `list_users` — только роли `admin`/`referee`, фильтр по роли, поиск по логину и ФИО, пагинация; `create_user` — логин уникален (`LOGIN_EXISTS`), роль только `admin`/`referee` (иначе 422 `VALIDATION_ERROR`), пароль генерируется `secrets` и возвращается один раз, аудит `user.create` без пароля; `update_user` — ФИО и блокировка (`login` и `role` неизменяемы), аудит `user.update` или `user.block`/`user.unblock`; `reset_user_password` — новый пароль один раз, `token_version += 1` (отзыв токенов), аудит `user.reset_password`.
- `app/services/audit.py`: добавлена `list_audit_logs` — записи журнала с фильтрами по пользователю, сущности, действию и датам (`date_from`/`date_to` включительно), свежие сверху, с пагинацией.
- `app/api/deps.py`: добавлена зависимость `AdminUser` (`require_role(UserRole.ADMIN)`).
- `app/schemas/user.py`: `UserOut`, `UserCreate`, `UserUpdate`, `CreatedUserOut` (с одноразовым паролем), `PasswordOut`; `app/schemas/audit.py`: `AuditLogOut`.
- `app/api/admin/users.py` (роутер `/admin/users`, только админ): `GET` (фильтр по роли, поиск), `POST` (201, пароль один раз), `PATCH /{id}` (ФИО, блокировка), `POST /{id}/reset-password` (пароль один раз). `app/api/admin/audit.py` (роутер `/admin/audit`): `GET` с фильтрами.
- Тесты: `tests/test_users_service.py`, `tests/test_audit.py`, `tests/api/test_admin_users.py`, `tests/api/test_admin_audit.py` — включая 401 для гостя и 403 для капитана и судьи.

### Сезоны, окна, дивизионы, площадки — `api/admin/{seasons,divisions,venues}.py` (задача 4.3)
- `app/api/admin/seasons.py` (роутер `/admin`, только админ): `GET/POST /admin/seasons`, `PATCH/DELETE /admin/seasons/{id}` (непустой сезон → 409 `SEASON_NOT_EMPTY`), `POST /admin/seasons/{id}/open` (возвращает сезон и число перенесённых игроков), окна: `GET/POST /admin/seasons/{id}/windows`, `PATCH/DELETE /admin/windows/{id}`.
- `app/api/admin/divisions.py` (`/admin/divisions`) и `app/api/admin/venues.py` (`/admin/venues`): полный CRUD; удаление занятого турнирами дивизиона или занятой матчами площадки → 409 `IN_USE`.
- `app/services/seasons.py`: добавлена `list_transfer_windows`; `app/services/catalog.py`: добавлены `list_divisions`, `list_venues`.
- `app/schemas/season.py`: добавлены `SeasonCreate`, `SeasonUpdate`, `TransferWindowOut/Create/Update`, `SeasonOpenedOut`; `app/schemas/catalog.py`: `DivisionOut/Create/Update`, `VenueOut/Create/Update`.
- Роутеры подключены в `app/api/router.py`. Ошибки — единый формат раздела 10.
- Тесты: `tests/api/test_admin_seasons.py`, `tests/api/test_admin_catalog.py`.


### Команды и аккаунты — `api/admin/teams.py` (задача 4.4)
- Роутер `/admin/teams` (только админ): `POST` — создание команды и аккаунта `captain` одной транзакцией, `login`/`password` только в этом ответе; `PATCH /{id}` — название и короткое название; `PUT /{id}/captain` — назначение, смена и снятие (`player_id = null`); `POST /{id}/account/reset-password` — новый пароль один раз, `token_version += 1`; `POST /{id}/account/block` и `/unblock`; `PUT /{id}/logo`, `PUT /{id}/photo`, `DELETE /{id}/photo` — multipart-загрузка изображений, старый файл удаляется после успешного `commit`.
- Используются готовые сервисы `services/teams.py` и `services/files.py`; новых сервисных функций не потребовалось.
- Схемы: `schemas/team.py` — `TeamCreate`, `TeamUpdate`, `TeamCaptainUpdate`, `TeamAdminOut`, `CreatedTeamOut`, `TeamAccountOut`; `schemas/common.py` — `MediaFileOut`; для сброса пароля — `PasswordOut`.
- Тесты: `tests/api/test_admin_teams.py` — пароль только в ответах создания и сброса, уникальность логина, капитан, блокировка и вход, аудит `team.create`, загрузка и замена логотипа, фото и его удаление, отказ при подмене изображения.

### Игроки и прямые операции с составами — `api/admin/{players,squads}.py` (задача 4.5)
- `app/api/admin/players.py` (`/admin/players`): `POST` — создание игрока без заявки с возможными дублями в ответе; `PATCH /{id}` — ФИО и дата рождения; `PUT /{id}/legionnaire` — признак «легионер» с проверкой лимита; `PUT /{id}/photo` — фото игрока.
- `app/api/admin/squads.py` (`/admin/squads`): `POST /add`, `/transfer`, `/release`, `/undo-release`; `PATCH /{membership_id}` — номер в заявке.
- Новых сервисных функций не потребовалось: используются `services/players.py`, `services/squads.py`, `services/legionnaires.py`, `services/files.py`.
- Схемы: `schemas/player.py` — `PlayerAdminOut`, `PlayerCreate`, `PlayerUpdate`, `LegionnaireUpdate`, `CreatedPlayerOut`; новый `schemas/squad.py` — `SquadAddRequest`, `SquadTransferRequest`, `SquadReleaseRequest`, `SquadUndoReleaseRequest`, `ShirtNumberUpdate`, `MembershipOut`.
- Тесты: `tests/api/test_admin_players.py`, `tests/api/test_admin_squads.py` — дубли при создании, правка, лимит легионеров при отметке и добавлении, фото, переход/исключение/отмена исключения, номер, аудит.

### Заявки — `api/admin/applications.py` (задача 4.6)
- Роутер `/admin/applications`: `GET` с фильтрами `status`, `type`, `team`, `season`; `GET /{id}` — заявка, данные нового игрока, возможные дубли (`players.find_duplicate_players`) и документы; `POST /{id}/approve`; `POST /{id}/reject` (непустая причина); `GET /{id}/documents/{doc_id}` — `FileResponse` с проверкой принадлежности документа заявке.
- `app/services/applications.py`: добавлены `ApplicationRow`, `get_application_row` и `list_applications` (join с сезоном, командой, прежней командой и игроком, фильтры и пагинация).
- `app/schemas/application.py`: `ApplicationListItem`, `ApplicationDetail`, `ApplicationDocumentOut`, `ApplicationRejectRequest`.
- Тесты: `tests/api/test_admin_applications.py` — фильтры, дубли и документы, подтверждение `new_player` (создаются игрок и членство), обязательная причина отказа, скачивание и 404 при чужой заявке, 401/403.

### Турниры, расписание, сетка, суперкубок — `api/admin/{tournaments,matches}.py` (задача 4.7)
- `app/api/admin/tournaments.py` (prefix `/admin`): CRUD турниров (`GET/POST /tournaments`, `GET/PATCH/DELETE /tournaments/{id}`), участники (`POST /tournaments/{id}/teams`, `PUT/DELETE /tournaments/{id}/teams/{team_id}`, `POST .../teams/add-league-teams`), генерация расписания (`POST /tournaments/{id}/schedule/generate`), генерация сетки (`POST /tournaments/{id}/bracket/generate`), суперкубок (`POST /seasons/{id}/supercup/determine`, `PUT /tournaments/{id}/supercup-participants`), завершение и победитель (`POST /tournaments/{id}/finish`, `PUT /tournaments/{id}/winner`).
- `app/api/admin/matches.py` (prefix `/admin/matches`): `POST` — ручное создание матча, `PATCH /{id}`, `POST /{id}/postpone`, `/cancel`, `PUT /{id}/bracket-slot`.
- `app/services/tournaments.py`: добавлены `list_tournaments` и `delete_tournament` (удаление запрещено при наличии матчей → `TOURNAMENT_NOT_EMPTY` или личных наград → `IN_USE`); `app/services/schedule.py` — `create_match` (проверяет участников турнира, разные команды и площадку).
- Схемы: `schemas/tournament.py` — `TournamentCreate/Update/AdminOut/AdminDetail`, `TournamentTeamCreate/Update/AdminOut`, `SupercupParticipantsUpdate`, `WinnerUpdate`; `schemas/match.py` — `MatchCreate`, `MatchUpdate`, `MatchAdminOut`, `ScheduleGenerateRequest`, `PostponeRequest`, `BracketSlotUpdate`.
- Тесты: `tests/api/test_admin_tournaments.py` — CRUD турниров и участников, добавление команд лиг в кубок, генерация расписания и ручной матч, перенос/отмена, генерация сетки и правка слота, суперкубок, завершение/победитель, запреты удаления.

### Протокол, судьи и награды — `api/admin/{matches,awards}.py` (задача 4.8)
- Протокол под `/admin/matches` (только админ, без проверки назначения судьи; в задаче 4.11 появятся отдельные `/referee/matches/*` с общей логикой): `PUT /{id}/lineups/{team_id}`, `PUT /{id}/events`, `PUT /{id}/result`, `PUT /{id}/technical-result`, `POST /{id}/close`; `PUT /{id}/referees` — полная замена списка судей; `POST /{id}/reopen`.
- `app/api/admin/awards.py` (prefix `/admin`): CRUD типов наград (`/award-types`) и ручных наград игроков (`/player-awards`, с фильтрами сезон/игрок/турнир/команда).
- `app/services/catalog.py`: добавлена `list_award_types`; `app/services/history.py` — `list_player_awards`. Остальное — готовые `protocol.py`, `catalog.py`, `history.py`.
- Схемы: `schemas/match.py` — `LineupPlayerInput`, `LineupUpdate`, `MatchEventInput`, `EventsUpdate`, `ResultUpdate`, `TechnicalResultUpdate`, `RefereesUpdate`, `RefereesOut`; `schemas/catalog.py` — `AwardTypeOut/Create/Update`; новый `schemas/award.py` — `PlayerAwardOut/Create/Update`.
- Тесты: `tests/api/test_admin_protocol.py` — составы/события/счёт/закрытие, проверка `SCORE_MISMATCH`, технический результат, повторное открытие, полная замена судей и `NOT_A_REFEREE`; `tests/api/test_admin_awards.py` — CRUD типов и ручных наград, `IN_USE`, валидация обязательных полей, 401/403.

### Панель капитана — `api/captain/{team,applications,matches}.py` (задачи 4.9, 4.10, 4.12)
- Доступ только для аккаунта команды (роль `captain`, зависимость `CaptainTeam`); аккаунт действует только в рамках своей команды (`user.team_id`).
- `app/api/captain/team.py` (4.9): `GET /captain/team` — команда, дивизион, капитан и активный состав (номера, фото, дата рождения, признак «легионер»); `PUT /captain/team/logo`, `PUT /captain/team/photo`, `DELETE /captain/team/photo` — multipart-загрузка изображений, старый файл удаляется после `commit`; `PATCH /captain/players/{id}` — ФИО и дата рождения (`players.update_player(..., team_id=...)`, только свой состав); `PUT /captain/players/{id}/photo` — фото игрока с проверкой, что игрок в текущем составе; `POST /captain/players/{id}/release` — исключение из состава (`squads.release_player(..., team_id=...)`).
- `app/api/captain/applications.py` (4.10): `GET/POST /captain/applications`, `POST /captain/applications/{id}/cancel` (только своя заявка), `POST /captain/applications/{id}/documents` и `GET .../documents/{doc_id}` (PDF/JPG/PNG, только к своей заявке), `GET /captain/team/legionnaire-slot` (лимит легионеров для интерфейса), `GET /captain/players/search?q=` (игроки для `return`/`transfer`: текущая команда или «свободный агент», признак «легионер»), `GET /captain/transfer-requests` (входящие `transfer` к прежней команде), `POST /captain/transfer-requests/{id}/consent` (сразу проводит переход) и `/decline` (с комментарием).
- `app/api/captain/matches.py` (4.12): `GET /captain/matches` — матчи команды с незакрытым протоколом, будущие и прошедшие; `GET /captain/matches/{id}/lineup` — текущий состав, доступные игроки на дату матча и признак `locked`; `PUT /captain/matches/{id}/lineup` — состав своей команды до начала матча (`protocol.set_lineup(..., captain_team_id=...)`, иначе `LINEUP_LOCKED`).
- `app/services/queries.py`: добавлены `get_active_squad`, `get_match_team_squad` (заявка команды на дату матча), `list_team_open_matches`, `list_referee_matches`, `search_players_for_application` (датакласс `PlayerSearchRow`). `app/services/applications.py`: в `list_applications` добавлен фильтр `from_team_id`.
- Схемы: `schemas/team.py` — `CaptainTeamOut`, `CaptainSquadPlayer`; `schemas/player.py` — `PlayerSearchItem`; `schemas/application.py` — `ApplicationCreate`, `LegionnaireSlotOut`, `TransferDeclineRequest`; `schemas/match.py` — `SquadCandidatePlayer`, `TeamSquadCandidates`, `CaptainLineupOut`.
- Тесты: `tests/api/test_captain_team.py`, `tests/api/test_captain_applications.py`, `tests/api/test_captain_matches.py` — 401/403 для чужих ролей, чужой/бывший игрок, правка и фото, исключение, подача и отмена заявок, лимит легионеров, конфликт нерассмотренной заявки, закрытое окно, переход с согласием и отказом, документы, поиск игроков, состав на матч и `LINEUP_LOCKED`.

### Панель судьи — `api/referee/matches.py` (задача 4.11)
- Доступ только для роли `referee` (зависимость `RefereeUser`). Каждый эндпоинт проверяет назначение судьи на матч (`protocol.ensure_referee_assigned`, иначе 403 `NOT_ASSIGNED_REFEREE`).
- `GET /referee/matches` — только назначенные матчи (выборка `queries.list_referee_matches`); `GET /referee/matches/{id}` — протокол с заявками обеих команд на дату матча (`RefereeMatchDetail`, сборка детали матча вынесена в общую `to_match_detail` в `api/public/matches.py`); `PUT /referee/matches/{id}/lineups/{team_id}`, `PUT .../events`, `PUT .../result`, `PUT .../technical-result`, `POST .../close` — те же сервисы `protocol.*`, что и у админа.
- Схема `RefereeMatchDetail` (расширяет `MatchDetail` полем `squads`). Тесты: `tests/api/test_referee_matches.py` — 401/403, только назначенные матчи, `NOT_ASSIGNED_REFEREE`, полный цикл протокола и `PROTOCOL_CLOSED`, технический результат.

### Проверка прав по всему API (задача 4.13)
- Единственный новый файл задачи — `tests/api/test_permissions.py`; сервисы, роутеры и схемы не менялись.
- Проверка прав: маршруты динамически берутся из `app.routes` (обход вложенных роутеров FastAPI — `_IncludedRouter`; префикс `/api/v1` отбрасывается) — всего 108 эндпоинтов панелей. Каждый параметризованный кейс подставляет несуществующий id (`10**9`) и проверяет: гость → 401 `UNAUTHORIZED`; «чужая» роль (капитан, судья или админ не на своей панели) → 403 `FORBIDDEN`; «своя» роль проходит авторизацию (статус ≠ 401; ресурсные 403/404/422 допустимы). Актёры создаются напрямую (`User` с заглушкой `password_hash`) и входят готовыми access-токенами через `create_token` — bcrypt не тратится, 108 кейсов идут за ~4 с. Новый эндпоинт панели без защиты сразу роняет тест.
- Проверка аудита (только изменяющие эндпоинты панелей, 84 штуки): карта `ENDPOINT_AUDIT_ACTIONS` «эндпоинт → действия аудита». Тест полноты падает, если появился изменяющий эндпоинт без записи в карте или карта ссылается на несуществующий эндпоинт. Тест достоверности собирает из `app/services/*.py` (AST) литералы вида `entity.action` (включая условные и присваиваемые формы, как `user.block`/`user.unblock`/`user.update`) и проверяет, что каждое действие карты действительно пишется сервисами.
- Итог: 110 новых тестов (108 параметризованных + 2 аудита), всего 758; этапы 1–4 ТЗ закрыты.

## Тесты (`backend/tests/`)
- `conftest.py`: тестовая БД пересоздаётся из метаданных; каждый тест во внешней транзакции с откатом; фикстура `client` (httpx + ASGI) работает на сессии теста (переопределение `get_session` приложения), фикстура `api` — клиент и сессия теста вместе. `tests/api/conftest.py` сбрасывает ограничитель частоты входа между тестами API.
- `factories.py`: фабрики сезонов, дивизионов, команд, игроков, членств, турниров, матчей, пользователей, окон, площадок, типов наград и наград игроков. `helpers.py`: `expect_integrity_error`.
- Покрыто: ограничения БД (`test_db_*`), безопасность, health, команды и аккаунты, аккаунты судей и админов (`test_users_service.py`), игроки (`test_players_service.py`), составы, заявки, решения по заявкам, легионеры, сезоны (включая CRUD сезонов и окон — `test_seasons.py`), турниры и участники (`test_tournaments_service.py`), расписание (`test_schedule_service.py`), протокол матча (`test_protocol_service.py`), справочники (`test_catalog.py`), таблица (чистая, технические результаты, из БД), статистика и фильтры, сетка (`test_bracket.py`, `test_bracket_plan.py` — чистая логика; `test_bracket_db.py` — формирование в БД и правка слотов; `test_bracket_advance.py` — продвижение победителя), суперкубок (`test_supercup.py`), статусы турниров и победители (`test_tournament_status.py`), история и титулы (`test_history.py`), автоматические личные награды (`test_awards.py`), публичные выборки (`test_queries.py`), файлы (`test_files.py`), единый формат ошибок (`test_errors.py` — временный роутер на реальном приложении), сквозной сценарий сезона (`test_season_flow.py`), авторизация (`test_auth_service.py`), журнал аудита (`test_audit.py`). В `test_squads_service.py` — перенос исключения прошлого сезона в текущий (`undo_release`), в `test_applications.py` — заявка на игрока-капитана другой команды. Тесты API — в `tests/api/` (`test_public_seasons.py`, `test_public_tournaments.py`, `test_public_matches.py`, `test_public_teams.py`, `test_public_players.py`, `test_public_stats.py`, `test_public_home.py`, `test_auth.py`, `test_admin_users.py`, `test_admin_audit.py`, `test_admin_seasons.py`, `test_admin_catalog.py`, `test_admin_teams.py`, `test_admin_players.py`, `test_admin_squads.py`, `test_admin_applications.py`, `test_admin_tournaments.py`, `test_admin_protocol.py`, `test_admin_awards.py`, `test_captain_team.py`, `test_captain_applications.py`, `test_captain_matches.py`, `test_referee_matches.py`, `test_permissions.py`).

## Чего нет
- Публичные эндпоинты раздела 10 реализованы полностью (сезоны, турниры, матчи, команды, игроки, `GET /stats/leaders`) плюс `GET /home`; задача 3.7 (производительность публичных запросов) выполнена — есть скрипты данных и замеров и таблица выше, после оптимизации профиля игрока все эндпоинты укладываются в 300 мс. Авторизация выполнена (задача 4.1); панель админа: задачи 4.2–4.8 (пользователи и аудит, сезоны и окна, дивизионы, площадки, команды и аккаунты, игроки и составы, заявки, турниры/расписание/сетка/суперкубок, протоколы/судьи/награды); панель капитана и судьи (задачи 4.9–4.12) — есть; проверка прав по всему API и покрытия аудитом (задача 4.13) — есть. Этапы 1–4 ТЗ закрыты.
- Pydantic-схемы, кроме общих (`schemas/common.py`), авторизации (`schemas/auth.py`), сезонов (`schemas/season.py`), турниров (`schemas/tournament.py`), матчей (`schemas/match.py`), команд (`schemas/team.py`), игроков (`schemas/player.py`), главной (`schemas/home.py`), пользователей (`schemas/user.py`), аудита (`schemas/audit.py`), справочников (`schemas/catalog.py`), заявок (`schemas/application.py`), составов (`schemas/squad.py`) и личных наград (`schemas/award.py`).
- Импорт архива (этап 5) целиком; пока сделана только поправка статистики из архива (таблица `player_stats_adjustment`, модель `ArchivePlayerStat`, сервис `services/archive_stats.py`, задача 5.0) — поправка прибавляется к итогу за всё время (`GET /players/{id}/stats`, `GET /stats/leaders` без фильтров), разбивки и лидеры турнира — без неё. Данные архива импортированы в БД отдельным скриптом `parse/import_db.py` (вне API).
- Frontend и развёртывание.

## Замеченные несоответствия
- ТЗ 3.3 («команда играет только в одном дивизионе за сезон») закрыто в задаче 2.1: проверяется в `tournaments.add_tournament_team`.
- ТЗ 11: покрытие сервисного слоя ≥ 80% — фактическое покрытие 98.6%, порог `--cov-fail-under=80` включён в задаче 2.17.
- ТЗ 11: публичные запросы < 300 мс на объёме 20 сезонов — после оптимизации профиля игрока укладываются все 21 публичный эндпоинт (задача 3.7).
- Задача 2.15 требовала «только через сервисы» и для данных seed, но сервиса создания аккаунтов судьи и админа не было до задачи 4.2 (`services/users.py::create_user`). В `scripts/seed.py` аккаунт судьи создаётся напрямую через модель `User` + `hash_password` + `log_action` — так же, как в `scripts/create_admin.py`.
