# Как устроен проект BaumanLeague

## 1. Общая картина

```
BaumanLeague/
├── docs/                 документация: TZ.md (ТЗ), plan.md (план), implemented.md (что сделано)
├── README.md             как установить и запустить
├── .gitignore
└── backend/              весь код на данный момент
    ├── app/              приложение
    │   ├── main.py       точка входа FastAPI
    │   ├── core/         инфраструктура: настройки, БД, безопасность, ограничение частоты входа, ошибки
    │   ├── models/       таблицы БД (SQLAlchemy)
    │   ├── services/     бизнес-логика
    │   ├── schemas/      Pydantic-схемы API (common.py, auth.py, season.py, tournament.py, match.py, team.py, player.py, home.py, user.py, audit.py, catalog.py)
    │   └── api/          HTTP-эндпоинты (health.py, auth.py, public/, admin/) и зависимости (deps.py)
    ├── migrations/       миграции Alembic (схема БД)
    ├── scripts/          консольные утилиты (create_admin.py, seed.py, perf_seed.py, perf_check.py)
    ├── tests/            pytest
    ├── media/            публичные файлы: логотипы, фото (не в git)
    ├── private/          документы заявок, наружу не отдаются (не в git)
    ├── .env              секреты и настройки (не в git)
    ├── .env.example      образец .env
    ├── alembic.ini       конфиг Alembic
    └── pyproject.toml    зависимости и настройки pytest
```

Frontend пока нет. По ТЗ это отдельная папка `frontend/`, она появится на этапе 6.

## 2. Архитектура: слои

Backend построен по слоям. Каждый слой знает только о слоях ниже себя:

```
     HTTP-запрос
         │
   ┌─────▼──────┐
   │   api/     │  принимает запрос, проверяет права, вызывает сервис, делает commit
   │  schemas/  │  описывает, какой JSON приходит и уходит
   └─────┬──────┘
         │
   ┌─────▼──────┐
   │ services/  │  все правила лиги: заявки, переходы, таблица, статистика…
   └─────┬──────┘
         │
   ┌─────▼──────┐
   │  models/   │  описание таблиц и ограничений
   └─────┬──────┘
         │
   ┌─────▼──────┐
   │   core/    │  подключение к БД, настройки, JWT, пароли, формат ошибок
   └─────┬──────┘
         │
     PostgreSQL
```

Сейчас готовы нижние три слоя, и верхний наполнен публичными чтениями: из API доступны `GET /api/v1/health`, публичные сезоны (`GET /api/v1/seasons`, `GET /api/v1/seasons/{id}`), турниры (`GET /api/v1/tournaments/{id}`, `/standings`, `/bracket`, `/stats`), матчи (`GET /api/v1/matches`, `GET /api/v1/matches/{id}`), команды (`GET /api/v1/teams`, `/teams/{id}`, `/teams/{id}/squad`, `/teams/{id}/matches`), игроки (`GET /api/v1/players`, `/players/{id}`, `/players/{id}/stats`, `/players/{id}/matches`, `/players/{id}/history`), статистика (`GET /api/v1/stats/leaders`) и главная (`GET /api/v1/home`), а также Swagger на `/docs`. С задачи 4.1 появилась авторизация: `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`, `POST /api/v1/auth/change-password`. С задач 4.2–4.8 появилась панель админа (только роль `admin`): `/api/v1/admin/users` (аккаунты судей и админов), `/api/v1/admin/audit`, `/api/v1/admin/seasons` и трансферные окна, `/api/v1/admin/divisions`, `/api/v1/admin/venues`, `/api/v1/admin/teams` (команды и аккаунты, логотип и фото), `/api/v1/admin/players` (игроки, легионер, фото), `/api/v1/admin/squads` (прямые операции с составами), `/api/v1/admin/applications` (заявки, решения, документы), `/api/v1/admin/tournaments` (турниры, участники, расписание, сетка, суперкубок, победители), `/api/v1/admin/matches` (матчи и протокол, судьи, повторное открытие), `/api/v1/admin/award-types` и `/api/v1/admin/player-awards`. С задач 4.9–4.12 появились панель капитана (`/api/v1/captain/*`: команда, состав и фото, игроки, исключение, заявки, документы, поиск игроков, входящие переходы, матчи и состав на матч) и панель судьи (`/api/v1/referee/matches/*`: назначенные матчи и протокол). Изменяющую логику вне панелей (авторизация, админ, капитан, судья) пока проверяют тесты. По итогам плана исправлений (этапы 1–5) добавлены: `PUT /captain/team/captain` (капитана меняет и аккаунт команды), признак «легионер» в `GET /players/{id}`, правка состава команды до закрытия протокола, админские чтения и удаления (`GET /admin/teams`, `/admin/teams/{id}`, `/admin/teams/{id}/squad`, `/admin/players`, `/admin/players/{id}`, `/admin/matches`, `/admin/matches/{id}` и `DELETE`-эндпоинты), админские действия по заявкам (`POST /admin/applications`, `/cancel`, `/consent`, `/decline`), статистика команды в турнире (`GET /teams/{id}/tournaments/{tournament_id}/stats`), сортировка `order` у `GET /matches`, формат `Page` у `GET /stats/leaders` и загрузка фото заявки файлом (`PUT .../applications/{id}/photo`).

Зачем такое разделение. Сервисы не знают про HTTP. Поэтому одну и ту же функцию, например `release_player`, можно вызвать:
- из эндпоинта капитана;
- из эндпоинта админа;
- из скрипта импорта;
- из теста.

Права проверяет вызывающий код. Сервис получает только параметры вроде `team_id=...`: «действовать от имени этой команды».

## 3. `app/core/` — инфраструктура

