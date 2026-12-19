import { useMemo } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMatchDetailQuery, usePlayerPhotos, useTeamsDirectory } from '../api/hooks';
import { MatchEventsPanel } from '../components/matches/MatchEventsPanel';
import { MatchHeadToHeadPanel } from '../components/matches/MatchHeadToHeadPanel';
import { MatchHero } from '../components/matches/MatchHero';
import { MatchInfoPanel } from '../components/matches/MatchInfoPanel';
import { MatchLineupsPanel } from '../components/matches/MatchLineupsPanel';
import { MatchMvpPanel } from '../components/matches/MatchMvpPanel';
import { BallIcon, RefreshIcon } from '../components/ui/Icons';
import { StatePanel } from '../components/ui/StatePanel';
import { parsePositiveInt } from '../lib/filters';
import { collectMatchPlayerIds } from '../lib/match';
import '../components/tournaments/panels.css';
import './MatchPage.css';

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function MatchLoading() {
  return (
    <div className="match-page">
      <div
        className="container match-page__skeleton"
        role="status"
        aria-busy="true"
        aria-live="polite"
      >
        <span className="sr-only">Загрузка протокола матча…</span>
        <div className="tournament-skeleton tournament-skeleton--hero" />
        <div className="match-layout">
          <div className="match-layout__main">
            <div className="tournament-skeleton tournament-skeleton--panel" />
            <div className="tournament-skeleton tournament-skeleton--panel" />
          </div>
          <div className="match-layout__aside">
            <div className="tournament-skeleton tournament-skeleton--card" />
            <div className="tournament-skeleton tournament-skeleton--panel" />
            <div className="tournament-skeleton tournament-skeleton--card" />
          </div>
        </div>
      </div>
    </div>
  );
}

function InvalidMatch() {
  return (
    <div className="container page match-page__not-found">
      <StatePanel
        icon={<BallIcon width={24} height={24} />}
        eyebrow="Матч не найден"
        title="Такого матча нет"
        titleAs="h1"
        actions={
          <Link to="/matches" className="button button--dark">
            Ко всем матчам
          </Link>
        }
      >
        <p>Проверьте ссылку или выберите игру в расписании лиги.</p>
      </StatePanel>
    </div>
  );
}

/** Страница протокола матча: счёт, ход матча, составы, MVP и справка о матче. */
export function MatchPage() {
  const { id: idParam } = useParams();
  const matchId = parsePositiveInt(idParam);
  const teamsDirectory = useTeamsDirectory();
  const detailQuery = useMatchDetailQuery(matchId);

  const detail = detailQuery.data ?? null;
  const playerIds = useMemo(() => (detail ? collectMatchPlayerIds(detail) : []), [detail]);
  const photos = usePlayerPhotos(playerIds);

  if (matchId == null) return <InvalidMatch />;
  if (detailQuery.isPending) return <MatchLoading />;

  if (detailQuery.isError || !detail) {
    return (
      <div className="container page match-page__error">
        <StatePanel
          tone="error"
          icon={<BallIcon width={24} height={24} />}
          eyebrow="Ошибка загрузки"
          title="Не удалось открыть протокол матча"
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
              <Link to="/matches" className="button button--outline">
                Ко всем матчам
              </Link>
            </>
          }
        >
          <p>{errorMessage(detailQuery.error, 'Не удалось загрузить протокол матча.')}</p>
        </StatePanel>
      </div>
    );
  }

  const match = detail;
  const logos = teamsDirectory.logos;

  return (
    <div className="match-page">
      <MatchHero match={match} logos={logos} />

      <div className="container match-page__content">
        <div className="match-layout">
          <div className="match-layout__main">
            <MatchEventsPanel match={match} photos={photos} logos={logos} />
            <MatchHeadToHeadPanel match={match} logos={logos} />
          </div>

          <aside className="match-layout__aside" aria-label="MVP, составы и информация о матче">
            <MatchMvpPanel match={match} photos={photos} logos={logos} />
            <MatchLineupsPanel match={match} photos={photos} logos={logos} />
            <MatchInfoPanel match={match} />
          </aside>
        </div>
      </div>
    </div>
  );
}
