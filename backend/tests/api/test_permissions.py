"""Проверка прав по всему API и покрытия аудитом (ТЗ, 4.3, 11; задача 4.13).

Маршруты берутся из `app.routes`, поэтому новый эндпоинт панели без защиты прав или без записи
в аудит сразу роняет прогон.

Две проверки:
1. Каждый эндпоинт `/admin`, `/captain`, `/referee` для гостя отвечает 401, для «чужой» роли —
   403, для своей роли проходит авторизацию (не 401). Ресурсные 403/404/422 допустимы.
2. Каждый изменяющий эндпоинт панели указан в карте `ENDPOINT_AUDIT_ACTIONS`, а все действия из
   карты реально встречаются в сервисах (`log_action`).
"""

import ast
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from app import services as app_services
from app.core.config import settings
from app.core.security import create_token
from app.main import app
from app.models import User
from app.models.enums import UserRole
from tests.conftest import Api
from tests.factories import make_team

# Методы, которые меняют данные (для проверки аудита).
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Префиксы панелей и роль, которой они доступны (ТЗ, 4.3).
PANEL_ROLES = {
    "/admin": UserRole.ADMIN,
    "/captain": UserRole.CAPTAIN,
    "/referee": UserRole.REFEREE,
}

# Подстановка вместо path-параметров: заведомо несуществующий id. Так «своя» роль получает
# штатные 404/422 и не задевает реальные записи из тестовой БД.
PLACEHOLDER_ID = 10**9


def _strip_api_prefix(path: str) -> str:
    prefix = settings.api_prefix
    return path[len(prefix):] if path.startswith(prefix) else path


def _iter_api_routes(routes, prefix: str = ""):
    """Все маршруты приложения как пары (method, path).

    В актуальном FastAPI `include_router` оставляет вложенный роутер (`_IncludedRouter`), а не
    плоский список, поэтому обходим рекурсивно. Плоский вариант (старые версии) тоже поддержан.
    """
    for route in routes:
        nested = getattr(route, "original_router", None)
        if nested is not None:
            include_prefix = getattr(route.include_context, "prefix", "")
            yield from _iter_api_routes(nested.routes, prefix + include_prefix)
            continue
        methods = getattr(route, "methods", None)
        path = getattr(route, "path", None)
        if not methods or path is None:
            continue
        for method in sorted(methods - {"HEAD", "OPTIONS", "TRACE"}):
            yield method, prefix + path


def _panel_of(path: str) -> str | None:
    for panel in PANEL_ROLES:
        if path == panel or path.startswith(panel + "/"):
            return panel
    return None


def _panel_routes() -> list[tuple[str, str]]:
    routes = []
    for method, full_path in _iter_api_routes(app.routes):
        path = _strip_api_prefix(full_path)
        if _panel_of(path) is not None:
            routes.append((method, path))
    return sorted(routes)


# Все маршруты панелей, обнаруженные в приложении (108 на момент задачи 4.13).
PROTECTED_ROUTES = _panel_routes()


def _expected_role(path: str) -> UserRole:
    panel = _panel_of(path)
    assert panel is not None, path
    return PANEL_ROLES[panel]


def _request_url(path: str) -> str:
    return settings.api_prefix + re.sub(r"\{[^}]+\}", str(PLACEHOLDER_ID), path)


def _json_body(method: str) -> dict | None:
    return {} if method in MUTATING_METHODS else None


@dataclass(frozen=True)
class Actor:
    role: UserRole
    header: str


@dataclass(frozen=True)
class Actors:
    captain: Actor
    referee: Actor
    admin: Actor

    def all(self) -> tuple[Actor, ...]:
        return (self.captain, self.referee, self.admin)


async def _make_actor(session, role: UserRole, *, login: str, team=None) -> Actor:
    """Пользователь-актёр и access-токен.

    Пароль не проверяется (входим готовым токеном), поэтому bcrypt не нужен: в `password_hash`
    кладётся заглушка. Это важно для скорости — актёры создаются в каждом параметризованном тесте.
    """
    user = User(
        login=login,
        password_hash="not-used",
        role=role,
        team_id=team.id if team is not None else None,
    )
    session.add(user)
    await session.flush()
    token = create_token(user.id, "access", token_version=user.token_version)
    return Actor(role=role, header=f"Bearer {token}")


@pytest.fixture
async def actors(api: Api) -> Actors:
    team = await make_team(api.session)
    return Actors(
        captain=await _make_actor(
            api.session, UserRole.CAPTAIN, login="perm-captain", team=team
        ),
        referee=await _make_actor(api.session, UserRole.REFEREE, login="perm-referee"),
        admin=await _make_actor(api.session, UserRole.ADMIN, login="perm-admin"),
    )


