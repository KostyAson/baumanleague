import { useMemo } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  useSeasonsQuery,
  useTeamDetailQuery,
  useTeamMatchesQuery,
  useTeamSquadQuery,
  useTeamsDirectory,
} from '../api/hooks';
import type { FilterOption } from '../components/filters/FilterSelect';
import { TeamHero } from '../components/teams/TeamHero';
import { TeamMatchesPanel } from '../components/teams/TeamMatchesPanel';
import { TeamSquadPanel } from '../components/teams/TeamSquadPanel';
import { TeamTournamentsPanel } from '../components/teams/TeamTournamentsPanel';
import { TeamTrophiesPanel } from '../components/teams/TeamTrophiesPanel';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt } from '../lib/filters';
import '../components/tournaments/panels.css';
import './TeamPage.css';

const MATCHES_LIMIT = 5;

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function TeamLoading() {
  return (
    <div className="team-page">
      <div
        className="container team-page__skeleton"
        role="status"
        aria-busy="true"
        aria-live="polite"
      >
        <span className="sr-only">Загрузка команды…</span>
        <div className="tournament-skeleton tournament-skeleton--hero" />
        <div className="team-layout">
          <div className="team-layout__main">
            <div className="tournament-skeleton tournament-skeleton--panel" />
            <div className="tournament-skeleton tournament-skeleton--panel" />
          </div>
          <div className="team-layout__aside">
            <div className="tournament-skeleton tournament-skeleton--panel" />
            <div className="tournament-skeleton tournament-skeleton--card" />
          </div>
        </div>
      </div>
    </div>
  );
}

function InvalidTeam() {
  return (
    <div className="container page team-page__not-found">
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Команда не найдена"
        title="Такой команды нет"
        titleAs="h1"
        actions={
          <Link to="/participants" className="button button--dark">
            Ко всем командам
          </Link>
        }
      >
        <p>Проверьте ссылку или выберите команду в списке участников лиги.</p>
      </StatePanel>
    </div>
  );
}

export function TeamPage() {
  const { id: idParam } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const teamId = parsePositiveInt(idParam);
  const teamsDirectory = useTeamsDirectory();
  const seasonsQuery = useSeasonsQuery();
  const detailQuery = useTeamDetailQuery(teamId);
  const seasonParam = parsePositiveInt(searchParams.get('season'));
  const squadQuery = useTeamSquadQuery(teamId, seasonParam);
  const matchesQuery = useTeamMatchesQuery(teamId, MATCHES_LIMIT);

  const seasons = useMemo(() => seasonsQuery.data ?? [], [seasonsQuery.data]);
  const squad = squadQuery.data;
  const effectiveSeasonId = squad?.season.id ?? seasonParam;
  const seasonName = squad?.season.name ?? null;

  const seasonOptions = useMemo<FilterOption[]>(() => {
    const options: FilterOption[] = seasons.map((season) => ({
      value: String(season.id),
      label: `${season.name}${season.is_current ? ' — текущий' : ''}`,
    }));
    if (squad && !options.some((option) => option.value === String(squad.season.id))) {
      options.unshift({
        value: String(squad.season.id),
        label: `${squad.season.name}${squad.season.is_current ? ' — текущий' : ''}`,
      });
    }
    if (options.length === 0) {
      return [{ value: '', label: squadQuery.isPending ? 'Загрузка сезонов…' : 'Сезон не выбран' }];
    }
    return options;
  }, [seasons, squad, squadQuery.isPending]);

  const handleSeasonChange = (value: string) => {
    const id = parsePositiveInt(value);
    const next = new URLSearchParams(searchParams);
    if (id == null) next.delete('season');
    else next.set('season', String(id));
    setSearchParams(next);
  };

  if (teamId == null) return <InvalidTeam />;
  if (detailQuery.isPending) return <TeamLoading />;

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="container page team-page__error">
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось открыть команду"
          titleAs="h1"
          actions={
            <>
              <button
                type="button"
                className="button button--dark"
                onClick={() => void detailQuery.refetch()}
                disabled={detailQuery.isFetching}
              >
                <RefreshIcon width={16} height={16} />
                {detailQuery.isFetching ? 'Загружаем…' : 'Повторить'}
              </button>
              <Link to="/participants" className="button button--outline">
                Ко всем командам
              </Link>
            </>
          }
        >
          <p>{errorMessage(detailQuery.error, 'Не удалось загрузить данные команды.')}</p>
        </StatePanel>
      </div>
    );
  }

  const team = detailQuery.data;
  const squadErrorText = squadQuery.isError
    ? errorMessage(squadQuery.error, 'Не удалось загрузить заявку команды.')
    : null;
  const matchesErrorText = matchesQuery.isError
    ? errorMessage(matchesQuery.error, 'Не удалось загрузить матчи команды.')
    : null;

  return (
    <div className="team-page">
      <TeamHero team={team} />

      <div className="container team-page__content">
        <div className="team-layout">
          <div className="team-layout__main">
            <TeamSquadPanel
              captainId={team.captain?.id ?? null}
              seasonValue={effectiveSeasonId != null ? String(effectiveSeasonId) : ''}
              seasonOptions={seasonOptions}
              onSeasonChange={handleSeasonChange}
              seasonDisabled={
                seasonsQuery.isPending || seasonsQuery.isError || seasonOptions.length <= 1
              }
              squad={squad}
              loading={squadQuery.isPending}
              fetching={squadQuery.isFetching}
              errorText={squadErrorText}
              onRetry={() => void squadQuery.refetch()}
            />

            <TeamMatchesPanel
              teamId={team.id}
              matches={matchesQuery.data}
              loading={matchesQuery.isPending}
              fetching={matchesQuery.isFetching}
              errorText={matchesErrorText}
              onRetry={() => void matchesQuery.refetch()}
              logos={teamsDirectory.logos}
            />
          </div>

          <aside className="team-layout__aside" aria-label="Турниры и достижения команды">
            <TeamTournamentsPanel
              teamId={team.id}
              seasonId={effectiveSeasonId}
              seasonName={seasonName}
            />
            <TeamTrophiesPanel trophies={team.trophies} />
          </aside>
        </div>
      </div>
    </div>
  );
}
