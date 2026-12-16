# Бауманская футбольная лига

Сайт студенческой футбольной лиги МГТУ им. Н. Э. Баумана.

- Техническое задание — [`docs/TZ.md`](docs/TZ.md)
- План работ — [`docs/plan.md`](docs/plan.md)
- Что уже реализовано — [`docs/implemented.md`](docs/implemented.md)

- `backend/` — REST API (FastAPI, SQLAlchemy 2.0 async, PostgreSQL, Alembic)
- `frontend/` — будет на этапе 6

## Статус

Готово (этапы 1–4 ТЗ и план исправлений): модели и миграции, сервисы лиги (заявки, переходы,
исключения, легионеры, таблица, статистика, сетка кубка, суперкубок), публичное API, авторизация
и панели админа, капитана и судьи. Осталось: импорт архива со старого сайта (этап 5) и frontend
(этапы 6–7).

## Запуск backend (без Docker)

### 1. База данных (один раз)

PostgreSQL ставится из репозитория Ubuntu: `sudo apt install postgresql`.

```bash
# пользователь и две БД: рабочая и тестовая
sudo -u postgres createuser --pwprompt bauman
sudo -u postgres createdb -O bauman bauman_league
sudo -u postgres createdb -O bauman bauman_league_test

# расширение btree_gist (нужно для ограничения "игрок не в двух командах одновременно")
sudo -u postgres psql -d bauman_league -c "CREATE EXTENSION IF NOT EXISTS btree_gist;"
sudo -u postgres psql -d bauman_league_test -c "CREATE EXTENSION IF NOT EXISTS btree_gist;"
```

Если пользователь `bauman` уже создан, а пароль забыт:

```bash
sudo -u postgres psql -c "ALTER USER bauman WITH PASSWORD 'новый_пароль';"
```

### 2. Окружение Python

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

### 3. Настройки

```bash
cp .env.example .env
```

В `.env` заменить `CHANGE_ME`: пароль БД в `DATABASE_URL` / `TEST_DATABASE_URL` и `JWT_SECRET`:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

### 4. Миграции и запуск

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

- API: http://127.0.0.1:8000/api/v1
- Swagger: http://127.0.0.1:8000/docs
- Проверка: `GET /api/v1/health`, `GET /api/v1/health/db` (доступность БД)
- Авторизация: `POST /api/v1/auth/login` (access на 30 мин + refresh на 14 дней), `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`, `POST /api/v1/auth/change-password` (смена пароля отзывает все токены — вход заново)

### Тесты

```bash
pytest
```

## Структура backend

```
backend/
├── app/
│   ├── api/        # роутеры FastAPI, зависимости (deps.py) и общие мапперы (mappers.py)
│   ├── core/       # настройки, БД, безопасность (JWT, пароли), ошибки
│   ├── models/     # SQLAlchemy-модели
│   ├── schemas/    # Pydantic-схемы
│   ├── services/   # бизнес-логика
│   └── main.py
├── migrations/     # Alembic
├── tests/
├── media/          # публичные файлы (логотипы, фото) — не в git
├── private/        # документы заявок — не в git, наружу не раздаются
└── pyproject.toml
```

### Соглашения кода

- **Транзакции.** Сервисы (`app/services/`) делают `flush`, но не `commit`. Эндпоинт, который меняет данные, сам вызывает `await session.commit()` после вызова сервиса. Явный `commit` выбран вместо `commit` в зависимости с `yield`: порядок выхода из таких зависимостей относительно отправки ответа менялся между версиями FastAPI, а клиент не должен получить `200` до фиксации транзакции. Сессия берётся через `SessionDep` из `app/api/deps.py`.
- **Ошибки.** Сервисы бросают `AppError` с кодом. Любой ответ об ошибке выглядит как `{"detail": {"code": "...", "message": "..."}}`: обработчики в `app/core/errors.py` приводят к этому виду ошибки валидации (422, с полями), `HTTPException` и нарушение ограничений БД (409).
- **Аудит.** Каждое изменение пишется в `audit_log` через `services.audit.log_action` в той же транзакции: если операция откатилась, записи аудита тоже не будет.
- **Ограничение частоты входа.** Счётчик неудачных попыток ведётся в памяти процесса (`app/core/rate_limit.py`): ключ — пара «IP клиента + логин», по умолчанию 5 попыток за 5 минут, при превышении — 429 `TOO_MANY_ATTEMPTS` (ТЗ, раздел 11). Протухшие отметки и пустые ключи удаляются при каждой операции. Это рассчитано на один процесс uvicorn: при запуске нескольких воркеров (этап 8) счётчик нужно вынести в общее хранилище.
- **Токены.** Access-токен (30 минут) и refresh-токен (14 дней) — JWT с полем `ver` (копия `user.token_version`). Смена или сброс пароля увеличивают `token_version`, поэтому старые токены перестают действовать, хотя срок их действия ещё не истёк. Права проверяются на каждом запросе через зависимости `CurrentUser`, `require_role(...)`, `CaptainTeam` (`app/api/deps.py`).
