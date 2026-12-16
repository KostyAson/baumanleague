"""Общие сборки ответов API: строка сервиса превращается в схему ответа.

Здесь лежат мапперы, которые нужны сразу нескольким панелям, — чтобы одна и та же
сборка не дублировалась в роутерах:

- `application_list_item` — заявка для списков и страницы заявки; используется панелью
  админа (`api/admin/applications.py`) и панелью капитана (`api/captain/applications.py`);
- `tournament_bracket` — сетка кубка по раундам и слотам; используется публичным API
  (`api/public/tournaments.py`) и панелью админа (`api/admin/tournaments.py`).
"""

from app.api.deps import SessionDep
from app.schemas.application import ApplicationListItem
from app.schemas.season import PlayerRef, SeasonListItem, TeamRef
from app.schemas.tournament import BracketMatchOut, BracketRoundOut, TournamentBracket
from app.services import applications, queries


def application_list_item(row: applications.ApplicationRow) -> ApplicationListItem:
    """Представление заявки для списков и страницы заявки (задачи 4.6, 4.10)."""
    application = row.application
    return ApplicationListItem(
        id=application.id,
        type=application.type,
        status=application.status,
        season=SeasonListItem.model_validate(row.season),
        team=TeamRef.model_validate(row.team),
        from_team=TeamRef.model_validate(row.from_team) if row.from_team else None,
        player=PlayerRef.model_validate(row.player) if row.player else None,
        new_last_name=application.new_last_name,
        new_first_name=application.new_first_name,
        new_middle_name=application.new_middle_name,
        new_birth_date=application.new_birth_date,
        new_photo_url=application.new_photo_url,
        new_is_legionnaire=application.new_is_legionnaire,
        created_by=application.created_by,
        created_at=application.created_at,
        consent_by=application.consent_by,
        consent_at=application.consent_at,
        consent_comment=application.consent_comment,
        reviewed_by=application.reviewed_by,
        reviewed_at=application.reviewed_at,
        reject_reason=application.reject_reason,
    )


async def tournament_bracket(session: SessionDep, tournament_id: int) -> TournamentBracket:
    """Сетка кубка по раундам и слотам — общий формат публичного API и панели админа.

    Матч со статусом `cancelled` и одной командой — проход без игры (ТЗ, 3.4). `id` матча
    нужен панели админа, чтобы вызвать `PUT /admin/matches/{id}/bracket-slot` прямо из сетки.
    """
    matches = await queries.get_bracket_matches(session, tournament_id)
    rows = await queries.collect_match_rows(session, matches)
    rounds: dict[int, list[BracketMatchOut]] = {}
    for row in rows:
        match = row.match
        if match.bracket_slot is None:
            continue
        rounds.setdefault(match.round, []).append(
            BracketMatchOut(
                id=match.id,
                slot=match.bracket_slot,
                home_team=TeamRef.model_validate(row.home_team) if row.home_team else None,
                away_team=TeamRef.model_validate(row.away_team) if row.away_team else None,
                home_score=match.home_score,
                away_score=match.away_score,
                home_penalties=match.home_penalties,
                away_penalties=match.away_penalties,
                status=match.status,
            )
        )
    return TournamentBracket(
        rounds=[BracketRoundOut(round=number, matches=rounds[number]) for number in sorted(rounds)]
    )
