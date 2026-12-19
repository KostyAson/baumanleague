import type { StatsTableRow } from '../api/client';
import { formatPlayerName } from './format';

export type StatsSortKey =
  | 'games'
  | 'goals'
  | 'assists'
  | 'goal_contributions'
  | 'goals_per_game'
  | 'yellow_cards'
  | 'red_cards'
  | 'clean_sheets'
  | 'mvp';

export type SortDirection = 'asc' | 'desc';

export interface StatsSort {
  key: StatsSortKey;
  dir: SortDirection;
}

export interface StatsColumn {
  key: StatsSortKey;
  label: string;
  title: string;
}

/** Колонки таблицы статистики в порядке показа (сокращения — как в турнирной таблице). */
export const STATS_COLUMNS: StatsColumn[] = [
  { key: 'games', label: 'И', title: 'Игры' },
  { key: 'goals', label: 'Г', title: 'Голы' },
  { key: 'assists', label: 'П', title: 'Голевые передачи' },
  { key: 'goal_contributions', label: 'Г+П', title: 'Гол + пас' },
  { key: 'goals_per_game', label: 'Г/И', title: 'Голов за матч' },
  { key: 'yellow_cards', label: 'ЖК', title: 'Жёлтые карточки' },
  { key: 'red_cards', label: 'КК', title: 'Красные карточки' },
  { key: 'clean_sheets', label: 'СМ', title: 'Сухие матчи' },
  { key: 'mvp', label: 'MVP', title: 'MVP матча' },
];

export const DEFAULT_STATS_SORT: StatsSort = { key: 'goals', dir: 'desc' };
export const STATS_PAGE_SIZE = 25;

/**
 * Сортировка строк таблицы статистики. При равных значениях — меньше игр (выше эффективность),
 * затем больше голов, затем по ФИО. Направление относится только к выбранному показателю.
 */
export function sortStatsRows(rows: StatsTableRow[], sort: StatsSort): StatsTableRow[] {
  const direction = sort.dir === 'asc' ? 1 : -1;

  return [...rows].sort((a, b) => {
    const diff = a[sort.key] - b[sort.key];
    if (diff !== 0) return diff * direction;

    if (sort.key !== 'games') {
      const gamesDiff = a.games - b.games;
      if (gamesDiff !== 0) return gamesDiff;
    }

    if (sort.key !== 'goals') {
      const goalsDiff = b.goals - a.goals;
      if (goalsDiff !== 0) return goalsDiff;
    }

    return formatPlayerName(a.player).localeCompare(formatPlayerName(b.player), 'ru');
  });
}

export function formatStatValue(key: StatsSortKey, value: number): string {
  if (key === 'goals_per_game') return value.toFixed(2);
  return String(value);
}

export function statsColumnLabel(key: StatsSortKey): string {
  return STATS_COLUMNS.find((column) => column.key === key)?.title ?? key;
}
