import { Link } from 'react-router-dom';
import type { MatchListItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import {
  getMatchDateParts,
  getMatchOutcome,
  roundLabel,
  shortTournamentName,
  technicalResultLabel,
} from '../../lib/format';
import { ChevronRightIcon, MapPinIcon } from '../ui/Icons';
import { TeamLogo } from '../ui/TeamLogo';
import './MatchCard.css';

interface MatchCardProps {
  match: MatchListItem;
  variant: 'upcoming' | 'recent';
  logos: TeamLogoMap;
}

function statusBadge(match: MatchListItem): { label: string; tone: 'amber' | 'red' } | null {
  if (match.status === 'postponed') return { label: 'Перенесён', tone: 'amber' };
  if (match.status === 'cancelled') return { label: 'Отменён', tone: 'red' };
  return null;
}

function tournamentTagClass(type: MatchListItem['tournament']['type']): string {
  if (type === 'cup') return 'tag tag--cup';
  if (type === 'supercup') return 'tag tag--supercup';
  return 'tag';
}

export function MatchCard({ match, variant, logos }: MatchCardProps) {
  const date = getMatchDateParts(match.scheduled_at);
  const outcome = getMatchOutcome(match);
  const badge = statusBadge(match);
  const isFinished = match.status === 'finished';
  const { tournament } = match;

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

  const teamName = (team: MatchListItem['home_team']) =>
    team?.name ?? (isFinished ? 'Команда не определена' : 'Уточняется');

  const homeName = teamName(match.home_team);
  const awayName = teamName(match.away_team);

  const penaltiesPlayed =
    isFinished && match.home_penalties != null && match.away_penalties != null;
  const notes: string[] = [];
  if (match.technical_result) notes.push(technicalResultLabel(match.technical_result));
  if (penaltiesPlayed) {
    notes.push(`Серия пенальти: ${match.home_penalties}:${match.away_penalties}`);
  }

  return (
    <article className={`match-card match-card--${variant}`}>
      <div className="match-card__top">
        <Link
          to={`/tournaments/${tournament.id}`}
          className={tournamentTagClass(tournament.type)}
          title={tournament.name}
        >
          <span>{shortTournamentName(tournament.name)}</span>
        </Link>

        <div className="match-card__meta">
          <span className="match-card__round">{roundLabel(tournament.type, match.round)}</span>
          {badge ? (
            <span className={`match-card__status match-card__status--${badge.tone}`}>
              <span className="match-card__status-dot" aria-hidden="true" />
              {badge.label}
            </span>
          ) : null}
        </div>
      </div>

      <div className="match-card__main">
        <div className="match-card__when">
          {date.dateTime ? (
            <time dateTime={date.dateTime} className="match-card__date" aria-label={date.fullLabel}>
              <span className="match-card__day">{date.day}</span>
              <span className="match-card__month">{date.month}</span>
              {date.timeLabel ? <span className="match-card__time">{date.timeLabel}</span> : null}
            </time>
          ) : (
            <span className="match-card__date match-card__date--tbd">Дата не назначена</span>
          )}
        </div>

        <div className="match-card__teams">
          {teamRows.map((row) => {
            const rowClasses = ['match-card__team-row'];
            if (!row.team) {
              rowClasses.push('is-tbd');
            } else if (isFinished) {
              if (row.won) rowClasses.push('is-winner');
              else if (row.lost) rowClasses.push('is-loser');
            }

            const name = teamName(row.team);
            const scoreMissing = row.score == null;
            const teamContent = (
              <>
                <TeamLogo
                  name={name}
                  logoUrl={row.team ? logos.get(row.team.id) : undefined}
                  size="md"
                />
                <span className="match-card__team-name">{name}</span>
              </>
            );

            return (
              <div key={row.side} className={rowClasses.join(' ')}>
                {row.team ? (
                  <Link to={`/teams/${row.team.id}`} className="match-card__team-link" title={name}>
                    {teamContent}
                  </Link>
                ) : (
                  <span className="match-card__team-link" title={name}>
                    {teamContent}
                  </span>
                )}
                {isFinished ? (
                  <span
                    className={`match-card__score${
                      scoreMissing ? ' match-card__score--missing' : ''
                    }`}
                  >
                    {scoreMissing ? '—' : row.score}
                  </span>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>

      {notes.length > 0 ? <p className="match-card__note">{notes.join(' · ')}</p> : null}

      <div className="match-card__footer">
        <span className="match-card__venue">
          {match.venue ? (
            <>
              <MapPinIcon width={14} height={14} />
              <span title={match.venue.address ?? match.venue.name}>{match.venue.name}</span>
            </>
          ) : (
            <span className="match-card__muted">Площадка не указана</span>
          )}
        </span>

        <Link
          to={`/matches/${match.id}`}
          className="match-card__more"
          aria-label={`Открыть матч: ${homeName} — ${awayName}`}
        >
          Подробнее
          <ChevronRightIcon width={14} height={14} />
        </Link>
      </div>
    </article>
  );
}
