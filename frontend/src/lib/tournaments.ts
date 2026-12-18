import type {
  BracketMatch,
  LeaderMetric,
  MatchListItem,
  SeasonTournament,
  TournamentStatus,
  TournamentType,
} from '../api/client';
import { shortTournamentName } from './format';

function normalize(value: string): string {
  return value.trim().toLocaleLowerCase('ru').replace(/\s+/g, ' ');
}

export type TournamentTone = 'league' | 'cup' | 'supercup' | 'other';

export interface TournamentHeading {
  code: string;
  title: string;
  label: string;
  tone: TournamentTone;
}

type TournamentLike = Pick<SeasonTournament, 'type' | 'name' | 'division'>;

/** Основной турнир дивизиона: название совпадает с названием дивизиона («Лига Инженеров» vs «Лига инженеров»). */
export function isDivisionLeagueTournament(tournament: TournamentLike): boolean {
  if (tournament.type !== 'league' || !tournament.division) return false;
  return normalize(shortTournamentName(tournament.name)) === normalize(tournament.division.name);
}

export function getTournamentHeading(tournament: TournamentLike): TournamentHeading {
  const division = tournament.division;

  if (tournament.type === 'league' && division) {
    if (isDivisionLeagueTournament(tournament)) {
      return {
        code: `D${division.level}`,
        title: division.name,
        label: `Дивизион ${division.level}`,
        tone: 'league',
      };
    }
    return {
      code: 'ТУР',
      title: shortTournamentName(tournament.name),
      label: division.name,
      tone: 'other',
    };
  }

  if (tournament.type === 'cup') {
    return {
      code: 'КУБ',
      title: shortTournamentName(tournament.name),
      label: 'Кубок',
      tone: 'cup',
    };
  }

  if (tournament.type === 'supercup') {
    return {
      code: 'СК',
      title: shortTournamentName(tournament.name),
      label: 'Суперкубок',
      tone: 'supercup',
    };
  }

  return {
    code: 'ТУР',
    title: shortTournamentName(tournament.name),
    label: 'Турнир',
    tone: 'other',
  };
}

export function tournamentTypeLabel(type: TournamentType): string {
  switch (type) {
    case 'league':
      return 'Лига';
    case 'cup':
      return 'Кубок';
    case 'supercup':
      return 'Суперкубок';
    default:
      return 'Турнир';
  }
}

export function tournamentStatusLabel(status: TournamentStatus): string {
  switch (status) {
    case 'planned':
      return 'Запланирован';
    case 'ongoing':
      return 'Идёт';
    case 'finished':
      return 'Завершён';
    default:
      return 'Статус неизвестен';
  }
}

export function formatRoundsCount(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} круг`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} круга`;
  return `${count} кругов`;
}

export function tournamentFormatLabel(
  tournament: Pick<SeasonTournament, 'type' | 'name' | 'division' | 'rounds_count'>,
): string {
  if (tournament.type === 'league') {
    return isDivisionLeagueTournament(tournament)
      ? `Круговая система · ${formatRoundsCount(tournament.rounds_count)}`
      : 'Круговая система';
  }
  if (tournament.type === 'cup') return 'Олимпийская система';
  if (tournament.type === 'supercup') return 'Один матч';
  return 'Турнир';
}

/** Суффикс сезона в названии турнира: «Кубок Специалистов | Осень 2026» → «Осень 2026». */
export function getTournamentSeasonLabel(name: string): string | null {
  const separator = name.indexOf('|');
  if (separator === -1) return null;
  const suffix = name.slice(separator + 1).trim();
  return suffix || null;
}

function tournamentGroup(tournament: TournamentLike): number {
  if (isDivisionLeagueTournament(tournament)) return 0;
  if (tournament.type === 'cup') return 1;
  if (tournament.type === 'supercup') return 2;
  return 3;
}