@pytest.mark.parametrize(
    ("method", "path"),
    PROTECTED_ROUTES,
    ids=[f"{method} {path}" for method, path in PROTECTED_ROUTES],
)
async def test_panel_endpoint_rights(
    api: Api, actors: Actors, method: str, path: str
) -> None:
    """Гость — 401, чужая роль — 403, своя роль проходит авторизацию (ТЗ, 4.3)."""
    url = _request_url(path)

    guest = await api.client.request(method, url, json=_json_body(method))
    assert guest.status_code == 401, f"гость {method} {path}: {guest.status_code} {guest.text}"
    assert guest.json()["detail"]["code"] == "UNAUTHORIZED"

    expected = _expected_role(path)
    for actor in actors.all():
        response = await api.client.request(
            method, url, headers={"Authorization": actor.header}, json=_json_body(method)
        )
        if actor.role == expected:
            # Своя роль проходит авторизацию; ресурсные 403/404/422 здесь допустимы.
            assert response.status_code != 401, (
                f"{actor.role.value} {method} {path}: {response.status_code} {response.text}"
            )
        else:
            assert response.status_code == 403, (
                f"{actor.role.value} {method} {path}: {response.status_code} {response.text}"
            )
            assert response.json()["detail"]["code"] == "FORBIDDEN"