| Файл | Что делает |
|---|---|
| `config.py` | Класс `Settings` читает `.env`: адреса БД (рабочей и тестовой), секрет JWT, время жизни токенов, папки `media`/`private`, CORS, `DEBUG`. Везде используется готовый объект `settings`. Относительные пути считаются от папки `backend/`. |
| `db.py` | `Base` — базовый класс всех моделей. В нём задано правило именования ограничений (`uq_…`, `ck_…`, `fk_…`), чтобы миграции получались стабильными. Здесь же `engine` (асинхронное подключение через psycopg 3), `SessionLocal` (фабрика сессий) и `get_session()` (зависимость FastAPI: сессия на один запрос). |
| `security.py` | `hash_password` / `verify_password` (bcrypt), `generate_password` (случайный пароль из 14 символов через `secrets`), `create_token` / `decode_token` (JWT). У токена есть тип (`access` или `refresh`) и поле `ver` — версия токенов пользователя (подробнее в разделе 7). |
| `errors.py` | `AppError(code, message)` и наследники: `NotFoundError` (404), `PermissionDeniedError` (403), `ConflictError` (409). `register_error_handlers` приводит **любой** ответ об ошибке к виду `{"detail": {"code": ..., "message": ...}}`: ошибки валидации — 422 `VALIDATION_ERROR` со списком `fields`, `HTTPException` — код по статусу (`NOT_FOUND`, `UNAUTHORIZED`, `FORBIDDEN`, `METHOD_NOT_ALLOWED`), `IntegrityError` из БД — 409 с переводом известных ограничений в коды ТЗ. Сервисы просто бросают исключение, а нужный HTTP-ответ формируется автоматически. |
| `rate_limit.py` | `LoginRateLimiter` — ограничение частоты попыток входа (ТЗ, 11): счётчик неудачных попыток в памяти по ключу «IP клиента + логин» со скользящим окном. Общий экземпляр `login_rate_limiter`. При каждой операции удаляются протухшие отметки и пустые ключи, чтобы словарь не рос бесконечно. Счётчик живёт в памяти одного процесса uvicorn: при нескольких воркерах нужен общий store (README). |

`app/main.py` собирает приложение:
- создаёт FastAPI и подключает CORS (чтобы фронтенд с `localhost:5173` мог обращаться к API);
- регистрирует обработчик ошибок;
- подключает все роутеры под префиксом `/api/v1`;
- раздаёт папку `media` по адресу `/media/...`.

Папка `private` намеренно не раздаётся: документы будут скачиваться только через эндпоинт с проверкой прав.

## 4. `app/models/` — данные

Это главное, что нужно понять: модель данных отражает правила лиги.

### 4.1 Основные сущности и связи

```
Season (сезон) ──< TransferWindow (трансферные окна)
   │
   └──< Tournament (турнир: league / cup / supercup) ──> Division (дивизион, только у лиги)
            │
            ├──< TournamentTeam (участники: посев, проход без игры, ручной тай-брейк)
            │
            └──< Match (матч)
                   ├──< MatchLineup  (состав на матч, отметка вратаря)
                   ├──< MatchEvent   (голы, автоголы, карточки, ассистент, минута)
                   ├──< MatchShootout (серия пенальти поигроково: кто бил, забил ли)
                   └──< MatchReferee (назначенные судьи → User)

Team (команда) ──── captain_player_id ───> Player (капитан, может играть за другую команду)
   │
   └──── User (role=captain, team_id) — аккаунт команды, ровно один

Player ──< SquadMembership >── Team  (членство в команде в рамках сезона)

SquadApplication (заявка на игрока) ──< ApplicationDocument (файлы)

AwardType ──< PlayerAward (личные награды)
User ──< AuditLog (журнал всех изменений)
Venue (площадка)
```

### 4.2 Ключевые идеи модели

**Членство вместо поля `player.team_id`.** Это центральная идея всей логики составов. У игрока нет поля «текущая команда». Вместо этого есть записи `SquadMembership` с периодом `[joined_on, left_on)`:
- `left_on = NULL` означает, что игрок состоит в команде сейчас;
- у каждой записи есть способ прихода (`joined_via`: `new_player`, `transfer`, `return`, `carried_over`, `admin`, `initial`) и способ ухода (`left_via`: `transfer`, `release`, `season_end`, `admin`);
- переход хранится как связь «новое членство → `previous_membership_id` → прежнее».

Из этих записей строится всё остальное:
- текущий состав команды;
- составы прошлых сезонов;
- «свободный агент» — у игрока нет открытого членства;
- история перемещений;
- проверка, можно ли игроку быть в составе на матч в определённую дату.

Правило «игрок не в двух командах одновременно» защищено самой БД. Ограничение `EXCLUDE USING gist` запрещает пересекающиеся периоды одного игрока. Интервал полуоткрытый (`[)`), поэтому «ушёл 10-го и пришёл в другую команду 10-го» — не пересечение. Для работы этого ограничения нужно расширение `btree_gist`.

**Заявка — отдельная сущность с жизненным циклом.** `SquadApplication` хранит:
- тип (`new_player`, `return`, `transfer`) и статус;
- кто подал, кто дал согласие, кто рассмотрел, причину отказа;
- для `new_player` — данные будущего игрока (`new_last_name` и т.д.), потому что самого игрока в базе ещё нет.

Частичный уникальный индекс гарантирует, что по одному игроку не бывает двух нерассмотренных заявок.

**Матч хранит и результат, и сетку.**
- `round` — тур лиги или раунд кубка.
- `bracket_slot` — позиция в сетке кубка.
- `home_team_id` и `away_team_id` могут быть пустыми: соперник в кубке ещё неизвестен.
- `referee_name` — ФИО судьи без аккаунта (для архивных матчей); назначенные судьи с аккаунтом хранятся в `match_referee`.
- Есть два статуса: `status` — судьба матча (`scheduled`, `postponed`, `finished`, `cancelled`), `protocol_status` — можно ли править протокол (`open`, `closed`).

**Таблицы и статистика не хранятся.** Отдельных таблиц для них нет: они каждый раз считаются из матчей и событий. Так не бывает рассинхронизации, а повторно открытый и исправленный протокол сразу меняет таблицу. Исключение — таблица `player_stats_adjustment` (модель `ArchivePlayerStat`, `models/archive_stat.py`): в ней по одному числу на игрока хранится поправка статистики из архива старого сайта (недостающая разница по играм, голам, передачам, жёлтым, красным и пропущенным), которая прибавляется только к статистике за всё время — итогу в профиле игрока и рейтингам без фильтров (задача 5.0 плана).

