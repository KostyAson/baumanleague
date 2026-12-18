import type { MatchListItem } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { MatchCard } from '../home/MatchCard';
import { CalendarIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import './panels.css';
import './SupercupMatchPanel.css';

interface SupercupMatchPanelProps {
  matches: MatchListItem[] | undefined;
  loading: boolean;
  errorText: string | null;
  onRetry: () => void;
  fetching: boolean;
  logos: TeamLogoMap;
}

export function SupercupMatchPanel({
  matches,
  loading,
  errorText,
  onRetry,
  fetching,
  logos,
}: SupercupMatchPanelProps) {
  const match = matches?.[0] ?? null;

  let content;

  if (loading) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка матча за Суперкубок…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<CalendarIcon width={22} height={22} />}
        title="Не удалось загрузить матч"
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
  } else if (!match) {
    content = (
      <StatePanel
        compact
        icon={<CalendarIcon width={22} height={22} />}
        title="Матч ещё не назначен"
        titleAs="h3"
      >
        <p>
          Участники и дата матча станут известны после завершения Лиги инженеров и Кубка
          специалистов.
        </p>
      </StatePanel>
    );
  } else {
    content = (
      <div className="tournament-panel supercup-panel">
        <div className="supercup-panel__match">
          <MatchCard
            match={match}
            variant={match.status === 'finished' ? 'recent' : 'upcoming'}
            logos={logos}
          />
        </div>
        <p className="tournament-panel__hint">
          Суперкубок — один матч между победителем Лиги инженеров и победителем Кубка специалистов.
          При ничьей сразу серия пенальти.
        </p>
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="tournament-supercup-title">
      <SectionHeader id="tournament-supercup-title" title="Матч за Суперкубок" />
      {content}
    </section>
  );
}
