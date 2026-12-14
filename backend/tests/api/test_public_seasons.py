"""Публичное API сезонов (ТЗ, разделы 5 п. 2, 10; задача 3.1)."""

from datetime import date

from app.models import MatchEvent, MatchLineup
from app.models.enums import EventType, TournamentStatus, TournamentType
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
)


async def _lineup(session, match, team, players) -> None:
    for player in players:
        session.add(MatchLineup(match_id=match.id, player_id=player.id, team_id=team.id))
    await session.flush()


async def _goal(session, match, team, scorer, assist=None) -> None:
    session.add(
        MatchEvent(
            match_id=match.id,
            team_id=team.id,
            type=EventType.GOAL,
            player_id=scorer.id,
            assist_player_id=assist.id if assist else None,
        )
    )
    await session.flush()


async def test_list_seasons_newest_first(api: Api) -> None:
    session = api.session
    old = await make_season(
        session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30)
    )
    mid = await make_season(
        session, year=2025, start_date=date(2025, 2, 1), end_date=date(2025, 6, 30)
    )
    new = await make_season(
        session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30),
        is_current=True,
    )  # fmt: skip

    response = await api.client.get("/api/v1/seasons")

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (3, 20, 0)
    assert [item["id"] for item in body["items"]] == [new.id, mid.id, old.id]
    assert body["items"][0] == {
        "id": new.id,
        "year": 2026,
        "half": "spring",
        "name": "Весна 2026",
        "start_date": "2026-02-01",
        "end_date": "2026-06-30",
        "is_current": True,
    }


async def test_list_seasons_pagination(api: Api) -> None:
    session = api.session
    old = await make_season(
        session, year=2024, start_date=date(2024, 2, 1), end_date=date(2024, 6, 30)
    )
    mid = await make_season(
        session, year=2025, start_date=date(2025, 2, 1), end_date=date(2025, 6, 30)
    )
    await make_season(session, year=2026, start_date=date(2026, 2, 1), end_date=date(2026, 6, 30))

    response = await api.client.get("/api/v1/seasons", params={"limit": 2, "offset": 1})

    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (3, 2, 1)
    assert [item["id"] for item in body["items"]] == [mid.id, old.id]


async def test_list_seasons_pagination_validation(api: Api) -> None:
    for limit in (0, 200):
        response = await api.client.get("/api/v1/seasons", params={"limit": limit})
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "VALIDATION_ERROR"

    response = await api.client.get("/api/v1/seasons", params={"offset": -1})
    assert response.status_code == 422


async def test_season_not_found(api: Api) -> None:
    response = await api.client.get("/api/v1/seasons/999999")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SEASON_NOT_FOUND"


async def test_season_detail_tournaments_and_winner(api: Api) -> None:
    session = api.session
    season = await make_season(session, year=2026, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED
    league.winner_team_id = home.id
    cup = await make_tournament(session, season, type=TournamentType.CUP, teams=[home, away])
    cup.status = TournamentStatus.FINISHED
    cup.winner_team_id = away.id
    await session.flush()

    response = await api.client.get(f"/api/v1/seasons/{season.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == season.id and body["is_current"] is True

    tournaments = {item["type"]: item for item in body["tournaments"]}
    assert set(tournaments) == {"league", "cup"}
    assert tournaments["league"] == {
        "id": league.id,
        "type": "league",
        "name": league.name,
        "status": "finished",
        "rounds_count": 1,
        "division": {"id": division.id, "name": division.name, "level": 1},
        "winner": {"id": home.id, "name": home.name, "short_name": home.short_name},
    }
    assert tournaments["cup"]["division"] is None
    assert tournaments["cup"]["winner"]["id"] == away.id
    # Наград нет: в турнирах не сыграно ни одного матча
    assert body["awards"] == []


async def test_season_detail_awards_auto_and_manual(api: Api) -> None:
    session = api.session
    season = await make_season(session, year=2026, is_current=True)
    division = await make_division(session, level=1)
    home, away = await make_team(session), await make_team(session)
    league = await make_tournament(session, season, division=division, teams=[home, away])
    league.status = TournamentStatus.FINISHED

    scorer = await make_player(session, last_name="Голев")
    assister = await make_player(session, last_name="Пасов")
    match = await make_match(session, league, home, away, home_score=1, away_score=0)
    await _lineup(session, match, home, [scorer, assister])
    await _lineup(session, match, away, [await make_player(session)])
    await _goal(session, match, home, scorer, assist=assister)

    award_type = await make_award_type(session, name="Приз зрительских симпатий")
    manual_player = await make_player(session, last_name="Ручной")
    await make_player_award(
        session, award_type, season, manual_player, tournament=league, team=home
    )

    response = await api.client.get(f"/api/v1/seasons/{season.id}")

    assert response.status_code == 200
    awards = response.json()["awards"]

    auto = [award for award in awards if award["source"] == "auto"]
    assert {award["category"] for award in auto} == {"goals", "assists", "goal_contributions"}
    goals = next(award for award in auto if award["category"] == "goals")
    assert goals["player"] == {
        "id": scorer.id,
        "last_name": "Голев",
        "first_name": scorer.first_name,
        "middle_name": None,
    }
    assert (goals["value"], goals["games"]) == (1, 1)
    assert goals["team"]["id"] == home.id
    assert goals["tournament"] == {"id": league.id, "name": league.name, "type": "league"}
    assert goals["award_type"] is None
    assists = next(award for award in auto if award["category"] == "assists")
    assert assists["player"]["id"] == assister.id and assists["value"] == 1

    manual = [award for award in awards if award["source"] == "manual"]
    assert len(manual) == 1
    assert manual[0]["player"]["id"] == manual_player.id
    assert manual[0]["award_type"] == "Приз зрительских симпатий"
    assert manual[0]["team"]["id"] == home.id
    assert manual[0]["tournament"]["id"] == league.id
    assert (manual[0]["category"], manual[0]["value"], manual[0]["games"]) == (None, None, None)

    # В рамках одного турнира автоматические награды идут перед ручными
    order = [award["source"] for award in awards]
    assert order == sorted(order, key=lambda source: source == "manual")