### 4.3 Технические детали моделей

- `base.py`:
  - `TimestampMixin` добавляет `created_at` и `updated_at` во все таблицы.
  - `str_enum` хранит перечисления как строки с CHECK-ограничением, а не как родной enum PostgreSQL: так проще добавлять значения в миграциях.
- `enums.py` — все перечисления в одном месте. Там же `UNRESOLVED_APPLICATION_STATUSES` — статусы заявок «на рассмотрении».
- `external_id` есть у сезонов, команд, игроков, турниров, матчей и площадок. Он нужен будущему импорту архива: повторный импорт будет обновлять записи, а не создавать дубли.
- `relationship(lazy="raise")` — защита от случайных скрытых запросов. В асинхронном SQLAlchemy ленивая подгрузка не работает, поэтому обращение к незагруженной связи сразу падает с понятной ошибкой.
- `models/__init__.py` импортирует все модели, чтобы Alembic и `create_all` видели все таблицы.

## 5. `app/services/` — бизнес-логика

### 5.1 Общие правила для всех сервисов

1. **Сервис делает `flush`, но не `commit`.** Изменения отправляются в БД внутри текущей транзакции, а фиксирует её вызывающий код. Поэтому сложная операция из нескольких сервисов либо проходит целиком, либо откатывается целиком. Например, при подтверждении заявки `new_player` создаются игрок, членство и записи аудита, и всё это одна транзакция.
2. **Каждое изменение пишется в аудит** через `audit.log_action(...)` в той же транзакции. Если операция откатилась, запись аудита тоже исчезнет.
3. **Нарушение правил — это исключение `AppError` с кодом.** Возвращаемые флаги и `None` для ошибок не используются.
4. **`today` и `actor_id` — параметры.** Дату можно подставить в тестах и при импорте, `actor_id` — это тот, кто действует (попадает в аудит).

### 5.2 Карта сервисов и их зависимости

```
audit.py ◄──────────────────────────── почти все
seasons.py ──► audit
tournaments.py ──► seasons, audit
legionnaires.py ──► (models; внутри функции — squads, players, audit)
players.py ──► audit (внутри функции — squads)
squads.py ──► audit, legionnaires, players, seasons
applications.py ──► squads, players, legionnaires, seasons, audit
application_decisions.py ──► applications, players, squads, audit
teams.py ──► core.security, audit
auth.py ──► core.security, audit
users.py ──► core.security, audit (аккаунты судей и админов; только flush)
schedule.py ──► tournaments, catalog, audit
bracket.py ──► schedule, seasons, standings, tournaments, audit (и чистая математика сетки)
supercup.py ──► bracket, seasons, standings, tournaments, audit
tournament_status.py ──► bracket, standings, tournaments, audit
protocol.py ──► schedule (get_match), bracket, supercup, tournament_status, audit
history.py ──► catalog, players, seasons, standings, tournaments, audit
awards.py ──► players, seasons, stats, tournaments (только чтение, расчёт «на лету»)
queries.py ──► seasons, standings, stats, tournaments, awards, history (только чтение)
files.py ──► players, audit (+ Pillow, core.config; файлы в media и private)

standings.py   — только модели (расчёт таблицы)
stats.py       — только модели (расчёт статистики; фильтры player_id, season_id, tournament_id, team_id; поправка из архива `player_stats_adjustment` — только для статистики за всё время)
catalog.py     — только модели (справочники) + audit
```

### 5.3 Что делает каждый сервис

**`seasons.py` — сезоны и окна.**
- `get_current_season()` — сезон с `is_current = true`; `get_season()` — сезон по id.
- `get_previous_season()` — сезон, начавшийся прямо перед данным.
- `is_transfer_window_open()` — до старта сезона заявки подаются свободно, после старта только в окно.
- `open_season()` — операция «Открыть сезон»: снимает отметку «текущий» со старого сезона, закрывает все открытые членства прошлого сезона датой его окончания (`season_end`) и открывает такие же в новом (`carried_over`).
- CRUD (задача 2.1): `create_season()` (имя по умолчанию «Весна 2026»), `update_season()`, `delete_season()` (только пустой сезон) и `create_transfer_window()` / `update_transfer_window()` / `delete_transfer_window()`. Окно должно лежать внутри дат сезона и не пересекаться с другими окнами.

**`tournaments.py` — турниры и их участники (задача 2.1).**
- `create_league()` / `create_cup()` / `create_supercup()` — создание турнира. Лига требует дивизион; в сезоне одна лига на дивизион, один кубок и один суперкубок.
- `list_tournaments()` — список для панели админа с фильтрами сезон/тип/дивизион и пагинацией; `update_tournament()` — правка `name`, `rounds_count`, `status`; `delete_tournament()` — удаление пустого турнира (запрещено при наличии матчей — `TOURNAMENT_NOT_EMPTY` — или личных наград — `IN_USE`).
- `add_tournament_team()` проверяет, что команда не заявлена в другой лиге того же сезона (ТЗ 3.3). `remove_tournament_team()`, `update_tournament_team()` (ручной тай-брейк `tiebreak_override`, посев, проход без игры), `add_all_league_teams_to_cup()` — занести в кубок все команды лиг сезона.

**`catalog.py` — справочники админа (задача 2.1).** CRUD дивизионов, площадок и типов наград. Удаление запрещено, пока на запись ссылаются турниры, матчи или награды (ошибка `IN_USE`). Каждое изменение пишется в аудит. Для панели админа добавлены списки `list_divisions()`, `list_venues()` и `list_award_types()` (задача 4.8) с пагинацией.

**`teams.py` — команды и аккаунты.**
- `create_team()` в одной транзакции создаёт команду и пользователя `captain`: логин из транслита короткого названия (`team-sm-7`, при совпадении `-2`), случайный пароль. Пароль возвращается в открытом виде один раз, в БД хранится только хеш.
- `update_team()` — правка названия (только админ). Логин аккаунта не меняется.
- `set_captain()`, `reset_team_password()`, `set_account_active()` — капитан, сброс пароля, блокировка аккаунта.

