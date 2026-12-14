"""Фабрики тестовых данных. Все функции делают flush, но не commit."""

from datetime import date
from itertools import count

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import (
    AwardType,
    Division,
    Match,
    Player,
    PlayerAward,
    Season,
    SquadMembership,
    Team,
    Tournament,
    TournamentTeam,
    User,
    Venue,
)
from app.models.enums import (
    JoinedVia,
    MatchStatus,
    ProtocolStatus,
    SeasonHalf,
    TournamentType,
    UserRole,
)

_seq = count(1)


def _n() -> int:
    return next(_seq)


async def make_season(
    session: AsyncSession,
    *,
    year: int | None = None,
    half: SeasonHalf = SeasonHalf.SPRING,
    start_date: date | None = None,
    end_date: date | None = None,
    is_current: bool = False,
) -> Season:
    year = year or 2000 + _n()
    season = Season(
        year=year,
        half=half,
        name=f"{'Весна' if half == SeasonHalf.SPRING else 'Осень'} {year}",
        start_date=start_date or date(year, 2 if half == SeasonHalf.SPRING else 9, 1),
        end_date=end_date or date(year, 6 if half == SeasonHalf.SPRING else 12, 30),
        is_current=is_current,
    )
    session.add(season)
    await session.flush()
    return season


async def make_division(session: AsyncSession, level: int | None = None) -> Division:
    level = level or 100 + _n()
    division = Division(name=f"Дивизион {level}", level=level)
    session.add(division)
    await session.flush()
    return division


async def make_team(session: AsyncSession, name: str | None = None) -> Team:
    n = _n()
    team = Team(name=name or f"Команда {n}", short_name=f"К{n}")
    session.add(team)
    await session.flush()
    return team


async def make_player(
    session: AsyncSession,
    *,
    last_name: str | None = None,
    first_name: str = "Иван",
    birth_date: date | None = None,
    is_legionnaire: bool = False,
) -> Player:
    player = Player(
        last_name=last_name or f"Игрок{_n()}",
        first_name=first_name,
        birth_date=birth_date,
        is_legionnaire=is_legionnaire,
    )
    session.add(player)
    await session.flush()
    return player


async def make_membership(
    session: AsyncSession,
    player: Player,
    team: Team,
    season: Season,
    *,
    joined_on: date | None = None,
    left_on: date | None = None,
    joined_via: JoinedVia = JoinedVia.INITIAL,
    left_via=None,
) -> SquadMembership:
    membership = SquadMembership(
        player_id=player.id,
        team_id=team.id,
        season_id=season.id,
        joined_on=joined_on or season.start_date,
        left_on=left_on,
        joined_via=joined_via,
        left_via=left_via,
    )
    session.add(membership)
    await session.flush()
    return membership


async def make_tournament(
    session: AsyncSession,
    season: Season,
    *,
    type: TournamentType = TournamentType.LEAGUE,
    division: Division | None = None,
    rounds_count: int = 1,
    teams: list[Team] | None = None,
) -> Tournament:
    if type == TournamentType.LEAGUE and division is None:
        division = await make_division(session)
    tournament = Tournament(
        season_id=season.id,
        type=type,
        division_id=division.id if division else None,
        name=f"{type.value} {_n()}",
        rounds_count=rounds_count,
    )
    session.add(tournament)
    await session.flush()
    for team in teams or []:
        session.add(TournamentTeam(tournament_id=tournament.id, team_id=team.id))
    await session.flush()
    return tournament


async def make_match(
    session: AsyncSession,
    tournament: Tournament,
    home: Team | None,
    away: Team | None,
    *,
    round: int = 1,
    home_score: int | None = None,
    away_score: int | None = None,
    status: MatchStatus | None = None,
    referee_name: str | None = None,
    **extra,
) -> Match:
    """Если счёт указан, матч считается сыгранным и с закрытым протоколом."""
    played = home_score is not None
    match = Match(
        tournament_id=tournament.id,
        round=round,
        home_team_id=home.id if home else None,
        away_team_id=away.id if away else None,
        home_score=home_score,
        away_score=away_score,
        status=status or (MatchStatus.FINISHED if played else MatchStatus.SCHEDULED),
        protocol_status=ProtocolStatus.CLOSED if played else ProtocolStatus.OPEN,
        referee_name=referee_name,
        **extra,
    )
    session.add(match)
    await session.flush()
    return match


async def make_user(
    session: AsyncSession,
    *,
    role: UserRole = UserRole.ADMIN,
    team: Team | None = None,
    login: str | None = None,
    password: str = "password-123",
    full_name: str | None = None,
) -> User:
    user = User(
        login=login or f"user{_n()}",
        password_hash=hash_password(password),
        role=role,
        team_id=team.id if team else None,
        full_name=full_name,
    )
    session.add(user)
    await session.flush()
    return user


async def make_window(session: AsyncSession, season: Season, starts_on: date, ends_on: date):
    from app.models import TransferWindow

    window = TransferWindow(season_id=season.id, starts_on=starts_on, ends_on=ends_on)
    session.add(window)
    await session.flush()
    return window


async def make_venue(
    session: AsyncSession, *, name: str | None = None, address: str | None = None
) -> Venue:
    venue = Venue(name=name or f"Площадка {_n()}", address=address)
    session.add(venue)
    await session.flush()
    return venue


async def make_award_type(session: AsyncSession, *, name: str | None = None) -> AwardType:
    award_type = AwardType(name=name or f"Награда {_n()}")
    session.add(award_type)
    await session.flush()
    return award_type


async def make_player_award(
    session: AsyncSession,
    award_type: AwardType,
    season: Season,
    player: Player,
    *,
    tournament: Tournament | None = None,
    team: Team | None = None,
) -> PlayerAward:
    award = PlayerAward(
        award_type_id=award_type.id,
        season_id=season.id,
        tournament_id=tournament.id if tournament else None,
        player_id=player.id,
        team_id=team.id if team else None,
    )
    session.add(award)
    await session.flush()
    return award
