import { Link } from 'react-router-dom';
import type { MatchListItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import {
  getMatchDateParts,
  getMatchOutcome,
  getMatchStatusBadge,
  roundLabel,
  technicalResultLabel,
} from '../../lib/format';
import { selectRecentMatches, selectUpcomingMatches } from '../../lib/tournaments';
import { CalendarIcon, ChevronRightIcon, MapPinIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import './panels.css';
import './TournamentMatchesCard.css';

interface TournamentMatchesCardProps {
  tournamentId: number;
  matches: MatchListItem[] | undefined;
  loading: boolean;
  errorText: string | null;
  onRetry: () => void;
  fetching: boolean;
  logos: TeamLogoMap;
}

interface MatchRowProps {
  match: MatchListItem;
  logos: TeamLogoMap;
}

function TournamentMatchRow({ match, logos }: MatchRowProps) {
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

interface MatchColumnProps {
  title: string;
  tone: 'upcoming' | 'recent';
  matches: MatchListItem[];
  emptyText: string;
  logos: TeamLogoMap;
}

function MatchColumn({ title, tone, matches, emptyText, logos }: MatchColumnProps) {
  return (
    <div className="tournament-panel tournament-matches-panel">
      <h3 className="tournament-matches-panel__title">
        <span
          className={`tournament-matches-panel__dot tournament-matches-panel__dot--${tone}`}
          aria-hidden="true"
        />
        {title}
      </h3>
      {matches.length > 0 ? (
        <div className="tournament-matches__list">
          {matches.map((match) => (
            <TournamentMatchRow key={match.id} match={match} logos={logos} />
          ))}
        </div>
      ) : (
        <p className="tournament-matches-panel__empty">{emptyText}</p>
      )}
    </div>
  );
}

export function TournamentMatchesCard({
  tournamentId,
  matches,
  loading,
  errorText,
  onRetry,
  fetching,
  logos,
}: TournamentMatchesCardProps) {
  const allMatches = matches ?? [];
  const upcoming = selectUpcomingMatches(allMatches, 4);
  const recent = selectRecentMatches(allMatches, 4);

  let content;

  if (loading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка матчей турнира…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<CalendarIcon width={22} height={22} />}
        title="Не удалось загрузить матчи"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={onRetry}
            disabled={fetching}
          >
            <RefreshIcon width={15} height={15} />
            {fetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorText}</p>
      </StatePanel>
    );
  } else if (upcoming.length === 0 && recent.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<CalendarIcon width={22} height={22} />}
        title="Матчей пока нет"
        titleAs="h3"
      >
        <p>Расписание турнира ещё не сформировано.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-matches-grid">
        <MatchColumn
          title="Ближайшие матчи"
          tone="upcoming"
          matches={upcoming}
          emptyText="Ближайших матчей пока нет."
          logos={logos}
        />
        <MatchColumn
          title="Последние результаты"
          tone="recent"
          matches={recent}
          emptyText="Сыгранных матчей пока нет."
          logos={logos}
        />
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="tournament-matches-title">
      <SectionHeader
        id="tournament-matches-title"
        title="Расписание и результаты"
        linkTo={`/matches?tournament=${tournamentId}`}
        linkLabel="Весь календарь"
      />
      {content}
    </section>
  );
}