**`auth.py` — авторизация (задача 4.1).**
- `authenticate()` — проверяет логин и пароль: неверные учётные данные → 401 `INVALID_CREDENTIALS`, заблокированный аккаунт → 403 `ACCOUNT_BLOCKED`. Для несуществующего логина пароль всё равно сверяется с фиктивным хешем, поэтому ответ не выдаёт наличие логина по времени (ТЗ, 11).
- `issue_tokens()` — пара access- и refresh-токенов с текущей версией токенов пользователя (`ver`).
- `change_password()` — проверяет старый пароль, задаёт новый (не короче `min_password_length`) и увеличивает `token_version`, отзывая все ранее выданные токены; запись в аудит.
- `get_user()` / `get_user_by_login()` — вспомогательные выборки (для `CurrentUser` и `refresh`).

**`users.py` — аккаунты судей и админов (задача 4.2).** Управление штатными аккаунтами панели админа; аккаунты команд (роль `captain`) здесь не создаются и не правятся — ими занимаются `teams.py` и эндпоинты команд (задача 4.4).
- `get_staff_user()` — аккаунт `admin`/`referee` или 404 `USER_NOT_FOUND` (аккаунт капитана сюда не попадает).
- `list_users()` — только роли `admin`/`referee`, фильтр по роли, поиск по логину и ФИО, пагинация.
- `create_user()` — логин уникален (`LOGIN_EXISTS`), роль только `admin`/`referee`, пароль генерируется `secrets` и показывается один раз; аудит `user.create` (без пароля).
- `update_user()` — ФИО и блокировка (`login` и `role` неизменяемы); аудит `user.update` или `user.block`/`user.unblock`.
- `reset_user_password()` — новый пароль один раз, `token_version += 1` (отзыв токенов); аудит `user.reset_password`.
- `audit.py` дополнен `list_audit_logs()` — журнал с фильтрами по пользователю, сущности, действию и датам.

**`players.py` — игроки.**
- `get_player()`, `find_duplicate_players()` — поиск игрока и дублей по ФИО и дате рождения.
- `create_player()` — создание игрока админом без заявки. Дубли не блокируют создание, а возвращаются вместе с игроком.
- `update_player()` — правка ФИО и даты рождения. При `team_id` (аккаунт команды) — только игрока своего состава. Признак «легионер» меняется только через `legionnaires.set_legionnaire`.
- `set_shirt_number()` — номер игрока в заявке команды (поле `squad_membership.shirt_number`).

**`squads.py` — составы, «низкоуровневые» операции с членством.**
- `lock_team()` делает `SELECT … FOR UPDATE` строки команды. Это очередь: две параллельные операции с одной командой выполняются по одной. Без этого можно было бы одновременно провести двух легионеров.
- `add_player_to_team()` — свободного агента в команду.
- `transfer_player()` — закрыть старое членство и открыть новое со ссылкой на старое.
- `release_player()` — исключение. Закрывает членство с `release`, вычищает игрока из незакрытых составов на будущие матчи, а заявки `transfer`, ожидающие согласия бывшей команды, превращает в `return` на рассмотрение админа (правило ТЗ 6.3).
- `undo_release()` — отмена исключения (только админ). Если исключение было в прошлом сезоне, а текущий сезон уже открыт, старое членство не переоткрывается: в текущем сезоне создаётся новое членство той же команды со способом прихода `return`.

**`legionnaires.py` — лимит «не больше одного легионера».** Две проверки разной строгости:
- `ensure_can_apply_for_legionnaire()` — при подаче заявки. Учитывает и текущий состав, и нерассмотренные заявки на легионеров.
- `ensure_roster_has_room()` — при проведении заявки. Учитывает только фактический состав, потому что проводимая заявка сама занимает место «заявки на легионера».
- `get_legionnaire_slot()` — то же состояние для интерфейса, чтобы заранее заблокировать кнопку.

**`applications.py` — подача и отмена заявок.** `submit_application()` проверяет по очереди:
1. Трансферное окно.
2. Блокировка команды.
3. Для `new_player` — поиск дублей по ФИО и дате рождения. Если игрок найден, система подсказывает подать `return` или `transfer` (свободный дубль — код `PLAYER_DUPLICATE_FREE_AGENT`, игрок в команде — `PLAYER_ALREADY_IN_TEAM`). Одновременно проверяется, что на того же человека нет нерассмотренной заявки `new_player` (`PLAYER_HAS_PENDING_APPLICATION`).
4. Для существующего игрока — нет ли уже заявки и подходит ли статус игрока (свободен для `return`, в другой команде для `transfer`).
5. Лимит легионеров.

Для панели админа добавлены `ApplicationRow`, `get_application_row()` и `list_applications()` — заявки с сезоном, командой, прежней командой и игроком, с фильтрами по статусу, типу, команде и сезону и пагинацией (задача 4.6).

Начальный статус: `transfer` → `awaiting_consent` (ждёт согласия прежней команды), остальные → `pending` (ждут админа).

**`application_decisions.py` — решения по заявкам.**
- `approve_application()` / `reject_application()` — решение админа.
- `consent_transfer()` — согласие прежней команды, сразу проводит переход.
- `decline_transfer()` — отказ, заявка уходит к админу (`consent_declined`).
- Внутренняя `_execute()` проводит заявку через функции `squads.py`: создаёт игрока, добавляет в команду или переводит.

Жизненный цикл заявки целиком:

```
new_player / return:   pending ──админ──► approved / rejected
                          └──команда──► cancelled

transfer:  awaiting_consent ──прежняя команда согласна──► approved (переход проведён)
                │      └──отказ──► consent_declined ──админ──► approved / rejected
                ├──админ──► approved / rejected
                ├──команда-заявитель──► cancelled
                └──игрока исключили──► становится return / pending
```

**`standings.py` — таблица лиги.** Разделён на две части:
- `build_standings()` — чистая функция без БД: на входе список команд и результатов, на выходе таблица. Порядок мест:
  1. очки;
  2. мини-таблица личных встреч (рекурсивно, если часть команд разделилась);
  3. разница мячей;
  4. забитые;
  5. ручное решение админа.
