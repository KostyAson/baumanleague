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
import { ChevronRightIcon, MapPinIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './MatchRow.css';

interface MatchRowProps {
  match: MatchListItem;
  logos: TeamLogoMap;
  /** Показать турнир в шапке строки: нужен на страницах команд и игроков. */
  showTournament?: boolean;
}

/** Строка матча в списках расписания и результатов (турнир, команда, игрок). */
export function MatchRow({ match, logos, showTournament = false }: MatchRowProps) {
  const date = getMatchDateParts(match.scheduled_at);
  const outcome = getMatchOutcome(match);
  const badge = getMatchStatusBadge(match);
  const isFinished = match.status === 'finished';
  const showScore = isFinished || match.home_score != null || match.away_score != null;

  const teamRows = [
    {
      side: 'home',
      team: match.home_team,
      score: match.home_score,
      won: outcome.homeWon,
      lost: outcome.awayWon,
    },
    {
      side: 'away',
      team: match.away_team,
      score: match.away_score,
      won: outcome.awayWon,
      lost: outcome.homeWon,
    },
  ];

  const homeName = match.home_team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');
  const awayName = match.away_team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');

  const notes: string[] = [];
  if (match.technical_result) notes.push(technicalResultLabel(match.technical_result));
  if (isFinished && match.home_penalties != null && match.away_penalties != null) {
    notes.push(`Пенальти: ${match.home_penalties}:${match.away_penalties}`);
  }

  return (
    <article className={`tournament-match${isFinished ? ' is-finished' : ''}`}>
      <div className="tournament-match__top">
        {showTournament ? (
          <Link
            to={`/tournaments/${match.tournament.id}`}
            className={`${tournamentTagClass(match.tournament.type)} tournament-match__tag`}
            title={match.tournament.name}
          >
            <span>{shortTournamentName(match.tournament.name)}</span>
          </Link>
        ) : null}
        <span className="tournament-match__round">
          {roundLabel(match.tournament.type, match.round)}
        </span>
        <span className="tournament-match__date">
          {date.dateTime ? (
            <time dateTime={date.dateTime} aria-label={date.fullLabel}>
              {date.dateLabel}
              {date.timeLabel ? `, ${date.timeLabel}` : ''}
            </time>
          ) : (
            'Дата не назначена'
          )}
        </span>
        {badge ? (
          <span className={`tournament-match__status tournament-match__status--${badge.tone}`}>
            {badge.label}
          </span>
        ) : null}
      </div>

      <div className="tournament-match__teams">
        {teamRows.map((row) => {
          const name = row.team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');
          const rowClasses = ['tournament-match__team'];
          if (!row.team) {
            rowClasses.push('is-tbd');
          } else if (isFinished) {
            if (row.won) rowClasses.push('is-winner');
            else if (row.lost) rowClasses.push('is-loser');
          }

          const teamContent = (
            <>
              <TeamLogo
                name={name}
                logoUrl={row.team ? logos.get(row.team.id) : undefined}
                size="sm"
              />
              <span className="tournament-match__name">{name}</span>
            </>
          );

          return (
            <div key={row.side} className={rowClasses.join(' ')}>
              {row.team ? (
                <Link
                  to={`/teams/${row.team.id}`}
                  className="tournament-match__team-link"
                  title={name}
                >
                  {teamContent}
                </Link>
              ) : (
                <span className="tournament-match__team-link">{teamContent}</span>
              )}
              {showScore ? (
                <span
                  className={`tournament-match__score${row.score == null ? ' is-missing' : ''}`}
                >
                  {row.score ?? '—'}
                </span>
              ) : null}
            </div>
          );
        })}
      </div>

      {notes.length > 0 ? <p className="tournament-match__note">{notes.join(' · ')}</p> : null}

      <div className="tournament-match__foot">
        <span className="tournament-match__venue">
          {match.venue ? (
            <>
              <MapPinIcon width={13} height={13} />
              <span title={match.venue.address ?? match.venue.name}>{match.venue.name}</span>
            </>
          ) : (
            <span className="tournament-match__muted">Площадка не указана</span>
          )}
        </span>

        <Link
          to={`/matches/${match.id}`}
          className="tournament-match__more"
          aria-label={`Открыть матч: ${homeName} — ${awayName}`}
        >
          Протокол
          <ChevronRightIcon width={13} height={13} />
        </Link>
      </div>
    </article>
  );
}
