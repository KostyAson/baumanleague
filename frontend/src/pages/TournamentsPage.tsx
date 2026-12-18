import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { SeasonDetail } from '../api/client';
import {
  useSeasonDetailQuery,
  useSeasonsQuery,
  useTeamsDirectory,
  type TeamLogoMap,
} from '../api/hooks';
import { SeasonSelect } from '../components/tournaments/SeasonSelect';
import { TournamentCard } from '../components/tournaments/TournamentCard';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { formatSeasonRange } from '../lib/format';
import { sortSeasonTournaments } from '../lib/tournaments';
import '../components/tournaments/panels.css';
import './TournamentsPage.css';

interface TournamentsGridProps {
  season: SeasonDetail;
  logos: TeamLogoMap;
}

function TournamentsGrid({ season, logos }: TournamentsGridProps) {
  const tournaments = useMemo(
    () => sortSeasonTournaments(season.tournaments),
    [season.tournaments],
  );

  if (tournaments.length === 0) {
    return (
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow={`Сезон ${season.name}`}
        title="В сезоне пока нет турниров"
        titleAs="h2"
      >
        <p>Турниры появятся, когда администратор лиги создаст их в панели управления.</p>
      </StatePanel>
    );
  }

  return (
    <div className="tournaments-grid">
      {tournaments.map((tournament) => (
        <TournamentCard key={tournament.id} tournament={tournament} logos={logos} />
      ))}
    </div>
  );
}

function TournamentsSkeleton() {
  return (
    <div className="tournaments-skeleton" role="status" aria-busy="true">
      <span className="sr-only">Загрузка турниров…</span>
      {[0, 1, 2, 3].map((card) => (
        <div key={card} className="tournament-skeleton tournament-skeleton--card" />
      ))}
    </div>
  );
}

export function TournamentsPage() {
  const seasonsQuery = useSeasonsQuery();
  const teamsDirectory = useTeamsDirectory();
  const [searchParams, setSearchParams] = useSearchParams();
  const seasons = useMemo(() => seasonsQuery.data ?? [], [seasonsQuery.data]);

  const selectedSeason = useMemo(() => {
    const requested = Number(searchParams.get('season'));
    if (Number.isInteger(requested) && requested > 0) {
      const found = seasons.find((season) => season.id === requested);
      if (found) return found;
    }
    return seasons.find((season) => season.is_current) ?? seasons[0] ?? null;
  }, [seasons, searchParams]);

  const seasonId = selectedSeason?.id ?? null;
  const seasonQuery = useSeasonDetailQuery(seasonId);

  const handleSeasonChange = (nextSeasonId: number) => {
    const next = new URLSearchParams(searchParams);
    next.set('season', String(nextSeasonId));
    setSearchParams(next);
  };

  let content;

  if (seasonsQuery.isPending) {
    content = (
      <>
        <div className="tournaments-toolbar">
          <div className="tournament-skeleton tournaments-skeleton__select" />
        </div>
        <TournamentsSkeleton />
      </>
    );
  } else if (seasonsQuery.isError) {
    const seasonsErrorText =
      seasonsQuery.error instanceof Error
        ? seasonsQuery.error.message
        : 'Не удалось загрузить список сезонов.';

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
        <p>{seasonsErrorText}</p>
      </StatePanel>
    );
  } else if (seasons.length === 0) {
    content = (
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Скоро"
        title="Сезонов пока нет"
        titleAs="h2"
      >
        <p>
          Как только администратор лиги откроет сезон и создаст турниры, они появятся в этом
          разделе.
        </p>
      </StatePanel>
    );
  } else {
    const seasonErrorText =
      seasonQuery.error instanceof Error
        ? seasonQuery.error.message
        : 'Не удалось загрузить турниры выбранного сезона.';

    content = (
      <>
        <div className="tournaments-toolbar">
          <SeasonSelect
            seasons={seasons}
            value={seasonId}
            onChange={handleSeasonChange}
            disabled={seasonQuery.isFetching && !seasonQuery.data}
          />
          {selectedSeason ? (
            <div className="season-summary">
              {selectedSeason.is_current ? (
                <span className="season-summary__badge">Текущий сезон</span>
              ) : null}
              <span className="season-summary__range">
                {formatSeasonRange(selectedSeason.start_date, selectedSeason.end_date)}
              </span>
            </div>
          ) : null}
        </div>

        {seasonQuery.isPending ? (
          <TournamentsSkeleton />
        ) : seasonQuery.isError || !seasonQuery.data ? (
          <StatePanel
            tone="error"
            icon={<BallIcon width={24} height={24} />}
            eyebrow="Ошибка загрузки"
            title="Не удалось загрузить турниры сезона"
            titleAs="h2"
            actions={
              <button
                type="button"
                className="button button--dark"
                onClick={() => void seasonQuery.refetch()}
                disabled={seasonQuery.isFetching}
              >
                <RefreshIcon width={16} height={16} />
                {seasonQuery.isFetching ? 'Загружаем…' : 'Повторить'}
              </button>
            }
          >
            <p>{seasonErrorText}</p>
          </StatePanel>
        ) : (
          <TournamentsGrid season={seasonQuery.data} logos={teamsDirectory.logos} />
        )}
      </>
    );
  }

  return (
    <div className="tournaments-page">
      <div className="container page tournaments-page__inner">
        <header className="page-heading">
          <p className="eyebrow">
            <span className="eyebrow__dot" aria-hidden="true" />
            Соревнования
          </p>
          <h1>Турниры</h1>
          <p className="page-heading__lead">
            Лиги дивизионов, Кубок специалистов и Суперкубок: выбирайте сезон и открывайте турнирные
            таблицы, сетки кубка и статистику лучших игроков.
          </p>
        </header>

        {content}
      </div>
    </div>
  );
}