# Карта «изменяющий эндпоинт панели → действия аудита» (ТЗ, 11). Если добавить изменяющий
# эндпоинт и не внести его сюда, тест полноты ниже упадёт — новый код не останется без аудита.
ENDPOINT_AUDIT_ACTIONS: dict[tuple[str, str], frozenset[str]] = {
    # --- админ: пользователи ---
    ("POST", "/admin/users"): frozenset({"user.create"}),
    ("PATCH", "/admin/users/{user_id}"): frozenset(
        {"user.update", "user.block", "user.unblock"}
    ),
    ("POST", "/admin/users/{user_id}/reset-password"): frozenset({"user.reset_password"}),
    ("DELETE", "/admin/users/{user_id}"): frozenset({"user.delete"}),
    # --- админ: сезоны и трансферные окна ---
    ("POST", "/admin/seasons"): frozenset({"season.create"}),
    ("PATCH", "/admin/seasons/{season_id}"): frozenset({"season.update"}),
    ("DELETE", "/admin/seasons/{season_id}"): frozenset({"season.delete"}),
    ("POST", "/admin/seasons/{season_id}/open"): frozenset({"season.open"}),
    ("POST", "/admin/seasons/{season_id}/windows"): frozenset({"transfer_window.create"}),
    ("PATCH", "/admin/windows/{window_id}"): frozenset({"transfer_window.update"}),
    ("DELETE", "/admin/windows/{window_id}"): frozenset({"transfer_window.delete"}),
    # --- админ: дивизионы ---
    ("POST", "/admin/divisions"): frozenset({"division.create"}),
    ("PATCH", "/admin/divisions/{division_id}"): frozenset({"division.update"}),
    ("DELETE", "/admin/divisions/{division_id}"): frozenset({"division.delete"}),
    # --- админ: площадки ---
    ("POST", "/admin/venues"): frozenset({"venue.create"}),
    ("PATCH", "/admin/venues/{venue_id}"): frozenset({"venue.update"}),
    ("DELETE", "/admin/venues/{venue_id}"): frozenset({"venue.delete"}),
    # --- админ: команды и аккаунты ---
    ("POST", "/admin/teams"): frozenset({"team.create"}),
    ("PATCH", "/admin/teams/{team_id}"): frozenset({"team.update"}),
    ("PUT", "/admin/teams/{team_id}/captain"): frozenset({"team.set_captain"}),
    ("POST", "/admin/teams/{team_id}/account/reset-password"): frozenset(
        {"user.reset_password"}
    ),
    ("POST", "/admin/teams/{team_id}/account/block"): frozenset({"user.block"}),
    ("POST", "/admin/teams/{team_id}/account/unblock"): frozenset({"user.unblock"}),
    ("PUT", "/admin/teams/{team_id}/logo"): frozenset({"team.set_logo"}),
    ("PUT", "/admin/teams/{team_id}/photo"): frozenset({"team.set_photo"}),
    ("DELETE", "/admin/teams/{team_id}/photo"): frozenset({"team.delete_photo"}),
    ("DELETE", "/admin/teams/{team_id}"): frozenset({"team.delete"}),
    # --- админ: игроки ---
    ("POST", "/admin/players"): frozenset({"player.create"}),
    ("PATCH", "/admin/players/{player_id}"): frozenset({"player.update"}),
    ("PUT", "/admin/players/{player_id}/legionnaire"): frozenset({"player.set_legionnaire"}),
    ("PUT", "/admin/players/{player_id}/photo"): frozenset({"player.set_photo"}),
    ("DELETE", "/admin/players/{player_id}"): frozenset({"player.delete"}),
    # --- админ: прямые операции с составами ---
    ("POST", "/admin/squads/add"): frozenset({"squad.add"}),
    ("POST", "/admin/squads/transfer"): frozenset({"squad.transfer"}),
    ("POST", "/admin/squads/release"): frozenset({"squad.release"}),
    ("POST", "/admin/squads/undo-release"): frozenset({"squad.undo_release"}),
    ("PATCH", "/admin/squads/{membership_id}"): frozenset({"squad.set_shirt_number"}),
    # --- админ: заявки ---
    ("POST", "/admin/applications"): frozenset({"application.submit"}),
    ("POST", "/admin/applications/{application_id}/cancel"): frozenset(
        {"application.cancel"}
    ),
    ("PUT", "/admin/applications/{application_id}/photo"): frozenset(
        {"application.set_photo"}
    ),
    ("POST", "/admin/applications/{application_id}/approve"): frozenset(
        {"application.approve"}
    ),
    ("POST", "/admin/applications/{application_id}/reject"): frozenset({"application.reject"}),
    ("POST", "/admin/applications/{application_id}/consent"): frozenset(
        {"application.consent"}
    ),
    ("POST", "/admin/applications/{application_id}/decline"): frozenset(
        {"application.decline"}
    ),
    # --- админ: турниры, участники, сетка, суперкубок, победители ---
    ("POST", "/admin/tournaments"): frozenset({"tournament.create"}),
    ("PATCH", "/admin/tournaments/{tournament_id}"): frozenset({"tournament.update"}),
    ("DELETE", "/admin/tournaments/{tournament_id}"): frozenset({"tournament.delete"}),
    ("POST", "/admin/tournaments/{tournament_id}/teams"): frozenset({"tournament_team.add"}),
    ("PUT", "/admin/tournaments/{tournament_id}/teams/{team_id}"): frozenset(
        {"tournament_team.update"}
    ),
    ("DELETE", "/admin/tournaments/{tournament_id}/teams/{team_id}"): frozenset(
        {"tournament_team.remove"}
    ),
    ("POST", "/admin/tournaments/{tournament_id}/teams/add-league-teams"): frozenset(
        {"tournament_team.add_league_teams"}
    ),
    ("POST", "/admin/tournaments/{tournament_id}/schedule/generate"): frozenset(
        {"schedule.generate"}
    ),
    ("POST", "/admin/tournaments/{tournament_id}/bracket/generate"): frozenset(
        {"bracket.generate"}
    ),
    ("POST", "/admin/seasons/{season_id}/supercup/determine"): frozenset(
        {"supercup.set_participants"}
    ),
    ("PUT", "/admin/tournaments/{tournament_id}/supercup-participants"): frozenset(
        {"supercup.set_participants"}
    ),
    ("POST", "/admin/tournaments/{tournament_id}/finish"): frozenset({"tournament.finish"}),
    ("PUT", "/admin/tournaments/{tournament_id}/winner"): frozenset({"tournament.set_winner"}),
    # --- админ: матчи и протокол ---
    ("POST", "/admin/matches"): frozenset({"match.create"}),
    ("PATCH", "/admin/matches/{match_id}"): frozenset({"match.update"}),
    ("POST", "/admin/matches/{match_id}/postpone"): frozenset({"match.postpone"}),
    ("POST", "/admin/matches/{match_id}/cancel"): frozenset({"match.cancel"}),
    ("PUT", "/admin/matches/{match_id}/bracket-slot"): frozenset({"bracket.update_slot"}),
    ("PUT", "/admin/matches/{match_id}/referees"): frozenset(
        {"protocol.assign_referee", "protocol.unassign_referee"}
    ),
    ("POST", "/admin/matches/{match_id}/reopen"): frozenset({"protocol.reopen"}),
    ("PUT", "/admin/matches/{match_id}/lineups/{team_id}"): frozenset({"protocol.set_lineup"}),
    ("PUT", "/admin/matches/{match_id}/events"): frozenset({"protocol.set_events"}),
    ("PUT", "/admin/matches/{match_id}/result"): frozenset({"protocol.set_result"}),
    ("PUT", "/admin/matches/{match_id}/technical-result"): frozenset(
        {"protocol.set_technical_result"}
    ),
    ("POST", "/admin/matches/{match_id}/close"): frozenset({"protocol.close"}),
    ("DELETE", "/admin/matches/{match_id}"): frozenset({"match.delete"}),
    # --- админ: награды ---
    ("POST", "/admin/award-types"): frozenset({"award_type.create"}),
    ("PATCH", "/admin/award-types/{award_type_id}"): frozenset({"award_type.update"}),
    ("DELETE", "/admin/award-types/{award_type_id}"): frozenset({"award_type.delete"}),
    ("POST", "/admin/player-awards"): frozenset({"player_award.create"}),
    ("PATCH", "/admin/player-awards/{award_id}"): frozenset({"player_award.update"}),
    ("DELETE", "/admin/player-awards/{award_id}"): frozenset({"player_award.delete"}),
    # --- капитан: команда, игроки, исключение ---
    ("PUT", "/captain/team/captain"): frozenset({"team.set_captain"}),
    ("PUT", "/captain/team/logo"): frozenset({"team.set_logo"}),
    ("PUT", "/captain/team/photo"): frozenset({"team.set_photo"}),
    ("DELETE", "/captain/team/photo"): frozenset({"team.delete_photo"}),
    ("PATCH", "/captain/players/{player_id}"): frozenset({"player.update"}),
    ("PUT", "/captain/players/{player_id}/photo"): frozenset({"player.set_photo"}),
    ("POST", "/captain/players/{player_id}/release"): frozenset({"squad.release"}),
    # --- капитан: заявки и входящие переходы ---
    ("POST", "/captain/applications"): frozenset({"application.submit"}),
    ("POST", "/captain/applications/{application_id}/cancel"): frozenset(
        {"application.cancel"}
    ),
    ("PUT", "/captain/applications/{application_id}/photo"): frozenset(
        {"application.set_photo"}
    ),
    ("POST", "/captain/applications/{application_id}/documents"): frozenset(
        {"application.add_document"}
    ),
    ("POST", "/captain/transfer-requests/{application_id}/consent"): frozenset(
        {"application.consent"}
    ),
    ("POST", "/captain/transfer-requests/{application_id}/decline"): frozenset(
        {"application.decline"}
    ),
    # --- капитан: состав на матч ---
    ("PUT", "/captain/matches/{match_id}/lineup"): frozenset({"protocol.set_lineup"}),
    # --- судья: протокол ---
    ("PUT", "/referee/matches/{match_id}/lineups/{team_id}"): frozenset(
        {"protocol.set_lineup"}
    ),
    ("PUT", "/referee/matches/{match_id}/events"): frozenset({"protocol.set_events"}),
    ("PUT", "/referee/matches/{match_id}/result"): frozenset({"protocol.set_result"}),
    ("PUT", "/referee/matches/{match_id}/technical-result"): frozenset(
        {"protocol.set_technical_result"}
    ),
    ("POST", "/referee/matches/{match_id}/close"): frozenset({"protocol.close"}),
}