- `to_result()` переводит матч в результат с учётом технических результатов (5:0 или «поражение обеим» с 0:5 для каждой).
- `get_standings()` загружает данные из БД и вызывает чистую функцию.

Такое разделение позволяет тестировать сложные тай-брейки без базы.

**`stats.py` — статистика игроков.** `compute_stats()` выполняет несколько агрегирующих запросов по матчам (`finished` без технического результата) и раскладывает итог в словарь `(игрок, турнир) → PlayerStats`. При заданном `player_id` учитываются только матчи, где игрок выходил на поле (задача 3.7). Из этого же словаря получаются:
- статистика игрока за всё время (`fold`);
- разбивка по турнирам;
- рейтинги лидеров (`get_leaders` и `rank_players`: равные значения делят место).

Поправка из архива (задача 5.0): `services/archive_stats.py` — `set_stats_adjustment()` (идемпотентная запись — при повторном импорте обновляет), `get_stats_adjustments()` и `apply_adjustment(s)` читают/применяют таблицу `player_stats_adjustment` (модель `ArchivePlayerStat`). Поправка прибавляется только к итогу за всё время (`fold` в `get_player_stats_report` для `total`, `get_leaders` при `season_id=None и tournament_id=None`); разбивки по сезонам и турнирам, лидеры турнира, статистика команды в турнире и награды считаются без неё. `mvp`, `clean_sheets` и `goalkeeper_games` поправка не затрагивает.

**`bracket.py` — математика сетки кубка и её хранение в БД.**
Чистая часть (без БД):
- `bracket_size` — ближайшая степень двойки.
- `slot_seed_order` — стандартная расстановка (1 против P, 2 против P−1…).
- `rating_key` — сила команды для посева.
- `pick_bye_teams` — кто проходит без игры.
- `plan_bracket` — итоговый список матчей всех раундов.

Работа с БД (задачи 2.8, 2.9):
- `load_cup_teams` и `bye_priority` — данные для посева (дивизион команды в текущем сезоне, дивизион и место в прошлом) и приоритет мест без игры (победители прошлого сезона, таблица Лиги инженеров).
- `generate_bracket` — записывает посев и матчи в БД; повторно, пока не начался первый раунд (`BRACKET_LOCKED`).
- `update_bracket_slot` — ручная правка пары до начала первого раунда.
- `match_winner` и `advance_winner` — продвижение победителя после закрытия протокола: слот `ceil(s/2)`, финал → победитель турнира, `both_lose` → соперник проходит без игры (`cancelled`).
- `retract_winner` — откат продвижения при повторном открытии протокола (`NEXT_ROUND_PLAYED`, если следующий матч закрыт).

**`schedule.py` — расписание лиги (3.7).**
- `round_robin()` — чистая функция: круговое расписание методом кругов. При нечётном числе команд добавляется фиктивная команда (её пара — выходной). Хозяева чередуются, во втором круге команды меняются местами.
- `generate_league_schedule()` — только для лиги (`NOT_A_LEAGUE`): берёт команды турнира и `rounds_count`, создаёт матчи `scheduled`. Если расписание уже есть — `SCHEDULE_EXISTS`; `replace=True` пересоздаёт, пока не сыгран ни один матч. Без `start_at` матчи создаются без даты.
- `create_match()` — ручное создание матча админом: турнир и тур обязательны, команды (если указаны) должны участвовать в турнире и различаться, площадка проверяется.
- `update_match()`, `postpone_match()`, `cancel_match()` — правка админом; закрытый протокол → `PROTOCOL_CLOSED`.

**`protocol.py` — протокол матча (задачи 2.5–2.7).**
- `set_lineup()` — полная замена состава команды. Каждый игрок должен состоять в команде на дату матча (дата `scheduled_at` в `settings.timezone`), ровно один вратарь, без повторов. Протокол должен быть открыт (`PROTOCOL_CLOSED`), матч не отменён. При `captain_team_id` аккаунт команды меняет только свой состав, но в любое время, пока протокол не закрыт — в том числе после начала матча (ТЗ, раздел 14 п. 8).
- `set_events()` — замена событий. Игрок и ассистент — из состава; ассистент только для голов (`goal`/`penalty_goal`). `team_id` события берётся из состава, у автогола хранится команда игрока, а гол идёт сопернику.
- `set_result()` — счёт, пенальти и MVP (снимает технический результат). `set_technical_result()` — автосчёт 5:0/0:5, `both_lose` или снятие результата.
- `close_protocol()` — проверки раздела 8 (счёт = событиям с учётом автоголов, вратарь в каждом составе, MVP из состава, правила пенальти), затем `status = finished`, `protocol_status = closed`. После фиксации результата вызывает `bracket.advance_winner()` (кубок), `supercup.record_supercup_winner()` (суперкубок) и `tournament_status.update_status_after_close()`. `reopen_protocol()` возвращает матч в `scheduled`/`open`, откатывая продвижение (`bracket.retract_winner`, `supercup.retract_supercup_winner`) и возвращая статус турнира в `ongoing`.
- Судьи: `assign_referee()` (только роль `referee`), `unassign_referee()`, `ensure_referee_assigned()`.

**`supercup.py` — суперкубок (3.5, задача 2.10).**
- `determine_supercup_participants()` — победитель Кубка и победитель Лиги инженеров; если это одна команда — вместо неё 2-е место Лиги инженеров. Лига и кубок должны быть `finished` (`TOURNAMENTS_NOT_FINISHED`). Турнир суперкубка создаётся автоматически; матч создаётся или обновляется.
- `set_supercup_participants()` — ручная правка админом (закрытый протокол → `PROTOCOL_CLOSED`).
- `record_supercup_winner()` / `retract_supercup_winner()` — победитель после закрытия протокола и снятие при повторном открытии.

**`tournament_status.py` — статус турниров и победители (3.3–3.5, задача 2.11).**
- `update_status_after_close()` — после закрытия протокола `planned → ongoing`; лига → `finished`, когда все матчи `finished`/`cancelled`, победитель — 1-е место таблицы.
- `update_status_after_reopen()` — возвращает `ongoing`, у лиги снимает победителя.
- `finish_tournament()` и `set_winner()` — ручное завершение турнира и назначение победителя админом.

