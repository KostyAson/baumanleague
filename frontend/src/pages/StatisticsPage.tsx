import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { StatsTableRow, TeamRef } from '../api/client';
import {
  useSeasonDetailQuery,
  useSeasonsQuery,
  useSeasonParticipatingTeams,
  useStatsTableQuery,
  useTeamsDirectory,
  useTournamentDetailQuery,
  useTournamentSeasonId,
} from '../api/hooks';
import { FilterSelect, type FilterOption } from '../components/filters/FilterSelect';
import { FiltersBar } from '../components/filters/FiltersBar';
import { StatsTable } from '../components/statistics/StatsTable';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { Pagination } from '../components/ui/Pagination';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt, sortTeamsByName } from '../lib/filters';
import {
  DEFAULT_STATS_SORT,
  STATS_PAGE_SIZE,
  sortStatsRows,
  type StatsSort,
  type StatsSortKey,
} from '../lib/stats';
import { getTournamentHeading, sortSeasonTournaments } from '../lib/tournaments';
import '../components/tournaments/panels.css';
import './StatisticsPage.css';

const EMPTY_ROWS: StatsTableRow[] = [];

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function StatsLoadingPanel() {
  return (
    <div className="tournament-panel stats-panel" role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">Загрузка таблицы статистики…</span>
      <div className="stats-skeleton__head" />
      {[0, 1, 2, 3, 4, 5, 6, 7].map((row) => (
        <div key={row} className="stats-skeleton__row" />
      ))}
    </div>
  );
}

