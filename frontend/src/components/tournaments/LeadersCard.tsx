import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import type { LeaderEntry, LeaderMetric } from '../../api/client';
import { usePlayerPhotos, useTournamentLeadersQuery, type TeamLogoMap } from '../../api/hooks';
import { formatGamesCount, formatPlayerName } from '../../lib/format';
import { LEADER_METRICS, getLeaderMetricOption } from '../../lib/tournaments';
import { BallIcon, RefreshIcon } from '../ui/Icons';
import { PlayerAvatar } from '../ui/PlayerAvatar';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import { TeamLogo } from '../ui/TeamLogo';
import './panels.css';
import './LeadersCard.css';

const EMPTY_LEADERS: LeaderEntry[] = [];

interface LeadersCardProps {
  tournamentId: number;
  logos: TeamLogoMap;
}

export function LeadersCard({ tournamentId, logos }: LeadersCardProps) {
  const [metric, setMetric] = useState<LeaderMetric>('goals');
  const leadersQuery = useTournamentLeadersQuery(tournamentId, metric);
  const leaders = leadersQuery.data ?? EMPTY_LEADERS;
  const playerIds = useMemo(() => leaders.map((entry) => entry.player.id), [leaders]);
  const photos = usePlayerPhotos(playerIds);
  const option = getLeaderMetricOption(metric);

  const errorText = leadersQuery.isError
    ? leadersQuery.error instanceof Error
      ? leadersQuery.error.message
      : 'Не удалось загрузить статистику турнира'
    : null;

  const metricsBar = (
    <div className="leaders-metrics" role="group" aria-label="Показатель статистики">
      {LEADER_METRICS.map((item) => (
        <button
          key={item.value}
          type="button"
          className={`metric-chip${item.value === metric ? ' is-active' : ''}`}
          aria-pressed={item.value === metric}
          title={item.title}
          onClick={() => setMetric(item.value)}
        >
          {item.shortLabel}
        </button>
      ))}
    </div>
  );

  let content;

  if (leadersQuery.isPending) {
    content = (
      <div
        className="tournament-skeleton tournament-skeleton--panel"
        role="status"
        aria-busy="true"
      >
        <span className="sr-only">Загрузка статистики турнира…</span>
      </div>
    );
  } else if (errorText) {
    content = (
      <StatePanel
        compact
        tone="error"
        icon={<BallIcon width={22} height={22} />}
        title="Не удалось загрузить статистику"
        titleAs="h3"
        actions={
          <button
            type="button"
            className="button button--dark"
            onClick={() => void leadersQuery.refetch()}
            disabled={leadersQuery.isFetching}
          >
            <RefreshIcon width={15} height={15} />
            {leadersQuery.isFetching ? 'Загружаем…' : 'Повторить'}
          </button>
        }
      >
        <p>{errorText}</p>
      </StatePanel>
    );
  } else if (leaders.length === 0) {
    content = (
      <div className="tournament-panel leaders-panel">
        {metricsBar}
        <p className="leaders-panel__empty">
          Игроки ещё не набрали статистику по этому показателю в турнире.
        </p>
      </div>
    );
  } else {
    content = (
      <div className="tournament-panel leaders-panel">
        {metricsBar}
        <ol className="leaders-list">
          {leaders.map((entry) => (
            <li key={entry.player.id} className="leaders-list__row">
              <span
                className={`leaders-list__place${
                  entry.place <= 3 ? ` is-place-${entry.place}` : ''
                }`}
              >
                {entry.place}
              </span>
              <div className="leaders-list__info">
                <Link
                  to={`/players/${entry.player.id}`}
                  className="leaders-list__player"
                  title={formatPlayerName(entry.player)}
                >
                  <PlayerAvatar
                    lastName={entry.player.last_name}
                    firstName={entry.player.first_name}
                    photoUrl={photos.get(entry.player.id)}
                    size="sm"
                  />
                  <span className="leaders-list__name">{formatPlayerName(entry.player)}</span>
                </Link>
                {entry.team ? (
                  <Link
                    to={`/teams/${entry.team.id}`}
                    className="leaders-list__team"
                    title={entry.team.name}
                  >
                    <TeamLogo name={entry.team.name} logoUrl={logos.get(entry.team.id)} size="xs" />
                    <span className="leaders-list__team-name">{entry.team.name}</span>
                  </Link>
                ) : (
                  <span className="leaders-list__team leaders-list__team--none">Без команды</span>
                )}
              </div>
              <span className="leaders-list__value">
                <span className="leaders-list__number">{entry.value}</span>
                {metric !== 'games' ? (
                  <span className="leaders-list__games">{formatGamesCount(entry.games)}</span>
                ) : null}
              </span>
            </li>
          ))}
        </ol>
      </div>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="tournament-leaders-title">
      <SectionHeader
        id="tournament-leaders-title"
        title={option.title}
        linkTo={`/statistics?tournament=${tournamentId}`}
        linkLabel="Вся статистика"
      />
      {content}
    </section>
  );
}
