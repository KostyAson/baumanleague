import { Link } from 'react-router-dom';
import type { PlayerStats } from '../../api/client';
import { BallIcon, RefreshIcon } from '../ui/Icons';
import { SectionHeader } from '../ui/SectionHeader';
import { StatePanel } from '../ui/StatePanel';
import '../tournaments/panels.css';
import './PlayerStatsSummary.css';

interface PlayerStatsSummaryProps {
  stats: PlayerStats | undefined;
  loading: boolean;
  fetching: boolean;
  errorText: string | null;
  onRetry: () => void;
}

interface StatTile {
  label: string;
  value: string | number;
}

function buildTiles(stats: PlayerStats): StatTile[] {
  const tiles: StatTile[] = [
    { label: 'Игры', value: stats.games },
    { label: 'Голы', value: stats.goals },
    { label: 'Передачи', value: stats.assists },
    { label: 'Гол + пас', value: stats.goal_contributions },
    { label: 'Голы за матч', value: stats.goals_per_game.toFixed(2) },
    { label: 'Жёлтые карточки', value: stats.yellow_cards },
    { label: 'Красные карточки', value: stats.red_cards },
    { label: 'Сухие матчи', value: stats.clean_sheets },
    { label: 'MVP', value: stats.mvp },
  ];
  // Пропущенные мячи есть только у вратаря — у полевых игроков показатель всегда ноль.
  if (stats.conceded > 0) tiles.push({ label: 'Пропущено', value: stats.conceded });
  return tiles;
}

/** Полная статистика игрока за всё время: карточки показателей. */
export function PlayerStatsSummary({
  stats,
  loading,
  fetching,
  errorText,
  onRetry,
}: PlayerStatsSummaryProps) {
  let content;

  if (loading) {
    content = (
      <div className="player-stat-grid" role="status" aria-busy="true">
        <span className="sr-only">Загрузка статистики игрока…</span>
        {Array.from({ length: 9 }, (_, index) => (
          <div key={index} className="tournament-skeleton player-stat-tile--skeleton" />
        ))}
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
  } else if (!stats || stats.games === 0) {
    content = (
      <StatePanel
        compact
        icon={<BallIcon width={22} height={22} />}
        title="Статистики пока нет"
        titleAs="h3"
      >
        <p>
          Игрок ещё не выходил на поле в матчах, которые учитываются в статистике. Загляните в
          заявку его команды или в{' '}
          <Link to="/statistics" className="text-link">
            общую статистику
          </Link>
          .
        </p>
      </StatePanel>
    );
  } else {
    content = (
      <dl className="player-stat-grid">
        {buildTiles(stats).map((tile) => (
          <div key={tile.label} className="player-stat-tile">
            <dt>{tile.label}</dt>
            <dd>{tile.value}</dd>
          </div>
        ))}
      </dl>
    );
  }

  return (
    <section className="tournament-section" aria-labelledby="player-stats-title">
      <SectionHeader id="player-stats-title" title="Статистика за всё время" />
      {content}
    </section>
  );
}
