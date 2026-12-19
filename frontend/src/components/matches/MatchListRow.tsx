import { Link } from 'react-router-dom';
import type { MatchListItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import {
  getMatchDateParts,
  getMatchOutcome,
  getMatchStatusBadge,
  roundLabel,
  shortTournamentName,
  technicalResultLabel,
} from '../../lib/format';
import { tournamentTagClass } from '../../lib/profile';
import { MapPinIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './MatchListRow.css';

interface MatchListRowProps {
  match: MatchListItem;
  logos: TeamLogoMap;
  /** Показать турнир в строке: нужен, когда в списке матчи разных турниров. */
  showTournament?: boolean;
  /** Показывать дату в строке: на странице матчей дата вынесена в заголовок дня. */
  showDate?: boolean;
}

/** Строка календаря: слева время и площадка, по центру команды и счёт, справа тур. */
export function MatchListRow({
  match,
  logos,
  showTournament = false,
  showDate = true,
}: MatchListRowProps) {
  const date = getMatchDateParts(match.scheduled_at);
  const outcome = getMatchOutcome(match);
  const badge = getMatchStatusBadge(match);
  const isFinished = match.status === 'finished';
  const showScore = isFinished || match.home_score != null || match.away_score != null;

  const homeName = match.home_team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');
  const awayName = match.away_team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');

  const notes: string[] = [];
  if (match.technical_result) notes.push(technicalResultLabel(match.technical_result));
  if (isFinished && match.home_penalties != null && match.away_penalties != null) {
    notes.push(`Пенальти: ${match.home_penalties}:${match.away_penalties}`);
  }

  const teamRow = (side: 'home' | 'away') => {
    const isHome = side === 'home';
    const team = isHome ? match.home_team : match.away_team;
    const name = isHome ? homeName : awayName;
    const won = isHome ? outcome.homeWon : outcome.awayWon;

    const classes = ['match-line__team', `match-line__team--${side}`];
    if (!team) classes.push('is-tbd');
    else if (isFinished && won) classes.push('is-winner');

    const content = (
      <>
        {isHome ? (
          <>
            <TeamLogo name={name} logoUrl={team ? logos.get(team.id) : undefined} size="sm" />
            <span className="match-line__name">{name}</span>
          </>
        ) : (
          <>
            <span className="match-line__name">{name}</span>
            <TeamLogo name={name} logoUrl={team ? logos.get(team.id) : undefined} size="sm" />
          </>
        )}
      </>
    );

    return team ? (
      <Link to={`/teams/${team.id}`} className={classes.join(' ')} title={name}>
        {content}
      </Link>
    ) : (
      <span className={classes.join(' ')}>{content}</span>
    );
  };

  const scoreClasses = ['match-line__score'];
  if (!showScore) scoreClasses.push('is-pending');

  return (
    <article className="match-line">
      <div className="match-line__meta">
        {showDate ? (
          date.dateTime ? (
            <time className="match-line__when" dateTime={date.dateTime} aria-label={date.fullLabel}>
              <span className="match-line__date">{date.dateLabel}</span>
              {date.timeLabel ? <span className="match-line__time">{date.timeLabel}</span> : null}
            </time>
          ) : (
            <span className="match-line__when match-line__when--empty">Дата не назначена</span>
          )
        ) : date.timeLabel ? (
          <time
            className="match-line__when"
            dateTime={date.dateTime ?? undefined}
            aria-label={date.fullLabel}
          >
            <span className="match-line__time">{date.timeLabel}</span>
          </time>
        ) : (
          <span className="match-line__when match-line__when--empty">Время не назначено</span>
        )}
        <span className="match-line__venue">
          {match.venue ? (
            <>
              <MapPinIcon width={13} height={13} />
              <span title={match.venue.address ?? match.venue.name}>{match.venue.name}</span>
            </>
          ) : (
            <span className="match-line__muted">Площадка не указана</span>
          )}
        </span>
        {badge ? (
          <span className={`match-line__status match-line__status--${badge.tone}`}>
            {badge.label}
          </span>
        ) : null}
      </div>

      <div className="match-line__center">
        <div className="match-line__teams">
          {teamRow('home')}
          <Link
            to={`/matches/${match.id}`}
            className={scoreClasses.join(' ')}
            aria-label={`Открыть протокол матча: ${homeName} — ${awayName}`}
            title="Открыть протокол матча"
          >
            {showScore ? (
              <>
                <span className={`match-line__score-value${outcome.homeWon ? ' is-winner' : ''}`}>
                  {match.home_score ?? '—'}
                </span>
                <span className="match-line__score-sep">:</span>
                <span className={`match-line__score-value${outcome.awayWon ? ' is-winner' : ''}`}>
                  {match.away_score ?? '—'}
                </span>
              </>
            ) : (
              <span className="match-line__score-pending">—</span>
            )}
          </Link>
          {teamRow('away')}
        </div>
        {notes.length > 0 ? <p className="match-line__note">{notes.join(' · ')}</p> : null}
      </div>

      <div className="match-line__side">
        {showTournament ? (
          <Link
            to={`/tournaments/${match.tournament.id}`}
            className={`${tournamentTagClass(match.tournament.type)} match-line__tag`}
            title={match.tournament.name}
          >
            <span>{shortTournamentName(match.tournament.name)}</span>
          </Link>
        ) : null}
        <span className="match-line__round">{roundLabel(match.tournament.type, match.round)}</span>
      </div>
    </article>
  );
}
