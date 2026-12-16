"""Статус турниров и победители (ТЗ, разделы 3.3–3.5, задача 2.11).

После закрытия протокола турнир `planned` переходит в `ongoing`. Лига завершается, когда все её
матчи сыграны или отменены; победитель — первое место таблицы. Повторное открытие протокола
возвращает `ongoing`. Победители кубка и суперкубка определяются при продвижении по сетке
(задача 2.9) и в суперкубке (задача 2.10). Сервисы делают flush, но не commit.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import Match, Tournament, TournamentTeam
from app.models.enums import MatchStatus, TournamentStatus, TournamentType
from app.services.audit import log_action
from app.services.bracket import match_winner
from app.services.standings import get_standings
from app.services.tournaments import get_tournament


async def _has_pending_matches(session: AsyncSession, tournament_id: int) -> bool:
    """Есть ли матчи, которые ещё не сыграны и не отменены."""
    found = await session.scalar(
        select(Match.id)
        .where(
            Match.tournament_id == tournament_id,
            Match.status.in_((MatchStatus.SCHEDULED, MatchStatus.POSTPONED)),
        )
        .limit(1)
    )
    return found is not None


async def update_status_after_close(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> Tournament | None:
    """Обновляет статус турнира после закрытия протокола матча (ТЗ, 2.11).

    `planned` переходит в `ongoing`. Лига становится `finished`, когда все её матчи сыграны или
    отменены; победителем становится 1-е место таблицы.
    """
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None:
        return None
    changed = False
    if tournament.status == TournamentStatus.PLANNED:
        tournament.status = TournamentStatus.ONGOING
        changed = True
    if (
        tournament.type == TournamentType.LEAGUE
        and tournament.status != TournamentStatus.FINISHED
        and not await _has_pending_matches(session, tournament.id)
    ):
        standings = await get_standings(session, tournament.id)
        tournament.status = TournamentStatus.FINISHED
        tournament.winner_team_id = standings[0].team_id if standings else None
        changed = True
    if changed:
        await session.flush()
        await log_action(
            session,
            actor_id,
            "tournament.status",
            "tournament",
            tournament.id,
            {"status": tournament.status.value, "winner_team_id": tournament.winner_team_id},
        )
    return tournament


async def update_status_after_reopen(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> Tournament | None:
    """Повторное открытие протокола возвращает турнир в `ongoing` (ТЗ, 2.11).

    У завершённой лиги и кубка снимается победитель: он будет пересчитан при повторном
    закрытии (лига — по таблице, кубок — продвижением по сетке).
    """
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.status == TournamentStatus.ONGOING:
        return tournament
    was_finished = tournament.status == TournamentStatus.FINISHED
    tournament.status = TournamentStatus.ONGOING
    if was_finished and tournament.type in (TournamentType.LEAGUE, TournamentType.CUP):
        tournament.winner_team_id = None  # победитель будет пересчитан при повторном закрытии
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament.status",
        "tournament",
        tournament.id,
        {"status": tournament.status.value},
    )
    return tournament


async def _determine_winner(session: AsyncSession, tournament: Tournament) -> int | None:
    """Победитель турнира по его типу: таблица лиги, финал кубка, матч суперкубка."""
    if tournament.type == TournamentType.LEAGUE:
        standings = await get_standings(session, tournament.id)
        return standings[0].team_id if standings else None
    if tournament.type == TournamentType.SUPERCUP:
        match = await session.scalar(select(Match).where(Match.tournament_id == tournament.id))
        return match_winner(match) if match is not None else None
    final = await session.scalar(
        select(Match)
        .where(Match.tournament_id == tournament.id)
        .order_by(Match.round.desc(), Match.bracket_slot.desc())
        .limit(1)
    )
    return match_winner(final) if final is not None else None


async def finish_tournament(
    session: AsyncSession, tournament_id: int, *, actor_id: int | None = None
) -> Tournament:
    """Ручное завершение турнира админом с определением победителя (ТЗ, 2.11)."""
    tournament = await get_tournament(session, tournament_id)
    tournament.status = TournamentStatus.FINISHED
    winner = await _determine_winner(session, tournament)
    if winner is not None:
        tournament.winner_team_id = winner
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament.finish",
        "tournament",
        tournament.id,
        {"winner_team_id": tournament.winner_team_id},
    )
    return tournament


async def set_winner(
    session: AsyncSession, tournament_id: int, team_id: int, *, actor_id: int | None = None
) -> Tournament:
    """Ручное назначение победителя турнира админом (ТЗ, 2.11). Команда должна участвовать в турнире."""
    tournament = await get_tournament(session, tournament_id)
    if await session.get(TournamentTeam, (tournament.id, team_id)) is None:
        raise NotFoundError("Команда не участвует в этом турнире", code="TOURNAMENT_TEAM_NOT_FOUND")
    tournament.winner_team_id = team_id
    await session.flush()
    await log_action(
        session,
        actor_id,
        "tournament.set_winner",
        "tournament",
        tournament.id,
        {"winner_team_id": team_id},
    )
    return tournament
