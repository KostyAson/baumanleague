import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { HistoryEvent, TeamRef } from '../../api/client';
import type { TeamLogoMap } from '../../api/hooks';
import { formatDateLabel } from '../../lib/format';
import { historyEventTitle } from '../../lib/profile';
import { HistoryIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import '../tournaments/panels.css';
import './PlayerHistoryPanel.css';

interface PlayerHistoryPanelProps {
  events: HistoryEvent[] | undefined;
  loading: boolean;
  fetching: boolean;
  errorText: string | null;
  onRetry: () => void;
  logos: TeamLogoMap;
}

function TeamLink({ team, logos }: { team: TeamRef; logos: TeamLogoMap }) {
  return (
    <Link to={`/teams/${team.id}`} className="player-history__team" title={team.name}>
      <TeamLogo name={team.name} logoUrl={logos.get(team.id)} size="xs" />
      <span>{team.name}</span>
    </Link>
  );
}

/** Текст события истории перемещений (ТЗ, 6.6). */
function describeEvent(event: HistoryEvent, logos: TeamLogoMap): ReactNode {
  switch (event.type) {
    case 'joined':
      if (!event.to_team) return <span>Заявлен в лигу</span>;
      return (
        <>
          <span>Заявлен в команду</span>
          <TeamLink team={event.to_team} logos={logos} />
        </>
      );
    case 'transfer':
      if (event.from_team && event.to_team) {
        return (
          <>
            <span>Переход:</span>
            <TeamLink team={event.from_team} logos={logos} />
            <span className="player-history__arrow" aria-hidden="true">
              →
            </span>
            <TeamLink team={event.to_team} logos={logos} />
          </>
        );
      }
      if (event.to_team) {
        return (
          <>
            <span>Переход в команду</span>
            <TeamLink team={event.to_team} logos={logos} />
          </>
        );
      }
      return <span>Переход</span>;
    case 'released':
      return (
        <>
          <span>Покинул команду</span>
          {event.from_team ? <TeamLink team={event.from_team} logos={logos} /> : null}
          <span className="player-history__note">свободный агент</span>
        </>
      );
    case 'returned':
      if (!event.to_team) return <span>Вернулся в лигу</span>;
      return (
        <>
          <span>Вернулся в лигу: команда</span>
          <TeamLink team={event.to_team} logos={logos} />
        </>
      );
    default:
      return <span>Событие истории</span>;
  }
}

/** История перемещений игрока: заявки, переходы, исключения и возвращения. */
export function PlayerHistoryPanel({
  events,
  loading,
  fetching,
  errorText,
  onRetry,
  logos,
}: PlayerHistoryPanelProps) {
  const list = events ?? [];

  let content: ReactNode;

  if (loading) {
    content = (
      <div className="tournament-skeleton player-history-skeleton" role="status" aria-busy="true">
        <span className="sr-only">Загрузка истории перемещений…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<HistoryIcon width={22} height={22} />}
        title="Не удалось загрузить историю"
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
  } else if (list.length === 0) {
    content = (
      <div className="tournament-panel player-history-panel">
        <p className="player-history__empty">
          Игрок ещё не менял команду. История появится после первых заявок, переходов и исключений.
        </p>
      </div>
    );
  } else {
    content = (
      <div className="tournament-panel player-history-panel">
        <ol className="player-history">
          {list.map((event, index) => {
            const date = formatDateLabel(event.date);
            return (
              <li
                key={`${event.date}-${event.type}-${index}`}
                className={`player-history__item player-history__item--${event.type}`}
              >
                <span className="player-history__marker" aria-hidden="true" />
                <div className="player-history__body">
                  <div className="player-history__head">
                    <span className="player-history__kind">{historyEventTitle(event.type)}</span>
                    <time className="player-history__date" dateTime={event.date}>
                      {date ?? event.date}
                    </time>
                  </div>
                  <div className="player-history__text">{describeEvent(event, logos)}</div>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="player-history-title">
      <SectionHeader id="player-history-title" title="История перемещений" />
      {content}
    </section>
  );
}
