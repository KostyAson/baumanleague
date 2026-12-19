import type { MatchListItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { selectRecentMatches, selectUpcomingMatches } from '../../lib/tournaments';
import { MatchRow } from '../matches/MatchRow';
import { CalendarIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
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
            <MatchRow key={match.id} match={match} logos={logos} />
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