**`history.py` — история перемещений, титулы и личные награды (задача 2.12).**
- `get_player_history()` собирает события из членства: «Заявлен в команду» (первое появление), «Переход: X → Y» (X — из ссылки на прежнее членство), «Покинул команду» (исключение) и «Вернулся в лигу». Перенос в новый сезон и завершение сезона событиями не показываются, вторая половина перехода — тоже. Текст формирует фронтенд, сервис отдаёт тип события и команды (по датам от старых к новым).
- `get_player_titles()` — призовые места команды игрока, за которую он выходил на поле (`match_lineup`): в лигах 1–3 места по таблице (`Trophy.place`), в кубке и суперкубке — только победа; `get_team_trophies()` — те же призовые места команды.
- CRUD личных наград `player_award` для админа и выборки по игроку и по сезону (ручные награды). Для панели админа добавлен `list_player_awards()` с фильтрами сезон/игрок/турнир/команда и пагинацией (задача 4.8).

**`awards.py` — автоматические личные награды «на лету» (раздел 7, задача 2.18).** Награды не хранятся в БД: `get_tournament_awards()`, `get_season_awards()`, `get_player_awards()` считают три категории (лучший бомбардир, лучший ассистент, лучший по «гол+пас») по завершённым лигам и кубку из `compute_stats` + `rank_players`. При равном показателе выше игрок с меньшим числом игр; при нулевом показателе награды нет. Возвращается `AutoAward` (турнир, сезон, игрок, команда, категория, значение, игры); текст формирует фронтенд. Для профиля игрока `get_player_awards()` берёт только завершённые лиги и кубок, где игрок играл, и считает лидеров лишь по категориям с ненулевым показателем игрока (задача 3.7) — так `GET /players/{id}` укладывается в цель 300 мс.

**`queries.py` — выборки для публичных страниц (задача 2.13).** Только чтение: матчи с фильтрами (сезон, турнир, тур, команда, даты, статус) и сортировкой по дате (`order`), с пагинацией, ближайшие и последние матчи команды, последние матчи игрока, заявка команды на сезон (для текущего — активные, для прошлого — все), текущий дивизион команды, текущая команда игрока или «свободный агент», капитанство игрока, статистика команды в турнире (строка таблицы и лидеры команды). Для статистики команды в `stats.py` добавлен фильтр `team_id`. Для страницы сезона (задача 3.1) добавлены `list_seasons` (список сезонов с пагинацией), `get_season_tournaments` (турниры сезона с дивизионом и победителем) и `get_season_awards_overview` (личные награды сезона одним списком: автоматические из `awards.py` и ручные из `history.py`). Для страниц турнира, матча и команды (задачи 3.2–3.4) добавлены `list_tournament_teams` (участники с посевом), `get_bracket_matches` (матчи сетки по раундам и слотам), `get_tournament_leaders` (лидеры по голам, передачам и «гол+пас»), `get_match_detail` (составы, события, судьи, MVP), `list_teams` (поиск по названию и короткому названию), `get_team_captain`, `collect_match_rows` (догрузка турнира, команд и площадки для списков) и `load_teams`. Для страниц игроков, статистики и главной (задачи 3.5–3.6) добавлены `list_players` (поиск по ФИО и фильтр `free_agent`), `list_player_matches` (пагинация матчей игрока), `get_player_stats_report` (итог, по сезонам и по турнирам), `get_player_awards_overview` (авто и ручные награды игрока), `get_stats_leaders` (рейтинг с фильтром сезон/турнир), `list_recent_matches`/`list_upcoming_matches` и `get_home_season` (текущий сезон, иначе последний). Для панелей капитана и судьи (задачи 4.9–4.12) добавлены `get_active_squad` (текущий состав команды), `get_match_team_squad` (заявка команды на дату матча), `list_team_open_matches` (матчи команды с открытым протоколом), `list_referee_matches` (назначенные судье матчи) и `search_players_for_application` (поиск игроков для заявок `return`/`transfer` с текущей командой и признаком «свободный агент»).

**`files.py` — изображения и документы (задача 2.14).** Изображения (`JPG/PNG/WebP`, до 5 МБ) проверяются по содержимому через Pillow и кладутся в `media/teams/...` или `media/players/...`; при замене сервис возвращает путь прежнего файла, а удаляет его вызывающий код после `commit`. Документы заявок (`PDF/JPG/PNG`, до 10 МБ, до 5 на заявку) проверяются по сигнатуре (`%PDF-`) и лежат в `private/applications/{id}/`; скачать их может только админ или подавшая команда. Лимиты — в `config.py`.

## 6. Как проходит HTTP-запрос

Публичный слой наполнен с задач этапа 3. Роутеры лежат в `app/api/` (`health.py`, `auth.py`, `public/seasons.py`, `public/tournaments.py`, `public/matches.py`, `public/teams.py`, `public/players.py`, `public/stats.py`, `public/home.py`, `admin/users.py`, `admin/audit.py`, `admin/seasons.py`, `admin/divisions.py`, `admin/venues.py`, `admin/teams.py`, `admin/players.py`, `admin/squads.py`, `admin/applications.py`, `admin/tournaments.py`, `admin/matches.py`, `admin/awards.py`, `captain/team.py`, `captain/applications.py`, `captain/matches.py`, `referee/matches.py`) и подключаются в `app/api/router.py` под префиксом `/api/v1`. Схемы — в `app/schemas/`: `common.py` даёт общий постраничный ответ `Page[T]` (`items`, `total`, `limit`, `offset`), формат ошибки `ErrorResponse` и `MediaFileOut`; `season.py` — сезоны и краткие ссылки (`TeamRef`, `DivisionRef`, `TournamentRef`, `PlayerRef`); `tournament.py` — турнир, таблица, сетка, лидеры и админские схемы турниров/участников; `match.py` — списки матчей, страница матча и админские схемы матчей/протокола, а также схемы панелей судьи и капитана (`RefereeMatchDetail`, `SquadCandidatePlayer`, `TeamSquadCandidates`, `CaptainLineupOut`); `team.py` — команды, заявка, трофеи, админские схемы команд и схемы панели капитана (`CaptainTeamOut`, `CaptainSquadPlayer`); `player.py` — игроки, статистика, история, админские схемы игроков и `PlayerSearchItem`; `home.py` — главная; `user.py` — аккаунты судей и админов; `audit.py` — журнал аудита; `catalog.py` — дивизионы, площадки и типы наград; `application.py` — заявки, документы и схемы подачи заявки капитаном (`ApplicationCreate`, `LegionnaireSlotOut`, `TransferDeclineRequest`); `squad.py` — прямые операции с составами; `award.py` — ручные личные награды. Общие зависимости `Pagination` (`limit` 1..100, `offset`), `AdminUser` (роль `admin`), `CaptainTeam` (команда аккаунта) и `RefereeUser` (роль `referee`) живут в `app/api/deps.py`. Мапперы `MatchListItem`/`to_match_item` (в `public/matches.py`) и `MatchDetail` собирают ответ из датаклассов `queries.py`. Общие сборки ответов, которые используют несколько панелей, вынесены в `app/api/mappers.py`: `application_list_item` (заявки — админ и капитан) и `tournament_bracket` (сетка кубка — публичный API и админ).

