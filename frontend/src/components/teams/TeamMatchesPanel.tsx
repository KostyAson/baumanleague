import type { ReactNode } from 'react';
import type { MatchListItem, TeamMatches } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { MatchRow } from '../matches/MatchRow';
import { CalendarIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import '../matches/ProfileMatches.css';
import '../tournaments/panels.css';

interface TeamMatchesPanelProps {
  teamId: number;
  matches: TeamMatches | undefined;
  loading: boolean;
  fetching: boolean;
  errorText: string | null;
  onRetry: () => void;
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
    <div className="tournament-panel profile-match-panel">
      <h3 className="profile-match-panel__title">
        <span
          className={`profile-match-panel__dot profile-match-panel__dot--${tone}`}
          aria-hidden="true"
        />
        {title}
      </h3>
      {matches.length > 0 ? (
        <div className="profile-match-list">
          {matches.map((match) => (
            <MatchRow key={match.id} match={match} logos={logos} showTournament />
          ))}
        </div>
      ) : (
        <p className="profile-match-panel__empty">{emptyText}</p>
      )}
    </div>
  );
}

/** Последние и ближайшие матчи команды. */
export function TeamMatchesPanel({
  teamId,
  matches,
  loading,
  fetching,
  errorText,
  onRetry,
  logos,
}: TeamMatchesPanelProps) {
  const recent = matches?.recent ?? [];
  const upcoming = matches?.upcoming ?? [];

  let content: ReactNode;

  if (loading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка матчей команды…</span>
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
  } else if (recent.length === 0 && upcoming.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<CalendarIcon width={22} height={22} />}
        title="Матчей пока нет"
        titleAs="h3"
      >
        <p>Команда ещё не провела матчей, и ближайшие игры не назначены.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="profile-matches-grid">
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
    <section className="tournament-section" aria-labelledby="team-matches-title">
      <SectionHeader
        id="team-matches-title"
        title="Матчи команды"
        linkTo={`/matches?team=${teamId}`}
        linkLabel="Весь календарь"
      />
      {content}
    </section>
  );
}
