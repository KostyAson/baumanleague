import { useEffect, useMemo, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  useSeasonDetailQuery,
  useSeasonsQuery,
  useSeasonParticipatingTeams,
  useTeamsDirectory,
  useTournamentDetailQuery,
  useTournamentSeasonId,
} from '../api/hooks';
import { FilterSelect, type FilterOption } from '../components/filters/FilterSelect';
import { FiltersBar } from '../components/filters/FiltersBar';
import { PlayersDirectory } from '../components/participants/PlayersDirectory';
import { TeamDirectory } from '../components/participants/TeamDirectory';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt, sortTeamsByName, type DirectoryTeam } from '../lib/filters';
import { getTournamentHeading, sortSeasonTournaments } from '../lib/tournaments';
import '../components/tournaments/panels.css';
import './ParticipantsPage.css';

type ParticipantsView = 'teams' | 'players';

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function TeamsSkeleton() {
  return (
    <div className="team-directory team-directory--skeleton" role="status" aria-busy="true">
      <span className="sr-only">Загрузка команд…</span>
      {[0, 1, 2, 3, 4, 5, 6, 7].map((item) => (
        <div key={item} className="tournament-skeleton team-directory__skeleton-card" />
      ))}
    </div>
  );
}

export function ParticipantsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const view: ParticipantsView = searchParams.get('view') === 'players' ? 'players' : 'teams';
  const seasonsQuery = useSeasonsQuery();
  const teamsDirectory = useTeamsDirectory();
  const seasons = useMemo(() => seasonsQuery.data ?? [], [seasonsQuery.data]);

  const seasonParam = parsePositiveInt(searchParams.get('season'));
  const tournamentParam = parsePositiveInt(searchParams.get('tournament'));

  // Ссылка может прийти сразу на турнир (`?tournament=<id>`) — определяем его сезон.
  const resolvedSeasonId = useTournamentSeasonId(
    seasonParam == null ? tournamentParam : null,
    seasons,
  );
  const selectedSeasonId = seasonParam ?? resolvedSeasonId;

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

  useEffect(() => {
    if (seasonParam == null && tournamentParam != null && resolvedSeasonId != null) {
      const next = new URLSearchParams(searchParams);
      next.set('season', String(resolvedSeasonId));
      setSearchParams(next, { replace: true });
    }
  }, [seasonParam, tournamentParam, resolvedSeasonId, searchParams, setSearchParams]);

  const seasonOptions = useMemo<FilterOption[]>(
    () => [
      { value: '', label: 'Все сезоны' },
      ...seasons.map((season) => ({
        value: String(season.id),
        label: `${season.name}${season.is_current ? ' — текущий' : ''}`,
      })),
    ],
    [seasons],
  );

  const tournamentOptions = useMemo<FilterOption[]>(() => {
    if (selectedSeasonId == null) {
      return [{ value: '', label: 'Сначала выберите сезон' }];
    }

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
  }, [
    selectedSeasonId,
    seasonTournaments,
    effectiveTournamentId,
    tournamentQuery.data,
    tournamentQuery.isPending,
  ]);

  const directoryTeams = useMemo<DirectoryTeam[]>(() => {
    if (effectiveTournamentId != null) {
      return sortTeamsByName((tournamentQuery.data?.teams ?? []).map((item) => item.team)).map(
        (team) => ({
          id: team.id,
          name: team.name,
          short_name: team.short_name,
          logoUrl: teamsDirectory.logos.get(team.id) ?? null,
        }),
      );
    }
    if (selectedSeasonId != null) {
      return seasonTeamsResult.teams.map((team) => ({
        id: team.id,
        name: team.name,
        short_name: team.short_name,
        logoUrl: teamsDirectory.logos.get(team.id) ?? null,
      }));
    }
    return sortTeamsByName(teamsDirectory.teams).map((team) => ({
      id: team.id,
      name: team.name,
      short_name: team.short_name,
      logoUrl: team.logo_url ?? null,
    }));
  }, [
    effectiveTournamentId,
    tournamentQuery.data,
    selectedSeasonId,
    seasonTeamsResult.teams,
    teamsDirectory.logos,
    teamsDirectory.teams,
  ]);

  let teamsLoading = false;
  let teamsFetching = false;
  let teamsError: string | null = null;
  let teamsRetry: (() => void) | null = null;

  if (effectiveTournamentId != null) {
    teamsLoading = tournamentQuery.isPending;
    teamsFetching = tournamentQuery.isFetching;
    if (tournamentQuery.isError) {
      teamsError = errorMessage(tournamentQuery.error, 'Не удалось загрузить участников турнира.');
      teamsRetry = () => void tournamentQuery.refetch();
    }
  } else if (selectedSeasonId != null) {
    teamsLoading = seasonQuery.isPending;
    teamsFetching = seasonQuery.isFetching;
    if (seasonQuery.isError) {
      teamsError = errorMessage(seasonQuery.error, 'Не удалось загрузить турниры сезона.');
      teamsRetry = () => void seasonQuery.refetch();
    } else if (seasonTeamsResult.isError) {
      teamsError = 'Не удалось загрузить участников сезона.';
      teamsRetry = seasonTeamsResult.refetch;
    } else if (seasonTeamsResult.isLoading) {
      teamsLoading = true;
    }
  } else {
    teamsLoading = teamsDirectory.isPending;
    teamsFetching = teamsDirectory.isFetching;
    if (teamsDirectory.isError) {
      teamsError = errorMessage(teamsDirectory.error, 'Не удалось загрузить список команд.');
      teamsRetry = () => void teamsDirectory.refetch();
    }
  }

  const filtersActive = seasonParam != null || tournamentParam != null;

  const updateParams = (mutate: (params: URLSearchParams) => void) => {
    const next = new URLSearchParams(searchParams);
    mutate(next);
    setSearchParams(next);
  };

  const handleSeasonChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (id == null) {
        next.delete('season');
        next.delete('tournament');
        return;
      }
      next.set('season', String(id));
      next.delete('tournament');
    });
  };

  const handleTournamentChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (selectedSeasonId != null) next.set('season', String(selectedSeasonId));
      if (id == null) next.delete('tournament');
      else next.set('tournament', String(id));
    });
  };

  const handleResetFilters = () => {
    updateParams((next) => {
      next.delete('season');
      next.delete('tournament');
    });
  };

  const handleViewChange = (nextView: ParticipantsView) => {
    updateParams((next) => {
      if (nextView === 'players') next.set('view', 'players');
      else next.delete('view');
    });
  };

  let teamsContent: ReactNode;

  if (teamsLoading) {
    teamsContent = <TeamsSkeleton />;
  } else if (teamsError) {
    teamsContent = (
      <StatePanel
        tone="error"
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Ошибка загрузки"
        title="Не удалось загрузить команды"
        titleAs="h2"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={() => teamsRetry?.()}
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
  } else if (directoryTeams.length === 0) {
    const emptyTitle =
      effectiveTournamentId != null
        ? 'В турнире нет участников'
        : selectedSeasonId != null
          ? 'В сезоне нет участников'
          : 'Команд пока нет';

    teamsContent = (
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        title={emptyTitle}
        titleAs="h2"
        actions={
          filtersActive ? (
            <button type="button" className="button button--outline" onClick={handleResetFilters}>
              Показать все команды
            </button>
          ) : undefined
        }
      >
        <p>
          {selectedSeasonId != null
            ? 'В выбранных соревнованиях ещё не заявлено ни одной команды.'
            : 'Команды появятся, когда администратор лиги добавит их.'}
        </p>
      </StatePanel>
    );
  } else {
    teamsContent = <TeamDirectory teams={directoryTeams} />;
  }

  const filterSelects = (
    <>
      <FilterSelect
        label="Сезон"
        value={selectedSeasonId != null ? String(selectedSeasonId) : ''}
        options={seasonOptions}
        onChange={handleSeasonChange}
        disabled={seasonsQuery.isPending}
        ariaLabel="Выбор сезона"
      />
      <FilterSelect
        label="Турнир"
        value={effectiveTournamentId != null ? String(effectiveTournamentId) : ''}
        options={tournamentOptions}
        onChange={handleTournamentChange}
        disabled={selectedSeasonId == null}
        ariaLabel="Выбор турнира"
      />
    </>
  );

  let teamsView: ReactNode;

  if (seasonsQuery.isError) {
    teamsView = (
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
  } else {
    const summary = teamsLoading ? (
      'Загружаем команды…'
    ) : (
      <>
        Команд: <strong>{directoryTeams.length}</strong>
      </>
    );

    teamsView = (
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
          {filterSelects}
        </FiltersBar>
        {teamsContent}
      </>
    );
  }

  const playersView = (
    <PlayersDirectory
      seasonId={selectedSeasonId}
      seasonTeams={directoryTeams}
      teamsLoading={teamsLoading}
      teamsFetching={teamsFetching}
      teamsError={teamsError}
      onTeamsRetry={() => teamsRetry?.()}
      filterControls={filterSelects}
      filtersActive={filtersActive}
      onResetFilters={handleResetFilters}
    />
  );

  return (
    <div className="participants-page">
      <div className="container page participants-page__inner">
        <header className="page-heading">
          <p className="eyebrow">
            <span className="eyebrow__dot" aria-hidden="true" />
            Лига
          </p>
          <h1>Участники</h1>
          <p className="page-heading__lead">
            Команды и игроки Бауманской футбольной лиги. Команды можно отфильтровать по сезону и
            турниру, а игроков — найти по ФИО или среди свободных агентов.
          </p>
        </header>

        <div className="participants-tabs" role="group" aria-label="Раздел участников">
          <button
            type="button"
            className={`participants-tab${view === 'teams' ? ' is-active' : ''}`}
            aria-pressed={view === 'teams'}
            onClick={() => handleViewChange('teams')}
          >
            Команды
          </button>
          <button
            type="button"
            className={`participants-tab${view === 'players' ? ' is-active' : ''}`}
            aria-pressed={view === 'players'}
            onClick={() => handleViewChange('players')}
          >
            Игроки
          </button>
        </div>

        {view === 'teams' ? teamsView : playersView}
      </div>
    </div>
  );
}
