import { useState, type ReactNode } from 'react';
import { usePlayerMatchesQuery, type TeamLogoMap } from '../../api/hooks';
import { MatchRow } from '../matches/MatchRow';
import { CalendarIcon, RefreshIcon } from '../ui/Icons';
import { Pagination } from '../ui/Pagination';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import '../matches/ProfileMatches.css';
import '../tournaments/panels.css';

const PAGE_SIZE = 10;

interface PlayerMatchesPanelProps {
  playerId: number;
  logos: TeamLogoMap;
}

/** Последние сыгранные матчи игрока: по 10 на страницу, от новых к старым. */
export function PlayerMatchesPanel({ playerId, logos }: PlayerMatchesPanelProps) {
  const [page, setPage] = useState(1);
  const query = usePlayerMatchesQuery(playerId, PAGE_SIZE, (page - 1) * PAGE_SIZE);
  const items = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.min(Math.max(1, page), pageCount);
  const offset = (currentPage - 1) * PAGE_SIZE;

  let content: ReactNode;

  if (query.isPending) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка матчей игрока…</span>
      </div>
    );
  } else if (query.isError) {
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
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            <RefreshIcon width={15} height={15} />
            {query.isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>
          {query.error instanceof Error && query.error.message
            ? query.error.message
            : 'Не удалось загрузить последние матчи игрока.'}
        </p>
      </StatePanel>
    );
  } else if (items.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<CalendarIcon width={22} height={22} />}
        title="Матчей пока нет"
        titleAs="h3"
      >
        <p>Игрок ещё не выходил на поле в матчах с закрытым протоколом.</p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-panel profile-match-panel">
        <div className="profile-match-list">
          {items.map((match) => (
            <MatchRow key={match.id} match={match} logos={logos} showTournament />
          ))}
        </div>
        <Pagination
          summary={`Показано ${offset + 1}–${offset + items.length} из ${total}`}
          page={currentPage}
          pageCount={pageCount}
          onPageChange={setPage}
          disabled={query.isFetching}
        />
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="player-matches-title">
      <SectionHeader id="player-matches-title" title="Последние матчи" />
      {content}
    </section>
  );
}
