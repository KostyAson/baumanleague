import { useEffect, useMemo, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { MatchListItem, MatchOrder, MatchStatus, TeamRef } from '../api/client';
import {
  useMatchesQuery,
  useSeasonDetailQuery,
  useSeasonsQuery,
  useSeasonParticipatingTeams,
  useTeamsDirectory,
  useTournamentDetailQuery,
  useTournamentSeasonId,
} from '../api/hooks';
import { FilterSelect, type FilterOption } from '../components/filters/FilterSelect';
import { FiltersBar } from '../components/filters/FiltersBar';
import { MatchListRow } from '../components/matches/MatchListRow';
import { BallIcon, CalendarIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt, sortTeamsByName } from '../lib/filters';
import { formatMatchesCount, formatSeasonRange, getMatchDayInfo } from '../lib/format';
import { getTournamentHeading, sortSeasonTournaments } from '../lib/tournaments';
import '../components/tournaments/panels.css';
import './MatchesPage.css';

const MATCH_STATUSES: MatchStatus[] = ['scheduled', 'finished'];

const STATUS_OPTIONS: FilterOption[] = [
  { value: '', label: 'Все статусы' },
  { value: 'scheduled', label: 'Запланирован' },
  { value: 'finished', label: 'Завершён' },
];

const ORDER_OPTIONS: FilterOption[] = [
  { value: 'asc', label: 'Сначала ранние' },
  { value: 'desc', label: 'Сначала поздние' },
];

function parseMatchStatus(value: string | null): MatchStatus | null {
  if (!value || !MATCH_STATUSES.includes(value as MatchStatus)) return null;
  return value as MatchStatus;
}

function parseMatchOrder(value: string | null): MatchOrder {
  return value === 'desc' ? 'desc' : 'asc';
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function MatchesLoadingPanel() {
  return (
    <div
      className="matches-calendar matches-calendar--loading"
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      <span className="sr-only">Загрузка расписания матчей…</span>
      {[0, 1].map((day) => (
        <div key={day} className="tournament-skeleton matches-skeleton__day" />
      ))}
    </div>
  );
}
export function MatchesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const seasonsQuery = useSeasonsQuery();
  const teamsDirectory = useTeamsDirectory();
  const seasons = useMemo(() => seasonsQuery.data ?? [], [seasonsQuery.data]);

  const seasonParam = parsePositiveInt(searchParams.get('season'));
  const tournamentParam = parsePositiveInt(searchParams.get('tournament'));
  const teamParam = parsePositiveInt(searchParams.get('team'));
  const statusParam = parseMatchStatus(searchParams.get('status'));
  const orderParam = parseMatchOrder(searchParams.get('order'));

  const currentSeasonId = useMemo(() => {
    if (seasons.length === 0) return null;
    return (seasons.find((season) => season.is_current) ?? seasons[0]).id;
  }, [seasons]);

  // Ссылки «Весь календарь» приходят с `?tournament=<id>` без сезона — определяем сезон турнира.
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

  const matchesQuery = useMatchesQuery({
    season: selectedSeasonId,
    tournament: effectiveTournamentId,
    team: teamParam,
    status: statusParam,
    order: orderParam,
    enabled: (selectedSeasonId != null || effectiveTournamentId != null) && !seasonsQuery.isError,
  });

  // Нормализуем адрес: к ссылке на турнир добавляем определённый сезон.
  useEffect(() => {
    if (seasonParam == null && tournamentParam != null && resolvedSeasonId != null) {
      const next = new URLSearchParams(searchParams);
      next.set('season', String(resolvedSeasonId));
      setSearchParams(next, { replace: true });
    }
  }, [seasonParam, tournamentParam, resolvedSeasonId, searchParams, setSearchParams]);

  useEffect(() => {
    if (searchParams.get('order') != null && searchParams.get('order') !== 'desc') {
      const next = new URLSearchParams(searchParams);
      next.delete('order');
      setSearchParams(next, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const selectedSeason = useMemo(
    () => seasons.find((season) => season.id === selectedSeasonId) ?? null,
    [seasons, selectedSeasonId],
  );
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

  const matches = useMemo(() => matchesQuery.data ?? [], [matchesQuery.data]);
  const total = matches.length;

  // Матчи одного дня собираются в отдельный блок (порядок дней — как в отсортированном списке).
  const dayGroups = useMemo(() => {
    const groups: { key: string; label: string; matches: MatchListItem[] }[] = [];
    const indexByKey = new Map<string, number>();
    for (const match of matches) {
      const day = getMatchDayInfo(match.scheduled_at);
      let index = indexByKey.get(day.key);
      if (index == null) {
        index = groups.length;
        indexByKey.set(day.key, index);
        groups.push({ key: day.key, label: day.label, matches: [] });
      }
      groups[index].matches.push(match);
    }
    return groups;
  }, [matches]);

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
  };

  const handleTournamentChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (selectedSeasonId != null) next.set('season', String(selectedSeasonId));
      next.delete('team');
      if (id == null) next.delete('tournament');
      else next.set('tournament', String(id));
    });
  };

  const handleTeamChange = (value: string) => {
    const id = parsePositiveInt(value);
    updateParams((next) => {
      if (id == null) next.delete('team');
      else next.set('team', String(id));
    });
  };

  const handleStatusChange = (value: string) => {
    const status = parseMatchStatus(value);
    updateParams((next) => {
      if (status == null) next.delete('status');
      else next.set('status', status);
    });
  };

  const handleOrderChange = (value: string) => {
    updateParams((next) => {
      if (value === 'desc') next.set('order', 'desc');
      else next.delete('order');
    });
  };

  const handleResetFilters = () => {
    setSearchParams(new URLSearchParams());
  };

  const filtersActive =
    tournamentParam != null ||
    teamParam != null ||
    statusParam != null ||
    orderParam === 'desc' ||
    (seasonParam != null && currentSeasonId != null && seasonParam !== currentSeasonId);

  const seasonRange = selectedSeason
    ? formatSeasonRange(selectedSeason.start_date, selectedSeason.end_date)
    : '';
  const panelHint = selectedSeason
    ? `Сезон «${selectedSeason.name}»${seasonRange ? ` · ${seasonRange}` : ''} · время матчей — московское.`
    : 'Время матчей — московское.';
  let content: ReactNode;

  if (seasonsQuery.isPending) {
    content = (
      <div className="matches-page__loading" role="status" aria-live="polite" aria-busy="true">
        <span className="sr-only">Загрузка расписания…</span>
        <div className="matches-skeleton__toolbar">
          {[0, 1, 2].map((item) => (
            <div key={item} className="tournament-skeleton matches-skeleton__select" />
          ))}
        </div>
        <MatchesLoadingPanel />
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
  } else if (selectedSeasonId != null && seasonQuery.isError) {
    content = (
      <StatePanel
        tone="error"
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Ошибка загрузки"
        title="Не удалось загрузить сезон"
        titleAs="h2"
        actions={
          <>
            <button
              type="button"
              className="button button--dark"
              onClick={() => void seasonQuery.refetch()}
              disabled={seasonQuery.isFetching}
            >
              <RefreshIcon width={16} height={16} />
              {seasonQuery.isFetching ? 'Загружаем…' : 'Повторить'}
            </button>
            <button type="button" className="button button--outline" onClick={handleResetFilters}>
              К текущему сезону
            </button>
          </>
        }
      >
        <p>{errorMessage(seasonQuery.error, 'Не удалось загрузить турниры сезона.')}</p>
      </StatePanel>
    );
  } else if (selectedSeasonId == null && effectiveTournamentId == null) {
    content = (
      <StatePanel
        icon={<CalendarIcon width={24} height={24} />}
        eyebrow="Скоро"
        title="Сезонов пока нет"
        titleAs="h2"
      >
        <p>
          Как только администратор лиги откроет сезон и сформирует расписание, матчи появятся в
          календаре.
        </p>
      </StatePanel>
    );
  } else {
    const matchesError = matchesQuery.isError
      ? errorMessage(matchesQuery.error, 'Не удалось загрузить расписание матчей.')
      : null;

    let listContent: ReactNode;

    if (matchesQuery.isPending) {
      listContent = <MatchesLoadingPanel />;
    } else if (matchesError) {
      listContent = (
        <StatePanel
          tone="error"
          icon={<CalendarIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось загрузить матчи"
          titleAs="h2"
          actions={
            <button
              type="button"
              className="button button--dark"
              onClick={() => void matchesQuery.refetch()}
              disabled={matchesQuery.isFetching}
            >
              <RefreshIcon width={16} height={16} />
              {matchesQuery.isFetching ? 'Загружаем…' : 'Повторить'}
            </button>
          }
        >
          <p>{matchesError}</p>
        </StatePanel>
      );
    } else if (matches.length === 0) {
      listContent = (
        <StatePanel
          icon={<CalendarIcon width={24} height={24} />}
          title={filtersActive ? 'По выбранным фильтрам матчей нет' : 'Матчей пока нет'}
          titleAs="h2"
          actions={
            filtersActive ? (
              <button type="button" className="button button--outline" onClick={handleResetFilters}>
                Сбросить фильтры
              </button>
            ) : undefined
          }
        >
          <p>
            {filtersActive
              ? 'Попробуйте выбрать другой сезон, турнир или команду.'
              : 'Расписание выбранного сезона ещё не сформировано.'}
          </p>
        </StatePanel>
      );
    } else {
      listContent = (
        <section className="matches-calendar" aria-labelledby="matches-calendar-title">
          <div className="matches-calendar__head">
            <h2 id="matches-calendar-title" className="matches-panel__title">
              Календарь матчей
            </h2>
            <p className="matches-panel__hint">{panelHint}</p>
          </div>
          <div className="match-day-list">
            {dayGroups.map((group) => (
              <section key={group.key} className="match-day" aria-label={group.label}>
                <header className="match-day__header">
                  <h3 className="match-day__title">{group.label}</h3>
                  <span className="match-day__count">
                    {formatMatchesCount(group.matches.length)}
                  </span>
                </header>
                <div className="match-day__rows">
                  {group.matches.map((match) => (
                    <MatchListRow
                      key={match.id}
                      match={match}
                      logos={teamsDirectory.logos}
                      showTournament={effectiveTournamentId == null}
                      showDate={false}
                    />
                  ))}
                </div>
              </section>
            ))}
          </div>
        </section>
      );
    }
    const summary = matchesQuery.isPending ? (
      'Загружаем матчи…'
    ) : (
      <>
        Матчей: <strong>{total}</strong>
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
          <FilterSelect
            label="Статус"
            value={statusParam ?? ''}
            options={STATUS_OPTIONS}
            onChange={handleStatusChange}
            ariaLabel="Выбор статуса матча"
          />
          <FilterSelect
            label="Порядок"
            value={orderParam}
            options={ORDER_OPTIONS}
            onChange={handleOrderChange}
            ariaLabel="Порядок сортировки матчей"
          />
        </FiltersBar>
        {listContent}
      </>
    );
  }
  return (
    <div className="matches-page">
      <div className="container page matches-page__inner">
        <header className="page-heading">
          <p className="eyebrow">
            <span className="eyebrow__dot" aria-hidden="true" />
            Календарь
          </p>
          <h1>Матчи</h1>
          <p className="page-heading__lead">
            Расписание и результаты всех турниров лиги. Выбирайте сезон, турнир, команду и статус,
            чтобы найти нужные игры, а порядок сортировки поможет расположить их по дате.
          </p>
        </header>

        {content}
      </div>
    </div>
  );
}
