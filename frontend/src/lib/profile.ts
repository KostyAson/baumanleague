import type {
  AwardCategory,
  HistoryEventType,
  PlayerSeasonStats,
  PlayerTournamentStats,
  SeasonAward,
  TeamTrophy,
  TournamentType,
} from '../api/client';
import { formatGamesCount } from './format';
import { getTournamentSeasonLabel } from './tournaments';

/** Подпись призового места: «Победитель», «Серебряный призёр», «Бронзовый призёр». */
export function trophyPlaceLabel(place: number): string {
  switch (place) {
    case 1:
      return 'Победитель';
    case 2:
      return 'Серебряный призёр';
    case 3:
      return 'Бронзовый призёр';
    default:
      return `${place}-е место`;
  }
}

export type TrophyTone = 'gold' | 'silver' | 'bronze' | 'plain';

/** Цвет медали по занятому месту. */
export function trophyTone(place: number): TrophyTone {
  if (place === 1) return 'gold';
  if (place === 2) return 'silver';
  if (place === 3) return 'bronze';
  return 'plain';
}

/** Классы метки турнира: лига — нейтральная, кубок и суперкубок — акцентные (как в календаре). */
export function tournamentTagClass(type: TournamentType): string {
  if (type === 'cup') return 'tag tag--cup';
  if (type === 'supercup') return 'tag tag--supercup';
  return 'tag';
}

/** Название личной награды по категории автоматической награды. */
export function awardCategoryLabel(category: AwardCategory): string {
  switch (category) {
    case 'goals':
      return 'Лучший бомбардир';
    case 'assists':
      return 'Лучший ассистент';
    case 'goal_contributions':
      return 'Лучший по «гол + пас»';
    default:
      return 'Личная награда';
  }
}

function plural(count: number, one: string, few: string, many: string): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function formatGoals(count: number): string {
  return `${count} ${plural(count, 'гол', 'гола', 'голов')}`;
}

function formatAssists(count: number): string {
  return `${count} ${plural(count, 'передача', 'передачи', 'передач')}`;
}

function formatContributions(count: number): string {
  return `${count} ${plural(count, 'очко', 'очка', 'очков')}`;
}

/** «5-е место» — подпись занятого места в таблице. */
export function formatPlace(position: number): string {
  return `${position}-е место`;
}

/** «14 очков», «21 очко» — очки в таблице. */
export function formatPoints(count: number): string {
  return `${count} ${plural(count, 'очко', 'очка', 'очков')}`;
}

/** Подпись значения автоматической награды: «18 голов · 8 игр». */
export function formatAutoAwardValue(
  category: AwardCategory | null | undefined,
  value: number | null | undefined,
  games?: number | null,
): string {
  const amount = value ?? 0;
  let main: string;
  if (category === 'assists') main = formatAssists(amount);
  else if (category === 'goal_contributions') main = `${formatContributions(amount)} «гол + пас»`;
  else main = formatGoals(amount);

  if (games != null) return `${main} · ${formatGamesCount(games)}`;
  return main;
}

/**
 * Сезон личной награды. Сейчас API не отдаёт сезон отдельным полем, но название турнира
 * содержит суффикс сезона («Лига Бакалавров | Весна 2024»); если API пришлёт `season` или
 * `season_name`, используем их в первую очередь. Если сезон определить нельзя — вернётся null.
 */
export function awardSeasonLabel(award: SeasonAward): string | null {
  const season = award.season;
  if (season && typeof season === 'object' && typeof season.name === 'string') {
    const name = season.name.trim();
    if (name) return name;
  }
  if (typeof award.season_name === 'string' && award.season_name.trim()) {
    return award.season_name.trim();
  }
  if (award.tournament) return getTournamentSeasonLabel(award.tournament.name);
  return null;
}

/** Событие истории перемещений: короткая метка для ленты. */
export function historyEventTitle(type: HistoryEventType): string {
  switch (type) {
    case 'joined':
      return 'Заявлен';
    case 'transfer':
      return 'Переход';
    case 'released':
      return 'Исключён';
    case 'returned':
      return 'Возвращение';
    default:
      return 'Событие';
  }
}

/** Посезонная статистика: свежие сезоны сверху. */
export function sortSeasonStatsByRecent(items: PlayerSeasonStats[]): PlayerSeasonStats[] {
  return [...items].sort((a, b) => {
    const byDate = b.season.start_date.localeCompare(a.season.start_date);
    if (byDate !== 0) return byDate;
    return b.season.id - a.season.id;
  });
}

/**
 * Статистика по турнирам: API отдаёт турниры от старых к новым (по сезону и id), поэтому
 * показываем список в обратном порядке — свежие турниры первыми.
 */
export function sortTournamentStatsByRecent(
  items: PlayerTournamentStats[],
): PlayerTournamentStats[] {
  return [...items].reverse();
}

/** Трофеи: API отдаёт от старых к новым — показываем свежие сверху. */
export function sortTrophiesByRecent(trophies: TeamTrophy[]): TeamTrophy[] {
  return [...trophies].reverse();
}