Как устроен публичный `GET /seasons/{id}`:

```
GET /api/v1/seasons/12
  │
  ├─ SessionDep (deps.py)                    → открыта сессия БД
  ├─ seasons.get_season(12)                  → сезон или 404 ({"detail": {"code": "SEASON_NOT_FOUND", ...}})
  ├─ queries.get_season_tournaments(12)      → турниры с дивизионом и победителем
  ├─ queries.get_season_awards_overview(12)  → личные награды (авто + ручные) одним списком
  └─ ответ 200 (схема SeasonDetail)
```

Ниже — пример, который появится на этапе 4. Он показывает, как ляжет авторизация поверх тех же сервисов.

Пример: капитан исключает игрока.

```
POST /api/v1/captain/players/42/release   (Authorization: Bearer <access>)
  │
  ├─ SessionDep (deps.py)   → открыта сессия БД
  ├─ CurrentUser            → токен декодирован, ver сверен, роль = captain, team_id = 7
  │
  ├─ squads.release_player(session, 42, actor_id=user.id, team_id=7)
  │     ├─ найти открытое членство игрока, проверить, что оно в команде 7
  │     ├─ lock_team(7)
  │     ├─ закрыть членство (left_via = release)
  │     ├─ удалить игрока из будущих незакрытых составов
  │     ├─ ожидающие transfer → return/pending
  │     └─ log_action(...)  → audit_log
  │
  ├─ session.commit()        → всё зафиксировано разом
  └─ ответ 200 (или {"detail": {"code": ..., "message": ...}} при ошибке)
```

Авторизация уже есть: роутер `app/api/auth.py` (`/auth/login`, `/auth/refresh`, `/auth/me`, `/auth/change-password`), а зависимости `CurrentUser`, `require_role(...)` и `CaptainTeam` — в `app/api/deps.py`. На их основе строятся панели `/captain`, `/referee`, `/admin`.

Про транзакции: сервис не завершает транзакцию, это делает эндпоинт — строкой `await session.commit()` после вызова сервиса. Клиент не должен получить `200` раньше фиксации, поэтому `commit` написан явно, а не спрятан в зависимость с `yield`.

## 7. Безопасность: как задуманы токены

- При входе выдаются два JWT: access (30 минут) и refresh (14 дней).
- В каждом токене есть `ver` — копия `user.token_version` на момент выдачи.
- При смене или сбросе пароля `token_version` увеличивается. Старые токены с прежним `ver` становятся недействительными, хотя срок их действия ещё не истёк. Так выполняется требование ТЗ «после смены пароля старые refresh-токены перестают действовать» без хранения списка выданных токенов.
- Эндпоинты `/auth/*` реализованы (задача 4.1): `POST /auth/login` выдаёт пару токенов, `POST /auth/refresh` сверяет `ver` с `user.token_version` и `is_active`, `GET /auth/me` отдаёт профиль, `POST /auth/change-password` меняет пароль и отзывает все токены (клиент входит заново). Access-токен тоже проверяет `ver`, поэтому сброс пароля админом (`teams.reset_team_password`) сразу закрывает доступ.

## 8. Миграции (`migrations/`, `alembic.ini`)

- Схема БД описывается в моделях, а Alembic генерирует по ним миграции.
- Миграции: `…_initial_schema.py` (все таблицы, расширение `btree_gist`), `…_match_referee_name_and_schedule_indexes.py` (`match.referee_name` для архивных судей, индексы `match (tournament_id, round)` и `match_lineup (team_id, match_id)`), `…_pending_new_player_application_unique.py` (частичный уникальный индекс нерассмотренных заявок `new_player`, задача 2.4), `…_match_lineup_shirt_number_range.py` (CHECK `match_lineup.shirt_number` 0..999, задача 4.6) и `…_match_shootout.py` (таблица `match_shootout` — серия пенальти поигроково; снята верхняя граница `match_event.minute` 60 и ослаблены уникальные ограничения турниров для импорта архива).
- `env.py` берёт адрес БД из `settings`, а не из `alembic.ini`. Другую базу можно указать так: `alembic -x db_url=... upgrade head`.
- Рабочий цикл при изменении модели:
  ```
  alembic revision --autogenerate -m "описание"
  # проверить сгенерированный файл
  alembic upgrade head
  alembic check   # убедиться, что модели и миграции совпадают
  ```

## 9. Тесты (`tests/`)

