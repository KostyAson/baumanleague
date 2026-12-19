import { Link, useParams } from 'react-router-dom';
import {
  usePlayerDetailQuery,
  usePlayerHistoryQuery,
  usePlayerStatsQuery,
  useTeamsDirectory,
} from '../api/hooks';
import { PlayerHero } from '../components/players/PlayerHero';
import { PlayerHistoryPanel } from '../components/players/PlayerHistoryPanel';
import { PlayerHonoursPanel } from '../components/players/PlayerHonoursPanel';
import { PlayerMatchesPanel } from '../components/players/PlayerMatchesPanel';
import {
  PlayerSeasonStatsPanel,
  PlayerTournamentStatsPanel,
} from '../components/players/PlayerSplits';
import { PlayerStatsSummary } from '../components/players/PlayerStatsSummary';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt } from '../lib/filters';
import '../components/tournaments/panels.css';
import './PlayerPage.css';

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function PlayerLoading() {
  return (
    <div className="player-page">
      <div
        className="container player-page__skeleton"
        role="status"
        aria-busy="true"
        aria-live="polite"
      >
        <span className="sr-only">Загрузка игрока…</span>
        <div className="tournament-skeleton tournament-skeleton--hero" />
        <div className="player-layout">
          <div className="player-layout__main">
            <div className="tournament-skeleton player-page__stats-skeleton" />
            <div className="tournament-skeleton tournament-skeleton--panel" />
          </div>
          <div className="player-layout__aside">
            <div className="tournament-skeleton tournament-skeleton--panel" />
            <div className="tournament-skeleton player-page__aside-skeleton" />
            <div className="tournament-skeleton tournament-skeleton--card" />
          </div>
        </div>
      </div>
    </div>
  );
}

function InvalidPlayer() {
  return (
    <div className="container page player-page__not-found">
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Игрок не найден"
        title="Такого игрока нет"
        titleAs="h1"
        actions={
          <Link to="/participants?view=players" className="button button--dark">
            Ко всем игрокам
          </Link>
        }
      >
        <p>Проверьте ссылку или найдите футболиста в списке игроков лиги.</p>
      </StatePanel>
    </div>
  );
}

export function PlayerPage() {
  const { id: idParam } = useParams();
  const playerId = parsePositiveInt(idParam);
  const teamsDirectory = useTeamsDirectory();
  const detailQuery = usePlayerDetailQuery(playerId);
  const statsQuery = usePlayerStatsQuery(playerId);
  const historyQuery = usePlayerHistoryQuery(playerId);

  if (playerId == null) return <InvalidPlayer />;
  if (detailQuery.isPending) return <PlayerLoading />;

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="container page player-page__error">
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось открыть профиль игрока"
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
              <Link to="/participants?view=players" className="button button--outline">
                Ко всем игрокам
              </Link>
            </>
          }
        >
          <p>{errorMessage(detailQuery.error, 'Не удалось загрузить данные игрока.')}</p>
        </StatePanel>
      </div>
    );
  }

  const player = detailQuery.data;
  const statsErrorText = statsQuery.isError
    ? errorMessage(statsQuery.error, 'Не удалось загрузить статистику игрока.')
    : null;
  const historyErrorText = historyQuery.isError
    ? errorMessage(historyQuery.error, 'Не удалось загрузить историю перемещений игрока.')
    : null;

  return (
    <div className="player-page">
      <PlayerHero player={player} logos={teamsDirectory.logos} />

      <div className="container player-page__content">
        <div className="player-layout">
          <div className="player-layout__main">
            <PlayerStatsSummary
              stats={statsQuery.data?.total}
              loading={statsQuery.isPending}
              fetching={statsQuery.isFetching}
              errorText={statsErrorText}
              onRetry={() => void statsQuery.refetch()}
            />

            <PlayerMatchesPanel key={player.id} playerId={player.id} logos={teamsDirectory.logos} />

            <PlayerSeasonStatsPanel
              report={statsQuery.data}
              loading={statsQuery.isPending}
              errorText={statsErrorText}
            />
          </div>

          <aside
            className="player-layout__aside"
            aria-label="Награды, статистика по турнирам и история игрока"
          >
            <PlayerHonoursPanel
              titles={player.titles}
              awards={player.awards}
              logos={teamsDirectory.logos}
            />
            <PlayerTournamentStatsPanel
              report={statsQuery.data}
              loading={statsQuery.isPending}
              errorText={statsErrorText}
            />
            <PlayerHistoryPanel
              events={historyQuery.data}
              loading={historyQuery.isPending}
              fetching={historyQuery.isFetching}
              errorText={historyErrorText}
              onRetry={() => void historyQuery.refetch()}
              logos={teamsDirectory.logos}
            />
          </aside>
        </div>
      </div>
    </div>
  );
}
