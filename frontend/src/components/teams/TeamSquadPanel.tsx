import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { TeamSquad } from '../../api/client';
import { formatDateLabel, formatPlayerName } from '../../lib/format';
import { FilterSelect, type FilterOption } from '../filters/FilterSelect';
import { BallIcon, ChevronRightIcon, RefreshIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import '../tournaments/panels.css';
import './TeamSquadPanel.css';

interface TeamSquadPanelProps {
  captainId: number | null;
  seasonValue: string;
  seasonOptions: FilterOption[];
  onSeasonChange: (value: string) => void;
  seasonDisabled: boolean;
  squad: TeamSquad | undefined;
  loading: boolean;
  fetching: boolean;
  errorText: string | null;
  onRetry: () => void;
}

function SquadSkeleton() {
  return (
    <div className="squad-grid squad-grid--skeleton" role="status" aria-busy="true">
      <span className="sr-only">Загрузка заявки команды…</span>
      {Array.from({ length: 6 }, (_, index) => (
        <div key={index} className="tournament-skeleton squad-player--skeleton" />
      ))}
    </div>
  );
}

/** Заявка команды на сезон: выбор сезона, игроки с номерами, фото и датами рождения. */
export function TeamSquadPanel({
  captainId,
  seasonValue,
  seasonOptions,
  onSeasonChange,
  seasonDisabled,
  squad,
  loading,
  fetching,
  errorText,
  onRetry,
}: TeamSquadPanelProps) {
  const players = squad?.players ?? [];
  const season = squad?.season ?? null;

  let content: ReactNode;

  if (loading) {
    content = <SquadSkeleton />;
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<BallIcon width={22} height={22} />}
        title="Не удалось загрузить заявку"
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
  } else if (players.length === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title={season?.is_current ? 'Заявка пока пуста' : 'В этом сезоне заявки нет'}
        titleAs="h3"
      >
        <p>
          {season?.is_current
            ? 'В заявке команды ещё нет игроков.'
            : `В сезоне ${season?.name ?? ''} команда не заявляла игроков.`}
        </p>
      </StatePanel>
    );
  } else {
    content = (
      <ul className="squad-grid">
        {players.map((entry) => {
          const player = entry.player;
          const name = formatPlayerName(player);
          const birth = formatDateLabel(entry.birth_date);
          const isCaptain = captainId != null && player.id === captainId;

          return (
            <li key={player.id} className="squad-grid__item">
              <Link to={`/players/${player.id}`} className="squad-player" title={name}>
                {entry.shirt_number != null ? (
                  <span className="squad-player__number" title="Номер на футболке">
                    {entry.shirt_number}
                  </span>
                ) : null}
                <PlayerAvatar
                  lastName={player.last_name}
                  firstName={player.first_name}
                  photoUrl={entry.photo_url}
                  size="lg"
                />
                <span className="squad-player__body">
                  <span className="squad-player__name">{name}</span>
                  {birth ? (
                    <span className="squad-player__meta">Дата рождения: {birth}</span>
                  ) : null}
                </span>
                {isCaptain ? <span className="squad-player__captain">Капитан</span> : null}
                <ChevronRightIcon className="squad-player__arrow" width={16} height={16} />
              </Link>
            </li>
          );
        })}
      </ul>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="team-squad-title">
      <SectionHeader id="team-squad-title" title="Заявка команды" />
      <div className="tournament-panel team-squad-panel">
        <div className="team-squad-panel__bar">
          <FilterSelect
            label="Сезон"
            value={seasonValue}
            options={seasonOptions}
            onChange={onSeasonChange}
            disabled={seasonDisabled}
            ariaLabel="Выбор сезона заявки"
          />
          <span className="team-squad-panel__summary">
            {loading ? (
              'Загружаем заявку…'
            ) : errorText ? (
              'Заявка недоступна'
            ) : (
              <>
                Игроков: <strong>{players.length}</strong>
                {season ? ` · ${season.name}` : ''}
              </>
            )}
          </span>
        </div>
        {content}
      </div>
    </section>
  );
}
