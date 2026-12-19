import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { usePlayersQuery, useSeasonSquads } from '../../api/hooks';
import type { DirectoryTeam } from '../../lib/filters';
import { formatDateLabel, formatPlayerName } from '../../lib/format';
import { FiltersBar } from '../filters/FiltersBar';
import { BallIcon, ChevronRightIcon, RefreshIcon, SearchIcon } from '../ui/Icons';
import { Pagination } from '../ui/Pagination';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { StatePanel } from '../ui/StatePanel';
import './PlayersDirectory.css';

const PAGE_SIZE = 30;

interface PlayersDirectoryProps {
  seasonId: number | null;
  seasonTeams: DirectoryTeam[];
  teamsLoading: boolean;
  teamsFetching: boolean;
  teamsError: string | null;
  onTeamsRetry: () => void;
  filterControls: ReactNode;
  filtersActive: boolean;
  onResetFilters: () => void;
}

interface PlayerCardData {
  id: number;
  last_name: string;
  first_name: string;
  middle_name?: string | null;
  photo_url?: string | null;
  birth_date?: string | null;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function normalizeSearch(value: string): string {
  return value.trim().toLocaleLowerCase('ru').replace(/\s+/g, ' ');
}

function PlayersSkeleton() {
  return (
    <div
      className="players-directory__grid players-directory__grid--skeleton"
      role="status"
      aria-busy="true"
    >
      <span className="sr-only">Загрузка игроков…</span>
      {Array.from({ length: 8 }, (_, index) => (
        <div key={index} className="player-card player-card--skeleton" />
      ))}
    </div>
  );
}

interface PlayerListProps {
  items: PlayerCardData[];
  offset: number;
  total: number;
  page: number;
  pageCount: number;
  onPageChange: (page: number) => void;
  disabled?: boolean;
}

function PlayerList({
  items,
  offset,
  total,
  page,
  pageCount,
  onPageChange,
  disabled = false,
}: PlayerListProps) {
  return (
    <>
      <ul className="players-directory__grid">
        {items.map((player) => {
          const name = formatPlayerName(player);
          const birth = formatDateLabel(player.birth_date);

          return (
            <li key={player.id} className="players-directory__item">
              <Link to={`/players/${player.id}`} className="player-card" title={name}>
                <PlayerAvatar
                  lastName={player.last_name}
                  firstName={player.first_name}
                  photoUrl={player.photo_url}
                  size="lg"
                />
                <span className="player-card__body">
                  <span className="player-card__name">{name}</span>
                  {birth ? (
                    <span className="player-card__birth">Дата рождения: {birth}</span>
                  ) : null}
                </span>
                <ChevronRightIcon className="player-card__arrow" width={16} height={16} />
              </Link>
            </li>
          );
        })}
      </ul>
      <Pagination
        summary={`Показано ${offset + 1}–${offset + items.length} из ${total}`}
        page={page}
        pageCount={pageCount}
        onPageChange={onPageChange}
        disabled={disabled}
      />
    </>
  );
}

export function PlayersDirectory({
  seasonId,
  seasonTeams,
  teamsLoading,
  teamsFetching,
  teamsError,
  onTeamsRetry,
  filterControls,
  filtersActive,
  onResetFilters,
}: PlayersDirectoryProps) {
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [freeAgent, setFreeAgent] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const seasonMode = seasonId != null;
  const squads = useSeasonSquads(seasonId, seasonTeams, seasonMode);
  const serverQuery = usePlayersQuery({
    search: seasonMode ? '' : search,
    freeAgent: seasonMode ? false : freeAgent,
    limit: PAGE_SIZE,
    offset: seasonMode ? 0 : (page - 1) * PAGE_SIZE,
    enabled: !seasonMode,
  });

  // Игроки выбранного сезона/турнира: собираются из заявок команд и фильтруются по ФИО локально.
  const seasonPlayers = useMemo<PlayerCardData[]>(() => {
    if (!seasonMode) return [];
    const needle = normalizeSearch(search);
    return squads.players
      .map((entry) => ({
        id: entry.player.id,
        last_name: entry.player.last_name,
        first_name: entry.player.first_name,
        middle_name: entry.player.middle_name,
        photo_url: entry.photo_url,
        birth_date: entry.birth_date,
      }))
      .filter((player) => !needle || normalizeSearch(formatPlayerName(player)).includes(needle));
  }, [seasonMode, squads.players, search]);

  const seasonPageCount = Math.max(1, Math.ceil(seasonPlayers.length / PAGE_SIZE));
  const seasonPage = Math.min(Math.max(1, page), seasonPageCount);
  const seasonOffset = (seasonPage - 1) * PAGE_SIZE;
  const seasonPageItems = seasonPlayers.slice(seasonOffset, seasonOffset + PAGE_SIZE);

  const serverTotal = serverQuery.data?.total ?? 0;
  const serverItems = serverQuery.data?.items ?? [];
  const serverPageCount = Math.max(1, Math.ceil(serverTotal / PAGE_SIZE));
  const serverPage = Math.min(Math.max(1, page), serverPageCount);
  const serverOffset = (serverPage - 1) * PAGE_SIZE;

  let filterSummary: ReactNode;
  if (seasonMode) {
    if (teamsLoading || squads.isLoading) {
      filterSummary = 'Загружаем игроков…';
    } else if (!teamsError && !squads.isError) {
      filterSummary = (
        <>
          Игроков: <strong>{seasonPlayers.length}</strong>
        </>
      );
    }
  } else {
    filterSummary = serverQuery.isPending ? (
      'Загружаем игроков…'
    ) : (
      <>
        Игроков: <strong>{serverTotal}</strong>
      </>
    );
  }

  const toggleFreeAgent = () => {
    setFreeAgent((previous) => !previous);
    setPage(1);
  };

  let content: ReactNode;

  if (seasonMode) {
    if (teamsError) {
      content = (
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось загрузить участников"
          titleAs="h3"
          actions={
            <button
              type="button"
              className="button button--dark"
              onClick={onTeamsRetry}
              disabled={teamsFetching}
            >
              <RefreshIcon width={16} height={16} />
              {teamsFetching ? 'Загружаем…' : 'Повторить'}
            </button>
          }
        >
          <p>{teamsError}</p>
        </StatePanel>
      );
    } else if (teamsLoading) {
      content = <PlayersSkeleton />;
    } else if (seasonTeams.length === 0) {
      content = (
        <StatePanel icon={<BallIcon width={24} height={24} />} title="Игроков нет" titleAs="h3">
          <p>В выбранных соревнованиях нет заявленных команд, поэтому нет и игроков.</p>
        </StatePanel>
      );
    } else if (squads.isError) {
      content = (
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось загрузить игроков"
          titleAs="h3"
          actions={
            <button type="button" className="button button--dark" onClick={squads.refetch}>
              <RefreshIcon width={16} height={16} />
              Повторить
            </button>
          }
        >
          <p>Не удалось загрузить заявки команд выбранного сезона.</p>
        </StatePanel>
      );
    } else if (squads.isLoading) {
      content = <PlayersSkeleton />;
    } else if (seasonPlayers.length === 0) {
      content = (
        <StatePanel
          icon={<BallIcon width={24} height={24} />}
          title={search ? 'Игроки не найдены' : 'В заявках нет игроков'}
          titleAs="h3"
        >
          <p>
            {search
              ? 'Попробуйте изменить запрос.'
              : 'В заявках команд выбранного сезона пока нет игроков.'}
          </p>
        </StatePanel>
      );
    } else {
      content = (
        <PlayerList
          items={seasonPageItems}
          offset={seasonOffset}
          total={seasonPlayers.length}
          page={seasonPage}
          pageCount={seasonPageCount}
          onPageChange={setPage}
        />
      );
    }
  } else {
    if (serverQuery.isPending) {
      content = <PlayersSkeleton />;
    } else if (serverQuery.isError) {
      content = (
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось загрузить игроков"
          titleAs="h3"
          actions={
            <button
              type="button"
              className="button button--dark"
              onClick={() => void serverQuery.refetch()}
              disabled={serverQuery.isFetching}
            >
              <RefreshIcon width={16} height={16} />
              {serverQuery.isFetching ? 'Загружаем…' : 'Повторить'}
            </button>
          }
        >
          <p>{errorMessage(serverQuery.error, 'Не удалось загрузить список игроков.')}</p>
        </StatePanel>
      );
    } else if (serverItems.length === 0) {
      content = (
        <StatePanel
          icon={<BallIcon width={24} height={24} />}
          eyebrow={freeAgent ? 'Свободные агенты' : undefined}
          title={search || freeAgent ? 'Игроки не найдены' : 'Игроков пока нет'}
          titleAs="h3"
        >
          <p>
            {search || freeAgent
              ? 'Попробуйте изменить запрос или снять фильтр «Только свободные агенты».'
              : 'Список игроков появится, когда администратор лиги добавит их в базу.'}
          </p>
        </StatePanel>
      );
    } else {
      content = (
        <PlayerList
          items={serverItems}
          offset={serverOffset}
          total={serverTotal}
          page={serverPage}
          pageCount={serverPageCount}
          onPageChange={setPage}
          disabled={serverQuery.isFetching}
        />
      );
    }
  }

  return (
    <div className="players-directory">
      <FiltersBar
        summary={filterSummary}
        actions={
          filtersActive ? (
            <button type="button" className="filters-reset" onClick={onResetFilters}>
              Сбросить фильтры
            </button>
          ) : null
        }
      >
        {filterControls}
      </FiltersBar>

      <div className="players-toolbar">
        <label className="players-search">
          <span className="players-search__label">Поиск игрока</span>
          <span className="players-search__control">
            <SearchIcon width={16} height={16} className="players-search__icon" />
            <input
              type="search"
              className="players-search__input"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Фамилия или имя"
              aria-label="Поиск игрока по ФИО"
            />
          </span>
        </label>

        {!seasonMode ? (
          <button
            type="button"
            className={`players-filter-toggle${freeAgent ? ' is-active' : ''}`}
            aria-pressed={freeAgent}
            onClick={toggleFreeAgent}
          >
            <span className="players-filter-toggle__dot" aria-hidden="true" />
            Только свободные агенты
          </button>
        ) : null}
      </div>

      {content}
    </div>
  );
}