/** Сначала лиги дивизионов по уровню, затем кубок, суперкубок и прочие турниры. */
export function sortSeasonTournaments<T extends TournamentLike>(tournaments: T[]): T[] {
  return [...tournaments].sort((a, b) => {
    const groupDiff = tournamentGroup(a) - tournamentGroup(b);
    if (groupDiff !== 0) return groupDiff;
    if (tournamentGroup(a) === 0) {
      const levelDiff = (a.division?.level ?? 99) - (b.division?.level ?? 99);
      if (levelDiff !== 0) return levelDiff;
    }
    return a.name.localeCompare(b.name, 'ru');
  });
}

/** Название раунда кубка по позиции колонки: 0 — первый раунд, последний — финал. */
export function cupRoundName(position: number, totalRounds: number): string {
  const remaining = totalRounds - position;
  if (remaining <= 1) return 'Финал';
  const stage = 2 ** (remaining - 1);
  return `1/${stage} финала`;
}

export function getBracketMatchWinner(match: BracketMatch): 'home' | 'away' | null {
  if (match.status === 'cancelled') {
    if (match.home_team && !match.away_team) return 'home';
    if (match.away_team && !match.home_team) return 'away';
    return null;
  }
  if (match.status !== 'finished') return null;

  if (
    match.home_penalties != null &&
    match.away_penalties != null &&
    match.home_penalties !== match.away_penalties
  ) {
    return match.home_penalties > match.away_penalties ? 'home' : 'away';
  }

  if (
    match.home_score != null &&
    match.away_score != null &&
    match.home_score !== match.away_score
  ) {
    return match.home_score > match.away_score ? 'home' : 'away';
  }

  return null;
}

export interface LeaderMetricOption {
  value: LeaderMetric;
  shortLabel: string;
  title: string;
}

export const LEADER_METRICS: LeaderMetricOption[] = [
  { value: 'goals', shortLabel: 'Голы', title: 'Бомбардиры' },
  { value: 'assists', shortLabel: 'Передачи', title: 'Ассистенты' },
  { value: 'goal_contributions', shortLabel: 'Гол + пас', title: 'Гол + пас' },
  { value: 'mvp', shortLabel: 'MVP', title: 'Лучшие по MVP' },
  { value: 'clean_sheets', shortLabel: 'Сухие матчи', title: 'Сухие матчи' },
  { value: 'yellow_cards', shortLabel: 'Жёлтые', title: 'Жёлтые карточки' },
  { value: 'red_cards', shortLabel: 'Красные', title: 'Красные карточки' },
  { value: 'games', shortLabel: 'Игры', title: 'Больше всех игр' },
];

export function getLeaderMetricOption(metric: LeaderMetric): LeaderMetricOption {
  return LEADER_METRICS.find((option) => option.value === metric) ?? LEADER_METRICS[0];
}

function matchTime(match: Pick<MatchListItem, 'scheduled_at'>): number {
  if (!match.scheduled_at) return Number.POSITIVE_INFINITY;
  const time = new Date(match.scheduled_at).getTime();
  return Number.isNaN(time) ? Number.POSITIVE_INFINITY : time;
}

/** Ближайшие матчи: запланированные и перенесённые, сначала самые ранние. */
export function selectUpcomingMatches(matches: MatchListItem[], limit = 4): MatchListItem[] {
  return matches
    .filter((match) => match.status === 'scheduled' || match.status === 'postponed')
    .sort((a, b) => matchTime(a) - matchTime(b) || a.round - b.round || a.id - b.id)
    .slice(0, limit);
}

/** Последние результаты: сыгранные матчи от новых к старым. */
export function selectRecentMatches(matches: MatchListItem[], limit = 4): MatchListItem[] {
  return matches
    .filter((match) => match.status === 'finished')
    .sort((a, b) => {
      const aTime = matchTime(a);
      const bTime = matchTime(b);
      if (aTime === bTime) return b.id - a.id;
      if (aTime === Number.POSITIVE_INFINITY) return 1;
      if (bTime === Number.POSITIVE_INFINITY) return -1;
      return bTime - aTime;
    })
    .slice(0, limit);
}
