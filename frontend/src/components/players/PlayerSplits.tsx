import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type {
  PlayerSeasonStats,
  PlayerStats,
  PlayerStatsReport,
  PlayerTournamentStats,
} from '../../api/client';
import { shortTournamentName } from '../../lib/format';
import {
  sortSeasonStatsByRecent,
  sortTournamentStatsByRecent,
  tournamentTagClass,
} from '../../lib/profile';
import { STATS_COLUMNS, formatStatValue } from '../../lib/stats';
import { tournamentTypeLabel } from '../../lib/tournaments';
import { SectionHeader } from '../ui/SectionHeader';
import '../tournaments/panels.css';
import './PlayerSplits.css';

interface SplitRow {
  key: string;
  label: ReactNode;
  stats: PlayerStats;
}

interface SplitTableProps {
  caption: string;
  columnTitle: string;
  rows: SplitRow[];
  emptyText: string;
  compact?: boolean;
}

function SplitTable({ caption, columnTitle, rows, emptyText, compact = false }: SplitTableProps) {
  const panelClass = `tournament-panel player-splits-panel${
    compact ? ' player-splits-panel--compact' : ''
  }`;

  if (rows.length === 0) {
    return (
      <div className={panelClass}>
        <p className="player-splits__empty">{emptyText}</p>
      </div>
    );
  }

  const showConceded = rows.some((row) => row.stats.conceded > 0);

  return (
    <div className={panelClass}>
      <div className="player-splits__scroll">
        <table className="player-splits">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col" className="player-splits__label">
                {columnTitle}
              </th>
              {STATS_COLUMNS.map((column) => (
                <th key={column.key} scope="col" className="player-splits__num">
                  <abbr title={column.title}>{column.label}</abbr>
                </th>
              ))}
              {showConceded ? (
                <th scope="col" className="player-splits__num">
                  <abbr title="Пропущенные мячи">Пр</abbr>
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key}>
                <th scope="row" className="player-splits__label">
                  {row.label}
                </th>
                {STATS_COLUMNS.map((column) => (
                  <td key={column.key} className="player-splits__num">
                    {formatStatValue(column.key, row.stats[column.key])}
                  </td>
                ))}
                {showConceded ? <td className="player-splits__num">{row.stats.conceded}</td> : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SeasonLabel({ season }: { season: PlayerSeasonStats['season'] }) {
  return (
    <span className="player-splits__split">
      <span className="player-splits__split-name">{season.name}</span>
      {season.is_current ? <span className="player-splits__current">Текущий</span> : null}
    </span>
  );
}

function TournamentLabel({ item }: { item: PlayerTournamentStats['tournament'] }) {
  return (
    <span className="player-splits__split">
      <Link to={`/tournaments/${item.id}`} className="player-splits__link" title={item.name}>
        {shortTournamentName(item.name)}
      </Link>
      <span className={`${tournamentTagClass(item.type)} player-splits__tag`}>
        {tournamentTypeLabel(item.type)}
      </span>
    </span>
  );
}

function SplitsSkeleton({ caption, compact = false }: { caption: string; compact?: boolean }) {
  return (
    <div
      className={`tournament-skeleton tournament-skeleton--panel player-splits-skeleton${
        compact ? ' player-splits-skeleton--compact' : ''
      }`}
      role="status"
      aria-busy="true"
    >
      <span className="sr-only">{caption}</span>
    </div>
  );
}

interface PlayerSplitsPanelProps {
  report: PlayerStatsReport | undefined;
  loading: boolean;
  errorText: string | null;
}

/**
 * Статистика по сезонам: основная колонка профиля. Ошибка загрузки показывается один раз —
 * в блоке «Статистика за всё время», поэтому разбивка при ошибке не дублирует панель.
 */
export function PlayerSeasonStatsPanel({ report, loading, errorText }: PlayerSplitsPanelProps) {
  if (errorText) return null;

  const seasonRows: SplitRow[] = sortSeasonStatsByRecent(report?.by_season ?? []).map((item) => ({
    key: `season-${item.season.id}`,
    label: <SeasonLabel season={item.season} />,
    stats: item.stats,
  }));

  return (
    <section className="tournament-section" aria-labelledby="player-seasons-title">
      <SectionHeader id="player-seasons-title" title="Статистика по сезонам" />
      {loading ? (
        <SplitsSkeleton caption="Загрузка статистики по сезонам…" />
      ) : (
        <SplitTable
          caption="Статистика игрока по сезонам"
          columnTitle="Сезон"
          rows={seasonRows}
          emptyText="Нет статистики по сезонам."
        />
      )}
    </section>
  );
}

/** Статистика по турнирам: правая колонка профиля, компактная таблица. */
export function PlayerTournamentStatsPanel({ report, loading, errorText }: PlayerSplitsPanelProps) {
  if (errorText) return null;

  const tournamentRows: SplitRow[] = sortTournamentStatsByRecent(report?.by_tournament ?? []).map(
    (item) => ({
      key: `tournament-${item.tournament.id}`,
      label: <TournamentLabel item={item.tournament} />,
      stats: item.stats,
    }),
  );

  return (
    <section className="tournament-section" aria-labelledby="player-tournaments-title">
      <SectionHeader id="player-tournaments-title" title="Статистика по турнирам" />
      {loading ? (
        <SplitsSkeleton caption="Загрузка статистики по турнирам…" compact />
      ) : (
        <SplitTable
          caption="Статистика игрока по турнирам"
          columnTitle="Турнир"
          rows={tournamentRows}
          emptyText="Нет статистики по турнирам."
          compact
        />
      )}
    </section>
  );
}
