"""Суперкубок (ТЗ, раздел 3.5).

Один матч в сезоне между победителем Лиги инженеров и победителем Кубка специалистов. Если
победители совпадают, вторым участником играет 2-е место Лиги инженеров. Участников определяет
система, админ может их изменить. Победитель записывается в `winner_team_id` после закрытия
протокола. Сервисы делают flush, но не commit; каждое изменение пишется в аудит.
"""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Division, Match, MatchEvent, MatchLineup, Team, Tournament, TournamentTeam
from app.models.enums import MatchStatus, ProtocolStatus, TournamentStatus, TournamentType
from app.services.audit import log_action
from app.services.bracket import match_winner
from app.services.seasons import get_season
from app.services.standings import get_standings
from app.services.tournaments import create_supercup

ENGINEERS_LEVEL = 1  # Лига инженеров — лига дивизиона с уровнем 1


async def _engineers_league(session: AsyncSession, season_id: int) -> Tournament:
    tournament = await session.scalar(
        select(Tournament)
        .join(Division, Division.id == Tournament.division_id)
        .where(
            Tournament.season_id == season_id,
            Tournament.type == TournamentType.LEAGUE,
            Division.level == ENGINEERS_LEVEL,
        )
    )
    if tournament is None:
        raise NotFoundError("Лига инженеров не найдена", code="LEAGUE_NOT_FOUND")
    return tournament


async def _cup(session: AsyncSession, season_id: int) -> Tournament:
    tournament = await session.scalar(
        select(Tournament).where(
            Tournament.season_id == season_id, Tournament.type == TournamentType.CUP
        )
    )
    if tournament is None:
        raise NotFoundError("Кубок специалистов не найден", code="CUP_NOT_FOUND")
    return tournament


async def _supercup_tournament(session: AsyncSession, season_id: int) -> Tournament | None:
    return await session.scalar(
        select(Tournament).where(
            Tournament.season_id == season_id, Tournament.type == TournamentType.SUPERCUP
        )
    )


async def determine_supercup_participants(
    session: AsyncSession, season_id: int, *, actor_id: int | None = None
) -> Match:
    """Определяет участников суперкубка и создаёт/обновляет его единственный матч (ТЗ, 3.5).

    Победитель Кубка и победитель Лиги инженеров; если это одна команда, вторым играет 2-е
    место Лиги инженеров. Турнир суперкубка создаётся автоматически, если его ещё нет. Лига и
    кубок должны быть завершены и иметь победителя, иначе `TOURNAMENTS_NOT_FINISHED`.
    """
    season = await get_season(session, season_id)
    league = await _engineers_league(session, season.id)
    cup = await _cup(session, season.id)
    if league.status != TournamentStatus.FINISHED or cup.status != TournamentStatus.FINISHED:
        raise ConflictError("TOURNAMENTS_NOT_FINISHED", "Лига и кубок должны быть завершены")
    if league.winner_team_id is None or cup.winner_team_id is None:
        raise ConflictError("TOURNAMENTS_NOT_FINISHED", "У лиги и кубка должны быть победители")

    home_team_id = league.winner_team_id
    away_team_id = cup.winner_team_id
    if home_team_id == away_team_id:
        standings = await get_standings(session, league.id)
        if len(standings) < 2:
            raise ConflictError("TOURNAMENTS_NOT_FINISHED", "В лиге нет второго места")
        away_team_id = standings[1].team_id
    return await _store_participants(
        session, season.id, home_team_id, away_team_id, actor_id=actor_id
    )


async def set_supercup_participants(
    session: AsyncSession,
    season_id: int,
    home_team_id: int,
    away_team_id: int,
    *,
    actor_id: int | None = None,
) -> Match:
    """Ручная правка участников суперкубка админом (ТЗ, 3.5)."""
    season = await get_season(session, season_id)
    return await _store_participants(
        session, season.id, home_team_id, away_team_id, actor_id=actor_id
    )