export function StatisticsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const seasonsQuery = useSeasonsQuery();
  const teamsDirectory = useTeamsDirectory();
  const seasons = useMemo(() => seasonsQuery.data ?? [], [seasonsQuery.data]);

  const seasonParam = parsePositiveInt(searchParams.get('season'));
  const tournamentParam = parsePositiveInt(searchParams.get('tournament'));
  const teamParam = parsePositiveInt(searchParams.get('team'));

  const currentSeasonId = useMemo(() => {
    if (seasons.length === 0) return null;
    return (seasons.find((season) => season.is_current) ?? seasons[0]).id;
  }, [seasons]);

  // Если пришли по ссылке на турнир без сезона — определяем сезон турнира.
  const resolvedSeasonId = useTournamentSeasonId(
    seasonParam == null ? tournamentParam : null,
    seasons,
  );

  const selectedSeasonId =
    seasonParam ?? resolvedSeasonId ?? (tournamentParam == null ? currentSeasonId : null);

  const seasonQuery = useSeasonDetailQuery(selectedSeasonId);
  const seasonTournaments = useMemo(
    () => sortSeasonTournaments(seasonQuery.data?.tournaments ?? []),
    [seasonQuery.data],
  );
  const seasonLoaded = seasonQuery.isSuccess;

  const tournamentInSeason =
    tournamentParam != null && seasonTournaments.some((t) => t.id === tournamentParam);
  const effectiveTournamentId =
    tournamentParam != null && (!seasonLoaded || tournamentInSeason) ? tournamentParam : null;

  const tournamentQuery = useTournamentDetailQuery(effectiveTournamentId);
  const seasonTeamsResult = useSeasonParticipatingTeams(
    selectedSeasonId,
    seasonTournaments,
    effectiveTournamentId == null && selectedSeasonId != null && seasonLoaded,
  );

  const statsSeasonId = effectiveTournamentId != null ? null : selectedSeasonId;
  const statsQuery = useStatsTableQuery(statsSeasonId, effectiveTournamentId);

  const [sort, setSort] = useState<StatsSort>(DEFAULT_STATS_SORT);
  const [page, setPage] = useState(1);

  // Нормализуем адрес: к ссылке на турнир добавляем определённый сезон.
  useEffect(() => {
    if (seasonParam == null && tournamentParam != null && resolvedSeasonId != null) {
      const next = new URLSearchParams(searchParams);
      next.set('season', String(resolvedSeasonId));
      setSearchParams(next, { replace: true });
    }
  }, [seasonParam, tournamentParam, resolvedSeasonId, searchParams, setSearchParams]);

  const seasonOptions = useMemo<FilterOption[]>(() => {
    const options: FilterOption[] = seasons.map((season) => ({
      value: String(season.id),
      label: `${season.name}${season.is_current ? ' — текущий' : ''}`,
    }));
    if (selectedSeasonId == null && tournamentParam != null) {
      options.unshift({ value: '', label: 'Определяем сезон…' });
    }
    return options;
  }, [seasons, selectedSeasonId, tournamentParam]);

  const tournamentOptions = useMemo<FilterOption[]>(() => {
    const options: FilterOption[] = [{ value: '', label: 'Все турниры' }];
    for (const tournament of seasonTournaments) {
      options.push({
        value: String(tournament.id),
        label: getTournamentHeading(tournament).title,
      });
    }
    if (
      effectiveTournamentId != null &&
      !seasonTournaments.some((tournament) => tournament.id === effectiveTournamentId)
    ) {
      let label = `Турнир #${effectiveTournamentId}`;
      if (tournamentQuery.data) {
        label = getTournamentHeading(tournamentQuery.data).title;
      } else if (tournamentQuery.isPending) {
        label = 'Загрузка турнира…';
      }
      options.push({ value: String(effectiveTournamentId), label });
    }
    return options;
  }, [seasonTournaments, effectiveTournamentId, tournamentQuery.data, tournamentQuery.isPending]);

  const participatingTeams = useMemo<TeamRef[]>(() => {
    if (effectiveTournamentId != null) {
      return sortTeamsByName((tournamentQuery.data?.teams ?? []).map((item) => item.team));
    }
    if (selectedSeasonId != null) {
      return seasonTeamsResult.teams;
    }
    return sortTeamsByName(
      teamsDirectory.teams.map((team) => ({
        id: team.id,
        name: team.name,
        short_name: team.short_name,
      })),
    );
  }, [
    effectiveTournamentId,
    tournamentQuery.data,
    selectedSeasonId,
    seasonTeamsResult.teams,
    teamsDirectory.teams,
  ]);

  const teamOptions = useMemo<FilterOption[]>(() => {
    const options: FilterOption[] = [{ value: '', label: 'Все команды' }];
    for (const team of participatingTeams) {
      options.push({ value: String(team.id), label: team.name });
    }
    if (teamParam != null && !participatingTeams.some((team) => team.id === teamParam)) {
      const known = teamsDirectory.teams.find((team) => team.id === teamParam);
      options.push({ value: String(teamParam), label: known?.name ?? `Команда #${teamParam}` });
    }
    return options;
  }, [participatingTeams, teamParam, teamsDirectory.teams]);

  const allRows = statsQuery.data ?? EMPTY_ROWS;

  const filteredRows = useMemo(() => {
    if (teamParam == null) return allRows;
    return allRows.filter((row) => row.team?.id === teamParam);
  }, [allRows, teamParam]);

  const sortedRows = useMemo(() => sortStatsRows(filteredRows, sort), [filteredRows, sort]);
  const pageCount = Math.max(1, Math.ceil(sortedRows.length / STATS_PAGE_SIZE));
  const currentPage = Math.min(Math.max(1, page), pageCount);
  const startIndex = (currentPage - 1) * STATS_PAGE_SIZE;
  const pageRows = useMemo(
    () => sortedRows.slice(startIndex, startIndex + STATS_PAGE_SIZE),
    [sortedRows, startIndex],
  );

  const updateParams = (mutate: (params: URLSearchParams) => void) => {
    const next = new URLSearchParams(searchParams);
    mutate(next);
    setSearchParams(next);
  };

  const handleSeasonChange = (value: string) => {
    const id = parsePositiveInt(value);
    if (id == null) return;
    updateParams((next) => {
      next.set('season', String(id));
      next.delete('tournament');
      next.delete('team');
    });
    setPage(1);
  };

  const handleTournamentChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (selectedSeasonId != null) next.set('season', String(selectedSeasonId));
      if (id == null) {
        next.delete('tournament');
        next.delete('team');
        return;
      }
      next.set('tournament', String(id));
      next.delete('team');
    });
    setPage(1);
  };

  const handleTeamChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (id == null) next.delete('team');
      else next.set('team', String(id));
    });
    setPage(1);
  };

  const handleResetFilters = () => {
    setSearchParams(new URLSearchParams());
    setPage(1);
  };

  const handleSort = (key: StatsSortKey) => {
    setSort((previous) =>
      previous.key === key
        ? { key, dir: previous.dir === 'desc' ? 'asc' : 'desc' }
        : { key, dir: 'desc' },
    );
    setPage(1);
  };

  const filtersActive =
    tournamentParam != null ||
    teamParam != null ||
    (seasonParam != null && currentSeasonId != null && seasonParam !== currentSeasonId);

  let content: ReactNode;

  if (seasonsQuery.isPending) {
    content = (
      <div className="statistics-page__loading" role="status" aria-live="polite" aria-busy="true">
        <span className="sr-only">Загрузка статистики…</span>
        <div className="statistics-skeleton__toolbar">
          {[0, 1, 2].map((item) => (
            <div key={item} className="tournament-skeleton statistics-skeleton__select" />
          ))}
        </div>
        <StatsLoadingPanel />
      </div>
    );
  } else if (seasonsQuery.isError) {
    content = (
      <StatePanel
        tone="error"
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Ошибка загрузки"
        title="Не удалось загрузить сезоны"
        titleAs="h2"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={() => void seasonsQuery.refetch()}
            disabled={seasonsQuery.isFetching}
          >
            <RefreshIcon width={16} height={16} />
            {seasonsQuery.isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorMessage(seasonsQuery.error, 'Не удалось загрузить список сезонов.')}</p>
      </StatePanel>
    );
  } else if (selectedSeasonId == null && effectiveTournamentId == null) {
    content = (
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Скоро"
        title="Сезонов пока нет"
        titleAs="h2"
      >
        <p>
          Как только администратор лиги откроет сезон, здесь появится таблица статистики игроков.
        </p>
      </StatePanel>
    );
  } else {
    const statsError = statsQuery.isError
      ? errorMessage(statsQuery.error, 'Не удалось загрузить статистику игроков.')
      : null;

    let tableContent: ReactNode;

    if (statsQuery.isPending) {
      tableContent = <StatsLoadingPanel />;
    } else if (statsError) {
      tableContent = (
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось загрузить статистику"
          titleAs="h2"
          actions={
            <button
              type="button"
              className="button button--dark"
              onClick={() => void statsQuery.refetch()}
              disabled={statsQuery.isFetching}
            >
              <RefreshIcon width={16} height={16} />
              {statsQuery.isFetching ? 'Загружаем…' : 'Повторить'}
            </button>
          }
        >
          <p>{statsError}</p>
        </StatePanel>
      );
    } else if (sortedRows.length === 0) {
      tableContent = (
        <StatePanel
          icon={<BallIcon width={24} height={24} />}
          title={teamParam != null ? 'У команды нет статистики' : 'Статистика пока не накоплена'}
          titleAs="h2"
          actions={
            teamParam != null ? (
              <button
                type="button"
                className="button button--outline"
                onClick={() => handleTeamChange('')}
              >
                Показать все команды
              </button>
            ) : undefined
          }
        >
          <p>
            {teamParam != null
              ? 'У выбранной команды нет игроков со статистикой за этот сезон или турнир.'
              : 'Показатели появятся после закрытия протоколов сыгранных матчей.'}
          </p>
        </StatePanel>
      );
    } else {
      tableContent = (
        <div className="tournament-panel stats-panel">
          <h2 id="stats-table-title" className="stats-panel__title">
            Таблица игроков
          </h2>
          <p className="stats-panel__hint">
            Сортировка — клик по заголовку столбца; повторный клик меняет направление.
          </p>
          <StatsTable
            rows={pageRows}
            startIndex={startIndex}
            sort={sort}
            onSort={handleSort}
            logos={teamsDirectory.logos}
          />
          <Pagination
            summary={`Показано ${startIndex + 1}–${startIndex + pageRows.length} из ${sortedRows.length}`}
            page={currentPage}
            pageCount={pageCount}
            onPageChange={setPage}
            disabled={statsQuery.isFetching}
          />
        </div>
      );
    }

    const summary = statsQuery.isPending ? (
      'Загружаем игроков…'
    ) : (
      <>
        Игроков: <strong>{filteredRows.length}</strong>
      </>
    );

    content = (
      <>
        <FiltersBar
          summary={summary}
          actions={
            filtersActive ? (
              <button type="button" className="filters-reset" onClick={handleResetFilters}>
                Сбросить фильтры
              </button>
            ) : null
          }
        >
          <FilterSelect
            label="Сезон"
            value={selectedSeasonId != null ? String(selectedSeasonId) : ''}
            options={seasonOptions}
            onChange={handleSeasonChange}
            disabled={selectedSeasonId == null}
            ariaLabel="Выбор сезона"
          />
          <FilterSelect
            label="Турнир"
            value={effectiveTournamentId != null ? String(effectiveTournamentId) : ''}
            options={tournamentOptions}
            onChange={handleTournamentChange}
            disabled={selectedSeasonId == null || seasonTournaments.length === 0}
            ariaLabel="Выбор турнира"
          />
          <FilterSelect
            label="Команда"
            value={teamParam != null ? String(teamParam) : ''}
            options={teamOptions}
            onChange={handleTeamChange}
            ariaLabel="Выбор команды"
          />
        </FiltersBar>
        {tableContent}
      </>
    );
  }

  return (
    <div className="statistics-page">
      <div className="container page statistics-page__inner">
        <header className="page-heading">
          <p className="eyebrow">
            <span className="eyebrow__dot" aria-hidden="true" />
            Аналитика
          </p>
          <h1>Статистика</h1>
          <p className="page-heading__lead">
            Голы, передачи, карточки, сухие матчи и MVP игроков лиги. Выбирайте сезон, турнир и
            команду, а таблицу сортируйте по любому показателю в обе стороны.
          </p>
        </header>

        {content}
      </div>
    </div>
  );
}
