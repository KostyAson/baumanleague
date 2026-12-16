"""Панель админа: судьи и протокол матча (ТЗ, раздел 8; задача 4.8; этап 3 fix_plan)."""

from datetime import date

from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditLog
from app.models.enums import (
    MatchStatus,
    ProtocolStatus,
    TournamentStatus,
    TournamentType,
    UserRole,
)
from tests.conftest import Api
from tests.factories import (
    make_match,
    make_membership,
    make_player,
    make_season,
    make_team,
    make_tournament,
    make_user,
)

PASSWORD = "admin-secret-1"


async def _login(client: AsyncClient, login: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"login": login, "password": password}
    )
    assert response.status_code == 200, response.text
    return f"Bearer {response.json()['access_token']}"


async def _admin(api: Api) -> str:
    await make_user(api.session, login="admin", password=PASSWORD, role=UserRole.ADMIN)
    return await _login(api.client, "admin", PASSWORD)


async def test_matches_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.post("/api/v1/admin/matches", json={})).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.post(
        "/api/v1/admin/matches/1/reopen", headers={"Authorization": header}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def _playable_match(api: Api):
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    home_gk, home_striker = await make_player(api.session), await make_player(api.session)
    away_gk, away_player = await make_player(api.session), await make_player(api.session)
    for player in (home_gk, home_striker):
        await make_membership(api.session, player, home, season, joined_on=date(2000, 1, 1))
    for player in (away_gk, away_player):
        await make_membership(api.session, player, away, season, joined_on=date(2000, 1, 1))
    return match, home, away, home_gk, home_striker, away_gk


async def test_protocol_lineups_events_result_and_close(api: Api) -> None:
    header = await _admin(api)
    match, home, away, home_gk, home_striker, away_gk = await _playable_match(api)

    home_lineup = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/lineups/{home.id}",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": home_gk.id, "is_goalkeeper": True},
                {"player_id": home_striker.id, "shirt_number": 9},
            ]
        },
    )
    assert home_lineup.status_code == 200, home_lineup.text
    away_lineup = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/lineups/{away.id}",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": away_gk.id, "is_goalkeeper": True},
            ]
        },
    )
    assert away_lineup.status_code == 200

    events = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/events",
        headers={"Authorization": header},
        json={
            "events": [
                {"type": "goal", "player_id": home_striker.id, "minute": 12},
            ]
        },
    )
    assert events.status_code == 200

    result = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/result",
        headers={"Authorization": header},
        json={"home_score": 1, "away_score": 0, "mvp_player_id": home_striker.id},
    )
    assert result.status_code == 200

    closed = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close",
        headers={"Authorization": header},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "finished"
    assert closed.json()["protocol_status"] == "closed"
async def test_close_protocol_score_mismatch(api: Api) -> None:
    header = await _admin(api)
    match, _, _, _, _, _ = await _playable_match(api)
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/result",
        headers={"Authorization": header},
        json={"home_score": 2, "away_score": 0},
    )

    response = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close", headers={"Authorization": header}
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "SCORE_MISMATCH"


async def test_technical_result_and_reopen(api: Api) -> None:
    header = await _admin(api)
    match, _, _, _, _, _ = await _playable_match(api)

    technical = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/technical-result",
        headers={"Authorization": header},
        json={"technical_result": "home_win"},
    )
    assert technical.status_code == 200
    assert technical.json()["home_score"] == 5
    assert technical.json()["away_score"] == 0

    closed = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/close", headers={"Authorization": header}
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "finished"

    reopened = await api.client.post(
        f"/api/v1/admin/matches/{match.id}/reopen", headers={"Authorization": header}
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "scheduled"
    assert reopened.json()["protocol_status"] == "open"


async def test_set_referees_replaces_list(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    first = await make_user(
        api.session, login="ref1", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Один",
    )
    second = await make_user(
        api.session, login="ref2", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Два",
    )

    assigned = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [first.id]},
    )
    assert assigned.status_code == 200
    assert [item["id"] for item in assigned.json()["referees"]] == [first.id]

    replaced = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [second.id]},
    )
    assert replaced.status_code == 200
    assert [item["id"] for item in replaced.json()["referees"]] == [second.id]

    cleared = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": []},
    )
    assert cleared.status_code == 200
    assert cleared.json()["referees"] == []

    captain_team = await make_team(api.session)
    captain = await make_user(
        api.session, login="cap", password=PASSWORD, role=UserRole.CAPTAIN, team=captain_team
    )
    invalid = await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [captain.id]},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "NOT_A_REFEREE"


