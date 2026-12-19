import { Link } from 'react-router-dom';
import type { MatchDetail } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import {
  formatMatchDateTime,
  getMatchDateParts,
  getMatchOutcome,
  getMatchStatusBadge,
  roundLabel,
  shortTournamentName,
  technicalResultLabel,
} from '../../lib/format';
import { hasPenalties, missingTeamLabel, protocolStatusLabel } from '../../lib/match';
import { CalendarIcon, ChevronLeftIcon, MapPinIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './MatchHero.css';

interface MatchHeroProps {
  match: MatchDetail;
  logos: TeamLogoMap;
}

interface HeroTeam {
  side: 'home' | 'away';
  team: MatchDetail['home_team'];
  name: string;
}

/**
 * Шапка протокола матча: команды со счётом, пенальти и технический результат, дата, площадка
 * и статус протокола. Для несыгранного матча вместо счёта показывается дата и время начала.
 */
export function MatchHero({ match, logos }: MatchHeroProps) {
  const { tournament } = match;
  const date = getMatchDateParts(match.scheduled_at);
  const outcome = getMatchOutcome(match);
  const statusBadge = getMatchStatusBadge(match);
  const isFinished = match.status === 'finished';
  const hasScore = isFinished || match.home_score != null || match.away_score != null;
  const penalties = hasPenalties(match);
  const showProtocol = match.protocol_status === 'closed' || isFinished;

  const placeholder = missingTeamLabel(match.status);
  const teams: HeroTeam[] = [
    { side: 'home', team: match.home_team ?? null, name: match.home_team?.name ?? placeholder },
    { side: 'away', team: match.away_team ?? null, name: match.away_team?.name ?? placeholder },
  ];

  const isWinner = (side: HeroTeam['side']) => {
    if (!isFinished) return false;
    return side === 'home' ? outcome.homeWon : outcome.awayWon;
  };
  const isLoser = (side: HeroTeam['side']) => {
    if (!isFinished) return false;
    return side === 'home' ? outcome.awayWon : outcome.homeWon;
  };

  const renderTeam = (item: HeroTeam) => {
    const classes = ['match-hero__team', `match-hero__team--${item.side}`];
    if (!item.team) classes.push('is-tbd');
    else if (isWinner(item.side)) classes.push('is-winner');
    else if (isLoser(item.side)) classes.push('is-loser');

    const content = (
      <>
        {item.team ? (
          <TeamLogo
            name={item.name}
            logoUrl={logos.get(item.team.id)}
            size="lg"
            className="match-hero__logo"
          />
        ) : null}
        <span className="match-hero__team-name">{item.name}</span>
      </>
    );

    return item.team ? (
      <Link to={`/teams/${item.team.id}`} className={classes.join(' ')} title={item.name}>
        {content}
      </Link>
    ) : (
      <span className={classes.join(' ')}>{content}</span>
    );
  };

  const dateTimeLabel = formatMatchDateTime(match.scheduled_at);

  return (
    <section
      className={`match-hero match-hero--${tournament.type}`}
      aria-labelledby="match-hero-title"
    >
      <div className="container">
        <div className="match-hero__panel">
          <div className="match-hero__top">
            <Link to="/matches" className="match-hero__back">
              <ChevronLeftIcon width={13} height={13} />
              Все матчи
            </Link>
            <Link
              to={`/tournaments/${tournament.id}`}
              className={`match-hero__tour match-hero__tour--${tournament.type}`}
              title={tournament.name}
            >
              {shortTournamentName(tournament.name)}
            </Link>
            <span className="match-hero__round">{roundLabel(tournament.type, match.round)}</span>
            {statusBadge ? (
              <span className={`match-hero__status match-hero__status--${statusBadge.tone}`}>
                {statusBadge.label}
              </span>
            ) : null}
          </div>

          <h1 id="match-hero-title" className="match-hero__board">
            {renderTeam(teams[0])}
            <span className="match-hero__center">
              {hasScore ? (
                <span className="match-hero__score">
                  <span className={`match-hero__score-value${isLoser('home') ? ' is-loser' : ''}`}>
                    {match.home_score ?? '—'}
                  </span>
                  <span className="match-hero__score-sep" aria-hidden="true">
                    :
                  </span>
                  <span className={`match-hero__score-value${isLoser('away') ? ' is-loser' : ''}`}>
                    {match.away_score ?? '—'}
                  </span>
                </span>
              ) : date.dateTime ? (
                <span className="match-hero__kickoff">
                  <span className="match-hero__kickoff-day">{date.dateLabel}</span>
                  {date.timeLabel ? (
                    <span className="match-hero__kickoff-time">{date.timeLabel}</span>
                  ) : null}
                </span>
              ) : (
                <span className="match-hero__kickoff match-hero__kickoff--empty">
                  Дата не назначена
                </span>
              )}

              {penalties ? (
                <span className="match-hero__note match-hero__note--penalties">
                  Пенальти: {match.home_penalties} : {match.away_penalties}
                </span>
              ) : null}
              {match.technical_result ? (
                <span className="match-hero__note">
                  {technicalResultLabel(match.technical_result)}
                </span>
              ) : null}
            </span>
            {renderTeam(teams[1])}
          </h1>

          <div className="match-hero__meta">
            {hasScore ? (
              dateTimeLabel ? (
                <span className="match-hero__chip">
                  <CalendarIcon width={14} height={14} />
                  <time className="match-hero__chip-text" dateTime={date.dateTime ?? undefined}>
                    {dateTimeLabel}
                  </time>
                </span>
              ) : (
                <span className="match-hero__chip match-hero__chip--muted">Дата не назначена</span>
              )
            ) : null}

            <span className="match-hero__chip">
              {match.venue ? (
                <>
                  <MapPinIcon width={14} height={14} />
                  <span
                    className="match-hero__chip-text"
                    title={match.venue.address ?? match.venue.name}
                  >
                    {match.venue.name}
                  </span>
                </>
              ) : (
                <span className="match-hero__chip--muted">Площадка не указана</span>
              )}
            </span>

            {showProtocol ? (
              <span
                className={`match-hero__chip match-hero__protocol match-hero__protocol--${match.protocol_status}`}
              >
                <span className="match-hero__protocol-dot" aria-hidden="true" />
                Протокол {protocolStatusLabel(match.protocol_status).toLowerCase()}
              </span>
            ) : null}
          </div>
        </div>
      </div>
    </section>
  );
}