| Файл | Назначение |
|---|---|
| `conftest.py` | Инфраструктура (подробно ниже). |
| `factories.py` | Быстрое создание тестовых данных: `make_season`, `make_team`, `make_player`, `make_membership`, `make_match`… Делают `flush`, но не `commit`. |
| `helpers.py` | `expect_integrity_error` — проверить, что БД отвергла запись из-за ограничения. |
| `test_db_*.py` | Проверяют сами ограничения БД: членства не пересекаются, один вратарь и т.д. |
| `test_<сервис>.py` | Бизнес-правила каждого сервиса (например, `test_seasons.py`, `test_tournaments_service.py`, `test_players_service.py`, `test_schedule_service.py`, `test_protocol_service.py`, `test_catalog.py`, `test_history.py`, `test_queries.py`, `test_files.py`, `test_auth_service.py`, `test_users_service.py`, `test_audit.py`). Отдельно: `test_bracket.py`/`test_bracket_plan.py` — чистая логика сетки, `test_bracket_db.py` — сетка в БД, `test_bracket_advance.py` — продвижение победителя, `test_supercup.py`, `test_tournament_status.py`, `test_awards.py` — автоматические награды, `test_season_flow.py` — сквозной сценарий сезона. |
| `api/` | Тесты API (`test_public_seasons.py`, `test_public_tournaments.py`, `test_public_matches.py`, `test_public_teams.py`, `test_public_players.py`, `test_public_stats.py`, `test_public_home.py` — публичная часть; `test_auth.py` — авторизация; `test_admin_users.py`, `test_admin_audit.py`, `test_admin_seasons.py`, `test_admin_catalog.py`, `test_admin_teams.py`, `test_admin_players.py`, `test_admin_squads.py`, `test_admin_applications.py`, `test_admin_tournaments.py`, `test_admin_protocol.py`, `test_admin_awards.py` — панель админа; `test_captain_team.py`, `test_captain_applications.py`, `test_captain_matches.py` — панель капитана; `test_referee_matches.py` — панель судьи; `test_permissions.py` — права по всему API и покрытие аудитом; `conftest.py` — сброс ограничителя частоты входа). |

Как устроен `conftest.py`:
- Фикстура `engine` один раз за прогон пересоздаёт схему тестовой БД (`bauman_league_test`) прямо из моделей (`create_all`), а не через миграции. Поэтому отдельная проверка `alembic check` тоже важна.
- Фикстура `session` открывает внешнюю транзакцию и откатывает её после теста. Каждый тест начинает с чистой базы, и прогон быстрый: 758 тестов примерно за 108 секунд.
- Фикстура `client` — HTTP-клиент к приложению. С задачей 3.1 `get_session` приложения переопределён на сессию теста (`app.dependency_overrides`), поэтому клиент работает с тестовой БД и видит данные фабрик; есть и фикстура `api` (клиент и сессия теста вместе).

## 10. Скрипты, настройки, запуск

- `scripts/create_admin.py` создаёт первого админа: `python -m scripts.create_admin --login admin`. Других способов создать первого пользователя нет, все остальные аккаунты создаёт админ.
- `scripts/seed.py` наполняет БД тестовыми данными: `python -m scripts.seed` (при необходимости `--reset` очистит таблицы с подтверждением, `--yes` — без вопроса). Создаёт 3 дивизиона, 30 команд с аккаунтами, составы, площадки, судью; прошлый сезон полностью сыгран, текущий идёт. Логины и пароли команд пишутся в `seed_credentials.csv` (в `.gitignore`).
- `scripts/perf_seed.py` (задача 3.7) готовит данные для замеров производительности: `python -m scripts.perf_seed --reset --yes` создаёт 20 сезонов (2017 весна … 2026 осень) и ~3300 матчей через те же сервисы, что и `seed.py` (прошлые сезоны доиграны, текущий идёт). Флаг `--seasons N` меняет число сезонов.
- `scripts/perf_check.py` (задача 3.7) замеряет публичные эндпоинты через httpx и печатает p50/p95/max: `python -m scripts.perf_check` бьёт по запущенному серверу (`--base-url`, по умолчанию `http://127.0.0.1:8000`), `--in-process` — напрямую через ASGI. Цель ТЗ — p95 < 300 мс. Таблица замеров записана в `implemented.md`.
- `.env` хранит секреты (пароль БД, `JWT_SECRET`) и в git не попадает. `.env.example` — образец.
- `pyproject.toml` содержит зависимости (`pip install -e '.[dev]'`) и настройки pytest (асинхронный режим, общий event loop на сессию).
- Запуск:
  ```
  cd backend && source .venv/bin/activate
  alembic upgrade head
  uvicorn app.main:app --reload
  ```
  Затем открыть http://127.0.0.1:8000/docs.

## 11. Коротко: как держать в голове

1. **Данные** (`models/`): сезоны → турниры → матчи. Команды и игроки связаны через **периоды членства**. Заявки — отдельные объекты со статусами.
2. **Правила** (`services/`): каждая операция лиги — одна функция. Она проверяет условия, меняет данные, пишет аудит и бросает `AppError` при нарушении. Транзакцию она не завершает.
3. **Защита от ошибок на уровне БД**: важнейшие правила (одна команда у игрока в каждый момент, одна заявка на игрока, один вратарь, один капитан) продублированы ограничениями PostgreSQL.
4. **Таблицы и статистика вычисляются** из матчей, а не хранятся. Исключение — поправка статистики из импорта архива (`player_stats_adjustment`), которая прибавляется только к итогам за всё время.
5. **Дальше по плану**: сервисы этапа 2 завершены (включая `seed` и порог покрытия); публичные эндпоинты этапа 3 готовы (сезоны, турниры, матчи, команды, игроки, `GET /stats/leaders` и `GET /home`); задача 3.7 (производительность) выполнена — замеры на 20 сезонах показали, что после оптимизации профиля игрока все публичные эндпоинты укладываются в 300 мс. Задача 4.1 (авторизация) выполнена: вход, refresh, профиль, смена пароля, зависимости прав и ограничение частоты входа. Задачи 4.2–4.8 (панель админа) выполнены: аккаунты судей и админов и журнал аудита, сезоны и трансферные окна, дивизионы, площадки, команды и аккаунты, игроки и прямые операции с составами, заявки, турниры/расписание/сетка/суперкубок, протоколы/судьи/награды. Задачи 4.9–4.12 (панели капитана и судьи) выполнены. Задача 4.13 (проверка прав по всему API и покрытие аудитом) выполнена — этапы 1–4 ТЗ закрыты. Дальше — импорт архива (этап 5) и frontend.