# --- Список, карточка и удаление матчей (этап 3 fix_plan: 3.4, 3.5, 3.8) --------------------


async def test_list_matches_filters_and_admin_fields(api: Api) -> None:
    """Список матчей админа: фильтры публичного списка плюс протокол и судья (3.4)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    open_match = await make_match(api.session, tournament, home, away)
    closed_match = await make_match(
        api.session, tournament, home, away, round=2, home_score=2, away_score=0
    )
    archive_match = await make_match(
        api.session, tournament, home, away, round=3, referee_name="Архивный Судья"
    )
    referee = await make_user(
        api.session, login="ref-list", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Списка",
    )
    await api.session.flush()
    from app.models import MatchReferee

    api.session.add(MatchReferee(match_id=open_match.id, user_id=referee.id))
    await api.session.flush()

    response = await api.client.get(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        params={"tournament": tournament.id},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    rows = {item["id"]: item for item in body["items"]}
    assert rows[open_match.id]["protocol_status"] == "open"
    assert rows[open_match.id]["referee"] == {"id": referee.id, "full_name": "Судья Списка"}
    assert rows[closed_match.id]["protocol_status"] == "closed"
    assert rows[closed_match.id]["referee"] is None
    assert rows[archive_match.id]["referee_name"] == "Архивный Судья"
    assert rows[archive_match.id]["tournament"]["id"] == tournament.id

    by_protocol = await api.client.get(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        params={"tournament": tournament.id, "protocol_status": "closed"},
    )
    assert [item["id"] for item in by_protocol.json()["items"]] == [closed_match.id]

    by_referee = await api.client.get(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        params={"tournament": tournament.id, "referee": referee.id},
    )
    assert [item["id"] for item in by_referee.json()["items"]] == [open_match.id]

    by_referee_name = await api.client.get(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        params={"tournament": tournament.id, "referee_name": "архивн"},
    )
    assert [item["id"] for item in by_referee_name.json()["items"]] == [archive_match.id]

    by_round = await api.client.get(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        params={"tournament": tournament.id, "round": 2},
    )
    assert [item["id"] for item in by_round.json()["items"]] == [closed_match.id]


async def test_match_detail_referees_lineups_events(api: Api) -> None:
    """Карточка матча админа: матч, судьи, составы, события (3.4)."""
    header = await _admin(api)
    match, home, away, home_gk, home_striker, away_gk = await _playable_match(api)
    referee = await make_user(
        api.session, login="ref-detail", password=PASSWORD, role=UserRole.REFEREE,
        full_name="Судья Детали",
    )
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [referee.id]},
    )
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/lineups/{home.id}",
        headers={"Authorization": header},
        json={
            "players": [
                {"player_id": home_gk.id, "is_goalkeeper": True},
                {"player_id": home_striker.id, "shirt_number": 9},
            ]
        },
    )
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/lineups/{away.id}",
        headers={"Authorization": header},
        json={"players": [{"player_id": away_gk.id, "is_goalkeeper": True}]},
    )
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/events",
        headers={"Authorization": header},
        json={"events": [{"type": "goal", "player_id": home_striker.id, "minute": 12}]},
    )

    response = await api.client.get(
        f"/api/v1/admin/matches/{match.id}", headers={"Authorization": header}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == match.id
    assert body["tournament_id"] == match.tournament_id
    assert body["protocol_status"] == "open"
    assert body["tournament"]["id"] == match.tournament_id
    assert body["home_team"]["id"] == home.id
    assert body["away_team"]["id"] == away.id
    assert [item["id"] for item in body["referees"]] == [referee.id]
    assert len(body["lineups"]) == 2
    assert len(body["events"]) == 1
    assert body["events"][0]["type"] == "goal"
    assert body["events"][0]["minute"] == 12

    missing = await api.client.get(
        f"/api/v1/admin/matches/{match.id + 1000}", headers={"Authorization": header}
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "MATCH_NOT_FOUND"


async def test_delete_empty_scheduled_match(api: Api) -> None:
    """Пустой запланированный матч удаляется вместе с составами и аудитом (3.8)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)
    referee = await make_user(
        api.session, login="ref-del", password=PASSWORD, role=UserRole.REFEREE
    )
    await api.client.put(
        f"/api/v1/admin/matches/{match.id}/referees",
        headers={"Authorization": header},
        json={"referee_ids": [referee.id]},
    )

    response = await api.client.delete(
        f"/api/v1/admin/matches/{match.id}", headers={"Authorization": header}
    )

    assert response.status_code == 204
    from app.models import Match, MatchReferee

    assert await api.session.get(Match, match.id) is None
    assert (
        await api.session.scalar(
            select(MatchReferee).where(MatchReferee.match_id == match.id)
        )
        is None
    )
    audit = await api.session.scalar(select(AuditLog).where(AuditLog.action == "match.delete"))
    assert audit is not None and audit.entity == "match" and audit.entity_id == match.id


