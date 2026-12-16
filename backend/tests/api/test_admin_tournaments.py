"""Панель админа: турниры и участники (ТЗ, 3.3–3.5, 3.7; задача 4.7)."""

from httpx import AsyncClient
from sqlalchemy import select

from app.models import Match, Tournament
from app.models.enums import TournamentStatus, TournamentType, UserRole
from tests.conftest import Api
from tests.factories import (
    make_award_type,
    make_division,
    make_match,
    make_player,
    make_player_award,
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


async def test_tournaments_endpoints_require_admin(api: Api) -> None:
    assert (await api.client.get("/api/v1/admin/tournaments")).status_code == 401

    await make_user(api.session, login="ref", password=PASSWORD, role=UserRole.REFEREE)
    header = await _login(api.client, "ref", PASSWORD)
    response = await api.client.get(
        "/api/v1/admin/tournaments", headers={"Authorization": header}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


async def test_tournament_crud(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)

    created = await api.client.post(
        "/api/v1/admin/tournaments",
        headers={"Authorization": header},
        json={"season_id": season.id, "type": "league", "division_id": division.id},
    )
    assert created.status_code == 201
    tournament_id = created.json()["id"]
    assert created.json()["name"] == division.name
    assert created.json()["status"] == "planned"

    listed = await api.client.get(
        "/api/v1/admin/tournaments",
        headers={"Authorization": header},
        params={"season": season.id, "type": "league"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == tournament_id

    detail = await api.client.get(
        f"/api/v1/admin/tournaments/{tournament_id}",
        headers={"Authorization": header},
    )
    assert detail.status_code == 200
    assert detail.json()["teams"] == []

    updated = await api.client.patch(
        f"/api/v1/admin/tournaments/{tournament_id}",
        headers={"Authorization": header},
        json={"name": "Новая лига", "rounds_count": 2, "status": "ongoing"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Новая лига"
    assert updated.json()["rounds_count"] == 2
    assert updated.json()["status"] == "ongoing"

    deleted = await api.client.delete(
        f"/api/v1/admin/tournaments/{tournament_id}",
        headers={"Authorization": header},
    )
    assert deleted.status_code == 204
    assert await api.session.get(Tournament, tournament_id) is None


async def test_tournament_team_crud_and_add_league_teams(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)
    team1, team2 = await make_team(api.session), await make_team(api.session)
    league = await make_tournament(
        api.session, season, division=division, teams=[team1, team2]
    )
    cup = await make_tournament(api.session, season, type=TournamentType.CUP)

    added = await api.client.post(
        f"/api/v1/admin/tournaments/{league.id}/teams",
        headers={"Authorization": header},
        json={"team_id": team1.id, "seed": 1},
    )
    assert added.status_code == 409  # уже в турнире

    added_cup = await api.client.post(
        f"/api/v1/admin/tournaments/{cup.id}/teams",
        headers={"Authorization": header},
        json={"team_id": team1.id},
    )
    assert added_cup.status_code == 201
    assert added_cup.json()["team_id"] == team1.id

    updated = await api.client.put(
        f"/api/v1/admin/tournaments/{cup.id}/teams/{team1.id}",
        headers={"Authorization": header},
        json={"seed": 5, "has_bye": True, "tiebreak_override": 2},
    )
    assert updated.status_code == 200
    assert updated.json()["seed"] == 5
    assert updated.json()["has_bye"] is True
    assert updated.json()["tiebreak_override"] == 2

    all_league = await api.client.post(
        f"/api/v1/admin/tournaments/{cup.id}/teams/add-league-teams",
        headers={"Authorization": header},
    )
    assert all_league.status_code == 200
    assert [row["team_id"] for row in all_league.json()] == [team2.id]

async def test_generate_league_schedule_and_create_match(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)
    teams = [await make_team(api.session) for _ in range(3)]
    league = await make_tournament(
        api.session, season, division=division, teams=teams
    )

    generated = await api.client.post(
        f"/api/v1/admin/tournaments/{league.id}/schedule/generate",
        headers={"Authorization": header},
        json={"interval_days": 7},
    )
    assert generated.status_code == 200
    assert len(generated.json()) == 3
    assert all(item["status"] == "scheduled" for item in generated.json())

    again = await api.client.post(
        f"/api/v1/admin/tournaments/{league.id}/schedule/generate",
        headers={"Authorization": header},
        json={},
    )
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "SCHEDULE_EXISTS"

    created = await api.client.post(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        json={
            "tournament_id": league.id,
            "round": 2,
            "home_team_id": teams[0].id,
            "away_team_id": teams[1].id,
            "scheduled_at": "2026-05-01T12:00:00",
        },
    )
    assert created.status_code == 201
    match_id = created.json()["id"]
    assert created.json()["round"] == 2

    same_teams = await api.client.post(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        json={
            "tournament_id": league.id,
            "round": 3,
            "home_team_id": teams[0].id,
            "away_team_id": teams[0].id,
        },
    )
    assert same_teams.status_code == 400
    assert same_teams.json()["detail"]["code"] == "VALIDATION_ERROR"

    outsider = await make_team(api.session)
    not_participant = await api.client.post(
        "/api/v1/admin/matches",
        headers={"Authorization": header},
        json={
            "tournament_id": league.id,
            "round": 3,
            "home_team_id": outsider.id,
            "away_team_id": teams[0].id,
        },
    )
    assert not_participant.status_code == 404
    assert not_participant.json()["detail"]["code"] == "TOURNAMENT_TEAM_NOT_FOUND"

    updated = await api.client.patch(
        f"/api/v1/admin/matches/{match_id}",
        headers={"Authorization": header},
        json={"round": 4, "scheduled_at": "2026-05-08T18:30:00"},
    )
    assert updated.status_code == 200
    assert updated.json()["round"] == 4
    assert updated.json()["scheduled_at"].startswith("2026-05-08T18:30:00")

    # явный null в необязательных полях: дата и площадка очищаются, тур — 422
    cleared = await api.client.patch(
        f"/api/v1/admin/matches/{match_id}",
        headers={"Authorization": header},
        json={"scheduled_at": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["scheduled_at"] is None

    null_round = await api.client.patch(
        f"/api/v1/admin/matches/{match_id}",
        headers={"Authorization": header},
        json={"round": None},
    )
    assert null_round.status_code == 422
    assert null_round.json()["detail"]["code"] == "VALIDATION_ERROR"

    postponed = await api.client.post(
        f"/api/v1/admin/matches/{match_id}/postpone",
        headers={"Authorization": header},
        json={"scheduled_at": "2026-05-15T18:30:00"},
    )
    assert postponed.status_code == 200
    assert postponed.json()["status"] == "postponed"

    cancelled = await api.client.post(
        f"/api/v1/admin/matches/{match_id}/cancel",
        headers={"Authorization": header},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


async def test_generate_bracket_and_edit_slot(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team1, team2 = await make_team(api.session), await make_team(api.session)
    cup = await make_tournament(
        api.session, season, type=TournamentType.CUP, teams=[team1, team2]
    )

    generated = await api.client.post(
        f"/api/v1/admin/tournaments/{cup.id}/bracket/generate",
        headers={"Authorization": header},
    )
    assert generated.status_code == 200
    rounds = generated.json()["rounds"]
    assert rounds
    assert rounds[0]["matches"][0]["home_team"]["id"] in (team1.id, team2.id)

    first_match = await api.session.scalar(
        select(Match).where(Match.tournament_id == cup.id, Match.round == 1)
    )
    assert first_match is not None
    swapped = await api.client.put(
        f"/api/v1/admin/matches/{first_match.id}/bracket-slot",
        headers={"Authorization": header},
        json={"home_team_id": team2.id, "away_team_id": team1.id},
    )
    assert swapped.status_code == 200
    assert swapped.json()["home_team_id"] == team2.id
    assert swapped.json()["away_team_id"] == team1.id

    not_cup_tournament = await make_tournament(api.session, season)
    not_cup = await api.client.post(
        f"/api/v1/admin/tournaments/{not_cup_tournament.id}/bracket/generate",
        headers={"Authorization": header},
    )
    assert not_cup.status_code == 400
    assert not_cup.json()["detail"]["code"] == "NOT_A_CUP"


async def test_supercup_determine_and_set_participants(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)
    league_winner, cup_winner = await make_team(api.session), await make_team(api.session)
    league = await make_tournament(api.session, season, division=division)
    cup = await make_tournament(api.session, season, type=TournamentType.CUP)
    league.status = TournamentStatus.FINISHED
    league.winner_team_id = league_winner.id
    cup.status = TournamentStatus.FINISHED
    cup.winner_team_id = cup_winner.id
    await api.session.flush()

    determined = await api.client.post(
        f"/api/v1/admin/seasons/{season.id}/supercup/determine",
        headers={"Authorization": header},
    )
    assert determined.status_code == 200
    body = determined.json()
    supercup_id = body["tournament_id"]
    assert {body["home_team_id"], body["away_team_id"]} == {
        league_winner.id,
        cup_winner.id,
    }

    changed = await api.client.put(
        f"/api/v1/admin/tournaments/{supercup_id}/supercup-participants",
        headers={"Authorization": header},
        json={"home_team_id": cup_winner.id, "away_team_id": league_winner.id},
    )
    assert changed.status_code == 200
    assert changed.json()["home_team_id"] == cup_winner.id
    assert changed.json()["away_team_id"] == league_winner.id

    not_supercup = await api.client.put(
        f"/api/v1/admin/tournaments/{cup.id}/supercup-participants",
        headers={"Authorization": header},
        json={"home_team_id": cup_winner.id, "away_team_id": league_winner.id},
    )
    assert not_supercup.status_code == 400
    assert not_supercup.json()["detail"]["code"] == "NOT_A_SUPERCUP"

    # публичная страница турнира отдаёт двух участников суперкубка
    public = await api.client.get(f"/api/v1/tournaments/{supercup_id}")
    assert public.status_code == 200
    assert {item["team"]["id"] for item in public.json()["teams"]} == {
        cup_winner.id,
        league_winner.id,
    }
    # ручное назначение победителя суперкубка доступно
    winner = await api.client.put(
        f"/api/v1/admin/tournaments/{supercup_id}/winner",
        headers={"Authorization": header},
        json={"team_id": league_winner.id},
    )
    assert winner.status_code == 200
    assert winner.json()["winner_team_id"] == league_winner.id


async def test_finish_tournament_and_set_winner(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    division = await make_division(api.session, level=1)
    team1, team2 = await make_team(api.session), await make_team(api.session)
    league = await make_tournament(
        api.session, season, division=division, teams=[team1, team2]
    )

    finished = await api.client.post(
        f"/api/v1/admin/tournaments/{league.id}/finish",
        headers={"Authorization": header},
    )
    assert finished.status_code == 200
    assert finished.json()["status"] == "finished"

    winner = await api.client.put(
        f"/api/v1/admin/tournaments/{league.id}/winner",
        headers={"Authorization": header},
        json={"team_id": team2.id},
    )
    assert winner.status_code == 200
    assert winner.json()["winner_team_id"] == team2.id

    outsider = await make_team(api.session)
    not_participant = await api.client.put(
        f"/api/v1/admin/tournaments/{league.id}/winner",
        headers={"Authorization": header},
        json={"team_id": outsider.id},
    )
    assert not_participant.status_code == 404
    assert not_participant.json()["detail"]["code"] == "TOURNAMENT_TEAM_NOT_FOUND"


async def test_delete_tournament_is_restricted(api: Api) -> None:
    header = await _admin(api)
    season = await make_season(api.session)
    team1, team2 = await make_team(api.session), await make_team(api.session)
    league = await make_tournament(api.session, season, teams=[team1, team2])
    await make_match(api.session, league, team1, team2)

    with_matches = await api.client.delete(
        f"/api/v1/admin/tournaments/{league.id}",
        headers={"Authorization": header},
    )
    assert with_matches.status_code == 409
    assert with_matches.json()["detail"]["code"] == "TOURNAMENT_NOT_EMPTY"

    cup = await make_tournament(api.session, season, type=TournamentType.CUP)
    award_type = await make_award_type(api.session)
    player = await make_player(api.session)
    await make_player_award(
        api.session, award_type, season, player, tournament=cup
    )

    with_awards = await api.client.delete(
        f"/api/v1/admin/tournaments/{cup.id}",
        headers={"Authorization": header},
    )
    assert with_awards.status_code == 409
    assert with_awards.json()["detail"]["code"] == "IN_USE"