async def _sync_participants(
    session: AsyncSession, tournament_id: int, team_ids: tuple[int, int]
) -> None:
    """Синхронизирует `tournament_team` суперкубка с участниками матча.

    Лишние участники удаляются, недостающие добавляются: ручное назначение победителя
    (`tournament_status.set_winner`) требует записи `tournament_team`, а публичная
    страница турнира показывает участников из неё (ТЗ, 3.5, 5 п. 3).
    """
    rows = {
        row.team_id: row
        for row in await session.scalars(
            select(TournamentTeam).where(TournamentTeam.tournament_id == tournament_id)
        )
    }
    for team_id, row in rows.items():
        if team_id not in team_ids:
            await session.delete(row)
    for team_id in team_ids:
        if team_id not in rows:
            session.add(TournamentTeam(tournament_id=tournament_id, team_id=team_id))
    await session.flush()


async def _clear_match_data(session: AsyncSession, match: Match) -> None:
    """При смене участников суперкубка очищаются составы, события, счёт и MVP матча."""
    await session.execute(delete(MatchLineup).where(MatchLineup.match_id == match.id))
    await session.execute(delete(MatchEvent).where(MatchEvent.match_id == match.id))
    match.home_score = None
    match.away_score = None
    match.home_penalties = None
    match.away_penalties = None
    match.mvp_player_id = None
    match.technical_result = None
    await session.flush()


async def _store_participants(
    session: AsyncSession,
    season_id: int,
    home_team_id: int,
    away_team_id: int,
    *,
    actor_id: int | None = None,
) -> Match:
    """Создаёт или обновляет единственный матч суперкубка с заданными участниками."""
    tournament = await _supercup_tournament(session, season_id)
    if tournament is None:
        tournament = await create_supercup(session, season_id, actor_id=actor_id)
    if home_team_id == away_team_id:
        raise AppError("VALIDATION_ERROR", "Команды суперкубка должны различаться")
    for team_id in (home_team_id, away_team_id):
        if await session.get(Team, team_id) is None:
            raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")

    match = await session.scalar(select(Match).where(Match.tournament_id == tournament.id))
    if match is None:
        match = Match(
            tournament_id=tournament.id,
            round=1,
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            status=MatchStatus.SCHEDULED,
        )
        session.add(match)
    else:
        if match.protocol_status == ProtocolStatus.CLOSED:
            raise ConflictError("PROTOCOL_CLOSED", "Протокол суперкубка уже закрыт")
        if (match.home_team_id, match.away_team_id) != (home_team_id, away_team_id):
            await _clear_match_data(session, match)
        match.home_team_id = home_team_id
        match.away_team_id = away_team_id
    await session.flush()
    await _sync_participants(session, tournament.id, (home_team_id, away_team_id))
    await log_action(
        session,
        actor_id,
        "supercup.set_participants",
        "tournament",
        tournament.id,
        {"home_team_id": home_team_id, "away_team_id": away_team_id},
    )
    return match


async def record_supercup_winner(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> Tournament | None:
    """Победитель суперкубка после закрытия протокола (ТЗ, 3.5). Вызывается из `close_protocol`."""
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.type != TournamentType.SUPERCUP:
        return None
    tournament.winner_team_id = match_winner(match)
    tournament.status = TournamentStatus.FINISHED
    await session.flush()
    await log_action(
        session,
        actor_id,
        "supercup.finalize",
        "tournament",
        tournament.id,
        {"winner_team_id": tournament.winner_team_id},
    )
    return tournament


async def retract_supercup_winner(
    session: AsyncSession, match: Match, *, actor_id: int | None = None
) -> Tournament | None:
    """Снимает победителя суперкубка при повторном открытии протокола (ТЗ, 2.7)."""
    tournament = await session.get(Tournament, match.tournament_id)
    if tournament is None or tournament.type != TournamentType.SUPERCUP:
        return None
    tournament.winner_team_id = None
    await session.flush()
    await log_action(session, actor_id, "supercup.retract", "tournament", tournament.id, {})
    return tournament