async def test_delete_match_rejects_closed_protocol(api: Api) -> None:
    """Матч с закрытым протоколом удалить нельзя: `PROTOCOL_CLOSED` (3.8)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away, home_score=1, away_score=0)

    response = await api.client.delete(
        f"/api/v1/admin/matches/{match.id}", headers={"Authorization": header}
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "PROTOCOL_CLOSED"


async def test_delete_match_rejects_finished_tournament(api: Api) -> None:
    """Матч завершённого турнира удалить нельзя: `TOURNAMENT_FINISHED` (3.8)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    tournament = await make_tournament(api.session, season)
    tournament.status = TournamentStatus.FINISHED
    home, away = await make_team(api.session), await make_team(api.session)
    match = await make_match(api.session, tournament, home, away)

    response = await api.client.delete(
        f"/api/v1/admin/matches/{match.id}", headers={"Authorization": header}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "TOURNAMENT_FINISHED"


async def test_delete_bracket_match_blocked_after_first_round_started(api: Api) -> None:
    """Матч сетки кубка удаляется только до начала первого раунда (3.8)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    a, b, c, d = [await make_team(api.session) for _ in range(4)]
    cup = await make_tournament(api.session, season, type=TournamentType.CUP, teams=[a, b, c, d])
    first = await make_match(api.session, cup, a, b, round=1, bracket_slot=1)
    second = await make_match(api.session, cup, c, d, round=1, bracket_slot=2)
    final = await make_match(api.session, cup, None, None, round=2, bracket_slot=1)

    # Пока первый раунд не начался — удалить матч сетки можно
    removed = await api.client.delete(
        f"/api/v1/admin/matches/{second.id}", headers={"Authorization": header}
    )
    assert removed.status_code == 204

    first.status = MatchStatus.FINISHED
    first.protocol_status = ProtocolStatus.CLOSED
    await api.session.flush()
    blocked = await api.client.delete(
        f"/api/v1/admin/matches/{first.id}", headers={"Authorization": header}
    )
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "PROTOCOL_CLOSED"

    # Открытый матч следующего раунда тоже нельзя удалить: сетка уже разыгрывается
    locked = await api.client.delete(
        f"/api/v1/admin/matches/{final.id}", headers={"Authorization": header}
    )
    assert locked.status_code == 409
    assert locked.json()["detail"]["code"] == "BRACKET_LOCKED"


async def test_bracket_matches_include_id(api: Api) -> None:
    """Сетка кубка отдаёт id матча, чтобы править слот прямо из сетки (3.5)."""
    header = await _admin(api)
    season = await make_season(api.session, is_current=True)
    a, b = await make_team(api.session), await make_team(api.session)
    cup = await make_tournament(api.session, season, type=TournamentType.CUP, teams=[a, b])
    match = await make_match(api.session, cup, a, b, round=1, bracket_slot=1)

    public = await api.client.get(f"/api/v1/tournaments/{cup.id}/bracket")
    assert public.status_code == 200
    assert public.json()["rounds"][0]["matches"][0]["id"] == match.id

    generated = await api.client.post(
        f"/api/v1/admin/tournaments/{cup.id}/bracket/generate",
        headers={"Authorization": header},
    )
    assert generated.status_code == 200
    generated_ids = [
        item["id"] for round_ in generated.json()["rounds"] for item in round_["matches"]
    ]
    assert generated_ids and all(isinstance(value, int) for value in generated_ids)

    slot_match_id = generated_ids[0]
    swapped = await api.client.put(
        f"/api/v1/admin/matches/{slot_match_id}/bracket-slot",
        headers={"Authorization": header},
        json={"home_team_id": b.id, "away_team_id": a.id},
    )
    assert swapped.status_code == 200