# Действие аудита — строковый литерал вида `entity.action` (ТЗ, 11).
_ACTION_PATTERN = re.compile(r"^[a-z][a-z_]*\.[a-z_]+$")


def _service_audit_actions() -> set[str]:
    """Действия аудита, которые встречаются в сервисах.

    Собираем литералы вида `entity.action` по всем модулям `app/services`. Это покрывает и
    условную форму (`"user.block" if ... else "user.unblock"`), и форму через переменную
    (`action = "user.update"`), которую не увидел бы разбор только аргументов `log_action`.
    """
    actions: set[str] = set()
    services_dir = Path(app_services.__file__).parent
    for path in services_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and _ACTION_PATTERN.match(node.value)
            ):
                actions.add(node.value)
    return actions


def _mutating_panel_endpoints() -> set[tuple[str, str]]:
    return {
        (method, path)
        for method, path in PROTECTED_ROUTES
        if method in MUTATING_METHODS
    }


def test_every_mutating_panel_endpoint_is_audited() -> None:
    """Каждый изменяющий эндпоинт панели есть в карте аудита, лишних ключей нет."""
    endpoints = _mutating_panel_endpoints()
    missing = sorted(endpoints - ENDPOINT_AUDIT_ACTIONS.keys())
    assert not missing, f"Изменяющие эндпоинты без карты аудита: {missing}"

    stale = sorted(ENDPOINT_AUDIT_ACTIONS.keys() - endpoints)
    assert not stale, f"Карта аудита ссылается на несуществующие эндпоинты: {stale}"


def test_mapped_audit_actions_exist_in_services() -> None:
    """Действия из карты действительно пишутся сервисами через `log_action`."""
    emitted = _service_audit_actions()
    used = set().union(*ENDPOINT_AUDIT_ACTIONS.values())
    unknown = sorted(used - emitted)
    assert not unknown, f"Действия аудита не найдены в сервисах: {unknown}"
